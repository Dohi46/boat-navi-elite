"""The workflow uses this same batch collector."""
import unittest

from research.result_evidence import collect, pending_keys
from research.tests.test_result_payout import HTML

DAY = '2026-12-02'


class RetryContract(unittest.TestCase):
    def test_recovered_result_is_not_retried(self):
        self.assertEqual(pending_keys([(1, 1), (1, 2), (1, 2)], [(1, 1)]), [(1, 2)])

    def test_only_incomplete_race_retried(self):
        for missing in ('６-１-２', '&yen;3,220', 'まくり差し', '３連単'):
            with self.subTest(missing=missing):
                calls = []
                def fetch(v, n):
                    calls.append((v, n))
                    body = HTML.replace('rno=1', f'rno={n}')
                    if n == 2 and calls.count((v, n)) == 1:
                        body = body.replace(missing, '')
                    return 200, body
                rows = collect([(1, 1), (1, 2), (1, 2)], DAY, fetch, lambda _: None)
                self.assertEqual(calls, [(1, 1), (1, 2), (1, 2)])
                self.assertEqual([r['status'] for r in rows], ['result', 'result'])
                self.assertEqual(rows[1]['winningCombinations'][0]['amount'], 3220)

    def test_exhaustion(self):
        for http, body in [(200, HTML.replace('3,220', '0')), (503, HTML),
                           (200, HTML.replace('rno=1', 'rno=2'))]:
            row, = collect([(1, 1)], DAY, lambda *_: (http, body), lambda _: None)
            self.assertEqual(row['status'], 'unresolved')
            self.assertTrue(row['exhausted'])
            self.assertEqual(row['attempts'], 2)
            self.assertTrue(row['missing_reason'])
            self.assertNotIn('winningCombinations', row)
