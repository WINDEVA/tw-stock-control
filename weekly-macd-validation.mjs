// Diagnostic only: raw closes, not adjusted prices or production trading signals.
import {periodCandles} from './period-candles.mjs';

const DAY=86400000;
const REQUIRED=34;

function iso(ms){return new Date(ms).toISOString().slice(0,10)}
function msOf(day){
  if(typeof day!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(day))return null;
  const n=Date.parse(day+'T00:00:00Z');
  return Number.isFinite(n)&&iso(n)===day?n:null;
}
function monday(n){return n-((new Date(n).getUTCDay()+6)%7)*DAY}
function validOHLC(r){
  const {o,H,L,c}=r;
  return [o,H,L,c].every(x=>typeof x==='number'&&Number.isFinite(x)&&x>0) &&
    L<=Math.min(o,c)&&H>=Math.max(o,c);
}
function ema(values,span){
  const seeded=values.slice(0,span).reduce((a,b)=>a+b,0)/span;
  const out=[seeded],alpha=2/(span+1);
  for(let i=span;i<values.length;i++)out.push(out.at(-1)+(values[i]-out.at(-1))*alpha);
  return out;
}

// calendarFrom/calendarThrough are verified date-range boundaries, not merely the
// first and last listed session. Holidays can fall at either edge. The caller
// owns source trust; missing official sessions cannot be inferred from weekdays.
// Input rows are single-symbol raw OHLC with symbol/trading_date/o/H/L/c.
export function validateWeeklyMacd({symbol,rows,officialSessions,calendarFrom,calendarThrough,asOf}){
  const now=msOf(asOf),first=msOf(calendarFrom),through=msOf(calendarThrough);
  if(typeof symbol!=='string'||!symbol||now===null||first===null||through===null||first>through||!Array.isArray(rows)||!Array.isArray(officialSessions)){
    return {ok:false,reason:'invalid_input'};
  }
  const openWeek=monday(now),end=openWeek-DAY,start=openWeek-7*REQUIRED*DAY;
  const scope={start:iso(start),end:iso(end),unfinishedWeekStart:iso(openWeek)};
  const fail=(reason,extra={})=>({ok:false,reason,...scope,...extra});
  if(first>start||through<end)return fail('calendar_not_covering_34_weeks');

  const expected=new Set(),weeks=new Map();
  for(let w=start;w<openWeek;w+=7*DAY)weeks.set(iso(w),[]);
  for(const day of officialSessions){
    const n=msOf(day);
    if(n===null||n<first||n>through)return fail('invalid_official_session',{day});
    if(n<start||n>end)continue;
    if(expected.has(day))return fail('duplicate_official_session',{day});
    expected.add(day);
    weeks.get(iso(monday(n))).push(day);
  }
  for(const [week,dates] of weeks){
    if(!dates.length)return fail('empty_official_week',{week});
  }

  const eligible=new Map();
  for(const r of rows){
    const day=r?.trading_date,n=msOf(day);
    if(n===null)return fail('invalid_stock_session',{day});
    if(n<start||n>end)continue;
    if(r.symbol!==symbol)return fail('symbol_mismatch',{day});
    if(!expected.has(day))return fail('unexpected_stock_session',{day});
    if(eligible.has(day))return fail('duplicate_stock_session',{day});
    if(!validOHLC(r))return fail('invalid_stock_ohlc',{day});
    eligible.set(day,r);
  }
  const missing=[...expected].filter(day=>!eligible.has(day)).sort();
  if(missing.length)return fail('missing_stock_sessions',{missing});

  const weekly=periodCandles([...eligible.values()],'week',asOf);
  // A legitimate Monday holiday need not produce a Monday candle. The official
  // session check above, not the display helper's conservative windowStart flag,
  // certifies the earliest week's available data here.
  if(weekly.length!==REQUIRED||weekly.some(w=>w.ongoing||w.sessions!==weeks.get(w.start)?.length)){
    return fail('aggregation_mismatch');
  }
  const closes=weekly.map(w=>w.c);
  const fast=ema(closes,12).slice(26-12),slow=ema(closes,26);
  const diffs=slow.map((v,i)=>fast[i]-v);
  const dif=diffs.at(-1),signal=ema(diffs,9).at(-1);
  return {ok:true,symbol,...scope,completedWeeks:REQUIRED,sessionCount:expected.size,
          lastClose:closes.at(-1),dif,signal,histogram:dif-signal};
}
