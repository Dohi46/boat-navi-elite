const API_TODAY="https://boatraceopenapi.github.io/api/v1/today.json";
const STADIUMS={1:"桐生",2:"戸田",3:"江戸川",4:"平和島",5:"多摩川",6:"浜名湖",7:"蒲郡",8:"常滑",9:"津",10:"三国",11:"びわこ",12:"住之江",13:"尼崎",14:"鳴門",15:"丸亀",16:"児島",17:"宮島",18:"徳山",19:"下関",20:"若松",21:"芦屋",22:"福岡",23:"唐津",24:"大村"};
const COLORS=["#f3f3f3","#252525","#e34c4c","#3979d0","#eac84b","#45a66c"];
let data=null, selected=[], records=JSON.parse(localStorage.getItem("bn_records")||"[]"), currentVenue=null;
const $=id=>document.getElementById(id);
function page(name){document.querySelectorAll(".page").forEach(x=>x.classList.toggle("active",x.id===name));document.querySelectorAll("[data-page]").forEach(x=>x.classList.toggle("active",x.dataset.page===name));window.scrollTo({top:0,behavior:"smooth"});}
document.querySelectorAll("[data-page]").forEach(b=>b.addEventListener("click",()=>page(b.dataset.page)));
document.getElementById("goDailyPredictions")?.addEventListener("click",()=>{
 page("analysis");
 document.getElementById("dailyAutoPanel")?.scrollIntoView({behavior:"smooth",block:"start"});
 document.getElementById("dailyAutoLoad")?.focus({preventScroll:true});
});
function yen(n){return Number(n||0).toLocaleString("ja-JP")+"円";}
function getStadiums(){return data?.programs?.stadiums||{};}
function getRaces(stadium){return stadium?.races||{};}
function stadiumEntries(){return Object.entries(getStadiums()).filter(([k,v])=>Object.keys(getRaces(v)).length);}
function setStatus(ok,msg){$("apiBadge").textContent=ok?"CONNECTED":"OFFLINE";$("apiBadge").style.color=ok?"#7ac7a0":"#e58c8c";$("apiMessage").textContent=msg;}
async function loadData(){
 $("apiMessage").textContent="公開データを取得しています…";$("apiBadge").textContent="LOADING";
 try{
  const res=await fetch(API_TODAY,{cache:"no-store"});
  if(!res.ok)throw new Error("HTTP "+res.status);
  const json=await res.json();
  if(!json?.programs?.stadiums)throw new Error("データ形式を確認できません");
  data=json;autoLoadOdds();sessionStorage.setItem("bn_today",JSON.stringify({at:Date.now(),data}));
  setStatus(true,"本日の公開JSONを取得しました。データは約10分間隔で更新されますが、実際の反映には遅れが生じる場合があります。");
  $("dataUpdated").textContent="取得 "+new Date().toLocaleTimeString("ja-JP",{hour:"2-digit",minute:"2-digit"});
  renderVenues();populateSelectors();renderStats();
 }catch(err){
  const cached=sessionStorage.getItem("bn_today");
  if(cached){try{data=JSON.parse(cached).data;setStatus(false,"最新データを取得できません。直近のセッション内キャッシュを表示しています。");renderVenues();populateSelectors();}catch{}}
  else setStatus(false,"データ取得に失敗しました。通信環境を確認して再取得してください。詳細: "+err.message);
 }
}
/* Near-deadline preview refresh: read-only; never changes v13 or bn_records. */
let previewRefreshBusy=false,previewRefreshLast=0;
function selectedRaceCutoffMs(r){
 const raw=String(r?.closed_at||'');
 if(/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}/.test(raw)){const ms=Date.parse(raw.replace(' ','T'));return Number.isFinite(ms)?ms:null;}
 if(/^\d{2}:\d{2}/.test(raw)){const [h,m]=raw.slice(0,5).split(':').map(Number);const d=new Date();d.setHours(h,m,0,0);return d.getTime();}
 return null;
}
async function refreshNearDeadlinePreview(){
 if(document.hidden||previewRefreshBusy||Date.now()-previewRefreshLast<120000)return;
 if(!document.getElementById('races')?.classList.contains('active'))return;
 const venue=$('venueSelect')?.value,race=$('raceSelect')?.value;
 const before=selectedRace('venueSelect','raceSelect'),cutoff=selectedRaceCutoffMs(before);
 if(!before||cutoff===null)return;
 const remaining=cutoff-Date.now();
 if(remaining<0||remaining>10*60*1000)return;
 previewRefreshBusy=true;previewRefreshLast=Date.now();
 try{
  const res=await fetch(API_TODAY,{cache:'no-store'});
  if(!res.ok)throw Error('HTTP '+res.status);
  const fresh=await res.json();
  if(!fresh?.programs?.stadiums)return;
  data=fresh;
  sessionStorage.setItem('bn_today',JSON.stringify({at:Date.now(),data}));
  if($('venueSelect')?.value===venue&&$('raceSelect')?.value===race&&document.getElementById('races')?.classList.contains('active'))renderRace();
  $('dataUpdated').textContent='取得 '+new Date().toLocaleTimeString('ja-JP',{hour:'2-digit',minute:'2-digit'});
 }catch(e){console.warn('Preview refresh unavailable:',e.message);}
 finally{previewRefreshBusy=false;}
}
setInterval(refreshNearDeadlinePreview,60000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refreshNearDeadlinePreview();});
function renderVenues(){
 const entries=stadiumEntries();$("venueCount").textContent=entries.length;$("raceCount").textContent=entries.reduce((n,[,s])=>n+Object.keys(getRaces(s)).length,0);
 const host=$("venueList");host.innerHTML="";
 if(!entries.length){host.innerHTML='<div class="card status">本日の開催データはありません。</div>';return;}
 entries.forEach(([id,s])=>{
  const name=STADIUMS[Number(id)]||("競艇場 "+id),races=Object.entries(getRaces(s));
  const details=document.createElement("details");details.className="card home-venue";
  const summary=document.createElement("summary");summary.className="home-venue-summary";
  summary.innerHTML=`<span class="home-venue-title"><span class="eyebrow">STADIUM ${String(id).padStart(2,"0")}</span><strong>${name}</strong></span><span class="home-venue-right"><span class="badge">${races.length} RACES</span><span class="home-venue-chevron">⌄</span></span>`;
  details.append(summary);
  const grid=document.createElement("div");grid.className="home-race-grid";
  races.forEach(([rn,r])=>{
   const btn=document.createElement("button");btn.className="home-race-button";btn.type="button";
   const time=r.closed_at?String(r.closed_at).slice(11,16):"—";
   btn.innerHTML=`<b>${rn}R</b><span>${time}</span>`;
   btn.title=(r.title||"レース情報")+" / 締切 "+time;
   btn.addEventListener("click",()=>{setSelectors(id,rn);page("races");renderRace();});
   grid.append(btn);
  });
  details.append(grid);host.append(details);
 });;
}
function fillSelect(el,items,selected){el.innerHTML="";items.forEach(([v,label])=>{const o=document.createElement("option");o.value=v;o.textContent=label;el.append(o)});if(selected!==undefined)el.value=String(selected);}
function populateSelectors(){
 const entries=stadiumEntries().map(([id])=>[id,STADIUMS[Number(id)]||("競艇場 "+id)]);
 ["venueSelect","aiVenue","manualVenue"].forEach(id=>fillSelect($(id),entries));
 updateRaceOptions("venueSelect","raceSelect");updateRaceOptions("aiVenue","aiRace");updateRaceOptions("manualVenue","manualRace");
 ["venueSelect","aiVenue","manualVenue"].forEach(id=>{const el=$(id);if(el.dataset.raceChangeBound==="true")return;el.addEventListener("change",()=>updateRaceOptions(id,id==="venueSelect"?"raceSelect":id==="aiVenue"?"aiRace":"manualRace"));el.dataset.raceChangeBound="true";});
}
function updateRaceOptions(venueId,raceId){const s=getStadiums()[$(venueId).value];fillSelect($(raceId),Object.keys(getRaces(s)).map(x=>[x,x+"R"]));if(venueId==="venueSelect")renderRace();if(venueId==="aiVenue")oddsHeader("ai");}
function setSelectors(venue,race){$("venueSelect").value=venue;updateRaceOptions("venueSelect","raceSelect");$("raceSelect").value=race;}
function selectedRace(venueId,raceId){return getRaces(getStadiums()[$(venueId).value])?.[$(raceId).value];}
function lane(n){return `<span class="lane" style="background:${COLORS[Number(n)-1]||"#ddd"}">${n}</span>`;}

/* v12: 公開データに含まれる3連単オッズ。未取得時は数字を表示しない。 */
function trifectaRows(){const p=[];for(let a=1;a<=6;a++)for(let b=1;b<=6;b++)for(let c=1;c<=6;c++)if(a!==b&&a!==c&&b!==c)p.push(a+'-'+b+'-'+c);return p;}
const ODDS_ENDPOINT='https://lamrongol.github.io/BoatraceOdds/v3/';
let separateOdds=null,separateOddsDate='',separateOddsFetchedAt=null,oddsLoading=null,oddsError='';
function jstOddsDate(){return new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Tokyo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());}
function trifectaOdds(venue,race){
 if(separateOddsDate!==jstOddsDate()||!Array.isArray(separateOdds?.odds))return null;
 const found=separateOdds.odds.find(x=>Number(x.stadium_number)===Number(venue)&&Number(x.number)===Number(race)&&x.date===separateOddsDate);
 return found?.trifecta_odds||null;
}
// Parse the public BoatraceCSV od3 snapshot (not final odds).
function parseOddsCsv(text,date){
 const lines=String(text).replace(/^\uFEFF/,'').split(/\r?\n/).filter(Boolean);
 const parse=line=>{const out=[];let cell='',quoted=false;for(let i=0;i<line.length;i++){const ch=line[i];if(ch==='"'){if(quoted&&line[i+1]==='"'){cell+='"';i++;}else quoted=!quoted;}else if(ch===','&&!quoted){out.push(cell);cell='';}else cell+=ch;}out.push(cell);return out;};
 if(lines.length<2)throw Error('CSVデータが空です');
 const headers=parse(lines[0]),idx=name=>headers.indexOf(name);
 const di=idx('レース日'),vi=idx('レース場'),ri=idx('レース回'),ti=idx('取得日時');
 if([di,vi,ri,ti].some(i=>i<0))throw Error('CSV共通列がありません');
 const cols=[];for(let a=1;a<=6;a++)for(let b=1;b<=6;b++)for(let c=1;c<=6;c++)if(a!==b&&a!==c&&b!==c){const key=a+'-'+b+'-'+c;cols.push([key,idx('3連単_'+key)]);}
 if(cols.some(([,i])=>i<0))throw Error('3連単120列が不足しています');
 const odds=[],times=[];
 for(const line of lines.slice(1)){
  const row=parse(line);if(row[di]!==date)continue;
  const venue=Number(row[vi]),race=Number(String(row[ri]).replace(/R$/i,''));
  if(!Number.isInteger(venue)||venue<1||venue>24||!Number.isInteger(race)||race<1||race>12)continue;
  const table={},stamp=Date.parse(row[ti]);
  if(!Number.isFinite(stamp))continue;
  let count=0;
  for(const [key,i] of cols){
   const raw=row[i],value=Number(raw);
   if(raw===''||!Number.isFinite(value)||value<=0)continue;
   const [x,y,z]=key.split('-');((table[x]??={})[y]??={})[z]=value;count++;
  }
  if(!count)continue;
  odds.push({date,stadium_number:venue,number:race,trifecta_odds:table});
  times.push(stamp);
 }
 if(!odds.length)throw Error('当日の有効なオッズ行がありません');
 return {odds,latestAt:new Date(Math.max(...times)),source:'BoatraceCSV・締切直前の集計中オッズ'};
}
async function loadSeparateOdds(force=false){
 const date=jstOddsDate();
 if(!force&&separateOdds&&separateOddsDate===date)return;
 if(oddsLoading)return oddsLoading;
 oddsLoading=(async()=>{
  const d=date.replaceAll('-',''),errors=[];
  const urls=[ODDS_ENDPOINT+d.slice(0,4)+'/'+d+'.json',ODDS_ENDPOINT+'today.json'];
  for(const [i,url] of urls.entries()){
   try{
    const response=await fetch(url,{cache:'no-store'});
    if(!response.ok)throw Error('HTTP '+response.status);
    const result=await response.json();
    if(!Array.isArray(result?.odds)||!result.odds.length)throw Error('オッズ配列がありません');
    const dates=new Set(result.odds.map(x=>String(x?.date||'')));
    if(dates.size!==1||!dates.has(date))throw Error('開催日が一致しません');
    separateOdds=result;separateOddsDate=date;separateOddsFetchedAt=new Date();oddsError='';return;
   }catch(e){errors.push((i===0?'日付指定':'today.json')+': '+e.message);}
  }
  try{
   const url='https://boatracecsv.github.io/data/previews/od3/'+date.replaceAll('-','/')+'.csv';
   const response=await fetch(url,{cache:'no-store'});
   if(!response.ok)throw Error('HTTP '+response.status);
   const parsed=parseOddsCsv(await response.text(),date);
   separateOdds=parsed;separateOddsDate=date;separateOddsFetchedAt=parsed.latestAt;oddsError='';return;
  }catch(e){errors.push('BoatraceCSV: '+e.message);}
  separateOdds=null;separateOddsDate='';separateOddsFetchedAt=null;
  throw Error(errors.join(' ／ '));
 })();
 try{await oddsLoading;}catch(e){oddsError=e.message;throw e;}finally{oddsLoading=null;}
}
function refreshOddsViews(){if($('raceOddsPanel'))oddsHeader('race');if($('aiOddsPanel'))oddsHeader('ai');renderTicketOdds();}
function autoLoadOdds(){loadSeparateOdds().then(refreshOddsViews).catch(refreshOddsViews);}

function oddsValue(table,pick){const [a,b,c]=pick.split('-');const v=table?.[a]?.[b]?.[c];const n=Number(v);return v!==null&&v!==undefined&&v!==''&&Number.isFinite(n)&&n>0?n:null;}
function oddsHeader(kind){
 const ai=kind==='ai',el=$(ai?'aiOddsPanel':'raceOddsPanel');if(!el)return;
 const v=$(ai?'aiVenue':'venueSelect').value,r=$(ai?'aiRace':'raceSelect').value,t=trifectaOdds(v,r);
 const count=t?trifectaRows().filter(p=>oddsValue(t,p)!==null).length:0;
 el.innerHTML='<div class="notice"><div class="row"><b>3連単オッズ '+(ai?'｜AI LAB':'｜全120通り')+'</b><button class="ghost" style="padding:8px;font-size:12px">↻ オッズ更新</button></div><div class="tiny muted" style="margin-top:7px">'+(count?count+'/120通り取得'+(separateOddsFetchedAt?' · 取得 '+separateOddsFetchedAt.toLocaleTimeString('ja-JP'):''):(oddsError?'取得できません：'+oddsError:'オッズ未取得'))+' · 非公式データ（約30分間隔・遅延あり）</div></div>';
 el.querySelector('button').addEventListener('click',async()=>{const btn=el.querySelector('button');btn.disabled=true;btn.textContent='取得中…';try{await loadSeparateOdds(true);}catch(e){}refreshOddsViews();});
 if(!ai)renderAllOdds();
}
function renderAllOdds(){
 const host=$('raceOddsPanel');if(!host)return;
 const t=trifectaOdds($('venueSelect').value,$('raceSelect').value);if(!t)return;
 const wrap=document.createElement('div');wrap.style.marginTop='10px';
 const sel=document.createElement('select');sel.className='field';[['popular','人気順'],['high','高オッズ順'],['boat','艇番順']].forEach(([v,label])=>{let o=document.createElement('option');o.value=v;o.textContent=label;sel.append(o)});
 const list=document.createElement('div');list.style.cssText='max-height:420px;overflow:auto;margin-top:8px';
 const draw=()=>{const rows=trifectaRows().map(p=>({p,o:oddsValue(t,p)}));if(sel.value==='popular')rows.sort((a,b)=>(a.o??Infinity)-(b.o??Infinity));if(sel.value==='high')rows.sort((a,b)=>(b.o??-1)-(a.o??-1));list.innerHTML=rows.map(x=>'<div class="ticket"><b>'+x.p+'</b><div style="text-align:right"><b>'+(x.o===null?'—':x.o.toFixed(1)+'倍')+'</b><div class="tiny muted">100円 → '+(x.o===null?'—':yen(Math.round(x.o*100)))+'</div></div></div>').join('');};
 sel.addEventListener('change',draw);wrap.append(sel,list);host.append(wrap);draw();
}
function renderTicketOdds(){
 const host=$('ticketResult');if(!host)return;
 const t=trifectaOdds($('aiVenue').value,$('aiRace').value);
 host.querySelectorAll('[data-ticket-odds]').forEach(el=>{const o=oddsValue(t,el.dataset.ticketOdds);el.textContent=o===null?'オッズ未取得':o.toFixed(1)+'倍 · 100円→'+yen(Math.round(o*100));});
}

