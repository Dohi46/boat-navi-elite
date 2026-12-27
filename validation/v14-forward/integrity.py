"""Research archive gate. Only restore into a fresh temporary directory."""
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile

from daily import OUT, ROOT, VERSION, START, JST, committed, decision, bulletin, settle_all
from model import old, check
from quality import audit
from water import coverage

FORWARD = OUT.relative_to(ROOT)
HISTORY = bulletin.ARCHIVE.relative_to(ROOT)


def read(path):
    return json.loads(path.read_bytes())


def reconcile(f, s, stamp):
    day = date.fromisoformat(f['day'])
    lock = datetime.fromisoformat(f['locked_at'])
    tickets = old.keyed(f['races'])
    old.keyed(f['races'] + f['excluded'])
    check(tickets and all(audit(r, lock, stamp, day) for r in tickets.values()),
          f'{day}: invalid capture, lock or commit time')
    if s is None:
        return []
    check(s['day']==f['day'] and s['version']==VERSION and
          datetime.fromisoformat(s['committed_at'])==stamp, 'settlement provenance')
    included = old.keyed(s['races'])
    check(set(included)<=set(tickets) and
          set(old.keyed(s['races']+s['excluded']))==set(old.keyed(f['races']+f['excluded'])),
          f'{day}: incomplete settlement')
    for k,r in included.items():
        source=tickets[k]
        expected=settle_all(source['tickets'],r['winner'],r['amount'],set(r['refund_boats']))
        check(r['day']==f['day'] and r['cutoff']==source['cutoff'] and
              all(r[name]==value for name,value in expected.items()), f'{day}: settlement mismatch {k}')
    return list(included.values())


def validate(root, stamp_for=committed):
    history=root/HISTORY
    out=root/FORWARD
    summary=read(out/'summary.json')
    check(summary['version']==VERSION,'summary version')
    check(bulletin.index(history)==(history/'coverage.csv').read_text(),'coverage mismatch')
    days=sorted(date.fromisoformat(p.stem) for p in history.glob('????-??-??.json'))
    check(len(days)>=30 and len(days)==(days[-1]-days[0]).days+1,'history gap')
    window=read(history/'window.json')
    stats=[{k:v for k,v in r.items() if k not in ('html','html_unresolved','bulletin')}
           for r in window['days']]
    check(window['start']==str(days[-7]) and window['end']==str(days[-1]) and stats==[
        dict(date=str(d),**read(history/f'{d}.json')['stats']) for d in days[-7:]],'window mismatch')
    for p in history.glob('????-??-??.json'):
        old.keyed(read(p)['races'])
    if read(history/'pending.json'):
        print('::warning::Official archive pending')
    forecasts={p.name:p for p in (out/'forecasts').glob('*.json')}
    for kind in ('settled','water'):
        check(all(p.name in forecasts for p in (out/kind).glob('*.json')), 'orphan '+kind)
    rows=[]
    today=datetime.now(JST).date()
    for i in range((today-START).days):
        day=START+timedelta(days=i)
        if f'{day}.json' not in forecasts:
            print(f'::warning::Missing forecast {day}. No backfill.')
    for name,path in sorted(forecasts.items()):
        f=read(path)
        check(f['version']==VERSION and f['day']==path.stem and
              START<=date.fromisoformat(path.stem)<=today,'forecast identity')
        dest=out/'settled'/name
        s=read(dest) if dest.exists() else None
        if not s and path.stem<str(today):
            print('::warning::Unsettled',name)
        rows.extend(reconcile(f,s,stamp_for(OUT/'forecasts'/name)))
        official=history/name
        if s and official.exists():
            check(s['sha256']==read(official)['sha256'],'official source mismatch')
        weather=out/'water'/name
        if weather.exists():
            w=read(weather)
            if 'coverage' in w:
                samples=w.get('races',[])
                check(w['day']==path.stem and w['sha256_baseline']==f['baseline_sha256']
                      and w['coverage']==coverage(samples,len(f['races'])),'weather mismatch')
                if 'error' not in w:
                    received=datetime.fromisoformat(w['received'])
                    check(set(old.keyed(samples))==set(old.keyed(f['races'])) and
                          received.astimezone(JST).date().isoformat()==path.stem and
                          received<=datetime.fromisoformat(f['locked_at']),'weather timing or keys')
        elif path.stem>='2026-12-27':
            print('::warning::No weather archive',name)
    for log in (out/'collection').glob('*.json'):
        event=read(log)
        check(event['slot'] in ('early','retry') and event['error'] and
              log.stem==event['day']+'-'+event['slot'],'collection log mismatch')
    expected=decision(rows)
    if summary['pending']:
        expected['decision']='pending'
    check(json.loads(json.dumps(dict(expected,pending=summary['pending'])))==summary,'summary mismatch')
    print('Verified',len(days),'official days,',len(rows),'evaluated races, pending:',summary['pending'])


def restore(archive, target, originals):
    target.mkdir()
    with zipfile.ZipFile(archive) as z:
        names=[n for n in z.namelist() if not n.endswith('/')]
        check(len(names)==len(originals) and set(names)==set(originals),'backup file list')
        for name in names:
            check(not Path(name).is_absolute() and '..' not in Path(name).parts,'unsafe path')
            dest=target/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(z.read(name))
            check(dest.read_bytes()==originals[name].read_bytes(),'backup content mismatch')


def backup(archive):
    paths=[str(FORWARD),str(HISTORY)]
    subprocess.run(['git','archive','--format=zip','-o',str(archive),'HEAD','--',*paths],
                   cwd=ROOT,check=True)
    originals={str(p.relative_to(ROOT)):p for folder in paths for p in (ROOT/folder).rglob('*') if p.is_file()}
    with tempfile.TemporaryDirectory() as tmp:
        restored=Path(tmp)/'restored'
        restore(archive,restored,originals)
        validate(restored)
        print('Restored and compared',len(originals),'files')


if __name__=='__main__':
    import sys
    backup(Path(sys.argv[1]).resolve())
