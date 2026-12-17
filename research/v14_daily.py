"""python -m research.v14_daily PROBE_DIR ARCHIVE_DIR (one official day per run)."""
from collections import Counter
from datetime import date
import json
import os
from pathlib import Path
import sys
import tempfile

from .parse_official_results import parse_race
from .result_status_sidecar import inspect_page


def build(directory):
    manifest = json.loads((directory / 'manifest.json').read_bytes())
    day = date.fromisoformat(manifest['date']).isoformat()
    entries = {}
    for row in manifest['rows']:
        key = row['venue'], row['race']
        if (any(type(x) is not int for x in key) or not 1 <= key[0] <= 24
                or not 1 <= key[1] <= 12 or key in entries):
            raise ValueError(f'invalid or duplicate race: {key}')
        entries[key] = row
    if not entries or any(manifest.get(k, len(entries)) != len(entries) for k in ('input', 'unique')):
        raise ValueError('incomplete manifest')

    races = []
    for (venue, race), row in sorted(entries.items()):
        record = dict(venue=venue, race=race, status='unresolved', boats=[], kimarite=None)
        races.append(record)
        if row.get('http') != 200 or row.get('status') == 'unresolved':
            record['reason'] = row.get('missing_reason') or 'unverified_response'
            continue
        try:
            source = (directory / f'{venue:02d}-{race:02d}.html').read_text(encoding='utf-8')
            evidence = inspect_page(source, day, venue, race)
        except (OSError, ValueError):
            record['reason'] = 'missing_or_unreadable_html'
            continue
        status = evidence['status']
        if status == 'unresolved' or status != row.get('status'):
            record['reason'] = evidence.get('missing_reason', 'manifest_conflict')
            continue
        if status in ('cancelled', 'race_void'):
            record.update(status=status, reason=status)
            continue
        result = parse_race(source, allow_tied_first=True)
        record.update(status=status, kimarite=result['kimarite'], boats=result['boats'])
        for boat in record['boats']:
            if boat['course'] is None:
                boat['course_reason'] = 'withdrawn' if boat['finish'] == '欠' else 'not_verified'

    eligible = [r for r in races if r['status'] not in ('cancelled', 'race_void')]
    boats = [b for r in eligible for b in r['boats']]
    withdrawn = sum(b['finish'] == '欠' for b in boats)
    def rate(have, total):
        return dict(have=have, total=total, rate=have / total if total else None)
    stats = dict(statuses=dict(Counter(r['status'] for r in races)),
                 reasons=dict(Counter(r['reason'] for r in races if 'reason' in r)),
                 course_reasons=dict(Counter(b['course_reason'] for b in boats if 'course_reason' in b)),
                 kimarite=rate(sum(bool(r['kimarite']) for r in eligible), len(eligible)),
                 registrations=rate(len(boats), len(eligible) * 6),
                 courses=rate(sum(b['course'] is not None for b in boats), len(eligible) * 6 - withdrawn))
    return dict(date=day, total=len(races), stats=stats, races=races)


def save(report, archive):
    """Publish a complete file atomically; identical replays do nothing."""
    day = date.fromisoformat(report['date']).isoformat()
    archive.mkdir(parents=True, exist_ok=True)
    target = archive / (day + '.json')
    payload = (json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()
    with tempfile.TemporaryDirectory(dir=archive) as tmp:
        staged = Path(tmp) / 'report'
        staged.write_bytes(payload)
        try:
            os.link(staged, target)
        except FileExistsError:
            if target.is_symlink() or target.read_bytes() != payload:
                raise ValueError(f'conflicting snapshot for {day}')
            return 'unchanged'
    return 'created'


if __name__ == '__main__':
    source, archive = map(Path, sys.argv[1:])
    report = build(source)
    print(json.dumps(report['stats'], ensure_ascii=False))
    if report['stats']['statuses'].get('unresolved'):
        raise SystemExit('Incomplete day: resolve missing evidence before archiving')
    print(save(report, archive))
