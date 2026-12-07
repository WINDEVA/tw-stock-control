// Offline V1.5 acceptance fixtures. All symbols, dates, quotes, fees and thresholds are synthetic.
// Run: node --test tests/v15_synthetic_readiness.test.mjs
// This is a specification executable, not live eligibility logic, a backtest, or a performance report.
import {test} from 'node:test';
import assert from 'node:assert/strict';

function time(s) {
  if(typeof s!=='string'||!/^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$/.test(s))return null;
  const ms=Date.parse(s), day=Date.parse(s.slice(0,10)+'T00:00:00Z');
  return Number.isFinite(ms)&&Number.isFinite(day)&&new Date(day).toISOString().slice(0,10)===s.slice(0,10)?ms:null;
}
const elapsed=(a,b)=>time(a)!==null&&time(b)!==null&&time(a)<=time(b);
const taipeiDay=s=>new Date(time(s)+8*60*60*1000).toISOString().slice(0,10);
const ordinarySession=(t,marketOpen,sessionOpen,sessionClose)=>{
  if(!marketOpen||![t,sessionOpen,sessionClose].every(x=>time(x)!==null))return false;
  return taipeiDay(t)===taipeiDay(sessionOpen)&&elapsed(sessionOpen,t)&&time(t)<time(sessionClose);
};
const knownAt=(x,asOf)=>elapsed(x.publicAt,asOf);
const actionFactor=(x,asOf)=>{
  if(!x.coverageCertified||!knownAt(x,asOf)||!elapsed(x.effectiveAt,asOf))return null;
  const p=x.officialPrior,r=x.officialReference;
  return Number.isFinite(p)&&p>0&&Number.isFinite(r)&&r>0?r/p:null;
};
// A correction may supply a new version, but can never rewrite an earlier as-of snapshot.
const pointInTime=(rows,asOf)=>rows.filter(x=>knownAt(x,asOf)).sort((a,b)=>time(b.publicAt)-time(a.publicAt))[0]?.value??null;
const activeIds=(rows,day,market)=>rows.filter(x=>x.market===market&&x.from<=day&&(!x.to||day<x.to)).map(x=>x.id);
const canTrain=(x,holdout)=>time(x.signalAt)!==null&&time(x.labelThrough)!==null&&time(holdout)!==null&&time(x.signalAt)<time(holdout)&&time(x.labelThrough)<time(holdout);
// A daily high/low touching a limit is not affirmative execution evidence.
function fill(x,asOf){
  if(!ordinarySession(asOf,x.marketOpen===true,x.sessionOpen,x.sessionClose)||x.halted!==false||x.executionConfirmed!==true)return null;
  const b=x.rawBar;
  if(!b||![b.open,b.high,b.low,b.close,b.volume].every(v=>Number.isFinite(v)&&v>0)||b.low>Math.min(b.open,b.close)||b.high<Math.max(b.open,b.close))return null;
  if(typeof x.reference!=='number'||!Number.isFinite(x.reference)||x.reference<=0||!['buy','sell'].includes(x.side)||!Number.isFinite(x.slippage)||x.slippage<0||x.slippage>=1)return null;
  return x.reference*(1+(x.side==='buy'?1:-1)*x.slippage);
}
const gross=(entry,exit)=>exit/entry-1;
const net=(entry,exit,buyFee,sellFee,tax)=>exit*(1-sellFee-tax)/(entry*(1+buyFee))-1;
const excursions=(entry,high,low)=>({mae:Math.min(0,low/entry-1),mfe:Math.max(0,high/entry-1)});
const ratio=(a,b)=>b? a/b:null;
const metrics=rows=>{
  const eligible=rows.filter(x=>x.eligible&&typeof x.opportunity==='boolean');
  const signals=eligible.filter(x=>x.signal);
  const opportunities=eligible.filter(x=>x.opportunity);
  return {falseBreakout:ratio(signals.filter(x=>!x.opportunity).length,signals.length),
    missed:ratio(opportunities.filter(x=>!x.signal).length,opportunities.length)};
};
const ASOF='2030-01-10T09:05:00+08:00';
const SESSION={marketOpen:true,sessionOpen:'2030-01-10T09:00:00+08:00',sessionClose:'2030-01-10T13:30:00+08:00'};
const E={publicAt:'2030-01-09T15:30:00+08:00',effectiveAt:SESSION.sessionOpen,officialReference:25,officialPrior:100,coverageCertified:true};
const ORDER={...SESSION,rawBar:{open:100,high:101,low:99,close:100,volume:5000},halted:false,executionConfirmed:true,reference:100,side:'buy',slippage:0.002};
const nearly=(n,m)=>assert.ok(Math.abs(n-m)<1e-12,`expected ${n} near ${m}`);

