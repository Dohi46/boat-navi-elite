'use strict';

const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const {reconcile} = require('../reconcile-official-results.cjs');

const evidence20 = require('./fixtures/official-evidence-2026-11-20.json');
const evidence19 = require('./fixtures/official-evidence-2026-11-19.json');
const saved20 = require('../../data/auto/2026-11-20.json');
const saved19 = require('../../data/auto/2026-11-19.json');
const run20 = loader => reconcile(prSnapshot(), loader);
const key = r => r.venue + ':' + r.race;
const keys = rows => rows.map(key).sort();
const fromOfficial = evidence20.rows.filter(r => r.status === 'result');
const cancels = evidence20.rows.filter(r => r.status === 'cancelled');

// CI runs offline. Recreate the PR head from the unchanged saved predictions
// by masking only the seven later additions, or supply the pinned original.
function prSnapshot() {
  if (process.env.PR5_NOV20_SNAPSHOT)
    return JSON.parse(fs.readFileSync(process.env.PR5_NOV20_SNAPSHOT, 'utf8'));
  const recovered = new Set(keys(fromOfficial));
  return {...saved20, races: saved20.races.map(r => recovered.has(key(r))
    ? {...r, result: null} : r)};
}

test('PR #5: 7 recoveries, 22 cancellations, no unresolved; old results and picks stay intact', async () => {
  const snapshot = prSnapshot();
  const before = JSON.stringify(snapshot);
  assert.equal(snapshot.races.length, 144);
  assert.equal(snapshot.races.filter(r => r.result).length, 115);
  assert.deepEqual(
    snapshot.races.map(({result, ...prediction}) => prediction),
    saved20.races.map(({result, ...prediction}) => prediction)
  );
  const report = await reconcile(snapshot, ({date, targets}) => {
    assert.equal(date, evidence20.date);
    assert.deepEqual(keys(targets), keys(evidence20.rows));
    return evidence20;
  });

  assert.deepEqual(report.counts, {result: 122, recovered: 7, cancelled: 22, unresolved: 0});
  assert.equal(report.attempts, 1);
  assert.deepEqual(report.retry, []);
  assert.equal(JSON.stringify(snapshot), before);
  const status = new Map(report.races.map(r => [key(r), r]));
  for (const row of snapshot.races.filter(r => r.result)) {
    assert.equal(status.get(key(row)).origin, 'saved');
    assert.deepEqual(status.get(key(row)).result, row.result);
  }
  for (const row of fromOfficial) {
    assert.equal(status.get(key(row)).origin, 'official');
    assert.deepEqual(status.get(key(row)).result.winningCombinations,
      saved20.races.find(r => key(r) === key(row)).result.winningCombinations);
  }
  assert.deepEqual(keys(report.races.filter(r => r.status === 'cancelled')), keys(cancels));
  assert.deepEqual(keys(report.eligibleForStats),
    keys(saved20.races.filter(r => r.result)));
});

test('only a still-missing row is retried after a partial success; cancellations stop retrying', async () => {
  const withheld = fromOfficial[0];
  const requests = [];
  const report = await run20(({attempt, targets}) => {
    requests.push(keys(targets));
    return {...evidence20, rows: attempt === 1
      ? evidence20.rows.filter(r => key(r) !== key(withheld)) : [withheld]};
  });
  assert.deepEqual(requests, [keys(evidence20.rows), [key(withheld)]]);
  assert.deepEqual(report.counts, {result: 122, recovered: 7, cancelled: 22, unresolved: 0});
});

