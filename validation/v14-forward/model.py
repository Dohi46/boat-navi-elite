"""Fixed candidate family. Reads no payouts, validation ledger or post-training results."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import unicodedata

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'v14-comparison'))
import compare as old

START = date(2026,12,20)
VERSION = '20261220-A'
ARMS = ('v13','v14','entry','method','racer','combined')
COLUMNS = ('national_win_rate','local_win_rate','motor_top_2_percent','average_start_timing',
           'local_top_3_percent','exhibition_time')
ORDER = np.array(old.ORDERS)
check = old.check


def program(day, raw):
    """Only read the lane and registration in the official pre-race B bulletin."""
    import lhafile
    archive = lhafile.LhaFile(io.BytesIO(raw))
    name = day.strftime('B%y%m%d.TXT')
    check(archive.namelist()==[name] and archive.infolist()[0].file_size < 5000000, 'program identity')
    text = unicodedata.normalize('NFKC',archive.read(name).decode('cp932'))
    check(text.startswith('STARTB') and text.strip().endswith('FINALB'), 'truncated program')
    result = {}
    for venue,block in re.findall(r'(?ms)^(\d\d)BBGN(.*?)^\1BEND',text):
        parts = re.split(r'(?m)^ *(\d{1,2})R +[^\n]*電話投票締切予定[^\n]*\n',block)
        for n,body in zip(parts[1::2],parts[2::2]):
            k = int(venue),int(n)
            check(k not in result,'duplicate program')
            rows = re.findall(r'(?m)^([1-6]) +(\d{4})',body)
            if [a for a,_ in rows]==list('123456') and len({b for _,b in rows})==6:
                result[k] = [int(b) for _,b in rows]
    check(bool(result),'no usable program')
    return result


def training():
    # Do not even open the former test period when training.
    train = {old.FIRST+timedelta(days=i): old.load_day(old.FIRST+timedelta(days=i))
             for i in range((old.FIT_END-old.FIRST).days+1)}
    inputs = old.unpack('morning')
    xs,ys = [],[]
    for d,races in train.items():
        h = old.prior({k:v for k,v in train.items() if (d-k).days>=2},d)
        for r in inputs[str(d)]:
            obs = races[old.key(r)]
            if obs['status']=='result':
                xs.append(old.features(r['lanes'],r['venue'],h))
                ys.append(old.actual_order(obs))
    return train,np.stack(xs),np.array(ys)


def v13_logits(lanes):
    # Reproduce the pre-odds ranking in the archived collector. Saved tickets are authoritative.
    x = np.array(lanes,dtype=float)
    valid = np.isfinite(x) & (x>0)
    weights = valid*np.array([.24,.18,.20,.14,.10,.14])
    z = (np.where(valid,x,0)-[0,0,0,.30,0,7.4])/[9,9,70,-.25,85,-1]
    s = np.divide((np.clip(z,0,1)*weights).sum(1),weights.sum(1),
                  out=np.full(6,.5),where=weights.sum(1)>0)
    s += [.17,.09,.04,0,-.04,-.08]
    return 3.5*(s[ORDER] @ np.array([.53,.30,.17])) + .16*(ORDER[:,0]==0)


def ranks(scores):
    return [old.PICKS[i] for i in np.argsort(-scores.round(12),kind='stable')]


class Models:
    def __init__(self,train,x,y):
        check(max(train)<=old.FIT_END,'future data in training')
        self.w = old.fit(x,y)
        self.h = old.prior(train,old.TEST_START)
        transitions = np.zeros((25,6,6))
        starts = np.zeros((25,6))
        wins = np.zeros((25,6,6))
        players = defaultdict(list)
        for races in train.values():
            for obs in races.values():
                if obs['status'] not in ('result','trifecta_void'):
                    continue
                boats = [b for b in obs['boats'] if b['finish'] not in ('K0','K1')]
                if any(b['course'] is None for b in boats):
                    continue
                for b in boats:
                    v,l,c = obs['venue'], b['boat']-1,b['course']-1
                    transitions[[0,v],l,c] += 1
                    starts[[0,v],c] += 1
                    won = b['finish']=='01'
                    if won:
                        wins[[0,v],c,old.METHODS.index(obs['kimarite'])] += 1
                    players[b['registration']].append((c,won))
        # Existing 30-start reference threshold as prior strength, fixed before forward scoring.
        mix = transitions[0]+1
        mix /= mix.sum(1,keepdims=True)
        local = transitions + 30*mix
        local /= local.sum(2,keepdims=True)
        national = (wins[0]+1)/(starts[0,:,None]+36)
        base = national.sum(1)
        self.entry = np.log((local@base)/(mix@base))
        # Venue deviations by observed winning method, weighted by national method shares.
        style = (wins+30*national)/(starts[:,:,None]+30)
        self.method = mix @ ((np.log(style/national)*(national/base[:,None])).sum(2)).T
        self.racer = {reg:np.log((sum(hit for c,hit in seq)+5)/
                                 (sum(base[c] for c,hit in seq)+5)) for reg,seq in players.items()}

    def tickets(self, lanes, venue, ids, saved):
        check(len(ids)==len(set(ids))==6 and all(1000<=i<=9999 for i in ids),'program ids')
        logits = v13_logits(lanes)
        check(len(set(saved))==5 and set(saved)==set(ranks(logits)[:5]),'baseline mismatch')
        x = old.features(lanes,venue,self.h)
        result = dict(v13=saved, v14=old.predict(x,self.w))
        effects = dict(entry=self.entry[venue],method=self.method[:,venue],
                       racer=np.array([self.racer.get(i,0.) for i in ids]))
        effects['combined'] = sum(effects.values())
        for name, delta in effects.items():
            result[name] = ranks(logits+delta[ORDER[:,0]])[:5]
        return result
