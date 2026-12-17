import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from research.result_evidence import collect
from research.result_status_sidecar import supplement
from research.tests.test_parse_official_results import race_html, table, CANCELLED_HTML
from research.tests.test_result_payout import LINK, HEADER, HTML

DAY = '2026-12-02'
MARKETS = ['3連単', '3連複', '2連単', '2連複', '拡連複', '単勝', '複勝']


def void_page():
    finish = race_html(method='')
    for rank in '１２３４５６':
        finish = finish.replace(f'<td>{rank}</td>', '<td>_</td>' if rank == '１' else '<td>F</td>')
    return LINK + finish + table(HEADER, [[name, '不成立', '¥100', ''] for name in MARKETS])


def check(body):
    return collect([(1, 1)], DAY, lambda *_: (200, body), lambda _: None)[0]


class EvidenceTest(unittest.TestCase):
    def test_explicit_markers_and_replay(self):
        partial = race_html(method='恵まれ')
        for rank in '３４５６':
            partial = partial.replace(f'<td>{rank}</td>', '<td>F</td>')
        partial = LINK + partial + table(HEADER, [
            ['3連単', '不成立', '¥100', ''], ['2連単', '6-1', '¥140', '1']])
        for body, status in [(void_page(), 'race_void'), (partial, 'trifecta_void'),
                             (LINK + CANCELLED_HTML, 'cancelled')]:
            row = check(body)
            self.assertEqual(row['status'], status)
            self.assertEqual(row['attempts'], 1)
            with TemporaryDirectory() as tmp:
                path = Path(tmp) / '01-01.html'
                path.write_text(body)
                doc = dict(date=DAY, races=[dict(venue=1, race=1, result=None)])
                report = supplement(doc, dict(date=DAY, rows=[row]), path.parent)
                self.assertEqual(report['rows'][0]['status'], status)
                self.assertNotIn('winningCombinations', report['rows'][0])

    def test_no_guess_from_missing_or_conflicting_evidence(self):
        for body in ['', LINK + '<p>開催中止のお知らせ 不成立</p>',
                     LINK + '<h3 class="title12_title">レース不成立</h3>',
                     void_page().replace('¥100', '', 1), void_page().replace('単勝', '別項目'),
                     void_page() + CANCELLED_HTML, HTML + CANCELLED_HTML]:
            self.assertEqual(check(body)['status'], 'unresolved')
        self.assertEqual(check(HTML + '<p>不成立</p>')['status'], 'result')
