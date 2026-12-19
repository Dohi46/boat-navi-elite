"""Frozen 31-day research backtest. Production and browser code are never imported."""
import csv
from datetime import date, datetime, timedelta
import gzip
from itertools import permutations
import json
from pathlib import Path
import random
import sys
from zoneinfo import ZoneInfo
import numpy as np

HERE = Path(__file__).resolve().parent
DAILY = HERE.parents[1] / 'data/research/v14-daily'
FIRST = date(2026,11,18)
FIT_END = date(2026,12,2)
TEST_START = date(2026,12,4)
LAST = date(2026,12,18)
JST = ZoneInfo('Asia/Tokyo')
METHODS = ('逃げ','差し','まくり','まくり差し','抜き','恵まれ')
ORDERS = list(permutations(range(6), 3))
PICKS = ['-'.join(str(i+1) for i in seq) for seq in ORDERS]
STAKE = 100
COST = 500
MODELS = ('v13','v14')


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def unpack(name):
    return json.loads(gzip.decompress((HERE/(name+'.json.gz')).read_bytes()))


def key(row):
    return row['venue'],row['race']


def keyed(rows):
    result = {key(r):r for r in rows}
    check(len(result)==len(rows), 'duplicate race')
    return result


def morning_inputs(mornings, meta):
    dates = [FIRST + timedelta(days=i) for i in range((LAST-FIRST).days+1)]
    check(set(meta)==set(map(str,dates)), 'incomplete provenance')
    check(set(mornings)=={d for d in meta if meta[d]}, 'missing morning file')
    clean = {}
    for day in dates:
        source = meta[str(day)]
        rows = mornings.get(str(day),[])
        check(len(rows)==(source['races'] if source else 0), 'incomplete snapshot')
        for r in rows:
            check(set(r)=={'venue','race','lanes','tickets','cutoff','captured'}, 'unexpected field')
            deadline = datetime.strptime(r['cutoff'],'%Y-%m-%d %H:%M:%S').replace(tzinfo=JST)
            check(deadline.date()==day, 'wrong race date')
            for stamp in [source['published'],r['captured']]:
                t = datetime.fromisoformat(stamp.replace('Z','+00:00'))
                check(t.tzinfo and t < deadline, 'late snapshot')
            check(len(r['lanes'])==6 and all(len(x)==6 and all(
                v is None or (type(v) in (float,int) and np.isfinite(v)) for v in x)
                for x in r['lanes']), 'invalid features')
            tickets = r['tickets']
            check(len(tickets)==5 and len(set(p for p,_ in tickets))==5 and
                  all(p in PICKS and stake==STAKE for p,stake in tickets), 'unequal purchase terms')
        clean[day] = keyed(rows)
    return clean


def actual_order(r):
    order = []
    for rank in ('01','02','03'):
        match = [b['boat']-1 for b in r['boats'] if b['finish']==rank]
        check(len(match)==1, 'unverified finish or tie')
        order.append(match[0])
    check(tuple(order) in ORDERS, 'invalid order')
    return order


def load_day(day):
    doc = json.loads((DAILY/f'{day}.json').read_bytes())
    check(doc['date']==str(day) and len(doc['races'])==doc['stats']['races'], 'bad day')
    return keyed(doc['races'])


def prior(history, asof):
    # A two-calendar-day lag also applies to every training example.
    transitions = np.zeros((25,6,6))
    exposure = np.zeros(6)
    wins = np.zeros((6,6))
    for day, races in history.items():
        check(day<=FIT_END and day<=asof-timedelta(days=2), 'future history')
        for r in races.values():
            if r['status'] not in ('result','trifecta_void'):
                continue
            entries = [b for b in r['boats'] if not b['finish'].startswith('K')]
            if any(b['course'] is None for b in entries):
                continue
            for b in entries:
                lane, course = b['boat']-1, b['course']-1
                transitions[[0,r['venue']],lane,course] += 1
                exposure[course] += 1
                if b['finish']=='01':
                    wins[course,METHODS.index(r['kimarite'])] += 1
    pool = transitions[0]+1
    pool /= pool.sum(axis=1,keepdims=True)
    mixed = transitions + 30*pool
    mixed /= mixed.sum(axis=2,keepdims=True)
    return mixed @ ((wins+1)/(exposure[:,None]+36))


