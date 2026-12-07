import test from 'node:test';
import assert from 'node:assert/strict';
import {periodCandles,taipeiDay,shareVolume} from '../period-candles.mjs';
const tpex='https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date=2026%2F12%2F02&response=json';
const row=(trading_date,o,H,L,c,volume=1000,source_url=tpex)=>({trading_date,o,H,L,c,volume,source_url});

test('sorts daily bars before aggregating OHLC and confirmed shares',()=>{
  const r=periodCandles([row('2026-12-04',13,16,12,14,20),row('2026-11-30',10,12,9,11,50),row('2026-12-02',11,15,10,13,30)],'week','2026-12-07');
  assert.equal(r.length,1);
  const {o,H,L,c,volume,first,last,sessions,ongoing,start,end}=r[0];
  assert.deepEqual([o,H,L,c,volume,first,last,sessions,ongoing,start,end],[10,16,9,14,100,'2026-11-30','2026-12-04',3,false,'2026-11-30','2026-12-06']);
});
test('monthly bars do not cross a month cutoff even within the same week',()=>{
  const raw=[row('2026-11-30',10,12,9,11),row('2026-12-01',13,16,12,14)];
  assert.deepEqual(periodCandles(raw,'month','2026-12-02').map(r=>[r.start,r.end,r.ongoing]),[
    ['2026-11-01','2026-11-30',false],['2026-12-01','2026-12-31',true]
  ]);
  assert.equal(periodCandles(raw,'week','2026-12-02').length,1);
});
test('Taipei day and cross-year weeks do not depend on browser timezone',()=>{
  assert.equal(taipeiDay(new Date('2026-12-31T16:01:00Z')),'2027-01-01');
  const [r]=periodCandles([row('2026-12-31',10,12,9,11),row('2027-01-01',13,16,12,14)],'week','2027-01-01');
  assert.deepEqual([r.start,r.end,r.ongoing,r.sessions],['2026-12-28','2027-01-03',true,2]);
});
test('never interpolates missing/no-trade periods or ingests future or invalid days',()=>{
  const r=periodCandles([row('2026-10-20',10,12,9,11),row('2026-11-31',10,12,9,11),row('2026-12-03',10,12,9,11),row('2026-12-09',10,12,9,11),row('2026-12-02',10,3,1,2)],'month','2026-12-04');
  assert.deepEqual(r.map(b=>[b.start,b.sessions,b.windowStart]),[['2026-10-01',1,true],['2026-12-01',1,false]]);
});
test('unverified unit, missing volume, fractional or overflow do not become zero',()=>{
  assert.equal(shareVolume(row('2026-12-01',1,2,1,2,0)),0);
  assert.equal(shareVolume(row('2026-12-01',1,2,1,2,1.5)),null);
  assert.equal(shareVolume(row('2026-12-01',1,2,1,2,1,'https://www.tpex.org.tw.invalid/www/zh-tw/afterTrading/dailyQuotes')),null);
  const [r]=periodCandles([row('2026-12-01',1,2,1,2,100,tpex),row('2026-12-02',2,3,2,3,null,tpex)],'week','2026-12-04');
  assert.equal(r.volume,null);
  const [z]=periodCandles([row('2026-12-01',1,2,1,2,Number.MAX_SAFE_INTEGER,tpex),row('2026-12-02',2,3,2,3,1,tpex)],'week','2026-12-04');
  assert.equal(z.volume,null);
});
test('rejects ambiguous duplicate sessions and keeps unrelated periods',()=>{
  assert.equal(periodCandles([row('2026-12-01',1,2,1,2),row('2026-12-01',1,2,1,2),row('2026-12-08',1,2,1,2)],'week','2026-12-10').length,1);
});
test('a Sunday period closes only once Taipei reaches Monday',()=>{
  const rows=[row('2026-12-04',1,2,1,2)];
  assert.equal(periodCandles(rows,'week','2026-12-06')[0].ongoing,true);
  assert.equal(periodCandles(rows,'week','2026-12-07')[0].ongoing,false);
});
