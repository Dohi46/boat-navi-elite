'use strict';
const assert = require('node:assert/strict');

// Only combine independent, closed snapshots. Never add a refund to an inclusive payout.
function totals(days) {
  assert.ok(days.length > 0);
  const seen = new Set();
  const fields = ['eligible','settled','cancelled','voidRaces','stake','winningPayout',
    'refundAmount','cancelledStake','voidStake','refunds','hitRaces','hitEligibleRaces'];
  const sum = Object.fromEntries(fields.map(k => [k,0]));
  for (const day of days) {
    assert.match(day.date,/^\d{4}-\d{2}-\d{2}$/);
    assert.ok(!seen.has(day.date), 'duplicate day');
    seen.add(day.date);
    assert.ok(day.complete && day.unresolved === 0 && day.savedPayoutMismatches === 0);
    assert.equal(day.eligible, day.settled + day.cancelled + day.voidRaces);
    assert.equal(day.purchaseTotal, day.stake + day.cancelledStake + day.voidStake);
    assert.equal(day.totalReturnedIncludingCancellations,
      day.winningPayout + day.refundAmount + day.cancelledStake + day.voidStake);
    assert.ok(day.refundAmount <= day.stake && day.hitRaces <= day.hitEligibleRaces);
    for (const k of fields) {
      assert.ok(Number.isSafeInteger(day[k]) && day[k] >= 0);
      sum[k] += day[k];
      assert.ok(Number.isSafeInteger(sum[k]));
    }
  }
  const purchase = sum.stake + sum.cancelledStake + sum.voidStake;
  const returned = sum.winningPayout + sum.refundAmount + sum.cancelledStake + sum.voidStake;
  assert.ok(Number.isSafeInteger(purchase) && Number.isSafeInteger(returned));
  return {days:seen.size,...sum,purchase,returned,net:returned-purchase,
    allPct:purchase ? 100*returned/purchase : null,
    comparablePct:sum.stake ? 100*(sum.winningPayout+sum.refundAmount)/sum.stake : null,
    oldPct:sum.stake ? 100*sum.winningPayout/sum.stake : null};
}
module.exports = totals;
if (require.main === module) console.log(JSON.stringify(totals(JSON.parse(require('node:fs').readFileSync(process.argv[2])))));
