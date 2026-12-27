from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.result_status_sidecar import supplement
from research.tests.test_parse_official_results import race_html, table

LINK = '<a href="/owpc/pc/race/racelist?rno=1&amp;jcd=01&amp;hd=20261202">出走表</a>'
HEADER = ('勝式', '組番', '払戻金', '人気')
PAY = ['３連単', '６-１-２', '&yen;3,220', '8']
HTML = LINK + race_html() + table(HEADER, [PAY, ['', '', ''], ['3連複', '1=2=6', '¥780', '2']])


class PayoutTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / '01-01.html'
        self.path.write_text(HTML)
        self.doc = dict(date='2026-12-02', races=[dict(
            venue=1, race=1, picks=[dict(pick='6-1-2', stake=300)], result=None)])
        self.manifest = dict(date=self.doc['date'], rows=[
            dict(venue=1, race=1, http=200, status='result')])

    def run_report(self):
        return supplement(self.doc, self.manifest, self.root)['rows']

    def test_repeat_preserves_prediction_and_stake(self):
        before = deepcopy(self.doc)
        expected = [dict(venue=1, race=1, status='result', origin='official',
                         winningCombinations=[dict(combination='6-1-2', amount=3220)])]
        self.assertEqual(self.run_report(), expected)
        self.assertEqual(self.run_report(), expected)
        self.assertEqual(self.doc, before)

    def test_ambiguous_or_wrong_evidence(self):
        for bad in [HTML.replace('20261202', '20261201'), HTML.replace('01&amp;', '02&amp;'),
                    HTML.replace('rno=1', 'rno=2'), HTML.replace('６-１-２', '１-６-２'),
                    HTML.replace('3,220', '32,20'), HTML.replace('3,220', '0'),
                    HTML.replace('３連単', '３連複'), HTML + table(HEADER, [PAY]),
                    LINK + race_html() + table(HEADER, [PAY, PAY]),
                    LINK + race_html() + table(HEADER, [PAY, PAY[1:]])]:
            self.path.write_text(bad)
            self.assertEqual(self.run_report()[0]['status'], 'payout_missing')
        self.path.unlink()
        self.assertEqual(self.run_report()[0]['status'], 'payout_missing')

    def test_missing_and_unreadable_html_records_reason(self):
        before = deepcopy(self.doc)
        self.path.unlink()
        self.assertEqual(self.run_report()[0]['missing_reason'], 'missing_html')
        self.path.write_bytes(b'\xff')
        row = self.run_report()[0]
        self.assertEqual(row['status'], 'payout_missing')
        self.assertEqual(row['missing_reason'], 'unreadable_html')
        self.assertEqual(self.doc, before)

    def test_missing_html_directory_records_reason(self):
        before = deepcopy(self.doc)
        row = supplement(self.doc, self.manifest)['rows'][0]
        self.assertEqual(row['status'], 'payout_missing')
        self.assertEqual(row['missing_reason'], 'missing_html_directory')
        self.assertEqual(self.doc, before)

    def test_invalid_payout_records_reason(self):
        self.path.write_text(HTML.replace('3,220', '0'))
        row = self.run_report()[0]
        self.assertEqual(row['status'], 'payout_missing')
        self.assertEqual(row['missing_reason'], 'missing_or_invalid_trifecta')
        self.path.write_text(HTML.replace('20261202', '20261201'))
        self.assertEqual(self.run_report()[0]['missing_reason'], 'race_identity_mismatch')

    def test_payout_requires_ten_yen_units(self):
        before = deepcopy(self.doc)
        self.path.write_text(HTML.replace('3,220', '3,221'))
        row = self.run_report()[0]
        self.assertEqual(row['status'], 'payout_missing')
        self.assertEqual(row['missing_reason'], 'missing_or_invalid_trifecta')
        self.assertEqual(self.doc, before)

    def test_unknown_payout_market_rejects_corrupt_table(self):
        before = deepcopy(self.doc)
        self.path.write_text(HTML.replace('3連複', 'unknown'))
        row = self.run_report()[0]
        self.assertEqual(row['status'], 'payout_missing')
        self.assertEqual(row['missing_reason'], 'missing_or_invalid_trifecta')
        self.assertEqual(self.doc, before)

    def test_empty_labeled_payout_row_is_not_silently_ignored(self):
        before = deepcopy(self.doc)
        self.path.write_text(LINK + race_html() + table(HEADER, [PAY, ['3連複', '', '', '']]))
        row = self.run_report()[0]
        self.assertEqual(row['status'], 'payout_missing')
        self.assertEqual(row['missing_reason'], 'missing_or_invalid_trifecta')
        self.assertEqual(self.doc, before)

    def test_duplicate_keys(self):
        for rows in [self.doc['races'], self.manifest['rows']]:
            rows.append(rows[0])
            with self.assertRaisesRegex(ValueError, 'duplicate'):
                self.run_report()
            rows.pop()

    def test_skip_saved_failed_and_cancelled(self):
        row = self.manifest['rows'][0]
        self.doc['races'][0]['result'] = {'winningCombinations': [{'combination': '6-1-2', 'amount': 3220}], 'payout': 0}
        self.assertEqual(self.run_report()[0]['status'], 'saved_result')
        self.doc['races'][0]['result'] = None
        row.update(http=503)
        self.assertEqual(self.run_report()[0]['status'], 'unresolved')
        row.update(http=200, status='cancelled', cancellation_evidence='h3.title12_title:レース中止')
        self.assertEqual(self.run_report()[0]["status"], "unresolved")
        self.assertEqual(supplement(self.doc, self.manifest)['rows'][0]['status'], 'unresolved')
        self.path.write_text(LINK + '<h3 class="title12_title">レース中止</h3>')
        self.assertEqual(self.run_report()[0]['status'], 'cancelled')

    def test_dead_heats_and_partial_or_duplicate_payouts(self):
        for old, new, second in [('２', '１', '1-6-2'), ('３', '２', '6-2-1'),
                                 ('４', '３', '6-1-4')]:
            with self.subTest(tie=new):
                finish = race_html().replace(f'<td>{old}</td>', f'<td>{new}</td>')
                other = [second, '￥９８０', '3']
                for rows in [[PAY], [PAY, PAY[1:]], [PAY, other, other]]:
                    self.path.write_text(LINK + finish + table(HEADER, rows))
                    self.assertEqual(self.run_report()[0]['status'], 'payout_missing')
                for continuation in [other, ['3連単', *other]]:
                    self.path.write_text(LINK + finish + table(HEADER, [PAY, continuation]))
                    payouts = self.run_report()[0]['winningCombinations']
                    self.assertEqual(len(payouts), 2)
                    self.assertEqual({p['combination']: p['amount'] for p in payouts},
                                     {'6-1-2': 3220, second: 980})

    def test_saved_partial_payout_replays_without_mutation(self):
        for payouts in ([], [{'combination': '6-1-2'}],
                        [{'combination': '6-1-2', 'amount': 0}]):
            self.doc['races'][0]['result'] = dict(winningCombinations=payouts, payout=0, stake=300)
            before = deepcopy(self.doc)
            self.path.write_text(HTML.replace('3,220', ''))
            self.assertEqual(self.run_report()[0]['status'], 'payout_missing')
            self.path.write_text(HTML)
            first = self.run_report()
            self.assertEqual(first[0]['winningCombinations'], [dict(combination='6-1-2', amount=3220)])
            self.assertEqual(first, self.run_report())
            self.assertEqual(self.doc, before)
            self.manifest['rows'][0]['http'] = 503
            self.assertEqual(self.run_report()[0]['missing_reason'], 'missing_verified_result_evidence')
            self.manifest['rows'][0]['http'] = 200

    def test_cli_refuses_overwrite(self):
        import json
        import subprocess
        import sys
        source, manifest, output = [self.root / name for name in ('input', 'manifest', 'out')]
        source.write_text(json.dumps(self.doc))
        manifest.write_text(json.dumps(self.manifest))
        cmd = [sys.executable, '-B', 'research/result_status_sidecar.py', source, manifest, output]
        subprocess.run(cmd, check=True)
        before = output.read_bytes()
        retry = subprocess.run(cmd, capture_output=True)
        self.assertNotEqual(retry.returncode, 0)
        self.assertIn(b'FileExistsError', retry.stderr)
        self.assertEqual(output.read_bytes(), before)
        self.assertEqual(json.loads(source.read_text()), self.doc)
