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

    def test_request_day_guard(self):
        with patch.object(daily,'run') as run:
            for offset in (-1,1):
                daily.dispatch(dict(day=str(START+timedelta(days=offset)),slot='retry'),self.now)
            run.assert_not_called()
            daily.dispatch(dict(day=str(START),slot='early'),self.now)
            run.assert_called_once_with(START,'early')

    def test_delayed_publication(self):
        from urllib.error import HTTPError
        missing=HTTPError('morning',404,'Not Found',{},None)
        with patch.object(daily,'datetime',wraps=datetime) as clock, \
                patch.object(daily.urllib.request,'urlopen') as fetch, \
                patch.object(daily.time,'sleep') as sleep:
            clock.now.return_value=self.now
            fetch.side_effect=missing
            with self.assertRaises(daily.AwaitingPublication):
                daily.morning(START,'early')
            sleep.assert_not_called()
            with self.assertRaises(daily.AwaitingPublication):
                daily.morning(START,'retry')
            self.assertEqual(sleep.call_count,18)
            self.assertEqual([c.args for c in sleep.call_args_list], [(420,)]*18)
            sleep.reset_mock()
            from unittest.mock import MagicMock
            response=MagicMock()
            response.__enter__.return_value.status=200
            response.__enter__.return_value.read.return_value=b'published'
            fetch.side_effect=[missing]*16+[response]
            self.assertEqual(daily.morning(START,'retry'),b'published')
            # 11:28 JST request, published 13:14 JST, next probe 13:20 JST.
            self.assertEqual(sum(c.args[0] for c in sleep.call_args_list),112*60)
            fetch.side_effect=HTTPError('morning',403,'Forbidden',{},None)
            with self.assertRaises(OSError) as err:
                daily.morning(START,'early')
            self.assertNotIsInstance(err.exception,daily.AwaitingPublication)

    def test_pending_does_not_hide_real_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch.multiple(daily,OUT=root,FORECASTS=root/'forecasts',RESULTS=root/'settled'), \
                    patch.object(daily,'forecast',side_effect=daily.AwaitingPublication('404')):
                daily.run(START,'early')
                self.assertEqual(json.loads((root/'summary.json').read_bytes())['pending'],{str(START):'404'})
                with self.assertRaises(SystemExit):
                    daily.run(START,'retry')
                daily.write(daily.FORECASTS/f'{START}.json',self.create(self.row))
                with patch.object(daily,'committed',side_effect=ValueError('invalid stamp')):
                    with self.assertRaises(SystemExit):
                        daily.run(START+timedelta(days=1),'early')

    def test_duplicate_settlement_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(daily,'RESULTS',Path(tmp)):
            r=dict(day=str(START),venue=1,race=1)
            daily.write(Path(tmp)/f'{START}.json',dict(version=daily.VERSION,day=str(START),races=[r,r]))
            with self.assertRaisesRegex(ValueError,'duplicate'):
                daily.settled_rows()

    @patch.object(daily.water,"capture",return_value=({},None))
    def test_no_lock_if_cutoff_passes_during_calculation(self, capture):
        doc=dict(date=str(START),engine='v13-reference-no-odds',races=[self.row])
        with tempfile.TemporaryDirectory() as tmp, patch.object(daily,'FORECASTS',Path(tmp)), \
                patch.object(daily,'morning',return_value=json.dumps(doc).encode()), \
                patch.object(daily,'download',return_value=b'B'), \
                patch.object(daily,'program',return_value=self.lineups), \
                patch.object(daily,'training',return_value=()), \
                patch.object(daily,'Models',return_value=self.model), \
                patch.object(daily,'datetime',wraps=datetime) as clock:
            clock.now.side_effect=[self.now,self.now+timedelta(hours=3)]
            with self.assertRaisesRegex(ValueError,'cutoff'):
                daily.forecast(START,'retry')
            self.assertFalse(list(Path(tmp).iterdir()))
