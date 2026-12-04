"""Read activityrecord with explicit customer/project relations, never title joins."""
from collections import Counter,defaultdict
from datetime import datetime,timedelta
import os
import json
import re
import time
from aoi.crm.dates import date_ms,date_iso,field_value
from aoi.crm.case_analytics import clean_text


def kind(value):
    text=str(value or '').strip()
    return '客户' if text in ('account','customer','客户') else '售前项目' if text in ('售前项目','presalesProject','presaleProject','preSalesProject') else None


def bindings(value,api,definition=None):
    """Decode polymorphic type + record ID. A display name alone is insufficient."""
    definition=definition or {}
    declared={};unknown_target=False
    for key in ('referenceTo','referTo','referencedObjects','referenceObjects','refObjects'):
        options=definition.get(key,[])
        if not isinstance(options,list):options=[options]
        for option in options:
            if isinstance(option,str):
                if kind(option):declared[option]=kind(option)
                else:unknown_target=True
            elif isinstance(option,dict):
                label=next((kind(option.get(k)) for k in ('label','name','objectLabel') if kind(option.get(k))),None)
                if label:
                    for k in ('apiKey','name','entityApiKey','id'):
                        if option.get(k) is not None:declared[str(option[k])]=label
                else:unknown_target=True
    if isinstance(value,list):
        return [entry for child in value for entry in bindings(child,api,definition)]
    if isinstance(value,dict):
        # Observed CRM compound layout: <field>_data is the target record,
        # <field> is the object discriminator. The latter is never a record ID.
        pairs=[key[:-5] for key in value if isinstance(key,str) and key.endswith('_data') and key[:-5] in value]
        if len(pairs)==1:
            stem=pairs[0]
            existing=api.numeric_id(value.get('id'));actual=api.numeric_id(value[stem+'_data'])
            if existing and actual and existing!=actual:return []
            value={**value,'id':value[stem+'_data'],'entityType':value[stem]}
        nested=value.get('value') if isinstance(value.get('value'),dict) else value.get('record') if isinstance(value.get('record'),dict) else {}
        target={**nested,**{k:v for k,v in value.items() if k not in ('value','record')}}
        label=str(target.get('name') or target.get('label') or target.get('displayName') or (target.get('value') if isinstance(target.get('value'),str) and not target['value'].isdigit() else '') or '')
        record_id=next((api.numeric_id(target.get(k)) for k in ('id','dataId','recordId','targetId','value') if api.numeric_id(target.get(k))),None)
        clues=[target.get(k) for k in ('entityApiKey','objectApiKey','objectApiName','objectLabel','entityLabel','entityName','objectType','type','entityType','entityId','entityTypeId')]
        clues=[part for clue in clues for part in ([clue.get(k) for k in ('apiKey','name','label','id')] if isinstance(clue,dict) else [clue])]
        target_kind=next((kind(c) or declared.get(str(c)) for c in clues if kind(c) or declared.get(str(c))),None)
        fixed_kind=next(iter(declared.values())) if declared and not unknown_target and len(set(declared.values()))==1 else None
        if fixed_kind and target_kind and fixed_kind!=target_kind:return []
        target_kind=target_kind or fixed_kind
        marker=re.match(r'^\[(客户|售前项目)\]\s*(.*)',label)
        if marker:
            if target_kind and target_kind!=marker[1]:return []
            target_kind=marker[1];label=marker[2]
        if not target_kind and declared and not unknown_target and len(set(declared.values()))==1:target_kind=next(iter(declared.values()))
        return [{'关联类型':target_kind,'关联ID':record_id,'关联名称':label or record_id}] if target_kind and record_id and record_id!='0' else []
    record_id=api.numeric_id(value)
    return [{'关联类型':next(iter(set(declared.values()))),'关联ID':record_id,'关联名称':record_id}] if record_id and record_id!='0' and not unknown_target and len(set(declared.values()))==1 else []


