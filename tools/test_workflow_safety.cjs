#!/usr/bin/env node
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict');
const daily=fs.readFileSync('.github/workflows/daily-predictions.yml','utf8');
const settle=fs.readFileSync('.github/workflows/settle-predictions.yml','utf8');
function step(yaml,name){
 const marker='      - name: '+name+'\n';
 const start=yaml.indexOf(marker);
 assert(start>=0,'Missing workflow step: '+name);
 const next=yaml.indexOf('\n      - name: ',start+marker.length);
 return yaml.slice(start,next<0?undefined:next);
}
const baseline=step(daily,'Publish verified production baseline before experimental steps');
const shadow=step(daily,'Publish experimental shadow snapshots');
assert(daily.indexOf('      - name: Publish verified production baseline')<daily.indexOf('      - name: Test pre-cutoff shadow locking'));
assert.match(baseline,/git add -- "data\/auto\/\$today\.json"/);
assert.match(shadow,/if: steps\.shadow_validation\.outcome == 'success'/);
assert.match(shadow,/git add -- "data\/shadow\/\$today\.json"/);
assert.match(shadow,/Immutable published shadow lock differs/,'Daily shadow publishing must preserve remote locks');
assert.match(shadow,/git rebase origin\/main[\s\S]*?verify_immutable[\s\S]*?git push origin/,'Daily shadow retry must recheck locks');
const settled=step(settle,'Commit settled results');
const intraday=step(settle,'Publish validated pre-cutoff shadow locks');
assert(settle.indexOf('      - name: Match predictions')<settle.indexOf('      - name: Commit settled results'));
assert(settle.indexOf('      - name: Commit settled results')<settle.indexOf('      - name: Validate experimental collector scripts'),'Settle production before experimental collectors');
assert.doesNotMatch(settled,/git add (?:-- )?data\/shadow\//);
assert.match(intraday,/if: steps\.shadow_validation\.outcome == 'success'/);
assert.match(intraday,/Concurrent update changed a published shadow lock/);
assert.match(intraday,/git stash push --include-untracked/,'Experimental observations must not block rebase');
const observations=step(settle,'Publish experimental observations independently');
assert(settle.indexOf('      - name: Publish validated pre-cutoff shadow locks')<settle.indexOf('      - name: Publish experimental observations independently'),'Publish locked predictions before observations');
assert.match(observations,/git stash pop/,'Restore stashed observations');
assert.match(observations,/git restore -- "data\/shadow\/\$today\.json"/,'Discard invalid uncommitted tracked shadow before observation rebase');
assert.match(observations,/git ls-files --error-unmatch/,'Discard invalid untracked shadow before observation rebase');
assert.ok(observations.includes('data/odds/$day.json'),'Publish collected odds');
assert.ok(observations.includes('data/external/boatracecsv/$today.json'),'Publish collected external CSV');
assert.match(observations,/continue-on-error: true/,'Observation failures must not invalidate settlement');
assert.match(step(settle,'Report actual saved data'),/continue-on-error: true/);
console.log('PASS: baseline-first, validated shadow-only, and independent reporting');

// YAML removes ten spaces from these literal blocks. Bash requires an exact terminator.
const {spawnSync}=require('node:child_process');
function checkShell(script){
 const result=spawnSync('bash',['-n','-c',script],{timeout:3000,encoding:'utf8'});
 assert.equal(result.status,0,result.stderr);
 assert.equal(result.stderr,'');
}
const blocks=[...settle.matchAll(/^        run: \|\n((?:(?: {10}.*)?\n)+)/gm)]
 .map(m=>m[1].replace(/^ {10}/gm,''));
const publication=blocks.find(s=>s.includes('Concurrent update changed'));
assert(publication);
for(const script of blocks){
 checkShell(script);
 for(const match of script.matchAll(/<<'NODE'\n([\s\S]*?)\nNODE$/gm)){
  const result=spawnSync(process.execPath,['--check'],{timeout:3000,input:match[1],encoding:'utf8'});
  assert.equal(result.status,0,result.stderr);
 }
}
assert.equal((publication.match(/^NODE$/gm)||[]).length,2);
assert.throws(()=>checkShell(publication.replace(/\nNODE\n(?= +if git push)/,'\n    NODE\n')));
// Mock all external commands: exercise retry, exhaustion and failed lock validation.
for(const [mode,expected,count] of [['retry',0,2],['exhaust',1,5],['conflict',1,0]]){
 const stub=`
 pushes=0
 git(){
   case "$1" in
     diff) return 1;;
     push) pushes=$((pushes+1)); echo PUSH; [[ "${mode}" == retry && $pushes == 2 ]];;
     *) return 0;;
   esac
 }
 node(){ cat >/dev/null; [[ "${mode}" != conflict ]]; }
 sleep(){ :; }
 `;
 const r=spawnSync('bash',['-e','-c',stub+publication],{encoding:'utf8'});
 assert.equal(r.status,expected,r.stderr);
 assert.equal((r.stdout.match(/PUSH/g)||[]).length,count);
}

// Execute the actual rebase guard, with only the git reads replaced.
const retryGuard=[...publication.matchAll(/<<'NODE'\n([\s\S]*?)\nNODE$/gm)][1][1];
const snapshot={date:'2026-12-29',races:{'1-1':{picks:['1-2-3']}}};
for(const [remote,expected] of [[snapshot,null],
   [{...snapshot,date:'2026-12-28'},/Shadow date changed/],
   [{...snapshot,races:{'1-1':{picks:['2-1-3']}}},/Concurrent update changed/]]){
 const execute=()=>require('node:vm').runInNewContext(retryGuard,{
   process:{env:{SHADOW_DATE:snapshot.date}},
   require(name){
     assert.equal(name,'node:child_process');
     return {execFileSync(cmd,[verb,ref]){
       assert.equal(cmd,'git');
       assert.equal(verb,'show');
       assert.match(ref,/^(HEAD|origin\/main):data\/shadow\/2026-12-29\.json$/);
       return JSON.stringify(ref.startsWith('HEAD:')?snapshot:remote);
     }};
   }
 });
 if(expected)assert.throws(execute,expected);
 else assert.doesNotThrow(execute);
}
