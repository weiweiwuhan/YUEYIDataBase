"""Export anonymised local CRM fixtures and replay without Windows, CRM or AI access.

Export keeps schema, date encodings, enum codes and grouping cardinalities. Actual
customer/order/person IDs, text and monetary values are replaced. Exported dates,
field names, enum labels and volume distributions remain: inspect before sharing.
No files are uploaded; generated bundles are ignored by Git.
"""
from aoi.paths import PROJECT_ROOT
import argparse
import asyncio
from decimal import Decimal,InvalidOperation
import json
import os
import platform
from importlib.metadata import version,PackageNotFoundError
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
from unittest.mock import patch

ENUM_LABELS={'活动记录类型','活动类型','审批状态','审批结果','订单状态','合同状态','币种','货币','工单状态','业务类型','工单类型','工单类型（售后）','工单类型(售后)','售后问题类型','故障类型','问题类型'}
SAFE_ENUM={'审批通过','审批中','已审批','已批准','审核通过','已通过','未提交','待提交','待审批','撤回','驳回','已驳回','审批拒绝','审批不通过','已取消','取消','正常','有效','已生效','未生效','待生效','执行中','已完成','已签约','生效','履行中','已履行','未取消','未作废','作废','已作废','待指派','待分配','待处理','处理中','未审批','未完结','已关闭','已结案','已完工','CNY','人民币','人民币元','RMB','USD','EUR','售后','客户拜访','交机验机','Approved','approved'}
FIELD_KEYS=('propertyname','apiKey','apikey','apiName','name')
OPTION_KEYS=('options','selectitem','selectitems','picklistvalues','enumvalues','values')


def field_key(field):
    return next((field.get(k) for k in FIELD_KEYS if isinstance(field.get(k),str) and re.fullmatch('[A-Za-z_][A-Za-z0-9_]*',field[k])),None)


def reference_metadata(value):
    if isinstance(value,list):return [reference_metadata(v) for v in value]
    if isinstance(value,str):return value if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*|[0-9]{1,40}',value) or value in ('客户','售前项目','销售线索') else '未知对象'
    if isinstance(value,dict):return {k:reference_metadata(v) for k,v in value.items() if k in ('apiKey','name','label','entityApiKey','id','objectApiKey','objectLabel')}
    return value if isinstance(value,(int,bool)) or value is None else '未知对象'


def metadata_snapshot(payload,projection):
    nodes=[payload]
    for _ in range(3):
        for node in list(nodes):
            for key in ('data','result','schema','description'):
                child=node.get(key)
                if isinstance(child,dict) and not any(child is n for n in nodes):nodes.append(child)
    schema=next((node for node in nodes if isinstance(node.get('fields'),list)),{'fields':[]})
    fields=[]
    for field in schema['fields']:
        if not isinstance(field,dict) or field_key(field) not in projection:continue
        minimal={k:v for k,v in field.items() if k in (*FIELD_KEYS,'label','enabled','queryable','type','dataType') and isinstance(v,(str,bool,int))}
        for key,value in field.items():
            if key.replace('_','').casefold() in OPTION_KEYS and (field.get('label') in ENUM_LABELS or field_key(field) in ('caseStatus','entityType')):minimal[key]=value
        for key in ('referenceTo','referTo','referencedObjects','referenceObjects','refObjects'):
            if key in field:minimal[key]=reference_metadata(field[key])
        fields.append(minimal)
    return {'fields':fields}


def safe_enum(value,aliases=None):
    aliases=aliases if aliases is not None else {}
    if isinstance(value,dict):
        return {k:safe_enum(v,aliases) for k,v in value.items() if k in ('id','value','code','entityTypeId','label','name','displayName','text') or re.fullmatch(r'\d{1,40}',str(k))}
    if isinstance(value,list):return [safe_enum(v,aliases) for v in value]
    if value is None or isinstance(value,(bool,int,float)):return value
    text=str(value)
    if text in SAFE_ENUM or re.fullmatch(r'\d{1,40}',text):return text
    if text not in aliases:aliases[text]='枚举样本'+str(len(aliases)+1)
    return aliases[text]


