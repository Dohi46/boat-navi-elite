'use strict';

const {test} = require('node:test');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const {audit} = require('./audit.cjs');
const official = require('./official-2026-12-06.json');
const saved = require('./fixture-saved-2026-12-06.json');
const byKey = (doc, key) => doc.details.find(x => x.key === key);

test('official fixture has one status per key, 155 settled and one explicitly cancelled', () => {
  const key = ({venue, race}) => venue + ':' + race;
  assert.equal(official.races.length, 156);
  assert.equal(new Set(official.races.map(key)).size, 156);
  assert.deepEqual(official.races.filter(r => r.status === 'cancelled').map(key), ['22:12']);
  assert.equal(official.races.filter(r => r.refundedBoats?.length).length, 6);
});

test('all six historical refund races and the cancellation reconcile without altering saved picks', () => {
  const original = JSON.stringify(saved);
  const a = audit(saved, official);
  assert.deepEqual(a.details.filter(r => r.refunds).map(r => [r.key, r.refundAmount]),
    [['15:11', 200], ['17:8', 300], ['17:9', 500], ['18:10', 400], ['22:6', 300], ['22:10', 400]]);
  const [f6, f10] = ['22:6', '22:10'].map(k => byKey(a, k));
  assert.deepEqual([f6.hits, f6.losses, f6.refunds, f6.winningPayout, f6.returned],
    [1, 1, 3, 1000, 1300]);
  assert.deepEqual([f10.hits, f10.losses, f10.refunds, f10.returned], [0, 1, 4, 400]);
  assert.equal(a.refunds, 21);
  assert.equal(a.refundAmount, 2100);
  assert.equal(a.savedPayoutMismatches, 0);
  assert.equal(JSON.stringify(saved), original);
});

test('an all-refunded selection and a cancelled race do not count as misses', () => {
  const a = audit(saved, official);
  const all = byKey(a, '17:9');
  assert.deepEqual([all.hits, all.losses, all.refunds, all.returned], [0, 0, 5, 500]);
  assert.equal(a.hitEligibleRaces, 5);
  assert.deepEqual(byKey(a, '22:12'), {key: '22:12', status: 'cancelled',
    cancelledStake: 500, savedConflict: false});
  assert.equal(a.stake, 3000);
  assert.equal(a.returned, 3100);
  assert.equal(a.comparableRefundInclusivePct, 100 * 3100 / 3000);
  assert.equal(a.allStakesRefundInclusivePct, 100 * 3600 / 3500);
});

test('missing evidence remains unresolved; a confirmed empty refund list is not missing', () => {
  const a = audit(saved, {...official, races: official.races.filter(r => r.venue !== 22 || r.race !== 6)});
  assert.equal(a.unresolved, 1);
  assert.deepEqual(byKey(a, '22:6'), {key: '22:6', status: 'unresolved'});
  const b = audit(saved, {...official, races: official.races.map(r =>
    r.venue === 22 && r.race === 6 ? {...r, refundedBoats: []} : r)});
  assert.equal(byKey(b, '22:6').refunds, 0);
});

test('rejects ambiguous evidence and wrong dates; detects winning payout mismatch', () => {
  assert.throws(() => audit(saved, {...official, date: '2026-12-07'}), /different dates/);
  assert.throws(() => audit(saved, {...official, races: [...official.races, official.races[0]]}),
    /duplicate race/);
  const c = structuredClone(official);
  const evidence = c.races.find(r => r.venue === 22 && r.race === 6);
  evidence.winningCombinations[0].amount += 100;
  assert.equal(audit(saved, c).savedPayoutMismatches, 1);
  evidence.winningCombinations[0].combination = '1-3-5';
  assert.throws(() => audit(saved, c), /invalid official payout/);
});

test('CLI reproduces the seven-case audit', () => {
  const run = spawnSync(process.execPath, [require.resolve('./audit.cjs'),
    require.resolve('./fixture-saved-2026-12-06.json'), require.resolve('./official-2026-12-06.json')],
    {encoding: 'utf8'});
  assert.equal(run.status, 0, run.stderr);
  assert.equal(JSON.parse(run.stdout).refundAmount, 2100);
});

test('official cancellations are credited once and inconsistent declarations fail', () => {
  const doc = {...saved, settlement:{cancelledKeys:['22:12'],cancelledRaces:1}};
  const a = audit(doc, official);
  assert.equal(a.totalRefundIncludingCancellations, 2600);
  assert.equal(a.totalReturnedIncludingCancellations, a.winningPayout + 2600);
  for (const keys of [[], ['22:11'], ['22:12','22:12']]) {
    doc.settlement = {cancelledKeys:keys,cancelledRaces:keys.length};
    assert.throws(()=>audit(doc, official), /cancellation mismatch/);
  }
});
