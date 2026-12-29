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
