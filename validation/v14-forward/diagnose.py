"""Descriptive replay only. This module is never imported by the daily job."""
from model import Models, HERE, training, old, ranks, v13_logits, check, ARMS, ORDER
from score import summarize, settle_all
import json
import csv
from datetime import date
from collections import Counter
import numpy as np


def position(x,w,winner):
    s=w@x.T
    e=np.exp(s-s.max(axis=1,keepdims=True))
    a,b,c=ORDER.T
    total=e.sum(axis=1)
    p=(e[0,a]/total[0]*e[1,b]/(total[1]-e[1,a])*e[2,c]/(total[2]-e[2,a]-e[2,b]))
    return ranks(p).index(winner)+1


def run(out):
    out.mkdir(exist_ok=True,parents=True)
    model = Models(*training())
    programs=json.loads((HERE/'programs.json').read_text())
    morning={d:old.keyed(rows) for d,rows in old.unpack('morning').items()}
    with (HERE.parent/'v14-comparison/snapshot/ledger.csv').open(encoding='utf-8-sig') as f:
        ledger=list(csv.DictReader(f))
    rows,details=[],[]
    official={day:old.load_day(date.fromisoformat(day)) for day in programs}
    for row in ledger:
        day,v,n=row['day'],int(row['venue']),int(row['race'])
        lanes=morning[day][v,n]['lanes']
        ids=programs[day]['ids'][f'{v}-{n}']
        tickets=model.tickets(lanes,v,ids,row['v13_tickets'].split())
        check(tickets['v14']==row['v14_tickets'].split(),'changed frozen tickets')
        winner=row['winner']
        amount=int(row['amount'])
        settlement=settle_all(tickets,winner,amount,set(row['void_boats'].split()))
        rows.append(dict(day=day,venue=v,race=n,cutoff=row['cutoff'],**settlement))
        for arm in ('v13','v14'):
            check(settlement[arm+'_net']==int(row[arm+'_net']),'changed settlement')
        obs=official[day][v,n]
        check(ids==[b['registration'] for b in obs['boats']], 'lineup mismatch')
        if row['v13_hit']==row['v14_hit']:
            continue
        x=old.features(lanes,v,model.h)
        first=int(winner[0])
        boat=obs['boats'][first-1]
        # Remove the method composition while retaining each lane's total historical win mass.
        pooled=x.copy()
        pooled[:,18:]=x[:,18:].sum(1,keepdims=True)/6
        neutral=x.copy()
        neutral[:,18:]=x[:,18:].mean(axis=0)
        racer=x.copy()
        racer[:,[6,7,9,10,12,13,15,16]]=0
        info=dict(day=day,venue=v,race=n,only='v13' if row['v13_hit']=='1' else 'v14',
                  winner=winner,amount=amount,method=obs['kimarite'],lane=first,course=boat['course'],
                  registration=ids[first-1],overlap=row['overlap'],
                  v13_rank=ranks(v13_logits(lanes)).index(winner)+1,
                  v14_rank=position(x,model.w,winner),
                  neutral_method_rank=position(pooled,model.w,winner),
                  neutral_history_rank=position(neutral,model.w,winner),
                  neutral_profile_rank=position(racer,model.w,winner))
        for arm in ARMS:
            info[arm+'_tickets']=' '.join(tickets[arm])
        lost = tickets['v14' if info['only']=='v13' else 'v13']
        info['first_uncovered_position'] = next(i for i in (1,2,3)
            if not any(t[:2*i-1]==winner[:2*i-1] for t in lost))
        details.append(info)
    summary=summarize(rows)
    for name in ('v13','v14'):
        only=[r for r in details if r['only']==name]
        high=[r for r in only if r['amount']>=3000]
        def describe(group):
            return dict(races=len(group),payout=sum(r['amount'] for r in group),
                        winning_lane=Counter(r['lane'] for r in group),
                        winning_course=Counter(r['course'] for r in group),
                        method=Counter(r['method'] for r in group),
                        miss_position=Counter(r['first_uncovered_position'] for r in group),
                        moved=sum(r['course']!=r['lane'] for r in group),
                        first_missing=sum(not any(t.startswith(str(r['lane'])) for t in
                            r['v14_tickets' if name=='v13' else 'v13_tickets'].split()) for r in group),
                        **{k:sum(r[k]<=5 for r in group) for k in
                           ('neutral_method_rank','neutral_history_rank','neutral_profile_rank')})
        summary[name+'_only']=dict(all=describe(only),high=describe(high))
    old.write_csv(out/'exclusive.csv',details)
    (out/'historical.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    import sys
    run(old.Path(sys.argv[1]))
