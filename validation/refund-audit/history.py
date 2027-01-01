"""Offline verification of frozen snapshots against official K bulletins and refund pages."""
from datetime import date, datetime
from pathlib import Path
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'v14-history'))
import collect


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def evidence(snapshot, raw, pages):
    day = date.fromisoformat(snapshot['date'])
    doc = collect.build(day, raw)
    rows = {(r['venue'], r['race']): r for r in doc['races']}
    payouts = {}
    for venue, block in re.findall(r'(?ms)^(\d\d)KBGN(.*?)^\1KEND', collect.decode(day, raw)):
        for n, combo, amount in re.findall(r'(?m)^ +(\d{1,2})R +([1-6]-[1-6]-[1-6]) +(\d+) ', block):
            key = int(venue), int(n)
            check(key not in payouts, f'ambiguous result {key}')
            payouts[key] = combo, int(amount)
    proof, checked = [], 0
    for pred in snapshot['races']:
        if pred['predictionPhase'] != 'before':
            continue
        v, n = key = int(pred['venue']), int(pred['race'])
        check(pred['raceDate'] == str(day), 'wrong race date')
        check(datetime.fromisoformat(pred['capturedAt']) < datetime.fromisoformat(pred['cutoff']+'+09:00'),
              'late snapshot')
        row = rows[key]
        item = dict(venue=v, race=n, status=row['status'])
        proof.append(item)
        boats = sorted(b['boat'] for b in row['boats'] if b['finish'].startswith(('F','K','L')))
        if boats:
            page = (pages / f'{day}-{v}-{n}').read_text(encoding='utf8')
            check(f'racelist?rno={n}&amp;jcd={v:02}&amp;hd={day:%Y%m%d}' in page, 'wrong page')
            section = page.split('<th>返還</th>')[1].split('</tbody>')[0]
            ids = sorted(map(int, re.findall(r'is-type[1-6]">([1-6])</span>', section)))
            check(ids == boats, f'official refund conflict {key} {ids} {boats}')
            checked += 1
        if row['status'] in ('cancelled','trifecta_void'):
            check(key not in payouts, 'contradictory payout')
            continue
        check(row['status'] == 'result', 'unknown status')
        combo, amount = payouts[key]
        order = [b['boat'] for b in sorted(row['boats'], key=lambda b:b['finish'])
                 if b['finish'] in ('01','02','03')]
        check(combo == '-'.join(map(str, order)), f'finish conflict {key}')
        item.update(status='settled', refundedBoats=boats,
                    winningCombinations=[dict(combination=combo, amount=amount)])
    return dict(date=str(day), races=proof), checked, doc['sha256']


def verify(path, bulletins, pages):
    snap = json.loads(path.read_bytes())
    check(snap['date'] == path.stem, 'wrong snapshot')
    proof, checked, digest = evidence(snap, (bulletins/path.stem).read_bytes(), pages)
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp)/'evidence.json'
        file.write_text(json.dumps(proof))
        result = subprocess.run(['node',HERE/'audit.cjs',path,file],capture_output=True,check=False)
        check(result.stdout, result.stderr.decode())
        report = json.loads(result.stdout)
        check(result.returncode == 0, str([r['key'] for r in report['details']
              if r.get('savedConflict') or not r.get('savedMatchesWinningOnly',True)]))
    # Independently reconstruct each ticket's cash flow. Do not reuse saved payout totals.
    purchase = paid = withdrawn = cancelled = void = 0
    eligible = [r for r in snap['races'] if r['predictionPhase']=='before']
    for race, row in zip(eligible, proof['races'], strict=True):
        for pick in race['picks']:
            value = pick['stake']
            purchase += value
            if row['status'] == 'cancelled':
                cancelled += value
            elif row['status'] == 'trifecta_void':
                void += value
            elif set(map(int,pick['pick'].split('-'))).intersection(row['refundedBoats']):
                withdrawn += value
            elif row['winningCombinations'][0]['combination'] == pick['pick']:
                paid += value//100 * row['winningCombinations'][0]['amount']
    check([purchase, paid, withdrawn, cancelled, void, paid+withdrawn+cancelled+void] ==
          [report[k] for k in ('purchaseTotal','winningPayout','refundAmount','cancelledStake',
                               'voidStake','totalReturnedIncludingCancellations')], 'ledger conflict')
    del report['details']
    return dict(report, snapshotSha256=hashlib.sha256(path.read_bytes()).hexdigest(), excluded=len(snap['races'])-len(eligible), refundPages=checked, bulletinSha256=digest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('snapshots','bulletins','pages'):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    files = sorted(args.snapshots.glob('20??-??-??.json'))
    check(files, 'no snapshots')
    results = []
    for path in files:
        try:
            results.append(verify(path,args.bulletins,args.pages))
        except Exception as exc:
            print(path.stem,exc,file=sys.stderr)
    check(len(results)==len(files), 'incomplete audit')
    print(json.dumps(results,indent=2))
