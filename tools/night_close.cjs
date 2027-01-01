const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');

function target(now) {
  // Delayed evening jobs crossing midnight must still inspect yesterday.
  const jst = new Date(now.getTime() + 9 * 3600000);
  if (jst.getUTCHours() < 12) jst.setUTCDate(jst.getUTCDate() - 1);
  return jst.toISOString().slice(0, 10);
}

function readyAt(doc, day) {
  let latest = 0;
  assert.equal(doc.date, day);
  assert.ok(doc.races.length);
  const keys = new Set();
  for (const r of doc.races) {
    const key = Number(r.venue) + ':' + Number(r.race);
    assert.ok(!keys.has(key) && r.raceDate === day);
    keys.add(key);
    assert.equal(r.cutoff.slice(0, 10), day);
    const cutoff = Date.parse(r.cutoff.replace(' ', 'T') + '+09:00');
    assert.ok(Number.isFinite(cutoff), 'Invalid cutoff');
    latest = Math.max(latest, cutoff);
  }
  return latest + 30*60000;
}

function validate(doc, day, now) {
  assert.ok(now.getTime() >= readyAt(doc, day), 'Not yet 30 minutes past last cutoff');
}

function finalize(doc, official) {
  const missing = doc.races.filter(r=>!r.result).map(r=>Number(r.venue)+':'+Number(r.race));
  const prior = doc.settlement?.cancelledKeys;
  if (prior !== undefined) {
    assert.deepEqual(prior, missing);
    assert.equal(doc.settlement.cancelledRaces, missing.length);
    assert.equal(doc.settlement.pendingRaces, 0);
  }
  if (missing.length) {
    assert.deepEqual(official(doc), missing, 'Unresolved results. No partial publication');
    if (!prior) {
      assert.equal(doc.settlement.pendingRaces, missing.length);
      Object.assign(doc.settlement, {pendingRaces:0, cancelledRaces:missing.length, cancelledKeys:missing});
    }
  }
  return doc.races.map(r=>r.result).filter(Boolean);
}

function close(now = new Date()) {
  const day = target(now);
  const file = path.join('data', 'auto', day + '.json');
  const original = fs.readFileSync(file);
  const before = JSON.parse(original);
  if (now.getTime() < readyAt(before, day)) {
    console.log('::warning::Too early for safe settlement. Deferred until next scheduled check.');
    return;
  }
  const cwd = fs.mkdtempSync(path.join(os.tmpdir(), 'night-'));
  try {
    const copy = path.join(cwd, file);
    fs.mkdirSync(path.dirname(copy), {recursive:true});
    fs.writeFileSync(copy, original);
    if (!before.settlement?.cancelledKeys && before.races.some(r => !r.result)) {
      execFileSync(process.execPath, [path.join(__dirname, 'settle_daily_predictions.cjs')], {cwd, stdio:'inherit', timeout:60000});
    }
    let bytes = fs.readFileSync(copy);
    const after = JSON.parse(bytes);
    const results = finalize(after, doc => JSON.parse(execFileSync('python3',
      ['-B',path.join(__dirname,'night_official.py')], {input:JSON.stringify(doc),timeout:50000})));
    if (!before.settlement?.cancelledKeys && after.settlement.cancelledKeys)
      bytes = Buffer.from(JSON.stringify(after,null,2)+'\n');
    assert.deepEqual({...after, settlement:before.settlement,
      races:after.races.map((r,i) => ({...r,result:before.races[i].result}))},
      {...before, settlement:before.settlement});
    before.races.forEach((r,i) => {
      if (r.result) assert.deepEqual(after.races[i].result, r.result);
    });
    assert.equal(after.settlement.pendingRaces, 0);
    assert.equal(after.settlement.settledRaces, results.length);
    for (const field of ['stake','payout']) {
      assert.equal(after.settlement[field], results.reduce((sum,r) => sum+r[field],0));
      assert.equal(after.settlement[field], results.flatMap(r => r.picks).reduce((sum,p) => sum+p[field],0));
    }
    assert.ok(fs.readFileSync(file).equals(original));
    if (!bytes.equals(original)) fs.writeFileSync(file, bytes);
    console.log(day, 'verified', results.length, 'new', results.length-before.races.filter(r=>r.result).length, 'cancelled',after.settlement.cancelledRaces||0);
  } finally {
    fs.rmSync(cwd, {recursive:true,force:true});
  }
}
module.exports = {target, validate, readyAt, finalize};
if (require.main === module) close();
