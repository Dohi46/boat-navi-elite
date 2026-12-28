'use strict';
// Pure status policy for scheduled GitHub Actions runs.
function workflowStatus({id,date,today,hour,matching}){
 const success=matching.find(r=>r.status==='completed'&&r.conclusion==='success');
 const latest=matching[0]||null;
 const grace=!latest&&date===today&&['research','quality','dailyMonitor'].includes(id)&&hour<3;
 const latestFailed=latest?.status==='completed'&&latest.conclusion!=='success';
 const reported=latestFailed?latest:(success||latest);
 return {reported,status:latestFailed?'alert':success?'ok':grace||latest?.status==='in_progress'||latest?.status==='queued'?'pending':'alert',success,latest};
}
function shadowStatus({date,expectedDate,valid,legacy,invalid}){
 if(date!==expectedDate||invalid>0)return 'alert';
 if(valid>0)return 'ok';
 return legacy>0?'pending':'alert';
}
function snapshotStatus(data,date){
 const rows=Array.isArray(data?.races)?data.races:[];
 const keys=new Set();
 let duplicates=0,invalid=0,unsettled=0;
 for(const r of rows){
  if(!r?.result)unsettled++;
  const v=Number(r?.venue),n=Number(r?.race);
  if(!Number.isInteger(v)||v<1||v>24||!Number.isInteger(n)||n<1||n>12||
     r?.raceDate!==date||!r?.cutoff||!Array.isArray(r?.picks)||!r.picks.length)invalid++;
  const key=v+'-'+n;
  if(keys.has(key))duplicates++;
  keys.add(key);
 }
 const countsMatch=data?.settlement?.settledRaces===rows.length-unsettled&&
   data?.settlement?.pendingRaces===unsettled;
 const ok=data?.date===date&&rows.length>0&&!unsettled&&!duplicates&&!invalid&&countsMatch;
 return {id:'snapshot',date,status:ok?'ok':'alert',races:rows.length,unsettled,duplicates,invalid,countsMatch};
}
module.exports={workflowStatus,shadowStatus,snapshotStatus};
