import assert from 'node:assert/strict';
import {test} from 'node:test';
import {validateWeeklyMacd} from '../weekly-macd-validation.mjs';

const DAY=86400000, START='2026-04-13', END='2026-12-06';
const time=s=>Date.parse(s+'T00:00:00Z');
const day=n=>new Date(n).toISOString().slice(0,10);
function fixture(skip=[]){
  const officialSessions=[];
  for(let n=time(START);n<=time(END);n+=DAY){
    const w=new Date(n).getUTCDay(),d=day(n);
    if(w>=1&&w<=5&&!skip.includes(d))officialSessions.push(d);
  }
  const rows=officialSessions.map(d=>{
    const i=Math.floor((time(d)-time(START))/(7*DAY)),c=100+i;
    return {symbol:'3264',trading_date:d,o:c,H:c,L:c,c};
  });
  return {symbol:'3264',rows,officialSessions,calendarFrom:START,calendarThrough:END,asOf:'2026-12-07'};
}

test('34 successive fully covered completed weeks activate first MACD',()=>{
  const r=validateWeeklyMacd(fixture());
  assert.equal(r.ok,true);
  assert.equal(r.completedWeeks,34);
  assert.equal(r.sessionCount,170);
  assert.equal(r.lastClose,133);
  assert.equal(r.dif,7);
  assert.equal(r.signal,7);
  assert.equal(r.histogram,0);
});
test('33 weeks, or an uncertified calendar boundary, cannot output MACD',()=>{
  const p=fixture();
  p.calendarFrom='2026-04-20';
  p.officialSessions=p.officialSessions.filter(d=>d>=p.calendarFrom);
  p.rows=p.rows.filter(r=>r.trading_date>=p.calendarFrom);
  const r=validateWeeklyMacd(p);
  assert.equal(r.reason,'calendar_not_covering_34_weeks');
  assert.ok(!Object.hasOwn(r,'dif'));
  assert.equal(validateWeeklyMacd({...fixture(),calendarThrough:'2026-12-04'}).ok,false);
});
test('known Monday holiday is not a missing candle, even at the window start',()=>{
  const r=validateWeeklyMacd(fixture(['2026-04-13','2026-07-10']));
  assert.equal(r.ok,true);
  assert.equal(r.sessionCount,168);
});
test('finished week missing one trading day cannot warm up',()=>{
  const p=fixture();
  p.rows=p.rows.filter(r=>r.trading_date!=='2026-12-01');
  const r=validateWeeklyMacd(p);
  assert.equal(r.reason,'missing_stock_sessions');
  assert.deepEqual(r.missing,['2026-12-01']);
  assert.ok(!Object.hasOwn(r,'histogram'));
});
test('an entire missing week is never skipped to continue an EMA from older candles',()=>{
  const p=fixture();
  p.rows=p.rows.filter(r=>r.trading_date<'2026-08-03'||r.trading_date>'2026-08-07');
  const earlier=Array.from({length:5},(_,i)=>day(time('2026-04-06')+i*DAY));
  p.calendarFrom='2026-04-06';
  p.officialSessions.unshift(...earlier);
  p.rows.unshift(...earlier.map(trading_date=>({symbol:'3264',trading_date,o:99,H:99,L:99,c:99})));
  const r=validateWeeklyMacd(p);
  assert.equal(r.reason,'missing_stock_sessions');
  assert.equal(r.missing.length,5);
  assert.ok(!Object.hasOwn(r,'signal'));
});
test('ongoing week never qualifies and does not change completed MACD between runs',()=>{
  const p=fixture();
  assert.equal(validateWeeklyMacd({...p,asOf:'2026-12-05'}).ok,false); // Fri close does not finish Taipei calendar week.
  const r=validateWeeklyMacd(p);
  const newer={...p,asOf:'2026-12-09',calendarThrough:'2026-12-09',
                officialSessions:[...p.officialSessions,'2026-12-07'],
                rows:[...p.rows,{symbol:'3264',trading_date:'2026-12-07',o:1000,H:1000,L:1000,c:1000}]};
  assert.deepEqual(validateWeeklyMacd(newer),r);
});
test('duplicates are rejected from either source, even when identical',()=>{
  const p=fixture();
  assert.equal(validateWeeklyMacd({...p,rows:[...p.rows,p.rows[0]]}).reason,'duplicate_stock_session');
  assert.equal(validateWeeklyMacd({...p,officialSessions:[...p.officialSessions,p.officialSessions[0]]}).reason,'duplicate_official_session');
});
test('wrong symbol, invalid OHLC and off-calendar day fail closed',()=>{
  const p=fixture();
  assert.equal(validateWeeklyMacd({...p,rows:[{...p.rows[0],symbol:'2330'},...p.rows.slice(1)]}).reason,'symbol_mismatch');
  assert.equal(validateWeeklyMacd({...p,rows:[{...p.rows[0],H:1},...p.rows.slice(1)]}).reason,'invalid_stock_ohlc');
  assert.equal(validateWeeklyMacd({...p,rows:[...p.rows,{...p.rows[0],trading_date:'2026-04-18'}]}).reason,'unexpected_stock_session');
});
test('does not start an EMA across an empty expected-session week',()=>{
  const p=fixture(['2026-08-03','2026-08-04','2026-08-05','2026-08-06','2026-08-07']);
  assert.equal(validateWeeklyMacd(p).reason,'empty_official_week');
});
