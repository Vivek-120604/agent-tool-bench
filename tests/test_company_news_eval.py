import io,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import company_news_eval as bench

class NewsEvaluationTests(unittest.TestCase):
    def test_answer_matching_respects_word_boundaries(self):
        self.assertIsNone(bench.answer_rank('May',[{'title':'Maybe','snippet':''}]))
        self.assertEqual(bench.answer_rank('May',[{'title':'In May','snippet':''}]),1)
    def test_provider_result_normalization(self):
        self.assertEqual(bench.normalize_results('tavily',{'results':[{'title':'t','content':'text','url':'u'}]})[0]['snippet'],'text')
        self.assertEqual(bench.normalize_results('tinyfish',{'results':[{'snippet':None}]})[0]['snippet'],'')
    def test_errors_count_in_denominator(self):
        result=bench.metrics([{'answer_rank':1,'status':'ok','latency_ms':5},{'answer_rank':None,'status':'error','latency_ms':2}])
        self.assertEqual(result['lexical_answer_recall_at_1'],.5)
        self.assertEqual(result['errors'],1)
    def test_no_credentials_means_no_run(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{},clear=True):
            out=Path(d)/'out';
            with self.assertRaises(ValueError):bench.run(Path(d)/'data',out,['tinyfish'],1)
            self.assertFalse(out.exists())
    def test_drift_rejects_mismatched_pairs(self):
        r={'case_id':'x','provider':'tinyfish','dataset_sha256':'abc','status':'ok','answer_rank':1}
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'a';b=Path(d)/'b';a.write_text(json.dumps(r)+'\n');b.write_text(json.dumps({**r,'provider':'tavily'})+'\n')
            with self.assertRaises(ValueError):bench.drift(a,b)
    def test_duplicate_questions_rejected(self):
        r={'question':'same','answer':'a'}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'cases';p.write_text((json.dumps(r)+'\n')*2)
            with self.assertRaises(ValueError):bench.read_cases(p)
