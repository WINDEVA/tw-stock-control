// Raw, observed OHLC only. A calendar boundary is not a data-completeness certificate.
const dayMs=86400000;
function isoDay(ms){return new Date(ms).toISOString().slice(0,10)}
function dayTime(s){
  if(typeof s!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(s))return null;
  const ms=Date.parse(s+'T00:00:00Z');
  return Number.isFinite(ms)&&isoDay(ms)===s?ms:null;
}
export function taipeiDay(now=new Date()){
  const p=new Intl.DateTimeFormat('en',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(now);
  const date=Object.fromEntries(p.map(({type,value})=>[type,value]));
  return date.year+'-'+date.month+'-'+date.day;
}
function bounds(ms,period){
  const d=new Date(ms);
  if(period==='week'){
    const start=ms-((d.getUTCDay()+6)%7)*dayMs;
    return [isoDay(start),isoDay(start+6*dayMs)];
  }
  const start=isoDay(Date.UTC(d.getUTCFullYear(),d.getUTCMonth(),1));
  const end=isoDay(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,1)-dayMs);
  return [start,end];
}
export function shareVolume(row){
  try{
    const u=new URL(row.source_url);
    if(u.protocol!=='https:'||u.port||u.username||u.password)return null;
    const paths={
      'openapi.twse.com.tw':['/v1/exchangeReport/STOCK_DAY_ALL'],
      'www.twse.com.tw':['/rwd/zh/afterTrading/MI_INDEX'],
      'www.tpex.org.tw':['/openapi/v1/tpex_mainboard_daily_close_quotes','/www/zh-tw/afterTrading/dailyQuotes']
    };
    if(!Object.hasOwn(paths,u.hostname)||!paths[u.hostname].includes(u.pathname))return null;
    const v=row.volume;
    if(!(typeof v==='number'||(typeof v==='string'&&/^\d+$/.test(v))))return null;
    const n=Number(v);
    return Number.isSafeInteger(n)&&n>=0?n:null;
  }catch{return null}
}
export function periodCandles(rows,period,asOf){
  if(!['week','month'].includes(period)||dayTime(asOf)===null)throw new RangeError('Invalid period or as-of date');
  const unique=new Map(),duplicates=new Set();
  for(const r of rows){
    const d=r.trading_date,ms=dayTime(d),ohlc=[r.o,r.H,r.L,r.c];
    if(ms===null||d>asOf||!ohlc.every(v=>typeof v==='number'&&Number.isFinite(v)&&v>0)||r.L>Math.min(r.o,r.c)||r.H<Math.max(r.o,r.c))continue;
    if(unique.has(d))duplicates.add(d);
    unique.set(d,r);
  }
  const buckets=new Map();
  for(const [d,r] of [...unique].sort(([a],[b])=>a.localeCompare(b))){
    const [start,end]=bounds(dayTime(d),period);
    let b=buckets.get(start);
    if(!b){
      b={start,end,first:d,last:d,o:r.o,H:r.H,L:r.L,c:r.c,volume:0,sessions:0,ongoing:end>=asOf,windowStart:false,duplicate:false};
      buckets.set(start,b);
    }
    b.last=d;b.H=Math.max(b.H,r.H);b.L=Math.min(b.L,r.L);b.c=r.c;b.sessions++;
    b.duplicate||=duplicates.has(d);
    const volume=shareVolume(r);
    b.volume=volume!==null&&b.volume!==null&&Number.isSafeInteger(volume+b.volume)?volume+b.volume:null;
  }
  const result=[...buckets.values()];
  if(result.length)result[0].windowStart=result[0].first!==result[0].start;
  return result.filter(b=>!b.duplicate);
}