def export_bundle(root,source_index=None):
    files=sorted((root/'private_crm'/'cache').rglob('*.sqlite3'))
    if source_index is not None:
        if not 1<=source_index<=len(files):raise ValueError('缓存序号无效')
        files=[files[source_index-1]]
    if not files:raise ValueError('未找到缓存；请在网页成功查询一次，或用 --data-dir 指定实际AOI_DATA')
    bundle={'format':'crm-replay-v1','synthetic_amounts':True,'notice':'客户/订单/员工标识、金额和正文已替换；日期、字段与业务枚举及数量分布仍保留。无Token、Secret或本机路径。','sources':[]}
    dependencies={}
    for package in ('mcp','requests','keyring'):
        try:dependencies[package]=version(package)
        except PackageNotFoundError:dependencies[package]='未安装'
    bundle['export_environment']={'python':platform.python_version(),'system':platform.system(),'dependencies':dependencies,'说明':'导出工具运行环境，不保证与单独配置的MCP解释器一致；不包含主机名、用户名或路径'}
    identity={};enum_aliases={}
    def reference(category,value):
        if value is None or value=='' or isinstance(value,bool):return value
        if isinstance(value,list):return [reference(category,v) for v in value]
        if isinstance(value,dict):
            result={k:reference(category,v) for k,v in value.items() if k in ('id','value')}
            for key in ('name','label','displayName'):
                if key in value:result[key]='样本'+category+reference('文字',str(value[key]))
            return result
        token=(category,str(value))
        if token not in identity:identity[token]=str(900000+len(identity))
        key=identity[token]
        if isinstance(value,float):return 0.5  # Keep a malformed reference malformed.
        if isinstance(value,str) and not value.isdigit():return '样本'+category+key
        return int(key) if isinstance(value,int) else key
    for path in files:
        with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as db:
            state_row=db.execute('SELECT body FROM state WHERE id=1').fetchone()
            state=json.loads(state_row[0]) if state_row else {}
            metadata=state.get('metadata')
            if not metadata or not metadata.get('fields'):
                if source_index is not None:raise ValueError('此缓存尚无字段快照。更新后在网页查询一次，再导出；无需输入凭据')
                continue
            source=state.get('object') or ('serviceCase' if path.name.startswith('serviceCase-') else 'order')
            rows=[json.loads(body) for body, in db.execute('SELECT body FROM rows')]
        labels={field_key(f):f.get('label','') for f in metadata['fields']}
        clean=[]
        for index,row in enumerate(rows):
            item={}
            for key,value in row.items():
                label=labels.get(key,'');lower=key.casefold()
                if key=='id':item[key]=reference(source,value)
                elif label in ENUM_LABELS or key in ('caseStatus','entityType'):item[key]=safe_enum(value,enum_aliases)
                elif any(v in label for v in ('时间','日期')) or lower in ('createdat','updatedat','modifiedat'):

                    from aoi.crm.dates import date_ms
                    try:
                        if value is not None:date_ms(value)
                        item[key]={k:v for k,v in value.items() if k in ('value','timestamp','$date')} if isinstance(value,dict) else value
                    except ValueError:item[key]='无效日期'
                elif label in ('工单描述','售后问题描述','问题描述','故障描述') or key=='caseDescription':
                    from aoi.crm.case_analytics import clean_text
                    item[key]=reference('问题文本',clean_text(value)) if isinstance(value,str) else None
                elif label in ('来自','关联记录','关联对象','关联事项'):
                    from types import SimpleNamespace
                    from aoi.crm.activity import bindings
                    def numeric(v):
                        v=v.get('id') if isinstance(v,dict) else v
                        return str(v) if isinstance(v,(str,int)) and re.fullmatch('[1-9][0-9]{0,39}',str(v)) else None
                    definition=next((f for f in metadata['fields'] if field_key(f)==key),{})
                    links=bindings(value,SimpleNamespace(numeric_id=numeric),definition)
                    replaced=[{'id':reference(link['关联类型'],link['关联ID']),'name':'['+link['关联类型']+']'+reference('关联名称',link['关联名称']),'objectLabel':link['关联类型']} for link in links]
                    item[key]=replaced if isinstance(value,list) else replaced[0] if replaced else {'name':'未解析来源'}
                elif '客户' in label or key=='caseAccountId':item[key]=reference('客户',value)
                elif any(v in label for v in ('处理人','服务人员','维修人员','业务员','销售员','销售人员','创建人','负责人','所有者','发布人')):item[key]=reference('员工',value)
                elif label in ('售前项目','售前项目名称','关联售前项目'):item[key]=reference('售前项目',value)
                elif label in ('机型','设备型号','机器型号'):item[key]=reference('机型',value)
                elif '金额' in label or any(v in label for v in ('数量','台数')):
                    if value is None or isinstance(value,bool):item[key]=value
                    else:
                        try:
                            if not re.fullmatch(r'-?\d+(?:\.\d+)?',str(value)):raise ValueError('invalid format')
                            number=Decimal(str(value))
                            if abs(number)>=Decimal('1e18'):synthetic=10**19
                            elif any(v in label for v in ('数量','台数')):synthetic=0 if number==0 else -2 if number<0 else 1.5 if number!=number.to_integral_value() else 2
                            else:synthetic=(1000+index%97*10)*(1 if number>0 else -1 if number<0 else 0)
                            item[key]=str(synthetic) if isinstance(value,str) else float(synthetic) if isinstance(value,float) else synthetic
                        except (InvalidOperation,ValueError):item[key]='无效数值'
                elif value is None:item[key]=None
                else:item[key]='样本文本'+str(index)
            clean.append(item)
        safe_fields=[]
        for field in metadata['fields']:
            field=dict(field)
            for key in list(field):
                if key.replace('_','').casefold() in OPTION_KEYS:field[key]=safe_enum(field[key],enum_aliases)
            for type_key in ('type','dataType'):
                if type_key in field:
                    text=str(field[type_key]).casefold()
                    field[type_key]='reference' if 'ref' in text or 'lookup' in text else text if text in ('string','text','number','integer','decimal','currency','date','datetime','boolean','enum','select') else 'unknown'
            safe_fields.append(field)
        bundle['sources'].append({'object':source,'metadata':{'fields':safe_fields},'rows':clean,'snapshot_time':state.get('sync',0)})
    if not bundle['sources']:raise ValueError('缓存尚无字段快照。更新代码并在网页查询一次后重试导出')
    latest={}
    for source in bundle['sources']:
        if source['object'] not in latest or source['snapshot_time']>=latest[source['object']]['snapshot_time']:latest[source['object']]=source
    bundle['sources']=list(latest.values())
    for source in bundle['sources']:source.pop('snapshot_time',None)
    saved=root/'private_crm'/'settings.json'
    if saved.is_file():
        settings=json.loads(saved.read_text('utf-8'));ids=settings.get('aftersales_type_ids',[])
    else:ids=os.environ.get('AOI_CRM_AFTERSALES_TYPE_IDS','').split(',')
    bundle['aftersales_type_ids']=[str(value) for value in ids if re.fullmatch('[1-9][0-9]{0,39}',str(value))]
    return bundle


