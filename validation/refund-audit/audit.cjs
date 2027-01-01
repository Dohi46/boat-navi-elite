'use strict';

function requireValid(ok, message) {
  if (!ok) throw new Error(message);
}

function raceKey(row) {
  const [v, r] = [row.venue, row.race].map(Number);
  requireValid(Number.isInteger(v) && v >= 1 && v <= 24
    && Number.isInteger(r) && r >= 1 && r <= 12, 'invalid race key');
  return [v, r].join(':');
}

function index(rows) {
  const map = new Map();
  for (const row of rows) {
    const key = raceKey(row);
    requireValid(!map.has(key), 'duplicate race ' + key);
    map.set(key, row);
  }
  return map;
}

function combination(s) {
  requireValid(typeof s === 'string' && /^[1-6]-[1-6]-[1-6]$/.test(s)
    && new Set(s.split('-')).size === 3, 'invalid trifecta');
  return s.split('-').map(Number);
}

function compareRace(pred, official) {
  const key = raceKey(pred);
  requireValid(Array.isArray(pred.picks) && pred.picks.length, 'missing picks: ' + key);
  const picks = pred.picks.map(p => {
    const boats = combination(p.pick);
    requireValid(Number.isSafeInteger(p.stake) && p.stake > 0 && p.stake % 100 === 0,
      'invalid virtual stake: ' + key);
    return {pick: p.pick, stake: p.stake, boats};
  });
  requireValid(new Set(picks.map(p => p.pick)).size === picks.length, 'duplicate pick: ' + key);
  const stake = picks.reduce((sum, p) => sum + p.stake, 0);
  requireValid(Number.isSafeInteger(stake), 'unsafe stake');
  if (official.status === 'trifecta_void') {
    requireValid(!('winningCombinations' in official || 'refundedBoats' in official),
      'contradictory void: ' + key);
    return {key, status:'trifecta_void', voidStake:stake, savedConflict:pred.result != null};
  }
  if (official.status === 'cancelled') {
    requireValid(!('winningCombinations' in official || 'refundedBoats' in official),
      'contradictory cancellation: ' + key);
    return {key, status: 'cancelled', cancelledStake: stake, savedConflict: pred.result != null};
  }
  requireValid(official.status === 'settled' && Array.isArray(official.refundedBoats)
    && Array.isArray(official.winningCombinations) && official.winningCombinations.length,
    'missing official settlement evidence: ' + key);
  const voids = new Set(official.refundedBoats);
  requireValid(voids.size === official.refundedBoats.length
    && [...voids].every(n => Number.isInteger(n) && n >= 1 && n <= 6), 'invalid refund boats: ' + key);
  const win = new Map();
  for (const p of official.winningCombinations) {
    const boats = combination(p.combination);
    requireValid(!boats.some(n => voids.has(n)) && !win.has(p.combination)
      && Number.isSafeInteger(p.amount) && p.amount > 0, 'invalid official payout: ' + key);
    win.set(p.combination, p.amount);
  }
  let hits = 0, losses = 0, refunds = 0, winningPayout = 0, refundAmount = 0;
  for (const p of picks) {
    if (p.boats.some(n => voids.has(n))) {
      refunds++;
      refundAmount += p.stake;
    } else if (win.has(p.pick)) {
      hits++;
      winningPayout += win.get(p.pick) * (p.stake / 100);
    } else {
      losses++;
    }
  }
  const saved = pred.result;
  const savedWin = saved?.winningCombinations;
  const savedMatchesWinningOnly = Boolean(saved && saved.stake === stake && saved.payout === winningPayout
    && saved.hits === hits && Array.isArray(savedWin) && savedWin.length === win.size
    && new Set(savedWin.map(p => p.combination)).size === win.size
    && savedWin.every(p => win.get(p.combination) === p.amount));
  return {key, status: 'settled', stake, hits, losses, refunds, winningPayout, refundAmount,
    returned: winningPayout + refundAmount, savedMatchesWinningOnly};
}

