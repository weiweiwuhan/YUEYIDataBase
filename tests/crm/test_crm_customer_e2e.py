"""Real stdio MCP + HTTP CRM/LLM fixtures; all records are synthetic.

Reproduces the production discrepancy: single-ID account reads work, IN reads
return business code 2040016. Query planning, account metadata, short pages,
private SQLite caches and generated customer citations use the real code.
"""
from aoi.paths import PROJECT_ROOT
import importlib.util
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
from datetime import datetime,timezone,timedelta
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import parse_qs,urlsplit
from unittest.mock import patch
import unittest


HAS_DEPS=all(importlib.util.find_spec(name) for name in ('mcp','requests'))


@unittest.skipUnless(HAS_DEPS,'optional MCP dependencies')
class CustomerPipeline(unittest.TestCase):
    def test_1153_customers_resolve_through_mcp_after_2040016_and_next_query_uses_cache(self):
        from aoi.crm.service import CRMService
        tz=timezone(timedelta(hours=8));customers={};activities=[]
        for index in range(1153):
            identity=str(1000000000000+index);customers[identity]={'id':identity,'accountName':'合成客户'+str(index)}
            month=10 if index<600 else 11
            activities.append({'id':str(9000000000000+index),'createdAt':int(datetime(2026,month,15,tzinfo=tz).timestamp()*1000),
                               'updatedAt':int(datetime(2026,12,1,tzinfo=tz).timestamp()*1000),'body':'合成样例：样品测试完成，等待客户反馈。',
                               'activityRecordFrom_compound':{'activityRecordFrom_data':int(identity),'activityRecordFrom':1},'dbcRelation26':int(identity)})
        activity_fields=[{'name':'id','label':'内部ID'},{'name':'body','label':'活动记录内容'},{'name':'createdAt','label':'创建日期'},
                         {'name':'updatedAt','label':'修改日期'},{'name':'activityRecordFrom_compound','label':'来自'},
                         {'name':'activityRecordFrom','label':'来自'},{'name':'dbcRelation26','label':'客户名称'}]
        account_fields=[{'name':'accountName_compound','label':'客户名称','type':'compound'},
                        {'name':'accountName','label':'客户名称','isNameField':True,'type':'text'}]
        state={'account_reads':0,'in_rejections':0,'model_calls':0,'reject_or':False,'errors':[]};lock=threading.Lock()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def reply(self,payload,status=200):
                raw=json.dumps(payload,ensure_ascii=False).encode('utf-8')
                self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
            def do_GET(self):
                parsed=urlsplit(self.path)
                if parsed.path.endswith('/account/description'):return self.reply({'code':200,'result':{'fields':account_fields}})
                if parsed.path.endswith('/activityrecord/description'):return self.reply({'code':200,'result':{'fields':activity_fields}})
                try:
                    statement=parse_qs(parsed.query)['q'][0]
                    obj=re.search(r' from (\w+)',statement)[1]
                    fields=re.search(r'^select (.+?) from ',statement)[1].split(',')
                    limit=int(re.search(r'limit 0,([0-9]+)',statement)[1])
                    if obj=='account':
                        with lock:state['account_reads']+=1
                        if ' in (' in statement:
                            with lock:state['in_rejections']+=1
                            return self.reply({'code':2040016,'result':None})
                        if state['reject_or'] and ' or ' in statement:return self.reply({'code':2040016,'result':None})
                        ids=re.findall(r'\bid = ([0-9]+)',statement)
                        rows=[customers[key] for key in ids if key in customers][:min(limit,7)]
                    else:
                        assert obj=='activityrecord'
                        rows=activities[:]
                        for key,op,bound in re.findall(r'\b(id|createdAt) (>=|<) ([0-9]+)',statement):
                            rows=[row for row in rows if (int(row[key])>=int(bound) if op=='>=' else int(row[key])<int(bound))]
                        rows=sorted(rows,key=lambda row:int(row['id']),reverse=True)[:limit]
                    self.reply({'code':200,'result':{'records':[{key:row.get(key) for key in fields} for row in rows]}})
                except Exception as exc:
                    with lock:state['errors'].append(type(exc).__name__)
                    self.reply({'code':500,'result':None})
            def do_POST(self):
                try:
                    payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                    context=json.loads(payload['messages'][-1]['content']);data=context['查询数据']
                    assert data['月份列表']==['2026-10','2026-11']
                    assert data['客户名称完整'] and data['未解析客户名称数']==0
                    assert not context['执行计划'][0].get('case_type')
                    samples=data['活动原文样例']
                    assert all(link['关联名称'].startswith('合成客户') for row in samples for link in row['关联对象'])
                    row=samples[0];identity=row['关联对象'][0]['关联ID']
                    answer='客户'+identity+'：样例中已完成测试，建议跟进反馈（活动ID '+row['活动ID']+'）。'
                    with lock:state['model_calls']+=1
                    self.reply({'choices':[{'message':{'content':answer}}]})
                except Exception as exc:
                    with lock:state['errors'].append(type(exc).__name__)
                    self.reply({'error':'fixture assertion failed'},500)

        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with tempfile.TemporaryDirectory() as root:
                root=Path(root);script=root/'fixture_mcp.py';base='http://127.0.0.1:'+str(server.server_port)
                script.write_text('import sys\nsys.path.insert(0,'+repr(str(PROJECT_ROOT))+')\nimport crm_service_mcp as api\napi.API_BASE='+repr(base)+'\napi.load_token=lambda:"synthetic-token"\napi.mcp.run(transport="stdio")\n',encoding='utf-8')
                env={'AOI_CRM_MCP_SCRIPT':str(script),'AOI_CRM_MCP_PYTHON':sys.executable,'AOI_CRM_AFTERSALES_TYPE_IDS':'',
                     'AOI_CRM_CACHE_TTL_SECONDS':'300','AOI_CRM_CUSTOMER_NAME_TTL_SECONDS':'86400','AOI_CRM_CUSTOMER_LOOKUP_SECONDS':'180',
                     'AOI_RAG_LOCAL':'1','AOI_RAG_API_KEY':'','AOI_RAG_BASE_URL':base,'AOI_RAG_MODEL':'synthetic-fixture','NO_PROXY':'127.0.0.1,localhost'}
                with patch.dict('os.environ',env):
                    service=CRMService(root/'data');user={'id':1,'role':'admin'}
                    result=service.query(user,{'question':'总结2026年10月11月的活动记录 有什么值得关注的地方'})
                    self.assertEqual(result['mode'],'ai',state)
                    self.assertTrue(result['data']['客户名称完整']);self.assertEqual(result['data']['未解析客户名称数'],0)
                    self.assertEqual(result['data']['匹配活动数'],1153)
                    self.assertIn('合成客户',result['answer']);self.assertNotIn('名称未解析',result['answer'])
                    self.assertIn('未按售后业务类型过滤',result['scope'])
                    first_reads=state['account_reads']
                    again=service.query(user,{'question':'再总结2026年10月11月的活动记录'})
                    self.assertTrue(again['data']['客户名称完整']);self.assertEqual(state['account_reads'],first_reads)
                    self.assertEqual(state['in_rejections'],1);self.assertEqual(state['model_calls'],2)
                    state['reject_or']=True
                    single_only=service.query({'id':2,'role':'admin'},{'question':'总结2026年10月11月的活动记录'})
                    self.assertEqual(single_only['mode'],'ai',state)
                    self.assertTrue(single_only['data']['客户名称完整'])
                    self.assertEqual(single_only['data']['客户名称解析状态']['单条等值请求数'],1153)
                    self.assertEqual(single_only['data']['客户名称解析状态']['未补齐数'],0)
                    self.assertEqual(state['errors'],[])
        finally:
            server.shutdown();server.server_close();thread.join(timeout=5)