def features(lanes, venue, history):
    # Only frozen lane metrics; no actual race course, finish, odds or outcome.
    x = np.array(lanes,dtype=float)
    center = np.array([5,5,35,.17,50,6.8])
    scale = np.array([1.5,2,15,-.05,25,-.2])
    missing = ~np.isfinite(x) | (x<=0)
    z = np.clip((np.where(missing,center,x)-center)/scale,-3,3)
    return np.column_stack([np.eye(6),z,missing.astype(float),history[venue]*5])


def fit(x, order):
    # Three conditional softmax stages. Fixed ridge, no validation tuning.
    weights = []
    mask = np.ones(x.shape[:2],dtype=bool)
    idx = np.arange(len(x))
    for rank in range(3):
        y = order[:,rank]
        w = np.zeros(x.shape[2])
        for _ in range(30):
            score = np.where(mask,x@w,-np.inf)
            p = np.exp(score-score.max(axis=1,keepdims=True))
            p /= p.sum(axis=1,keepdims=True)
            mean = (x*p[:,:,None]).sum(axis=1)
            u = ((x-mean[:,None,:])*np.sqrt(p[:,:,None])).reshape(-1,len(w))
            step = np.linalg.solve(u.T@u + 20*np.eye(len(w)), (mean-x[idx,y]).sum(axis=0)+20*w)
            w -= step
            if np.max(abs(step)) < 1e-8:
                break
        else:
            raise ValueError('fit failed to converge')
        weights.append(w)
        mask[idx,y] = False
    return np.array(weights)


def predict(x, weights):
    s = weights @ x.T
    e = np.exp(s-s.max(axis=1,keepdims=True))
    a,b,c = np.array(ORDERS).T
    sums = e.sum(axis=1)
    prob = (e[0,a]/sums[0] * e[1,b]/(sums[1]-e[1,a]) *
            e[2,c]/(sums[2]-e[2,a]-e[2,b]))
    check(np.isclose(prob.sum(),1), 'invalid probabilities')
    return [PICKS[i] for i in np.argsort(-prob.round(12),kind='stable')[:5]]


def freeze(pre, read=load_day):
    # The reader cannot be called on embargo or test dates during prediction.
    train = {d:read(d) for d in pre if d<=FIT_END}
    xs, ys = [], []
    for day, results in train.items():
        h = prior({d:r for d,r in train.items() if (day-d).days>=2},day)
        for k,r in pre[day].items():
            if results[k]['status']=='result':
                xs.append(features(r['lanes'],r['venue'],h))
                ys.append(actual_order(results[k]))
    weights = fit(np.stack(xs),np.array(ys))
    h = prior(train,TEST_START)
    frozen = {}
    for day, rows in pre.items():
        if day < TEST_START:
            continue
        for k,r in rows.items():
            tickets = predict(features(r['lanes'],r['venue'],h),weights)
            frozen[day,k] = ([p for p,_ in r['tickets']], tickets)
    return frozen,len(ys)


def settle(picks, winner, amount, refunds):
    check(len(picks)==5 and len(set(picks))==5 and all(p in PICKS for p in picks),'bad tickets')
    check(winner in PICKS and amount>0 and not refunds.intersection(winner.split('-')), 'bad settlement')
    returned = STAKE * sum(bool(refunds.intersection(p.split('-'))) for p in picks)
    hit = winner in picks
    return {'hit':int(hit),'refund':returned,'paid':amount if hit else 0,
            'net':returned + (amount if hit else 0) - COST}


def evaluate(pre, frozen, payouts):
    ledger, audit = [], []
    for day,rows in pre.items():
        results = load_day(day)
        check(rows.keys() <= results.keys(), 'prediction outside official schedule')
        for k,official in results.items():
            status = official['status']
            check(status in ('cancelled','trifecta_void','race_void','result'), 'unknown result')
            split = 'train' if day<=FIT_END else 'gap' if day<TEST_START else 'validation'
            reason = 'missing_morning' if k not in rows else status
            audit.append(dict(day=str(day),venue=k[0],race=k[1],split=split,reason=reason,status=status))
            if split!='validation' or reason!='result':
                continue
            p13,p14 = frozen[day,k]
            winner,amount = payouts[str(day)][f'{k[0]}-{k[1]}']
            check(winner==PICKS[ORDERS.index(tuple(actual_order(official)))], 'payout order mismatch')
            refunds = {str(b['boat']) for b in official['boats'] if b['finish'][0] in 'FLK'}
            event = dict(day=str(day),cutoff=rows[k]['cutoff'],venue=k[0],race=k[1],
                         winner=winner,amount=amount,void_boats=' '.join(sorted(refunds)),
                         overlap=len(set(p13)&set(p14)))
            for model, tickets in zip(MODELS,(p13,p14)):
                event[model+'_tickets']=' '.join(tickets)
                event.update({model+'_'+field:v for field,v in settle(tickets,winner,amount,refunds).items()})
            ledger.append(event)
    ledger.sort(key=lambda x:(x['cutoff'],x['venue'],x['race']))
    check(len(ledger)==sum(r['split']=='validation' and r['reason']=='result' for r in audit),
          'incomplete evaluation')
    return ledger,audit


