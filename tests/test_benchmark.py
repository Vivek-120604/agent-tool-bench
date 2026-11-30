import json
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import benchmark

class BenchmarkTests(unittest.TestCase):
    def test_cases_have_unique_ids_and_valid_labels(self):
        cases, digest = benchmark.load_cases()
        self.assertEqual(len(cases), 28)
        self.assertEqual(len(digest), 64)

    def test_missing_id_and_unsupported_action_abstain(self):
        self.assertEqual(benchmark.rules('Check customer account status, but I have no account ID.'), 'abstain')
        self.assertEqual(benchmark.rules('Send an email to my customer confirming their order.'), 'abstain')

    def test_errors_count_as_failed_cases(self):
        rows = benchmark.evaluate([{'id':'x','category':'test','prompt':'hi','expected_tool':'abstain'}], 'model', 'm', 'http://127.0.0.1:1', 'fake', .1)
        self.assertIsNotNone(rows[0]['error'])
        self.assertFalse(rows[0]['correct'])
        self.assertEqual(benchmark.summarize(rows)['overall']['errors'], 1)

    def test_duplicate_ids_rejected(self):
        data = {'id':'x','category':'test','prompt':'hi','expected_tool':'abstain'}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'cases.jsonl'; path.write_text((json.dumps(data)+'\n')*2)
            with self.assertRaises(ValueError): benchmark.load_cases(path)

if __name__ == '__main__': unittest.main()