function renderRace(){
 const r=selectedRace("venueSelect","raceSelect");if(!r){$("raceDetail").textContent="レースデータがありません。";return;}
 const racers=r.racers||{},preview=r.preview||{},pr=preview.racers||{};
 let html=`<div class="eyebrow">${STADIUMS[Number(r.stadium_number)]||"BOAT RACE"} / ${r.race_number}R</div><h3 style="margin:6px 0">${r.title||"出走表"}</h3><div class="tiny muted">締切 ${r.closed_at||"未取得"} · ${r.distance||1800}m</div>`;
 for(let n=1;n<=6;n++){const x=racers[n]||{},p=pr[n]||{};html+=`<div class="boatrow"><div>${lane(n)}<b>${x.name||"選手情報なし"}</b><div class="tiny muted" style="margin:4px 0 0 37px">${x.number||""} · ${x.rank_number_source||""}</div></div><div style="text-align:right"><b>${x.national_win_rate??"-"}</b><div class="tiny muted">全国勝率</div></div></div><div class="tiny muted" style="padding:4px 0 7px 37px">当地 ${x.local_win_rate??"-"} · M2連率 ${x.motor_top_2_percent??"-"}% · 平均ST ${x.average_start_timing??"-"} · 展示 ${p.exhibition_time??"-"}</div>`;}
 const w=preview.wind_speed,wh=preview.wave_height;html+=`<div class="notice">直前情報：風速 ${w??"-"}m · 波高 ${wh??"-"}cm · 展示タイム・進入は取得できた項目のみ表示します。</div>`;
 $("raceDetail").innerHTML=html;oddsHeader("race");
}
function metric(x,key){const v=x?.[key];if(v===null||v===undefined||v==='')return null;const n=Number(v);return Number.isFinite(n)?n:null;}
function scoreRace(r){
 const racers=r?.racers||{},preview=r?.preview||{},pr=preview.racers||{};
 const weights={national_win_rate:.24,local_win_rate:.18,motor_top_2_percent:.20,average_start_timing:.14,exhibition_time:.14,local_top_3_percent:.10};
 const laneBase=[.17,.09,.04,0,-.04,-.08];
 const rows=[];
 for(let n=1;n<=6;n++){
  const x=racers[n]||{},p=pr[n]||{};
  const fields=[
   [metric(x,'national_win_rate'),.24,v=>Math.max(0,Math.min(1,v/9))],
   [metric(x,'local_win_rate'),.18,v=>Math.max(0,Math.min(1,v/9))],
   [metric(x,'motor_top_2_percent'),.20,v=>Math.max(0,Math.min(1,v/70))],
   [metric(x,'average_start_timing'),.14,v=>Math.max(0,Math.min(1,(.30-v)/.25))],
   [metric(p,'exhibition_time'),.14,v=>Math.max(0,Math.min(1,(7.4-v)/1.0))],
   [metric(x,'local_top_3_percent'),.10,v=>Math.max(0,Math.min(1,v/85))]
  ];
  const valid=fields.filter(([v])=>v!==null&&v>0);
  const total=valid.reduce((sum,[,w])=>sum+w,0);
  const base=total?valid.reduce((sum,[v,w,f])=>sum+w*f(v),0)/total:.5;
  const score=base+laneBase[n-1];
  rows.push({n,name:x.name||'選手情報なし',score,parts:valid.length,coverage:Math.round(total*100),stats:x});
 }
 return rows.sort((a,b)=>b.score-a.score);
}
function v13Combinations(r,venue,race){
 const ranked=scoreRace(r),t=trifectaOdds(venue,race);
 const entries=permutations3(ranked).map(([a,b,c])=>{
  const raw=Math.exp(3.5*(a.score*.53+b.score*.30+c.score*.17)+(.16*(a.n===1)));
  return {pick:a.n+'-'+b.n+'-'+c.n,raw,boats:[a.n,b.n,c.n]};
 });
 const sum=entries.reduce((n,x)=>n+x.raw,0);
 return entries.map(x=>{
  const probability=x.raw/sum,odds=oddsValue(t,x.pick);
  return {...x,probability,odds,ev:odds?probability*odds:null};
 });
}
function renderAnalysis(){oddsHeader("ai");
 const r=selectedRace("aiVenue","aiRace");if(!r){$("analysisResult").textContent="対象レースがありません。";return;}
 const scores=scoreRace(r),max=scores[0]?.score||1;
 $("analysisResult").innerHTML=`<div class="eyebrow">V13 REFERENCE SCORE · NOT WIN PROBABILITY</div>`+scores.map((x,i)=>`<div class="boatrow"><div>${lane(x.n)}<b>${x.name}</b><div class="tiny muted">${x.parts}項目で評価</div></div><div style="width:43%;text-align:right"><b class="gold">${x.score.toFixed(2)}</b><div style="height:5px;background:#283547;border-radius:8px;margin-top:5px"><div style="height:5px;width:${Math.max(2,x.score/max*100)}%;background:linear-gradient(90deg,#a98548,#e2c88f);border-radius:8px"></div></div></div></div>`).join("")+`<div class="notice">スコアは出走表・取得できた直前情報を単純加重した参考値です。オッズ、展開、気象の変化、欠損値を十分に補正していません。的中確率や利益を保証するものではありません。</div>`;
}
function exhibitionPhase(r){
 const p=r?.preview?.racers||{};
 const count=[1,2,3,4,5,6].filter(n=>metric(p[n],'exhibition_time')!==null).length;
 const cutoff=selectedRaceCutoffMs(r);
 const raceDate=r?.date;
 const today=jstDay();
 // A prediction created after closing cannot be used as pre-race evidence.
 // Unknown cutoff is also kept separate rather than assumed pre-race.
 const phase=raceDate&&raceDate!==today?'post':cutoff===null?'unknown':Date.now()>=cutoff?'post':count===6?'after':count===0?'before':'partial';
 return {phase,count};
}
function phaseName(p){return p==='after'?'展示後':p==='before'?'展示前':p==='partial'?'展示一部取得':p==='post'?'締切後（検証対象外）':p==='unknown'?'締切不明（要確認）':'未分類';}
let generatedTickets=[];
function permutations3(items){const out=[];for(const a of items)for(const b of items)if(b.n!==a.n)for(const c of items)if(c.n!==a.n&&c.n!==b.n)out.push([a,b,c]);return out;}
function generateTickets(){
 const r=selectedRace('aiVenue','aiRace');
 if(!r){$('ticketResult').innerHTML='<div class="notice">対象レースのデータがありません。</div>';return;}
 const phaseInfo=exhibitionPhase(r);
 const ranked=scoreRace(r);
 if(ranked.length!==6||ranked.every(x=>x.parts===0)){$('ticketResult').innerHTML='<div class="notice">選手データが不足しているため、買い目を作成できません。</div>';return;}
 const venueId=$('aiVenue').value,raceId=$('aiRace').value;
 const combos=v13Combinations(r,venueId,raceId),hasOdds=combos.some(x=>x.odds!==null);
 // 期待値を過信しないよう、確率順位を主体にしてオッズ情報は控えめに反映。
 const rankedCombos=combos.map(x=>{
  const appeal=hasOdds&&x.ev!==null?Math.max(-1,Math.min(1,Math.log(Math.max(.01,x.ev)))):0;
  return {...x,priority:Math.log(x.probability)+.4*appeal};
 }).sort((a,b)=>b.priority-a.priority);
 const count=Math.max(1,Math.min(120,Number($('ticketCount').value)||10)),unit=Number($('ticketUnit').value);
 generatedTickets=rankedCombos.slice(0,count).map((x,i)=>({...x,rank:i+1,category:i===0?'本命':i<4?'対抗':'押さえ・穴',stake:unit}));
 const comparisonTen=rankedCombos.slice(0,10);
 const total=unit*generatedTickets.length,venueName=STADIUMS[Number(venueId)]||'競艇場';
 $('ticketResult').innerHTML='<div class="row" style="margin:12px 0"><b>'+venueName+' '+raceId+'R · v13参考予想</b><span class="badge">'+count+'点 / '+yen(total)+'</span></div>'+
 generatedTickets.map(x=>'<div class="ticket"><div><span class="ticket-rank">'+x.category+' · '+x.rank+'番目</span><b>'+x.pick+'</b><div class="tiny muted">モデル内の相対比率 '+(x.probability*100).toFixed(2)+'%（未検証）</div><div class="tiny muted" data-ticket-odds="'+x.pick+'">オッズ未取得</div>'+(x.ev!==null?'<div class="tiny muted">参考期待倍率 '+x.ev.toFixed(2)+'（未検証）</div>':'')+'</div><span class="muted">'+yen(x.stake)+'</span></div>').join('')+
 '<div class="notice">v13試験版：能力・当地・モーター・ST・展示・枠を組み合わせています。相対比率は過去データで校正した的中確率ではありません。'+(hasOdds?'取得できた非公式オッズを控えめに反映しています。':'オッズ未取得のため配当妙味は評価していません。')+' 利益や的中は保証しません。</div><button id="saveAutoTickets" class="btn" style="margin-top:12px">この'+count+'点を予想記録に保存</button><div id="autoSaveMessage" class="status"></div>';
 // Comparison is display-only; only the selected main picks are saved.
 const compare=document.createElement('details');compare.style.cssText='margin-top:14px;border:1px solid var(--line);border-radius:12px;padding:12px';
 const summary=document.createElement('summary');summary.style.cssText='cursor:pointer;font-weight:700;color:#e7bd68';summary.textContent='比較用：10点予想を見る（保存対象外）';
 compare.append(summary);
 const caption=document.createElement('div');caption.className='tiny muted';caption.style.margin='10px 0';caption.textContent='同じv13順位で上位10点を表示。100円ずつなら1,000円／レース。保存ボタンはメインの'+count+'点だけを保存します。';
 compare.append(caption);
 comparisonTen.forEach((x,i)=>{const row=document.createElement('div');row.className='row';row.style.cssText='padding:7px 0;border-bottom:1px solid var(--line);font-size:13px';const name=document.createElement('b');name.textContent=(i+1)+'位 '+x.pick+(i<count?' · メイン':' · 比較のみ');const amount=document.createElement('span');amount.className='tiny muted';amount.textContent=yen(unit);row.append(name,amount);compare.append(row);});
 $('ticketResult').append(compare);
 const phaseNotice=document.createElement('div');phaseNotice.className='notice';phaseNotice.style.marginTop='12px';
 phaseNotice.textContent='予想作成時の展示情報：'+phaseName(phaseInfo.phase)+'（展示タイム '+phaseInfo.count+'/6艇）。この状態を保存時に記録します。';
 $('ticketResult').append(phaseNotice);
 renderTicketOdds();
 $('saveAutoTickets').addEventListener('click',()=>{
  const stamp=new Date().toISOString();
  generatedTickets.forEach(x=>records.push({type:'auto',venue:venueId,venueName,race:raceId,kind:'3連単・v13参考案',pick:x.pick,stake:x.stake,createdAt:stamp,raceDate:r.date||jstDay(),predictionPhase:phaseInfo.phase,exhibitionCount:phaseInfo.count,hit:false,payout:0}));
  localStorage.setItem('bn_records',JSON.stringify(records));renderStats();$('autoSaveMessage').textContent=generatedTickets.length+'点を記録に保存しました。';
 });
}
let manualMode='single';
const manualGroups=[new Set(),new Set(),new Set()];
function manualTickets(){
 if(manualMode==='single')return selected.length===3?[selected.join('-')]:[];
 const sets=manualMode==='box'?[manualGroups[0],manualGroups[0],manualGroups[0]]:manualGroups;
 const out=[];
 for(const a of sets[0])for(const b of sets[1])for(const c of sets[2])if(a!==b&&a!==c&&b!==c)out.push(a+'-'+b+'-'+c);
 return out.sort((a,b)=>a.localeCompare(b));
}
function manualPreview(){
 const picks=manualTickets(),stake=Number($('stake').value)||0;
 const preview=$('manualPreview');if(!preview)return;
 preview.textContent=picks.length+'点 ／ 合計 '+yen(picks.length*stake)+(picks.length?'\n'+picks.join(' / '):'\n艇を選択してね。');
 preview.style.whiteSpace='pre-wrap';
}
function manualModeSet(mode){
 manualMode=mode;
 $('singlePickArea').style.display=mode==='single'?'':'none';
 $('multiPickArea').style.display=mode==='single'?'none':'';
 for(const [name,id] of [['single','pickSingleMode'],['formation','pickFormationMode'],['box','pickBoxMode']]){
  const b=$(id);b.setAttribute('aria-pressed',String(name===mode));b.style.borderColor=name===mode?'#cda966':'';
 }
 paintManualGroups();manualPreview();
}
function paintManualGroups(){
 const host=$('multiPickRows');host.replaceChildren();
 const count=manualMode==='box'?1:3;
 for(let i=0;i<count;i++){
  const wrap=document.createElement('div');wrap.style.marginBottom='14px';
  const label=document.createElement('b');label.textContent=manualMode==='box'?'BOXに入れる艇（3艇以上）':(i+1)+'着候補';wrap.append(label);
  const grid=document.createElement('div');grid.style.cssText='display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:6px;margin-top:8px';
  for(let n=1;n<=6;n++){
   const btn=document.createElement('button');btn.type='button';btn.className='ghost';btn.textContent=n;
   const active=manualGroups[i].has(n);btn.setAttribute('aria-pressed',String(active));
   btn.style.cssText='padding:12px 0;min-width:0;'+(active?'border-color:#cda966;background:rgba(205,169,102,.2);':'');
   btn.addEventListener('click',()=>{if(manualGroups[i].has(n))manualGroups[i].delete(n);else manualGroups[i].add(n);paintManualGroups();manualPreview();});
   grid.append(btn);
  }
  wrap.append(grid);host.append(wrap);
 }
}
$('pickSingleMode')?.addEventListener('click',()=>manualModeSet('single'));
$('pickFormationMode')?.addEventListener('click',()=>manualModeSet('formation'));
$('pickBoxMode')?.addEventListener('click',()=>manualModeSet('box'));
$('stake')?.addEventListener('input',manualPreview);
function buildBoatChoices(){for(let n=1;n<=6;n++){const b=document.createElement("button");b.className="pick";b.dataset.boat=n;b.innerHTML=lane(n);b.addEventListener("click",()=>{if(selected.includes(n))selected=selected.filter(x=>x!==n);else if(selected.length<3)selected.push(n);else selected=[n];paintChoices();});$("boatChoices").append(b);}}
function paintChoices(){manualPreview();document.querySelectorAll("[data-boat]").forEach(b=>b.classList.toggle("selected",selected.includes(Number(b.dataset.boat))));$("selectedText").textContent=selected.length?selected.join(" → ")+" ("+selected.length+"/3)":"1着・2着・3着の順に3艇選択してください。";}
function saveRecord(record){records.push({...record,createdAt:new Date().toISOString(),hit:false,payout:0});localStorage.setItem("bn_records",JSON.stringify(records));renderStats();page("records");}
// v11: 日付をJSTで固定し、別日の同一場・同一Rを混同しない。
function recordJstDate(x){
 if(x.raceDate&&/^\d{4}-\d{2}-\d{2}$/.test(x.raceDate))return x.raceDate;
 if(!x.createdAt)return null;
 const d=new Date(x.createdAt);
 return Number.isNaN(d.getTime())?null:new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Tokyo',year:'numeric',month:'2-digit',day:'2-digit'}).format(d);
}
async function getOfficialLikeResult(date,venue,race){
 const compact=date.replace(/-/g,'');
 const url=`https://boatraceopenapi.github.io/api/v1/${compact.slice(0,4)}/${compact}.json`;
 const res=await fetch(url,{cache:'no-store'});
 if(!res.ok)throw new Error('公開データ HTTP '+res.status);
 const json=await res.json();
 const r=json?.programs?.stadiums?.[String(venue)]?.races?.[String(race)];
 if(!r||r.date!==date)return null;
 const payouts=r.result?.payouts?.trifecta;
 if(!Array.isArray(payouts)||!payouts.length)return null;
 const valid=payouts.map(p=>({combination:String(p.combination||''),amount:Number(p.amount)}))
  .filter(p=>/^[1-6]-[1-6]-[1-6]$/.test(p.combination)&&new Set(p.combination.split('-')).size===3&&Number.isInteger(p.amount)&&p.amount>0);
 if(valid.length!==payouts.length)return null;
 return valid;
}
async function autoSettleRace(items,venue,race,name){
 const dates=[...new Set(items.map(o=>recordJstDate(o.record)))];
 if(dates.length!==1||!dates[0]){alert('開催日を特定できません。手動で一括入力してください。');return;}
 const date=dates[0];
 try{
  const payouts=await getOfficialLikeResult(date,venue,race);
  if(!payouts){alert(`${name} ${race}R（${date}）の確定払戻が未公開、または取得できません。手動入力を使ってください。`);return;}
  const detail=payouts.map(p=>`${p.combination}：${yen(p.amount)}`).join(' / ');
  if(!confirm(`${name} ${race}R（${date}）\n公開データの3連単：${detail}\n\n${items.length}件の予想に結果を反映しますか？\n※非公式データです。公式結果も確認してください。`))return;
  items.forEach(({record:x})=>{
   const hit=payouts.find(p=>p.combination===x.pick);
   x.actualResult=payouts.map(p=>p.combination).join(' / ');
   x.hit=!!hit;x.payout=hit?Math.round(hit.amount*Number(x.stake||0)/100):0;
   x.resultEntered=true;x.resultSource='unofficial-api';
  });
  localStorage.setItem('bn_records',JSON.stringify(records));renderStats();
  alert(`${name} ${race}R の${items.length}件を反映しました。`);
 }catch(e){alert('自動取得に失敗しました。通信を確認するか手動入力してください。 '+e.message);}
}
async function settleAllPending(){
 const button=$('settleAllPending'),status=$('settleAllStatus');
 const pending=records.filter(x=>x.resultEntered!==true);
 if(!pending.length){status.textContent='未入力の予想はありません。';return;}
 const groups=new Map();
 for(const x of pending){
  const date=recordJstDate(x),venue=String(x.venue??''),race=String(x.race??'');
  if(!date||!/^\d{4}-\d{2}-\d{2}$/.test(date)||!venue||!race)continue;
  const key=date+'|'+venue+'|'+race;
  if(!groups.has(key))groups.set(key,{date,venue,race,items:[]});
  groups.get(key).items.push(x);
 }
 if(!groups.size){status.textContent='日付・場・レース番号が確認できる未入力データがありません。';return;}
 if(!confirm(groups.size+'レース（'+pending.length+'件の未入力予想）を照合します。確定結果が取得できた分だけ反映しますか？'))return;
 button.disabled=true;
 const dateCache=new Map();let done=0,hit=0,failed=0,unavailable=0;
 try{
  for(const group of groups.values()){
   status.textContent='照合中 '+(done+failed+unavailable+1)+' / '+groups.size+'レース…';
   try{
    let daily=dateCache.get(group.date);
    if(!daily){
     const compact=group.date.replace(/-/g,''),url='https://boatraceopenapi.github.io/api/v1/'+compact.slice(0,4)+'/'+compact+'.json';
     const res=await fetch(url,{cache:'no-store'});if(!res.ok)throw new Error('HTTP '+res.status);
     daily=await res.json();dateCache.set(group.date,daily);
    }
    const rr=daily?.programs?.stadiums?.[group.venue]?.races?.[group.race];
    const payouts=rr?.date===group.date?rr?.result?.payouts?.trifecta:null;
    if(!Array.isArray(payouts)||!payouts.length){unavailable++;continue;}
    const valid=payouts.map(p=>({combination:String(p.combination||''),amount:Number(p.amount)})).filter(p=>/^[1-6]-[1-6]-[1-6]$/.test(p.combination)&&new Set(p.combination.split('-')).size===3&&Number.isInteger(p.amount)&&p.amount>0);
    if(valid.length!==payouts.length){unavailable++;continue;}
    for(const x of group.items){
     const match=valid.find(p=>p.combination===x.pick);
     x.actualResult=valid.map(p=>p.combination).join(' / ');
     x.hit=!!match;x.payout=match?Math.round(match.amount*Number(x.stake||0)/100):0;
     x.resultEntered=true;x.resultSource='unofficial-api';
     hit+=Number(!!match);
    }
    done++;
    localStorage.setItem('bn_records',JSON.stringify(records));
   }catch(e){failed++;}
  }
  renderStats();
  $('settleAllStatus').textContent='照合完了：'+done+'レース反映・'+hit+'点的中 / 結果未公開 '+unavailable+'レース / 通信エラー '+failed+'レース。既存の結果は変更していません。';
 }finally{button.disabled=false;}
}
/* v14 read-only venue performance: calculated only from saved prediction records. */
let recordDateFilter='today';
let recordSourceFilter='all';
function jstDay(offset=0){
 const day=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Tokyo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
 const d=new Date(day+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+offset);
 return d.toISOString().slice(0,10);
}
// Read-only comparison: remote GitHub snapshot vs manual local records.
function versusPick(x){return String(x||'').trim();}
function versusDateRecords(date,venue,race){
 const selected=records.filter(x=>x.type==='manual'&&recordJstDate(x)===date&&Number(x.venue)===Number(venue)&&Number(x.race)===Number(race)&&/^[1-6]-[1-6]-[1-6]$/.test(versusPick(x.pick)));
 // Earliest unique manual selections; avoid counting repeat saves as extra tickets.
 selected.sort((a,b)=>String(a.createdAt||'').localeCompare(String(b.createdAt||'')));
 const seen=new Set(),out=[];
 for(const x of selected){if(seen.has(x.pick))continue;seen.add(x.pick);out.push(x.pick);if(out.length===5)break;}
 return out;
}
function versusMoney(n){return yen(n);}
async function renderVersus(){
 const date=$('versusDate')?.value,status=$('versusStatus'),summary=$('versusSummary'),host=$('versusRaces');
 if(!date||!/^\d{4}-\d{2}-\d{2}$/.test(date)){status.textContent='開催日を選んでね。';return;}
 status.textContent='GitHubの自動予想データを取得中…';summary.replaceChildren();host.replaceChildren();
 let doc;
 try{
  const res=await fetch('./data/auto/'+date+'.json?ts='+Date.now(),{cache:'no-store'});
  if(!res.ok)throw Error(res.status===404?'この日の自動予想ファイルはまだありません':'HTTP '+res.status);
  doc=await res.json();if(!Array.isArray(doc.races))throw Error('予想データ形式が不正です');
 }catch(e){status.textContent='取得できませんでした：'+e.message;host.textContent='日付を変えるか、GitHub側の保存状況を確認してね。';return;}
 const comparable=[],pending=doc.races.filter(x=>!x.result).length;
 let manualRaces=0;
 for(const r of doc.races){
  const mine=versusDateRecords(date,r.venue,r.race);
  if(!mine.length)continue;
  manualRaces++;
  if(!r.result||!Array.isArray(r.result.winningCombinations))continue;
  const winning=new Map(r.result.winningCombinations.map(p=>[p.combination,Number(p.amount)]));
  const ai=(r.picks||[]).slice(0,5).map(p=>versusPick(p.pick));
  const calc=picks=>({hits:picks.filter(p=>winning.has(p)).length,payout:picks.reduce((n,p)=>n+(winning.get(p)||0),0),stake:picks.length*100});
  comparable.push({r,mine,ai,m:calc(mine),a:calc(ai)});
 }
 const total=(key,field)=>comparable.reduce((n,x)=>n+x[key][field],0);
 const won=key=>comparable.filter(x=>x[key].hits>0).length;
 const matches=comparable.length,aiWins=won('a'),meWins=won('m'),aiStake=total('a','stake'),meStake=total('m','stake');
 const head=document.createElement('div');head.className='status';head.textContent='保存済み '+doc.races.length+'R ／ 結果待ち '+pending+'R ／ 手動予想がある '+manualRaces+'R ／ 比較成立 '+matches+'R';
 status.textContent=date+' の比較データを読み込みました。';
 summary.append(head);
 const table=document.createElement('div');table.style.cssText='overflow-x:auto;margin-top:12px';
 const t=document.createElement('table');t.style.cssText='width:100%;border-collapse:collapse;font-size:12px;text-align:right';
 const rows=[['項目','🤖 自動AI','👤 自分'],['的中レース',aiWins+' / '+matches,meWins+' / '+matches],['5点以内的中率',matches?(100*aiWins/matches).toFixed(1)+'%':'—',matches?(100*meWins/matches).toFixed(1)+'%':'—'],['仮想回収率',aiStake?(100*total('a','payout')/aiStake).toFixed(1)+'%':'—',meStake?(100*total('m','payout')/meStake).toFixed(1)+'%':'—'],['仮想収支',versusMoney(total('a','payout')-aiStake),versusMoney(total('m','payout')-meStake)]];
 rows.forEach((cells,i)=>{const tr=document.createElement('tr');cells.forEach((value,j)=>{const td=document.createElement(i?'td':'th');td.textContent=value;td.style.cssText='padding:10px 6px;border-bottom:1px solid var(--line);white-space:nowrap;'+(!j?'text-align:left':'');tr.append(td);});t.append(tr);});table.append(t);summary.append(table);
 if(!matches){host.textContent='まだ比較できる確定済みレースがありません。手動で保存した予想と、自動AIの結果確定を待ってね。';return;}
 comparable.sort((a,b)=>Number(a.r.venue)-Number(b.r.venue)||Number(a.r.race)-Number(b.r.race));
 comparable.forEach(x=>{
  const box=document.createElement('div');box.className='race-card';
  const title=document.createElement('b');title.textContent=(STADIUMS[x.r.venue]||'場'+x.r.venue)+' '+x.r.race+'R　'+(x.a.hits&&x.m.hits?'両方的中 🎯':x.a.hits?'AI的中 🤖':x.m.hits?'自分的中 🎯':'両方不的中');
  const details=document.createElement('div');details.className='status';details.style.marginTop='7px';
  details.textContent='AI：'+x.ai.join(' / ')+'　払戻 '+versusMoney(x.a.payout)+'\n自分：'+x.mine.join(' / ')+'　払戻 '+versusMoney(x.m.payout);
  details.style.whiteSpace='pre-line';box.append(title,details);host.append(box);
 });
}
document.getElementById('versusRefresh')?.addEventListener('click',renderVersus);
if(document.getElementById('versusDate'))document.getElementById('versusDate').value=jstDay();
function visibleRecords(){
 const day=recordDateFilter==='today'?jstDay():jstDay(-1);
 return records.filter(x=>(recordDateFilter==='all'||recordJstDate(x)===day)&&(recordSourceFilter==='all'||(recordSourceFilter==='manual'?x.type==='manual':x.type==='auto')));
}
function renderVenuePerformance(){
 const host=$('venuePerformance');if(!host)return;
 host.replaceChildren();
 const groups=new Map();
 visibleRecords().forEach(x=>{
  const id=Number(x.venue),name=STADIUMS[id]||x.venueName||'競艇場不明';
  const key=Number.isInteger(id)&&id>=1&&id<=24?String(id):'name:'+name;
  if(!groups.has(key))groups.set(key,{id,name,total:0,settled:0,hits:0,stake:0,payout:0});
  const g=groups.get(key);g.total++;
  if(x.resultEntered===true){
   g.settled++;g.stake+=Number(x.stake)||0;g.payout+=Number(x.payout)||0;
   if(x.hit===true)g.hits++;
  }
 });
 if(!groups.size){host.textContent='記録がまだありません。';return;}
 const table=document.createElement('table');table.style.cssText='width:100%;border-collapse:collapse;font-size:12px;text-align:right';
 const head=document.createElement('thead'),tr=document.createElement('tr');
 ['競艇場','確定/全件','的中率','回収率','仮想収支'].forEach((label,i)=>{const th=document.createElement('th');th.textContent=label;th.style.cssText='padding:9px 5px;border-bottom:1px solid var(--line);white-space:nowrap;'+(i===0?'text-align:left':'');tr.append(th);});head.append(tr);table.append(head);
 const body=document.createElement('tbody');
 [...groups.values()].sort((a,b)=>a.id-b.id||a.name.localeCompare(b.name,'ja')).forEach(g=>{
  const row=document.createElement('tr');
  const cells=[g.name,g.settled+'/'+g.total,g.settled?(100*g.hits/g.settled).toFixed(1)+'%':'—',g.stake?(100*g.payout/g.stake).toFixed(1)+'%':'—',g.stake?(g.payout-g.stake).toLocaleString('ja-JP')+'円':'—'];
  cells.forEach((value,i)=>{const td=document.createElement('td');td.textContent=value;td.style.cssText='padding:10px 5px;border-bottom:1px solid var(--line);white-space:nowrap;'+(i===0?'text-align:left;font-weight:700':'');row.append(td);});
  body.append(row);
 });table.append(body);
 const scroll=document.createElement('div');scroll.style.cssText='overflow-x:auto';scroll.append(table);host.append(scroll);
}
// Read-only, local-record-only dashboard. Never modifies bn_records.
function insightsStats(items){
 const done=items.filter(x=>x.resultEntered===true);
 const stake=done.reduce((n,x)=>n+(Number(x.stake)||0),0);
 const payout=done.reduce((n,x)=>n+(Number(x.payout)||0),0);
 const hits=done.filter(x=>x.hit===true).length;
 return {all:items.length,count:done.length,hits,stake,payout,profit:payout-stake,hitRate:done.length?100*hits/done.length:null,returnRate:stake?100*payout/stake:null};
}
function insightsTable(host,columns,rows){
 host.replaceChildren();
 if(!rows.length){host.textContent='この条件で集計できる確定済みデータがありません。';return;}
 const scroller=document.createElement('div');scroller.style.overflowX='auto';
 const table=document.createElement('table');table.style.cssText='width:100%;border-collapse:collapse;font-size:12px;white-space:nowrap';
 const tr=document.createElement('tr');
 columns.forEach((label,i)=>{const th=document.createElement('th');th.textContent=label;th.style.cssText='padding:9px 5px;text-align:'+(i?'right':'left')+';border-bottom:1px solid var(--line)';tr.append(th);});table.append(tr);
 rows.forEach(cells=>{const row=document.createElement('tr');cells.forEach((v,i)=>{const td=document.createElement('td');td.textContent=String(v);td.style.cssText='padding:10px 5px;text-align:'+(i?'right':'left')+';border-bottom:1px solid var(--line)';row.append(td);});table.append(row);});
 scroller.append(table);host.append(scroller);
}
async function refreshHistorical(){
 const state=$('histState');if(!state)return;
 state.textContent='過去データの学習結果を取得中…';
 try{
  const res=await fetch('./data/models/historical-status.json?ts='+Date.now(),{cache:'no-store',signal:AbortSignal.timeout(12000)});
  if(!res.ok)throw Error('HTTP '+res.status);
  const d=await res.json();
  $('histDays').textContent=typeof d.archivedDays==='number'?d.archivedDays+' / 365':'—';
  $('histRaces').textContent=typeof d.raceCount==='number'?d.raceCount.toLocaleString('ja-JP'):'—';
  const labels={collecting_data:'📥 収集・学習準備中',evaluated_not_deployed:'🧪 学習・評価済み（本番未採用）'};
  state.textContent=(labels[d.state]||'状態：'+String(d.state||'不明'))+' ／ 最終更新：'+(d.updatedAt?new Date(d.updatedAt).toLocaleString('ja-JP',{timeZone:'Asia/Tokyo'}):'不明');
  const pct=n=>typeof n==='number'?(100*n).toFixed(1)+'%':'—';
  $('histMetrics').textContent=d.state==='evaluated_not_deployed'?
   '学習 '+(d.trainingRaces??'—')+'レース ／ 検証 '+(d.testRaces??'—')+'レース ／ LightGBM 1着的中率 '+pct(d.top1Accuracy)+' ／ 1号艇基準 '+pct(d.lane1BaselineAccuracy)+' ／ 6艇対数損失 '+(d.sixWayLogLoss??'—')+'。選手情報なしの競艇場・艇番モデルであり、v13との直接比較ではありません。':
   '現在の取得分を蓄積中。学習条件は30日以上・1,000レース以上。';
 }catch(e){state.textContent='取得できませんでした。通信状態を確認して更新してね。';$('histMetrics').textContent='';}
}
$('histRefresh')?.addEventListener('click',refreshHistorical);
refreshHistorical();
async function refreshEvolution(){
 const state=$('evoState');if(!state)return;
 state.textContent='GitHubの学習結果を取得中…';
 try{
  const res=await fetch('./data/models/lightgbm-status.json?ts='+Date.now(),{cache:'no-store',signal:AbortSignal.timeout(12000)});
  if(!res.ok)throw Error('HTTP '+res.status);
  const d=await res.json();
  $('evoRaces').textContent=Number.isFinite(Number(d.settledFeatureRaces))?String(d.settledFeatureRaces):'—';
  $('evoDays').textContent=Number.isFinite(Number(d.distinctDates))?String(d.distinctDates):'—';
  const labels={collecting_data:'📥 データ蓄積中',evaluated_not_deployed:'🧪 学習・評価完了（実験モデル）'};
  state.textContent=(labels[d.state]||'状況：'+String(d.state||'不明'))+' ／ 最終更新：'+(d.updatedAt?new Date(d.updatedAt).toLocaleString('ja-JP',{timeZone:'Asia/Tokyo'}):'不明');
  const m=$('evoMetrics');
  if(d.state==='evaluated_not_deployed'){
   const pct=n=>typeof n==='number'?(n*100).toFixed(1)+'%':'—';
   m.textContent='学習 '+(d.trainingRaces??'—')+'レース ／ 検証 '+(d.testRaces??'—')+'レース ／ LightGBM 1着的中率 '+pct(d.top1Accuracy)+' ／ v13 1着的中率 '+pct(d.v13Top1Accuracy)+' ／ 6艇対数損失 '+(d.sixWayLogLoss??'—')+'（単純な艇番基準 '+(d.simpleLaneBaselineLogLoss??'—')+'）。本番予想には未採用。';
  }else m.textContent='必要条件：300レース・10日分。現在 '+(d.settledFeatureRaces??0)+'レース・'+(d.distinctDates??0)+'日分。';
 }catch(e){state.textContent='学習状況を取得できませんでした。通信状態を確認して更新してね。';$('evoMetrics').textContent='';}
}
$('evoRefresh')?.addEventListener('click',refreshEvolution);
refreshEvolution();
function renderAiRoiChart(items){
 const host=$('insightsRoiChart');if(!host)return;
 host.replaceChildren();
 const daily=new Map();
 items.filter(x=>x.type==='auto'&&x.resultEntered===true).forEach(x=>{
  const date=recordJstDate(x),stake=Number(x.stake)||0,payout=Number(x.payout)||0;
  if(!date||stake<=0)return;
  const v=daily.get(date)||{stake:0,payout:0};v.stake+=stake;v.payout+=payout;daily.set(date,v);
 });
 const dates=[...daily.keys()].sort();
 if(!dates.length){host.textContent='この期間に確定済みのAI予想がありません。';return;}
 let stake=0,payout=0;
 const points=dates.map(date=>{const v=daily.get(date);stake+=v.stake;payout+=v.payout;return {date,roi:100*payout/stake};});
 const W=350,H=205,left=42,right=12,top=18,bottom=39;
 const values=points.map(p=>p.roi).concat([100]);
 const lo=Math.max(0,Math.floor((Math.min(...values)-10)/20)*20),hi=Math.ceil((Math.max(...values)+10)/20)*20;
 const x=i=>left+(W-left-right)*(points.length===1?.5:i/(points.length-1));
 const y=v=>top+(H-top-bottom)*(hi-v)/(hi-lo||1);
 const ns='http://www.w3.org/2000/svg';
 const svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 '+W+' '+H);svg.setAttribute('role','img');
 svg.setAttribute('aria-label','AI予想の累積回収率。'+points.length+'日分。最終 '+points.at(-1).roi.toFixed(1)+'%。');
 svg.style.cssText='display:block;width:100%;max-width:700px;height:auto';
 const add=(tag,attrs,content)=>{const el=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>el.setAttribute(k,String(v)));if(content!==undefined)el.textContent=content;svg.append(el);return el;};
 for(const value of [lo,100,hi]){
  add('line',{x1:left,y1:y(value),x2:W-right,y2:y(value),stroke:value===100?'#d4b06c':'#344457','stroke-width':value===100?1.6:1,'stroke-dasharray':value===100?'5 4':'2 5'});
  add('text',{x:4,y:y(value)+4,fill:'#9ba8b8','font-size':11},value+'%');
 }
 const coords=points.map((p,i)=>x(i)+','+y(p.roi)).join(' ');
 add('polyline',{points:coords,fill:'none',stroke:'#7ac7a0','stroke-width':2.8,'stroke-linecap':'round','stroke-linejoin':'round'});
 points.forEach((p,i)=>{if(points.length<=14||i===points.length-1)add('circle',{cx:x(i),cy:y(p.roi),r:3,fill:'#7ac7a0'});});
 add('text',{x:left,y:H-13,fill:'#9ba8b8','font-size':11},dates[0].slice(5));
 add('text',{x:W-right,y:H-13,fill:'#9ba8b8','font-size':11,'text-anchor':'end'},dates.at(-1).slice(5));
 host.append(svg);
 const note=document.createElement('div');note.className='status';note.textContent='累積回収率 '+points.at(-1).roi.toFixed(1)+'% ／ '+points.length+'日分 ／ 確定済みAI買い目のみ（仮想購入）。点数が多い日ほど集計への影響が大きくなります。';
 host.append(note);
}
function renderInsights(){
 const status=$('insightsStatus');if(!status)return;
 const period=$('insightsPeriod').value,source=$('insightsSource').value;
 const today=jstDay(),start=period==='all'?null:jstDay(-(Number(period)-1));
 const subset=records.filter(x=>{
  const day=recordJstDate(x);
  return day&&day<=today&&(!start||day>=start)&&(source==='all'||x.type===source);
 });
 const total=insightsStats(subset);
 $('insightsCount').textContent=total.count+' / '+total.all;
 $('insightsHit').textContent=total.hitRate===null?'—':total.hits+'件 · '+total.hitRate.toFixed(1)+'%';
 $('insightsReturn').textContent=total.returnRate===null?'—':total.returnRate.toFixed(1)+'%';
 $('insightsProfit').textContent=total.count?yen(total.profit):'—';
 status.textContent='集計対象：'+subset.length+'点 ／ 結果未入力：'+(total.all-total.count)+'点。未入力は的中率・回収率の分母に含めません。';
 const group=(key)=>{const map=new Map();subset.forEach(x=>{const k=key(x);if(!map.has(k))map.set(k,[]);map.get(k).push(x);});return [...map.entries()].map(([name,items])=>({name,...insightsStats(items)}));};
 const rate=g=>g.returnRate===null?'—':g.returnRate.toFixed(1)+'%';
 const hit=g=>g.hitRate===null?'—':g.hitRate.toFixed(1)+'%';
 const venues=group(x=>STADIUMS[Number(x.venue)]||x.venueName||'不明').filter(g=>g.count>=10).sort((a,b)=>(b.returnRate??-1)-(a.returnRate??-1));
 insightsTable($('insightsVenues'),['競艇場','確定/全件','的中率','回収率','仮想収支'],venues.map(g=>[g.name,g.count+'/'+g.all,hit(g),rate(g),yen(g.profit)]));
 renderAiRoiChart(subset);
 const days=group(recordJstDate).filter(g=>g.count>0).sort((a,b)=>b.name.localeCompare(a.name));
 insightsTable($('insightsDays'),['開催日','確定/全件','的中率','回収率','仮想収支'],days.map(g=>[g.name,g.count+'/'+g.all,hit(g),rate(g),yen(g.profit)]));
 const phaseLabels={before:'展示前',after:'展示後',partial:'展示一部取得',post:'締切後（検証対象外）',unknown:'締切不明','':'未分類'};
 const phases=group(x=>x.predictionPhase||'').sort((a,b)=>b.count-a.count);
 insightsTable($('insightsPhases'),['分類','確定/全件','的中率','回収率'],phases.map(g=>[phaseLabels[g.name]||g.name,g.count+'/'+g.all,hit(g),rate(g)]));
}
$('insightsRefresh')?.addEventListener('click',renderInsights);
$('insightsPeriod')?.addEventListener('change',renderInsights);
$('insightsSource')?.addEventListener('change',renderInsights);
function renderStats(){
 const shown=visibleRecords();
 const period=$('recordPeriodLabel');
 if(period)period.textContent='表示期間：'+(recordDateFilter==='today'?'今日 '+jstDay():recordDateFilter==='yesterday'?'昨日 '+jstDay(-1):'全期間')+' ／ 表示 '+shown.length+'件（全保存 '+records.length+'件）';
 const total=shown.reduce((a,x)=>a+Number(x.stake||0),0);
 const settled=shown.filter(x=>x.resultEntered===true);
 const hits=settled.filter(x=>x.hit===true).length;
 const returned=settled.reduce((a,x)=>a+Number(x.payout||0),0);
 const settledStake=settled.reduce((a,x)=>a+Number(x.stake||0),0);
 const recovery=settledStake?returned/settledStake*100:0;
 $("savedCount").textContent=records.length;$("recordCount").textContent=shown.length;$("recordStake").textContent=yen(total);
 $("hitCount").textContent=settled.length?`${hits} / ${settled.length}（${(hits/settled.length*100).toFixed(1)}%）`:"未入力";
 $("recovery").textContent=settled.length?`${recovery.toFixed(1)}%`:"未入力";
 $("recordPayout").textContent=yen(returned);
 renderVenuePerformance();
 renderInsights();
 const phaseHost=$('phasePerformance');
 if(phaseHost){
  phaseHost.replaceChildren();
  const summary=document.createElement('div');summary.className='tiny muted';summary.textContent='結果入力済みの予想のみ集計。古い記録は未分類。展示一部取得は別集計。';phaseHost.append(summary);
  ['before','after','partial','post','unknown',null].forEach(phase=>{
   const all=shown.filter(x=>(x.predictionPhase||null)===phase);
   const done=all.filter(x=>x.resultEntered===true),hits=done.filter(x=>x.hit===true).length;
   const stake=done.reduce((n,x)=>n+(Number(x.stake)||0),0),payout=done.reduce((n,x)=>n+(Number(x.payout)||0),0);
   const line=document.createElement('div');line.className='row';line.style.cssText='padding:9px 0;border-bottom:1px solid var(--line);font-size:13px;gap:8px';
   const title=document.createElement('b');title.textContent=phaseName(phase)+' · '+done.length+'/'+all.length+'点';
   const rate=document.createElement('span');rate.className='tiny muted';rate.textContent=done.length?'的中 '+(100*hits/done.length).toFixed(1)+'% · 回収 '+(stake?100*payout/stake:0).toFixed(1)+'%':'結果未入力';
   line.append(title,rate);phaseHost.append(line);
  });
 }
 const host=$("history");host.innerHTML="";
 if(!shown.length){host.textContent="この期間の予想記録はありません。";return;}
 // 買い目を選択してまとめて削除（チェック式）
 const selectedForDelete=new Set();
 const toolbar=document.createElement("div");
 toolbar.style.cssText="display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:0 0 12px";
 const selectionCount=document.createElement("span");
 selectionCount.className="tiny muted";
 selectionCount.textContent="削除する買い目を選択してください";
 const selectAll=document.createElement("button");
 selectAll.className="ghost";
 selectAll.style.cssText="padding:8px 10px;font-size:12px";
 selectAll.textContent="表示中をすべて選択";
 const clearSelection=document.createElement("button");
 clearSelection.className="ghost";
 clearSelection.style.cssText="padding:8px 10px;font-size:12px";
 clearSelection.textContent="選択解除";
 const deleteSelected=document.createElement("button");
 deleteSelected.className="ghost";
 deleteSelected.style.cssText="border-color:#8d4b59;color:#e59aa5;padding:8px 10px;font-size:12px";
 deleteSelected.textContent="選択した予想を削除";
 deleteSelected.disabled=true;
 const updateSelectionUI=()=>{
  selectionCount.textContent=`選択中：${selectedForDelete.size}件`;
  deleteSelected.disabled=selectedForDelete.size===0;
  deleteSelected.style.opacity=deleteSelected.disabled?".45":"1";
 };
 selectAll.addEventListener("click",()=>{
  shown.forEach(x=>selectedForDelete.add(x));
  host.querySelectorAll('input[data-delete-pick="1"]').forEach(c=>c.checked=true);
  updateSelectionUI();
 });
 clearSelection.addEventListener("click",()=>{
  selectedForDelete.clear();
  host.querySelectorAll('input[data-delete-pick="1"]').forEach(c=>c.checked=false);
  updateSelectionUI();
 });
 deleteSelected.addEventListener("click",()=>{
  if(!selectedForDelete.size)return;
  if(!confirm(`選択した ${selectedForDelete.size}件の予想を削除します。よろしいですか？`))return;
  records=records.filter(x=>!selectedForDelete.has(x));
  localStorage.setItem("bn_records",JSON.stringify(records));renderStats();
 });
 toolbar.append(selectionCount,selectAll,clearSelection,deleteSelected);host.append(toolbar);updateSelectionUI();
 // 競艇場 → レース → 買い目。競艇場・レースごとに折りたたみ可能
 const venues=new Map();
 shown.forEach((x,index)=>{
  const venueKey=String(x.venue??x.venueName??"unknown");
  if(!venues.has(venueKey))venues.set(venueKey,{id:Number(x.venue)||999,name:x.venueName||"競艇場",races:new Map()});
  const v=venues.get(venueKey),raceKey=String(x.race||"-");
  if(!v.races.has(raceKey))v.races.set(raceKey,[]);
  v.races.get(raceKey).push({record:x,index});
 });
 [...venues.values()].sort((a,b)=>a.id-b.id).forEach(v=>{
  const venueBox=document.createElement("section");
  venueBox.className="card";venueBox.style.cssText="margin-top:14px;padding:0;overflow:hidden";
  const venueTop=document.createElement("div");
  venueTop.style.cssText="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:0";
  const venueTitle=document.createElement("b");venueTitle.textContent=v.name;
  const venueDelete=document.createElement("button");venueDelete.className="ghost";
  venueDelete.style.cssText="border-color:#8d4b59;color:#e59aa5;padding:6px 9px;font-size:11px;min-height:30px;white-space:nowrap";
  venueDelete.textContent="場ごと削除";
  venueDelete.addEventListener("click",()=>{
   const groupItems=[...v.races.values()].flat();
   if(!confirm(`${v.name} の予想 ${groupItems.length}件をすべて削除しますか？`))return;
   const removeSet=new Set(groupItems.map(o=>o.record));
   records=records.filter(x=>!removeSet.has(x));
   localStorage.setItem("bn_records",JSON.stringify(records));renderStats();
  });
  venueTop.append(venueTitle);
  const venueDetails=document.createElement("details");
  venueDetails.open=false;
  const venueSummary=document.createElement("summary");
  venueSummary.style.cssText="display:flex;align-items:center;justify-content:space-between;gap:10px;cursor:pointer;list-style:none;padding:13px 14px;min-height:48px;font-weight:700";
  const raceTotal=[...v.races.values()].reduce((n,a)=>n+a.length,0);
  const venueBadge=document.createElement("span");venueBadge.className="badge";
  venueBadge.textContent=`${v.races.size}レース・${raceTotal}点　⌄`;
  venueSummary.append(venueTitle,venueBadge);venueDetails.append(venueSummary);
  const venueContent=document.createElement("div");venueContent.style.cssText="padding:0 10px 10px";
  [...v.races.entries()].sort((a,b)=>Number(a[0])-Number(b[0])).forEach(([race,items])=>{
   const raceBox=document.createElement("div");
   raceBox.style.cssText="margin-top:6px;padding:0 10px;border:1px solid var(--line);border-radius:10px;background:rgba(7,13,23,.28);overflow:hidden";
   const raceDetails=document.createElement("details");raceDetails.open=false;
   const raceHead=document.createElement("summary");
   raceHead.style.cssText="display:flex;align-items:center;justify-content:space-between;gap:8px;cursor:pointer;list-style:none;padding:10px 2px;min-height:42px;font-weight:700";
   const raceNumber=race.split('|')[0],raceDate=race.split('|')[1];
   const raceTitle=document.createElement("b");raceTitle.textContent=`${raceNumber}R${raceDate&&raceDate!=="undefined"&&raceDate!=="null"?" · "+raceDate:""}`;
   const raceHits=items.filter(o=>o.record.resultEntered===true&&o.record.hit===true);
   if(raceHits.length){
    raceTitle.textContent='🎯 '+raceTitle.textContent;
    raceTitle.style.color='#e7bd68';
    raceBox.style.borderColor='rgba(231,189,104,.55)';
   }
   const raceTotal=items.reduce((n,o)=>n+Number(o.record.stake||0),0);
   const raceBadge=document.createElement("span");raceBadge.className="tiny muted";
   raceBadge.textContent=`${items.length}点 · ${yen(raceTotal)}　⌄`;
   raceHead.append(raceTitle,raceBadge);raceDetails.append(raceHead);
   const raceContent=document.createElement("div");
   items.forEach(({record:x,index},i)=>{
    const wrap=document.createElement("div");
    wrap.style.cssText=`display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px;align-items:center;padding:11px 0;${i<items.length-1?'border-bottom:1px solid var(--line)':''}`;
    const info=document.createElement("div");info.style.cssText="min-width:0;display:flex;flex-direction:column;gap:4px";
    const pickLine=document.createElement("div");pickLine.style.cssText="display:flex;align-items:center;gap:9px;flex-wrap:wrap";
    const pickCheck=document.createElement("input");
    pickCheck.type="checkbox";pickCheck.dataset.deletePick="1";
    pickCheck.checked=selectedForDelete.has(x);
    pickCheck.setAttribute("aria-label",`${v.name} ${raceNumber}R ${x.pick}を削除対象に選択`);
    pickCheck.style.cssText="width:19px;height:19px;accent-color:#c7a35d;flex:0 0 auto";
    pickCheck.addEventListener("change",()=>{
     if(pickCheck.checked)selectedForDelete.add(x);else selectedForDelete.delete(x);
     updateSelectionUI();
    });
    const pick=document.createElement("b");pick.style.cssText="font-size:16px;letter-spacing:.04em";pick.textContent=(x.resultEntered===true&&x.hit===true?'🎯 ':'')+x.pick;
    if(x.resultEntered===true&&x.hit===true)pick.style.color='#e7bd68';
    const amount=document.createElement("span");amount.className="tiny muted";amount.textContent=yen(x.stake);
    pickLine.append(pickCheck,pick,amount);
    const status=document.createElement("div");status.className="tiny muted";
    status.textContent=x.resultEntered?`3連単・結果 ${x.actualResult}・${x.hit?"的中":"不的中"}・払戻 ${yen(x.payout)}`:`3連単・${x.kind||"予想"}・結果未入力`;
    if(x.resultEntered===true&&x.hit===true){status.style.color='#e7bd68';status.style.fontWeight='700';}
    const phaseTag=document.createElement('div');phaseTag.className='tiny muted';phaseTag.textContent='予想区分：'+phaseName(x.predictionPhase);info.append(pickLine,status,phaseTag);wrap.append(info);
    const actions=document.createElement("div");actions.style.cssText="display:flex;gap:5px;align-items:center;flex-shrink:0";
    const btn=document.createElement("button");btn.className="ghost";btn.style.cssText="white-space:nowrap;padding:7px 9px;font-size:12px;min-height:34px";btn.textContent=x.resultEntered?"結果修正":"結果入力";
    btn.addEventListener("click",()=>{
     const actual=prompt("実際の3連単結果を入力（例：1-2-3）",x.actualResult||"");
     if(actual===null)return;
     const normalized=actual.trim().replace(/[＞→ー－]/g,"-").replace(/\s/g,"");
     if(!/^[1-6]-[1-6]-[1-6]$/.test(normalized)||new Set(normalized.split("-")).size!==3){alert("1-2-3 の形式で、異なる艇番を3つ入力してください。");return;}
     const payoutText=prompt("この予想1点の払戻額（円・外れなら0）",String(x.payout||0));
     if(payoutText===null)return;
     const payout=Number(payoutText);
     if(!Number.isFinite(payout)||payout<0){alert("0以上の金額を入力してください。");return;}
     x.actualResult=normalized;x.hit=x.pick===normalized;x.payout=payout;x.resultEntered=true;
     localStorage.setItem("bn_records",JSON.stringify(records));renderStats();
    });
    const del=document.createElement("button");del.className="ghost";del.style.cssText="white-space:nowrap;padding:7px 9px;font-size:12px;min-height:34px;border-color:#8d4b59;color:#e59aa5";del.textContent="削除";
    del.addEventListener("click",()=>{if(!confirm(`${v.name} ${raceNumber}R の買い目「${x.pick}」を削除しますか？`))return;records.splice(index,1);localStorage.setItem("bn_records",JSON.stringify(records));renderStats();});
    actions.append(btn,del);wrap.append(actions);raceContent.append(wrap);
   });
   raceDetails.append(raceContent);
   const raceActions=document.createElement("div");
   raceActions.style.cssText="display:flex;justify-content:flex-end;padding:8px 0 10px";
   const deleteRace=document.createElement("button");deleteRace.className="ghost";
   deleteRace.style.cssText="border-color:#8d4b59;color:#e59aa5;padding:6px 9px;font-size:12px;min-height:30px";
   deleteRace.textContent="このレースを一括削除";
   deleteRace.addEventListener("click",()=>{
    if(!confirm(`${v.name} ${raceNumber}R の予想 ${items.length}件をすべて削除しますか？`))return;
    const removeSet=new Set(items.map(o=>o.record));
    records=records.filter(x=>!removeSet.has(x));
    localStorage.setItem("bn_records",JSON.stringify(records));renderStats();
   });
   // v10: レース単位の結果入力。全買い目を一度に照合する。
   const enterRace=document.createElement("button");
   enterRace.className="ghost";
   enterRace.style.cssText="padding:7px 9px;font-size:12px;min-height:34px;margin-right:8px";
   enterRace.textContent=items.every(o=>o.record.resultEntered)?"レース結果を修正":"このレースの結果を一括入力";
   enterRace.addEventListener("click",()=>{
    const existing=items.find(o=>o.record.resultEntered);
    const raw=prompt(`${v.name} ${raceNumber}R の確定3連単を入力（例：1-2-3）`,existing?.record.actualResult||"");
    if(raw===null)return;
    const result=raw.trim().replace(/[＞→ー－－]/g,"-").replace(/\\s/g,"");
    if(!/^[1-6]-[1-6]-[1-6]$/.test(result)||new Set(result.split("-")).size!==3){
     alert("異なる艇番を 1-2-3 の形式で入力してください。");return;
    }
    const prior=items.find(o=>o.record.resultEntered&&o.record.hit&&o.record.actualResult===result);
    const defaultDividend=prior&&Number(prior.record.stake)>0?String(Math.round(Number(prior.record.payout)*100/Number(prior.record.stake))):"0";
    const dividendText=prompt("3連単の公式払戻金（100円あたり・円）を入力。的中なしでも入力してください。",defaultDividend);
    if(dividendText===null)return;
    const dividend=Number(dividendText.replace(/[,，円\\s]/g,""));
    if(!Number.isFinite(dividend)||dividend<0||!Number.isInteger(dividend)){
     alert("払戻金は0以上の整数で入力してください。");return;
    }
    const winners=items.filter(o=>o.record.pick===result).length;
    if(winners&&dividend===0&&!confirm("的中する買い目がありますが払戻金が0円です。このまま登録しますか？"))return;
    if(!confirm(`${v.name} ${raceNumber}R：結果 ${result}、100円あたり払戻 ${yen(dividend)}。${items.length}件に反映しますか？`))return;
    items.forEach(({record:x})=>{
     x.actualResult=result;
     x.hit=x.pick===result;
     x.payout=x.hit?Math.round(dividend*Number(x.stake||0)/100):0;
     x.resultEntered=true;
    });
    localStorage.setItem("bn_records",JSON.stringify(records));
    renderStats();
    alert(`${v.name} ${raceNumber}R の${items.length}件を更新しました。`);
   });
   raceActions.style.flexWrap="wrap";
   raceActions.style.gap="6px";
   const autoRace=document.createElement('button');
   autoRace.className='ghost';autoRace.style.cssText='padding:7px 9px;font-size:12px;min-height:34px';
   autoRace.textContent='結果を自動取得';
   autoRace.addEventListener('click',async()=>{
    autoRace.disabled=true;autoRace.textContent='取得中…';
    try{await autoSettleRace(items,v.id,raceNumber,v.name);}finally{autoRace.disabled=false;autoRace.textContent='結果を自動取得';}
   });
   raceActions.append(autoRace);
   raceActions.append(enterRace);
   raceActions.append(deleteRace);
   raceDetails.append(raceActions);raceBox.append(raceDetails);venueContent.append(raceBox);
  });
  const venueFooter=document.createElement("div");venueFooter.style.cssText="display:flex;justify-content:flex-end;padding:10px 2px 2px";venueFooter.append(venueDelete);venueContent.append(venueFooter);venueDetails.append(venueContent);venueBox.append(venueDetails);host.append(venueBox);
 });
}
$("runAnalysis").addEventListener("click",renderAnalysis);
$("buildTickets").addEventListener("click",generateTickets);
$("saveManual").addEventListener("click",()=>{
 const picks=manualTickets(),stake=Number($("stake").value);
 if(!picks.length){$("manualMessage").textContent="有効な買い目を選択してね（BOXは3艇以上）。";return;}
 if(!Number.isFinite(stake)||stake<100||!Number.isInteger(stake)||stake%100!==0){$("manualMessage").textContent="1点あたり100円単位で入力してね。";return;}
 const venue=$("manualVenue"),race=$("manualRace").value,day=jstDay();
 const existing=new Set(records.filter(x=>x.type==='manual'&&String(x.venue)===String(venue.value)&&String(x.race)===String(race)&&recordJstDate(x)===day).map(x=>x.pick));
 const fresh=picks.filter(p=>!existing.has(p));
 if(!fresh.length){$("manualMessage").textContent="このレースの買い目はすべて保存済みだよ。";return;}
 if(!confirm(venue.selectedOptions[0]?.textContent+' '+race+'R：'+fresh.length+'点／合計'+yen(fresh.length*stake)+'を保存しますか？'+(fresh.length!==picks.length?'（重複'+(picks.length-fresh.length)+'点は除外）':'')))return;
 const stamp=new Date().toISOString(),venueName=STADIUMS[Number(venue.value)]||venue.selectedOptions[0]?.textContent;
 fresh.forEach(pick=>records.push({type:'manual',venue:venue.value,venueName,race,kind:'3連単・'+(manualMode==='box'?'BOX':manualMode==='formation'?'フォーメーション':'通常'),pick,stake,raceDate:day,createdAt:stamp,hit:false,payout:0}));
 localStorage.setItem('bn_records',JSON.stringify(records));renderStats();$('manualMessage').textContent=fresh.length+'点を保存しました。';page('records');
});
$("reload").addEventListener("click",loadData);
$("venueSelect").addEventListener("change",renderRace);$("raceSelect").addEventListener("change",renderRace);

