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