def run_bundle(bundle,question,page_size=20):
    if bundle.get('format')!='crm-replay-v1' or not 1<=page_size<=100:raise ValueError('回放包格式或分页大小无效')
    import aoi.crm.server as api
    from aoi.crm.service import CRMService
    from aoi.crm.order_cache import matches
    from aoi.crm.dates import field_value
    sources=bundle['sources'];objects={}
    for source in sources:
        if source['object'] not in ('order','serviceCase','activityrecord'):raise ValueError('不支持的回放对象')
        if source['object'] in objects:raise ValueError('发现多个同对象授权缓存，请用 --source-index 指定需要导出的缓存序号，避免混用')
        objects[source['object']]=source
    accounts={}
    for source in sources:
        labels={field_key(f):f.get('label','') for f in source['metadata']['fields']}
        for row in source['rows']:
            for key,value in row.items():
                if labels.get(key) in ('客户','客户名称') or key=='caseAccountId':
                    key_id=api.numeric_id(value)
                    if key_id:accounts[key_id]={'id':key_id,'accountName':'样本客户'+key_id}
    calls=[]
    def query(name,fields,conditions=(),limit=100):
        rows=list(accounts.values()) if name=='account' else objects[name]['rows']
        def match(row):
            for condition in conditions:
                text=re.fullmatch(r"accountName (=|like) '([^']*)'",condition) if name=='account' else None
                if text:
                    if text[1]=='=' and row.get('accountName')!=text[2]:return False
                    if text[1]=='like' and not row.get('accountName','').startswith(text[2].removesuffix('%')):return False
                elif not matches(row,[condition]):return False
            return True
        selected=[r for r in rows if match(r)]
        selected.sort(key=lambda r:int(r['id']),reverse=True)
        return [{key:field_value(row,key) for key in fields} for row in selected[:min(limit,page_size)]]
    def get(path,params=None):
        if path=='/rest/data/v2.0/xobjects/account/description':
            return {'data':{'fields':[{'name':'id','label':'内部ID'},{'name':'accountName','label':'客户名称'}]}}
        match=re.fullmatch('/rest/data/v2.0/xobjects/(order|serviceCase|activityrecord)/description',path)
        if not match:raise ValueError('离线回放禁止访问未登记接口')
        return {'data':objects[match[1]]['metadata']}
    def caller(name,args):
        calls.append({'tool':name,'arguments':args})
        target=getattr(api,name)
        result=target(**args)
        return asyncio.run(result) if asyncio.iscoroutine(result) else result
    def no_ai(messages):raise AssertionError('离线回放禁止调用外部AI')
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'AOI_RAG_API_KEY':'','AOI_RAG_LOCAL':'0','AOI_CRM_CACHE_DIR':tmp,'AOI_CRM_CACHE_RUN':'replay','AOI_CRM_CACHE_FORCE_FULL':'0','AOI_CRM_CACHE_REFRESH':'0'}),patch.object(api,'query',query),patch.object(api,'crm_get',get),patch.object(api,'load_token',return_value='synthetic-replay-token'),patch.object(api,'AFTERSALES_TYPE_IDS',tuple(bundle.get('aftersales_type_ids',[]))):
        service=CRMService(tmp,caller=caller,generator=no_ai)
        result=service.query({'id':1,'username':'fixture','role':'admin'},{'question':question,'domain':'contracts'})
    return {'calls':calls,'result':result}


