"""Run at the morning trigger on the research branch. Never backfill forecasts."""
from datetime import datetime, timedelta, date
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import urllib.request
from urllib.error import HTTPError
import os
import tempfile
import time
import water
from http.client import HTTPException

from model import ARMS, COLUMNS, HERE, START, VERSION, Models, check, old, program, training
from score import settle_all, summarize

sys.path.insert(0,str(HERE.parent/'v14-history'))
import collect as bulletin

ROOT = HERE.parents[1]
OUT = ROOT/'data/research/v14-forward'/VERSION
FORECASTS = OUT/'forecasts'
RESULTS = OUT/'settled'
JST = old.JST


def write(path, payload, replace=False):
    path.parent.mkdir(parents=True,exist_ok=True)
    data=json.dumps(payload,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n'
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged=Path(tmp)/'complete'
        staged.write_text(data,encoding='utf-8')
        if replace:
            os.replace(staged,path)
        else:
            os.link(staged,path)


class AwaitingPublication(OSError):
    pass


def morning(day, slot):
    url=f'https://dohi46.github.io/boat-navi-elite/data/auto/{day}.json'
    # Allow the delayed public producer to catch up, only on the second trigger.
    attempts=19 if slot=='retry' else 1
    for attempt in range(attempts):
        check(datetime.now(JST).date()==day,'expired request')
        try:
            return download(url)
        except OSError as exc:
            cause=exc.__cause__
            if not isinstance(cause,HTTPError) or cause.code!=404:
                raise
            if attempt+1==attempts:
                raise AwaitingPublication(str(exc)) from exc
            print('Waiting for morning publication',day,attempt+1,flush=True)
            time.sleep(300)


def download(url):
    try:
        with urllib.request.urlopen(url,timeout=35) as res:
            data = res.read(4_000_001)
            check(res.status==200 and len(data)<=4_000_000,'invalid response')
            return data
    except (OSError, HTTPException, ValueError) as exc:
        raise OSError(f'Forecast download failed: {url}: {exc}') from exc


def lock_inputs(day, now, doc, lineups, model):
    check(now.astimezone(JST).date()==day and day>=START, 'wrong forecast day')
    check(doc['date']==str(day) and doc['engine']=='v13-reference-no-odds','wrong source')
    eligible, excluded = [], []
    for (v,n),r in old.keyed(doc['races']).items():
        key = dict(venue=v,race=n)
        cutoff = datetime.strptime(r['cutoff'],'%Y-%m-%d %H:%M:%S').replace(tzinfo=JST)
        captured = datetime.fromisoformat(r['capturedAt'].replace('Z','+00:00'))
        reason = None
        if cutoff.date()!=day or r['raceDate']!=str(day) or r['predictionPhase']!='before':
            reason='wrong_phase'
        elif captured.tzinfo is None or captured>now or captured>=cutoff or r.get('result') is not None:
            reason='unverified_snapshot'
        elif now+timedelta(minutes=10)>=cutoff:
            reason='too_late'
        elif (v,n) not in lineups:
            reason='missing_program'
        elif r['featureSchema']!='lane-v1' or len(r['picks'])!=5 or any(p['stake']!=100 for p in r['picks']):
            reason='different_terms'
        if reason:
            excluded.append(dict(**key,reason=reason))
            continue
        lanes=[[r['features'][str(i)][k] for k in COLUMNS] for i in range(1,7)]
        ids=lineups[v,n]
        saved=[p['pick'] for p in r['picks']]
        tickets=model.tickets(lanes,v,ids,saved)
        eligible.append(dict(**key,cutoff=r['cutoff'],captured=r['capturedAt'],lanes=lanes,ids=ids,
                             tickets=tickets))
    check(eligible,'no eligible pre-cutoff races')
    return dict(version=VERSION,day=str(day),locked_at=now.isoformat(),races=eligible,excluded=excluded)


def forecast(day, slot):
    path=FORECASTS/f'{day}.json'
    if path.exists():
        return
    raw=morning(day,slot)
    b=download(day.strftime('https://www1.mbrace.or.jp/od2/B/%Y%m/b%y%m%d.lzh'))
    lineups=program(day,b)
    model=Models(*training())
    observation, stadiums=water.capture(day,lambda: datetime.now(JST))
    payload=lock_inputs(day,datetime.now(JST),json.loads(raw),lineups,model)
    payload.update(baseline_sha256=hashlib.sha256(raw).hexdigest(),program_sha256=hashlib.sha256(b).hexdigest())
    finished=datetime.now(JST)
    check(finished.date()==day and all(
        finished+timedelta(minutes=10)<datetime.fromisoformat(r['cutoff']).replace(tzinfo=JST)
        for r in payload['races']), 'cutoff changed during computation')
    payload['locked_at']=finished.isoformat()
    write(path,payload)
    try:
        if stadiums is not None:
            stamp=datetime.fromisoformat(observation['received'])
            check(stamp<=finished,'invalid preview time')
            observation['races']=[dict(venue=r['venue'],race=r['race'],
                **water.sample(r,stadiums,stamp,str(day))) for r in payload['races']]
        observation['coverage']=water.coverage(observation.get('races',[]),len(payload['races']))
        observation['locked_at']=payload['locked_at']
        observation['sha256_baseline']=payload['baseline_sha256']
        observation['skipped']=[{k:r.get(k) for k in ('venue','race','reason')}
                                for r in json.loads(raw).get('skipped',[]) if isinstance(r,dict)]
        write(OUT/'water'/path.name,observation)
    except (OSError,ValueError) as exc:
        print('::warning::Preview archive unavailable',exc)


def committed(path):
    # Full history is checked out in Actions; refuse edited or uncommitted forecasts.
    stamps=subprocess.check_output(['git','log','--format=%cI','--',str(path.relative_to(ROOT))],
                                   cwd=ROOT,text=True).splitlines()
    check(len(stamps)==1,'forecast absent or edited')
    return datetime.fromisoformat(stamps[0])


def official(day, raw):
    doc=bulletin.build(day,raw)
    cached=bulletin.ARCHIVE/f'{day}.json'
    if cached.exists():
        check(bulletin.load(cached)==doc,'conflicting bulletin')
    amounts={}
    for venue,body in re.findall(r'(?ms)^(\d\d)KBGN(.*?)^\1KEND',bulletin.decode(day,raw)):
        for race,pick,amount in re.findall(r'(?m)^ +(\d{1,2})R +([1-6]-[1-6]-[1-6]) +(\d+) ',body):
            k=int(venue),int(race)
            check(k not in amounts,'ambiguous payout')
            amounts[k]=pick,int(amount)
    return old.keyed(doc['races']),amounts


def settle(payload, stamp, races, amounts):
    day=payload['day']
    check(payload['version']==VERSION and date.fromisoformat(day)>=START,'not prospective')
    rows,excluded=[],list(payload['excluded'])
    for k,r in old.keyed(payload['races']).items():
        result=races[k]
        cutoff=datetime.strptime(r['cutoff'],'%Y-%m-%d %H:%M:%S').replace(tzinfo=JST)
        if max(stamp,datetime.fromisoformat(payload['locked_at']))>=cutoff:
            reason='late_commit'
        elif result['status'] in ('trifecta_void','race_void','cancelled'):
            reason=result['status']
        else:
            check(result['status']=='result','unresolved')
            pick,amount=amounts[k]
            check(pick==old.PICKS[old.ORDERS.index(tuple(old.actual_order(result)))],'winner mismatch')
            refunds={str(b['boat']) for b in result['boats'] if b['finish'][0] in 'FLK'}
            rows.append(dict(day=day,venue=k[0],race=k[1],cutoff=r['cutoff'],winner=pick,
                             amount=amount,refund_boats=sorted(refunds),
                             **settle_all(r['tickets'],pick,amount,refunds)))
            continue
        excluded.append(dict(venue=k[0],race=k[1],reason=reason))
    return dict(day=day,version=VERSION,races=rows,excluded=excluded,committed_at=stamp.isoformat())


def decision(rows):
    if not rows:
        return dict(version=VERSION,decision='pending',days=0,races=0)
    report=summarize(rows)
    report.update(version=VERSION,decision='hold')
    if report['days']>=30 and report['races']>=3000:
        # One predeclared primary comparison. Never auto-deploy.
        bounds=report['arms']['combined']['delta95']
        if bounds[1][0]>0 and bounds[0][0]>=0 and bounds[2][1]<=0 and bounds[3][1]<=0:
            report['decision']='review_only'
    return report


def settled_rows():
    rows=[]
    for path in sorted(RESULTS.glob('*.json')):
        doc=json.loads(path.read_bytes())
        check(doc['day']==path.stem and doc['version']==VERSION,'wrong settlement')
        check(all(r['day']==path.stem for r in doc['races']),'wrong race day')
        rows.extend(old.keyed(doc['races']).values())
    return rows


def run(today, slot='early'):
    if today<START:
        print('Waiting for first prospective day',START)
        return
    errors={}
    waiting=False
    try:
        forecast(today,slot)
    except AwaitingPublication as e:
        errors[str(today)]=str(e)
        waiting=slot=='early'
        print('::warning::Morning publication unavailable:',e)
    except (OSError,HTTPException,ValueError,KeyError,TypeError) as e:
        errors[str(today)]=str(e)
    for path in sorted(FORECASTS.glob('*.json')):
        day=date.fromisoformat(path.stem)
        dest=RESULTS/path.name
        if day>=today or dest.exists():
            continue
        try:
            stamp=committed(path)
            payload=json.loads(path.read_bytes())
            check(payload['day']==str(day),'wrong day')
            raw=bulletin.download(day)
            result=settle(payload,stamp,*official(day,raw))
            result['sha256']=hashlib.sha256(raw).hexdigest()
            write(dest,result)
        except (OSError,HTTPException,ValueError,KeyError,TypeError) as e:
            errors[str(day)]=str(e)
    if str(today) in errors:
        log=OUT/'collection'/f'{today}-{slot}.json'
        try:
            if not log.exists():
                write(log,dict(day=str(today),slot=slot,error=errors[str(today)]))
        except OSError as exc:
            print('::warning::Collection log unavailable',exc)
    rows=settled_rows()
    report=decision(rows)
    report['pending']=errors
    if errors:
        report['decision']='pending'
    write(OUT/'summary.json',report,replace=True)
    print('Settled',len(rows),'decision',report['decision'])
    if errors and not (waiting and len(errors)==1):
        raise SystemExit(str(errors))


def dispatch(request, now):
    today=now.astimezone(JST).date()
    if request['day']!=str(today):
        print('Ignoring stale or future request',request['day'])
        return
    check(request['slot'] in ('early','retry'),'invalid slot')
    run(today,request['slot'])


if __name__=='__main__':
    dispatch(json.loads((HERE/'request.json').read_bytes()),datetime.now(JST))
