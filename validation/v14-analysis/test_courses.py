import csv
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from courses import aggregate, classify, export, rates, read_days


def race(n=1, venue=1, winner=2, method='逃げ'):
    # Boat 2 took the inside, boat 1 entered course 2.
    boats = [dict(boat=i, registration=4000+i, course=c,
                  finish='01' if i == winner else '02')
             for i,c in enumerate([2,1,3,4,5,6], 1)]
    return dict(venue=venue, race=n, kimarite=method, status='result', boats=boats)


def day(*races):
    return dict(date='2026-12-18', races=races)


class CourseTest(unittest.TestCase):
    def test_actual_entry_and_denominator(self):
        days = [day(race(), race(2, winner=1, method='差し'), race(3, venue=2))]
        tables, totals, _ = aggregate(days)
        self.assertEqual(totals['lane_differs'], 6)
        self.assertEqual(tables['racers'][0,4002,1]['逃げ'], 2)
        self.assertEqual(tables['venues'][1,0,2]['差し'], 1)
        self.assertEqual(tables['racers_by_venue'][1,4001,2]['starts'], 2)
        self.assertNotIn((0,4002,2), tables['racers'])
        with TemporaryDirectory() as tmp:
            export(days, Path(tmp))
            with (Path(tmp)/'racers.csv').open(encoding='utf-8-sig') as f:
                rows = {r['登録番号']: r for r in csv.DictReader(f)}
            self.assertEqual(rows['4002']['逃げ率(%)'], '66.6667')
            self.assertEqual(rows['4001']['差し率(%)'], '33.3333')
            self.assertIn('参考', rows['4002']['標本区分'])

    def test_withdrawn_and_trifecta_void(self):
        r = race()
        r['boats'][-1].update(finish='K0', course=None)
        r['status'] = 'trifecta_void'
        tables, totals, _ = aggregate([day(r)])
        self.assertEqual(totals['starts'], 5)
        self.assertEqual(totals['trifecta_void_included'], 1)
        self.assertNotIn((0,0,6), tables['courses'])

    def test_excluded_cases(self):
        for status in ('cancelled','race_void','unresolved'):
            self.assertEqual(classify(dict(status=status))[0], status)
        for change, reason in [({'course':None},'missing_course'),({'course':1},'duplicate_course'),
                               ({'registration':4002},'duplicate_registration'),
                               ({'registration':None},'missing_registration'),
                               ({'finish':'01'},'ambiguous_winner')]:
            r = race()
            r['boats'][0].update(change)
            self.assertEqual(classify(r), (reason, []))
        self.assertEqual(classify(race(method=None))[0], 'missing_method')

    def test_duplicates(self):
        with self.assertRaisesRegex(ValueError,'duplicate'):
            aggregate([day(race(),race())])

    def test_wilson_and_zero(self):
        self.assertEqual(rates(0,0), (None,None,None))
        self.assertEqual(rates(0,1), (0,0,79.3451))
        self.assertEqual(rates(1,2), (50,9.4531,90.5469))

    def test_snapshot(self):
        days = read_days(date(2026,12,18),31)
        tables, audit, rejects = aggregate(days)
        self.assertEqual((audit['input'],audit['included'],audit['starts']), (4824,4708,28176))
        self.assertEqual((audit['cancelled'], audit['missing_course'], len(rejects)), (114,2,116))
        self.assertEqual(tables['courses'][0,0,1]['逃げ'],2598)
        self.assertEqual(len(tables['venues']),144)
        self.assertEqual(len(tables['racers']),8723)
        self.assertEqual(len(tables['racers_by_venue']),17864)
