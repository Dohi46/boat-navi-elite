'use strict';
// Read-only planner. No dispatch, credential access or network requests.
const {decide,dayAt}=require('./gate.cjs');
function plan(now,{existing,runs,programs}) {
  const day=dayAt(now);
  const time=new Date(now+9*3600000).toISOString().slice(11,16);
  if(!['07:15','07:30'].includes(time)) return 'outside';
  if(!Array.isArray(runs)) throw Error('Missing workflow status');
  const state=decide({now,existing,active:runs.some(r=>r.status!=='completed')});
  if(state!=='collect') return state;
  const keys=new Set();
  for(const [v,s] of Object.entries(programs.stadiums)) {
    for(const [n,r] of Object.entries(s.races)) {
      const key=Number(v)+'-'+Number(n);
      if(keys.has(key) || r.date!==day || !/^\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d)?$/.test(r.closed_at) ||
         !r.closed_at.startsWith(day) || !(Date.parse(r.closed_at.replace(' ','T')+'+09:00')>now) ||
         ![1,2,3,4,5,6].every(i=>Number(r.racers?.[i]?.national_win_rate)>0)) return 'not-ready';
      keys.add(key);
    }
  }
  if(!keys.size) return 'not-ready';
  return {workflow:'daily-predictions.yml',ref:'main',inputs:{morning_day:day}};
}
if(require.main===module) console.log(JSON.stringify(plan(Date.now(),JSON.parse(require('node:fs').readFileSync(0,'utf8')))));
module.exports=plan;
