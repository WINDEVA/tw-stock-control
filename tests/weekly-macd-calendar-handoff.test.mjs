import assert from 'node:assert/strict';
import {test} from 'node:test';
import {evaluateWeeklyMacdHandoff as evaluate} from '../weekly-macd-calendar-handoff.mjs';

const DAY=86400000,stamp=s=>Date.parse(s+'T00:00:00Z'),day=n=>new Date(n).toISOString().slice(0,10);
const START='2026-04-13',END='2026-12-06',ASOF='2026-12-07';
const holiday='2026-04-13';
const tc='https://www.tpex.org.tw/www/zh-tw/afterTrading/tradingIndex';
const tw='https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK';
function fixture(market='TPEx'){
  const bags=new Map(),rows=[];
  for(let n=stamp(START);n<=stamp(END);n+=DAY){
    const d=day(n),month=d.slice(0,7),weekDay=new Date(n).getUTCDay();
    if(!bags.has(month)){
      const q=market==='TPEx'?month.replace('-','%2F')+'%2F01':month.replace('-','')+'01';
      const path=market==='TPEx'?tc:tw;
      bags.set(month,{market,from:d,through:d,verifiedAt:'2026-12-07T02:00:00Z',sourceUrl:path+'?response=json&date='+q,sessions:[]});
    }
    const s=bags.get(month);
    s.through=d;
    if(weekDay!==0&&weekDay!==6&&d!==holiday){
      const p=100+Math.floor((n-stamp(START))/(7*DAY));
      s.sessions.push(d);
      rows.push({symbol:'3264',market,trading_date:d,o:p,H:p,L:p,c:p});
    }
  }
  return {symbol:'3264',market,rows,asOf:ASOF,calendar:{schemaVersion:1,market,segments:[...bags.values()]}};
}
test('matches verified market and 34 completed weeks, with official holiday',()=>{
  for(const market of ['TPEx','TWSE']){
    const r=evaluate(fixture(market));
    assert.equal(r.ok,true);
    assert.equal(r.market,market);
    assert.equal(r.completedWeeks,34);
    assert.equal(r.sessionCount,169);
    assert.deepEqual([r.dif,r.signal,r.histogram],[7,7,0]);
  }
});
test('unverified calendar or mismatched market fails before calculation',()=>{
  const p=fixture();
  assert.equal(evaluate(null).reason,'invalid_input');
  assert.equal(evaluate({...p,calendar:undefined}).reason,'unverified_calendar');
  p.calendar.schemaVersion=2;
  assert.equal(evaluate(p).reason,'unverified_calendar');
  p.calendar.schemaVersion=1;
  p.calendar.market='TWSE';
  assert.equal(evaluate(p).reason,'calendar_market_mismatch');
  p.calendar.market='TPEx';
  p.calendar.segments[0].market='TWSE';
  assert.equal(evaluate(p).reason,'calendar_market_mismatch');
  p.calendar.segments[0].market='TPEx';
  p.rows[0].market='TWSE';
  assert.equal(evaluate(p).reason,'stock_market_mismatch');
});
test('source must match official origin/report/month and not impersonators',()=>{
  const p=fixture(),s=p.calendar.segments[0];
  for(const sourceUrl of [tw+'?response=json&date=20260401',
    tc.replace('tpex.org.tw','tpex.org.tw.example.com')+'?response=json&date=2026%2F04%2F01',
    tc+'?response=json&date=2026%2F03%2F01',tc+'?response=json&date=2026%2F04%2F31',
    tc+'?response=json&date=2026%2F04%2F01&date=2026%2F04%2F01']){
    s.sourceUrl=sourceUrl;
    assert.equal(evaluate(p).reason,'invalid_calendar_source');
  }
});
test('reported intervals need real trusted verification dates on the Taipei calendar',()=>{
  const p=fixture(),s=p.calendar.segments.at(-1);
  for(const verifiedAt of ['2026-12-05T13:00:00Z','2026-12-07T16:00:00Z','2026-11-31T06:15:09Z','2026-12-07T24:00:00Z',null]){
    s.verifiedAt=verifiedAt;
    assert.equal(evaluate(p).reason,'unverified_calendar_segment');
  }
  s.verifiedAt='2026-12-06T16:00:00Z';
  assert.equal(evaluate(p).ok,true);
});
test('rejects internal coverage gap, end coverage short, or out-of-range dates',()=>{
  const p=fixture();
  p.calendar.segments.splice(2,1);
  assert.equal(evaluate(p).reason,'calendar_segments_not_contiguous');
  const q=fixture();
  q.calendar.segments.at(-1).through='2026-12-05';
  assert.equal(evaluate(q).reason,'calendar_not_covering_34_weeks');
  const r=fixture();
  r.calendar.segments[0].sessions.push('2026-05-01');
  assert.equal(evaluate(r).reason,'invalid_calendar_session');
});
test('completed week missing a scheduled daily candle does not output MACD',()=>{
  const p=fixture();
  p.rows=p.rows.filter(r=>r.trading_date!=='2026-11-30');
  const r=evaluate(p);
  assert.equal(r.reason,'missing_stock_sessions');
  assert.deepEqual(r.missing,['2026-11-30']);
  assert.equal(Object.hasOwn(r,'histogram'),false);
});
test('does not use this week even if official data and raw closes are available',()=>{
  const p=fixture(),old=evaluate(p);
  p.asOf='2026-12-08';
  const s=p.calendar.segments.at(-1);
  s.through='2026-12-07';
  s.sessions.push('2026-12-07');
  p.rows.push({symbol:'3264',market:'TPEx',trading_date:'2026-12-07',o:500,H:500,L:500,c:500});
  assert.deepEqual(evaluate(p),old);
});