function exportRecordsBackup(){
 try{
  const raw=localStorage.getItem('bn_records')||'[]';
  const saved=JSON.parse(raw);
  if(!Array.isArray(saved))throw new Error('保存形式が不正です');
  const payload={app:'BOAT NAVI ELITE',format:'bn-records-backup',version:1,exportedAt:new Date().toISOString(),count:saved.length,records:saved};
  const blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json'});
  const url=URL.createObjectURL(blob);
  const link=document.createElement('a');
  link.href=url;link.download='boat-navi-records-'+new Date().toISOString().slice(0,10)+'.json';
  document.body.appendChild(link);link.click();link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),60000);
  $('backupStatus').textContent=saved.length+'件のバックアップファイルを作成しました。iPhoneの「ファイル」に保存されたか確認してください。';
 }catch(e){$('backupStatus').textContent='バックアップに失敗しました：'+e.message;}
}
async function importRecordsBackup(event){
 const input=event.target, file=input.files?.[0];
 if(!file)return;
 try{
  if(file.size>20*1024*1024)throw new Error('ファイルが大きすぎます');
  const payload=JSON.parse(await file.text());
  if(payload?.format!=='bn-records-backup'||payload.version!==1||!Array.isArray(payload.records)||payload.count!==payload.records.length)throw new Error('BOAT NAVI ELITEのバックアップ形式ではありません');
  if(!payload.records.every(x=>x&&typeof x==='object'&&!Array.isArray(x)&&typeof x.pick==='string'&&typeof x.stake==='number'&&Number.isFinite(x.stake)))throw new Error('記録データが不正です');
  const current=JSON.parse(localStorage.getItem('bn_records')||'[]');
  if(!Array.isArray(current))throw new Error('現在の記録形式が不正です');
  if(!confirm('バックアップ '+payload.records.length+'件を復元します。現在の'+current.length+'件は上書きされます。先に現在の記録をバックアップしましたか？'))return;
  localStorage.setItem('bn_records',JSON.stringify(payload.records));
  records=payload.records;
  renderStats();
  $('backupStatus').textContent=payload.records.length+'件を復元しました。';
 }catch(e){$('backupStatus').textContent='復元できませんでした：'+e.message;}
 finally{input.value='';}
}
$('exportRecords')?.addEventListener('click',exportRecordsBackup);
$('importRecords')?.addEventListener('change',importRecordsBackup);

