"""Read-only standalone monitoring report. Never writes into the archive."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys

from model import ARMS, HERE, START, VERSION, old
from daily import OUT, JST


def read(path):
    return json.loads(path.read_bytes())


def metrics(rows):
    return {arm: old.metrics(rows, arm) for arm in ARMS} if rows else {}


def report(root, today):
    summary = read(root / 'summary.json')
    pending = summary['pending']
    history, rows, issues = [], [], []
    duplicates = gaps = waiting = 0
    for offset in range((today - START).days + 1):
        day = str(START + timedelta(days=offset))
        files = [root / kind / (day + '.json') for kind in ('forecasts', 'settled')]
        record = dict(day=day, locked=0, count=0, status='', daily={}, total={})
        history.append(record)
        if not files[0].exists() and not files[1].exists():
            record['status'] = '当日未固定' if day == str(today) else '予想欠損'
            gaps += int(day != str(today))
            continue
        try:
            docs = [read(p) for p in files if p.exists()]
            if not files[0].exists() or any(d['day'] != day or d['version'] != VERSION for d in docs):
                raise ValueError('予想または日付・版の不一致')
            keys = []
            for doc in docs:
                ids = [(r['venue'], r['race']) for r in doc['races'] + doc['excluded']]
                duplicates += len(ids) - len(set(ids))
                if len(ids) != len(set(ids)):
                    raise ValueError('レース重複')
                keys.append(set(ids))
            forecast = docs[0]
            record['locked'] = len(forecast['races'])
            if len(docs) == 1:
                waiting += record['locked']
                record['status'] = '精算待ち' if day == str(today) else '精算未完了'
                gaps += int(day != str(today))
                continue
            settled = docs[1]
            valid = set(old.keyed(forecast['races']))
            group = sorted(settled['races'], key=lambda r: (r['cutoff'], r['venue'], r['race']))
            if keys[0] != keys[1] or not set(old.keyed(group)) <= valid or any(r['day'] != day for r in group):
                raise ValueError('精算対象の不足・不一致')
            daily = metrics(group)
            total = metrics(rows + group)
            rows.extend(group)
            record.update(count=len(group), daily=daily, total=total, status='精算済' if group else '全件除外')
        except (ValueError, KeyError, TypeError, OSError, AttributeError) as exc:
            gaps += 1
            record['status'] = '集計除外'
            issues.append(f'{day}  {exc}')
    totals = metrics(rows)
    days = sum(bool(r['count']) for r in history)
    if (days, len(rows)) != (summary['days'], summary['races']) or any(
            summary.get('arms', {}).get(a, {}).get('metrics') != m for a, m in totals.items()):
        issues.append('保存済み集計と不一致。以下は検証できた日だけの参考値です。')
    return dict(history=history, days=days, count=len(rows), totals=totals,
                version=VERSION, gaps=gaps, duplicates=duplicates, waiting=waiting,
                issues=issues, pending=pending)


def render(data):
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace('<', r'\u003c')
    return (HERE / 'dashboard.html').read_text().replace('/*DATA*/', payload)


if __name__ == '__main__':
    now = datetime.now(JST)
    data = report(OUT, now.date())
    data['asof'] = now.strftime('%Y-%m-%d %H:%M JST')
    from quality import generate
    content = render(data).replace("<footer>", generate(now.date())+"<footer>")
    with Path(sys.argv[1]).open('x', encoding='utf-8') as f:
        f.write(content)
