"""Regression contract for official-result retry selection."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from result_evidence import classify, pending_keys

class RetryContract(unittest.TestCase):
    def test_http_200_without_value_remains_pending(self):
        rows = {(1, 1): dict(http=200, **classify('決まり手 逃げ', '逃げ')),
                (1, 2): dict(http=200, **classify('決まり手', None))}
        confirmed = [k for k, r in rows.items() if r['status'] == 'result']
        self.assertEqual(pending_keys(rows, confirmed), [(1, 2)])

    def test_recovered_result_is_not_retried(self):
        keys = [(1, 1), (1, 2), (1, 2)]
        self.assertEqual(pending_keys(keys, [(1, 1)]), [(1, 2)])
        self.assertEqual(pending_keys(keys, [(1, 1), (1, 2)]), [])

    def test_cancellation_candidate_is_not_confirmed(self):
        row = classify('開催中止', None)
        self.assertEqual(row['status'], 'unresolved')
        self.assertEqual(pending_keys([(1, 1)], []), [(1, 1)])