$('settleAllPending')?.addEventListener('click',settleAllPending);
buildBoatChoices();renderStats();loadData();

// ページ本体を再取得。保存した予想（localStorage）は保持する。
async function refreshAppShell(){
 const btn=document.getElementById('refreshApp');
 if(btn){btn.disabled=true;btn.textContent='更新中…';}
 try{
  if('serviceWorker' in navigator){
   const reg=await navigator.serviceWorker.getRegistration();
   if(reg)await reg.update();
  }
  if('caches' in window){
   const keys=await caches.keys();
   await Promise.all(keys.filter(k=>k.startsWith('boat-navi-')).map(k=>caches.delete(k)));
  }
  window.location.replace('./index.html?refresh='+Date.now());
 }catch(err){
  if(btn){btn.disabled=false;btn.textContent='↻ 更新';}
  alert('更新できませんでした。通信を確認してもう一度お試しください。');
 }
}
document.getElementById('refreshApp')?.addEventListener('click',refreshAppShell);

/* v14 trial: data exploration only, v13 scoring remains unchanged */
(function(){
 const venue=$('courseStatsVenue'),button=$('courseStatsLoad'),status=$('courseStatsStatus'),result=$('courseStatsResult');
 if(!venue||!button)return;
 Object.entries(STADIUMS).forEach(([id,name])=>{const o=document.createElement('option');o.value=id;o.textContent=id.padStart(2,'0')+' '+name;venue.appendChild(o);});
 venue.value='12';
 const safeNumber=x=>typeof x==='number'&&Number.isFinite(x)?x:null;
 button.addEventListener('click',async()=>{
  const id=venue.value.padStart(2,'0'),url='https://boatrace-db.jp/api/stadium/'+id+'/course/';
  status.textContent='公開データを確認中…';result.replaceChildren();button.disabled=true;
  try{
   const response=await fetch(url,{cache:'no-store'});
   if(!response.ok)throw new Error('HTTP '+response.status);
   const obj=await response.json();
   if(!obj||typeof obj!=='object')throw new Error('データ形式を確認できません');
   const courses=Array.isArray(obj.courses)?obj.courses:[];
   const valid=courses.length>0&&courses.every(c=>Number.isInteger(Number(c.course))&&Number(c.course)>=1&&Number(c.course)<=6&&Number.isFinite(Number(c.win_rate)));
   if(!valid)throw new Error('コース統計の形式が想定と異なります');
   const period=document.createElement('div');period.className='status';
   period.textContent='集計期間：'+(obj.period?.from||'不明')+' 〜 '+(obj.period?.to||'不明')+' ／ 進入コース別の統計';
   const wrap=document.createElement('div');wrap.style.cssText='overflow-x:auto;margin-top:12px';
   const table=document.createElement('table');table.style.cssText='width:100%;border-collapse:collapse;font-size:13px;min-width:310px';
   const head=document.createElement('thead');const hr=document.createElement('tr');
   ['コース','出走数','1着率','2連対率','3連対率'].forEach(t=>{const th=document.createElement('th');th.textContent=t;th.style.cssText='padding:10px 5px;border-bottom:1px solid #435064;text-align:center;white-space:nowrap';hr.appendChild(th);});head.appendChild(hr);table.appendChild(head);
   const body=document.createElement('tbody');
   const fmt=v=>Number.isFinite(Number(v))&&v!==null&&v!==undefined?Number(v).toFixed(1)+'%':'—';
   courses.slice().sort((a,b)=>Number(a.course)-Number(b.course)).forEach(c=>{
    const tr=document.createElement('tr');
    [String(c.course),String(c.starts??'—'),fmt(c.win_rate),fmt(c.place2_rate),fmt(c.place3_rate)].forEach((v,i)=>{const td=document.createElement('td');td.textContent=v;td.style.cssText='padding:11px 5px;border-bottom:1px solid #293648;text-align:center;white-space:nowrap'+(i===2?';color:#dfbd75;font-weight:bold':'');tr.appendChild(td);});
    body.appendChild(tr);
   });table.appendChild(body);wrap.appendChild(table);
   const note=document.createElement('div');note.className='status';note.style.marginTop='12px';note.textContent='※1着率＝そのコースから出走した艇が1着になる割合。2連対率・3連対率はそれぞれ2着以内・3着以内の割合。予想ロジックには未反映です。';
   result.append(period,wrap,note);
   status.textContent=STADIUMS[Number(id)]+'のコース統計データを取得できました。';
  }catch(e){
   status.textContent='データを取得できませんでした（'+e.message+'）。公式サイトの場別データを確認してください。';
  }finally{button.disabled=false;}
 });
})();

