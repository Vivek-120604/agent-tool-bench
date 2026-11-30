import json, tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import real_benchmark as bench

class RealBenchmarkTests(unittest.TestCase):
    def test_normalize_doi(self):
        self.assertEqual(bench.normalize_doi('https://doi.org/10.1/ABC'), '10.1/abc')
    def test_extract_preserves_rank_even_when_doi_missing(self):
        data={'results':[{'doi':None,'title':'first'},{'doi':'https://doi.org/10.1/X','title':'second'}]}
        results=bench.extract('openalex',data)
        self.assertEqual(results[1]['rank'],2)
        self.assertEqual(results[1]['doi'],'10.1/x')
    def test_crossref_url_encodes_query(self):
        self.assertIn('A%20%26%20B',bench.request('crossref','A & B'))
    def test_summary_counts_failed_requests(self):
        rows=[{'provider':'crossref','case_id':'a','status':'error','gold_rank':None,'latency_ms':12},{'provider':'openalex','case_id':'a','status':'ok','gold_rank':1,'latency_ms':11}]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'r.jsonl';p.write_text(''.join(json.dumps(r)+'\n' for r in rows));report=bench.summary(p)
        self.assertEqual(report['crossref']['recall_at_1'],0)
        self.assertEqual(report['crossref']['errors'],1)
        self.assertEqual(report['paired_recall_at_1_difference']['difference'],1)
