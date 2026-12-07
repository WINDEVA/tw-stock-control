// V1.5 research-only replay contract. No I/O, returns no trade or performance result.
// The caller must independently verify the evidence manifest and provenance before constructing it.
// Structural readiness is not authenticity, performance certification, or permission to execute.
const iso=/^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:Z|[+-](?:0\d|1[0-4]):[0-5]\d)$/;
const dayPattern=/^\d{4}-\d{2}-\d{2}$/;
const shaPattern=/^[a-f0-9]{64}$/;
const marketSet=new Set(['TWSE','TPEx']);
const isObj=o=>o!==null&&typeof o==='object'&&!Array.isArray(o);
const string=x=>typeof x==='string'&&x.trim().length>0;
const validDay=s=>typeof s==='string'&&dayPattern.test(s)&&Number.isFinite(Date.parse(s+'T00:00:00Z'))&&new Date(s+'T00:00:00Z').toISOString().slice(0,10)===s;
function time(x){
  if(typeof x!=='string'||!iso.test(x)||!validDay(x.slice(0,10))||!Number.isFinite(Date.parse(x)))return null;
  if(/[+-]14:[0-5][1-9]$|[+-]14:[1-5]0$/.test(x)||x.endsWith('-00:00'))return null;
  return Date.parse(x);
}
const localDay=t=>new Date(t+8*3600000).toISOString().slice(0,10);
const version=x=>typeof x==='string'&&shaPattern.test(x);
const id=x=>x&&string(x.assetId)&&marketSet.has(x.market);
const covers=(a,from,to)=>validDay(a.from)&&validDay(a.through)&&a.from<=from&&a.through>=to;
const recorded=(x,at)=>time(x?.publicAt)!==null&&time(x.publicAt)<=at&&version(x?.sourceVersion);
function proofKeys(xs){const s=new Set();for(const x of xs){if(!id(x))return null;const k=x.assetId+'|'+x.market;if(s.has(k))return null;s.add(k)}return s}
function key(x){return x.assetId+'|'+x.market}
function uniqueMarketCoverage(rows,markets,from,through,sha){
  return Array.isArray(rows)&&markets.every(m=>{
    const scoped=rows.filter(x=>isObj(x)&&x.market===m);
    return scoped.length===1&&scoped[0].certified===true&&scoped[0].sourceVersion===sha&&covers(scoped[0],from,through);
  });
}
/**
 * input: { decisionAt, from, assets, features, actions }; manifest only if externally verified.
 * features: at least one revision per requested asset; every supplied fact has publicAt/sourceVersion.
 * actions: possibly empty, only for a fully covered, version-pinned requested universe/window.
 * Historical events must be known and effective by decisionAt. Future events stay out of this batch.
 */
