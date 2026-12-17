"""Retry only unverified official pages, including incomplete HTTP 200s."""
from http.client import HTTPException
import time

if __package__:
    from .result_status_sidecar import inspect_page
else:
    from result_status_sidecar import inspect_page


def pending_keys(expected, confirmed):
    return sorted(set(expected) - set(confirmed))


def collect(keys, day, fetch, pause=time.sleep):
    rows = {}
    for attempt in (1, 2):
        pending = pending_keys(keys, [k for k, row in rows.items()
                                      if row['status'] != 'unresolved'])
        if not pending:
            break
        if attempt > 1:
            pause(7)
        for venue, race in pending:
            row = dict(venue=venue, race=race, attempts=attempt, status='unresolved')
            try:
                http, source = fetch(venue, race)
                row.update(http=http, kimarite_label='決まり手' in source,
                           start_label='スタート情報' in source)
                if http == 200:
                    row.update(inspect_page(source, day, venue, race))
                else:
                    row['missing_reason'] = 'http_error'
            except (OSError, ValueError, HTTPException) as error:
                row.update(error_type=type(error).__name__, missing_reason='fetch_or_decode_error')
            row['exhausted'] = attempt == 2 and row['status'] == 'unresolved'
            rows[venue, race] = row
    return [rows[key] for key in sorted(rows)]
