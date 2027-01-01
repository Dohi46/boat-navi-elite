"""Availability evidence only. Never feed this page into a predictor."""
import re


def inspect_page(html, received, cutoff):
    if received.utcoffset() is None or cutoff.utcoffset() is None:
        raise ValueError('timezone required')
    block = html.partition('水面気象情報')[2].partition('weather1_corner')[0]
    # Official markup sometimes uses full-width numerals or whitespace around units.
    import unicodedata
    block = unicodedata.normalize('NFKC', block)
    def find(pattern):
        match = re.search(pattern, block)
        return match.group(1) if match else None
    row = dict(received=received.isoformat(), observed_at=None,
                before_cutoff=received < cutoff, prediction_allowed=False,
                reference=find(r'(\d+R)時点'), wind_css=find(r'\bis-wind(\d+)\b'),
                speed_mps=find(r'風速</span>\s*<span[^>]*>\s*(\d+)\s*m\s*<'),
                wave_cm=find(r'波高</span>\s*<span[^>]*>\s*(\d+)\s*cm\s*<'))

    row['missing_fields'] = [field for field in ('wind_css','speed_mps','wave_cm') if row[field] is None]
    if row['missing_fields']:
        row['missing_reason'] = 'weather_section_absent' if '水面気象情報' not in html else 'fields_unavailable_or_unrecognized'
    return row


def compare(candidate, clock):
    from datetime import datetime
    from urllib.request import urlopen
    venue, number, deadline = candidate
    cutoff = datetime.fromisoformat(deadline)
    if clock() >= cutoff or not (1 <= venue <= 24 and 1 <= number <= 12):
        return {'status': 'withheld'}
    url = ('https://www.boatrace.jp/owpc/pc/race/beforeinfo'
           f'?rno={number}&jcd={venue:02d}&hd={cutoff:%Y%m%d}')
    with urlopen(url, timeout=4) as response:
        html = response.read().decode('utf-8')
    received = clock()
    if received >= cutoff:
        return {'status': 'late', 'received': received.isoformat()}
    row = inspect_page(html, received, cutoff)
    row.update(venue=venue, race=number, cutoff=deadline,
               status='available' if all(row[k] for k in ('speed_mps','wind_css','wave_cm')) else 'missing')
    return row
