"""Read the official fixed-width K daily bulletin. No prediction or app dependencies."""
import argparse
from collections import Counter
import csv
from datetime import date, datetime, timedelta
import hashlib
from http.client import HTTPException
import io
import json
import os
from pathlib import Path
import re
import tempfile
import time
import urllib.request
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / 'data/research/v14-daily'
METHODS = {'逃げ', '差し', 'まくり', 'まくり差し', '抜き', '恵まれ'}
COURSES = set(range(1, 7))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def url(day):
    return day.strftime('https://www1.mbrace.or.jp/od2/K/%Y%m/k%y%m%d.lzh')


def download(day):
    with urllib.request.urlopen(url(day), timeout=35) as response:
        require(response.status == 200, 'incomplete response')
        return response.read(2_000_001)


def decode(day, raw):
    import lhafile
    require(0 < len(raw) <= 2_000_000, 'unexpected compressed size')
    try:
        archive = lhafile.LhaFile(io.BytesIO(raw))
        name = day.strftime('K%y%m%d.TXT')
        require(archive.namelist() == [name], 'wrong bulletin name')
        require(archive.infolist()[0].file_size <= 5_000_000, 'unexpected bulletin size')
        return archive.read(name).decode('cp932')
    except lhafile.BadLhafile as exc:
        raise ValueError('damaged LZH') from exc


def boat_row(line):
    # CP932 byte offsets: lane 7, registration 9-12, actual entry 47 (one-based).
    raw = line.encode('cp932')
    require(re.match(rb'^  ..  [1-6] [0-9]{4} ', raw) and len(raw) >= 48, 'invalid boat row')
    code = raw[2:4].decode().strip()
    require(re.fullmatch(r'0[0-6]|K[01]|F|L[01]|S[012]', code), 'unknown finish code')
    entry = raw[46:47]
    require(entry in b' 123456' and raw[45:46] == raw[47:48] == b' ', 'entry column shifted')
    boat = dict(boat=int(raw[6:7]), registration=int(raw[8:12]), finish=code,
                course=None if entry == b' ' else int(entry))
    if entry == b' ':
        require(code.startswith(('K', 'L')), 'missing entry')
        boat['course_reason'] = 'withdrawn' if code.startswith('K') else 'late_start_no_course'
    return boat


def parse_detail(block, summary):
    require('進入' in block and 'ﾚｰｽﾀｲﾑ' in block, 'missing detail header')
    method = block.split('ﾚｰｽﾀｲﾑ', 1)[1].splitlines()[0].strip()
    boats = [boat_row(line) for line in block.splitlines() if re.match(r'^  ..  [1-6] ', line)]
    if re.search(r'(?m)^\s*レース不成立\s*$', block):
        require(summary.startswith('不成立') and not method, 'conflicting race void')
        return dict(status='race_void', kimarite=None, boats=[])
    require(method in METHODS, 'missing or unknown kimarite')
    status = 'trifecta_void' if summary.startswith('不成立') else 'result'
    require(re.match(r'^[1-6]-[1-6]-[1-6]\s+[1-9]\d*\s', summary) or status == 'trifecta_void',
            'unrecognized payout summary')
    require(re.search(r'３連単\s+' + re.escape(summary.split()[0]) + r'(?=\s|$)', block),
            'payout detail mismatch')
    return dict(status=status, kimarite=method, boats=sorted(boats, key=lambda b: b['boat']))


def parse(day, text):
    require(text.startswith('STARTK') and text.strip().endswith('FINALK'), 'truncated bulletin')
    blocks = re.findall(r'(?ms)^(\d\d)KBGN(.*?)^\1KEND', text)
    require(blocks and len(blocks) == text.count('KBGN') == text.count('KEND'), 'incomplete venue')
    races = []
    for venue, block in blocks:
        stamp = re.search(r'(\d{4})/ *(\d{1,2})/ *(\d{1,2})', block)
        require(stamp and date(*map(int, stamp.groups())) == day, 'venue date mismatch')
        parts = re.split(r'(?m)^ *(\d{1,2})R +[^\n]*H\d{4}m[^\n]*\n', block)
        summaries = re.findall(r'(?m)^ *(\d{1,2})R +([^\r\n]+)', parts[0])
        require(len(summaries) == 12, 'incomplete schedule')
        details = {int(n): body for n, body in zip(parts[1::2], parts[2::2])}
        require(len(details) == len(parts[1::2]), 'duplicate detail')
        for number, summary in summaries:
            n = int(number)
            if ''.join(summary.split()) == '中止':
                require(n not in details, 'conflicting cancellation')
                info = dict(status='cancelled', kimarite=None, boats=[])
            else:
                require(n in details, f'missing detail {venue}-{n}')
                info = parse_detail(details.pop(n), summary)
            races.append(dict(venue=int(venue), race=n, **info))
        require(not details, 'unexpected races')
    return sorted(races, key=lambda r: (r['venue'], r['race']))


