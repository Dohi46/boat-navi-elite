"""Research-only result status sidecar; never write morning prediction files."""
from copy import deepcopy

def supplement(doc, manifest):
    if doc['date'] != manifest['date']:
        raise ValueError('date mismatch')
    def index(rows):
        out = {}
        for row in rows:
            key = (int(row['venue']), int(row['race']))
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
        rows.append(dict(venue=key[0], race=key[1], status=status))
    return dict(date=doc['date'], rows=rows)

if __name__ == '__main__':
    import json, sys
    from pathlib import Path
    source, manifest, output = map(Path, sys.argv[1:])
    if output.resolve() in (source.resolve(), manifest.resolve()):
        raise ValueError('output must be a separate sidecar')
    payload = json.dumps(supplement(json.loads(source.read_text()), json.loads(manifest.read_text())), ensure_ascii=False, indent=2)
    # Exclusive creation prevents overwriting existing files, including hard links.
    with output.open('x', encoding='utf-8') as handle:
        handle.write(payload)