test('no explicit evidence leaves a race retryable after three attempts and outside stats', async () => {
  const withheld = cancels[0];
  const withoutEvidence = {...evidence20,
    rows: evidence20.rows.filter(r => key(r) !== key(withheld))
      .concat({...withheld, label: '結果なし'})};
  const requests = [];
  const report = await run20(({targets}) => {
    requests.push(keys(targets));
    return withoutEvidence;
  });
  assert.deepEqual(requests, [keys(evidence20.rows), [key(withheld)], [key(withheld)]]);
  assert.deepEqual(report.counts, {result: 122, recovered: 7, cancelled: 21, unresolved: 1});
  assert.deepEqual(keys(report.retry), [key(withheld)]);
  assert.ok(!keys(report.eligibleForStats).includes(key(withheld)));
});

test('wrong-date evidence is ignored; duplicate conflicting entries stay unresolved', async () => {
  const target = fromOfficial[0];
  const report = await run20(({attempt, targets}) => {
    if (attempt === 1) return {...evidence20, date: '2026-11-19'};
    assert.deepEqual(keys(targets), attempt === 2 ? keys(evidence20.rows) : [key(target)]);
    return {...evidence20, rows: evidence20.rows.concat({
      venue: target.venue, race: target.race, status: 'cancelled', label: 'レース中止'
    })};
  });
  assert.deepEqual(keys(report.retry), [key(target)]);
  assert.equal(report.counts.cancelled, 22);
  assert.equal(report.counts.recovered, 6);
});

test('November 19: all 12 Tsu cancellations are excluded; no second attempt', async () => {
  let calls = 0;
  const report = await reconcile(saved19, ({targets}) => {
    calls++;
    assert.deepEqual(keys(targets), keys(evidence19.rows));
    return evidence19;
  });
  assert.equal(calls, 1);
  assert.deepEqual(report.counts, {result: 120, recovered: 0, cancelled: 12, unresolved: 0});
  assert.deepEqual(keys(report.races.filter(r => r.status === 'cancelled')), keys(evidence19.rows));
  assert.equal(report.eligibleForStats.length, 120);
  assert.ok(report.eligibleForStats.every(r => r.venue !== 9));
});

test('rejects duplicate prediction keys before requesting any evidence', async () => {
  const snapshot = prSnapshot();
  snapshot.races = [snapshot.races[0], snapshot.races[0]];
  await assert.rejects(reconcile(snapshot, () => assert.fail('called loader')),
    /duplicate prediction key/);
});

test('CLI only writes a separate, new report file', () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'reconcile-test-'));
  try {
    const snapshot = path.join(tmp, 'snapshot.json');
    const out = path.join(tmp, 'report.json');
    const original = JSON.stringify(prSnapshot());
    fs.writeFileSync(snapshot, original);
    const args = [require.resolve('../reconcile-official-results.cjs'), snapshot,
      require.resolve('./fixtures/official-evidence-2026-11-20.json')];
    const first = spawnSync(process.execPath, args.concat(out), {encoding: 'utf8'});
    assert.equal(first.status, 0, first.stderr);
    assert.equal(JSON.parse(fs.readFileSync(out, 'utf8')).counts.recovered, 7);
    assert.equal(spawnSync(process.execPath, args.concat(snapshot)).status, 2);
    assert.equal(fs.readFileSync(snapshot, 'utf8'), original);
  } finally {
    fs.rmSync(tmp, {recursive: true, force: true});
  }
});

test('verified void races and void trifectas stay distinct and outside stats', async () => {
  const date = '2022-11-06';
  const races = [1, 2, 3].map(race => ({venue: 10, race, result: null}));
  const rows = [
    {...races[0], status: 'race_void', label: 'レース不成立'},
    {...races[1], status: 'trifecta_void', label: '3連単不成立'},
    {...races[2], status: 'race_void', label: 'レース不成立', winningCombinations: []}
  ];
  const report = await reconcile({date, races}, async () => ({date, rows}));
  assert.deepEqual(report.counts, {result: 0, recovered: 0, cancelled: 0,
    race_void: 1, trifecta_void: 1, unresolved: 1});
  assert.deepEqual(report.retry, [{venue: 10, race: 3}]);
  assert.deepEqual(report.eligibleForStats, []);
});
