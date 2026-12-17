'use strict';

const CANCEL_LABELS = new Set(['レース中止', '開催中止']);
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const isDay = day => typeof day === 'string' && DATE.test(day);
const raceKey = row => {
  if (!row || !Number.isInteger(row.venue) || row.venue < 1 || row.venue > 24
      || !Number.isInteger(row.race) || row.race < 1 || row.race > 12) return null;
  return [row.venue, row.race].join(':');
};
const keyFields = ({venue, race}) => ({venue, race});

function normalizeEvidence(row) {
  if (((row.status === 'race_void' && row.label === 'レース不成立')
       || (row.status === 'trifecta_void' && row.label === '3連単不成立'))
      && row.winningCombinations === undefined) return {status: row.status};
  if (row.status === 'cancelled' && CANCEL_LABELS.has(row.label)
      && row.winningCombinations === undefined) return {status: 'cancelled'};
  if (row.status !== 'result' || row.label !== undefined
      || !Array.isArray(row.winningCombinations)
      || !row.winningCombinations.length) return null;
  const seen = new Set();
  const payouts = [];
  for (const p of row.winningCombinations) {
    if (!p || typeof p.combination !== 'string' || !/^[1-6]-[1-6]-[1-6]$/.test(p.combination)
        || new Set(p.combination.split('-')).size !== 3
        || seen.has(p.combination) || !Number.isSafeInteger(p.amount) || p.amount <= 0) return null;
    seen.add(p.combination);
    payouts.push({combination: p.combination, amount: p.amount});
  }
  payouts.sort((a, b) => a.combination.localeCompare(b.combination));
  return {status: 'result', winningCombinations: payouts};
}

// Research only. The caller supplies independently checked official evidence.
// Each pass receives only keys that still lack a usable result or cancellation.
async function reconcile(snapshot, loadEvidence, {maxAttempts = 3} = {}) {
  if (!snapshot || !isDay(snapshot.date) || !Array.isArray(snapshot.races)
      || !snapshot.races.length) throw new Error('Invalid prediction snapshot');
  if (!Number.isInteger(maxAttempts) || maxAttempts < 1 || maxAttempts > 3)
    throw new Error('maxAttempts must be between 1 and 3');
  const rows = new Map();
  const pending = new Map();
  for (const row of snapshot.races) {
    const key = raceKey(row);
    if (!key || rows.has(key)) throw new Error('Invalid or duplicate prediction key');
    const id = keyFields(row);
    if (row.result != null && (typeof row.result !== 'object' || Array.isArray(row.result)))
      throw new Error('Invalid saved prediction result');
    rows.set(key, row.result == null ? {...id, status: 'unresolved'}
      : {...id, status: 'result', origin: 'saved', result: structuredClone(row.result)});
    if (row.result == null) pending.set(key, id);
  }

  let attempts = 0;
  while (pending.size && attempts < maxAttempts) {
    const batch = await loadEvidence({
      date: snapshot.date, attempt: ++attempts, targets: [...pending.values()].map(keyFields)
    });
    // No response or wrong-date evidence cannot change a race status.
    if (batch?.date !== snapshot.date || !Array.isArray(batch?.rows)) continue;
    const evidence = new Map();
    for (const row of batch.rows) {
      const key = raceKey(row);
      if (!pending.has(key)) continue;
      // More than one row for a race is ambiguous. Don't pick one arbitrarily.
      evidence.set(key, evidence.has(key) ? null : normalizeEvidence(row));
    }
    for (const [key, official] of evidence) {
      if (!official) continue;
      const id = pending.get(key);
      rows.set(key, official.status !== 'result'
        ? {...id, status: official.status, origin: 'official'}
        : {...id, status: 'result', origin: 'official',
          result: {winningCombinations: official.winningCombinations}});
      pending.delete(key);
    }
  }

  const races = [...rows.values()];
  const eligibleForStats = races.filter(r => r.status === 'result').map(keyFields);
  return {
    date: snapshot.date,
    total: races.length,
    counts: {
      result: eligibleForStats.length,
      recovered: races.filter(r => r.status === 'result' && r.origin === 'official').length,
      cancelled: races.filter(r => r.status === 'cancelled').length,
      ...Object.fromEntries(['race_void', 'trifecta_void'].flatMap(status => {
        const count = races.filter(r => r.status === status).length;
        return count ? [[status, count]] : [];
      })),
      unresolved: pending.size
    },
    attempts,
    eligibleForStats,
    retry: [...pending.values()],
    races
  };
}

module.exports = {reconcile};

if (require.main === module) {
  const fs = require('node:fs/promises');
  (async () => {
    const [snapshotPath, evidencePath, outputPath, ...extra] = process.argv.slice(2);
    if (!snapshotPath || !evidencePath || !outputPath || extra.length)
      throw new Error('Usage: node research/reconcile-official-results.cjs snapshot.json evidence.json new-report.json');
    const read = async path => JSON.parse(await fs.readFile(path, 'utf8'));
    const [snapshot, evidence] = await Promise.all([read(snapshotPath), read(evidencePath)]);
    const report = await reconcile(snapshot, async () => evidence, {maxAttempts: 1});
    await fs.writeFile(outputPath, JSON.stringify(report, null, 2) + '\n', {flag: 'wx'});
    console.log(JSON.stringify({date: report.date, total: report.total, ...report.counts}));
    if (report.retry.length) process.exitCode = 1;
  })().catch(error => {
    console.error(error.message);
    process.exitCode = 2;
  });
}
