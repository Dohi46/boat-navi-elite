'use strict';
// Approval candidate only. No scheduler, no writes from record.py or probe.cjs.
const {execFileSync}=require('node:child_process');
const {readFileSync}=require('node:fs');
const {resolve}=require('node:path');
const probe=require('./probe.cjs');
const repo='repos/Dohi46/boat-navi-elite/';
const workflow='actions/workflows/daily-predictions.yml';
function verify(get,revision,paths){
  if(!/^[0-9a-f]{40}$/.test(revision)) throw Error('Invalid revision');
  for(const path of paths){
    const file=get('contents/'+path+'?ref='+revision);
    if(file.encoding!=='base64'||!Buffer.from(file.content,'base64').equals(readFileSync(resolve(__dirname,'../..',path))))
      throw Error('Unapproved main guard');
  }
}
async function launch(clock,get,source,send){
  const now=clock();
  if(!require('./timer.cjs').inSlot(now)) return require('./night.cjs').night(clock,get,send,verify.bind(null,get));
  const revision=get('commits/main').sha;
  const proposal=await probe(now,path=>{
    const value=get(path);
    if(path.startsWith('contents/data/auto?') && !value.length) throw Error('Empty main directory');
    return value;
  },source,clock);
  if(typeof proposal==='string') return proposal;
  // A dispatch to the old, unguarded workflow must never be attempted.
  verify(get,revision,['.github/workflows/daily-predictions.yml','validation/morning/gate.cjs',
    'tools/collect_daily_predictions.cjs']);
  const runs=get(workflow+'/runs?branch=main&per_page=100').workflow_runs;
  if(runs.some(r=>r.status!=='completed')) return 'active';
  if(get('commits/main').sha!==revision) return 'changed';
  if(Math.floor(clock()/60000)!==Math.floor(now/60000)) return 'outside';
  // Never retry an ambiguous acknowledgement in this slot.
  return send(workflow+'/dispatches',{ref:proposal.ref,inputs:proposal.inputs});
}
function once(directory,now,send){
  const fs=require('node:fs');
  fs.mkdirSync(directory,{recursive:true,mode:0o700});
  const lock=resolve(directory,String(Math.floor(now/60000)));
  try { fs.writeFileSync(lock,'reserved',{flag:'wx',mode:0o600}); }
  catch(error){ if(error.code==='EEXIST') return 'reserved'; throw error; }
  return send();
}
module.exports=launch;
module.exports.once=once;
if(require.main===module){
  const mode=process.argv[2];
  if(!['--approved-morning','--approved-night'].includes(mode)) throw Error('Disabled');
  const started=Date.now();
  const morning=require('./timer.cjs').inSlot(started);
  if(morning!==(mode==='--approved-morning')) throw Error('Wrong slot');
  const get=p=>JSON.parse(execFileSync('gh',['api','--method','GET',repo+p],{timeout:8000,maxBuffer:8000000}));
  const source=async()=>JSON.parse(execFileSync('curl',['--fail','--silent','--show-error',
    '--max-time','8','https://boatraceopenapi.github.io/api/v1/today.json'],{maxBuffer:16000000}));
  const send=(p,body)=>once(resolve(require('node:os').homedir(),'.boat-nexus-slots'),started,()=>{
    if(p!==(morning?workflow:'actions/workflows/night-close.yml')+'/dispatches') throw Error('Wrong workflow');
    if(Math.floor(Date.now()/60000)!==Math.floor(started/60000)) return 'outside';
    execFileSync('gh',['api','--method','POST',repo+p,'--input','-'],{input:JSON.stringify(body),timeout:10000});
    return 'requested';
  });
  launch(Date.now,get,source,send).then(console.log).catch(e=>{console.error(e.message);process.exitCode=1;});
}
