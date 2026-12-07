// Offline handoff contract. The upstream producer must independently verify the
// completed official reports; this adapter validates claims, not HTTP authenticity.
import {taipeiDay} from './period-candles.mjs';
import {validateWeeklyMacd} from './weekly-macd-validation.mjs';

const DAY=86400000;
const official={
  TWSE:{host:'www.twse.com.tw',path:'/rwd/zh/afterTrading/FMTQIK',datePattern:/^\d{8}$/,month:s=>s.slice(0,6)},
  TPEx:{host:'www.tpex.org.tw',path:'/www/zh-tw/afterTrading/tradingIndex',datePattern:/^\d{4}\/\d{2}\/\d{2}$/,month:s=>s.replaceAll('/','').slice(0,6)},
};

function timestamp(d){
  if(typeof d!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(d))return null;
  const t=Date.parse(d+'T00:00:00Z');
  return Number.isFinite(t)&&new Date(t).toISOString().slice(0,10)===d?t:null;
}
function verifiedDay(instant){
  if(typeof instant!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3})?Z$/.test(instant)
      ||timestamp(instant.slice(0,10))===null)return null;
  const dt=new Date(instant);
  if(!Number.isFinite(dt.valueOf())||dt.toISOString()!==(instant.length===20?instant.replace('Z','.000Z'):instant))return null;
  return taipeiDay(dt);
}
function sourceMonth(source,market){
  try{
    const spec=official[market],u=new URL(source);
    if(u.protocol!=='https:'||u.hostname!==spec.host||u.pathname!==spec.path||u.port||u.username||u.password||u.hash)return null;
    const p=u.searchParams, dates=p.getAll('date');
    if([...p.keys()].some(k=>!['date','response'].includes(k))||dates.length!==1||
       p.getAll('response').length!==1||p.get('response')!=='json'||!spec.datePattern.test(dates[0]))return null;
    const compact=dates[0].replaceAll('/',''),date=compact.slice(0,4)+'-'+compact.slice(4,6)+'-'+compact.slice(6);
    return timestamp(date)!==null?spec.month(dates[0]):null;
  }catch{return null}
}

// calendar = {schemaVersion:1, market, segments:[{market, from, through,
// verifiedAt (UTC RFC3339), sourceUrl, sessions:[YYYY-MM-DD, ...]}]}.
// Each segment is one verified slice of its official monthly report. Boundary
// dates mean verified coverage, not the first/last traded day. No date gaps
// between slices are permitted, including around weekends/holidays.
export function evaluateWeeklyMacdHandoff(input){
  const {symbol,market,rows,calendar,asOf}=input??{};
  const fail=(reason,extra={})=>({ok:false,reason,...extra});
  if(typeof symbol!=='string'||!symbol||!Object.hasOwn(official,market)||timestamp(asOf)===null||!Array.isArray(rows))return fail('invalid_input');
  if(!calendar||calendar.schemaVersion!==1||!Array.isArray(calendar.segments)||!calendar.segments.length)return fail('unverified_calendar');
  if(calendar.market!==market||calendar.segments.some(segment=>segment?.market!==market))return fail('calendar_market_mismatch');
  if(rows.some(row=>row?.market!=null&&row.market!==market))return fail('stock_market_mismatch');
  const segments=[...calendar.segments].sort((a,b)=>String(a.from).localeCompare(String(b.from)));
  const all=[],seen=new Set();
  let previous=null;
  for(const s of segments){
    const a=timestamp(s.from),b=timestamp(s.through),verified=verifiedDay(s.verifiedAt);
    if(a===null||b===null||a>b||s.from.slice(0,7)!==s.through.slice(0,7)||verified===null||
       verified<s.through||verified>asOf||s.through>asOf||!Array.isArray(s.sessions)){
      return fail('unverified_calendar_segment',{from:s.from});
    }
    if(sourceMonth(s.sourceUrl,market)!==s.from.replaceAll('-','').slice(0,6))return fail('invalid_calendar_source',{from:s.from});
    if(previous!==null&&a!==previous+DAY)return fail('calendar_segments_not_contiguous',{from:s.from});
    previous=b;
    for(const day of s.sessions){
      if(timestamp(day)===null||day<s.from||day>s.through||seen.has(day))return fail('invalid_calendar_session',{day});
      seen.add(day);
      all.push(day);
    }
  }
  const result=validateWeeklyMacd({symbol,rows,officialSessions:all,
    calendarFrom:segments[0].from,calendarThrough:segments.at(-1).through,asOf});
  return {...result,market};
}
