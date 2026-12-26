import unittest
from datetime import datetime, timedelta
from quality import audit, winning_course, JST
from water import sample


class QualityTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,26,10,tzinfo=JST)
        self.day='2026-12-26'
        self.row=dict(venue=1,race=2,captured=self.now.isoformat(),cutoff=self.day+' 11:00:00')
        ids=dict(stadium_number=1,race_number=2,date=self.day)
        self.race=dict(**ids,closed_at=self.row['cutoff'],preview=dict(
            **ids,wind_speed=0,wave_height=2,wind_direction_number=12))

    def get(self):
        return sample(self.row,{'1':{'races':{'2':self.race}}},self.now,self.day)

    def test_water(self):
        self.assertEqual(self.get()['values']['wind_speed'],0)
        self.race['preview']['wave_height']=None
        self.assertEqual(self.get()['reason'],'partial')
        self.race['preview']['date']='2026-12-25'
        self.assertNotIn('values',self.get())

    def test_no_retrospective_weather(self):
        self.race['result']={'winner':1}
        self.assertNotIn('values',self.get())
        self.race.pop('result')
        self.now+=timedelta(hours=1)
        self.assertNotIn('values',self.get())

    def test_deadline(self):
        def passed(lock,stamp):
            return audit(self.row,self.now+timedelta(minutes=lock),
                         self.now+timedelta(minutes=stamp),self.now.date())
        self.assertTrue(passed(1,2))
        for pair in [(-1,2),(50,51),(1,60),(3,2)]:
            self.assertFalse(passed(*pair))

    def test_course_is_not_lane(self):
        b=dict(boat=1,finish='01',course=4)
        self.assertEqual(winning_course(dict(boats=[b])),4)
        b.pop('course')
        self.assertEqual(winning_course(dict(boats=[b])),0)

    def test_placeholder_and_result_evidence(self):
        result = dict(date=self.day, stadium_number=1, race_number=2,
                      technique_number=None, refunds=[], payouts={'win':[]},
                      racers={'1':dict(entry_number=1,number=1234,name='A',
                                       course_number=None,place_number=None,start_timing=None)})
        self.race['result']=result
        observed=self.get()
        self.assertEqual(observed['reason'],'ok')
        self.assertEqual(observed['received_at'],self.now.isoformat())
        self.assertIsNone(observed['observed_at'])
        for field,value in [('course_number',2),('start_timing',0),('place_number_source','F')]:
            result['racers']['1'][field]=value
            self.assertNotIn('values',self.get())
            result['racers']['1'][field]=None
        for change in [dict(technique_number=1),dict(payouts={'win':[{}]}),
                       dict(refunds=[1]),dict(wind_speed=0),dict(date='2026-12-25'),
                       dict(new_field='unknown')]:
            self.race['result']=dict(result,**change)
            self.assertNotIn('values',self.get())

    def test_field_coverage(self):
        from water import coverage
        rows=[self.get()]
        self.race['preview']['wave_height']=None
        rows.append(self.get())
        rates=coverage(rows,4)
        self.assertEqual(rates['wind_speed']['pct'],50)
        self.assertEqual(rates['wave_height']['pct'],25)
        self.assertEqual(rates['complete']['got'],1)
        self.assertEqual(coverage([],4)['complete']['pct'],0)
        self.assertIsNone(coverage([],0)['complete']['pct'])
