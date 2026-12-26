"""Isolated public preview observations. No model inputs."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import urllib.request

URL = 'https://boatraceopenapi.github.io/api/v1/today.json'


FIELDS = ('wind_direction_number', 'wind_speed', 'wave_height')
JST = timezone(timedelta(hours=9))


def empty(value):
    # 0 and False are populated fields, not missing data.
    if isinstance(value, dict):
        return all(empty(v) for v in value.values())
    if isinstance(value, list):
        return not value
    return value is None or value == ''


def pending(result, identity):
    if result is None:
        return True
    if not isinstance(result, dict):
        return False
    for key, value in result.items():
        if key in identity:
            if value != identity[key]:
                return False
        elif key == 'racers' and isinstance(value, dict):
            for lane, racer in value.items():
                if lane not in '123456' or len(lane)!=1 or not isinstance(racer, dict):
                    return False
                for field, item in racer.items():
                    if field == 'entry_number':
                        if str(item) != lane:
                            return False
                    elif field not in ('name','number','number_source') and not empty(item):
                        return False
        elif not empty(value):
            return False
    return True


def coverage(rows, total):
    counts = {k:sum(k in r.get('values', {}) for r in rows) for k in FIELDS}
    counts['complete'] = sum(r['reason']=='ok' for r in rows)
    return {key:dict(got=n, total=total, pct=round(100*n/total, 2) if total else None)
            for key,n in counts.items()}


def sample(row, stadiums, stamp, day):
    v, n = row['venue'], row['race']
    try:
        race = stadiums[str(v)]['races'][str(n)]
        preview = race.get('preview')
        if not preview:
            return dict(reason='no_preview')
        if any((x['date'], x['stadium_number'], x['race_number']) != (day, v, n)
               for x in (race, preview)):
            return dict(reason='identity')
        identity = dict(date=day, stadium_number=v, race_number=n)
        if not pending(race.get('result'), identity):
            return dict(reason='result_or_ambiguous')
        cutoff = datetime.strptime(row['cutoff'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=JST)
        if (stamp.tzinfo is None or race['closed_at'] != row['cutoff']
                or str(stamp.astimezone(JST).date()) != day or stamp >= cutoff):
            return dict(reason='unsafe_time')
        values = {}
        for key in FIELDS:
            val = preview.get(key)
            if type(val) in (int, float) and 0 <= val < float('inf'):
                if key != 'wind_direction_number' or (val <= 17 and int(val)==val):
                    values[key] = val
        return dict(values=values, received_at=stamp.isoformat(), observed_at=None,
                    kind='race_preview', reason='ok' if len(values)==3 else 'partial')
    except (KeyError, TypeError, AttributeError, ValueError):
        return dict(reason='invalid_preview')


def capture(day, now):
    attempted = now().isoformat()
    try:
        with urllib.request.urlopen(URL, timeout=6) as response:
            raw = response.read(5000001)
            if response.status != 200 or len(raw)>5000000:
                raise ValueError('response')
        stamp = now()
        stadiums = json.loads(raw)['programs']['stadiums']
        return dict(day=str(day), source=URL, attempted_at=attempted, received=stamp.isoformat(),
                    sha256=hashlib.sha256(raw).hexdigest()), stadiums
    except Exception as exc:
        # Optional telemetry must not prevent locking or settlement.
        return dict(day=str(day), source=URL, attempted_at=attempted, received=None, error=str(exc)), None
