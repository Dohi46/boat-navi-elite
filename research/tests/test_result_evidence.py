import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from result_evidence import classify, pending_keys

class EvidenceTest(unittest.TestCase):
    def test_missing_not_cancelled(self):
        self.assertEqual(classify('', None)['status'], 'unresolved')
    def test_navigation_not_confirmation(self):
        self.assertEqual(classify('開催中止のお知らせ', None)['status'], 'unresolved')
    def test_result(self):
        self.assertEqual(classify('決まり手 逃げ', '逃げ')['status'], 'result')
    def test_partial_retry(self):
        self.assertEqual(pending_keys([(1,1),(1,2),(1,2)], [(1,1)]), [(1,2)])
