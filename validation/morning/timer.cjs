'use strict';
// Read-only planner. No dispatch, credential access or network requests.
const {decide,dayAt}=require('./gate.cjs');
const fields=['national_win_rate','local_win_rate','motor_top_2_percent','average_start_timing','local_top_3_percent'];
function valid(x){
  return ['number','string'].includes(typeof x) && Number.isFinite(Number(x)) && Number(x)>0;
}
function hasInputs(r){
  return [1,2,3,4,5,6].every(i=>fields.some(k=>valid(r.racers?.[i]?.[k])) ||
    valid(r.preview?.racers?.[i]?.exhibition_time));
}
function inSlot(now){
  const time=new Date(now+9*3600000).toISOString().slice(11,16);
  return ['07:15','07:30'].includes(time);
}
function plan(now,{existing,runs,programs}) {
  const day=dayAt(now);
  if(!inSlot(now)) return 'outside';
  if(!Array.isArray(runs)) throw Error('Missing workflow status');
  const state=decide({now,existing,active:runs.some(r=>r.status!=='completed')});
  if(state!=='collect') return state;
  const keys=new Set();
  for(const [v,s] of Object.entries(programs.stadiums)) {
    for(const [n,r] of Object.entries(s.races)) {
      const key=Number(v)+'-'+Number(n);
      if(!Number.isInteger(+v)||+v<1||+v>24||!Number.isInteger(+n)||+n<1||+n>12||keys.has(key) || r.date!==day || !/^\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d)?$/.test(r.closed_at) ||
         !r.closed_at.startsWith(day) || !(Date.parse(r.closed_at.replace(' ','T')+'+09:00')>now) ||
         !hasInputs(r)) return 'not-ready';
      keys.add(key);
    }
  }
  if(!keys.size) return 'not-ready';
  return {workflow:'daily-predictions.yml',ref:'main',inputs:{morning_day:day}};
}
if(require.main===module) console.log(JSON.stringify(plan(Date.now(),JSON.parse(require('node:fs').readFileSync(0,'utf8')))));
module.exports=plan;
module.exports.inSlot=inSlot;
