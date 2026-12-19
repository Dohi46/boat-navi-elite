"""Offline packaging. Supply a directory of first-published JSONs + git histories and a K cache."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
from datetime import date

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'v14-history'))
import collect

FIELDS = ('national_win_rate','local_win_rate','motor_top_2_percent','average_start_timing',
          'local_top_3_percent','exhibition_time')


def package(morning, cache):
    meta, forecasts, payouts = {}, {}, {}
    for path in sorted(collect.ARCHIVE.glob('20*.json')):
        day = path.stem
        if not '2026-11-18' <= day <= '2026-12-18':
            continue
        d = date.fromisoformat(day)
        raw = (cache / d.strftime('%y%m%d.lzh')).read_bytes()
        doc = collect.load(path)
        if hashlib.sha256(raw).hexdigest() != doc['sha256'] or collect.build(d,raw) != doc:
            raise ValueError('archive mismatch ' + day)
        amounts = {}
        for venue, block in re.findall(r'(?ms)^(\d\d)KBGN(.*?)^\1KEND',collect.decode(d,raw)):
            for race, pick, amount in re.findall(r'(?m)^ +(\d{1,2})R +([1-6]-[1-6]-[1-6]) +(\d+) ',block):
                key = f'{int(venue)}-{int(race)}'
                if key in amounts:
                    raise ValueError('ambiguous settlement')
                amounts[key] = [pick,int(amount)]
        if len(amounts) != doc['stats']['result']:
            raise ValueError('incomplete payouts ' + day)
        payouts[day] = amounts
        history = (morning/(path.name + '.hist')).read_text().splitlines()
        if not history:
            if day != '2026-12-15':
                raise ValueError('unexpected missing snapshot')
            meta[day] = None
            continue
        sha, published, message = history[-1].split('\t')
        original = (morning/path.name).read_bytes()
        data = json.loads(original)
        if (message != 'data: publish verified daily baseline' or data['date'] != day or
                data['engine'] != 'v13-reference-no-odds' or not re.fullmatch('[a-f0-9]{40}',sha)):
            raise ValueError('unexpected source')
        meta[day] = dict(commit=sha,published=published,sha256=hashlib.sha256(original).hexdigest(),
                         races=len(data['races']))
        rows = []
        for r in data['races']:
            if (r['result'] is not None or r['predictionPhase'] != 'before' or
                    r['raceDate'] != day or r['featureSchema'] != 'lane-v1'):
                raise ValueError('not pre-race')
            rows.append(dict(venue=r['venue'],race=r['race'],cutoff=r['cutoff'],captured=r['capturedAt'],
                             lanes=[[r['features'][str(i)][k] for k in FIELDS] for i in range(1,7)],
                             tickets=[[p['pick'],p['stake']] for p in r['picks']]))
        forecasts[day] = rows
    for name, data in [('morning',forecasts),('payouts',payouts)]:
        raw = json.dumps(data,separators=(',',':')).encode()
        (HERE/(name+'.json.gz')).write_bytes(gzip.compress(raw,mtime=0))
    (HERE/'sources.json').write_text(json.dumps(meta,indent=2)+'\n')


if __name__ == '__main__':
    package(*map(Path,sys.argv[1:]))