/* v14 PLAYER trial: read-only lookup, never writes bn_records or alters v13 */
(function(){
 const input=$('playerRegNo'),button=$('playerStatsLoad'),status=$('playerStatsStatus'),host=$('playerStatsResult');
 if(!input||!button||!status||!host)return;
 const CACHE_PREFIX='bn_player_trial_';
 const DAY=24*60*60*1000;
 const show=(parent,label,value)=>{
  if(value===null||value===undefined||typeof value==='object'||String(value).trim()==='')return;
  const line=document.createElement('div');line.className='row';line.style.cssText='padding:9px 2px;border-bottom:1px solid var(--line);font-size:12px';
  const a=document.createElement('span');a.className='muted';a.textContent=label;
  const b=document.createElement('b');b.textContent=String(value);
  line.append(a,b);parent.append(line);
 };
 const scalar=(obj,keys)=>{if(!obj||typeof obj!=='object')return null;for(const key of keys)if(obj[key]!==undefined&&obj[key]!==null&&typeof obj[key]!=='object')return obj[key];return null;};
 const columns=[
  ['出走数',['starts','races','entries','count','total','start_count']],
  ['1着率',['win_rate','first_rate','first_place_rate']],
  ['2連対率',['place2_rate','top2_rate','place_rate']],
  ['3連対率',['place3_rate','top3_rate']],
  ['平均ST',['avg_st','average_st','start_timing']]
 ];
 const rateFormat=(value,label)=>{
  if(value===null||value===undefined)return '—';
  const n=Number(value);if(!Number.isFinite(n))return String(value);
  return label.includes('率')?n.toFixed(1)+'%':String(value);
 };
 function findCourses(obj){
  const seen=new Set();
  function visit(v,depth){
   if(!v||typeof v!=='object'||seen.has(v)||depth>5)return null;seen.add(v);
   if(Array.isArray(v)&&v.length>=6&&v.slice(0,6).every(x=>x&&typeof x==='object'&&!Array.isArray(x)&&scalar(x,['course','course_number','course_no'])!==null)){
    const byCourse=new Map(v.map(x=>[Number(scalar(x,['course','course_number','course_no'])),x]));
    if([1,2,3,4,5,6].every(n=>byCourse.has(n))&&[...byCourse.values()].some(x=>columns.some(([,keys])=>scalar(x,keys)!==null)))return [1,2,3,4,5,6].map(n=>byCourse.get(n));
   }
   if(!Array.isArray(v)&&[1,2,3,4,5,6].every(n=>v[n]&&typeof v[n]==='object')){
    const arr=[1,2,3,4,5,6].map(n=>v[n]);
    if(arr.some(x=>columns.some(([,keys])=>scalar(x,keys)!==null)))return arr;
   }
   for(const [k,child] of Object.entries(v)){
    if(k==='results'||k==='races'||k==='history')continue;
    if(child&&typeof child==='object'){const found=visit(child,depth+1);if(found)return found;}
   }
   return null;
  }
  return visit(obj,0);
 }
 function render(obj,number,fromCache){
  host.replaceChildren();
  const racer=obj?.racer&&typeof obj.racer==='object'?obj.racer:obj?.player&&typeof obj.player==='object'?obj.player:obj;
  const name=scalar(racer,['name','racer_name','player_name','full_name'])||scalar(obj,['name','racer_name'])||'登録番号 '+number;
  const title=document.createElement('h3');title.textContent=name+'（'+number+'）';title.style.margin='0 0 8px';host.append(title);
  const basic=document.createElement('div');basic.style.marginBottom='12px';
  [['登録番号',['registration_number','regno','racer_number']],['級別',['grade','class','rank']],['支部',['branch','region']],['出走数',['starts','races','total_starts']],['通算1着数',['wins','firsts','first_count']],['通算勝率',['win_rate','winning_rate']]].forEach(([label,keys])=>show(basic,label,scalar(racer,keys)));
  host.append(basic);
  const courses=findCourses(obj);
  if(courses){
   const heading=document.createElement('h3');heading.textContent='1〜6コース別成績';host.append(heading);
   const wrap=document.createElement('div');wrap.style.overflowX='auto';
   const table=document.createElement('table');table.style.cssText='width:100%;border-collapse:collapse;font-size:12px;min-width:350px';
   const tr=document.createElement('tr');
   ['コース',...columns.map(x=>x[0])].forEach(t=>{const th=document.createElement('th');th.textContent=t;th.style.cssText='padding:9px 4px;border-bottom:1px solid var(--line);white-space:nowrap';tr.append(th);});
   table.append(tr);
   courses.forEach((c,i)=>{
    const row=document.createElement('tr');const values=[String(i+1),...columns.map(([label,keys])=>rateFormat(scalar(c,keys),label))];
    values.forEach((v,j)=>{const td=document.createElement('td');td.textContent=v;td.style.cssText='text-align:center;padding:10px 4px;border-bottom:1px solid var(--line);white-space:nowrap'+(j===2?';color:var(--gold);font-weight:700':'');row.append(td);});table.append(row);
   });
   wrap.append(table);host.append(wrap);
   const note=document.createElement('p');note.className='status';note.textContent='※通算・直近などの集計期間は提供元データの定義を確認してください。コースは艇番と異なる場合があります。少数出走の率は参考程度にしてください。';host.append(note);
  }else{
   const note=document.createElement('p');note.className='status';note.textContent='このJSONでは6コースの統計項目を確認できませんでした。下の提供元ページでコース別成績を確認してください。推測した数値は表示しません。';host.append(note);
  }
  const link=document.createElement('a');link.href='https://boatrace-db.jp/racer/index2/regno/'+number+'/';link.target='_blank';link.rel='noopener noreferrer';link.textContent='提供元の選手詳細・コース別成績を見る';host.append(link);
  status.textContent=(fromCache?'保存済みデータを表示':'選手データを取得しました')+'。予想・記録への反映はありません。';
 }
 async function load(){
  const number=input.value.trim();
  if(!/^\d{4}$/.test(number)){status.textContent='4桁の選手登録番号を入力してください。';return;}
  button.disabled=true;status.textContent='選手データを確認中…';host.replaceChildren();
  try{
   let obj=null,fromCache=false;
   try{const saved=JSON.parse(localStorage.getItem(CACHE_PREFIX+number)||'null');if(saved&&Date.now()-saved.at<DAY&&saved.data){obj=saved.data;fromCache=true;}}catch{}
   if(!obj){
    const response=await fetch('https://boatrace-db.jp/api/racer/'+number+'/',{cache:'default'});
    if(!response.ok)throw new Error('HTTP '+response.status);
    obj=await response.json();
    if(!obj||typeof obj!=='object'||Array.isArray(obj))throw new Error('データ形式が不正です');
    try{localStorage.setItem(CACHE_PREFIX+number,JSON.stringify({at:Date.now(),data:obj}));}catch{}
   }
   render(obj,number,fromCache);
  }catch(e){status.textContent='取得できませんでした（'+e.message+'）。時間をおいて再試行してください。';}
  finally{button.disabled=false;}
 }
 button.addEventListener('click',load);
 input.addEventListener('keydown',e=>{if(e.key==='Enter')load();});
})();

