"""Read-only JST observations. Emit a single JSON record on stdout."""
import json
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'v14-forward'))
import water

ROOT = 'https://dohi46.github.io/boat-navi-elite/'
SLOTS = ('07:15', '07:30')
LOG = HERE.parents[1] / 'data/research/morning-observations'


def now():
    return datetime.now(water.JST)


def local(iso):
    stamp = datetime.fromisoformat(iso)
    if stamp.tzinfo is None:
        raise ValueError('timezone missing')
    return stamp.astimezone(water.JST)


def weather(stadiums, stamp):
    candidates = []
    available = {}
    groups = {name: [] for name in ('10-20','20-40','40-60','60+')}
    rows, missing, seen = [], Counter(), set()
    for venue, stadium in stadiums.items():
        for number, race in stadium['races'].items():
            key = int(venue), int(number)
            if key in seen:
                raise ValueError('duplicate race')
            seen.add(key)
            cutoff = datetime.strptime(race['closed_at'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=water.JST)
            day = str(stamp.date())
            if race['date'] != day or cutoff.date() != stamp.date():
                raise ValueError('wrong day')
            if cutoff <= stamp + timedelta(minutes=10):
                continue
            row = water.sample(dict(venue=key[0], race=key[1], cutoff=race['closed_at']), stadiums, stamp, day)
            if row['reason'] in ('partial', 'no_preview') and water.pending(race.get('result'), dict(date=day, stadium_number=key[0], race_number=key[1])):
                candidates.append((cutoff.isoformat(), *key))
            rows.append(row)
            minutes = (cutoff-stamp).total_seconds()/60
            bucket = '10-20' if minutes <= 20 else '20-40' if minutes <= 40 else '40-60' if minutes <= 60 else '60+'
            groups[bucket].append(row)
            if row.get("values"):
                available["%02d-%02d" % key] = sorted(row["values"])
            if row['reason'] == 'partial':
                for field in water.FIELDS:
                    if field not in row['values']:
                        missing[field + ('_null' if race['preview'].get(field) is None else '_invalid')] += 1
    return dict(official_candidates=nearest_venues(candidates), available_fields=available, total=len(seen), eligible=len(rows), coverage=water.coverage(rows, len(rows)),
                minutes_to_cutoff={k: water.coverage(v, len(v)) for k,v in groups.items()},
                reasons=Counter(x['reason'] for x in rows), missing=missing, observed_at=None)


def nearest_venues(candidates):
    # Sample one upcoming race per venue, independent of prediction inputs.
    selected = {}
    for deadline, venue, number in sorted(candidates):
        selected.setdefault(venue, (venue, number, deadline))
        if len(selected) == 3:
            break
    return list(selected.values())


def main_snapshot(day):
    # Pages may still serve a 404 after a successful baseline commit.
    def get(path):
        return json.loads(subprocess.check_output(
            ['gh', 'api', '--method', 'GET', 'repos/Dohi46/boat-navi-elite/contents/data/auto' + path
             + '?ref=main', '-H', 'Accept: application/vnd.github.raw+json'], timeout=10))
    files = get('')
    if not isinstance(files, list) or not files or len(files) >= 1000:
        raise ValueError('incomplete main listing')
    if day + '.json' not in [item['name'] for item in files]:
        return None
    baseline = get('/' + day + '.json')
    if not isinstance(baseline, dict) or baseline.get('date') != day:
        raise ValueError('invalid main snapshot')
    return baseline


def visible_coverage(doc, visible_at):
    """Lower bound at browser confirmation, among published predictions."""
    stamp = local(visible_at)
    keys = set()
    count = 0
    for race in doc['races']:
        key = int(race['venue']), int(race['race'])
        cutoff = datetime.strptime(race['cutoff'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=water.JST)
        if (key in keys or cutoff.date() != stamp.date() or doc['date'] != str(stamp.date())
                or race['raceDate'] != doc['date'] or not race['picks']):
            raise ValueError('invalid published race')
        keys.add(key)
        count += cutoff > stamp
    if not keys:
        raise ValueError('empty snapshot')
    return dict(before_cutoff=count, published=len(keys), lower_bound_pct=round(100*count/len(keys), 2))


def site(day):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path='/usr/bin/chromium')
        page = browser.new_page(timezone_id='Asia/Tokyo', service_workers='block')
        page.set_default_timeout(15000)
        page.route('**/*', lambda r: r.continue_() if r.request.method == 'GET' else r.abort())
        response = page.goto(ROOT, wait_until='domcontentloaded')
        if response.status != 200:
            raise ValueError('site HTTP '+str(response.status))
        page.locator('#goDailyPredictions').click()
        if page.locator('#dailyAutoDate').input_value() != day:
            raise ValueError('viewer date')
        page.locator('#dailyAutoStatus').get_by_text(day, exact=False).wait_for()
        page.locator('#dailyAutoRaces > details > summary').first.click()
        page.locator('#dailyAutoRaces details details > summary').first.click()
        pick = page.locator('#dailyAutoRaces details details .row strong').first
        pick.wait_for(state='visible')
        if not re.search(r'[1-6]-[1-6]-[1-6]', pick.inner_text()):
            raise ValueError('no rendered ticket')
        return now().isoformat()


def observe(clock=now):
    start = clock()
    day = str(start.date())
    out = dict(day=day, started=start.isoformat())
    slot = start.strftime('%H:%M')
    if slot in SLOTS:
        out['slot'] = slot
    if 7 <= start.hour <= 16:
        meta, stadiums = water.capture(day, clock)
        out['source'] = meta
        if stadiums:
            try:
                out['weather'] = weather(stadiums, local(meta['received']))
            except Exception as exc:
                out['weather_error'] = str(exc)[:160]
    try:
        with urlopen(ROOT+'data/auto/'+day+'.json?ts='+str(int(time.time()*1000)), timeout=12) as res:
            out['http'] = res.status
            doc = json.load(res)
            if doc['date'] != day or not doc['races'] or doc['engine'] != 'v13-reference-no-odds':
                raise ValueError('invalid baseline')
            out['json_at'] = clock().isoformat()
    except HTTPError as exc:
        out['http'] = exc.code
    except Exception as exc:
        out['fetch_error'] = str(exc)[:160]
    if slot in SLOTS and 'weather' in out:
        try:
            runs = json.loads(subprocess.check_output([
                'gh','api','repos/Dohi46/boat-navi-elite/actions/workflows/daily-predictions.yml/runs?branch=main&per_page=20',
                '--jq','.workflow_runs | map({status})'], timeout=15))
            out['active'] = any(x['status'] != 'completed' for x in runs)
            if out.get('http') == 404 or 'json_at' in out:
                existing = doc if 'json_at' in out else None
                if existing is None and not out['active']:
                    existing = main_snapshot(day)
                    out['main_saved'] = existing is not None
                payload = dict(existing=existing, runs=runs,
                               programs=dict(stadiums=stadiums))
                result = subprocess.check_output(['node',str(HERE/'timer.cjs')],input=json.dumps(payload).encode(),timeout=10)
                plan = json.loads(result)
                out['decision'] = 'proposed' if isinstance(plan, dict) else plan
                out['decision_at'] = clock().isoformat()
        except Exception as exc:
            out['decision_error'] = str(exc)[:160]
    if 'json_at' in out:
        try:
            out['visible_at'] = site(day)
            try:
                out['visible_coverage'] = visible_coverage(doc, out['visible_at'])
            except (ValueError, TypeError, KeyError) as exc:
                out['coverage_error'] = str(exc)[:160]
        except Exception as exc:
            out['viewer_error'] = str(exc)[:200]
    candidates = out.get('weather', {}).pop('official_candidates', [])
    for index, candidate in enumerate(candidates):
        try:
            from beforeinfo import compare
            sample = compare(candidate, clock)
        except Exception as exc:
            sample = dict(status='error', error=str(exc)[:160], prediction_allowed=False)
            if not index:
                out['official_error'] = sample['error']
        if not index and sample['status'] != 'error':
            out['official_weather'] = sample
        out.setdefault('official_samples', []).append(dict(sample, venue=candidate[0], race=candidate[1]))
    return out


def measured(row):
    slot = row.get('slot')
    if slot not in SLOTS or row.get('decision') not in ('proposed','saved','active','not-ready'):
        return False
    try:
        stamps = [local(x) for x in (row['started'],row['source']['received'],row['decision_at'])]
        return (all(s.strftime('%Y-%m-%d %H:%M') == row['day']+' '+slot for s in stamps)
                and stamps == sorted(stamps) and row['weather']['eligible'] > 0
                and (row['http']==404 or (row['http']==200 and bool(row.get('json_at')))))
    except (KeyError, TypeError, ValueError):
        return False


def summary(records):
    days = defaultdict(set)
    first = {}
    for r in records:
        day = r['day']
        days[day]
        if measured(r):
            days[day].add(r['slot'])
        if r.get('visible_at') and r.get('http') == 200:
            t = local(r['visible_at'])
            if str(t.date()) == day and local(r['json_at']) <= t:
                first[day] = min(t, first.get(day,t))
    return {day:dict(slots=sorted(days[day]), first_visible=first[day].isoformat() if day in first else None,
                     complete=days[day]==set(SLOTS) and day in first) for day in sorted(days)}


if __name__ == '__main__':
    if sys.argv[1:] == ['summary']:
        report = summary(json.loads(p.read_text()) for p in LOG.glob('*/*.json'))
        print(json.dumps(dict(days=report, complete=sum(x['complete'] for x in report.values()))))
    else:
        print(json.dumps(observe(),ensure_ascii=False))
