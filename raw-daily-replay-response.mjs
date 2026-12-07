import { replayDailyBars } from './raw-daily-replay.mjs';

const dayFormat=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'});
function taipeiDay(ms){
  const p=Object.fromEntries(dayFormat.formatToParts(new Date(ms)).map(x=>[x.type,x.value]));
  return p.year+'-'+p.month+'-'+p.day;
}
function utcMs(value){
  if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3})?Z$/.test(value))return null;
  const t=Date.parse(value);
  const normalized=value.includes('.')?value:value.slice(0,-1)+'.000Z';
  return Number.isFinite(t)&&new Date(t).toISOString()===normalized?t:null;
}
function isDay(value){
  return typeof value==='string'&&utcMs(value+'T00:00:00Z')!==null;
}

/**
 * Research-only response fence. Its inputs come from a trusted server evidence layer,
 * never from request-supplied rows. It does not authenticate provenance itself.
 * Calendar rows: market,trading_date,status,closed_at,known_at,source_id.
 * Tape rows: market,symbol,trading_date,kind,completeness,published_at,known_at,source_id,OHLCV.
 * All timestamp fields must be attested; timestamps are never filled from retrieval or calendar dates.
 */
export function buildReplayResponse({ calendar, tape, trustedCalendarSources, trustedTapeSources }, options){
  const { market, symbol, firstSession, decisionAt, step }=options;
  if(![calendar,tape,trustedCalendarSources,trustedTapeSources].every(Array.isArray)||!['TWSE','TPEx'].includes(market))
    throw new TypeError('Invalid upstream replay input');
  const cutoff=utcMs(decisionAt);
  if(cutoff===null)throw new RangeError('Invalid decision timestamp');
  const asOfTaipeiDate=taipeiDay(cutoff);
  const calendarSources=new Set(trustedCalendarSources), tapeSources=new Set(trustedTapeSources);
  const trusted=(sources,id)=>typeof id==='string'&&id.length>0&&sources.has(id);
  const inWindow=d=>isDay(d)&&d>=firstSession&&d<=asOfTaipeiDate;
  const sessions=new Map();
  for(const r of calendar){
    if(r?.market!==market||!inWindow(r.trading_date)||!trusted(calendarSources,r.source_id))continue;
    const known=utcMs(r.known_at);
    if(known===null||known>cutoff)continue;
    const closed=utcMs(r.closed_at);
    const valid=r.status==='closed'&&closed!==null&&closed<=known&&taipeiDay(closed)===r.trading_date;
    const prev=sessions.get(r.trading_date);
    if(!prev||known>prev.known)sessions.set(r.trading_date,{known,closed:valid?closed:null});
    else if(known===prev.known&&(!valid||closed!==prev.closed))prev.closed=null;
  }
  const latest=new Map();
  for(const r of tape){
    if(r?.market!==market||r.symbol!==symbol||r.kind!=='daily_ohlcv'||!inWindow(r.trading_date)||!trusted(tapeSources,r.source_id))continue;
    const close=sessions.get(r.trading_date)?.closed;
    const published=utcMs(r.published_at),known=utcMs(r.known_at);
    if(close==null||published===null||known===null||published<close||known<published||known>cutoff)continue;
    const prev=latest.get(r.trading_date);
    // Keep the newest publication known by this decision, not the newest row retrieved today.
    // A later attested withdrawal or ambiguity blocks that day's earlier data.
    if(!prev||published>prev.published)latest.set(r.trading_date,{published,row:r,ambiguous:false});
    else if(published===prev.published){
      const keys=['open','high','low','close','volume','completeness'];
      if(keys.some(k=>String(prev.row[k])!==String(r[k])))prev.ambiguous=true;
    }
  }
  const accepted=[...latest.values()].filter(x=>!x.ambiguous&&x.row.completeness==='complete').map(x=>x.row);
  const r=replayDailyBars(accepted,{symbol,firstSession,asOfTaipeiDate,latestCompletedSession:asOfTaipeiDate,step});
  return {
    symbol:r.symbol, market, interval:'day', price_basis:r.price_basis,
    decision_at:new Date(cutoff).toISOString(), displayed_step:r.displayed_step,
    last_visible_session:r.last_visible_session, bars:r.bars,
  };
}