/* v14 six-player comparison: read-only, v13 and bn_records untouched */
(function(){
 const venue=$('compareVenue'),race=$('compareRace'),button=$('comparePlayers'),status=$('compareStatus'),host=$('compareResult');
 if(!venue||!race||!button)return;
 const cachePrefix='bn_player_trial_',ttl=24*60*60*1000;
 const fmt=x=>x===null||x===undefined||x===''?'—':String(x);
 const field=(o,keys)=>{for(const k of keys)if(o?.[k]!==undefined&&o[k]!==null&&o[k]!=='')return o[k];return null;};
 function options(){
  const current=venue.value,entries=stadiumEntries();
  fillSelect(venue,entries.map(([id])=>[id,STADIUMS[Number(id)]||id]),entries.some(([id])=>id===current)?current:undefined);
  races();
 }
 function races(){const v=getStadiums()[venue.value];const current=race.value;const keys=Object.keys(getRaces(v));fillSelect(race,keys.map(k=>[k,k+'R']),keys.includes(current)?current:undefined);}
 venue.addEventListener('change',races);
 const observer=new MutationObserver(()=>{if(data)options();});
 observer.observe($('venueSelect'),{childList:true});
 if(data)options();
 function findCourse(obj,n){
  const candidates=[obj?.courses,obj?.course_stats,obj?.stats?.courses,obj?.racer?.courses,obj?.player?.courses];
  for(const v of candidates){
   if(Array.isArray(v)){const row=v.find(x=>Number(field(x,['course','course_number','course_no']))===n);if(row)return row;}
   if(v&&typeof v==='object'&&v[n]&&typeof v[n]==='object')return v[n];
  }
  return null;
 }
 async function getPlayer(number){
  let saved=null;try{saved=JSON.parse(localStorage.getItem(cachePrefix+number)||'null');}catch{}
  if(saved?.data&&Date.now()-saved.at<ttl)return saved.data;
  const response=await fetch('https://boatrace-db.jp/api/racer/'+number+'/',{cache:'default'});
  if(!response.ok)throw Error('HTTP '+response.status);
  const obj=await response.json();
  if(!obj||typeof obj!=='object'||Array.isArray(obj))throw Error('形式不一致');
  try{localStorage.setItem(cachePrefix+number,JSON.stringify({at:Date.now(),data:obj}));}catch{}
  return obj;
 }
 button.addEventListener('click',async()=>{
  const selected=getRaces(getStadiums()[venue.value])?.[race.value];
  if(!selected){status.textContent='開催中の競艇場とレースを選択してください。';return;}
  const racers=selected.racers||{};
  const rows=Array.from({length:6},(_,i)=>({lane:i+1,racer:racers[i+1]||racers[String(i+1)]||{}}));
  if(rows.every(x=>!x.racer.name)){status.textContent='このレースの出走選手データがありません。';return;}
  button.disabled=true;host.replaceChildren();status.textContent='6選手のデータを比較中…';
  const results=await Promise.all(rows.map(async x=>{
   const no=String(x.racer.number||'').trim();
   if(!/^\d{4}$/.test(no))return {...x,error:'登録番号なし'};
   try{return {...x,profile:await getPlayer(no)};}catch(e){return {...x,error:e.message};}
  }));
  const title=document.createElement('div');title.className='status';title.textContent=STADIUMS[Number(venue.value)]+' '+race.value+'R｜枠番順（進入コースは未確定）';host.append(title);
  const wrap=document.createElement('div');wrap.style.cssText='overflow-x:auto;margin-top:10px';
  const table=document.createElement('table');table.style.cssText='border-collapse:collapse;width:100%;min-width:490px;font-size:12px';
  const headers=['枠','選手','全国勝率','当地勝率','平均ST','M2連率','同番号コース1着率','出走数'];
  const head=document.createElement('tr');headers.forEach(h=>{const cell=document.createElement('th');cell.textContent=h;cell.style.cssText='padding:9px 6px;border-bottom:1px solid var(--line);white-space:nowrap';head.append(cell);});table.append(head);
  results.forEach(({lane:n,racer:x,profile,error})=>{
   const course=findCourse(profile,n),value=field(course,['win_rate','first_rate','first_place_rate']),starts=field(course,['starts','races','entries','count']);
   const cells=[n,fmt(x.name)+'\n'+fmt(x.number),fmt(x.national_win_rate),fmt(x.local_win_rate),fmt(x.average_start_timing),fmt(x.motor_top_2_percent),error?'取得不可':value===null?'—':fmt(value)+'%',fmt(starts)];
   const tr=document.createElement('tr');
   cells.forEach((v,i)=>{const td=document.createElement('td');td.textContent=String(v);td.style.cssText='padding:10px 6px;border-bottom:1px solid var(--line);text-align:center;white-space:pre-line'+(i===6?';color:var(--gold);font-weight:700':'');tr.append(td);});
   table.append(tr);
  });
  wrap.append(table);host.append(wrap);
  // v14 experimental commentary: only verifiable, observed comparisons; no inferred tactics.
  const analysis=document.createElement('div');
  analysis.style.cssText='margin-top:14px;padding:12px;border:1px solid #705d3e;border-radius:12px;background:#d4b06c0c';
  const analysisTitle=document.createElement('b');analysisTitle.textContent='6選手の注目ポイント｜データ比較';analysis.append(analysisTitle);
  const notes=[];
  const usable=(key)=>results.filter(x=>x.racer[key]!==null&&x.racer[key]!==undefined&&x.racer[key]!=='').map(x=>({lane:x.lane,name:x.racer.name||x.lane+'号艇',value:Number(x.racer[key])})).filter(x=>x.value>0&&Number.isFinite(x.value));
  const wins=usable('national_win_rate').sort((a,b)=>b.value-a.value);
  if(wins.length>=2&&wins[0].value>wins[1].value)notes.push(wins[0].lane+'号艇 '+wins[0].name+'は全国勝率'+wins[0].value.toFixed(2)+'で、この6人の中で最も高い。');
  const starts=usable('average_start_timing').sort((a,b)=>a.value-b.value);
  if(starts.length>=2&&starts[0].value<starts[1].value)notes.push(starts[0].lane+'号艇 '+starts[0].name+'は平均ST '+starts[0].value.toFixed(2)+'で、この6人の中で最も小さい（スタートの早さの参考）。');
  const motors=usable('motor_top_2_percent').sort((a,b)=>b.value-a.value);
  if(motors.length>=2&&motors[0].value>motors[1].value)notes.push(motors[0].lane+'号艇 '+motors[0].name+'のモーター2連率は'+motors[0].value.toFixed(1)+'%で、この6艇の中で最も高い。');
  const courseStats=results.map(x=>{const c=findCourse(x.profile,x.lane);return {lane:x.lane,name:x.racer.name,win:Number(field(c,['win_rate','first_rate','first_place_rate'])),starts:Number(field(c,['starts','races','entries','count']))};}).filter(x=>Number.isFinite(x.win)&&Number.isFinite(x.starts)&&x.starts>0);
  if(courseStats.length>=2){
   const reliable=courseStats.filter(x=>x.starts>=30).sort((a,b)=>b.win-a.win);
   if(reliable.length>=2&&reliable[0].win>reliable[1].win)notes.push('枠番と同じ進入コースを仮定すると、30走以上のデータがある選手の中では'+reliable[0].lane+'号艇のコース別1着率'+reliable[0].win.toFixed(1)+'%が最も高い。');
   if(courseStats.some(x=>x.starts<30))notes.push('コース別成績には30走未満の選手がいるため、率の比較には注意。');
  }else notes.push('選手別コース成績は十分に取得できていないため、差し・まくりの得意不得意はまだ判定しません。');
  if(!notes.length)notes.push('比較できる数値が不足しています。データ取得後に再確認してください。');
  const ul=document.createElement('ul');ul.style.cssText='padding-left:20px;margin:10px 0;line-height:1.7;font-size:12px';
  notes.forEach(t=>{const li=document.createElement('li');li.textContent=t;ul.append(li);});analysis.append(ul);
  const caution=document.createElement('div');caution.className='status';caution.textContent='※統計の相対比較であり、展開・的中確率・回収率の予測ではありません。進入コース未確定、数値の集計期間もデータ提供元に依存します。';analysis.append(caution);
  host.append(analysis);
  const note=document.createElement('p');note.className='status';
  note.textContent='※同番号コースの1着率は枠番と同じコースに進入すると仮定した参考値です。取得元JSONに対応するコース統計がない場合は「—」と表示。出走数が少ない値は過信しないでください。';
  host.append(note);
  const failed=results.filter(x=>x.error).length;
  status.textContent='6選手の比較を表示しました。'+(failed?failed+'人の外部選手データは取得できませんでした。':'')+' v13の予想には未反映です。';
  button.disabled=false;
 });
})();

