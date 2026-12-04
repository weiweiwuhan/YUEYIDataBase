from aoi.paths import PROJECT_ROOT
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock,patch
from aoi.crm.dates import date_ms,date_iso
from aoi.crm.order_analytics import analyze
from aoi.crm.order_cache import read,_MEMO
import tests.crm.test_crm_case_analytics as cases

MS=1793462400000
class DateTests(unittest.TestCase):
    def test_shared_date_encodings(self):
        for value in (MS,MS/1000,str(MS),str(float(MS)),str(MS/1000),str(MS*1000),'2026-11-01T00:00:00+08:00','2026-10-31T16:00:00Z','2026/11/01 00:00:00',{'value':str(MS)},f'/Date({MS})/'):
            with self.subTest(value=type(value).__name__):self.assertEqual(date_ms(value),MS)
    def test_unknown_and_ambiguous_wrappers_reject(self):
        for value in (None,True,'bad date',{'value':MS,'timestamp':MS+1}):
            with self.assertRaises(ValueError):date_ms(value)
    def test_4441_cached_records_float_strings_do_not_become_zero(self):
        _MEMO.clear()
        rows=[{'id':str(10000+n),'createdAt':str(float(MS))} for n in range(4441)]
        with tempfile.TemporaryDirectory() as root:
            fetch=Mock(side_effect=[rows,[]])
            result,info=read(root,'synthetic-token',('id','createdAt'),None,fetch,['createdAt >= 1767196800000','createdAt < 1798732800000'],5000)
        self.assertEqual(info['缓存记录数'],4441);self.assertEqual(len(result),4441)
        self.assertEqual(info['日期校验'][0]['年份分布'],{'2026':4441})
    def test_invalid_cached_date_cannot_silently_match_zero(self):
        _MEMO.clear()
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaisesRegex(ValueError,'不能把筛选失败当作零业绩'):
                read(root,'test-token',('id','createdAt'),None,Mock(side_effect=[[{'id':'9','createdAt':'bad'}],[]]),['createdAt >= 1767196800000'],50)
    def test_empty_scan_never_confirms_zero_performance(self):
        result=analyze(Mock(return_value={'合同':[],'还有下一页':False}),lambda path:{},2026,2026)
        self.assertFalse(result['业绩可确认']);self.assertFalse(result['年度扫描覆盖'][0]['无记录结论可确认'])
        self.assertFalse(result['最大订单分析']['单笔排名可确认'])
        self.assertEqual(len(result['月度业绩']),12)
        self.assertTrue(all(r['金额'] is None for r in result['月度业绩']))
    def test_diagnostic_prints_aggregates_only(self):
        import aoi.cli.diagnose_crm_data as diagnose_crm_data
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'private_crm'/'cache';path.mkdir(parents=True)
            with sqlite3.connect(path/'synthetic.sqlite3') as db:
                db.execute('CREATE TABLE rows(id TEXT,body TEXT)')
                db.execute('INSERT INTO rows VALUES (?,?)',('SECRET-ID',json.dumps({'createdAt':str(float(MS)),'customerName':'PRIVATE-CUSTOMER','amount':987654321})))
            output=io.StringIO()
            with contextlib.redirect_stdout(output):self.assertEqual(diagnose_crm_data.main(['--data-dir',root]),0)
            text=output.getvalue()
            self.assertIn('2026',text)
            for private in ('SECRET-ID','PRIVATE-CUSTOMER','987654321'):self.assertNotIn(private,text)

@unittest.skipUnless(importlib.util.find_spec('mcp'),'optional MCP dependency')
class CaseSchemaRecovery(unittest.TestCase):
    setUp=cases.CaseAnalyticsTests.setUp
    row=cases.CaseAnalyticsTests.row
    def test_system_id_need_not_be_in_description(self):
        self.fields[:]=[f for f in self.fields if f['name']!='id']
        self.api.query=Mock(side_effect=[[self.row('9')],[]])
        from aoi.crm.case_analytics import analyze as cases_analyze
        result=cases_analyze(self.api,month='2026-11')
        self.assertTrue(result['完整扫描']);self.assertEqual(result['匹配工单数'],1)
        self.assertNotIn('完工时间',result.get('可用字段标签',[]))
    def test_real_labels_map_custom_core_fields_and_completion_label(self):
        mapping={'name':('subject','工单主题'),'caseNo':('ticketNo','工单编号'),'caseAccountId':('customerId','客户名称'),'caseStatus':('ticketStatus','工单状态'),'entityType':('recordType','业务类型'),'createdAt':('createdTime','创建日期')}
        for f in self.fields:
            if f['name'] in mapping:f['name'],f['label']=mapping[f['name']]
            if f['name']=='finished':f['label']='工单完成时间'
        raw=self.row('9',2)
        for source,(key,_) in mapping.items():raw[key]=raw.pop(source)
        self.api.query=Mock(side_effect=[[raw],[]])
        from aoi.crm.case_analytics import analyze as cases_analyze
        result=cases_analyze(self.api,month='2026-11',time_basis='completed')
        self.assertEqual(result['匹配工单数'],1)
        self.assertEqual(result['核心字段映射']['createdAt'],'createdTime')
        self.assertEqual(result['已识别字段']['完成时间'],'finished')
        self.assertNotIn('createdAt',self.api.query.call_args_list[0].args[1])


class CaseInsensitiveDateTests(unittest.TestCase):
    def test_unique_case_variant_is_read_without_guessing_alias(self):
        from aoi.crm.dates import field_value,date_summary
        self.assertEqual(field_value({'createdat':str(MS)},'createdAt'),str(MS))
        self.assertEqual(date_summary([{'createdat':str(MS)}],'createdAt')['年份分布'],{'2026':1})
        with self.assertRaises(ValueError):field_value({'CREATEDAT':MS,'createdat':MS},'createdAt')

class ZeroResultServiceTests(unittest.TestCase):
    def test_zero_scan_skips_ai_financial_conclusion(self):
        import tests.crm.test_crm as fixtures
        from aoi.crm.service import CRMService
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{'AOI_RAG_API_KEY':'test-only'}):
            generate=Mock(return_value='incorrect zero revenue')
            service=CRMService(root,caller=Mock(return_value={'扫描订单数':0,'完整扫描':True,'业绩可确认':False,'缓存状态':{'缓存记录数':4441}}),generator=generate)
            result=service.query(fixtures.ADMIN,{'question':'2026年业绩总结 每个月销售额多少','mode':'analytics'})
            generate.assert_not_called()
            self.assertIn('不能据此确认零业绩',result['answer'])
            self.assertNotIn('已完成扫描并核实业绩',result['scope'])
