"""Research-only result status sidecar; never write morning prediction files."""
from datetime import date
from itertools import permutations
import re
from urllib.parse import urlsplit, parse_qs

if __package__:
    from .parse_official_results import ResultMarkup, parse_race, normalize
else:
    from parse_official_results import ResultMarkup, parse_race, normalize


class PayoutPage(ResultMarkup):
    def __init__(self, source):
        self.race_links = []
        self.labels = set()
        super().__init__(source)

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag == 'a':
            url = urlsplit(dict(attrs).get('href') or '')
            if url.path == '/owpc/pc/race/racelist':
                self.race_links.append(parse_qs(url.query, keep_blank_values=True))

    def handle_endtag(self, tag):
        if tag == 'h3' and self.heading is not None:
            self.labels.add(normalize(''.join(self.heading)))
        super().handle_endtag(tag)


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


BET_TYPES = {'3連単', '3連複', '2連単', '2連複', '拡連複', '単勝', '複勝'}
VOID_ROW = [('不成立', '¥100', '')]


def payout_groups(tables):
    if len(tables) != 1:
        return {}
    groups = {}
    active = None
    for row in tables[0]:
        cells = [cell['text'] for cell in row]
        if len(cells) == 4:
            if cells[0]:
                active = cells[0]
            cells = cells[1:]
        if not any(cells):
            if len(row) == 4 and row[0]['text']:
                return {}
            continue
        if len(cells) != 3 or active not in BET_TYPES:
            return {}
        groups.setdefault(active, []).append(tuple(cells))
    return groups


def trifecta(bets, result):
    payouts = {}
    for cells in bets:
        combination = cells[0].replace(' ', '')
        amount = re.fullmatch(r'¥\s*([1-9][0-9]{0,8}|[1-9][0-9]{0,2}(?:,[0-9]{3}){1,2})', cells[1])
        if not amount or combination in payouts:
            return None
        value = int(amount[1].replace(',', ''))
        if value % 10:
            return None
        payouts[combination] = value
    if not payouts or payouts.keys() != expected_orders(result['boats']):
        return None
    return [dict(combination=k, amount=v) for k, v in sorted(payouts.items())]


def inspect_page(source, day, venue, race):
    """Use the same identity and payout checks on download and replay."""
    page = PayoutPage(source)
    expected = dict(hd=[date.fromisoformat(day).strftime('%Y%m%d')],
                    jcd=[f'{venue:02d}'], rno=[str(race)])
    if not page.race_links or any(link != expected for link in page.race_links):
        return dict(status='unresolved', missing_reason='race_identity_mismatch')
    result = parse_race(source, allow_tied_first=True)
    tables = page.matching(('勝式', '組番', '払戻金', '人気'))
    if result['status'] == 'cancelled' and not tables and page.labels == {'レース中止'}:
        return dict(status='cancelled', label='レース中止',
                    cancellation_evidence='h3.title12_title:レース中止')
    groups = payout_groups(tables)
    if result['status'] != 'result':
        # 2022-11-06 三国8R: all seven markets explicitly void, no ranked winner.
        finish = page.matching(('着', '枠', 'ボートレーサー', 'レースタイム'))
        methods = page.matching(('決まり手',))
        if (result.get('reason') == 'unknown_kimarite'
                and not any(c['text'] for r in methods[0] for c in r)
                and all(r[0]['text'] in ('F', '_') for r in finish[0])
                and groups.keys() == BET_TYPES and all(v == VOID_ROW for v in groups.values())):
            return dict(status='race_void', label='レース不成立')
        return dict(status='unresolved', missing_reason=result.get('reason', 'conflicting_marker'))
    bets = groups.get('3連単', [])
    # 2026-11-30 丸亀5R: the exacta paid out despite the void trifecta.
    if bets == VOID_ROW and not expected_orders(result['boats']):
        return dict(status='trifecta_void', label='3連単不成立', kimarite=result['kimarite'])
    payouts = trifecta(bets, result)
    if not payouts:
        return dict(status='unresolved', missing_reason='missing_or_invalid_trifecta')
    return dict(status='result', origin='official', winningCombinations=payouts,
                kimarite=result['kimarite'])


def official_entry(path, day, venue, race, row):
    verified = inspect_page(path.read_text(encoding='utf-8'), day, venue, race)
    if verified['status'] != row.get('status'):
        return {'missing_reason': verified.get('missing_reason', 'manifest_status_mismatch')}
    return {k: verified[k] for k in ('status', 'origin', 'winningCombinations', 'label')
            if k in verified}


def valid_saved_payout(result):
    if not isinstance(result, dict):
        return False
    payouts = result.get('winningCombinations')
    if not isinstance(payouts, list) or not payouts:
        return False
    seen = set()
    for item in payouts:
        if not isinstance(item, dict):
            return False
        combination, amount = item.get('combination'), item.get('amount')
        if (not isinstance(combination, str)
                or not re.fullmatch(r'[1-6]-[1-6]-[1-6]', combination)
                or len(set(combination.split('-'))) != 3
                or combination in seen or type(amount) is not int
                or amount <= 0 or amount % 10):
            return False
        seen.add(combination)
    return True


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
        saved = race.get('result')
        if saved is not None:
            status = 'saved_result' if valid_saved_payout(saved) else 'payout_missing'
        elif (row.get('http') == 200 and row.get('status') == 'cancelled'
              and row.get('cancellation_evidence') == 'h3.title12_title:レース中止'):
            status = 'unresolved'
        elif row.get('http') == 200 and row.get('status') == 'result':
            status = 'payout_missing'
        entry = dict(venue=key[0], race=key[1], status=status)
        needs_check = (status == 'payout_missing' and row.get('http') == 200
                       and row.get('status') == 'result') or (
            status == 'unresolved' and row.get('http') == 200
            and row.get('status') in ('cancelled', 'trifecta_void', 'race_void'))
        if status == 'payout_missing' and not needs_check:
            entry['missing_reason'] = 'missing_verified_result_evidence'
        if needs_check and html_dir is None:
            entry['missing_reason'] = 'missing_html_directory'
        if needs_check and html_dir is not None:
            if status == 'cancelled':
                entry['status'] = 'unresolved'
            path = html_dir / f'{key[0]:02d}-{key[1]:02d}.html'
            try:
                entry.update(official_entry(path, doc['date'], *key, row))
            except FileNotFoundError:
                entry['missing_reason'] = 'missing_html'
            except (OSError, ValueError):
                entry['missing_reason'] = 'unreadable_html'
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