/* v14 pilot: venue-course calibrated scenario proxy. Read-only, not tactical win-method prediction. */
(function(){
 const button=$('runV14Trial'),host=$('v14TrialResult');if(!button||!host)return;
 button.addEventListener('click',async()=>{
  const venue=$('aiVenue').value,race=$('aiRace').value,r=selectedRace('aiVenue','aiRace');
  host.textContent='コース統計を取得して比較中…';button.disabled=true;
  try{
   if(!r)throw Error('レースがありません');
   const response=await fetch('https://boatrace-db.jp/api/stadium/'+String(venue).padStart(2,'0')+'/course/',{cache:'no-store'});
   if(!response.ok)throw Error('コース統計 HTTP '+response.status);
   const obj=await response.json(),courses=obj?.courses;
   if(!Array.isArray(courses)||courses.length<6)throw Error('コース統計が不足');
   const byCourse=new Map();
   courses.forEach(c=>{
    const n=Number(c.course),v=Number(c.win_rate),starts=Number(c.starts);
    if(Number.isInteger(n)&&n>=1&&n<=6&&Number.isFinite(v)&&v>=0&&v<=100&&Number.isFinite(starts)&&starts>=30)byCourse.set(n,{rate:v/100,starts});
   });
   if(byCourse.size!==6)throw Error('有効な6コースのデータが不足');
   const ranked=scoreRace(r),boats=new Map(ranked.map(x=>[x.n,x]));
   if(ranked.some(x=>x.parts===0))throw Error('6選手の能力データが不足');
   const weights=new Map();
   ranked.forEach(x=>{
    const baseline=byCourse.get(x.n).rate;
    // Smooth course strength to avoid zero probabilities; ability is centered within this race.
    const avg=ranked.reduce((a,b)=>a+b.score,0)/6;
    weights.set(x.n,Math.max(.005,baseline)*Math.exp(1.6*(x.score-avg)));
   });
   const sum=[...weights.values()].reduce((a,b)=>a+b,0);
   const first=new Map([...weights].map(([n,v])=>[n,v/sum]));
   const combos=[];
   for(let a=1;a<=6;a++)for(let b=1;b<=6;b++)if(a!==b)for(let c=1;c<=6;c++)if(c!==a&&c!==b){
    const rest1=[...weights].filter(([n])=>n!==a).reduce((t,[,v])=>t+v,0);
    const rest2=[...weights].filter(([n])=>n!==a&&n!==b).reduce((t,[,v])=>t+v,0);
    combos.push({pick:a+'-'+b+'-'+c,p:first.get(a)*(weights.get(b)/rest1)*(weights.get(c)/rest2)});
   }
   combos.sort((a,b)=>b.p-a.p);
   const v13=v13Combinations(r,venue,race).slice().sort((a,b)=>b.probability-a.probability).slice(0,5);
   host.replaceChildren();
   const summary=document.createElement('div');summary.className='status';
   summary.textContent='場別コース統計：'+(obj.period?.from||'期間不明')+' 〜 '+(obj.period?.to||'期間不明')+' ／ v14は枠番＝進入コースの仮定。確率は未校正。';
   host.append(summary);
   // Weather is displayed as observed context; no unvalidated probability multiplier.
   const preview=r.preview||{},wind=Number(preview.wind_speed),wave=Number(preview.wave_height);
   const windOK=preview.wind_speed!==null&&preview.wind_speed!==undefined&&preview.wind_speed!==''&&Number.isFinite(wind)&&wind>=0;
   const waveOK=preview.wave_height!==null&&preview.wave_height!==undefined&&preview.wave_height!==''&&Number.isFinite(wave)&&wave>=0;
   const weather=document.createElement('div');weather.className='notice';weather.style.marginTop='10px';
   const windDirection=preview.wind_direction??preview.wind_direction_name??null;
   const dir=typeof windDirection==='string'&&windDirection.trim()?windDirection.trim():'未取得';
   weather.textContent='水面状況（取得データ）：風向 '+dir+' ／ 風速 '+(windOK?wind+'m/s':'未取得')+' ／ 波高 '+(waveOK?wave+'cm':'未取得')+'。'+(windOK&&waveOK?'風・波の影響は今後、場別の過去結果で検証して補正します。':'直前情報が未取得の項目は補正しません。')+' 現時点では予想順位に反映していません。';
   host.append(weather);
   const grid=document.createElement('div');grid.className='grid2';grid.style.marginTop='10px';
   [[ 'v13 現行',v13.map(x=>({pick:x.pick,p:x.probability})) ],['v14 試験',combos.slice(0,5)]].forEach(([label,items])=>{
    const panel=document.createElement('div');panel.className='card';panel.style.padding='10px';
    const title=document.createElement('b');title.textContent=label;panel.append(title);
    items.forEach((x,i)=>{const line=document.createElement('div');line.className='row';line.style.cssText='font-size:12px;padding:8px 0;border-bottom:1px solid var(--line)';const name=document.createElement('b');name.textContent=(i+1)+'位 '+x.pick;const pct=document.createElement('span');pct.className='muted';pct.textContent=(x.p*100).toFixed(2)+'%';line.append(name,pct);panel.append(line);});grid.append(panel);
   });host.append(grid);
   const note=document.createElement('div');note.className='notice';note.style.marginTop='10px';
   note.textContent='試験案は場別の1着率で1着候補を補正し、残りの着順を能力重みから計算した仮説モデルです。差し・まくりや選手の対戦関係は未反映。数値は実際の的中確率ではありません。v13と保存記録には影響しません。';
   host.append(note);
  }catch(e){host.textContent='比較できません：'+e.message+'。v13はそのまま使えます。';}
  finally{button.disabled=false;}
 });
})();

$('recordPeriod')?.addEventListener('change',e=>{recordDateFilter=e.target.value;renderStats();});
$('recordSource')?.addEventListener('change',e=>{recordSourceFilter=e.target.value;renderStats();});


/* Daily GitHub prediction viewer: read-only, never writes bn_records or changes v13. */
(function setupDailyAutoViewer(){
 const dateEl=$('dailyAutoDate'),venueEl=$('dailyAutoVenue'),button=$('dailyAutoLoad'),status=$('dailyAutoStatus'),host=$('dailyAutoRaces');
 if(!dateEl||!venueEl||!button||!status||!host)return;
 dateEl.value=jstDay();
 let snapshot=null;
 const phaseLabel={before:'締切前',after:'締切後',post:'締切後'};
 const show=()=>{
  host.replaceChildren();
  if(!snapshot)return;
  const races=snapshot.races.filter(r=>venueEl.value==='all'||String(r.venue)===venueEl.value);
  const info=document.createElement('div');info.className='status';
  info.textContent='表示 '+races.length+' / '+snapshot.races.length+'レース ／ タップで買い目を展開';
  const cancelled=new Set(snapshot.settlement?.cancelledKeys||[]);
  const isCancelled=r=>!r.result&&cancelled.has(Number(r.venue)+':'+Number(r.race));
  if(cancelled.size){
   const closed=races.filter(isCancelled).length,done=races.filter(r=>r.result).length;
   info.textContent+=' ／ 精算済み '+done+'R ／ 公式中止 '+closed+'R ／ 結果待ち '+(races.length-done-closed)+'R';
  }
  host.append(info);
  if(!races.length){const empty=document.createElement('div');empty.className='notice';empty.textContent='該当するレースがありません。';host.append(empty);return;}
  const byVenue=new Map();
  races.forEach(r=>{const key=Number(r.venue);if(!byVenue.has(key))byVenue.set(key,[]);byVenue.get(key).push(r);});
  [...byVenue.entries()].sort((a,b)=>a[0]-b[0]).forEach(([venue,items])=>{
   const group=document.createElement('details');group.className='card';group.style.marginTop='10px';
   const groupTitle=document.createElement('summary');groupTitle.style.cssText='cursor:pointer;font-weight:700;padding:5px 0';
   groupTitle.textContent=(STADIUMS[venue]||'場'+venue)+'　'+items.length+'レース　▸';
   group.append(groupTitle);
   items.sort((a,b)=>Number(a.race)-Number(b.race)).forEach(r=>{
    const detail=document.createElement('details');detail.style.cssText='border-top:1px solid var(--line);margin-top:8px;padding:10px 0 2px';
    const title=document.createElement('summary');title.style.cssText='cursor:pointer;display:flex;align-items:center;justify-content:space-between;gap:8px';
    const name=document.createElement('strong');name.textContent=r.race+'R';
    const top=Array.isArray(r.picks)&&r.picks.length?r.picks[0].pick:'—';
    const hint=document.createElement('span');hint.className='tiny muted';hint.textContent='本命 '+top+'　▸';
    if(isCancelled(r))name.textContent+='（公式中止）';
    title.append(name,hint);detail.append(title);
    const meta=document.createElement('div');meta.className='status';meta.style.marginTop='8px';
    meta.textContent='締切 '+(r.cutoff||'未取得')+' ／ '+(phaseLabel[r.predictionPhase]||'予想時点不明')+' ／ 展示 '+(Number(r.exhibitionCount)||0)+'件';
    detail.append(meta);
    (Array.isArray(r.picks)?r.picks:[]).forEach((p,i)=>{
     const line=document.createElement('div');line.className='row';line.style.cssText='padding:7px 0;border-bottom:1px solid var(--line);gap:8px';
     const pick=document.createElement('strong');pick.textContent=(i+1)+'位 '+String(p.pick||'—');
     const right=document.createElement('span');right.className='tiny muted';
     const prob=Number(p.probability);
     right.textContent=(Number.isFinite(prob)?(prob*100).toFixed(2)+'%':'—')+' ／ '+yen(p.stake);
     line.append(pick,right);detail.append(line);
    });
    if(r.result){const result=document.createElement('div');result.className='status';result.textContent='結果照合済み ／ 仮想払戻 '+yen(r.result.payout);detail.append(result);}
    group.append(detail);
   });
   host.append(group);
  });
 };
 const load=async()=>{
  const date=dateEl.value;
  if(!/^\d{4}-\d{2}-\d{2}$/.test(date)){status.textContent='開催日を選択してね。';return;}
  button.disabled=true;status.textContent=date+' の保存データを読み込み中…';host.replaceChildren();
  try{
   const response=await fetch('./data/auto/'+date+'.json?ts='+Date.now(),{cache:'no-store'});
   if(!response.ok)throw Error(response.status===404?'この日の保存データはまだありません':'HTTP '+response.status);
   const doc=await response.json();
   if(!Array.isArray(doc.races))throw Error('データ形式が不正です');
   snapshot=doc;
   const venues=[...new Set(doc.races.map(r=>Number(r.venue)).filter(Number.isFinite))].sort((a,b)=>a-b);
   venueEl.replaceChildren();
   const all=document.createElement('option');all.value='all';all.textContent='全競艇場';venueEl.append(all);
   venues.forEach(v=>{const option=document.createElement('option');option.value=String(v);option.textContent=STADIUMS[v]||'場'+v;venueEl.append(option);});
   status.textContent=date+' の自動予想 '+doc.races.length+'レースを読み込みました。GitHub保存データの閲覧専用です。';
   show();
  }catch(e){snapshot=null;status.textContent='読み込めませんでした：'+e.message+'。日付を確認してね。';}
  finally{button.disabled=false;}
 };
 button.addEventListener('click',load);
 venueEl.addEventListener('change',show);
 load();
})();


/* GitHub daily snapshots: read-only, settled and pre-cutoff only. */
(function setupCloudRoi(){
 const button=$('cloudRoiRefresh'),status=$('cloudRoiStatus'),summary=$('cloudRoiSummary'),chart=$('cloudRoiChart'),daysHost=$('cloudRoiDays');
 if(!button||!status||!summary||!chart||!daysHost)return;
 const draw=async()=>{
  button.disabled=true;status.textContent='GitHubの直近30日分を確認中…';summary.replaceChildren();chart.replaceChildren();daysHost.replaceChildren();
  try{
   const dates=Array.from({length:30},(_,i)=>jstDay(-i));
   const responses=await Promise.all(dates.map(async date=>{
    try{
     const res=await fetch('./data/auto/'+date+'.json?ts='+Date.now(),{cache:'no-store'});
     if(!res.ok)return null;
     const doc=await res.json();
     return Array.isArray(doc.races)?{date,races:doc.races}:null;
    }catch{return null;}
   }));
   const snapshots=responses.filter(Boolean).sort((a,b)=>a.date.localeCompare(b.date));
   const daily=snapshots.map(doc=>{
    const eligible=doc.races.filter(r=>r.predictionPhase==='before');
    const settled=eligible.filter(r=>r.result&&Array.isArray(r.result.picks));
    const stake=settled.reduce((a,r)=>a+(Number(r.result.stake)||0),0);
    const payout=settled.reduce((a,r)=>a+(Number(r.result.payout)||0),0);
    const hitRaces=settled.filter(r=>Number(r.result.hits)>0).length;
    return {date:doc.date,all:doc.races.length,eligible:eligible.length,settled:settled.length,stake,payout,hitRaces};
   });
   const valid=daily.filter(d=>d.settled>0&&d.stake>0);
   const total=valid.reduce((a,d)=>({races:a.races+d.settled,stake:a.stake+d.stake,payout:a.payout+d.payout,hits:a.hits+d.hitRaces}),{races:0,stake:0,payout:0,hits:0});
   status.textContent='直近30日 ／ 保存データ '+snapshots.length+'日 ／ 結果照合済み '+valid.length+'日。締切後予想・未確定レースは集計対象外。';
   const metrics=[['照合済みレース',total.races+'R'],['レース的中率',total.races?(100*total.hits/total.races).toFixed(1)+'%':'—'],['累積回収率',total.stake?(100*total.payout/total.stake).toFixed(1)+'%':'—'],['仮想収支',total.stake?yen(total.payout-total.stake):'—']];
   metrics.forEach(([label,value])=>{const card=document.createElement('div');card.className='card';const l=document.createElement('div');l.className='tiny muted';l.textContent=label;const v=document.createElement('strong');v.textContent=value;card.append(l,v);summary.append(card);});
   if(!valid.length){chart.textContent='まだ確定済みの自動予想がありません。23:30の結果照合後に「成績を更新」を押してね。';return;}
   let stake=0,payout=0;
   const points=valid.map(d=>{stake+=d.stake;payout+=d.payout;return {date:d.date,roi:100*payout/stake};});
   const W=350,H=205,left=42,right=12,top=18,bottom=39;
   const vals=points.map(p=>p.roi).concat([100]),lo=Math.max(0,Math.floor((Math.min(...vals)-10)/20)*20),hi=Math.ceil((Math.max(...vals)+10)/20)*20;
   const x=i=>left+(W-left-right)*(points.length===1?.5:i/(points.length-1)),y=v=>top+(H-top-bottom)*(hi-v)/(hi-lo||1);
   const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
   svg.setAttribute('viewBox','0 0 '+W+' '+H);svg.setAttribute('role','img');svg.setAttribute('aria-label','GitHub自動予想の累積回収率 '+points.at(-1).roi.toFixed(1)+'%');svg.style.cssText='display:block;width:100%;max-width:700px;height:auto';
   const add=(tag,attrs,value)=>{const el=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>el.setAttribute(k,String(v)));if(value!==undefined)el.textContent=value;svg.append(el);};
   [...new Set([lo,100,hi])].forEach(v=>{add('line',{x1:left,x2:W-right,y1:y(v),y2:y(v),stroke:v===100?'#d4b06c':'#344457','stroke-width':v===100?1.6:1,'stroke-dasharray':v===100?'5 4':'2 5'});add('text',{x:4,y:y(v)+4,fill:'#9ba8b8','font-size':11},v+'%');});
   add('polyline',{points:points.map((p,i)=>x(i)+','+y(p.roi)).join(' '),fill:'none',stroke:'#7ac7a0','stroke-width':2.8,'stroke-linecap':'round','stroke-linejoin':'round'});
   points.forEach((p,i)=>add('circle',{cx:x(i),cy:y(p.roi),r:3,fill:'#7ac7a0'}));
   add('text',{x:left,y:H-13,fill:'#9ba8b8','font-size':11},points[0].date.slice(5));
   add('text',{x:W-right,y:H-13,fill:'#9ba8b8','font-size':11,'text-anchor':'end'},points.at(-1).date.slice(5));
   chart.append(svg);
   const note=document.createElement('div');note.className='status';note.textContent='累積回収率 '+points.at(-1).roi.toFixed(1)+'% ／ 100%が収支均衡ライン。照合済み分だけを累積集計。';chart.append(note);
   const table=document.createElement('div');table.style.overflowX='auto';
   const t=document.createElement('table');t.style.cssText='width:100%;font-size:12px;border-collapse:collapse';
   [['開催日','確定/締切前','的中R','回収率','仮想収支'],...daily.slice().reverse().map(d=>[d.date,d.settled+'/'+d.eligible,d.settled?String(d.hitRaces):'—',d.stake?(100*d.payout/d.stake).toFixed(1)+'%':'—',d.stake?yen(d.payout-d.stake):'—'])].forEach((cells,i)=>{const tr=document.createElement('tr');cells.forEach(c=>{const el=document.createElement(i===0?'th':'td');el.textContent=c;el.style.cssText='padding:8px 5px;border-bottom:1px solid var(--line);white-space:nowrap;text-align:left';tr.append(el);});t.append(tr);});
   table.append(t);daysHost.append(table);
  }catch(e){status.textContent='自動予想成績を取得できませんでした：'+e.message;}
  finally{button.disabled=false;}
 };
 button.addEventListener('click',draw);
 draw();
})();


