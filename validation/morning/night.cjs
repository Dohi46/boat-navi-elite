'use strict';
const {target,readyAt}=require('../../tools/night_close.cjs');
const {decide}=require('./gate.cjs');
const workflow='actions/workflows/night-close.yml';
const slot=now=>new Date(now+9*3600000).toISOString().slice(0,16);

function request(now){
  const local=slot(now);
  if(!['22:17','23:37','06:17'].includes(local.slice(11))) return null;
  return {day:target(new Date(now)),slot:local};
}
function check(now,inputs,doc){
  const start=Date.parse(inputs.slot+':00+09:00');
  const expected=Number.isFinite(start)&&request(start);
  if(!expected || expected.slot!==inputs.slot || expected.day!==inputs.day ||
     now<start || now-start>=15*60000 || target(new Date(now))!==inputs.day)
    throw Error('Expired or invalid closing request');
  const earliest=readyAt(doc,inputs.day);
  // Check date, engine, immutable race identity and pre-cutoff capture.
  decide({now:Date.parse(inputs.day+'T12:00:00+09:00'),existing:doc});
  if(now<earliest) return 'early';
  return doc.races.every(r=>r.result)?'saved':'close';
}
function night(clock,get,send,verify){
  const now=clock(), inputs=request(now);
  if(!inputs) return 'outside';
  const revision=get('commits/main').sha;
  verify(revision,['.github/workflows/night-close.yml','validation/morning/night.cjs',
    'tools/night_close.cjs','tools/night_official.py','tools/settle_daily_predictions.cjs','validation/morning/gate.cjs']);
  const file=get('contents/data/auto/'+inputs.day+'.json?ref='+revision);
  if(file.encoding!=='base64') throw Error('Snapshot unavailable');
  const state=check(now,inputs,JSON.parse(Buffer.from(file.content,'base64').toString()));
  if(state==='early') return state;
  if(state==='saved' && inputs.slot.slice(11)!=='06:17') return state;
  const runs=get(workflow+'/runs?branch=main&per_page=100').workflow_runs;
  if(runs.some(r=>r.status!=='completed')) return 'active';
  if(get('commits/main').sha!==revision) return 'changed';
  if(slot(clock())!==inputs.slot) return 'outside';
  return send(workflow+'/dispatches',{ref:'main',inputs});
}
if(require.main===module){
  const {day,slot}=process.env;
  if(!/^\d{4}-\d\d-\d\d$/.test(day)) throw Error('Bad day');
  const doc=JSON.parse(require('node:fs').readFileSync('data/auto/'+day+'.json','utf8'));
  console.log(check(Date.now(),{day,slot},doc));
}
module.exports={check,night,request};
