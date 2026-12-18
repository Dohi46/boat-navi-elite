"""Build a daily research window from saved HTML and the official K inventory."""
import argparse
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import sys
import tempfile
from zoneinfo import ZoneInfo

import collect as c

sys.path.insert(0, str(c.ROOT))
from research.v14_daily import build as parse_html


def cached_pages(root, day):
    directory = root / day.isoformat()
    if not (directory / 'manifest.json').is_file():
        directory = root
    manifest = directory / 'manifest.json'
    if not manifest.is_file():
        return {}
    meta = json.loads(manifest.read_bytes())
    if meta.get('date') != day.isoformat():
        return {}
    parsed = parse_html(directory)
    return {(row['venue'], row['race']): row for row in parsed['races']}


def reconcile(doc, pages):
    """K defines the full race inventory, including races missing from predictions."""
    inventory = {(r['venue'], r['race']): r for r in doc['races']}
    c.require(pages.keys() <= inventory.keys(), 'HTML race outside official inventory')
    used = 0
    for key, page in pages.items():
        if page['status'] == 'unresolved':
            continue
        race = inventory[key]
        c.require((page['status'], page['kimarite']) == (race['status'], race['kimarite']),
                  f'HTML status or kimarite mismatch {key}')
        by_boat = {b['boat']: b for b in page['boats']}
        c.require(set(by_boat) == {b['boat'] for b in race['boats']}, f'HTML boats mismatch {key}')
        for boat in race['boats']:
            observed = by_boat[boat['boat']]
            for field in ('registration', 'course'):
                c.require(observed[field] == boat[field], f'HTML {field} mismatch {key}')
                boat[field] = observed[field]
        race['kimarite'] = page['kimarite']
        used += 1
    return used


def publish(path, content):
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        stage = Path(folder) / 'new'
        stage.write_text(content, encoding='utf-8')
        stage.replace(path)


def run(end, days, root, html_root, cache=None):
    c.require(1 <= days <= 30, 'invalid window')
    root.mkdir(parents=True, exist_ok=True)
    log = root / 'pending.json'
    pending = json.loads(log.read_bytes()) if log.exists() else {}
    window = [end - timedelta(days=i) for i in reversed(range(days))]
    targets = set(window) | {date.fromisoformat(d) for d in pending if d <= end.isoformat()}
    existing = sorted(date.fromisoformat(p.stem) for p in root.glob('????-??-??.json'))
    if existing:
        # Recover holes even after a missed trigger longer than the normal window.
        c.require((end - existing[0]).days < 3660, 'invalid archive range')
        targets.update(existing[0] + timedelta(days=i) for i in range((end-existing[0]).days+1)
                       if existing[0] + timedelta(days=i) not in existing)
    reports = []
    for day in sorted(targets):
        try:
            pages = cached_pages(html_root, day)
            doc = c.ensure(day, root, cache, before_store=lambda d: reconcile(d, pages))
            used = reconcile(doc, pages)
            pending.pop(str(day), None)
            if day in window:
                reports.append(dict(date=str(day), html=used, bulletin=doc['stats']['races']-used,
                                    html_unresolved=len(pages)-used, **doc['stats']))
        except (OSError, ValueError, KeyError, TypeError) as error:
            pending[str(day)] = str(error)
    publish(log, json.dumps(pending, ensure_ascii=False, sort_keys=True) + '\n')
    if any(root.glob('????-??-??.json')):
        publish(root / 'coverage.csv', c.index(root))
    if pending:
        raise ValueError(f'unresolved days: {pending}')
    report = dict(start=str(window[0]), end=str(end), days=reports)
    publish(root / 'window.json', json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return report


if __name__ == '__main__':
    yesterday = datetime.now(ZoneInfo('Asia/Tokyo')).date() - timedelta(days=1)
    parser = argparse.ArgumentParser()
    parser.add_argument('--end', type=date.fromisoformat, default=yesterday)
    parser.add_argument('--days', type=int, default=7)
    parser.add_argument('--html-root', type=Path, default=c.ROOT / 'validation/v14-history/html')
    parser.add_argument('--cache', type=Path)
    args = parser.parse_args()
    c.require(args.end <= yesterday, 'only completed JST days')
    result = run(args.end, args.days, c.ARCHIVE, args.html_root, args.cache)
    for item in result['days']:
        print(item['date'], item['races'], item['html'], item['course_pct'])
