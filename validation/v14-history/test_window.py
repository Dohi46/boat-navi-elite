from datetime import date
from pathlib import Path
import json
import shutil
import tempfile
import unittest
from unittest.mock import patch

import collect as c
import window as w


class WindowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.day = date(2026, 12, 17)
        for day in range(11, 18):
            shutil.copy(c.ARCHIVE / f'2026-12-{day}.json', self.root)

    def test_replay_and_date_selection(self):
        with patch.object(c, 'download', side_effect=AssertionError):
            result = w.run(self.day, 7, self.root, self.root)
            self.assertEqual(sum(d['races'] for d in result['days']), 1176)
            before = {p.name: p.read_bytes() for p in self.root.iterdir()}
            w.run(self.day, 7, self.root, self.root)
            self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir()})
            self.assertEqual(w.run(date(2026, 12, 13), 2, self.root, self.root)['start'], '2026-12-12')

    def test_html_preferred_conflict_fails_closed(self):
        race = c.load(self.root / f'{self.day}.json')['races'][0]
        pages = {(race['venue'], race['race']): race}
        with patch.object(w, 'cached_pages', return_value=pages):
            self.assertEqual(w.run(self.day, 1, self.root, self.root)['days'][0]['html'], 1)
            race['boats'][0]['registration'] += 1
            with self.assertRaisesRegex(ValueError, 'mismatch'):
                w.run(self.day, 1, self.root, self.root)
            self.assertIn(str(self.day), json.loads((self.root / 'pending.json').read_text()))
        w.run(self.day, 1, self.root, self.root)
        self.assertEqual(json.loads((self.root / 'pending.json').read_text()), {})

    def test_repair_only_missing_date(self):
        day = date(2026, 12, 13)
        (self.root / f'{day}.json').unlink()
        with patch.object(c, 'download', return_value=b'fixture') as fetch, \
                patch.object(c, 'build', return_value=c.load(c.ARCHIVE / f'{day}.json')):
            w.run(self.day, 7, self.root, self.root)
            fetch.assert_called_once_with(day)
