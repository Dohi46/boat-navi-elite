const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const source=fs.readFileSync(require('node:path').join(__dirname,'../../morning-record.js'),'utf8');
test('HTTP 200 partial results are retried and retained across responses',async()=>{
 const nodes=new Map();
 const element=()=>({value:'',textContent:'',style:{},children:[],append(...x){this.children.push(...x)},replaceChildren(){this.children=[]},addEventListener(){}});
 const document={getElementById(id){if(!nodes.has(id))nodes.set(id,element());return nodes.get(id)},createElement:element,querySelectorAll(){return []}};
 let calls=0;
 const payout=[{combination:'1-2-3',amount:1000}];
 const context={document,Intl,Date,AbortController,setInterval(){},setTimeout(fn,ms){if(ms<5000)queueMicrotask(fn);return 1},clearTimeout(){},fetch:async url=>{
 const d=nodes.get('morningDate').value;
 const races=[1,2].map(race=>({venue:1,race,picks:[{pick:'1-2-3',stake:100}]}));
 if(url.startsWith('./'))return {ok:true,json:async()=>({date:d,races})};
 calls++;
 return {ok:true,json:async()=>({programs:{stadiums:{1:{races:{[calls]:{date:d,result:{payouts:{trifecta:payout}}}}}}}})};
 }};
 vm.runInNewContext(source,context);
 for(let i=0;i<100&&nodes.get('morningRefresh').disabled;i++)await new Promise(setImmediate);
 assert.equal(calls,2);
 assert.equal(nodes.get('morningRefresh').disabled,false);
 assert.match(nodes.get('morningStatus').textContent,/最新の公開結果を確認/);
 assert.equal(nodes.get('morningTotals').children[0].children[1].children[1].textContent,'2 / 2');
});

test('HTTP 200 persistent missing result is reported after three attempts',async()=>{
 const nodes=new Map();
 const element=()=>({value:'',textContent:'',style:{},children:[],append(...x){this.children.push(...x)},replaceChildren(){this.children=[]},addEventListener(){}});
 const document={getElementById(id){if(!nodes.has(id))nodes.set(id,element());return nodes.get(id)},createElement:element,querySelectorAll(){return []}};
 let calls=0;
 const payout=[{combination:'1-2-3',amount:1000}];
 const context={document,Intl,Date,AbortController,setInterval(){},setTimeout(fn,ms){if(ms<5000)queueMicrotask(fn);return 1},clearTimeout(){},fetch:async url=>{
 const d=nodes.get('morningDate').value;
 const races=[1,2].map(race=>({venue:1,race,picks:[{pick:'1-2-3',stake:100}]}));
 if(url.startsWith('./'))return {ok:true,json:async()=>({date:d,races})};
 calls++;
 return {ok:true,json:async()=>({programs:{stadiums:{1:{races:{1:{date:d,result:{payouts:{trifecta:payout}}}}}}}})};
 }};
 vm.runInNewContext(source,context);
 for(let i=0;i<100&&nodes.get('morningRefresh').disabled;i++)await new Promise(setImmediate);
 assert.equal(calls,3);
 assert.equal(nodes.get('morningRefresh').disabled,false);
 assert.match(nodes.get('morningStatus').textContent,/公開結果に未確定・未取得あり：1R/);
 assert.equal(nodes.get('morningTotals').children[0].children[1].children[1].textContent,'1 / 2');
});
