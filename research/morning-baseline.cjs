// Read-only research baseline; no production writes.
const fs=require('node:fs');
function summarize(doc){
 const seen=new Set();let settled=0,hitRaces=0,hitPicks=0;
 for(const r of doc.races){const key=JSON.stringify([doc.date,Number(r.venue),Number(r.race)]);if(seen.has(key))throw Error('duplicate race '+key);seen.add(key);
 const w=r.result?.winningCombinations;if(!Array.isArray(w)||!w.length||!w.every(p=>typeof p.combination==='string'&&/^[1-6]-[1-6]-[1-6]$/.test(p.combination)&&new Set(p.combination.split('-')).size===3&&Number(p.amount)>0))continue;
 if(!Array.isArray(r.picks)||!r.picks.length)continue;
 settled++;const winners=new Set(w.map(p=>p.combination));const n=r.picks.filter(p=>winners.has(p.pick)).length;hitPicks+=n;if(n)hitRaces++;
 }return {total:seen.size,settled,unresolved:seen.size-settled,hitRaces,hitPicks,hitRate:settled?hitRaces/settled:null};
}
module.exports={summarize};
if(require.main===module)console.log(JSON.stringify(summarize(JSON.parse(fs.readFileSync(process.argv[2],'utf8'))),null,2));
