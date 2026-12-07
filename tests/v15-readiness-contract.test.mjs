import {test} from 'node:test';
import assert from 'node:assert/strict';
import {checkReplayReadiness} from '../research/v15-readiness-contract.mjs';
const mv='a'.repeat(64), uv='b'.repeat(64), cv='c'.repeat(64), fv='d'.repeat(64);
const from='2030-01-01',through='2030-01-10',known='2030-01-09T15:00:00+08:00';
const x={assetId:'synthetic-x',market:'TPEx'};
const y={assetId:'synthetic-y',market:'TWSE'};
function fixture(){
  const req={decisionAt:'2030-01-10T09:05:00+08:00',from,assets:[x],features:[{...x,featureId:'sample-price',publicAt:known,sourceVersion:fv}],actions:[]};
  const record=(symbol,v)=>({market:symbol.market,from,through,sourceVersion:v,certified:true});
  const manifest={independentlyVerified:true,manifestVersion:mv,featureSourceVersion:fv,
    universe:{sourceVersion:uv,marketCoverage:[record(x,uv)],members:[{...x,from,to:null,sourceVersion:uv,publicAt:known}]},
    corporateActions:{sourceVersion:cv,marketCoverage:[record(x,cv)],assets:[x],events:[]}};
  return [req,manifest];
}
const check=(mutate)=>{const [a,b]=fixture();mutate?.(a,b);return checkReplayReadiness(a,b)};
const fail=(reason,mutate)=>{const r=check(mutate);assert.equal(r.ready,false);assert.ok(r.reasons.includes(reason),JSON.stringify(r))};
test('coverage-pinned synthetic inputs, including an explicitly empty action feed',()=>assert.deepEqual(check(),{ready:true,reasons:[]}));
test('an empty feed, independently verified manifest, and each date window are independent gates',()=>{
  fail('VERIFIED_MANIFEST_MISSING',(_,m)=>delete m.independentlyVerified);
  fail('VERIFIED_MANIFEST_MISSING',(_,m)=>m.manifestVersion='raw-name');
  fail('UNIVERSE_COVERAGE_UNPROVEN',(_,m)=>m.universe.marketCoverage[0].from='2030-01-02');
  fail('CORPORATE_ACTION_COVERAGE_UNPROVEN',(_,m)=>m.corporateActions.marketCoverage[0].through='2030-01-09');
  fail('CORPORATE_ACTION_COVERAGE_UNPROVEN',(_,m)=>m.corporateActions.assets=[y]);
  fail('CORPORATE_ACTION_INPUT_MISSING',a=>delete a.actions);
});
test('recent master and post-decision corrections cannot replace historical known membership',()=>{
  fail('UNIVERSE_MEMBERSHIP_UNVERIFIED',(_,m)=>m.universe.members[0].publicAt='2030-01-10T09:05:01+08:00');
  fail('REQUESTED_ASSET_NOT_MEMBER_AT_DECISION',(_,m)=>m.universe.members[0].to=through);
  fail('UNIVERSE_MEMBERSHIP_OVERLAP',(_,m)=>m.universe.members.push({...m.universe.members[0],market:'TWSE'}));
  fail('REQUESTED_ASSET_NOT_MEMBER_AT_DECISION',(_,m)=>m.universe.members[0].market='TWSE');
});
const action=()=>({...x,eventId:'sample-split',publicAt:known,effectiveAt:'2030-01-10T09:00:00+08:00',sourceVersion:cv,coverageVerified:true});
test('action versions, availability, event-level assurance and instant of effectiveness',()=>{
  assert.equal(check((a,m)=>{a.actions.push(action());m.corporateActions.events.push(action())}).ready,true);
  fail('CORPORATE_ACTION_MANIFEST_EVENT_MISSING',(_,m)=>m.corporateActions.events.push(action()));
  fail('CORPORATE_ACTION_MANIFEST_MISMATCH',(a,m)=>{a.actions.push(action());m.corporateActions.events.push({...action(),publicAt:'2030-01-10T08:59:00+08:00'})});
  fail('CORPORATE_ACTION_VERSION_UNTRUSTED',a=>a.actions.push({...action(),sourceVersion:fv}));
  fail('CORPORATE_ACTION_PUBLIC_TIME_UNTRUSTED',a=>a.actions.push({...action(),publicAt:from}));
  fail('CORPORATE_ACTION_PUBLIC_TIME_UNTRUSTED',a=>a.actions.push({...action(),publicAt:'2030-01-10T09:06:00+08:00'}));
  fail('CORPORATE_ACTION_EFFECTIVE_TIME_INVALID',a=>a.actions.push({...action(),effectiveAt:'2030-01-10T09:06:00+08:00'}));
  fail('CORPORATE_ACTION_EVENT_UNVERIFIED',a=>a.actions.push({...action(),coverageVerified:false}));
  fail('CORPORATE_ACTION_DUPLICATE',a=>a.actions.push(action(),action()));
});
test('unknown, invalid, or future publication cannot become a known fact',()=>{
  for(const publicAt of [null,from,'2030-01-10T09:00:00','2030-02-30T08:00:00+08:00','2030-01-10T01:00:00-00:00','2030-01-10T09:05:01+08:00']){
    fail('FEATURE_PUBLIC_TIME_UNTRUSTED',a=>a.features[0].publicAt=publicAt);
  }
  assert.equal(check(a=>a.features[0].publicAt='2030-01-10T01:05:00Z').ready,true);
  fail('FEATURE_VERSION_UNTRUSTED',a=>a.features[0].sourceVersion=cv);
  fail('FEATURE_REVISION_AMBIGUOUS',a=>a.features.push({...a.features[0]}));
  fail('ASOF_FEATURE_COVERAGE_INCOMPLETE',a=>a.features=[]);
});
test('invalid decision anchors and incomplete inputs fail closed without throwing',()=>{
  for(const invalid of ['2030-01-10','2030-01-10T09:00:00','2030-02-30T09:05:00+08:00','2030-01-10T09:05:00+14:30'])fail('DECISION_TIMESTAMP_INVALID',a=>a.decisionAt=invalid);
  assert.equal(checkReplayReadiness(null,null).ready,false);
  fail('INPUT_UNIVERSE_INVALID',a=>a.assets.push(x));
  fail('INPUT_WINDOW_INVALID',a=>a.from='2030-01-11');
});
test('transfer needs contiguous membership and independent coverage for old and new markets',()=>{
  const old={assetId:x.assetId,market:'TWSE'};
  const transfer=(a,m)=>{
    m.universe.members.unshift({...old,from,to:'2030-01-06',sourceVersion:uv,publicAt:known});
    m.universe.members[1].from='2030-01-06';
    m.universe.marketCoverage[0].from='2030-01-06';
    m.universe.marketCoverage.push({market:'TWSE',from,through:'2030-01-05',sourceVersion:uv,certified:true});
    m.corporateActions.marketCoverage[0].from='2030-01-06';
    m.corporateActions.marketCoverage.push({market:'TWSE',from,through:'2030-01-05',sourceVersion:cv,certified:true});
    m.corporateActions.assets.push(old);
    const e={...action(),market:'TWSE',effectiveAt:'2030-01-05T09:00:00+08:00'};
    a.actions.push({...e});m.corporateActions.events.push(e);
  };
  assert.equal(check(transfer).ready,true);
  fail('UNIVERSE_HISTORY_GAP',(a,m)=>{transfer(a,m);m.universe.members[0].to='2030-01-05'});
  fail('CORPORATE_ACTION_COVERAGE_UNPROVEN',(a,m)=>{transfer(a,m);m.corporateActions.marketCoverage.pop()});
  fail('CORPORATE_ACTION_MARKET_HISTORY_MISMATCH',(a,m)=>{transfer(a,m);a.actions[0].effectiveAt='2030-01-07T09:00:00+08:00'});
});