import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dashboard import ARMS, START, VERSION, old, render, report, timedelta


class MonitorTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rows = []
        for n in range(2):
            day = str(START + timedelta(days=n))
            row = dict(day=day, venue=1, race=1, cutoff=day+' 12:00:00')
            for arm in ARMS:
                for k, v in dict(hit=0, refund=0, paid=0, net=-500).items():
                    row[arm+'_'+k] = v
            self.rows.append(row)
            for kind in ('forecasts', 'settled'):
                path = self.root / kind / (day+'.json')
                path.parent.mkdir(exist_ok=True)
                path.write_text(json.dumps(dict(day=day, version=VERSION, races=[row], excluded=[])))
        arms = {a: dict(metrics=old.metrics(self.rows, a)) for a in ARMS}
        (self.root/'summary.json').write_text(json.dumps(dict(
            days=2, races=2, arms=arms, pending={'sample': '</script><script>'})))

    def test_cross_day_risk_and_render(self):
        data = report(self.root, START+timedelta(days=1))
        self.assertFalse(data['issues'])
        last = data['history'][-1]
        for arm in ARMS:
            self.assertEqual(last['daily'][arm]['max_miss_streak'], 1)
            self.assertEqual(last['total'][arm]['max_miss_streak'], 2)
            self.assertEqual(last['total'][arm]['max_drawdown'], 1000)
        self.assertNotIn('</script><script>', render(data))

    def test_missing_duplicate_and_pending(self):
        first, second = sorted((self.root/'settled').glob('*.json'))
        doc = json.loads(first.read_bytes())
        doc['races'] *= 2
        first.write_text(json.dumps(doc))
        second.unlink()
        data = report(self.root, START+timedelta(days=3))
        self.assertEqual((data['count'], data['duplicates'], data['waiting']), (0, 1, 1))
        self.assertEqual(data['gaps'], 3)
        self.assertTrue(data['issues'])

    def test_partial_settlement(self):
        first = sorted((self.root/'settled').glob('*.json'))[0]
        doc = json.loads(first.read_bytes())
        doc['races'] = []
        first.write_text(json.dumps(doc))
        data = report(self.root, START+timedelta(days=1))
        self.assertEqual(data['count'], 1)
        self.assertTrue(data['issues'])
