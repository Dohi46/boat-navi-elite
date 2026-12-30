import unittest
from datetime import timedelta
from observe import local, measured, summary, weather
from record import payload, wait_seconds

day = '2026-12-30'


def record(slot):
    stamp = day+'T'+slot+':01+09:00'
    return dict(day=day,slot=slot,started=stamp,source=dict(received=stamp),
                weather=dict(eligible=5),decision='proposed',decision_at=stamp,http=404)


class ObservationTests(unittest.TestCase):
    def test_two_slots_and_site_required(self):
        a,b = record('07:15'),record('07:30')
        stamp = day+'T12:23:00+09:00'
        site = dict(day=day,http=200,json_at=stamp,visible_at=stamp)
        for rows in ([a,b],[a,a,site],[a,b,dict(site,visible_at=None)]):
            self.assertFalse(summary(rows)[day]['complete'])
        self.assertTrue(summary([a,b,site,site])[day]['complete'])

    def test_no_backfill(self):
        a = record('07:15')
        for changes in [dict(http=500),dict(decision='outside'),dict(weather=dict(eligible=0)),
                        dict(decision_at=day+'T07:16:01+09:00')]:
            self.assertFalse(measured(dict(a,**changes)))
        t = local(day+'T07:10:00+09:00')
        self.assertEqual(wait_seconds(t),300)
        self.assertEqual(wait_seconds(t+timedelta(minutes=15)),300)
        self.assertEqual(wait_seconds(t+timedelta(minutes=35)),0)

    def test_sources_and_result_guard(self):
        t = local(day+'T07:15:00+09:00')
        race = dict(date=day,stadium_number=1,race_number=1,closed_at=day+' 08:30:00')
        race['preview'] = dict(race, wind_speed=0,wind_direction_number=99,wave_height=None)
        s={'1':{'races':{'1':race}}}
        report=weather(s,t)
        self.assertEqual(report['coverage']['wind_speed']['got'],1)
        self.assertEqual(report['missing'],{'wind_direction_number_invalid':1,'wave_height_null':1})
        race['result']={'payout':100}
        self.assertEqual(weather(s,t)['coverage']['wind_speed']['got'],0)
        self.assertEqual(weather(s,t+timedelta(minutes=65))['eligible'],0)

    def test_create_only(self):
        data=payload(record('07:30'))
        self.assertNotIn('sha',data)
        self.assertEqual(data['branch'],'research/result-v14-20261203')

class ResearchAuditTests(unittest.TestCase):
    def test_lead_time(self):
        t = local(day+'T07:15:00+09:00')
        races = {}
        for i, m in enumerate([10, 20, 40, 60, 61], 1):
            r = dict(date=day, stadium_number=1, race_number=i,
                     closed_at=(t+timedelta(minutes=m)).strftime('%Y-%m-%d %H:%M:%S'))
            r['preview'] = dict(r,wind_speed=0,wind_direction_number=1,wave_height=0)
            races[str(i)] = r
        groups = weather({'1':{'races':races}},t)['minutes_to_cutoff']
        self.assertEqual([x['complete']['got'] for x in groups.values()],[1]*4)

    def test_recovery_guards(self):
        from reconcile import check
        race = dict(venue=1,race=1,picks=[1],result=None)
        raw = dict(races=[race])
        saved = dict(races=[dict(race,result=dict(stake=100,payout=0,picks=[dict(stake=100,payout=0)]))],
                     settlement=dict(stake=100,payout=0,settledRaces=1,pendingRaces=0))
        self.assertEqual(check(raw,saved)['recovered'],1)
        self.assertEqual(check(saved,saved)['recovered'],0)
        for a,b in [(saved,raw),(dict(races=[race,race]),saved),(dict(races=[dict(race,picks=[2])]),saved),
                    (raw,dict(saved,settlement=dict(saved['settlement'],stake=200)))]:
            with self.assertRaises(ValueError):
                check(a,b)


class CoverageTests(unittest.TestCase):
    def test_strict_cutoff_and_bad_snapshots(self):
        from observe import visible_coverage
        r = dict(venue=1, race=1, raceDate=day, cutoff=day+' 10:00:00', picks=[{}])
        stamp = day+'T01:00:00+00:00'
        def coverage(rows):
            return visible_coverage(dict(date=day, races=rows), stamp)
        self.assertEqual(coverage([r, dict(r, race=2, cutoff=day+' 10:10:00')]),
                         dict(before_cutoff=1, published=2, lower_bound_pct=50.0))
        for rows in ([], [r,r], [dict(r,picks=[])], [dict(r,raceDate='2026-12-29')]):
            with self.assertRaises(ValueError):
                coverage(rows)


class MainSnapshotTests(unittest.TestCase):
    def test_pages_lag_and_uncertain_state(self):
        from unittest.mock import patch
        from observe import main_snapshot
        files = b'[{"name":"2026-12-30.json"}]'
        with patch('observe.subprocess.check_output', side_effect=[files,b'{"date":"2026-12-30"}']):
            self.assertEqual(main_snapshot(day)['date'], day)
        with patch('observe.subprocess.check_output', return_value=files):
            self.assertIsNone(main_snapshot('2026-12-31'))
        for replies in ([b'[]'], [files,b'null'], [TimeoutError()]):
            with patch('observe.subprocess.check_output', side_effect=replies):
                with self.assertRaises((ValueError, TimeoutError)):
                    main_snapshot(day)
