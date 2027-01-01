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
    cancelled = totals.get('cancelledKeys', [])
    missing = [f"{int(r['venue'])}:{int(r['race'])}" for r in b if not r.get('result')]
    if totals.get('cancelledRaces', 0) != len(cancelled) or (cancelled and cancelled != missing):
        raise ValueError('inconsistent cancellation list')
    if totals['settledRaces'] != len(done) or totals['pendingRaces'] != len(b)-len(done)-len(cancelled):
        raise ValueError('counts')
    for k in ('stake', 'payout'):
        if totals[k] != sum(r[k] for r in done) or totals[k] != sum(p[k] for r in done for p in r['picks']):
            raise ValueError(k)
    return dict(total=len(a), recovered=len(done)-sum(bool(r.get('result')) for r in a),
                pending=len(b)-len(done)-len(cancelled))


def classify(doc, states, amounts):
    cancelled = []
    for race in doc['races']:
        key = int(race['venue']), int(race['race'])
        result = race.get('result')
        if states.get(key) == 'cancelled' and key not in amounts and result is None:
            cancelled.append(key)
            continue
        if states.get(key) != 'result' or key not in amounts or not result:
            raise ValueError(f'unresolved or conflicting result {key}')
        combo, amount = amounts[key]
        if result['winningCombinations'] != [dict(combination=combo, amount=amount)]:
            raise ValueError(f'official payout mismatch {key}')
    return cancelled


def official_cancellations(doc):
    import re
    sys.path.insert(0, str(SCRIPT.parents[1]/'validation'/'v14-history'))
    import collect
    day = date.fromisoformat(doc['date'])
    raw = collect.download(day)
    rows = collect.build(day, raw)['races']
    states = {(r['venue'], r['race']):r['status'] for r in rows}
    amounts = {}
    for venue, body in re.findall(r'(?ms)^(\d\d)KBGN(.*?)^\1KEND', collect.decode(day, raw)):
        for n, combo, amount in re.findall(r'(?m)^ +(\d{1,2})R +([1-6]-[1-6]-[1-6]) +(\d+) ',body):
            key = int(venue), int(n)
            if key in amounts:
                raise ValueError(f'ambiguous payout {key}')
            amounts[key] = combo, int(amount)
    return classify(doc, states, amounts)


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
        if result['pending']:
            result['official_cancelled'] = official_cancellations(json.loads(first))
        return result


def audit(day, now):
    from datetime import datetime, timedelta, timezone
    path = 'data/auto/'+day.isoformat()+'.json'
    raw = json.loads(subprocess.check_output(['gh','api','--method','GET',
        'repos/Dohi46/boat-navi-elite/contents/'+path+'?ref=main','-H','Accept: application/vnd.github.raw+json'], timeout=45))
    if raw['date'] != day.isoformat():
        raise ValueError('wrong snapshot date')
    cutoffs = [datetime.strptime(r['cutoff'], '%Y-%m-%d %H:%M:%S').replace(
        tzinfo=timezone(timedelta(hours=9))) for r in raw['races']]
    if any(t.date() != day for t in cutoffs) or now < max(cutoffs)+timedelta(minutes=30):
        raise ValueError('invalid date or too early for closing audit')
    missing = [(r['venue'], r['race']) for r in raw['races'] if not r.get('result')]
    if (raw.get('settlement') or {}).get('cancelledKeys'):
        counts = check(raw, raw)
        keys = [f'{v}:{n}' for v, n in official_cancellations(raw)]
        if keys != raw['settlement']['cancelledKeys']:
            raise ValueError('official cancellation mismatch')
        return dict(counts, cancelled=len(keys))
    if not missing:
        check(raw, raw)
        return dict(total=len(cutoffs), recovered=0, pending=0)
    print('::warning::Production unsettled', day, missing)
    with urllib.request.urlopen(day.strftime('https://boatraceopenapi.github.io/api/v1/%Y/%Y%m%d.json'),timeout=30) as f:
        return replay(raw,json.load(f))


if __name__ == '__main__':
    from datetime import datetime, timezone
    result = audit(date.fromisoformat(sys.argv[1]), datetime.now(timezone.utc))
    print('Sandbox only:', result)
    if result['pending'] != len(result.get('official_cancelled', [])):
        sys.exit('Missing results after replay')
