"""Verify every paid trifecta and explicit cancellation against the dated K bulletin."""
from datetime import date
import io
import json
import re
import sys
import urllib.request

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


def classify(doc, states, amounts):
    cancelled = []
    for race in doc['races']:
        key = int(race['venue']), int(race['race'])
        result = race.get('result')
        if states.get(key) == 'cancelled' and key not in amounts and result is None:
            cancelled.append(key)
            continue
        if states.get(key) != 'result' or key not in amounts or not result:
            raise ValueError(f'unresolved or conflicting result {key}')
        combo, amount = amounts[key]
        if result['winningCombinations'] != [dict(combination=combo, amount=amount)]:
            raise ValueError(f'official payout mismatch {key}')
    return cancelled


def verify(doc, text):
    day = date.fromisoformat(doc['date'])
    require(text.startswith('STARTK') and text.strip().endswith('FINALK'), 'truncated bulletin')
    blocks = re.findall(r'(?ms)^(\d\d)KBGN(.*?)^\1KEND', text)
    require(blocks and len(blocks) == text.count('KBGN') == text.count('KEND'), 'incomplete venues')
    states, amounts = {}, {}
    for venue, block in blocks:
        stamp = re.search(r'(\d{4})/ *(\d{1,2})/ *(\d{1,2})', block)
        require(stamp and date(*map(int, stamp.groups())) == day, 'venue date mismatch')
        parts = re.split(r'(?m)^ *(\d{1,2})R +[^\n]*H\d{4}m[^\n]*\n', block)
        summaries = re.findall(r'(?m)^ *(\d{1,2})R +([^\r\n]+)', parts[0])
        require(len(summaries) == 12, 'incomplete schedule')
        details = {int(n): body for n, body in zip(parts[1::2], parts[2::2])}
        require(len(details) == len(parts[1::2]), 'duplicate detail')
        for number, summary in summaries:
            v, n = key = int(venue), int(number)
            require(1 <= v <= 24 and 1 <= n <= 12 and key not in states, 'invalid or duplicate race')
            if ''.join(summary.split()) == '中止':
                require(n not in details, 'conflicting cancellation')
                states[key] = 'cancelled'
                continue
            detail = details.pop(n, '')
            match = re.match(r'([1-6]-[1-6]-[1-6]) +([1-9]\d*) ', summary)
            if match:
                combo, amount = match.groups()
                require(re.search(r'３連単\s+' + combo + r'\s+' + amount + r'(?=\s|$)', detail),
                        f'payout detail mismatch {key}')
                states[key] = 'result'
                amounts[key] = combo, int(amount)
        require(not details, 'unexpected detail')
    return [f'{v}:{n}' for v, n in classify(doc, states, amounts)]


if __name__ == '__main__':
    snapshot = json.load(sys.stdin)
    day = date.fromisoformat(snapshot['date'])
    print(json.dumps(verify(snapshot, decode(day, download(day)))))
