"""Account schema and name decoding; values never become diagnostic messages."""
from collections import Counter
from concurrent.futures import FIRST_COMPLETED,ThreadPoolExecutor,wait
import os
import re
import time
from aoi.crm.dates import field_value


def fields(payload):
    nodes=[payload]
    for _ in range(4):
        for node in list(nodes):
            if not isinstance(node,dict):continue
            for key in ('data','result','schema','description'):
                child=node.get(key)
                if isinstance(child,dict) and not any(child is other for other in nodes):nodes.append(child)
    return next((node['fields'] for node in nodes if isinstance(node,dict) and isinstance(node.get('fields'),list)),[])


def field_key(field):
    return next((field[k] for k in ('propertyname','apiKey','apikey','apiName','name') if isinstance(field.get(k),str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',field[k])),None)


class AccountSchemaError(ValueError):
    """Only controlled schema descriptions, never account values."""
    def __init__(self,message,candidates):
        super().__init__(message);self.candidates=candidates


def scalar_fields(definitions):
    return [f for f in definitions if not field_key(f).endswith('_compound') and str(f.get('type',f.get('dataType',''))).casefold() not in ('compound','composite','compoundfield')]


def name_field(payload):
    definitions=[f for f in fields(payload) if isinstance(f,dict) and field_key(f)]
    available=[f for f in definitions if f.get('enabled') is not False and f.get('queryable') is not False]
    labels=('客户名称','客户全称','公司名称','企业名称','名称')
    candidates=[{'字段':field_key(f),'标签':str(f.get('label','')),'类型':str(f.get('type',f.get('dataType','未提供'))),'可查询':f.get('queryable') is not False,'启用':f.get('enabled') is not False} for f in definitions if str(f.get('label','')).strip() in labels or field_key(f) in ('accountName','accountName_compound')]
    # A repeated display label is common for a scalar field and its compound
    # wrapper. Explicit primary-name metadata and the declared standard field
    # must be considered before rejecting duplicate labels.
    marked=scalar_fields([f for f in available if f.get('isNameField') is True or f.get('nameField') is True])
    if len({field_key(f) for f in marked})>1:raise AccountSchemaError('客户主名称字段不唯一',candidates)
    if marked:return field_key(marked[0]),'元数据主名称字段'
    if any(field_key(f)=='accountName' for f in available):return 'accountName','元数据标准字段'
    for labels in (('客户名称','客户全称'),('公司名称','企业名称')):
        matches={field_key(f) for f in scalar_fields(available) if str(f.get('label','')).strip() in labels}
        if len(matches)>1:raise AccountSchemaError('客户名称字段不唯一',candidates)
        if matches:return next(iter(matches)),'元数据标签'
    generic={field_key(f) for f in scalar_fields(available) if str(f.get('label','')).strip()=='名称'}
    if len(generic)>1:raise AccountSchemaError('客户名称字段不唯一',candidates)
    if generic:return next(iter(generic)),'元数据名称标签'
    if any(field_key(f)=='accountName' for f in definitions):raise AccountSchemaError('客户名称字段不可查询',candidates)
    # Compatibility with tenants that omit the standard name field in metadata.
    # A rejected query is reported, not silently turned into "no customer".
    return 'accountName','兼容标准字段，元数据未确认'


def text(value,depth=0):
    if isinstance(value,str):return value.strip() or None
    if isinstance(value,dict) and depth<4:
        if 'value' in value and value['value'] in (None,''):return None
        for key in ('value','displayValue','name','label','text'):
            result=text(value.get(key),depth+1)
            if result:return result
    return None


def failure(error):
    message=str(error)
    status=re.search(r'HTTP ([1-5][0-9]{2})',message)
    code=re.search(r'业务码 ([0-9]{1,12})',message)
    result={'错误类别':'接口读取失败'}
    if status:result['HTTP状态']=int(status[1])
    if code:result['业务码']=code[1]
    if isinstance(error,ValueError):result['错误类别']='字段定义待核对'
    elif status and status[1] in ('401','403'):result['错误类别']='授权或接口权限受限'
    elif '过期' in message or '尚未授权' in message:result['错误类别']='本机授权无效或过期'
    elif 'Windows' in message:result['错误类别']='需要本机Windows授权环境'
    elif 'Timeout' in message or '超时' in message:result['错误类别']='接口超时'
    if isinstance(error,AccountSchemaError):result.update(字段问题=message,候选名称字段=error.candidates)
    return result


def schema(api):
    try:
        payload=api.crm_get('/rest/data/v2.0/xobjects/account/description')
    except RuntimeError as exc:
        return 'accountName',{'名称字段':'accountName','字段依据':'兼容标准字段，元数据读取失败','元数据检查':failure(exc)}
    key,source=name_field(payload)
    return key,{'名称字段':key,'字段依据':source}


def lookup(api,ids,known=None,progress=None):
    names=dict(known or {})
    missing=list(dict.fromkeys(key for value in ids if (key:=api.numeric_id(value)) and key!='0' and key not in names))
    info={'请求补齐数':len(missing),'读取批次数':0,'返回记录数':0,'已补齐数':0}
    if not missing:return names,info
    try:key,details=schema(api)
    except ValueError as exc:return names,{**info,**failure(exc)}
    try:budget=int(os.environ.get('AOI_CRM_CUSTOMER_LOOKUP_SECONDS','180'))
    except ValueError:raise ValueError('客户名称读取预算须为30至600秒') from None
    if not 30<=budget<=600:raise ValueError('客户名称读取预算须为30至600秒')
    info.update(details);deadline=time.monotonic()+budget;types=Counter();done=set();strategy='in';fallback=False;last_notice=0
    info.update(批量回退路径=[],单条等值请求数=0)

    def fetch(batch,mode):
        if len(batch)==1 or mode=='equal':condition='id = '+batch[0]
        elif mode=='or':condition='('+' or '.join('id = '+identity for identity in batch)+')'
        else:condition='id in ('+','.join(batch)+')'
        try:return api.query('account',('id',key),[condition],limit=len(batch)),None
        except RuntimeError as exc:return [],failure(exc)

    def accept(batch,rows):
        info['返回记录数']+=len(rows);found=set()
        for row in rows:
            identity=api.numeric_id(field_value(row,'id'))
            if identity not in batch:continue
            found.add(identity);value=field_value(row,key);types[type(value).__name__]+=1
            name=text(value)
            if name and name!=identity:names[identity]=name
        done.update(found)
        return found

    def compatible(error):
        return error.get('业务码')=='2040016' and error.get('HTTP状态') not in (401,403,429)

    def notify():
        nonlocal last_notice
        if progress and (len(done)-last_notice>=20 or len(done)==len(missing)):
            last_notice=len(done)
            progress(len(done),'正在补齐客户名称：已核对'+str(len(done))+'/'+str(len(missing))+'个客户')

    # Short batches avoid large query URLs. A rejected IN query must not erase
    # all names: use equality OR groups, then the exact single-ID query that the
    # local diagnostic verifies. Never retry HTTP authorization/rate-limit errors.
    for start in range(0,len(missing),20):
        pending=missing[start:start+20]
        while pending and time.monotonic()<deadline:
            info['读取批次数']+=1
            rows,error=fetch(pending,strategy)
            if len(pending)==1:info['单条等值请求数']+=1
            if error:
                if not compatible(error) or len(pending)==1:
                    info.update(error)
                    if not compatible(error):pending=[]
                    else:fallback=True
                    break
                if strategy=='in':
                    info['批量回退路径'].append('IN被拒绝，改用OR等值组');strategy='or';continue
                info['批量回退路径'].append('OR被拒绝，改用逐条等值');fallback=True;break
            found=accept(pending,rows);notify()
            if not found:
                # An empty batch result is not proof that every requested
                # customer is invisible; verify the remaining IDs individually.
                if len(pending)>1:
                    info['批量回退路径'].append('批量未返回记录，逐条等值核对');fallback=True
                else:done.update(pending)
                break
            pending=[identity for identity in pending if identity not in found]
        if fallback or info.get('错误类别') or time.monotonic()>=deadline:break

    if fallback:
        remaining=iter(identity for identity in missing if identity not in done);futures={};stopped=False
        with ThreadPoolExecutor(max_workers=4,thread_name_prefix='crm-account') as executor:
            def submit():
                if time.monotonic()>=deadline:return False
                identity=next(remaining,None)
                if identity is None:return False
                futures[executor.submit(fetch,[identity],'equal')]=identity
                info['读取批次数']+=1;info['单条等值请求数']+=1
                return True
            for _ in range(4):submit()
            while futures and not stopped:
                completed,_=wait(futures,timeout=max(0,deadline-time.monotonic()),return_when=FIRST_COMPLETED)
                if not completed:break
                for future in completed:
                    identity=futures.pop(future);rows,error=future.result()
                    if error:
                        info['单条读取失败数']=info.get('单条读取失败数',0)+1
                        if error.get('HTTP状态') in (401,403,429) or error.get('错误类别') in ('接口超时','本机授权无效或过期','需要本机Windows授权环境'):
                            info.update(error);stopped=True
                    else:accept([identity],rows)
                    done.add(identity);notify()
                    if not stopped:submit()
            for future in futures:future.cancel()
        if all(identity in names for identity in missing):
            for label in ('错误类别','HTTP状态','业务码'):info.pop(label,None)
    unresolved=sum(identity not in names for identity in missing)
    if unresolved and time.monotonic()>=deadline:info['达到读取时间预算']=True
    info.update(名称值类型=dict(types),已补齐数=len(missing)-unresolved,未补齐数=unresolved,
                最终状态='全部补齐' if not unresolved else '部分补齐' if unresolved<len(missing) else '未补齐')
    return names,info