test('as-of: later facts, corrections, absent and invalid publication times stay out',()=>{
  const rows=[{publicAt:'2030-01-10T01:04:00Z',value:1},{publicAt:'2030-01-10T09:06:00+08:00',value:2},
    {publicAt:'2030-01-10',value:3},{publicAt:null,value:4},{publicAt:'2030-02-30T09:00:00+08:00',value:5}];
  assert.equal(pointInTime(rows,ASOF),1);
  assert.equal(pointInTime(rows,'2030-01-10T09:06:00+08:00'),2);
  assert.equal(pointInTime(rows,'2030-01-09'),null);
});
test('Taipei session: closing boundary, before-open and closure all block execution',()=>{
  const {sessionOpen:o,sessionClose:c}=SESSION;
  assert.equal(ordinarySession('2030-01-10T01:05:00Z',true,o,c),true);
  assert.equal(ordinarySession('2030-01-10T08:59:59+08:00',true,o,c),false);
  assert.equal(ordinarySession(c,true,o,c),false);
  assert.equal(ordinarySession(ASOF,false,o,c),false);
});
test('listing history: retirement keeps historical identity, not a replacement security',()=>{
  const u=[{id:'synthetic-original',market:'OTC',from:'2029-02-01',to:'2030-01-10'},{id:'synthetic-successor',market:'OTC',from:'2030-01-10'}];
  assert.deepEqual(activeIds(u,'2030-01-09','OTC'),['synthetic-original']);
  assert.deepEqual(activeIds(u,'2030-01-10','OTC'),['synthetic-successor']);
});
test('market transfer: one identity, half-open assignments, no lookback relabeling',()=>{
  const u=[{id:'synthetic-x',market:'OTC',from:'2029-02-01',to:'2030-01-10'},{id:'synthetic-x',market:'LISTED',from:'2030-01-10'}];
  assert.deepEqual(activeIds(u,'2030-01-09','LISTED'),[]);
  assert.deepEqual(activeIds(u,'2030-01-09','OTC'),['synthetic-x']);
  assert.deepEqual(activeIds(u,'2030-01-10','OTC'),[]);
  assert.deepEqual(activeIds(u,'2030-01-10','LISTED'),['synthetic-x']);
});
test('split: use source prices only after it is both public and effective; do not mutate raw prices',()=>{
  assert.equal(actionFactor({...E,publicAt:'2030-01-10T09:06:00+08:00'},ASOF),null);
  assert.equal(actionFactor({...E,effectiveAt:'2030-01-11T09:00:00+08:00'},ASOF),null);
  assert.equal(actionFactor({...E,publicAt:'2030-01-09'},ASOF),null);
  assert.equal(actionFactor({...E,coverageCertified:false},ASOF),null);
  assert.equal(actionFactor({...E,officialReference:0},ASOF),null);
  const raw=Object.freeze({close:100}),f=actionFactor({...E,executionTick:25.10},ASOF);
  assert.equal(f,0.25);
  assert.equal(raw.close*f,25);
  assert.equal(raw.close,100);
});
test('validation folds purge labels overlapping the held-out period',()=>{
  const cutoff='2030-02-01T09:00:00+08:00',signalAt='2030-01-29T09:00:00+08:00';
  assert.equal(canTrain({signalAt,labelThrough:'2030-01-31T13:30:00+08:00'},cutoff),true);
  assert.equal(canTrain({signalAt,labelThrough:cutoff},cutoff),false);
  assert.equal(canTrain({signalAt,labelThrough:'2030-02-04T13:30:00+08:00'},cutoff),false);
});
test('no fills for missing evidence, no tradable bars, price-only touches or halts',()=>{
  assert.equal(fill({...ORDER,rawBar:null},ASOF),null);
  assert.equal(fill({...ORDER,rawBar:{...ORDER.rawBar,close:null}},ASOF),null);
  assert.equal(fill({...ORDER,rawBar:{...ORDER.rawBar,volume:0}},ASOF),null);
  assert.equal(fill({...ORDER,executionConfirmed:false},ASOF),null);
  assert.equal(fill({...ORDER,halted:true},ASOF),null);
  assert.equal(fill({...ORDER,marketOpen:false},ASOF),null);
  assert.equal(fill({...ORDER,reference:NaN},ASOF),null);
});
test('slippage is adverse on both legs and round-trip costs use the correct side',()=>{
  nearly(fill(ORDER,ASOF),100.2);
  nearly(fill({...ORDER,side:'sell',reference:102},ASOF),101.796);
  const e=fill(ORDER,ASOF),x=fill({...ORDER,side:'sell',reference:102},ASOF);
  const expected=(101.796-101.796*.004-100.2-100.2*.001)/(100.2+100.2*.001);
  nearly(net(e,x,.001,.001,.003),expected);
  assert.ok(net(e,x,.001,.001,.003)<gross(e,x));
});
test('excursions are measured from entry and separately signed',()=>{
  const x=excursions(100,105,97);
  nearly(x.mae,-.03);nearly(x.mfe,.05);
  assert.equal(excursions(100,103,102).mae,0);
});
test('false-breakout and miss denominators differ; unlabeled and invalid samples stay excluded',()=>{
  const ds=[{signal:true,opportunity:false},{signal:true,opportunity:true},{signal:false,opportunity:true},
    {signal:false,opportunity:true},{signal:false,opportunity:false},{signal:true,opportunity:null}].map(x=>({...x,eligible:true}));
  ds.push({signal:true,opportunity:true,eligible:false});
  assert.deepEqual(metrics(ds),{falseBreakout:1/2,missed:2/3});
  assert.deepEqual(metrics([]),{falseBreakout:null,missed:null});
});