function audit(snapshot, evidence) {
  requireValid(typeof snapshot?.date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(snapshot.date)
    && snapshot.date === evidence?.date && Array.isArray(snapshot.races) && snapshot.races.length
    && Array.isArray(evidence.races), 'different dates or missing input');
  const rows = index(snapshot.races);
  const official = index(evidence.races);
  const closed = snapshot.settlement?.cancelledKeys;
  if (closed !== undefined) {
    const expected = [...rows.keys()].filter(k => official.get(k)?.status === 'cancelled');
    requireValid(Array.isArray(closed) && closed.length === snapshot.settlement.cancelledRaces
      && closed.length === expected.length && new Set(closed).size === closed.length
      && expected.every(k => closed.includes(k) && rows.get(k).result == null),
      'official cancellation mismatch');
  }
  const totals = {voidRaces:0, voidStake:0, eligible: 0, settled: 0, cancelled: 0, unresolved: 0, hits: 0, losses: 0,
    refunds: 0, winningPayout: 0, refundAmount: 0, stake: 0, hitRaces: 0,
    hitEligibleRaces: 0, cancelledStake: 0, savedPayoutMismatches: 0};
  const details = [];
  for (const [key, pred] of rows) {
    if (pred.predictionPhase !== 'before') continue;
    totals.eligible++;
    if (!official.has(key)) {
      totals.unresolved++;
      details.push({key, status: 'unresolved'});
      continue;
    }
    const item = compareRace(pred, official.get(key));
    details.push(item);
    if (item.status === 'trifecta_void') {
      totals.voidRaces++;
      totals.voidStake += item.voidStake;
      totals.savedPayoutMismatches += +item.savedConflict;
      continue;
    }
    if (item.status === 'cancelled') {
      totals.cancelled++;
      totals.cancelledStake += item.cancelledStake;
      totals.savedPayoutMismatches += +item.savedConflict;
      continue;
    }
    totals.settled++;
    totals.hitRaces += +(item.hits > 0);
    totals.hitEligibleRaces += +(item.hits + item.losses > 0);
    totals.savedPayoutMismatches += +!item.savedMatchesWinningOnly;
    for (const k of ['stake', 'winningPayout', 'refundAmount', 'hits', 'losses', 'refunds'])
      totals[k] += item[k];
  }
  totals.returned = totals.winningPayout + totals.refundAmount;
  const purchaseTotal = totals.stake + totals.cancelledStake + totals.voidStake;
  const refundTotal = totals.refundAmount + totals.cancelledStake + totals.voidStake;
  const gross = totals.winningPayout + refundTotal;
  requireValid([purchaseTotal, refundTotal, gross].every(Number.isSafeInteger)
    && refundTotal <= purchaseTotal, 'unsafe amounts');
  const complete = !totals.unresolved && !totals.savedPayoutMismatches;
  const rate = (amount, stake) => complete && stake ? 100 * amount / stake : null;
  return {
    date: snapshot.date, ...totals, complete,
    purchaseTotal: complete ? purchaseTotal : null,
    totalRefundIncludingCancellations: complete ? refundTotal : null,
    totalReturnedIncludingCancellations: complete ? gross : null,
    comparableWinningOnlyPct: rate(totals.winningPayout, totals.stake),
    comparableRefundInclusivePct: rate(totals.returned, totals.stake),
    allStakesRefundInclusivePct: rate(gross, purchaseTotal),
    details
  };
}

module.exports = {audit};

if (require.main === module) {
  try {
    const fs = require('node:fs');
    const [snapshot, evidence, ...extra] = process.argv.slice(2);
    requireValid(snapshot && evidence && !extra.length, 'usage: node audit.cjs <snapshot.json> <evidence.json>');
    const read = path => JSON.parse(fs.readFileSync(path, 'utf8'));
    const report = audit(read(snapshot), read(evidence));
    console.log(JSON.stringify(report, null, 2));
    if (report.unresolved || report.savedPayoutMismatches) process.exitCode = 1;
  } catch (error) {
    console.error(error.message);
    process.exitCode = 2;
  }
}