/* Experimental wave detector: ranking only; probabilities are NOT calibrated. */
(function setupWaveTrial(){
 const button=$('runWaveTrial'),host=$('waveTrialResult');
 if(!button||!host)return;
 button.addEventListener('click',async()=>{
  host.replaceChildren();
  const venue=$('aiVenue')?.value,race=$('aiRace')?.value,r=selectedRace('aiVenue','aiRace');
  if(!r){host.textContent='分析するレースを選んでね。';return;}
  button.disabled=true;
  try{
   await loadSeparateOdds().catch(()=>{});
   const combos=v13Combinations(r,venue,race);
   const known=combos.filter(x=>Number.isFinite(x.odds)&&x.odds>0);
   const ranked=scoreRace(r),first=combos.filter(x=>x.boats[0]===1).reduce((a,x)=>a+x.probability,0);
   const coverage=known.length;
   const risk=Math.round(Math.max(0,Math.min(100,(1-first)*75+Math.max(0,ranked[0].score-ranked[5].score<.2?15:0))));
   const header=document.createElement('div');header.className='status';
   header.textContent='波乱参考指数 '+risk+'/100 ／ 1号艇1着の参考確率 '+(first*100).toFixed(1)+'% ／ 取得オッズ '+coverage+'/120通り。指数は実際の波乱確率ではありません。';
   host.append(header);
   if(coverage<120){const warn=document.createElement('div');warn.className='notice';warn.style.marginTop='10px';warn.textContent='判定：見送り（全120通りのオッズが揃っていません）。取得済みの穴候補だけ参考表示します。';host.append(warn);}
   const groups=[{label:'🎯 中穴候補（20〜50倍未満）',min:20,max:50},{label:'🔥 大穴候補（50倍以上）',min:50,max:Infinity}];
   let shown=0;
   groups.forEach(g=>{
    const list=known.filter(x=>x.odds>=g.min&&x.odds<g.max).map(x=>({...x,proxy:x.probability*x.odds})).sort((a,b)=>b.proxy-a.proxy).slice(0,5);
    const section=document.createElement('div');section.className='card';section.style.marginTop='10px';
    const title=document.createElement('h3');title.textContent=g.label;section.append(title);
    if(!list.length){const empty=document.createElement('div');empty.className='status';empty.textContent='該当する取得済みオッズがありません。';section.append(empty);}
    list.forEach((x,i)=>{
     shown++;
     const row=document.createElement('div');row.className='row';row.style.cssText='gap:8px;padding:8px 0;border-bottom:1px solid var(--line)';
     const pick=document.createElement('b');pick.textContent=(i+1)+'位 '+x.pick;
     const details=document.createElement('span');details.className='tiny muted';
     details.textContent=x.odds.toFixed(1)+'倍 ／ 仮EV指数 '+x.proxy.toFixed(2);
     row.append(pick,details);section.append(row);
    });
    host.append(section);
   });
   const note=document.createElement('div');note.className='notice';note.style.marginTop='10px';
   note.textContent='判定：検証待ち・購入推奨なし。仮EV指数＝未校正v13参考確率×オッズ。1.0超でも期待利益を意味しません。風・波・展示・オッズ更新時刻の信頼性や過去成績を検証してから厳選判定を導入します。';
   host.append(note);
   if(!shown){const empty=document.createElement('div');empty.className='status';empty.textContent='穴候補がないため見送り。';host.append(empty);}
  }catch(e){host.textContent='試験分析できませんでした：'+e.message;}
  finally{button.disabled=false;}
 });
})();


/* Read-only data integrity and rolling performance report. */
(function setupQualityRolling(){
 const host=document.getElementById('selectiveResults');if(!host?.parentElement)return;
 const panel=document.createElement('section');panel.className='card';panel.style.margin='12px 0';
 const h=document.createElement('h3');h.textContent='🛡️ データ品質・長期成績（実験）';panel.append(h);
 const status=document.createElement('p');status.className='status';status.textContent='品質レポートを読み込み中…';panel.append(status);
 host.parentElement.insertBefore(panel,host);
 fetch('./data/research/quality-rolling-latest.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('品質レポート未生成');return r.json()}).then(d=>{
  status.textContent='保存済み '+d.files+'日分 ／ エラー '+d.checks.errors+'件 ／ 注意 '+d.checks.warnings+'件';
  const table=document.createElement('table');table.style.cssText='width:100%;font-size:12px;border-collapse:collapse';
  const head=document.createElement('tr');
  for(const v of ['集計枠','実データ日数','対象R','仮想回収率']){const th=document.createElement('th');th.textContent=v;th.style.padding='6px 3px';head.append(th);}table.append(head);
  for(const key of ['7d','30d','90d']){
   const x=d.windows?.[key];if(!x)continue;const tr=document.createElement('tr');
   for(const v of [key.replace('d','日'),String(x.days)+'/'+String(x.calendarDays||x.days)+'日',String(x.eligible),x.roiPercent===null?'—':x.roiPercent.toFixed(2)+'%']){const td=document.createElement('td');td.textContent=v;td.style.cssText='padding:7px 3px;border-top:1px solid var(--line)';tr.append(td);}table.append(tr);
  }
  panel.append(table);
  const note=document.createElement('p');note.className='tiny muted';note.textContent='最終保存日を基準に暦日7・30・90日を集計。実データ日数が少ない期間は欠損日があります。締切前保存・結果照合済みの仮想購入のみ対象。実購入成績ではありません。';panel.append(note);
 }).catch(e=>{status.textContent='品質レポートはまだ表示できません：'+e.message;});
})();

/* Offline research leaderboard: read-only snapshot, no user data writes. */
(function setupResearchLeaderboard(){
 const panel=document.createElement('section');panel.className='card';panel.style.margin='12px 0';
 const title=document.createElement('h3');title.textContent='🏆 AIランキング研究所（実験）';panel.append(title);
 const status=document.createElement('p');status.className='status';status.textContent='保存済みの仮想成績を読み込み中…';panel.append(status);
 const table=document.createElement('div');panel.append(table);
 const host=document.getElementById('selectiveResults');
 if(!host||!host.parentElement)return;
 host.parentElement.insertBefore(panel,host);
 fetch('./data/research/ai-ranking-latest.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('ランキングファイル未生成');return r.json()}).then(d=>{
  const labels={baseline:'全購入（基準）',favorite:'本命寄り',medium:'中穴候補',long:'大穴候補',selected:'厳選候補'};
  status.textContent='全体基準 '+(d.allEligibleBaseline?.races??'—')+'R（'+(d.allEligibleBaseline?.roiPercent??'—')+'%） ／ 選別比較対象 '+d.quality.eligible+'R ／ 保留 '+d.quality.held+'R ／ 水面情報あり '+d.quality.weatherComplete+'R';
  const t=document.createElement('table');t.style.cssText='width:100%;font-size:12px;border-collapse:collapse';
  const head=document.createElement('tr');
  for(const label of ['分類','対象R','的中点','仮想回収率']){const th=document.createElement('th');th.textContent=label;th.style.padding='6px 3px';head.append(th);}
  t.append(head);
  for(const [key,name] of Object.entries(labels)){
   const x=d.strategies?.[key];if(!x)continue;
   const tr=document.createElement('tr');
   for(const value of [name,String(x.races),String(x.hits),x.roiPercent===null?'—':x.roiPercent.toFixed(2)+'%']){const td=document.createElement('td');td.textContent=value;td.style.cssText='padding:7px 3px;border-top:1px solid var(--line)';tr.append(td);}
   t.append(tr);
  }
  table.replaceChildren(t);
  const note=document.createElement('p');note.className='tiny muted';note.textContent='表の全購入（基準）は選別AIと同じ特徴量完備レースだけ。上の全体基準とは母集団が異なるため直接比較不可。全て既存v13の仮想成績で独立学習AIではありません。少数レースの好成績は未検証です。';table.append(note);
 }).catch(e=>{status.textContent='ランキングを表示できません：'+e.message;});
})();

/* Experimental pre-race screening. Read-only; never modifies v13 or local records.
   Heuristic thresholds are unvalidated, NOT probability or expected value. */
(function setupSelectiveLab(){
 const dateEl=$('selectiveDate'),filter=$('selectiveFilter'),button=$('selectiveLoad'),status=$('selectiveStatus'),host=$('selectiveResults');
 if(!dateEl||!filter||!button||!status||!host)return;
 dateEl.value=jstDay();
 let races=[];
 function assess(r){
  const f=r.features||{},lanes=[1,2,3,4,5,6].map(n=>f[String(n)]||{});
  const rates=lanes.map(x=>Number(x.national_win_rate));
  const valid=rates.every(x=>Number.isFinite(x)&&x>0);
  const pre=r.predictionPhase==='before'&&r.cutoff&&r.capturedAt&&Date.parse(r.capturedAt)<Date.parse(String(r.cutoff).replace(' ','T')+'+09:00');
  if(!pre||!valid)return {candidate:false,reason:'締切前データ・選手情報が不足'};
  const inner=rates[0],challengers=Math.max(...rates.slice(1,4));
  const motor=lanes.slice(1,4).some(x=>Number(x.motor_top_2_percent)>=40);
  const competitive=challengers>=inner+0.5;
  const candidate=competitive||motor;
  // 穴の分類は配当倍率ではなく事前特徴量の仮説。実オッズがないので中穴・大穴を確定できない。
  const outerStrong=lanes.slice(3).some((x,i)=>rates[i+3]>=Math.max(4.5,inner-0.5)&&Number(x.motor_top_2_percent)>=35);
  const innerWeak=inner<5.0;
  const long=outerStrong&&innerWeak;
  const medium=!long&&(competitive||motor);
  const kind=long?'long':medium?'medium':'none';
  const reason=long?'4〜6号艇に勝率・モーターが一定水準以上の選手がおり、1号艇の勝率が低め':medium?(competitive?'2〜4号艇の全国勝率が1号艇を上回る':'2〜4号艇にモーター2連率40%以上'):'事前の波乱条件に該当せず';
  return {candidate:candidate||long,kind,reason};
 }
 function render(){
  host.replaceChildren();
  const all=races.map(r=>({r,a:assess(r)}));
  const selected=all.filter(x=>filter.value==='all'||(filter.value==='candidate'?x.a.candidate:filter.value==='medium'?x.a.kind==='medium':filter.value==='long'?x.a.kind==='long':!x.a.candidate));
  const count=all.filter(x=>x.a.candidate).length,medium=all.filter(x=>x.a.kind==='medium').length,long=all.filter(x=>x.a.kind==='long').length;
  const info=document.createElement('div');info.className='status';info.textContent='波乱検証候補 '+count+' / '+all.length+'レース（中穴仮説 '+medium+'・大穴仮説 '+long+'）／ 見送り・保留 '+(all.length-count)+' ／ 実オッズ・期待値未取得';host.append(info);
  // Fair comparison: settled, genuinely pre-cutoff snapshots only. No outcome in selection.
  const eligible=all.filter(x=>x.r.result&&x.r.predictionPhase==='before'&&x.r.capturedAt&&x.r.cutoff&&Date.parse(x.r.capturedAt)<Date.parse(String(x.r.cutoff).replace(' ','T')+'+09:00'));
  const tally=items=>items.reduce((v,x)=>{
   const bets=Array.isArray(x.r.result.picks)?x.r.result.picks:[];
   const stake=bets.reduce((sum,p)=>sum+(Number(p.stake)||0),0);
   const payout=bets.reduce((sum,p)=>sum+(Number(p.payout)||0),0);
   if(stake>0){v.races++;v.stake+=stake;v.payout+=payout;v.hits+=bets.filter(p=>p.hit).length;}
   return v;
  },{races:0,stake:0,payout:0,hits:0});
  const base=tally(eligible),picked=tally(eligible.filter(x=>x.a.candidate));
  const roi=x=>x.stake?(100*x.payout/x.stake).toFixed(1)+'%':'—';
  const compare=document.createElement('div');compare.className='card';compare.style.marginTop='10px';
  const heading=document.createElement('strong');heading.textContent='📊 事後検証｜全購入 vs 波乱候補のみ';compare.append(heading);
  const lines=document.createElement('div');lines.className='status';lines.style.marginTop='7px';
  lines.textContent='全購入：'+base.races+'R・的中 '+base.hits+'点・仮想回収率 '+roi(base)+'（'+yen(base.payout)+' / '+yen(base.stake)+'）\n波乱候補：'+picked.races+'R・的中 '+picked.hits+'点・仮想回収率 '+roi(picked)+'（'+yen(picked.payout)+' / '+yen(picked.stake)+'）';
  lines.style.whiteSpace='pre-line';compare.append(lines);
  const caution=document.createElement('p');caution.className='tiny muted';caution.textContent='確定済み・締切前保存のレースのみ集計。買い目は両群とも既存v13の各5点。未確定レースは除外。選別閾値は過去データで独立検証されておらず、この比較は実運用成績や将来の収益性を示しません。';compare.append(caution);host.append(compare);
  if(!selected.length){const empty=document.createElement('p');empty.className='status';empty.textContent='該当するレースはありません。';host.append(empty);}
  selected.forEach(({r,a})=>{
   const details=document.createElement('details');details.style.cssText='padding:11px 0;border-bottom:1px solid var(--line)';
   const summary=document.createElement('summary');summary.style.cssText='cursor:pointer;font-weight:700';
   summary.textContent=(a.kind==='long'?'💎 大穴仮説':a.kind==='medium'?'🎯 中穴仮説':a.candidate?'🌊 検証候補':'🔴 見送り・保留')+' ｜ '+(STADIUMS[Number(r.venue)]||'場'+r.venue)+' '+r.race+'R';
   details.append(summary);
   const reason=document.createElement('div');reason.className='status';reason.style.marginTop='7px';reason.textContent='事前判定理由：'+a.reason+'。穴の種類は払戻倍率ではなく特徴量による仮分類。実オッズなし／期待値不明／購入推奨なし。';details.append(reason);
   const picks=document.createElement('div');picks.className='tiny muted';picks.style.marginTop='5px';picks.textContent='保存済みv13買い目（参考）：'+(r.picks||[]).map(p=>p.pick).join('、');details.append(picks);
   if(r.result){const result=document.createElement('div');result.className='status';result.textContent='事後検証用：仮想払戻 '+yen(r.result.payout)+'（この結果は事前判定に使用していません）';details.append(result);}
   host.append(details);
  });
 }
 async function load(){
  const date=dateEl.value;if(!/^\d{4}-\d{2}-\d{2}$/.test(date)){status.textContent='開催日を指定してね。';return;}
  button.disabled=true;host.replaceChildren();status.textContent='事前特徴量を確認中…';
  try{
   const res=await fetch('./data/auto/'+date+'.json?ts='+Date.now(),{cache:'no-store'});
   if(!res.ok)throw Error(res.status===404?'保存済み予想なし':'HTTP '+res.status);
   const doc=await res.json();if(!Array.isArray(doc.races))throw Error('データ形式が不正');
   races=doc.races;status.textContent=date+' ｜ 暫定ルールによる試験判定。閾値の精度・回収率は未検証。';
   render();
  }catch(e){races=[];status.textContent='取得できません：'+e.message;}
  finally{button.disabled=false;}
 }
 button.addEventListener('click',load);filter.addEventListener('change',render);load();
})();
