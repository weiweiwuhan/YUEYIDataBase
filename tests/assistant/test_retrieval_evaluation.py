import tempfile
import unittest
from unittest.mock import patch
from aoi.assistant.rag import RagAssistant
from aoi.assistant.evaluation import evaluate, validate_cases


class RetrievalEvaluationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.rag=RagAssistant(tmp.name)
        self.rag.rebuild([
            {'id':'long:part1','source_type':'technical_experiences','source_id':'1','title':'相机触发丢帧','text':'相机触发丢帧检查网卡和触发信号'},
            {'id':'long:part2','source_type':'technical_experiences','source_id':'1','title':'相机触发丢帧','text':'相机触发丢帧检查网线和缓存'},
            {'id':'long:part3','source_type':'technical_experiences','source_id':'1','title':'相机触发丢帧','text':'相机触发丢帧检查相机网卡'},
            {'id':'case2','source_type':'after_sales','source_id':'2','title':'相机触发维护','text':'相机触发丢帧时检查交换机'},
        ])

    def test_long_document_does_not_crowd_out_other_sources(self):
        result=self.rag.retrieve('相机触发丢帧',3)
        self.assertEqual(len(result),2)
        self.assertEqual(len({(r['source_type'],r['source_id']) for r in result}),2)
        self.assertTrue(result[0]['matched_terms'])

    def test_metrics_have_explicit_denominator_and_missing_labels(self):
        def retrieve(question,top_k):
            return [{'source_type':'case','source_id':'2'},{'source_type':'case','source_id':'1'}][:top_k]
        result=evaluate(retrieve,[{'question':'first','expected_sources':[{'source_type':'case','source_id':'1'},{'source_type':'case','source_id':'404'}]},
                                  {'question':'second','expected_sources':[{'source_type':'case','source_id':'3'}]}],2,{('case','1'),('case','2'),('case','3')})
        self.assertEqual(result['hit_rate_at_k'],.5)
        self.assertEqual(result['recall_at_k'],.25)
        self.assertEqual(result['mrr_at_k'],.25)
        self.assertEqual(result['unavailable_expected_count'],1)

    def test_diagnostics_never_generate_or_store_chat(self):
        user={'id':1,'username':'test','role':'admin'}
        before=self.rag.history(user)
        with patch.object(self.rag,'_generate',side_effect=AssertionError('No LLM')):
            result=self.rag.retrieval_test('相机触发',5)
            scores=self.rag.evaluate_retrieval([{'question':'相机触发','expected_sources':[{'source_type':'after_sales','source_id':2}]}],5)
        self.assertFalse(result['generation_used']);self.assertFalse(scores['generation_used'])
        self.assertEqual(scores['index_version'],result['index_version'])
        self.assertEqual(before,self.rag.history(user))
        self.assertEqual(scores['recall_at_k'],1)

    def test_validation_rejects_empty_unbounded_or_duplicate_labels(self):
        for value in (None,[],[{}],[{'question':'x','expected_sources':[]}],[{'question':'x','expected_sources':[{'source_type':'x','source_id':True}]}],
                      [{'question':'x','expected_sources':[{'source_type':'x','source_id':1},{'source_type':'x','source_id':'1'}]}]):
            with self.subTest(value=value),self.assertRaises(ValueError):validate_cases(value)
        for k in (0,9,True,'5'):
            with self.assertRaises(ValueError):self.rag.retrieval_test('相机',k)
