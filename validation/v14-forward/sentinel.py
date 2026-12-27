"""Pull-only watchdog for a dedicated research checkout and mounted offline volume."""
import argparse
from contextlib import redirect_stdout
from datetime import datetime, timedelta
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sys
import time
import zipfile

from integrity import FORWARD, HISTORY, ROOT, JST, START, read, validate, check

BRANCH='research/result-v14-20261203'
REMOTE='https://github.com/Dohi46/boat-navi-elite.git'
REQUEST='validation/v14-forward/request.json'


def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True,timeout=120,
                                   stderr=subprocess.PIPE).strip()


def fetch():
    for delay in (0,2,5):
        time.sleep(delay)
        try:
            git('fetch','--no-tags',REMOTE,'refs/heads/'+BRANCH)
            return git('rev-parse','FETCH_HEAD')
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            if delay==5:
                raise


def health(root, now):
    out=root/FORWARD
    history=root/HISTORY
    today=now.astimezone(JST).date()
    hour=now.astimezone(JST).hour
    yesterday=today-timedelta(days=1)
    alerts=set()
    if hour>=10 and read(history/'window.json')['end']<str(yesterday):
        alerts.add('history-stale')
    if read(history/'pending.json'):
        alerts.add('history-pending')
    request=read(root/REQUEST)
    if hour>=10 and request['day']!=str(today):
        alerts.add('trigger-stale')
    if hour>=14 and not (out/'forecasts'/f'{today}.json').exists() and request.get('slot')!='retry':
        alerts.add('retry-stale')
    pending=read(out/'summary.json')['pending']
    if any(d<str(today) or hour>=14 for d in pending):
        alerts.add('collection-error')
    for i in range((today-START).days+1):
        day=START+timedelta(days=i)
        name=f'{day}.json'
        if not (out/'forecasts'/name).exists():
            if day<today or hour>=14:
                alerts.add('forecast-missing/'+str(day))
            continue
        if day<yesterday or (day==yesterday and hour>=10):
            if not (out/'settled'/name).exists():
                alerts.add('settlement-missing/'+str(day))
        if str(day)>='2026-12-27':
            water=out/'water'/name
            if not water.exists() or read(water).get('error'):
                alerts.add('weather-failure/'+str(day))
    return alerts


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(folder, dest):
    meta=read(folder/'manifest.json')
    archive=folder/'archive.zip'
    check(meta['digest']==digest(archive),'corrupt archive')
    check((folder/'manifest.sha256').read_text()==digest(folder/'manifest.json'),'corrupt manifest')
    dest.mkdir()
    with zipfile.ZipFile(archive) as z:
        seen=set()
        for info in z.infolist():
            if info.is_dir():
                continue
            path=Path(info.filename)
            check(not path.is_absolute() and '..' not in path.parts and path not in seen
                  and (FORWARD in path.parents or HISTORY in path.parents or str(path)==REQUEST),
                  'unexpected archive entry')
            seen.add(path)
            target=dest/path
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as f:
                f.write(z.read(info))
    with redirect_stdout(io.StringIO()):
        validate(dest,lambda p:datetime.fromisoformat(meta['commits'][p.name]))
    return meta


def snapshot(store, sha, now):
    target=store/sha
    with tempfile.TemporaryDirectory(dir=store) as tmp:
        stage=Path(tmp)/'snapshot'
        if not target.exists():
            stage.mkdir()
            archive=stage/'archive.zip'
            git('archive','--format=zip','-o',str(archive),sha,'--',str(FORWARD),str(HISTORY),REQUEST)
            stamps={}
            for path in git('ls-tree','-r','--name-only',sha,str(FORWARD/'forecasts')).splitlines():
                dates=git('log','--format=%cI',sha,'--',path).splitlines()
                check(len(dates)==1,'forecast history changed')
                stamps[Path(path).name]=dates[0]
            meta=dict(sha=sha,digest=digest(archive),commits=stamps,created=now.isoformat())
            (stage/'manifest.json').write_text(json.dumps(meta))
            (stage/'manifest.sha256').write_text(digest(stage/'manifest.json'))
        dest=Path(tmp)/'restore'
        meta=verify(target if target.exists() else stage,dest)
        check(meta['sha']==sha,'snapshot identity')
        issues=health(dest,now)
        if stage.exists():
            stage.rename(target)
        return issues


def notify(state, issues, now, emit=print):
    prior=set(read(state)['active']) if state.exists() else set()
    for label, changes in [('ALERT',issues-prior),('RECOVERED',prior-issues)]:
        for key in sorted(changes):
            emit(f'{label} {key}')
    temp=state.with_suffix('.tmp')
    temp.write_text(json.dumps(dict(active=sorted(issues),checked=now.isoformat())))
    os.replace(temp,state)


def cycle(store, state, now):
    previous=set(read(state)['active']) if state.exists() else set()
    try:
        sha=fetch()
    except (OSError,subprocess.SubprocessError):
        notify(state,previous|{'communication'},now)
        return False
    try:
        issues=snapshot(store,sha,now)
        for folder in store.iterdir():
            if len(folder.name)==40 and folder.name!=sha and folder.is_dir():
                try:
                    meta=read(folder/'manifest.json')
                    check(meta['sha']==folder.name and meta['digest']==digest(folder/'archive.zip')
                          and (folder/'manifest.sha256').read_text()==digest(folder/'manifest.json'),
                          'damaged previous snapshot')
                except (OSError,ValueError,KeyError):
                    issues.add('corrupt/'+folder.name)
    except Exception as exc:
        notify(state,(previous-{'communication'})|{'backup-or-integrity'},now)
        print('Check failed:',type(exc).__name__,file=sys.stderr)
        return False
    notify(state,issues,now)
    return True


def drill():
    with tempfile.TemporaryDirectory() as tmp:
        store=Path(tmp)
        sha=git('rev-parse','HEAD')
        now=datetime.now(JST)
        issues=snapshot(store,sha,now)
        check(snapshot(store,sha,now)==issues,'replay mismatch')
        for issue in sorted(issues):
            print('::warning::Research health '+issue)
        print('Offline restore and idempotency OK',sha)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('volume',type=Path)
    parser.add_argument('state',type=Path)
    args=parser.parse_args()
    os.umask(0o077)
    with args.state.with_suffix('.lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return
        now=datetime.now(JST)
        if not args.volume.is_mount():
            prior=set(read(args.state)['active']) if args.state.exists() else set()
            notify(args.state,prior|{'volume-offline'},now)
            raise SystemExit(1)
        store=args.volume/'boat-nexus-v14'
        try:
            store.mkdir(exist_ok=True)
        except OSError:
            prior=set(read(args.state)['active']) if args.state.exists() else set()
            notify(args.state,prior|{'volume-write-failure'},now)
            raise SystemExit(1)
        if not cycle(store,args.state,now):
            raise SystemExit(1)


if __name__=='__main__':
    main()
