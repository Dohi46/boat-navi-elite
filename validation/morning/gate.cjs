'use strict';
// Offline decision shared by the independent timer and the serialized workflow.
const {readFileSync}=require('node:fs');
const dayAt=now=>new Date(now+9*3600000).toISOString().slice(0,10);
function decide({now,requested,existing,active=false}) {
  const day=dayAt(now);
  if(requested && requested!==day) throw Error('Expired dispatch');
  if(requested && !/^07:(1[5-9]|[23][0-9]|4[0-4])$/.test(new Date(now+9*3600000).toISOString().slice(11,16)))
    throw Error('Expired morning window');
  if(existing!==null) {
    if(existing.date!==day || existing.engine!=='v13-reference-no-odds' ||
       !Array.isArray(existing.races) || !existing.races.length) throw Error('Invalid existing baseline');
    const keys=new Set();
    for(const r of existing.races) {
      const key=r.venue+'-'+r.race;
      const cutoff=String(r.cutoff).replace(' ','T');
      if(!r.venue || !r.race || keys.has(key) || r.raceDate!==day ||
         !Array.isArray(r.picks) || !r.picks.length ||
         !(Date.parse(r.capturedAt)<Date.parse(cutoff+(/(Z|[+-]\d\d:\d\d)$/.test(cutoff)?'':'+09:00'))))
        throw Error('Invalid existing race');
      keys.add(key);
    }
    return 'saved';
  }
  return active?'active':'collect';
}
if(require.main===module) {
  const now=Date.now();
  let existing=null;
  try {
    existing=JSON.parse(readFileSync('data/auto/'+dayAt(now)+'.json','utf8'));
    if(existing===null) throw Error('Null baseline');
  } catch(e) { if(e.code!=='ENOENT') throw e; }
  console.log('decision='+decide({now,requested:process.env.REQUEST_DAY,existing}));
}
module.exports={decide,dayAt};
