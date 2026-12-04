"""Check account visibility and activity references without printing private values."""
from aoi.paths import PROJECT_ROOT
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from aoi.crm.accounts import failure,field_key,fields,schema,text
from aoi.crm.dates import field_value


def shape(value,depth=0):
    result={'type':type(value).__name__}
    if depth>=3:return result
    if isinstance(value,dict):result['fields']={key:shape(child,depth+1) for key,child in list(value.items())[:12] if isinstance(key,str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}',key)}
    if isinstance(value,list) and value:result['item']=shape(value[0],depth+1)
    return result


def probe(api,customer_id,activity_id=None,activity_code=None):
    result={'配置脚本版本':getattr(api,'MCP_SCRIPT_VERSION','未标注'),'检查对象':'account','客户ID已提供':True,'客户名称可读取':False}
    try:
        api.load_token();result['本机授权有效']=True
    except RuntimeError as exc:return {**result,'本机授权有效':False,**failure(exc)}
    try:
        rows=api.query('account',('id',),['id = '+customer_id],limit=1)
        result['仅ID读取']={'接口成功':True,'返回记录数':len(rows),'目标客户匹配':any(api.numeric_id(field_value(row,'id'))==customer_id for row in rows)}
    except RuntimeError as exc:result['仅ID读取']={'接口成功':False,**failure(exc)}
    try:
        key,details=schema(api);result['客户字段检查']=details
        rows=api.query('account',('id',key),['id = '+customer_id],limit=1)
        matched=[row for row in rows if api.numeric_id(field_value(row,'id'))==customer_id]
        result['带名称字段读取']={'接口成功':True,'返回记录数':len(rows),'目标客户匹配':bool(matched),'名称值结构':[shape(field_value(row,key)) for row in matched]}
        result['客户名称可读取']=any(bool(text(field_value(row,key))) for row in matched)
    except (RuntimeError,ValueError) as exc:result['带名称字段读取']={'接口成功':False,**failure(exc)}
    if activity_id or activity_code:
        try:
            from aoi.crm.activity import bindings
            payload=api.crm_get('/rest/data/v2.0/xobjects/activityrecord/description')
            labels={'来自','关联记录','关联对象','关联事项','客户名称','客户','所属客户','售前项目','售前项目名称','关联售前项目'}
            definitions={field_key(f):f for f in fields(payload) if isinstance(f,dict) and field_key(f) and f.get('label') in labels and f.get('enabled') is not False and f.get('queryable') is not False}
            if not definitions:result['活动关联检查']={'关联字段已识别':False}
            else:
                condition='id = '+activity_id if activity_id else None
                if activity_code:
                    codes={field_key(f) for f in fields(payload) if isinstance(f,dict) and field_key(f) and f.get('label') in ('数据编码','活动编号','活动记录编号') and f.get('enabled') is not False and f.get('queryable') is not False}
                    if len(codes)!=1:
                        result['活动关联检查']={'关联字段已识别':True,'活动编码字段待确认':True}
                        return result
                    condition=next(iter(codes))+" = '"+activity_code+"'"
                rows=api.query('activityrecord',('id',*definitions),[condition],limit=2)
                if len(rows)!=1:
                    result['活动关联检查']={'关联字段已识别':True,'读取活动数':len(rows),'活动未唯一定位':True}
                    return result
                checked=[]
                for row in rows:
                    if activity_id and api.numeric_id(field_value(row,'id'))!=activity_id:continue
                    for key,definition in definitions.items():
                        label=definition['label'];category='客户' if label in ('客户名称','客户','所属客户') else '售前项目' if label in ('售前项目','售前项目名称','关联售前项目') else None
                        value=field_value(row,key);links=bindings(value,api,{'referenceTo':[category]} if category else definition)
                        compound_match=None
                        if isinstance(value,dict):
                            parts=[value[k] for k in value if isinstance(k,str) and k.endswith('_data') and k[:-5] in value]
                            if len(parts)==1:compound_match=api.numeric_id(parts[0])==customer_id
                        entry={'字段':key,'标签':label,'值结构':shape(value),'已解析关联类型':sorted({link['关联类型'] for link in links}),'关联到输入客户':any(link['关联类型']=='客户' and link['关联ID']==customer_id for link in links)}
                        if compound_match is not None:entry['复合目标记录ID匹配输入客户']=compound_match
                        checked.append(entry)
                result['活动关联检查']={'关联字段已识别':True,'读取活动数':len(rows),'关联字段检查':checked}
        except (RuntimeError,ValueError) as exc:result['活动关联检查']={'接口成功':False,**failure(exc)}
    else:result['活动关联检查']='未指定活动ID；本次先检查客户名称读取链路'
    result['输出说明']='仅含字段、类型、数量和是否匹配；不含客户名称、输入ID、活动正文、Token或Secret。网页可见不代表开放API授权账号可见。'
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--customer-id',required=True,help='CRM客户详情地址中的数字recordId')
    activity=parser.add_mutually_exclusive_group()
    activity.add_argument('--activity-id',help='可选，同一客户下一条活动的数字内部ID')
    activity.add_argument('--activity-code',help='可选，活动界面显示的数据编码；由真实元数据识别编码字段')
    parser.add_argument('--_probe',action='store_true',help=argparse.SUPPRESS)
    parser.add_argument('--_script',help=argparse.SUPPRESS)
    args=parser.parse_args(argv)
    for value in (args.customer_id,args.activity_id):
        if value is not None and not re.fullmatch(r'[1-9][0-9]{0,39}',value):parser.error('记录ID须为正整数字符串')
    if args.activity_code and not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',args.activity_code):parser.error('活动编码仅允许字母、数字、下划线和短横线')
    if args._probe:
        try:
            spec=importlib.util.spec_from_file_location('crm_link_probe_server',args._script)
            api=importlib.util.module_from_spec(spec);sys.modules[spec.name]=api;spec.loader.exec_module(api);api=sys.modules.get(spec.name,api)
            result=probe(api,args.customer_id,args.activity_id,args.activity_code)
        except Exception as exc:result={'诊断完成':False,**failure(exc)}
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0 if result.get('客户名称可读取') else 2
    try:
        from aoi.crm.service import configuration
        script,python,_=configuration()
        cmd=[python,str(PROJECT_ROOT/'manage.py'),'diagnose-crm-links','--_probe','--_script',script,'--customer-id',args.customer_id]
        if args.activity_id:cmd+=['--activity-id',args.activity_id]
        if args.activity_code:cmd+=['--activity-code',args.activity_code]
        env={k:v for k,v in os.environ.items() if not k.startswith('AOI_RAG_')};env.update(PYTHONIOENCODING='utf-8',PYTHONUTF8='1')
        completed=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=120,env=env)
        result=json.loads(completed.stdout)
    except Exception as exc:
        print(json.dumps({'诊断完成':False,**failure(exc)},ensure_ascii=False));return 1
    print(json.dumps(result,ensure_ascii=False,indent=2));return completed.returncode


if __name__=='__main__':raise SystemExit(main())
