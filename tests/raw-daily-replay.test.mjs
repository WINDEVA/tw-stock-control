import test from 'node:test';
import assert from 'node:assert/strict';
import { replayDailyBars } from '../raw-daily-replay.mjs';
const raw = (trading_date, close, more={}) => ({
  symbol:'2330', trading_date, open:'9.50', high:'14', low:'9', close, volume:'12000', ...more,
});
const opts = (step, more={}) => ({
  symbol:'2330', firstSession:'2026-12-01', asOfTaipeiDate:'2026-12-07', latestCompletedSession:'2026-12-04', step, ...more,
});
test('step 0 does not expose a candle, time, count, or performance', () => {
  const r=replayDailyBars([raw('2026-12-02',10)],opts(0));
  assert.deepEqual(r.bars,[]);
  assert.equal(r.last_visible_session,null);
  assert.equal(r.displayed_step,0);
  assert.deepEqual(Object.keys(r).sort(),[
    'bars','displayed_step','historical_availability_verified','interval','last_visible_session','price_basis','symbol',
  ]);
});
test('reveals exactly one additional raw bar as step increases, in date order and without filling gaps', () => {
  const rows=[raw('2026-12-04',12),raw('2026-12-01',10),raw('2026-12-07',13),raw('2026-12-02',11,{symbol:'3264'})];
  const one=replayDailyBars(rows,opts(1)),two=replayDailyBars(rows,opts(2));
  assert.deepEqual(one.bars,[{trading_date:'2026-12-01',open:9.5,high:14,low:9,close:10,volume:12000}]);
  assert.deepEqual(two.bars.map(r=>r.trading_date),['2026-12-01','2026-12-04']);
  assert.equal(two.interval,'day');
  assert.equal(two.historical_availability_verified,false);
});
test('caps oversized step at the last completed eligible session, never exposes post-cutoff values', () => {
  const r=replayDailyBars([raw('2026-12-04',12),raw('2026-12-07',13),raw('2026-12-08',14)],opts(9999));
  assert.equal(r.displayed_step,1);
  assert.equal(r.last_visible_session,'2026-12-04');
  assert.equal(r.bars[0].close,12);
  assert.ok(!JSON.stringify(r).includes('2026-12-07'));
});
test('rejects invalid clock and bounds, except an explicitly confirmed same-day session', () => {
  for (const options of [opts(-1),opts(1.5),opts(Infinity),opts(1,{firstSession:'2026-11-31'}),opts(1,{latestCompletedSession:'2026-12-08'}),opts(1,{firstSession:'2026-12-05'})]) {
    assert.throws(()=>replayDailyBars([],options),RangeError);
  }
  const r=replayDailyBars([raw('2026-12-07',12)],opts(1,{latestCompletedSession:'2026-12-07'}));
  assert.equal(r.last_visible_session,'2026-12-07');
});
test('invalid candles are not repaired; a volume with unknown or unsafe value remains null', () => {
  const rows=[raw('2026-12-01',''),raw('2026-12-02',15),raw('2026-12-03',11,{volume:''}),raw('2026-12-04',12,{volume:0})];
  const r=replayDailyBars(rows,opts(10));
  assert.deepEqual(r.bars.map(b=>[b.trading_date,b.volume]),[['2026-12-03',null],['2026-12-04',0]]);
});
test('eligible duplicate bars fail closed and unrelated securities stay out', () => {
  const same=raw('2026-12-03',11);
  assert.throws(()=>replayDailyBars([same,same],opts(1)),/Duplicate visible daily candle/);
  assert.equal(replayDailyBars([raw('2026-12-01',10),same,same],opts(1)).displayed_step,1);
  assert.equal(replayDailyBars([same,raw('2026-12-03',11,{symbol:'3264'})],opts(1)).displayed_step,1);
});
test('does not mutate or expose source records, metadata or other periods', () => {
  const rows=Object.freeze([Object.freeze(raw('2026-12-01',10,{retrieved_at:'2026-12-09',source_url:'https://test.example',adjusted_close:100}))]);
  const view=replayDailyBars(rows,opts(1));
  assert.deepEqual(Object.keys(view.bars[0]),['trading_date','open','high','low','close','volume']);
  assert.equal(rows[0].adjusted_close,100);
});
