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

test('pay each ticket once even with two withdrawals, a void and a cancellation', () => {
  const date = '2027-01-01';
  const races = [1,2,3].map(race => ({venue:1,race,predictionPhase:'before',
    picks:[{pick:'1-2-3',stake:200},{pick:'4-5-6',stake:100}]}));
  const winningCombinations = [{combination:'1-2-3',amount:410}];
  races[0].result = {winningCombinations, stake:300,hits:1,payout:820};
  const evidence = {date,races:[
    {venue:1,race:1,status:'settled',refundedBoats:[4,5],winningCombinations},
    {venue:1,race:2,status:'trifecta_void'}, {venue:1,race:3,status:'cancelled'}]};
  const run = () => audit({date,races},evidence);
  const a = run();
  assert.deepEqual(run(),a);
  assert.deepEqual([a.purchaseTotal,a.winningPayout,a.refundAmount,a.voidStake,a.cancelledStake],
    [900,820,100,300,300]);
  assert.equal(a.allStakesRefundInclusivePct,100*1520/900);
  races[0].picks.push(races[0].picks[0]);
  assert.throws(run,/duplicate pick/);
  races[0].picks.pop();
  evidence.races.pop();
  assert.equal(run().allStakesRefundInclusivePct,null);
});

test('weight rates by stake and reject duplicate days or already credited refunds', () => {
  const totals = require('./totals.cjs');
  const a = audit(saved,official);
  const b = {...audit({...saved,races:saved.races.slice(-1)},official),date:'2026-12-07'};
  const t = totals([a,b]);
  assert.equal(t.allPct,100*(a.totalReturnedIncludingCancellations+500)/(a.purchaseTotal+500));
  assert.throws(()=>totals([a,a]),/duplicate day/);
  assert.throws(()=>totals([{...a,winningPayout:a.returned}]));
  assert.throws(()=>totals([{...a,complete:false}]));
});

test('official history reconciles 47 unique dates and all three refund categories', () => {
  const days = require('./verified-20270101.json');
  const t = require('./totals.cjs')(days);
  assert.deepEqual([t.days,t.eligible,t.settled,t.cancelled,t.voidRaces],[47,6999,6829,167,3]);
  assert.deepEqual([t.purchase,t.winningPayout,t.refundAmount,t.cancelledStake,t.voidStake,t.returned],
    [3499500,2720030,55300,83500,1500,2860330]);
  assert.equal(t.allPct,100*2860330/3499500);
  assert.equal(days.reduce((sum,d)=>sum+d.refundPages,0),208);
});
