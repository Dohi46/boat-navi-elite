"""Paired JST-day bootstrap of hit/return rates and path-dependent risks."""
from collections import defaultdict
import numpy as np
from model import ARMS, old, check

NAMES = ('hit_pct','return_pct','max_miss_streak','max_drawdown')


def block(rows, arm):
    s = old.metrics(rows,arm)
    net = np.cumsum([0]+[r[arm+'_net'] for r in rows])
    seq = [r[arm+'_hit'] for r in rows if r[arm+'_refund']<500]
    prefix = seq.index(1) if 1 in seq else len(seq)
    suffix = seq[::-1].index(1) if 1 in seq else len(seq)
    return [len(rows),s['hits'],s['net'],max(net),min(net),s['max_drawdown'],
            prefix,suffix,s['max_miss_streak']]


def paths(blocks, draws):
    count,hits,bal,peak,dd,tail,streak = np.zeros((7,len(draws)))
    for col in draws.T:
        n,h,p,hi,lo,d,first,last,m = blocks[col].T
        dd = np.maximum.reduce([dd,d,peak-bal-lo])
        peak = np.maximum(peak,bal+hi)
        streak = np.maximum.reduce([streak,m,tail+first])
        tail = np.where(h>0,last,tail+last)
        count += n
        hits += h
        bal += p
    return np.column_stack((100*hits/count,100+bal/(5*count),streak,dd))


def summarize(rows, arms=ARMS):
    days = defaultdict(list)
    for r in sorted(rows,key=lambda x:(x['cutoff'],x['venue'],x['race'])):
        days[r['day']].append(r)
    ordered = [r for group in days.values() for r in group]
    n = len(days)
    check(n>0,'no settled races')
    draws = np.random.default_rng(140031).integers(0,n,(10000,n))
    result = {'days':n,'races':len(rows),'arms':{}}
    for arm in arms:
        metrics = old.metrics(ordered,arm)
        blocks = np.array([block(g,arm) for g in days.values()])
        exact = paths(blocks,np.arange(n)[None,:])[0]
        check(np.allclose(exact,[metrics[k] for k in NAMES],atol=.0001),'risk paths')
        values = paths(blocks,draws)
        if arm=='v13':
            base,ref = values,exact
        def bounds(a):
            if n<2:
                return None
            return np.percentile(a,[2.5,97.5],axis=0).T.round(4).tolist()
        result['arms'][arm] = dict(metrics=metrics,interval95=bounds(values),
                                   delta=(exact-ref).round(4).tolist(),delta95=bounds(values-base))
    result['columns'] = NAMES
    return result


def settle_all(predictions,winner,amount,refunds):
    check(set(predictions)==set(ARMS),'missing arm')
    row = {}
    for arm,tickets in predictions.items():
        for key,value in old.settle(tickets,winner,amount,refunds).items():
            row[f'{arm}_{key}'] = value
    return row