def check_local(data_dir,question):
    """Run the real configured local MCP path; report no record-level values."""
    from aoi.crm.service import CRMService
    service=CRMService(data_dir)
    calls=[]
    def caller(name,args):
        calls.append({'tool':name,'start_year':args.get('start_year'),'end_year':args.get('end_year'),'month':args.get('month')})
        return service._call(name,args)
    service.caller=caller
    service.type_context.progress=lambda message:print(message,file=sys.stderr)
    result=service.query({'id':1,'username':'local-diagnostic','role':'admin'},{'question':question,'domain':'contracts'})
    data=result.get('data',{})
    from aoi.crm.periods import annual_monthly
    check=None
    if annual_monthly(question):
        expected={f'{y:04d}-{m:02d}' for y in range(calls[0]['start_year'],calls[0]['end_year']+1) for m in range(1,13)} if len(calls)==1 and calls[0]['start_year'] is not None else set()
        check=bool(expected) and len(calls)==1 and calls[0]['tool']=='analyze_orders' and calls[0]['month'] is None and {r['月份'] for r in data.get('月度业绩',[])}==expected and data.get('完整扫描') is True and data.get('扫描订单数',0)>0
    from aoi.crm.service import configuration
    import ast
    configured_version='未识别'
    try:
        script,_,_=configuration()
        if Path(script).resolve()==(PROJECT_ROOT/'crm_service_mcp.py').resolve():script=PROJECT_ROOT/'aoi/crm/server.py'
        tree=ast.parse(Path(script).read_text('utf-8'))
        for node in tree.body:
            if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='MCP_SCRIPT_VERSION' for t in node.targets) and isinstance(node.value,ast.Constant) and re.fullmatch(r'\d+\.\d+\.\d+',str(node.value.value)):configured_version=node.value.value
    except (OSError,ValueError,SyntaxError):pass
    return {'全年分月链路检查':check,'检查说明':'只验证全年范围、完整月份及扫描；审批币种等业务核实见业绩可确认字段','配置脚本标注版本':configured_version,'导出工具Python版本':platform.python_version(),'版本':json.loads((PROJECT_ROOT/'version.json').read_text('utf-8'))['version'],
            '模式':result.get('mode'),'范围说明':result.get('scope'),'实际工具调用':calls,'期间':data.get('期间'),
            '完整扫描':data.get('完整扫描'),'扫描订单数':data.get('扫描订单数'),'扫描工单数':data.get('扫描工单数'),'匹配工单数':data.get('匹配工单数'),'来源对象':data.get('来源对象'),'工单月份列表':data.get('月份列表',[]),'问题描述字段':data.get('问题资料',{}).get('描述字段'),'有描述工单数':data.get('问题资料',{}).get('有描述工单数'),'扫描活动数':data.get('扫描活动数'),'匹配活动数':data.get('匹配活动数'),'未解析关联数':data.get('未解析客户或项目关联数'),'活动字段待确认':data.get('需要确认活动字段',False),
            '月度行数':len(data.get('月度业绩',[])),'返回月份':[r['月份'] for r in data.get('月度业绩',[])],
            '业绩可确认':data.get('业绩可确认'),'需要确认字段':bool(data.get('需要确认工单字段') or data.get('需要确认合同字段')),
            '日期校验失败':data.get('日期校验失败',False),'缓存记录数':data.get('缓存状态',{}).get('缓存记录数'),'缓存命中':data.get('缓存状态',{}).get('命中缓存'),'同步方式':data.get('缓存状态',{}).get('同步方式'),'缓存原因':data.get('缓存状态',{}).get('原因'),'阶段耗时':result.get('timings')}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    export=commands.add_parser('export');export.add_argument('--data-dir',type=Path,default=Path(os.environ.get('AOI_DATA',PROJECT_ROOT/'data')));export.add_argument('--output',type=Path,default=Path('crm_replay.json'));export.add_argument('--source-index',type=int)
    run=commands.add_parser('run');run.add_argument('bundle',type=Path);run.add_argument('--question',default='2026年业绩总结 每个月销售额多少');run.add_argument('--page-size',type=int,default=20)
    local=commands.add_parser('check-local');local.add_argument('--data-dir',type=Path,default=Path(os.environ.get('AOI_DATA',PROJECT_ROOT/'data')));local.add_argument('--question',default='2026年业绩总结 每个月销售额多少')
    args=parser.parse_args(argv)
    try:
        if args.command=='export':
            bundle=export_bundle(args.data_dir,args.source_index)
            if not bundle['sources']:raise ValueError('缓存序号无效')
            with args.output.open('x',encoding='utf-8') as output:json.dump(bundle,output,ensure_ascii=False,indent=2)
            print('已生成脱敏回放包：'+str(args.output)+'；记录数 '+str(sum(len(s['rows']) for s in bundle['sources']))+'。请检查后自行决定是否发送；不会自动上传。')
        elif args.command=='check-local':
            report=check_local(args.data_dir,args.question)
            print(json.dumps(report,ensure_ascii=False,indent=2))
            if report['全年分月链路检查'] is False:return 2
        else:
            result=run_bundle(json.loads(args.bundle.read_text('utf-8')),args.question,args.page_size)
            print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0
    except sqlite3.Error:
        print('操作未完成：本地缓存结构无法读取，未输出原始内容');return 1
    except (ValueError,OSError,KeyError,IndexError) as exc:
        print('操作未完成：'+str(exc));return 1


if __name__=='__main__':raise SystemExit(main())
