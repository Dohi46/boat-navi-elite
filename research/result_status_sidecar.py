"""Research-only result status sidecar; never write morning prediction files."""
from datetime import date
from itertools import permutations
import re
from urllib.parse import urlsplit, parse_qs

if __package__:
    from .parse_official_results import ResultMarkup, parse_race
else:
    from parse_official_results import ResultMarkup, parse_race


class PayoutPage(ResultMarkup):
    def __init__(self, source):
        self.race_links = []
        super().__init__(source)

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag == 'a':
            url = urlsplit(dict(attrs).get('href') or '')
            if url.path == '/owpc/pc/race/racelist':
                self.race_links.append(parse_qs(url.query, keep_blank_values=True))


def expected_orders(boats):
    """Expand tied finish groups using competition ranks (1, 2, 2, 4)."""
    orders = {()}
    rank = 1
    while rank <= 3:
        group = [str(b['boat']) for b in boats if b['finish'] == str(rank)]
        if not group or any(rank < int(b['finish']) < rank + len(group)
                            for b in boats if b['finish'].isdigit()):
            return set()
        orders = {prefix + tail for prefix in orders
                  for tail in permutations(group, min(len(group), 4 - rank))}
        rank += len(group)
    return {'-'.join(order) for order in orders}


def trifecta(page, result):
    tables = page.matching(('勝式', '組番', '払戻金', '人気'))
    if len(tables) != 1:
        return None
    payouts = {}
    active = False
    for row in tables[0]:
        cells = [cell['text'] for cell in row]
        if len(cells) == 4:
            if cells[0]:
                active = cells[0] == '3連単'
            cells = cells[1:]
        if not active or not any(cells):
            continue
        if len(cells) != 3:
            return None
        combination = cells[0].replace(' ', '')
        amount = re.fullmatch(r'¥\s*([1-9][0-9]{0,8}|[1-9][0-9]{0,2}(?:,[0-9]{3}){1,2})', cells[1])
        if not amount or combination in payouts:
            return None
        payouts[combination] = int(amount[1].replace(',', ''))
    if not payouts or payouts.keys() != expected_orders(result['boats']):
        return None
    return [dict(combination=k, amount=v) for k, v in sorted(payouts.items())]


def official_entry(path, day, venue, race, row):
    source = path.read_text(encoding='utf-8')
    page = PayoutPage(source)
    expected = dict(hd=[date.fromisoformat(day).strftime('%Y%m%d')],
                    jcd=[f'{venue:02d}'], rno=[str(race)])
    if not page.race_links or any(link != expected for link in page.race_links):
        return {}
    result = parse_race(source, allow_tied_first=True)
    if result['status'] != row.get('status'):
        return {}
    if result['status'] == 'cancelled':
        if (row.get('cancellation_evidence') == 'h3.title12_title:レース中止'
                and not page.matching(('勝式', '組番', '払戻金', '人気'))):
            return dict(status='cancelled', label='レース中止')
    elif result['status'] == 'result':
        payouts = trifecta(page, result)
        if payouts:
            return dict(status='result', origin='official', winningCombinations=payouts)
    return {}


def supplement(doc, manifest, html_dir=None):
    if doc['date'] != manifest['date']:
        raise ValueError('date mismatch')
    def index(rows):
        out = {}
        for row in rows:
            key = (row['venue'], row['race'])
            if any(type(n) is not int for n in key) or not (1 <= key[0] <= 24 and 1 <= key[1] <= 12):
                raise ValueError('invalid race key')
            if key in out:
                raise ValueError('duplicate race key')
            out[key] = row
        return out
    original = index(doc['races'])
    evidence = index(manifest['rows'])
    if evidence.keys() - original.keys():
        raise ValueError('unexpected race key')
    rows = []
    for key, race in sorted(original.items()):
        row = evidence.get(key, {})
        status = 'unresolved'
        if race.get('result') is not None:
            status = 'saved_result'
        elif (row.get('http') == 200 and row.get('status') == 'cancelled'
              and row.get('cancellation_evidence') == 'h3.title12_title:レース中止'):
            status = 'cancelled'
        elif row.get('http') == 200 and row.get('status') == 'result':
            status = 'payout_missing'
        entry = dict(venue=key[0], race=key[1], status=status)
        if status in ('payout_missing', 'cancelled') and html_dir is not None:
            if status == 'cancelled':
                entry['status'] = 'unresolved'
            path = html_dir / f'{key[0]:02d}-{key[1]:02d}.html'
            try:
                entry.update(official_entry(path, doc['date'], *key, row))
            except (OSError, ValueError):
                pass  # Missing or unreadable evidence stays pending.
        rows.append(entry)
    return dict(date=doc['date'], rows=rows)

if __name__ == '__main__':
    import json, sys
    from pathlib import Path
    source, manifest, output = map(Path, sys.argv[1:])
    if output.resolve() in (source.resolve(), manifest.resolve()):
        raise ValueError('output must be a separate sidecar')
    payload = json.dumps(supplement(json.loads(source.read_text()), json.loads(manifest.read_text()), manifest.parent), ensure_ascii=False, indent=2)
    # Exclusive creation prevents overwriting existing files, including hard links.
    with output.open('x', encoding='utf-8') as handle:
        handle.write(payload)

