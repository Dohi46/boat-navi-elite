import copy
import csv
from datetime import timedelta
import json
import unittest
from unittest.mock import patch

import compare as c


def read_csv(name):
    with (c.HERE/'snapshot'/name).open(encoding='utf-8-sig') as stream:
        return list(csv.DictReader(stream))


class Comparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.morning = c.unpack('morning')
        cls.meta = json.loads((c.HERE/'sources.json').read_bytes())
        cls.pre = c.morning_inputs(cls.morning, cls.meta)

    def test_reject_lookahead_and_unfair_tickets(self):
        day = str(c.TEST_START)
        for field in ('result','course','kimarite','odds','payout'):
            bad = self.morning.copy()
            bad[day] = [dict(bad[day][0], **{field:1}), *bad[day][1:]]
            with self.assertRaisesRegex(ValueError,'unexpected field'):
                c.morning_inputs(bad, self.meta)
        late = self.meta.copy()
        late[day] = dict(late[day],published=day+'T23:59:59+09:00')
        with self.assertRaisesRegex(ValueError,'late'):
            c.morning_inputs(self.morning, late)
        bad = copy.deepcopy(self.morning)
        bad[day][0]['tickets'][1][1] = 200
        with self.assertRaisesRegex(ValueError,'unequal'):
            c.morning_inputs(bad, self.meta)

    def test_frozen_without_validation_results_or_payouts(self):
        def history(d):
            self.assertLessEqual(d,c.FIT_END)
            return c.load_day(d)
        with patch.object(c,'unpack',side_effect=AssertionError('opened payouts')):
            predicted, size = c.freeze(self.pre,history)
        self.assertEqual(size,2224)
        self.assertEqual(len(predicted),2129)
        self.assertEqual(min(d for d,_ in predicted),c.TEST_START)
        for (_, _), (old, new) in predicted.items():
            self.assertEqual(len(set(old)),5)
            self.assertEqual(len(set(new)),5)
        with self.assertRaisesRegex(ValueError,'future'):
            c.prior({c.FIT_END:{}}, c.FIT_END+timedelta(days=1))
        with self.assertRaisesRegex(ValueError,'future'):
            c.prior({c.TEST_START:{}}, c.LAST)

    def test_evaluation_includes_all_common_losses(self):
        ledger = read_csv('ledger.csv')
        covered = read_csv('coverage.csv')
        self.assertEqual(len(covered),4824)
        key = lambda r:(r['day'],r['venue'],r['race'])
        eligible = {key(r) for r in covered if r['split']=='validation' and r['reason']=='result'}
        self.assertEqual(len(ledger),len(eligible))
        self.assertEqual({key(r) for r in ledger}, eligible)
        self.assertEqual(len(ledger),2127)
        for r in ledger:
            raw = self.pre[c.date.fromisoformat(r['day'])][int(r['venue']),int(r['race'])]
            self.assertEqual(r['v13_tickets'].split(),[p for p,_ in raw['tickets']])
            for m in c.MODELS:
                tickets=r[m+'_tickets'].split()
                hits=int(r['winner'] in tickets)
                self.assertEqual(int(r[m+'_hit']),hits)
                self.assertEqual(int(r[m+'_net']),hits*int(r['amount'])+int(r[m+'_refund'])-500)

    def test_refund_evidence(self):
        records = json.loads((c.HERE.parent/'refund-audit/official-2026-12-06.json').read_bytes())
        official = c.keyed(records['races'])
        for r in read_csv('ledger.csv'):
            if r['day']=='2026-12-06':
                expected = official[int(r['venue']),int(r['race'])]
                self.assertEqual(expected['refundedBoats'],list(map(int,r['void_boats'].split())))
                self.assertEqual(expected['winningCombinations'],
                                 [dict(combination=r['winner'],amount=int(r['amount']))])

    def test_loss_streak_drawdown_and_neutral_return(self):
        events = [dict(v13_hit=h,v13_refund=r,v13_paid=p,v13_net=r+p-500)
                  for h,r,p in [(1,0,2000),(0,0,0),(0,500,0),(0,200,0),(1,0,300),(0,0,0)]]
        m = c.metrics(events,'v13')
        self.assertEqual((m['misses'],m['fully_refunded'],m['hits']),(3,1,2))
        self.assertEqual(m['max_miss_streak'],2)
        self.assertEqual(m['max_streak_loss'],800)
        self.assertEqual(m['max_drawdown'],1500)
        self.assertEqual(m['max_loss_from_start'],0)

    def test_duplicate_rejected(self):
        with self.assertRaisesRegex(ValueError,'duplicate'):
            c.keyed([dict(venue=1,race=1)]*2)

    def test_settlement(self):
        tickets = ['1-2-3','1-2-4','2-1-3','6-1-2','1-2-5']
        self.assertEqual(c.settle(tickets,'1-2-4',750,{'6'}),
                         dict(hit=1,refund=100,paid=750,net=350))
        with self.assertRaises(ValueError):
            c.settle(tickets,'1-2-4',750,{'4'})
