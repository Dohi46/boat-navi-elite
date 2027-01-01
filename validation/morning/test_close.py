import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import reconcile
from beforeinfo import inspect_page

now = datetime(2026,12,30,12,15,tzinfo=timezone.utc)


class Closing(unittest.TestCase):
    @patch('reconcile.urllib.request.urlopen')
    @patch('reconcile.subprocess.check_output')
    def test_gate(self, get, source):
        raw = dict(date='2026-12-30', races=[dict(venue=20,race=12,cutoff='2026-12-30 20:45:00',result=None)])
        get.return_value = json.dumps(raw)
        with self.assertRaises(ValueError):
            reconcile.audit(now.date(), now-timedelta(seconds=1))
        source.assert_not_called()
        source.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            reconcile.audit(now.date(), now)

    def test_weather(self):
        html = '水面気象情報 11R時点 is-direction14 is-wind10 風速</span><span>1m</span>波高</span><span>1cm</span>'
        row = inspect_page(html, now, now)
        self.assertFalse(row['before_cutoff'])
        self.assertFalse(row['prediction_allowed'])
        self.assertEqual((row['wind_css'],row['speed_mps'],row['wave_cm']), ('10','1','1'))
        self.assertIsNone(inspect_page('',now,now)['wind_css'])

    @patch('urllib.request.urlopen')
    def test_official_sample_excludes_late_response(self, get):
        from beforeinfo import compare
        from unittest.mock import Mock
        candidate = (1, 3, now.isoformat())
        early = now - timedelta(seconds=1)
        get.return_value.__enter__.return_value.read.return_value = (
            '水面気象情報 is-wind17 風速</span><span>0m</span>波高</span><span>2cm</span>').encode()
        row = compare(candidate, lambda: early)
        self.assertEqual(row['status'], 'available')
        self.assertFalse(row['prediction_allowed'])
        late = compare(candidate, Mock(side_effect=[early, now]))
        self.assertEqual(late['status'], 'late')
        self.assertNotIn('speed_mps', late)
        self.assertEqual(compare(candidate, lambda: now)['status'], 'withheld')
        self.assertEqual(get.call_count, 2)

    def test_cancelled_requires_official_confirmation(self):
        doc = dict(races=[dict(venue=9,race=1,result=None)])
        key = (9,1)
        classify = reconcile.classify
        self.assertEqual(classify(doc,{key:'cancelled'},{}), [key])
        for states in [{},{key:'result'},{key:'race_void'}]:
            with self.assertRaises(ValueError):
                classify(doc,states,{})
        doc['races'][0]['result'] = dict(winningCombinations=[dict(combination='1-2-3',amount=100)])
        with self.assertRaises(ValueError):
            classify(doc,{key:'cancelled'}, {})
        with self.assertRaises(ValueError):
            classify(doc,{key:'result'}, {key:('1-2-3',200)})
        self.assertEqual(classify(doc,{key:'result'}, {key:('1-2-3',100)}), [])

    def test_weather_sample_bound(self):
        from observe import nearest_venues
        self.assertEqual(nearest_venues([('09:05',1,2),('09:00',1,1),('09:10',2,1),
                                         ('09:20',4,1),('09:12',3,1)]),
                         [(1,1,'09:00'),(2,1,'09:10'),(3,1,'09:12')])
