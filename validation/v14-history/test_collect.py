import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

import collect as c


class DailyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.day = date(2026, 12, 2)
        self.doc = c.load(c.ARCHIVE / '2026-12-02.json')

    def test_retry_and_idempotence(self):
        fetch = Mock(side_effect=[b'broken', b'ok'])
        decode = c.decode
        def parse(day, raw):
            if raw != b'ok':
                return decode(day, raw)
            return self.doc
        with patch.object(c, 'build', side_effect=parse):
            c.ensure(self.day, self.root, fetch=fetch, pause=lambda _: None)
        self.assertEqual(fetch.call_count, 2)
        fetch.reset_mock()
        self.assertEqual(c.ensure(self.day, self.root, fetch=fetch), self.doc)
        fetch.assert_not_called()
        with self.assertRaisesRegex(ValueError, 'conflicting'):
            c.store(self.root, dict(self.doc, sha256='conflict'))
        self.assertEqual(c.load(self.root / '2026-12-02.json'), self.doc)

    def test_missing_day_retried_on_later_run(self):
        next_day = c.load(c.ARCHIVE / '2026-12-03.json')
        c.store(self.root, next_day)
        with patch.object(c, 'ARCHIVE', self.root), patch.object(c, 'ensure') as ensure:
            with patch('sys.argv', ['collect', '--days', '1', '--end', '2026-12-02']):
                ensure.side_effect = ValueError('missing entry')
                with self.assertRaises(SystemExit):
                    c.main()
                self.assertIn('2026-12-02', json.loads((self.root / 'pending.json').read_text()))
            with patch('sys.argv', ['collect', '--days', '1', '--end', '2026-12-03']):
                def recover(day, root, cache):
                    doc = self.doc if day == self.day else next_day
                    c.store(root, doc)
                    return doc
                ensure.side_effect = recover
                c.main()
                self.assertEqual(json.loads((self.root / 'pending.json').read_text()), {})
                self.assertEqual(len(c.index(self.root).splitlines()), 3)

    def test_exhaustion_no_partial_day(self):
        fetch = Mock(return_value=b'broken')
        with self.assertRaisesRegex(ValueError, 'three attempts'):
            c.ensure(self.day, self.root, fetch=fetch, pause=lambda _: None)
        self.assertEqual(fetch.call_count, 3)
        self.assertFalse(list(self.root.iterdir()))

    def test_no_lane_fallback(self):
        row = '  02  4 5356 長谷川　　　　暖 37  120  6.79   5    0.11     1.48.6'
        self.assertEqual(c.boat_row(row)['course'], 5)
        with self.assertRaisesRegex(ValueError, 'missing entry'):
            c.boat_row(row.replace('   5    ', '        '))
        late = '  L0  1 4466 南　　　　佑　典 31   17  6.63       L .        .  . '
        self.assertIsNone(c.boat_row(late)['course'])
        self.assertEqual(c.boat_row(late)['course_reason'], 'late_start_no_course')

    def test_no_duplicate_keys(self):
        races = self.doc['races']
        with self.assertRaisesRegex(ValueError, 'duplicate race'):
            c.stats(races + [races[0]])
        races[0]['boats'][0]['registration'] = races[0]['boats'][1]['registration']
        with self.assertRaisesRegex(ValueError, 'registration'):
            c.stats(races)

    def test_void_requires_explicit_evidence(self):
        header = '着 艇 登番 進入 ﾚｰｽﾀｲﾑ   \n'
        with self.assertRaises(ValueError):
            c.parse_detail(header, '不成立')
        self.assertEqual(c.parse_detail(header + '  レース不成立\n', '不成立')['status'], 'race_void')
        doc = c.load(c.ARCHIVE / '2026-11-30.json')
        self.assertEqual(doc['stats']['trifecta_void'], 1)
        self.assertEqual(doc['stats']['race_void'], 0)
        self.assertEqual(self.doc['stats']['cancelled'], 12)
        self.assertEqual(self.doc['stats']['withdrawn'], 1)

    def test_automatically_pick_yesterday_in_japan_and_backfill_only_gap(self):
        # At 00:05 JST the UTC date still belongs to the previous day.
        for source in c.ARCHIVE.glob('2026-*.json'):
            if '2026-12-02' <= source.stem < '2026-12-17' and source.stem != '2026-12-10':
                c.store(self.root, c.load(source))
        original = c.ARCHIVE
        real_clock = c.datetime

        requested = []
        def fake_download(day):
            requested.append(day)
            return day.isoformat().encode()

        def build(day, raw):
            return c.load(original / (raw.decode() + '.json'))

        with patch.object(c, 'ARCHIVE', self.root), patch.object(c, 'datetime') as clock, \
                patch.object(c, 'build', side_effect=build), patch('sys.argv', ['collect', '--days', '16']):
            clock.now.side_effect = lambda tz: real_clock.fromisoformat(
                '2026-12-17T15:05:00+00:00').astimezone(tz)
            with patch.object(c, 'download', side_effect=fake_download):
                c.main()
                c.main()
        self.assertEqual(requested, [date(2026, 12, 10), date(2026, 12, 17)])

    def test_replay_history(self):
        for path in sorted(c.ARCHIVE.glob('????-??-??.json')):
            doc = c.load(path)
            c.store(self.root, doc)
            c.store(self.root, doc)
        self.assertEqual(c.index(self.root), (c.ARCHIVE / 'coverage.csv').read_text())
