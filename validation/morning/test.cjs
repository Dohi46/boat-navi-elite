'use strict';
const test=require('node:test'), assert=require('node:assert/strict');
const plan=require('./timer.cjs'), {decide}=require('./gate.cjs');
const day='2026-12-29', now=Date.parse(day+'T07:15:00+09:00');
const race={date:day,closed_at:day+' 09:00:00',racers:Object.fromEntries([1,2,3,4,5,6].map(i=>[i,{national_win_rate:5}]))};
const input={runs:[],existing:null,programs:{stadiums:{1:{races:{1:race}}}}};
const existing={date:day,engine:'v13-reference-no-odds',races:[{venue:1,race:1,picks:[{}],raceDate:day,cutoff:race.closed_at,capturedAt:new Date(now).toISOString()}]};
test('independent JST slots and delayed cron',()=>{
  for(const minutes of [0,15]) assert.deepEqual(plan(now+minutes*60000,input),{workflow:'daily-predictions.yml',ref:'main',inputs:{morning_day:day}});
  assert.equal(plan(now+60000,input),'outside');
  assert.equal(decide({now:now+359*60000,existing}),'saved');
  assert.equal(decide({now:now+359*60000,existing:null}),'collect');
});
test('no duplicate trigger or stale request',()=>{
  for(const status of ['queued','in_progress','waiting']) assert.equal(plan(now,{...input,runs:[{status}]}),'active');
  assert.equal(plan(now,{...input,existing}),'saved');
  assert.throws(()=>decide({now,existing:null,requested:'2026-12-28'}));
  assert.throws(()=>decide({now,existing:{...existing,races:existing.races.concat(existing.races)}}));
  assert.throws(()=>plan(now,{...input,runs:null}));
});
test('incomplete, stale or closed input is withheld',()=>{
  for(const change of [{racers:{}},{date:'2026-12-28'},{closed_at:day+' 07:15:00'}]){
    const sample=structuredClone(input);
    Object.assign(sample.programs.stadiums[1].races[1],change);
    assert.equal(plan(now,sample),'not-ready');
  }
});
test('missing file and damaged snapshot are distinct',()=>{
  assert.throws(()=>decide({now,existing:{date:day,races:[]}}));
  const late=structuredClone(existing);
  late.races[0].capturedAt=day+'T09:00:00+09:00';
  assert.throws(()=>decide({now,existing:late}));
});
test('read-only probe fails closed on errors and checks active runs',async()=>{
  const probe=require('./probe.cjs');
  const get=p=>p.startsWith('actions/')?{workflow_runs:[]}:[];
  assert.equal((await probe(now,get,async()=>input)).inputs.morning_day,day);
  assert.equal(await probe(now,p=>p.startsWith('actions/')?{workflow_runs:[{status:'queued'}]}:[],assert.fail),'active');
  await assert.rejects(probe(now,()=>{throw Error('403')},assert.fail),/403/);
});
test('each lane can use another valid input when national rate is missing',()=>{
  const sample=structuredClone(input);
  const row=sample.programs.stadiums[1].races[1];
  row.racers[1]={average_start_timing:'0.15'};
  assert.equal(plan(now,sample).inputs.morning_day,day);
  for(const bad of [true,Infinity,'Infinity',null,-1,0,'']){
    row.racers[1]={average_start_timing:bad};
    assert.equal(plan(now,sample),'not-ready');
  }
  row.preview={racers:{1:{exhibition_time:6.8}}};
  assert.equal(plan(now,sample).inputs.morning_day,day);
  sample.programs.stadiums[1].races['01']=row;
  assert.equal(plan(now,sample),'not-ready');
});
test('no requests outside slots or delayed proposals on a stale clock',async()=>{
  const probe=require('./probe.cjs');
  assert.equal(await probe(now+60000,assert.fail,assert.fail),'outside');
  const get=p=>p.startsWith('actions/')?{workflow_runs:[]}:[];
  assert.equal(await probe(now,get,async()=>input,()=>now+900000),'outside');
});
test('retry only when first slot did not save and no main job is pending',()=>{
  const retry=now+15*60000;
  assert.equal(plan(now,{...input,programs:{stadiums:{}}}),'not-ready');
  assert.equal(plan(retry,input).inputs.morning_day,day);
  assert.equal(plan(retry,{...input,existing}),'saved');
  assert.equal(plan(retry,{...input,runs:[{status:'queued'}]}),'active');
  assert.throws(()=>plan(retry,{...input,existing:{...existing,races:[]}}));
});
test('independent launch: approved receiver, concurrent runs and expired slot',async()=>{
  const launch=require('./launch.cjs');
  let active=false, approved=true, calls=0, minute=now;
  const get=p=>{
    if(p==='commits/main') return {sha:'a'.repeat(40)};
    if(p.startsWith('actions/')) return {workflow_runs:active?[{status:'queued'}]:[]};
    if(p.startsWith('contents/data/')) return [{name:'prior.json'}];
    const path=p.slice(9).split('?')[0];
    return {encoding:'base64',content:approved?require('node:fs').readFileSync(path,'base64'):''};
  };
  const send=(path,body)=>{
    assert.equal(path,'actions/workflows/daily-predictions.yml/dispatches');
    assert.deepEqual(body,{ref:'main',inputs:{morning_day:day}});
    calls++; active=true; return 'requested';
  };
  const run=()=>launch(()=>minute,get,async()=>input,send);
  assert.equal(await run(),'requested');
  minute+=900000;
  assert.equal(await run(),'active');
  active=false; approved=false;
  await assert.rejects(run(),/guard/);
  approved=true;
  assert.equal(await launch(()=>minute,get,async()=>{minute+=60000;return input;},send),'outside');
  assert.equal(calls,1);
});
test('night and next-day audit share a target and fail closed',async()=>{
  const {check,request}=require('./night.cjs');
  const launch=require('./launch.cjs');
  let snapshot={...existing,races:existing.races.map(r=>({...r,result:null}))};
  let busy=false, changed=false, count=0;
  const get=p=>{
    if(p==='commits/main') return {sha:(changed && count++ ? 'b':'a').repeat(40)};
    if(p.startsWith('actions/')) return {workflow_runs:busy?[{status:'waiting'}]:[]};
    const content=p.startsWith('contents/data/')?Buffer.from(JSON.stringify(snapshot)):
      require('node:fs').readFileSync(p.slice(9).split('?')[0]);
    return {encoding:'base64',content:content.toString('base64')};
  };
  for(const time of ['2026-12-29T22:17','2026-12-29T23:37','2026-12-30T06:17']){
    const t=Date.parse(time+':00+09:00');
    const inputs={day,slot:time};
    assert.deepEqual(request(t),inputs);
    assert.equal(check(t,inputs,snapshot),'close');
    assert.throws(()=>check(t+900000,inputs,snapshot));
    assert.throws(()=>check(t,{...inputs,day:'2026-12-30'},snapshot));
    assert.throws(()=>check(t,inputs,{...snapshot,races:snapshot.races.concat(snapshot.races)}));
    const run=()=>launch(()=>t,get,assert.fail,(path,body)=>{
      assert.equal(path,'actions/workflows/night-close.yml/dispatches');
      assert.deepEqual(body,{ref:'main',inputs});
      return 'requested';
    });
    assert.equal(await run(),'requested');
    busy=true; assert.equal(await run(),'active'); busy=false;
    count=0; changed=true; assert.equal(await run(),'changed'); changed=false;
    snapshot.races[0].result={stake:500};
    assert.equal(await run(),time.endsWith('06:17')?'requested':'saved');
    snapshot.races[0].result=null;
  }
});
test('late closing and ambiguous delivery are withheld',()=>{
  const {check,request}=require('./night.cjs');
  const late={...existing,races:[{...existing.races[0],cutoff:day+' 22:25:00'}]};
  for(const [time,result] of [['22:17','early'],['23:37','close']]){
    const t=Date.parse(day+'T'+time+':00+09:00');
    assert.equal(check(t,request(t),late),result);
  }
  assert.throws(()=>decide({now:now+1800000,requested:day,existing:null}),/Expired/);
  const once=require('./launch.cjs').once;
  const dir=require('node:fs').mkdtempSync(require('node:path').join(require('node:os').tmpdir(),'slot-'));
  assert.throws(()=>once(dir,now,()=>{throw Error('timeout');}),/timeout/);
  assert.equal(once(dir,now+1000,assert.fail),'reserved');
  assert.equal(once(dir,now+900000,()=>true),true);
});
