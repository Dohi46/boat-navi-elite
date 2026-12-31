'use strict';
// Approval candidate only. No scheduler, no writes from record.py or probe.cjs.
const {execFileSync}=require('node:child_process');
const {readFileSync}=require('node:fs');
const {resolve}=require('node:path');
const probe=require('./probe.cjs');
const repo='repos/Dohi46/boat-navi-elite/';
const workflow='actions/workflows/daily-predictions.yml';
async function launch(clock,get,source,send){
  const now=clock();
  if(!require('./timer.cjs').inSlot(now)) return 'outside';
  const revision=get('commits/main').sha;
  const proposal=await probe(now,path=>{
    const value=get(path);
    if(path.startsWith('contents/data/auto?') && !value.length) throw Error('Empty main directory');
    return value;
  },source,clock);
  if(typeof proposal==='string') return proposal;
  // A dispatch to the old, unguarded workflow must never be attempted.
  if(!/^[0-9a-f]{40}$/.test(revision)) throw Error('Invalid revision');
  for(const path of ['.github/workflows/daily-predictions.yml','validation/morning/gate.cjs']){
    const file=get('contents/'+path+'?ref='+revision);
    if(file.encoding!=='base64'||!Buffer.from(file.content,'base64').equals(readFileSync(resolve(__dirname,'../..',path))))
      throw Error('Unapproved main guard');
  }
  const runs=get(workflow+'/runs?branch=main&per_page=100').workflow_runs;
  if(runs.some(r=>r.status!=='completed')) return 'active';
  if(get('commits/main').sha!==revision) return 'changed';
  if(Math.floor(clock()/60000)!==Math.floor(now/60000)) return 'outside';
  // Never retry an ambiguous acknowledgement in this slot.
  return send(workflow+'/dispatches',{ref:proposal.ref,inputs:proposal.inputs});
}
module.exports=launch;
if(require.main===module){
  if(process.argv[2]!=='--approved-main') throw Error('Disabled');
  const get=p=>JSON.parse(execFileSync('gh',['api','--method','GET',repo+p],{timeout:8000,maxBuffer:8000000}));
  const source=async()=>{
    const res=await fetch('https://boatraceopenapi.github.io/api/v1/today.json',{signal:AbortSignal.timeout(8000)});
    if(!res.ok) throw Error('Source unavailable');
    return res.json();
  };
  const send=(p,body)=>{
    execFileSync('gh',['api','--method','POST',repo+p,'--input','-'],{input:JSON.stringify(body),timeout:10000});
    return 'requested';
  };
  launch(Date.now,get,source,send).then(console.log).catch(e=>{console.error(e.message);process.exitCode=1;});
}
