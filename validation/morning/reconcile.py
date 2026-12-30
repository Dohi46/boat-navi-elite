"""Replay one main snapshot twice in isolation. Never publish or edit the checkout."""
import json
import subprocess
import sys
import tempfile
import urllib.request
from datetime import date
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / 'tools/settle_daily_predictions.cjs'


def check(raw, updated):
    a, b = raw['races'], updated['races']
    keys = {(int(r['venue']), int(r['race'])) for r in a}
    if len(keys) != len(a) or len(a) != len(b):
        raise ValueError('duplicate or missing race')
    for old, new in zip(a, b):
        if old != new and (old.get('result') or dict(new, result=None) != old):
            raise ValueError('changed forecast or previous settlement')
    done = [r['result'] for r in b if r.get('result')]
    totals = updated['settlement']
    if totals['settledRaces'] != len(done) or totals['pendingRaces'] != len(b)-len(done):
        raise ValueError('counts')
    for k in ('stake', 'payout'):
        if totals[k] != sum(r[k] for r in done) or totals[k] != sum(p[k] for r in done for p in r['picks']):
            raise ValueError(k)
    return dict(total=len(a), recovered=len(done)-sum(bool(r.get('result')) for r in a),
                pending=len(b)-len(done))


def replay(raw, source):
    day = date.fromisoformat(raw['date']).isoformat()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        file = root / 'data' / 'auto' / (day+'.json')
        file.parent.mkdir(parents=True)
        file.write_text(json.dumps(raw))
        (root/'source.json').write_text(json.dumps(source))
        preload = root/'offline.cjs'
        preload.write_text("global.fetch=async()=>({ok:true,json:async()=>require('./source.json')});")
        def run():
            subprocess.run(['node','--require',str(preload),str(SCRIPT)],cwd=root,check=True,timeout=30)
            return file.read_bytes()
        first = run()
        result = check(raw, json.loads(first))
        if run() != first:
            raise ValueError('non-idempotent settlement')
        return result


if __name__ == '__main__':
    day = date.fromisoformat(sys.argv[1])
    path = 'data/auto/'+day.isoformat()+'.json'
    raw = json.loads(subprocess.check_output(['gh','api','--method','GET',
        'repos/Dohi46/boat-navi-elite/contents/'+path+'?ref=main','-H','Accept: application/vnd.github.raw+json']))
    if raw['date'] != day.isoformat():
        raise ValueError('wrong snapshot date')
    with urllib.request.urlopen(day.strftime('https://boatraceopenapi.github.io/api/v1/%Y/%Y%m%d.json'),timeout=30) as f:
        print(replay(raw,json.load(f)))