def analyze(api,months=None,period='',customer_name='',project_name='',progress=None,customer_id='',project_id=''):
    months=sorted(set(months or []))
    if len(months)>36 or any(not isinstance(m,str) or not re.fullmatch(r'20\d{2}-(0[1-9]|1[0-2])',m) for m in months):raise ValueError('活动月份须为YYYY-MM，最多36个月')
    if period not in ('','this_week','last_week'):raise ValueError('活动时间范围无效')
    if any(not isinstance(v,str) or len(v)>100 for v in (customer_name,project_name)):raise ValueError('客户或项目筛选无效')
    payload=api.crm_get('/rest/data/v2.0/xobjects/activityrecord/description')
    nodes=[payload]
    for _ in range(3):
        for node in list(nodes):
            for key in ('data','result','schema','description'):
                child=node.get(key)
                if isinstance(child,dict) and not any(child is n for n in nodes):nodes.append(child)
    schema=next((n for n in nodes if isinstance(n.get('fields'),list)),None)
    if schema is None:return {'需要确认活动字段':True,'说明':'未读取到activityrecord字段定义，请核对活动记录API权限'}
    definitions={};labels=defaultdict(set)
    for f in schema['fields']:
        if not isinstance(f,dict) or f.get('enabled') is False or f.get('queryable') is False:continue
        key=next((f.get(k) for k in ('propertyname','apiKey','apikey','apiName','name') if isinstance(f.get(k),str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',f[k])),None)
        if key:definitions[key]=f;labels[str(f.get('label','')).strip()].add(key)
    aliases={'内容':('活动记录内容','活动内容','记录内容','活动描述','内容'),'创建时间':('创建日期','创建时间'),'修改时间':('修改日期','修改时间','最后修改时间'),
             '发布人':('发布人','创建人'),'来自':('来自','关联记录','关联对象','关联事项'),'客户':('客户名称','客户','所属客户'),'售前项目':('售前项目','售前项目名称','关联售前项目'),'活动类型':('活动记录类型','活动类型')}
    fields={}
    for display,names in aliases.items():
        for label in names:
            matches=labels.get(label,set())
            if len(matches)>1:
                preferred={key for key in matches if key.endswith('_compound')} if display=='来自' else {key for key in matches if not key.endswith('_compound')}
                if len(preferred)==1:matches=preferred
            if len(matches)==1:fields[display]=next(iter(matches));break
    if 'createdAt' in definitions:fields['创建时间']='createdAt'
    if not all(k in fields for k in ('内容','创建时间')) or not any(k in fields for k in ('来自','客户','售前项目')):
        return {'需要确认活动字段':True,'说明':'活动正文、创建时间或客户/售前项目关联字段尚未唯一识别；未执行猜测查询','已识别字段':fields,'可用字段标签':list(labels)}
    for ref in (customer_id,project_id):
        if ref and (not api.numeric_id(ref) or api.numeric_id(ref)=='0'):raise ValueError('客户或项目ID必须为有效数字ID')
    conditions=[];bounds=None
    if months:
        begin=datetime.strptime(months[0],'%Y-%m').replace(tzinfo=api.TZ);last=datetime.strptime(months[-1],'%Y-%m').replace(tzinfo=api.TZ)
        end=last.replace(year=last.year+1,month=1) if last.month==12 else last.replace(month=last.month+1)
        bounds=(int(begin.timestamp()*1000),int(end.timestamp()*1000))
    elif period:
        now=datetime.now(api.TZ);begin=(now-timedelta(days=now.weekday())).replace(hour=0,minute=0,second=0,microsecond=0)
        if period=='last_week':begin-=timedelta(days=7)
        bounds=(int(begin.timestamp()*1000),int((begin+timedelta(days=7)).timestamp()*1000))
    if bounds:conditions=[f"{fields['创建时间']} >= {bounds[0]}",f"{fields['创建时间']} < {bounds[1]}"]
    if customer_name and not customer_id:
        customer_id,_,choices=api.resolve_customer(customer_name)
        if not customer_id:return {'需要确认客户':True,'候选客户':choices}
    matched=[];matched_total=0;groups=Counter();names={};raw=0;unbound=0;missing_text=0;cursor=None;seen=set();complete=False;cache_info={};deadline=time.monotonic()+1200
    month_scans=Counter();month_matches=Counter()
    for page_number in range(20000):
        if time.monotonic()>deadline:break
        projection=tuple(dict.fromkeys(('id',*fields.values())));where=api.page_conditions(conditions,cursor)
        if os.environ.get('AOI_CRM_CACHE_DIR'):
            from aoi.crm.order_cache import read
            try:rows,cache_info=read(os.environ['AOI_CRM_CACHE_DIR'],api.load_token(),projection,fields.get('修改时间'),api.query,where,100,progress=progress,object_name='activityrecord',metadata=payload)
            except ValueError as exc:return {'日期校验失败':True,'完整扫描':False,'说明':str(exc)}
        else:rows=api.query('activityrecord',projection,where,100)
        if not rows:complete=True;break
        for row in rows:
            identity=api.numeric_id(field_value(row,'id'))
            if not identity or identity in seen or cursor and int(identity)>=int(cursor):raise RuntimeError('活动记录游标或ID异常，已停止')
            seen.add(identity);raw+=1
            try:created=date_ms(field_value(row,fields['创建时间']))
            except ValueError:return {'日期校验失败':True,'完整扫描':False,'说明':'活动记录创建时间无法解析'}
            if bounds and not bounds[0]<=created<bounds[1]:return {'日期校验失败':True,'完整扫描':False,'说明':'活动记录API返回了查询期间之外的数据'}
            row_month=date_iso(created)[:7]
            if months and row_month not in months:continue
            month_scans[row_month]+=1
            links=[]
            for display in ('客户','售前项目','来自'):
                if display not in fields:continue
                definition=definitions[fields[display]]
                if display in ('客户','售前项目'):definition={'referenceTo':[display]}
                links.extend(bindings(field_value(row,fields[display]),api,definition))
            links=list({(r['关联类型'],r['关联ID']):r for r in links}.values())
            if not links:unbound+=1;continue
            if customer_id and not any(r['关联类型']=='客户' and r['关联ID']==customer_id for r in links):continue
            if project_id and not any(r['关联类型']=='售前项目' and r['关联ID']==project_id for r in links):continue
            if project_name and not any(r['关联类型']=='售前项目' and project_name in (r['关联名称'],r['关联ID']) for r in links):continue
            content=clean_text(field_value(row,fields['内容']))
            if not content:missing_text+=1
            for link in links:
                key=(link['关联类型'],link['关联ID']);groups[key]+=1;names[key]=link['关联名称']
            matched_total+=1
            month_matches[row_month]+=1
            entry={'活动ID':identity,'创建时间':date_iso(created),'内容':content[:4000],'内容已截断':len(content)>4000,'发布人':field_value(row,fields.get('发布人')) if fields.get('发布人') else None,'关联对象':links}
            import heapq
            heapq.heappush(matched,(entry['创建时间'],int(identity),entry))
            if len(matched)>5000:heapq.heappop(matched)
        if progress:progress(raw,f'活动记录已读取{raw}条，正在核对客户/售前项目关联')
        cursor=str(min(int(r['id']) for r in rows))
    # Keep the response bounded even when all 5,000 records contain long text.
    # Counts/groups cover the scan; a bounded timeline never claims to be exhaustive.
    ordered=[entry for _,_,entry in sorted(matched,reverse=True)]
    customer_ids=[identity for category,identity in groups if category=='客户']
    from aoi.crm.activity_report import preview
    samples=preview({'活动记录':list(reversed(ordered))})['活动原文样例']
    priority=[link['关联ID'] for row in samples for link in row['关联对象'] if link['关联类型']=='客户']
    customer_ids=list(dict.fromkeys(priority+customer_ids))
    known={identity:names[('客户',identity)] for identity in customer_ids if names[('客户',identity)]!=identity}
    if progress and customer_ids:progress(raw,'正在按客户ID批量核对客户名称')
    options={'known':known}
    if progress:options['progress']=lambda count,message:progress(raw+count,message)
    resolved={**known,**api.customer_names(customer_ids,**options)} if customer_ids else {}
    for identity in customer_ids:
        if resolved.get(identity):names[('客户',identity)]=resolved[identity]
    for entry in ordered:
        for link in entry['关联对象']:
            if link['关联类型']=='客户':
                link['关联名称']=names[('客户',link['关联ID'])]
                link['名称已解析']=link['关联名称']!=link['关联ID']
    unresolved_names=sum(names[('客户',identity)]==identity for identity in customer_ids)
    matched=[];response_size=0
    for entry in ordered:
        response_size+=len(json.dumps(entry))
        if response_size>5_000_000:break
        matched.append(entry)
    matched.reverse()
    return {'来源对象':'activityrecord','月份列表':months,'时间范围':'所选月份' if months else period or '未限定日期','完整扫描':complete,'扫描活动数':raw,'匹配活动数':matched_total,
            '活动类型口径':'全部活动类型；仅按创建时间和明确客户/项目关联筛选，未按售后业务类型过滤',
            '按月活动统计':[{'月份':m,'扫描活动数':month_scans[m],'匹配活动数':month_matches[m]} for m in sorted(set(months) or month_scans)],
            '未解析客户或项目关联数':unbound,'无正文活动数':missing_text,'已识别字段':fields,'缓存状态':cache_info,
            '客户名称完整':unresolved_names==0,'未解析客户名称数':unresolved_names,'客户名称来源':'引用字段及销售易account元数据识别的名称字段；缺失名称批量查询，已查询名称使用私有短期缓存',
            '客户名称解析状态':getattr(api,'customer_name_status',lambda:{})(),
            '客户筛选':customer_name or customer_id,'项目筛选':project_name or project_id,
            '按关联对象汇总':[{'关联类型':kind,'关联ID':identity,'关联名称':names[(kind,identity)],'名称已解析':names[(kind,identity)]!=identity,'活动数':n} for (kind,identity),n in groups.most_common(100)],'关联汇总截断':len(groups)>100,
            '活动记录':matched[:5000],'活动列表截断':matched_total>len(matched),
            '范围说明':'仅活动记录activityrecord的授权可见记录；关联必须有类型和ID，名称文本不能建立项目绑定。客户活动不自动归到该客户的某个项目，销售线索或未解析来源不冒充客户/售前项目。每条活动可明确关联多个对象，分组数之和可能大于活动数。正文为原始事实，不能据此自动确认订单金额、成交或承诺。'}
