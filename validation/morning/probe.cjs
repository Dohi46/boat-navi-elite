'use strict';
// Optional independent timer entry point. GET only. Output is a proposal.
const {execFileSync}=require('node:child_process');
const {dayAt}=require('./gate.cjs');
const plan=require('./timer.cjs');
async function probe(now,get,source,clock=()=>now){
  if(!plan.inSlot(now)) return 'outside';
  const day=dayAt(now);
  const runs=get('actions/workflows/daily-predictions.yml/runs?branch=main&per_page=100').workflow_runs;
  const listing=get('contents/data/auto?ref=main');
  if(!Array.isArray(listing)||listing.length>=1000) throw Error('Incomplete directory listing');
  let existing=null;
  if(listing.some(f=>f.name===day+'.json')){
    const file=get('contents/data/auto/'+day+'.json?ref=main');
    existing=JSON.parse(Buffer.from(file.content,'base64').toString());
    if(!existing) throw Error('Malformed snapshot');
  }
  const input={runs,existing};
  if(existing || runs.some(r=>r.status!=='completed')) return plan(now,input);
  const programs=(await source()).programs;
  const received=clock();
  if(Math.floor(received/60000)!==Math.floor(now/60000)) return 'outside';
  return plan(received,{...input,programs});
}
if(require.main===module){
  const get=path=>JSON.parse(execFileSync('gh',['api','--method','GET','repos/Dohi46/boat-navi-elite/'+path],{timeout:15000,maxBuffer:8000000}));
  probe(Date.now(),get,async()=>{
    const res=await fetch('https://boatraceopenapi.github.io/api/v1/today.json',{signal:AbortSignal.timeout(15000)});
    if(!res.ok) throw Error('Source HTTP '+res.status);
    return res.json();
  },Date.now).then(value=>console.log(JSON.stringify(value))).catch(error=>{console.error(error.message);process.exitCode=1;});
}
module.exports=probe;
