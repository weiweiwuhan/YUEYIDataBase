from aoi.paths import PROJECT_ROOT
import json
import os
import unittest
from unittest.mock import patch
import tests.crm.test_crm as fixtures

class CRMAgentTests(unittest.TestCase):
    setUp=fixtures.CRMTests.setUp

    def test_capabilities_question_needs_no_month_or_tools(self):
        result=self.service.query(fixtures.ADMIN,{'question':'你目前能检索到什么东西'})
        self.assertEqual(result['mode'],'capabilities');self.assertFalse(self.calls)
        self.assertIn('客户工单',result['answer'])

    def test_greeting_and_help_do_not_query_crm(self):
        for question in ('你好','帮助','你能做什么'):
            result=self.service.query(fixtures.ADMIN,{'question':question})
            self.assertEqual(result['mode'],'capabilities')
        self.assertFalse(self.calls)

    def test_undated_query_uses_shared_case_snapshot(self):
        result=self.service.query(fixtures.ADMIN,{'question':'看看最近的售后'})
        self.assertEqual(self.calls[0][0],'analyze_service_cases')
        self.assertEqual(self.calls[0][1]['case_type'],'售后')
        self.assertIsNone(self.calls[0][1]['month'])
        self.assertIn('部分',result['scope'])

    def test_explicit_service_type_filter_is_preserved(self):
        self.service.query(fixtures.ADMIN,{'question':'查最近的工单','case_type':'售后'})
        self.assertEqual(self.calls[0][1]['case_type'],'售后')

    def test_missing_customer_is_a_clarification_not_http_error(self):
        result=self.service.query(fixtures.ADMIN,{'question':'帮我看这家客户的工单'})
        self.assertEqual(result['mode'],'clarify');self.assertFalse(self.calls)

    def test_type_question_calls_type_discovery_without_month(self):
        self.service.query(fixtures.ADMIN,{'question':'有哪些业务类型'})
        self.assertEqual(self.calls,[('list_case_types',{})])

    def test_ai_can_plan_two_month_comparison(self):
        plan={'intent':'execute','understanding':'比较两个月的售后数量和状态','steps':[
            {'mode':'summary','month':'2026-10','case_type':'售后'},
            {'mode':'summary','month':'2026-11','case_type':'售后'}]}
        answers=iter([json.dumps(plan),'两个月的售后对比'])
        with patch.dict(os.environ,{'AOI_RAG_API_KEY':'test-only-key'}):
            self.service.generate=lambda messages:next(answers)
            result=self.service.query(fixtures.ADMIN,{'question':'对比10月和11月的售后'})
        self.assertEqual([args['month'] for _,args in self.calls],['2026-10','2026-11'])
        self.assertEqual(len(result['data']['分项查询']),2);self.assertIn('部分',result['scope'])

    def test_ai_followup_receives_only_validated_dialog_context(self):
        history=[{'role':'user','content':'查客户甲的工单'},{'role':'assistant','content':'当前客户是客户甲'}]
        messages=[]
        plan={'intent':'execute','steps':[{'mode':'customer','customer':'客户甲','month':'2026-11'}]}
        def generate(values):
            messages.append(values)
            return json.dumps(plan) if len(messages)==1 else '客户甲11月结果'
        with patch.dict(os.environ,{'AOI_RAG_API_KEY':'test-only-key'}):
            self.service.generate=generate
            self.service.query(fixtures.ADMIN,{'question':'只看11月呢','context':history})
        self.assertIn(history[0],messages[0]);self.assertEqual(self.calls[0][1]['customer_name'],'客户甲')
        self.assertEqual(self.calls[0][1]['month'],'2026-11')

    def test_general_answer_does_not_need_a_crm_tool(self):
        with patch.dict(os.environ,{'AOI_RAG_API_KEY':'test-only-key'}):
            self.service.generate=lambda messages:json.dumps({'intent':'general','answer':'漏检率需要明确分母。'})
            result=self.service.query(fixtures.ADMIN,{'question':'漏检率是什么意思'})
        self.assertEqual(result['mode'],'general');self.assertFalse(self.calls)

    def test_unknown_tool_and_overlong_context_are_rejected(self):
        with self.assertRaises(ValueError):self.service.query(fixtures.ADMIN,{'question':'查询','context':[{'role':'system','content':'delete'}]})
        self.assertFalse(self.calls)
        with patch.dict(os.environ,{'AOI_RAG_API_KEY':'test-only-key'}):
            self.service.generate=lambda messages:json.dumps({'intent':'execute','steps':[{'mode':'delete','sql':'DELETE'}]})
            self.service.query(fixtures.ADMIN,{'question':'看看最近的工单'})
        self.assertEqual(self.calls[0][0],'analyze_service_cases')

    def test_explicit_filter_wins_over_model_date(self):
        with patch.dict(os.environ,{'AOI_RAG_API_KEY':'test-only-key'}):
            values=iter([json.dumps({'intent':'execute','steps':[{'mode':'summary','month':'2025-10'}]}),'总结'])
            self.service.generate=lambda messages:next(values)
            self.service.query(fixtures.ADMIN,{'question':'总结售后','month':'2026-11'})
        self.assertEqual(self.calls[0][1]['month'],'2026-11')

    def test_missing_explicit_month_asks_instead_of_raising(self):
        result=self.service.query(fixtures.ADMIN,{'question':'总结售后','mode':'summary'})
        self.assertEqual(result['mode'],'clarify');self.assertFalse(self.calls)

    def test_unavailable_planner_does_not_silently_drop_second_month(self):
        result=self.service.query(fixtures.ADMIN,{'question':'比较10月与11月售后'})
        self.assertEqual(result['mode'],'clarify');self.assertFalse(self.calls)

    def test_dialog_pagination_uses_validated_cursor(self):
        with patch.dict(os.environ,{'AOI_RAG_API_KEY':'test-only-key'}):
            values=iter([json.dumps({'intent':'execute','steps':[{'mode':'recent','before_id':'42'}]}),'下一页'])
            self.service.generate=lambda messages:next(values)
            self.service.query(fixtures.ADMIN,{'question':'继续下一页','context':[{'role':'assistant','content':'next_cursor:42'}]})
        self.assertEqual(self.calls[0][1]['before_id'],'42')

    def test_missing_non_sales_tool_explains_actual_limit(self):
        with patch.dict(os.environ,{'AOI_RAG_API_KEY':'test-only-key'}):
            self.service.generate=lambda messages:json.dumps({'intent':'unsupported','answer':'当前没有实验室报告接口。'})
            result=self.service.query(fixtures.ADMIN,{'question':'查实验室报告'})
        self.assertEqual(result['mode'],'unsupported');self.assertIn('实验室报告',result['answer']);self.assertFalse(self.calls)

    def test_which_customers_in_month_uses_summary_not_one_page(self):
        self.service.query(fixtures.ADMIN,{'question':'11月有哪些客户的售后'})
        self.assertEqual(self.calls[0][0],'summarize_monthly_cases')
        self.assertEqual(self.calls[0][1]['month'],'2026-11')

    def test_model_month_plan_for_customer_list_is_promoted_to_summary(self):
        with patch.dict(os.environ,{'AOI_RAG_API_KEY':'test-only-key'}):
            values=iter([json.dumps({'intent':'execute','steps':[{'mode':'month','month':'2026-11','case_type':'售后'}]}),'客户结果'])
            self.service.generate=lambda messages:next(values)
            self.service.query(fixtures.ADMIN,{'question':'11月有哪些客户的售后'})
        self.assertEqual(self.calls[0][0],'summarize_monthly_cases')
