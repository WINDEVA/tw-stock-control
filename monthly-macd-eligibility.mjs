// Offline readiness check only. No data fetch, writes, or MACD output.
import {taipeiDay} from './period-candles.mjs';

const NEED=34;
const RULES={
  TWSE:{host:'www.twse.com.tw',calendar:'/rwd/zh/afterTrading/FMTQIK',stock:'/rwd/zh/afterTrading/STOCK_DAY',code:'stockNo',sep:''},
  TPEx:{host:'www.tpex.org.tw',calendar:'/www/zh-tw/afterTrading/tradingIndex',stock:'/www/zh-tw/afterTrading/tradingStock',code:'code',sep:'/'}
};
function dateMs(s){
  if(typeof s!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(s))return null;
  const n=Date.parse(s+'T00:00:00Z');
  return Number.isFinite(n)&&new Date(n).toISOString().slice(0,10)===s?n:null;
}
function monthFirst(s){return typeof s==='string'&&dateMs(s+'-01')!==null?s+'-01':null}
function monthEnd(s){
  const [y,m]=s.split('-').map(Number);
  return new Date(Date.UTC(y,m,0)).toISOString().slice(0,10);
}
function asOfVerification(s){
  if(typeof s!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3})?Z$/.test(s)||dateMs(s.slice(0,10))===null)return null;
  const d=new Date(s);
  const normal=s.length===20?s.replace('Z','.000Z'):s;
  return Number.isFinite(d.valueOf())&&d.toISOString()===normal?taipeiDay(d):null;
}
function officialURL(value,market,month,kind,symbol){
  try{
    const q=RULES[market],url=new URL(value),p=url.searchParams;
    if(url.protocol!=='https:'||url.hostname!==q.host||url.pathname!==q[kind]||url.port||url.username||url.password||url.hash)return false;
    const allowed=['date','response',...(kind==='stock'?[q.code]:[])];
    if([...p.keys()].some(k=>!allowed.includes(k))||allowed.some(k=>p.getAll(k).length!==1)||p.get('response')!=='json')return false;
    if(kind==='stock'&&p.get(q.code)!==symbol)return false;
    const d=p.get('date');
    if(q.sep==='/'?!/^\d{4}\/\d{2}\/\d{2}$/.test(d):!/^\d{8}$/.test(d))return false;
    const raw=d.replaceAll('/',''),iso=raw.slice(0,4)+'-'+raw.slice(4,6)+'-'+raw.slice(6);
    return dateMs(iso)!==null&&iso.slice(0,7)===month;
  }catch{return false}
}

// Inputs must come from independently checked official reports; the offline
// contract cannot authenticate published content merely from a labelled URL.
// calendars[] = {market,month,from,through,verifiedAt,sourceUrl,sessions[]}.
// closes[] = {symbol,market,tradingDate,close,basis:'raw_daily_close',sourceUrl}.
// Each calendar reports the whole closed calendar month, not just a list of
// normal weekdays. Current month is excluded regardless of the data available.
export function monthlyMacdEligibility(input){
  const {symbol,market,asOf,calendars,closes}=input??{};
  const fail=(reason,more={})=>({ok:false,reason,...more});
  if(typeof symbol!=='string'||!symbol||!Object.hasOwn(RULES,market)||dateMs(asOf)===null||
    !Array.isArray(calendars)||!Array.isArray(closes))return fail('invalid_input');

  const nowMonth=asOf.slice(0,7),[y,m]=nowMonth.split('-').map(Number),wanted=[];
  for(let i=NEED;i>0;i--)wanted.push(new Date(Date.UTC(y,m-1-i,1)).toISOString().slice(0,7));
  const scope=new Set(wanted),byMonth=new Map(),bySymbolMonth=new Map();
  for(const cal of calendars){
    if(monthFirst(cal?.month)===null)return fail('invalid_calendar_month');
    if(!scope.has(cal.month))continue; // Ignore extras, including this month.
    if(byMonth.has(cal.month))return fail('duplicate_calendar_month',{month:cal.month});
    byMonth.set(cal.month,cal);
  }
  for(const row of closes){
    if(dateMs(row?.tradingDate)===null)return fail('invalid_close_date');
    const month=row.tradingDate.slice(0,7);
    if(!scope.has(month))continue;
    if(bySymbolMonth.has(month))return fail('duplicate_month_close',{month});
    bySymbolMonth.set(month,row);
  }

  const result=[];
  for(const month of wanted){
    const cal=byMonth.get(month);
    if(!cal)return fail('missing_calendar_month',{month});
    if(cal.market!==market)return fail('calendar_market_mismatch',{month});
    const first=monthFirst(month),last=monthEnd(month),verified=asOfVerification(cal.verifiedAt);
    if(cal.from!==first||cal.through!==last||verified===null||verified<=last||verified>asOf||!Array.isArray(cal.sessions)||!cal.sessions.length||
      !officialURL(cal.sourceUrl,market,month,'calendar'))return fail('unverified_calendar_month',{month});
    const days=new Set();
    for(const d of cal.sessions){
      if(dateMs(d)===null||d.slice(0,7)!==month||days.has(d))return fail('invalid_calendar_session',{month,day:d});
      days.add(d);
    }
    const finalSession=[...days].sort().at(-1),row=bySymbolMonth.get(month);
    if(!row)return fail('missing_final_close',{month,finalSession});
    if(row.market!==market||row.symbol!==symbol)return fail('close_identity_mismatch',{month});
    if(row.tradingDate!==finalSession)return fail('close_not_final_session',{month,finalSession});
    if(row.basis!=='raw_daily_close'||typeof row.close!=='number'||!Number.isFinite(row.close)||row.close<=0||
       !officialURL(row.sourceUrl,market,month,'stock',symbol))return fail('invalid_raw_final_close',{month,finalSession});
    result.push({month,finalSession,close:row.close,calendarSourceUrl:cal.sourceUrl,closeSourceUrl:row.sourceUrl});
  }
  return {ok:true,symbol,market,completedMonths:NEED,openMonth:nowMonth,series:result};
}
