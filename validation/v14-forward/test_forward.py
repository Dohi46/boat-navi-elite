import copy
import csv
from datetime import datetime, timedelta
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import daily
from model import ARMS, HERE, START, COLUMNS, Models, old, training
from score import block, paths, NAMES


class ForwardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model=Models(*training())
        cls.date=START
        cls.now=datetime.combine(START,datetime.min.time(),old.JST)+timedelta(hours=8)
        archived=old.unpack('morning')['2026-12-18'][0]
        v,n=old.key(archived)
        ids=json.loads((HERE/'programs.json').read_bytes())['2026-12-18']['ids'][f'{v}-{n}']
        cls.lineups={(v,n):ids}
        cls.row=dict(venue=v,race=n,cutoff=str(START)+' 11:00:00',raceDate=str(START),
                     predictionPhase='before',featureSchema='lane-v1',
                     capturedAt=(cls.now-timedelta(minutes=1)).isoformat(),
                     features={str(i):dict(zip(COLUMNS,l)) for i,l in enumerate(archived['lanes'],1)},
                     picks=[dict(pick=p,stake=s) for p,s in archived['tickets']])

    def create(self,r):
        return daily.lock_inputs(START,self.now,dict(date=str(START),engine='v13-reference-no-odds',
                                 races=[r]),self.lineups,self.model)

    def test_after_race_fields_cannot_influence_tickets(self):
        original=self.create(self.row)
        changed=copy.deepcopy(self.row)
        changed.update(odds=999,course=6,kimarite='まくり')
        changed['features']['1']['finish']='01'
        self.assertEqual(original,self.create(changed))
        for arm in ARMS:
            self.assertEqual(len(set(original['races'][0]['tickets'][arm])),5)

    def test_cutoff_and_closed_results(self):
        for changes in [dict(result={'winner':'1-2-3'}),dict(cutoff=f'{START} 08:05:00'),
                        dict(capturedAt=(self.now+timedelta(seconds=1)).isoformat()),
                        dict(predictionPhase='after')]:
            with self.assertRaises(ValueError):
                self.create(dict(self.row,**changes))

    def test_cannot_backfill_and_cannot_overwrite(self):
        with self.assertRaises(ValueError):
            daily.lock_inputs(START-timedelta(days=1),self.now,{}, {},self.model)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'pred.json'
            daily.write(path,self.create(self.row))
            with self.assertRaises(FileExistsError):
                daily.write(path,{})

    def test_immutable_order_and_late_commit(self):
        payload=self.create(self.row)
        frozen=copy.deepcopy(payload)
        k=old.key(self.row)
        races={k:old.load_day(old.LAST)[k]}
        amounts={k:old.unpack('payouts')['2026-12-18'][f'{k[0]}-{k[1]}']}
        a=daily.settle(payload,self.now,races,amounts)
        self.assertEqual(payload,frozen)
        self.assertEqual(daily.settle(payload,self.now,races,amounts),a)
        self.assertEqual(len(a['races']),1)
        late=daily.settle(
            payload,self.now+timedelta(hours=3),races,amounts)
        self.assertEqual(late['excluded'][0]['reason'],'late_commit')
        self.assertFalse(late['races'])

    def test_next_day_persistence_and_idempotence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            k=old.key(self.row)
            obs={k:old.load_day(old.LAST)[k]}
            amounts={k:old.unpack('payouts')['2026-12-18'][f'{k[0]}-{k[1]}']}
            with patch.multiple(daily,OUT=root,FORECASTS=root/'forecasts',RESULTS=root/'settled'), \
                    patch.object(daily,'forecast'), patch.object(daily,'committed',return_value=self.now), \
                    patch.object(daily.bulletin,'download',return_value=b'K') as fetch, \
                    patch.object(daily,'official',return_value=(obs,amounts)):
                daily.write(daily.FORECASTS/f'{START}.json',self.create(self.row))
                daily.run(START)
                fetch.assert_not_called()
                daily.run(START+timedelta(days=1))
                before={p:p.read_bytes() for p in root.rglob('*.json')}
                daily.run(START+timedelta(days=1))
                self.assertEqual(before,{p:p.read_bytes() for p in root.rglob('*.json')})
                fetch.assert_called_once_with(START)
                self.assertEqual(json.loads((root/'summary.json').read_bytes())['races'],1)

    def test_banned_training_dates(self):
        with self.assertRaisesRegex(ValueError,'future'):
            Models({old.TEST_START:{}},None,None)

    def test_bootstrap_concatenation(self):
        def events(values):
            return [dict(v13_hit=int(x>0),v13_net=x,v13_paid=max(0,x+500) if x else 0,
                         v13_refund=500 if not x else 0) for x in values]
        days=[events([600,-500,-500]),events([-500,0]),events([-500,1200,-500])]
        draws=np.array([[0,1,2],[2,1,0],[1,1,1]])
        computed=paths(np.array([block(d,'v13') for d in days]),draws)
        for sample,observed in zip(draws,computed):
            exact=old.metrics([r for i in sample for r in days[i]],'v13')
            self.assertTrue(np.allclose(observed,[exact[k] for k in NAMES],atol=.0001))

    def test_no_promotion_from_replay(self):
        self.assertEqual(daily.decision([])['decision'],'pending')
        a=daily.decision([dict(day=str(START),cutoff=self.row['cutoff'],venue=1,race=1,
                         **daily.settle_all(self.create(self.row)['races'][0]['tickets'],'1-2-3',500,set()))])
        self.assertEqual(a['decision'],'hold')
        self.assertIsNone(a['arms']['combined']['delta95'])

    def test_exclusive_reconciliation(self):
        with (HERE/'snapshot/exclusive.csv').open(encoding='utf-8-sig') as f:
            data=list(csv.DictReader(f))
        self.assertEqual(len({(r['day'],r['venue'],r['race']) for r in data}),226)
        self.assertEqual(len([r for r in data if r['only']=='v13']),106)
        for r in data:
            self.assertIn(r['winner'],r[r['only']+'_tickets'].split())
            self.assertIn(r['method'],old.METHODS)
            for arm in ('v13','v14'):
                self.assertEqual(int(r[arm+'_rank'])<=5,arm==r['only'])
