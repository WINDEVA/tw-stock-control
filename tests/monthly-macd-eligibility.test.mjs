import assert from 'node:assert/strict';
import {test} from 'node:test';
import {monthlyMacdEligibility as ready} from '../monthly-macd-eligibility.mjs';

function fixture(market='TPEx'){
 const symbol=market==='TPEx'?'3264':'2330',calendars=[],closes=[];
 const tw='https://www.twse.com.tw/rwd/zh/afterTrading/',otc='https://www.tpex.org.tw/www/zh-tw/afterTrading/';
 for(let i=34;i>0;i--){
   const m=new Date(Date.UTC(2026,11-i,1)),y=m.getUTCFullYear(),n=m.getUTCMonth()+1;
   const month=m.toISOString().slice(0,7),from=month+'-01',last=new Date(Date.UTC(y,n,0)),through=last.toISOString().slice(0,10);
   const dates=[];
   for(let d=new Date(m);d<=last;d.setUTCDate(d.getUTCDate()+1)){
     if(d.getUTCDay()>=1&&d.getUTCDay()<=5)dates.push(d.toISOString().slice(0,10));
   }
   const q=market==='TPEx'?from.replaceAll('-','%2F'):from.replaceAll('-','');
   calendars.push({market,month,from,through,verifiedAt:'2026-12-07T02:00:00Z',sessions:dates,sourceUrl:market==='TPEx'?
       otc+'tradingIndex?date='+q+'&response=json':tw+'FMTQIK?date='+q+'&response=json'});
   closes.push({symbol,market,tradingDate:dates.at(-1),close:100+i,basis:'raw_daily_close',sourceUrl:market==='TPEx'?
       otc+'tradingStock?date='+q+'&code='+symbol+'&response=json':tw+'STOCK_DAY?date='+q+'&stockNo='+symbol+'&response=json'});
 }
 return {symbol,market,asOf:'2026-12-07',calendars,closes};
}
test('both markets require a contiguous 34-month verified series',()=>{
 for(const m of ['TPEx','TWSE']){
  const p=fixture(m);
  const r=ready(p);
  assert.equal(r.ok,true);assert.equal(r.completedMonths,34);assert.equal(r.openMonth,'2026-12');
  assert.equal(r.series[0].month,p.calendars[0].month);assert.equal(r.series.at(-1).finalSession,'2026-11-30');
  p.calendars.shift();
  assert.equal(ready(p).reason,'missing_calendar_month');
 }
});
test('ignores open-month data regardless of available December candles',()=>{
 const p=fixture(),old=ready(p);
 const latest=p.calendars.at(-1);
 p.calendars.push({...latest,month:'2026-12',from:'2026-12-01',through:'2026-12-31'});
 p.closes.push({...p.closes.at(-1),tradingDate:'2026-12-01',close:175});
 assert.deepEqual(ready(p),old);
});
test('missing calendar month cannot be skipped to pull an earlier month',()=>{
 const p=fixture();
 const removed=p.calendars.splice(10,1)[0];
 p.calendars.unshift({...p.calendars[0],month:'2024-01'});
 const r=ready(p);
 assert.equal(r.reason,'missing_calendar_month');assert.equal(r.month,removed.month);
 assert.equal(Object.hasOwn(r,'series'),false);
});
test('rejects incomplete coverage, time travel, duplicate or wrong official session',()=>{
 const p=fixture();
 const last=p.calendars.at(-1);
 assert.equal(ready({...p,calendars:[...p.calendars,last]}).reason,'duplicate_calendar_month');
 const c=[...p.calendars.slice(0,-1)];
 for(const patch of [{through:'2026-11-29'},{verifiedAt:'2026-11-30T02:00:00Z'},{verifiedAt:'2026-12-09T02:00:00Z'},{market:'TWSE'}]){
    assert.equal(ready({...p,calendars:[...c,{...last,...patch}]}).ok,false);
 }
 assert.equal(ready({...p,calendars:[...c,{...last,sessions:[...last.sessions,'2026-11-30']}]}).reason,'invalid_calendar_session');
});
test('uses actual last session when calendar end is closed; never substitutes prior close',()=>{
 const p=fixture();
 const c=p.calendars.at(-1);
 c.sessions=c.sessions.filter(d=>d!=='2026-11-30');
 const expected=c.sessions.at(-1);
 p.closes.at(-1).tradingDate=expected;
 assert.equal(ready(p).series.at(-1).finalSession,expected);
 p.closes.at(-1).tradingDate=c.sessions.at(-2);
 assert.equal(ready(p).reason,'close_not_final_session');
 assert.equal(ready({...p,closes:p.closes.slice(0,-1)}).reason,'missing_final_close');
});
test('rejects monthly averages, imputed and nonpositive closes, mismatched symbol/source',()=>{
 const p=fixture('TWSE');
 const tail=p.closes.at(-1);
 for(const patch of [{basis:'monthly_average',close:2188.71},{basis:'previous_close'},{close:null},{close:0},{close:Infinity},{symbol:'3264'},
   {sourceUrl:tail.sourceUrl.replace('STOCK_DAY','FMSRFK')},{sourceUrl:tail.sourceUrl.replace('stockNo=2330','stockNo=2317')},
   {sourceUrl:tail.sourceUrl.replace('date=20261101','date=20261001')}])assert.equal(ready({...p,closes:[...p.closes.slice(0,-1),{...tail,...patch}]}).ok,false);
 assert.equal(ready({...p,closes:[...p.closes,tail]}).reason,'duplicate_month_close');
});
test('keeps independently verified October and November 3264 terminal closes',()=>{
 const p=fixture();
 for(const [i,date,close] of [[-2,'2026-10-30',220.5],[-1,'2026-11-30',164]]){
   const row=p.closes.at(i);
   assert.equal(row.tradingDate,date);row.close=close;
 }
 const r=ready(p);
 assert.deepEqual(r.series.slice(-2).map(x=>[x.finalSession,x.close]),[['2026-10-30',220.5],['2026-11-30',164]]);
});
