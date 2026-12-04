from aoi.paths import PROJECT_ROOT
import re
import unittest
from unittest.mock import Mock
from types import SimpleNamespace
from aoi.crm.accounts import lookup


ERROR='CRM 查询失败，HTTP 200，业务码 2040016。'


def numeric(value):
    if isinstance(value,dict):value=value.get('id')
    return str(value) if type(value) in (int,str) and str(value).isdigit() else None


class CustomerFallback(unittest.TestCase):
    def api(self,query):
        return SimpleNamespace(numeric_id=numeric,query=Mock(side_effect=query),crm_get=Mock(return_value={'fields':[{'name':'accountName','label':'客户名称','isNameField':True}]}))
    def test_1153_customer_names_complete_after_in_rejection_and_short_or_pages(self):
        def query(obj,fields,conditions,limit):
            condition=conditions[0]
            if ' in (' in condition:raise RuntimeError(ERROR)
            ids=re.findall(r'id = ([0-9]+)',condition)
            return [{'id':key,'accountName':'合成客户'+key} for key in ids[:7]]
        api=self.api(query);ids=[str(10000+n) for n in range(1153)]
        names,status=lookup(api,ids)
        self.assertEqual(len(names),1153);self.assertEqual(status['未补齐数'],0)
        self.assertEqual(status['最终状态'],'全部补齐');self.assertNotIn('错误类别',status)
        self.assertEqual(sum(' in (' in call.args[2][0] for call in api.query.call_args_list),1)
    def test_rejected_in_and_or_fall_back_to_exact_single_id_queries(self):
        def query(obj,fields,conditions,limit):
            condition=conditions[0]
            if ' in (' in condition or ' or ' in condition:raise RuntimeError(ERROR)
            key=re.fullmatch(r'id = ([0-9]+)',condition)[1]
            return [{'id':key,'accountName':'合成客户'+key}]
        api=self.api(query);ids=[str(10000+n) for n in range(37)]
        names,status=lookup(api,ids)
        self.assertEqual(set(names),set(ids));self.assertEqual(status['单条等值请求数'],37)
        self.assertNotIn('业务码',status);self.assertEqual(len(status['批量回退路径']),2)
    def test_one_unreadable_customer_does_not_discard_other_names(self):
        def query(obj,fields,conditions,limit):
            condition=conditions[0]
            if ' in (' in condition or ' or ' in condition:raise RuntimeError(ERROR)
            key=re.fullmatch(r'id = ([0-9]+)',condition)[1]
            if key=='107':raise RuntimeError(ERROR)
            return [{'id':key,'accountName':'合成客户'+key}]
        names,status=lookup(self.api(query),[str(n) for n in range(101,111)])
        self.assertEqual(len(names),9);self.assertNotIn('107',names);self.assertEqual(status['未补齐数'],1)
    def test_authorization_failure_stops_without_parallel_retry(self):
        api=self.api(Mock(side_effect=RuntimeError('CRM 查询失败，HTTP 403，业务码 123。')))
        names,status=lookup(api,['101','102'])
        self.assertEqual(names,{});api.query.assert_called_once();self.assertEqual(status['HTTP状态'],403)
    def test_empty_batch_is_verified_with_successful_single_queries(self):
        def query(obj,fields,conditions,limit):
            if ' in (' in conditions[0]:return []
            key=re.fullmatch(r'id = ([0-9]+)',conditions[0])[1]
            return [{'id':key,'accountName':'合成客户'+key}]
        names,status=lookup(self.api(query),['101','102'])
        self.assertEqual(len(names),2);self.assertEqual(status['最终状态'],'全部补齐')
