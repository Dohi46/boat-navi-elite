"""Run from the repo root with python -m research.verify_payout_20261202 PROBE_DIR."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys

from research.result_status_sidecar import supplement


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(directory):
    source = Path('data/auto/2026-12-02.json')
    raw = source.read_bytes()
    doc = json.loads(raw)
    manifest = json.loads((directory / 'manifest.json').read_bytes())
    require(doc['date'] == '2026-12-02' and len(doc['races']) == 142, 'wrong snapshot')
    require(len(manifest['rows']) == 142, 'incomplete manifest')
    saved = supplement(doc, manifest, directory)
    require(Counter(r['status'] for r in saved['rows']) ==
            {'saved_result': 130, 'cancelled': 12}, 'saved coverage mismatch')

    # Reconstruct missing results only in memory to exercise every payout.
    missing = deepcopy(doc)
    for row in missing['races']:
        row['result'] = None
    before = deepcopy(missing)
    report = supplement(missing, manifest, directory)
    require(report == supplement(missing, manifest, directory), 'repeat differs')
    require(missing == before and doc == json.loads(raw) and raw == source.read_bytes(),
            'prediction or stake changed')
    expected = {(r['venue'], r['race']): r['result'] for r in doc['races']}
    counts = Counter()
    for row in report['rows']:
        key = row['venue'], row['race']
        result = expected.pop(key)
        counts[row['status']] += 1
        if result is None:
            require(row['status'] == 'cancelled', f'not cancelled: {key}')
        else:
            require(row.get('winningCombinations') == sorted(
                result['winningCombinations'], key=lambda p: p['combination']),
                f'payout mismatch: {key}')
    require(not expected and counts == {'result': 130, 'cancelled': 12}, 'coverage mismatch')
    picks = [p for r in doc['races'] for p in r['picks']]
    print(dict(counts), len(picks), sum(p['stake'] for p in picks), sha256(raw).hexdigest())


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
