const assert = require('node:assert/strict');
const {target,validate} = require('./night_close.cjs');
const day = '2026-12-30';
const race = {venue:20,race:12,raceDate:day,cutoff:day+' 20:45:00'};
const doc = {date:day,races:[race]};
const evening = new Date('2026-12-30T22:17:00+09:00');
const morning = new Date('2026-12-31T06:17:00+09:00');
for (const time of [evening,morning]) {
  assert.equal(target(time),day);
  validate(doc,day,time);
}
assert.throws(()=>validate(doc,day,new Date('2026-12-30T21:14:59+09:00')));
assert.throws(()=>validate({...doc,races:[race,race]},day,evening));
assert.throws(()=>validate({...doc,races:[]},day,morning));
assert.throws(()=>validate({...doc,races:[{...race,cutoff:'bad'}]},day,morning));
