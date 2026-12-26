"""Isolated public preview observations. No model inputs."""
from datetime import datetime
import hashlib
import json
import urllib.request

URL = 'https://boatraceopenapi.github.io/api/v1/today.json'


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
        if race.get('result') or race['closed_at'] != row['cutoff'] or not (
                str(stamp.date()) == day and stamp.strftime('%Y-%m-%d %H:%M:%S') < row['cutoff']):
            return dict(reason='unsafe_time_or_result')
        values = {}
        for key in ('wind_direction_number', 'wind_speed', 'wave_height'):
            val = preview.get(key)
            if type(val) in (int, float) and 0 <= val < float('inf'):
                values[key] = val
        return dict(values=values, reason='ok' if len(values)==3 else 'partial')
    except (KeyError, TypeError, AttributeError):
        return dict(reason='invalid_preview')


def capture(day, now):
    try:
        with urllib.request.urlopen(URL, timeout=6) as response:
            raw = response.read(5000001)
            if response.status != 200 or len(raw)>5000000:
                raise ValueError('response')
        stamp = now()
        stadiums = json.loads(raw)['programs']['stadiums']
        return dict(day=str(day), source=URL, received=stamp.isoformat(),
                    sha256=hashlib.sha256(raw).hexdigest()), stadiums
    except Exception as exc:
        # Optional telemetry must not prevent locking or settlement.
        return dict(day=str(day), source=URL, error=str(exc)), None
