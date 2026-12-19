"""Read-only v14 study of observed first places by actual entry course."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, timedelta
import json
from math import sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DAILY = ROOT / 'data/research/v14-daily'
METHODS = ('逃げ', '差し', 'まくり', 'まくり差し', '抜き', '恵まれ')
METRICS = ('1着',) + METHODS
LEVELS = ('courses', 'venues', 'racers', 'racers_by_venue')
VENUES = {p['venue']: p['name'] for p in
          json.loads((ROOT / 'research/venue-profiles.json').read_text())['profiles']}


def rates(count, n):
    """Percentage and uncorrected Wilson score bounds, all in percentage points."""
    if not n:
        return None, None, None
    z = 1.959963984540054
    p = count / n
    center = (count + z*z/2) / (n + z*z)
    width = z * sqrt(count*(1-p) + z*z/4) / (n + z*z)
    return tuple(round(100*x, 4) for x in (p, max(0, center-width), min(1, center+width)))


def classify(race):
    status = race.get('status')
    if status in ('cancelled', 'race_void', 'unresolved'):
        return status, []
    if status not in ('result', 'trifecta_void'):
        return 'unknown_status', []
    if race.get('kimarite') not in METHODS:
        return 'missing_method', []
    boats = race.get('boats') or []
    if len(boats) != 6 or {b.get('boat') for b in boats} != set(range(1, 7)):
        return 'invalid_boats', []
    entries = []
    for b in boats:
        finish = b.get('finish')
        if finish in ('K0', 'K1'):
            if b.get('course') is not None:
                return 'withdrawal_conflict', []
            continue
        if finish not in ('01','02','03','04','05','06','F','L0','L1','S0','S1','S2'):
            return 'missing_finish', []
        if type(b.get('course')) is not int or not 1 <= b['course'] <= 6:
            return 'missing_course', []
        if type(b.get('registration')) is not int or not 1000 <= b['registration'] <= 9999:
            return 'missing_registration', []
        entries.append(b)
    for field in ('course', 'registration'):
        if len({b[field] for b in entries}) != len(entries):
            return 'duplicate_' + field, []
    if sum(b['finish'] == '01' for b in entries) != 1:
        return 'ambiguous_winner', []
    return None, entries


def aggregate(days):
    groups = {level: defaultdict(Counter) for level in LEVELS}
    seen, excluded, audit = set(), [], Counter()
    for day in days:
        for race in day['races']:
            venue = race['venue']
            key = (day['date'], venue, race['race'])
            if venue not in VENUES or not 1 <= race['race'] <= 12 or key in seen:
                raise ValueError(f'invalid or duplicate race: {key}')
            seen.add(key)
            audit['input'] += 1
            audit['withdrawn'] += sum(b.get('finish') in ('K0','K1') for b in race.get('boats') or [])
            reason, entries = classify(race)
            if reason:
                audit[reason] += 1
                excluded.append((*key, reason))
                continue
            audit['included'] += 1
            audit['trifecta_void_included'] += race['status'] == 'trifecta_void'
            audit['withdrawn_in_included'] += 6 - len(entries)
            for b in entries:
                course, reg = b['course'], b['registration']
                audit['starts'] += 1
                audit['lane_differs'] += course != b['boat']
                for level, v, r in (('courses', 0, 0), ('venues', venue, 0),
                                    ('racers', 0, reg), ('racers_by_venue', venue, reg)):
                    counts = groups[level][v, r, course]
                    counts['starts'] += 1
                    if b['finish'] == '01':
                        counts['1着'] += 1
                        counts[race['kimarite']] += 1
    for table in groups.values():
        if (sum(c['starts'] for c in table.values()) != audit['starts']
                or sum(c['1着'] for c in table.values()) != audit['included']
                or any(sum(c[m] for m in METHODS) != c['1着'] for c in table.values())):
            raise ValueError('group totals do not reconcile')
    return groups, audit, excluded


def read_days(end, length):
    if length < 1:
        raise ValueError('invalid length')
    days = []
    for i in reversed(range(length)):
        stamp = str(end - timedelta(days=i))
        day = json.loads((DAILY / f'{stamp}.json').read_bytes())
        if stamp != day['date'] or day['stats']['races'] != len(day['races']):
            raise ValueError(f'incomplete day: {stamp}')
        days.append(day)
    return days


def export(days, output):
    groups, audit, excluded = aggregate(days)
    start, end = days[0]['date'], days[-1]['date']
    output.mkdir(parents=True, exist_ok=True)
    headers = ['開始日','終了日','場番号','競艇場','登録番号','実進入コース','出走数','標本区分']
    for m in METRICS:
        headers.extend([m+'数',m+'率(%)',m+'下限95%(%)',m+'上限95%(%)'])
    for level, table in groups.items():
        with (output / f'{level}.csv').open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f, lineterminator='\n')
            writer.writerow(headers)
            for (venue, reg, course), counts in sorted(table.items()):
                n = counts['starts']
                row = [start, end, venue or '', VENUES.get(venue, '全場'), reg or '全選手',
                       course, n, '参考（30走未満）' if n < 30 else '30走以上']
                for m in METRICS:
                    row.extend([counts[m], *rates(counts[m], n)])
                writer.writerow(row)
    with (output/'excluded.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['日付','場番号','レース','除外理由'])
        writer.writerows(excluded)
    summary = dict(start=start, end=end, days=len(days), totals=dict(audit),
                   samples={k: {'groups':len(t), 'below_30':sum(c['starts'] < 30 for c in t.values())}
                            for k,t in groups.items()})
    (output/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--end', type=date.fromisoformat, required=True)
    parser.add_argument('--days', type=int, default=31)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(export(read_days(args.end, args.days), args.out))
