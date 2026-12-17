import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.tests.test_result_payout import HTML
from research.v14_daily import build, save


class DailyTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archive = self.root / 'archive'
        self.manifest = self.root / 'manifest.json'
        self.row = dict(venue=1, race=1, http=200, status='result')
        self.manifest.write_text(json.dumps(dict(date='2026-12-02', rows=[self.row])))
        self.page = self.root / '01-01.html'
        self.page.write_text(HTML)

    def test_course_order_is_not_lane_order_and_replay_is_safe(self):
        report = build(self.root)
        boats = report['races'][0]['boats']
        self.assertEqual(boats[3]['course'], 6)
        self.assertEqual(boats[3]['registration'], 4104)
        self.assertEqual(save(report, self.archive), 'created')
        self.assertEqual(save(build(self.root), self.archive), 'unchanged')
        altered = dict(report, total=2)
        with self.assertRaisesRegex(ValueError, 'conflicting'):
            save(altered, self.archive)
        self.assertEqual(save(report, self.archive), 'unchanged')
        self.page.write_text(HTML.replace('20261202', '20261203'))
        self.manifest.write_text(json.dumps(dict(date='2026-12-03', rows=[self.row])))
        self.assertEqual(save(build(self.root), self.archive), 'created')
        self.assertEqual(len(list(self.archive.iterdir())), 2)

    def test_unresolved_is_counted_and_duplicate_rejected(self):
        self.page.unlink()
        stats = build(self.root)['stats']
        self.assertEqual(stats['courses']['rate'], 0)
        self.assertEqual(stats['reasons'], {'missing_or_unreadable_html': 1})
        self.manifest.write_text(json.dumps(dict(date='2026-12-02', rows=[self.row]*2)))
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            build(self.root)