export function checkReplayReadiness(input,manifest){
  const reasons=new Set();
  const fail=(code)=>reasons.add(code);
  const r=isObj(input)?input:{},m=isObj(manifest)?manifest:{};
  const dt=time(r.decisionAt);
  if(dt===null)fail('DECISION_TIMESTAMP_INVALID');
  const day=dt===null?null:localDay(dt);
  if(!validDay(r.from)||!day||r.from>day)fail('INPUT_WINDOW_INVALID');

  const assets=Array.isArray(r.assets)?r.assets:[];
  const wanted=proofKeys(assets);
  if(!wanted||!assets.length)fail('INPUT_UNIVERSE_INVALID');

  const u=isObj(m.universe)?m.universe:{}, c=isObj(m.corporateActions)?m.corporateActions:{};
  const trusted=m.independentlyVerified===true&&version(m.manifestVersion)&&version(m.featureSourceVersion);
  if(!trusted)fail('VERIFIED_MANIFEST_MISSING');

  const active=new Map(), memberHistory=[];
  if(!Array.isArray(u.members)||dt===null||!day)fail('UNIVERSE_MEMBERSHIP_UNVERIFIED');
  else for(const x of u.members){
    if(!id(x)||!validDay(x.from)||!(x.to===null||(validDay(x.to)&&x.to>x.from))||!recorded(x,dt)||x.sourceVersion!==u.sourceVersion){
      fail('UNIVERSE_MEMBERSHIP_UNVERIFIED');continue;
    }
    memberHistory.push(x);
    if(x.from<=day&&(x.to===null||day<x.to)){
      if(active.has(x.assetId))fail('UNIVERSE_MEMBERSHIP_OVERLAP');
      active.set(x.assetId,x.market);
    }
  }
  if(assets.some(x=>!id(x)||active.get(x.assetId)!==x.market))fail('REQUESTED_ASSET_NOT_MEMBER_AT_DECISION');

  const segments=[], needActionKeys=new Set();
  if(validDay(r.from)&&day&&r.from<=day)for(const asset of assets.filter(id)){
    const history=memberHistory.filter(x=>x.assetId===asset.assetId&&x.from<=day&&(x.to===null||x.to>r.from)).sort((a,b)=>a.from.localeCompare(b.from));
    let cursor=r.from,finished=false;
    for(const x of history){
      const start=x.from<r.from?r.from:x.from;
      if(finished||start<cursor){fail('UNIVERSE_MEMBERSHIP_OVERLAP');continue;}
      if(start>cursor){fail('UNIVERSE_HISTORY_GAP');break;}
      const end=x.to===null||x.to>day?day:new Date(Date.parse(x.to+'T00:00:00Z')-86400000).toISOString().slice(0,10);
      segments.push({...x,from:start,through:end});needActionKeys.add(key(x));
      if(end===day)finished=true;
      else cursor=x.to;
    }
    if(!finished)fail('UNIVERSE_HISTORY_GAP');
  }
  const actionScope=Array.isArray(c.assets)?proofKeys(c.assets):null;
  if(!version(u.sourceVersion)||!segments.length||segments.some(x=>!uniqueMarketCoverage(u.marketCoverage,[x.market],x.from,x.through,u.sourceVersion)))fail('UNIVERSE_COVERAGE_UNPROVEN');
  if(!version(c.sourceVersion)||!validDay(r.from)||!day||!segments.length||
      segments.some(x=>!uniqueMarketCoverage(c.marketCoverage,[x.market],x.from,x.through,c.sourceVersion))||
      !actionScope||[...needActionKeys].some(x=>!actionScope.has(x)))fail('CORPORATE_ACTION_COVERAGE_UNPROVEN');
  const expectedEvents=Array.isArray(c.events)?new Map():null;
  if(expectedEvents)for(const x of c.events){
    if(!id(x)||!needActionKeys.has(key(x))||!string(x.eventId)||expectedEvents.has(x.eventId)||x.sourceVersion!==c.sourceVersion){
      fail('CORPORATE_ACTION_COVERAGE_UNPROVEN');continue;
    }
    expectedEvents.set(x.eventId,x);
  }
  if(!expectedEvents)fail('CORPORATE_ACTION_COVERAGE_UNPROVEN');
  if(!Array.isArray(r.actions))fail('CORPORATE_ACTION_INPUT_MISSING');
  else for(const x of r.actions){
    if(!id(x)||!needActionKeys.has(key(x))||!string(x.eventId)||x.sourceVersion!==c.sourceVersion||!version(x.sourceVersion)){
      fail('CORPORATE_ACTION_VERSION_UNTRUSTED');continue;
    }
    const ex=expectedEvents?.get(x.eventId);
    if(!ex||key(ex)!==key(x)||time(ex.publicAt)!==time(x.publicAt)||time(ex.effectiveAt)!==time(x.effectiveAt))fail('CORPORATE_ACTION_MANIFEST_MISMATCH');
    if(!recorded(x,dt))fail('CORPORATE_ACTION_PUBLIC_TIME_UNTRUSTED');
    const date=time(x.effectiveAt);
    if(date===null||dt===null||date>dt||!validDay(r.from)||localDay(date)<r.from)fail('CORPORATE_ACTION_EFFECTIVE_TIME_INVALID');
    if(date!==null&&!segments.some(y=>key(y)===key(x)&&y.from<=localDay(date)&&localDay(date)<=y.through))fail('CORPORATE_ACTION_MARKET_HISTORY_MISMATCH');
    if(x.coverageVerified!==true)fail('CORPORATE_ACTION_EVENT_UNVERIFIED');
  }
  if(Array.isArray(r.actions)&&new Set(r.actions.map(x=>x?.eventId)).size!==r.actions.length)fail('CORPORATE_ACTION_DUPLICATE');

  if(expectedEvents&&Array.isArray(r.actions)){
    const supplied=new Set(r.actions.map(x=>x?.eventId));
    if([...expectedEvents.keys()].some(x=>!supplied.has(x)))fail('CORPORATE_ACTION_MANIFEST_EVENT_MISSING');
  }

  const seen=new Set(), revisions=new Set();
  if(!Array.isArray(r.features))fail('FEATURE_INPUT_MISSING');
  else for(const x of r.features){
    if(!id(x)||!wanted?.has(key(x))||!string(x.featureId)||!version(x.sourceVersion)||x.sourceVersion!==m.featureSourceVersion){
      fail('FEATURE_VERSION_UNTRUSTED');continue;
    }
    if(!recorded(x,dt))fail('FEATURE_PUBLIC_TIME_UNTRUSTED');
    else {
      const revision=JSON.stringify([x.assetId,x.market,x.featureId,time(x.publicAt)]);
      if(revisions.has(revision))fail('FEATURE_REVISION_AMBIGUOUS');
      revisions.add(revision);
      seen.add(key(x));
    }
  }
  if(!wanted||[...wanted].some(x=>!seen.has(x)))fail('ASOF_FEATURE_COVERAGE_INCOMPLETE');
  return {ready:reasons.size===0,reasons:[...reasons]};
}
