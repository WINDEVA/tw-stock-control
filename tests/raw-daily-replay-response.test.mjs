import test from 'node:test';
import assert from 'node:assert/strict';
import {buildReplayResponse} from '../raw-daily-replay-response.mjs';

const closed=(d,over={})=>({market:'TWSE',trading_date:d,status:'closed',closed_at:d+'T05:30:00Z',known_at:d+'T05:32:00Z',source_id:'official-exchange-calendar',...over});
const row=(d,close,over={})=>({market:'TWSE',symbol:'2330',trading_date:d,kind:'daily_ohlcv',completeness:'complete',published_at:d+'T07:00:00Z',known_at:d+'T07:01:00Z',source_id:'official-exchange-tape',open:8,high:20,low:8,close,volume:1,...over});
const run=(calendar,tape,options={})=>buildReplayResponse({calendar,tape,trustedCalendarSources:['official-exchange-calendar'],trustedTapeSources:['official-exchange-tape']},{
 market:'TWSE',symbol:'2330',firstSession:'2026-12-01',decisionAt:'2026-12-04T08:00:00Z',step:10,...options,
});
test('unclosed and unobserved calendar sessions unavailable even if the tape claims close',()=>{
  const result=run([closed('2026-12-01'),closed('2026-12-02',{status:'open'}),closed('2026-12-03',{known_at:'2026-12-04T08:10:00Z'})],[row('2026-12-01',10),row('2026-12-02',12),row('2026-12-03',13),row('2026-12-04',14)]);
  assert.deepEqual(result.bars.map(x=>[x.trading_date,x.close]),[['2026-12-01',10]]);
});
test('later revision omitted from earlier response; original used until actual knowledge time',()=>{
  const old=row('2026-12-01',10), revised=row('2026-12-01',17,{published_at:'2026-12-04T07:00:00Z',known_at:'2026-12-04T08:30:00Z'});
  const r=run([closed('2026-12-01')],[revised,old]);
  assert.equal(r.bars[0].close,10);
  assert.ok(!JSON.stringify(r).includes('08:30'));
  assert.equal(run([closed('2026-12-01')],[revised,old],{decisionAt:'2026-12-04T08:30:00Z'}).bars[0].close,17);
});
test('unknown or untrusted publication/knowledge absent, not fabricated from freshness or source timestamps',()=>{
  const d='2026-12-01';
  const options=[{published_at:null,retrieved_at:d+'T07:00:00Z'},{known_at:null,retrieved_at:d+'T07:00:00Z'},
    {known_at:'2026-12-01'},{source_id:'unknown'},{published_at:d+'T05:20:00Z'},{published_at:'2026-11-31T07:00:00Z'}];
  for(const p of options)assert.deepEqual(run([closed(d)],[row(d,10,p)]).bars,[]);
  assert.deepEqual(run([closed(d,{source_id:'unverified'})],[row(d,10)]).bars,[]);
});
test('withdrawal supersedes earlier value; conflicting same-publication tape fails closed',()=>{
  const d='2026-12-01', ordinary=row(d,10);
  const superseding=row(d,18,{published_at:d+'T07:04:00Z',known_at:d+'T07:10:00Z',completeness:'unknown'});
  assert.deepEqual(run([closed(d)],[superseding,ordinary]).bars,[]);
  assert.deepEqual(run([closed(d)],[ordinary,row(d,12)]).bars,[]);
});
test('response exposes neither later steps, metadata, future counts nor unrelated tape',()=>{
  const days=['2026-12-01','2026-12-02'];const result=run(days.map(d=>closed(d)),[row(days[0],10),row(days[1],18),row(days[0],15,{kind:'intraday'})],{step:1});
  assert.equal(result.displayed_step,1);
  assert.equal(result.last_visible_session,'2026-12-01');
  assert.deepEqual(result.bars.map(x=>x.close),[10]);
  assert.deepEqual(Object.keys(result.bars[0]),['trading_date','open','high','low','close','volume']);
  assert.ok(!JSON.stringify(result).includes('2026-12-02'));
});
test('no same-day candle until both closing and knowledge cutoff; malformed boundaries fail',()=>{
  const d='2026-12-04';
  assert.deepEqual(run([closed(d)],[row(d,10)],{decisionAt:d+'T05:25:00Z'}).bars,[]);
  assert.deepEqual(run([closed(d)],[row(d,10)],{decisionAt:d+'T07:00:00Z'}).bars,[]);
  assert.equal(run([closed(d)],[row(d,10)],{decisionAt:d+'T07:01:00Z'}).bars.length,1);
  assert.throws(()=>run([],[],{decisionAt:'2026-12-04'}),RangeError);
});