def stats(races):
    keys = {(r['venue'], r['race']) for r in races}
    venues = {v for v, _ in keys}
    require(venues and len(keys) == len(races) == 12 * len(venues)
            and all(1 <= v <= 24 and 1 <= n <= 12 for v, n in keys), 'invalid or duplicate race')
    counts = Counter(r['status'] for r in races)
    result = dict(races=len(races), **{s: counts[s] for s in
                  ('result', 'trifecta_void', 'race_void', 'cancelled')})
    eligible = result['result'] + result['trifecta_void']
    boats = []
    for r in races:
        group = r['boats']
        if r['status'] in ('cancelled', 'race_void'):
            require(not group and r['kimarite'] is None, 'unexpected result')
            continue
        require(r['status'] in ('result', 'trifecta_void') and r['kimarite'] in METHODS, 'unknown status')
        require(len(group) == 6 and {b['boat'] for b in group} == COURSES, 'duplicate/missing boat')
        require(len({b['registration'] for b in group}) == 6 and
                all(1000 <= b['registration'] <= 9999 for b in group), 'bad registration')
        entries = [b['course'] for b in group if b['course'] is not None]
        require(len(entries) == len(set(entries)) and set(entries) <= COURSES, 'invalid course')
        for b in group:
            if b['course'] is None:
                require((b['finish'][0], b.get('course_reason')) in
                        [('K','withdrawn'), ('L','late_start_no_course')], 'missing entry evidence')
            else:
                require(not b['finish'].startswith('K') and 'course_reason' not in b, 'conflicting entry')
        boats.extend(group)
    reasons = Counter(b.get('course_reason') for b in boats)
    result.update(withdrawn=reasons['withdrawn'], late_start_no_course=reasons['late_start_no_course'],
                  unresolved=0)
    for field, got, total in [('kimarite', sum(bool(r['kimarite']) for r in races), eligible),
                              ('registration', len(boats), eligible * 6),
                              ('course', reasons[None], eligible * 6 - reasons['withdrawn'])]:
        result[field + '_got'] = got
        result[field + '_total'] = total
        result[field + '_pct'] = round(100 * got / total, 4) if total else None
    return result


def build(day, raw):
    races = parse(day, decode(day, raw))
    return dict(date=day.isoformat(), source=url(day), sha256=hashlib.sha256(raw).hexdigest(),
                stats=stats(races), races=races)


def load(path):
    doc = json.loads(path.read_bytes())
    day = date.fromisoformat(doc['date'])
    require(path.stem == doc['date'] and doc['source'] == url(day)
            and doc['stats'] == stats(doc['races']), 'invalid archive')
    return doc


def store(root, doc):
    path = root / (doc['date'] + '.json')
    payload = json.dumps(doc, ensure_ascii=False, separators=(',', ':')) + '\n'
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        staged = Path(tmp) / 'day'
        staged.write_text(payload, encoding='utf-8')
        try:
            os.link(staged, path)
        except FileExistsError:
            require(load(path) == doc, 'conflicting snapshot')


def ensure(day, root, cache=None, fetch=None, pause=time.sleep, before_store=None):
    if fetch is None:
        fetch = download
    path = root / f'{day}.json'
    if path.exists():
        return load(path)
    local = cache / day.strftime('%y%m%d.lzh') if cache else None
    errors = []
    for attempt in range(3):
        try:
            raw = local.read_bytes() if attempt == 0 and local and local.exists() else fetch(day)
            doc = build(day, raw)
        except (OSError, ValueError, EOFError, RuntimeError, HTTPException) as exc:
            errors.append(str(exc))
            if attempt < 2:
                pause(2 ** attempt)
            continue
        if before_store is not None:
            before_store(doc)
        store(root, doc)
        return doc
    raise ValueError(f'{day}: unresolved after three attempts: {errors}')


def index(root):
    docs = [load(p) for p in sorted(root.glob('????-??-??.json'))]
    require(docs, 'no validated days')
    buf = io.StringIO()
    writer = csv.DictWriter(buf, ['date', *docs[0]['stats']], lineterminator='\n')
    writer.writeheader()
    for doc in docs:
        writer.writerow(dict(date=doc['date'], **doc['stats']))
    return buf.getvalue()


def main():
    parser = argparse.ArgumentParser()
    yesterday = datetime.now(ZoneInfo('Asia/Tokyo')).date() - timedelta(days=1)
    parser.add_argument('--end', type=date.fromisoformat, default=yesterday)
    parser.add_argument('--days', type=int, default=30)
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    summary = ARCHIVE / 'coverage.csv'
    if args.check:
        require(not json.loads((ARCHIVE / 'pending.json').read_bytes()), 'unresolved days')
        days = sorted(date.fromisoformat(p.stem) for p in ARCHIVE.glob('????-??-??.json'))
        require(len(days) >= 30 and (days[-1] - days[0]).days + 1 == len(days), 'gap in history')
        require(index(ARCHIVE) == summary.read_text(), 'coverage mismatch')
        return
    require(1 <= args.days <= 30 and args.end <= yesterday, 'invalid date range')
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    log = ARCHIVE / 'pending.json'
    pending = json.loads(log.read_bytes()) if log.exists() else {}
    targets = {args.end - timedelta(days=i) for i in range(args.days)}
    targets.update(date.fromisoformat(d) for d in pending if date.fromisoformat(d) <= args.end)
    for day in sorted(targets):
        try:
            doc = ensure(day, ARCHIVE, args.cache)
            pending.pop(str(day), None)
            print(day, doc['stats']['races'], doc['stats']['course_pct'])
        except (OSError, ValueError) as exc:
            pending[str(day)] = str(exc)
    with tempfile.TemporaryDirectory(dir=ARCHIVE) as tmp:
        staged = Path(tmp) / 'pending'
        staged.write_text(json.dumps(pending, ensure_ascii=False, sort_keys=True) + '\n')
        os.replace(staged, log)
    if list(ARCHIVE.glob('*.json')):
        with tempfile.TemporaryDirectory(dir=ARCHIVE) as tmp:
            staged = Path(tmp) / 'summary'
            staged.write_text(index(ARCHIVE))
            os.replace(staged, summary)
    if pending:
        raise SystemExit(json.dumps(pending, ensure_ascii=False))


if __name__ == '__main__':
    main()
