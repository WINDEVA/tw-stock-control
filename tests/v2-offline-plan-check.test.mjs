import {test} from 'node:test';
import assert from 'node:assert/strict';
import {reviewOfflinePlan,NOTICE} from '../research/v2-offline-plan-check.mjs';
const base={acceptMinCents:10000,acceptMaxCents:10200,invalidationCents:9700,firstResistanceCents:10900,
  proposedEntryCents:10000,quantityShares:1000,budgetCents:10300000,buyFeeBps:10,buyMinimumFeeCents:2000,
  watchMode:'manual',watchStart:'09:05',watchUntilExclusive:'09:30'};
const get=change=>reviewOfflinePlan({...base,...change});
test('budget uses upper price and includes buy fee, exact equality is okay',()=>{
  const r=get({budgetCents:10210200});
  assert.deepEqual(r.problems,[]);
  assert.deepEqual(r.costAtRangeTop,{principalCents:10200000,estimatedBuyFeeCents:10200,estimatedTotalCents:10210200});
  assert.ok(get({budgetCents:10210199}).problems.includes('OVER_BUDGET_AT_RANGE_TOP'));
  assert.equal(r.notice,NOTICE);
  assert.deepEqual(Object.keys(r).sort(),['costAtRangeTop','monitoringAfterCutoff','notice','problems'].sort());
});
test('minimum commission and upward cent rounding are both conservative',()=>{
  assert.equal(get({quantityShares:1,buyFeeBps:1,buyMinimumFeeCents:10}).costAtRangeTop.estimatedBuyFeeCents,10);
  assert.equal(get({quantityShares:1,buyFeeBps:1,buyMinimumFeeCents:0}).costAtRangeTop.estimatedBuyFeeCents,2);
});
test('reversed or unbounded acceptable range does not produce a sizing output',()=>{
  assert.ok(get({acceptMinCents:10300}).problems.includes('INVALID_ACCEPTABLE_RANGE'));
  assert.equal(get({acceptMaxCents:null}).costAtRangeTop,null);
});
test('proposed price inside or exactly on acceptable boundaries only',()=>{
  assert.ok(!get({proposedEntryCents:10200}).problems.includes('PROPOSED_PRICE_OUTSIDE_RANGE'));
  assert.ok(get({proposedEntryCents:10201}).problems.includes('PROPOSED_PRICE_OUTSIDE_RANGE'));
  assert.ok(get({proposedEntryCents:9999}).problems.includes('PROPOSED_PRICE_OUTSIDE_RANGE'));
});
test('long plan requires loss point strictly below and first resistance strictly above all entries',()=>{
  const p=get({invalidationCents:10000,firstResistanceCents:10200}).problems;
  assert.ok(p.includes('INVALID_INVALIDATION_PRICE'));
  assert.ok(p.includes('INVALID_RESISTANCE_ORDER'));
});
test('09:30 boundary is explicit and extended manual watch is marked',()=>{
  assert.equal(get({watchUntilExclusive:'09:30'}).monitoringAfterCutoff,false);
  assert.equal(get({watchUntilExclusive:'09:31'}).monitoringAfterCutoff,true);
  assert.ok(get({watchStart:'10:00',watchUntilExclusive:'11:00'}).problems.includes('MANUAL_WATCH_AFTER_0930'));
  assert.equal(get({watchMode:'none'}).monitoringAfterCutoff,false);
});
test('unknown and invalid monitoring window remain unknown, never assumed unattended',()=>{
  assert.equal(get({watchMode:undefined}).monitoringAfterCutoff,null);
  assert.ok(get({watchMode:undefined}).problems.includes('WATCH_REQUIREMENT_UNCONFIRMED'));
  assert.ok(get({watchStart:'09:30',watchUntilExclusive:'09:05'}).problems.includes('WATCH_WINDOW_UNCONFIRMED'));
  assert.ok(get({watchStart:'9:05'}).problems.includes('WATCH_WINDOW_UNCONFIRMED'));
});
test('invalid fees/quantity are not filled by defaults; unsafe amounts never become floats',()=>{
  const r=get({buyFeeBps:undefined,quantityShares:1.5});
  assert.equal(r.costAtRangeTop,null);
  assert.ok(r.problems.includes('INVALID_QUANTITY'));
  assert.ok(r.problems.includes('MISSING_OR_INVALID_FEE'));
  const x=get({quantityShares:Number.MAX_SAFE_INTEGER});
  assert.equal(x.costAtRangeTop,null);
  assert.ok(x.problems.includes('AMOUNT_OVERFLOW'));
  assert.ok(x.problems.includes('OVER_BUDGET_AT_RANGE_TOP'));
});