def metrics(rows, model):
    n = len(rows)
    check(n>0, 'empty sample')
    balance = peak = streak = worst = drawdown = min_balance = 0
    hits = refunds = paid = fully = worst_race = run_loss = worst_run = 0
    for row in rows:
        hit,refund,win,net = [row[f'{model}_{field}'] for field in ('hit','refund','paid','net')]
        hits += hit
        refunds += refund
        paid += win
        if refund == COST:
            fully += 1  # No exposure; neither a hit nor a losing event.
        elif hit:
            streak = run_loss = 0
        else:
            streak += 1
            run_loss -= net
        balance += net
        peak = max(peak,balance)
        min_balance = min(min_balance,balance)
        drawdown = max(drawdown,peak-balance)
        worst = max(worst,streak)
        worst_run = max(worst_run,run_loss)
        worst_race = max(worst_race,-net)
    return dict(races=n, hits=hits, misses=n-hits-fully, fully_refunded=fully,
                hit_pct=round(100*hits/n,4), stake=n*COST, refunds=refunds, payout=paid,
                return_pct=round(100*(refunds+paid)/(n*COST),4), net=balance,
                max_miss_streak=worst, max_streak_loss=worst_run, max_drawdown=drawdown,
                max_loss_from_start=-min_balance,max_race_loss=worst_race)


def differences(rows):
    return dict(n=len(rows), hits=sum(r['v14_hit']-r['v13_hit'] for r in rows),
                net=sum(r['v14_net']-r['v13_net'] for r in rows))


def bootstrap(daily):
    rng = random.Random(140031)
    draws = []
    for _ in range(10000):
        block = rng.choices(daily,k=len(daily))
        n = sum(d['n'] for d in block)
        draws.append((100*sum(d['hits'] for d in block)/n,100*sum(d['net'] for d in block)/(COST*n)))
    return np.percentile(draws,[2.5,97.5],axis=0).round(4).T.tolist()


def write_csv(path, rows):
    with path.open('w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def run(out):
    pre = morning_inputs(unpack('morning'),json.loads((HERE/'sources.json').read_bytes()))
    frozen, fitted = freeze(pre)
    ledger, audit = evaluate(pre,frozen,unpack('payouts'))
    out.mkdir(parents=True,exist_ok=True)
    write_csv(out/'ledger.csv',ledger)
    write_csv(out/'coverage.csv',audit)
    daily = []
    paired = []
    for day in sorted({r['day'] for r in ledger}):
        sample = [r for r in ledger if r['day']==day]
        paired.append(differences(sample))
        for m in MODELS:
            daily.append(dict(day=day,model=m,**metrics(sample,m)))
    write_csv(out/'daily.csv',daily)
    ci = bootstrap(paired)
    common = [r for r in ledger if max(r['v13_refund'],r['v14_refund'])<COST]
    both = [r for r in ledger if r['v13_hit'] and r['v14_hit']]
    summary = dict(train=fitted, validation_days=len(paired), validation=len(ledger),
                   models={m:metrics(ledger,m) for m in MODELS},
                   both_exposed={m:metrics(common,m) for m in MODELS},
                   delta=differences(ledger), hit_delta_95pp=ci[0], return_delta_95pp=ci[1],
                   identical_tickets=sum(r['overlap']==5 for r in ledger),
                   shared_wins=len(both), mean_overlap=round(sum(r['overlap'] for r in ledger)/len(ledger),4))
    for m in MODELS:
        exclusive = [r['amount'] for r in ledger if r[m+'_hit'] and not (r['v13_hit'] and r['v14_hit'])]
        summary[m+'_only'] = dict(n=len(exclusive),total=sum(exclusive),max=max(exclusive,default=0))
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    return summary


if __name__ == '__main__':
    print(run(Path(sys.argv[1])))
