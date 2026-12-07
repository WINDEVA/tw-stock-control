import React,{useState,useEffect} from 'https://esm.sh/react@18.3.1';
import {createRoot} from 'https://esm.sh/react-dom@18.3.1/client?deps=react@18.3.1';
import {periodCandles,taipeiDay} from './period-candles.mjs';
const h=React.createElement;
const n=(v,d=2)=>v==null||!Number.isFinite(Number(v))?'--':Number(v).toLocaleString('zh-TW',{maximumFractionDigits:d});
const num=v=>v!=null&&Number.isFinite(Number(v));
const quantity=(v,unit='張',signed=false)=>{if(!num(v))return '--';const x=Number(v),abs=Math.round(Math.abs(x)/(unit==='張'?1000:1));return (x<0&&abs>0?'-':signed&&x>0&&abs>0?'+':'')+n(abs,0)+' '+unit};
const volumeUnit=q=>['https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL','https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes'].includes(q?.source_url);
const cls=v=>Number(v)>0?'up':Number(v)<0?'down':'';
const date=v=>v?String(v).slice(0,10):'未取得';
const safeUrl=v=>{try{const u=new URL(v);return u.protocol==='https:'?u.href:null}catch{return null}};
const source=r=>r?.source_url&&safeUrl(r.source_url)?h('a',{href:safeUrl(r.source_url),target:'_blank',rel:'noopener noreferrer'},'原始來源'):null;
const card=(...c)=>h('section',{className:'card'},...c);
const small=(s)=>h('small',null,s);
const metric=(label,value,unit='')=>h('div',{className:'metric',key:label},h('span',null,label),h('strong',null,value==='--'?value:value+unit));
const provenance=r=>r?h('div',{className:'muted'},'資料：'+date(r.trading_date||r.period_end||r.observation_date||r.event_date||r.published_at)+' · 擷取：'+(r.retrieved_at?new Date(r.retrieved_at).toLocaleString('zh-TW',{timeZone:'Asia/Taipei'}):'未取得')+' ',source(r)):small('尚無已匯入資料');
function monthlyRevenuePanel(row){
  if(!row)return small('尚無已匯入月營收。');
  const label=/^\d{4}-(0[1-9]|1[0-2])-\d{2}$/.test(row.period_end??'')?row.period_end.slice(0,7):'月份未取得';
  const validDecimal=v=>typeof v==='number'?Number.isFinite(v):typeof v==='string'&&/^[+-]?\d+(?:\.\d+)?$/.test(v)&&Number.isFinite(Number(v));
  const validTwd=validDecimal(row.revenue)&&Number.isSafeInteger(Number(row.revenue));
  const hasYoy=validDecimal(row.revenue_yoy);
  return h('div',{className:'flow-panel','aria-label':'月營收'},
    h('h3',null,'月營收 · '+label+'（合併）'),
    metric('月營收（新臺幣）',validTwd?n(row.revenue,0):'--',' 元'),
    metric('月營收年增率',hasYoy?n(row.revenue_yoy,2):'--','%'),
    h('div',{className:'muted'},source(row)),
    small('僅供查閱已公布資料；未驗證歷史公開時點，不供回測。'));
}
const sites=[['證交所','https://www.twse.com.tw/'],['櫃買中心','https://www.tpex.org.tw/'],['期交所','https://www.taifex.com.tw/'],['公開資訊觀測站','https://mops.twse.com.tw/'],['集保','https://www.tdcc.com.tw/'],['鉅亨網','https://news.cnyes.com/'],['MoneyDJ','https://www.moneydj.com/'],['中央社','https://www.cna.com.tw/']];
function publicKey(k){if(k.startsWith('sb_publishable_'))return true;try{const p=JSON.parse(atob(k.split('.')[1].replace(/-/g,'+').replace(/_/g,'/')));return p.role==='anon'}catch{return false}}
function valid(c){return /^https:\/\/[a-z0-9-]+\.supabase\.co\/?$/.test(c.url)&&publicKey(c.key)}
function readConfig(){try{const c=JSON.parse(localStorage.getItem('twsc-public-config')||'{}');return valid(c)?c:{url:'',key:''}}catch{return {url:'',key:''}}}
async function query(c,table,params={}){if(!valid(c))throw Error('請先設定公開連線');const u=new URL(c.url.replace(/\/$/,'')+'/rest/v1/'+table);for(const [k,v] of Object.entries({select:'*',...params}))u.searchParams.set(k,v);const headers={apikey:c.key};if(c.key.startsWith('ey'))headers.Authorization='Bearer '+c.key;const r=await fetch(u,{headers,cache:'no-store',signal:AbortSignal.timeout(15000)});if(!r.ok)throw Error(table+' HTTP '+r.status);return r.json()}
async function loadStockMaster(c){
  const pageSize=500,all=[];
  for(let offset=0;offset<15000;offset+=pageSize){
    const page=await query(c,'stocks',{select:'symbol,name,market',order:'symbol.asc',limit:String(pageSize),offset:String(offset)});
    if(!Array.isArray(page))throw Error('股票主檔格式錯誤');
    if(page.some(r=>!r.symbol||!r.name)||page.some(r=>all.some(x=>x.symbol===r.symbol)))throw Error('股票主檔分頁異常，請重新整理');
    all.push(...page);
    if(page.length<pageSize)return all;
  }
  throw Error('股票主檔超出分頁上限，請檢查資料來源');
}
function stockText(v){return String(v??'').normalize('NFKC').trim().replace(/\s+/g,'').toUpperCase().replace(/臺/g,'台')}
function stockMatches(master,input){
  const term=stockText(input);if(!term)return [];
  const score=r=>{const code=stockText(r.symbol),name=stockText(r.name);
    if(code===term)return 0;if(name===term)return 1;
    if(stockText(r.symbol+' '+r.name)===term)return 1;
    if(code.startsWith(term))return 2;if(name.startsWith(term))return 3;
    if(name.includes(term)||code.includes(term))return 4;return 99};
  return master.map(r=>({r,score:score(r)})).filter(x=>x.score<99).sort((a,b)=>a.score-b.score||String(a.r.symbol).localeCompare(String(b.r.symbol))).map(x=>x.r);
}
function localPivot(q){
  if(!q||![q.high,q.low,q.close,q.volume].every(num))return [];
  const H=Number(q.high),L=Number(q.low),C=Number(q.close),V=Number(q.volume);
  if(!(H>L&&L>0&&C>=L&&C<=H&&V>0))return [];
  const P=(H+L+C)/3;
  return Object.entries({R1:2*P-L,R2:P+H-L,S1:2*P-H,S2:P-H+L}).filter(([,v])=>v>0).map(([level_type,v])=>({level_type,trading_date:q.trading_date,low_price:Math.round(v*1e4)/1e4,high_price:Math.round(v*1e4)/1e4,method:'本機計算：已匯入日行情 HLC 樞軸參考（未驗證）',source_url:q.source_url}));
}
const flowKeys=['foreign_net_shares','trust_net_shares','dealer_net_shares'];
function flowPeriod(rows,count){
  const sample=rows.slice(0,count),complete=sample.length===count&&new Set(sample.map(r=>r.trading_date)).size===count;
  const values=flowKeys.map(k=>complete&&sample.every(r=>num(r[k]))?sample.reduce((sum,r)=>sum+Number(r[k]),0):null);
  return {count:sample.length,values:[...values,values.every(num)?values.reduce((a,b)=>a+b,0):null],first:sample.at(-1)?.trading_date,last:sample[0]?.trading_date};
}
function flowChart(rows,count,unit){
  const p=flowPeriod(rows,count),max=Math.max(1,...p.values.filter(num).map(Math.abs));
  return h('section',{key:count,className:'flow-panel', 'aria-label':count===1?'單日買賣超':'近'+count+'筆累計買賣超'},
    h('h3',null,count===1?'單日買賣超':'近'+count+'筆累計買賣超'),
    small(p.count?date(p.first)+(p.first!==p.last?' ～ '+date(p.last):'')+' · '+p.count+'/'+count+' 筆':'尚無紀錄'),
    p.count<count?small('資料不足，不計算完整週期累計。'):null,
    ...p.values.map((v,i)=>h('div',{key:i,className:'flow-item'+(i===3?' flow-total':'')},
      h('div',{className:'row spread'},h('span',null,['外資','投信','自營商','三大法人合計'][i]),h('strong',{className:cls(v)},quantity(v,unit,true))),
      h('div',{className:'bar flow-bar'},num(v)?h('span',{style:{position:'absolute',left:(v<0?50-Math.abs(v)/max*50:50)+'%',width:Math.abs(v)/max*50+'%',background:v<0?'#75d9b5':'#ff8d91'}}):null,h('span',{className:'flow-zero'})))),
    h('div',{className:'row spread'},h('small',{className:'down'},'← 賣超'),h('small',{className:'up'},'買超 →')));
}


function alignedFlows(raw,quotes,symbol){
  const map=new Map(raw.filter(r=>r.symbol===symbol&&/^\d{4}-\d{2}-\d{2}$/.test(r.trading_date)).map(r=>[r.trading_date,r]));
  return historyRows(quotes,symbol).slice(-20).map(q=>{
    const f=map.get(q.trading_date);
    const v=flowKeys.map(k=>num(f?.[k])?Number(f[k]):null);
    return {date:q.trading_date,close:q.c,values:[...v,v.every(num)?v.reduce((a,b)=>a+b,0):null]};
  });
}
function flowStreak(rows,i){
  const v=rows.at(-1)?.values[i];
  if(!num(v))return '未取得';
  if(v===0)return '零買賣超';
  let k=0;
  for(let j=rows.length-1;j>=0;j--){const x=rows[j].values[i];if(!num(x)||Math.sign(x)!==Math.sign(v))break;k++}
  return (v>0?'連買 ':'連賣 ')+(k===rows.length?'至少':'')+k+' 筆';
}
function flowCumulative(rows,i){
  let total=0,missing=false;
  return rows.map(r=>{const v=r.values[i];if(!num(v))missing=true;if(missing)return null;total+=v;return total});
}
function flowTrend(raw,quotes,margins,symbol,unit){
  const rows=alignedFlows(raw||[],quotes||[],symbol);
  if(!rows.length)return small('尚無可對齊的日K，無法建立法人趨勢。');
  const names=['外資','投信','自營商','三大法人合計'],colors=['#efbb43','#55c6dc','#bc83e7','#e0e6ed'];
  const present=rows.filter(r=>r.values.every(num)).length;
  const last=rows.at(-1);
  const mm=new Map(marginRows(margins||[],symbol).map(r=>[r.trading_date,r]));
  const latestMargin=mm.get(last.date);
  const compare=(k)=>{
    const sample=rows.slice(-k);
    if(sample.length!==k||!sample.every(r=>r.values.every(num)))return small('近'+k+'筆：法人資料不足，暫不比較。');
    const f=sample.reduce((a,r)=>a+r.values[0],0),t=sample.reduce((a,r)=>a+r.values[1],0);
    const first=sample[0],a=mm.get(first.date)?.margin_balance,b=latestMargin?.margin_balance;
    const pct=first.close>0?(last.close/first.close-1)*100:null;
    return h('div',{className:'flow-panel',key:k},h('h3',null,'近'+k+'筆同日期對照'),
      small(first.date+' ～ '+last.date+'（價格及餘額為首尾差；法人為區間加總）'),
      metric('股價首尾變化',num(pct)?(pct>0?'+':'')+n(pct,2)+'%':'--'),
      metric('外資累計',quantity(f,unit,true)),metric('投信累計',quantity(t,unit,true)),
      metric('融資首尾變化',num(a)&&num(b)?lotDelta(Number(b)-Number(a)):'--'));
  };
  return h(React.Fragment,null,small(rows[0].date+' ～ '+last.date+' · 法人完整 '+present+'/'+rows.length+' 筆日K；不保證所有市場交易日皆存在。'),
    ...names.map((name,i)=>{
      const vals=flowCumulative(rows,i),good=vals.filter(num),hi=Math.max(0,...good),lo=Math.min(0,...good),span=Math.max(1,hi-lo),x=j=>12+j*260/Math.max(1,rows.length-1),y=v=>15+(hi-v)/span*80;
      return h('section',{className:'flow-panel',key:name},
        h('div',{className:'row spread'},h('h3',null,name),h('strong',{className:cls(last.values[i])},flowStreak(rows,i))),
        metric('區間累計',quantity(vals.at(-1),unit,true)),
        good.length?h('svg',{viewBox:'0 0 350 125',role:'img','aria-label':name+'累計買賣超'},
          h('rect',{width:350,height:125,fill:'#080e13',rx:4}),
          h('line',{x1:12,x2:272,y1:y(0),y2:y(0),stroke:'#657580',strokeDasharray:'3 4'}),
          h('polyline',{points:vals.map((v,j)=>num(v)?x(j)+','+y(v):null).filter(Boolean).join(' '),stroke:colors[i],strokeWidth:1.6,fill:'none'}),
          ...vals.map((v,j)=>num(v)?h('circle',{key:j,cx:x(j),cy:y(v),r:1.8,fill:colors[i]},h('title',null,rows[j].date+' '+quantity(v,unit,true))):null),
          ...[hi,lo].filter((v,j,a)=>a.indexOf(v)===j).map(v=>h('text',{key:v,x:278,y:y(v)+4,fill:'#a9bac7',fontSize:9},n(v/(unit==='張'?1000:1),0))),
          h('text',{x:12,y:118,fill:'#a9bac7',fontSize:9},rows[0].date.slice(5)),h('text',{x:272,y:118,fill:'#a9bac7',fontSize:9,textAnchor:'end'},last.date.slice(5))):small('缺少起始資料，無法計算累計曲線。'),
        good.length<rows.length?small('遇缺漏停止累計，不補零。'):null);
    }),
    h('h3',null,'法人／股價／融資交叉觀察'),compare(5),compare(20),
    small('連買賣以最近有效日K日期為序，遇缺法人或零值中斷；不宣稱完整市場連續日。各圖獨立比例尺，資料為已確認股數，不推定主力意圖或進場訊號。'));
}

function marginLots(row){
  return /^https:\/\/(?:www\.twse\.com\.tw\/rwd\/zh\/marginTrading\/MI_MARGN|www\.tpex\.org\.tw\/www\/zh-tw\/margin\/balance)(?:\?|$)/.test(String(row?.source_url||''));
}
function marginRows(raw,symbol){
  return [...new Map(raw.filter(r=>r.symbol===symbol&&/^\d{4}-\d{2}-\d{2}$/.test(r.trading_date)&&marginLots(r)).map(r=>[r.trading_date,r])).values()].sort((a,b)=>a.trading_date.localeCompare(b.trading_date)).slice(-20)
}
function balance(v){return num(v)&&Number(v)>=0?n(v,0)+' 張':'--'}
function marginChange(rows,key,interval){
  if(rows.length<=interval)return null;
  const a=rows.at(-1-interval)?.[key],b=rows.at(-1)?.[key];
  return num(a)&&num(b)&&Number(a)>=0&&Number(b)>=0?Number(b)-Number(a):null
}
const lotDelta=v=>num(v)?(v>0?'+':'')+n(v,0)+' 張':'--';
function marginTrend(raw,symbol,quote){
  const rows=marginRows(raw||[],symbol),latest=rows.at(-1);
  if(!latest)return small('尚無已驗證單位的融資融券資料；借券餘額尚未串接。');
  function plot(key,title,color){
    const values=rows.map(r=>num(r[key])&&Number(r[key])>=0?Number(r[key]):null),good=values.filter(num);
    if(!good.length)return small(title+'尚無有效資料');
    const lo=Math.min(...good),hi=Math.max(...good),span=Math.max(1,hi-lo),x=i=>12+i*260/Math.max(1,rows.length-1),y=v=>18+(hi-v)/span*82;
    let pieces=[],p=[];values.forEach((v,i)=>{if(!num(v)){if(p.length)pieces.push(p);p=[]}else p.push(x(i)+','+y(v))});if(p.length)pieces.push(p);
    return h('section',{className:'flow-panel',key},h('h3',null,title),h('div',{className:'value'},balance(latest[key])),
      ...[1,5,19].map(k=>h('div',{className:'metric',key:k},h('span',null,k===1?'較前一筆':k===5?'較前5筆（6筆資料）':'近20筆首尾差（19個間隔）'),h('strong',{className:cls(marginChange(rows,key,k))},lotDelta(marginChange(rows,key,k))))),
      h('svg',{viewBox:'0 0 350 135',role:'img','aria-label':title+'近20筆餘額趨勢，獨立比例尺'},
        h('rect',{width:350,height:135,fill:'#080e13',rx:4}),
        ...[0,.5,1].map((t,i)=>h('g',{key:i},h('line',{x1:12,x2:272,y1:18+t*82,y2:18+t*82,stroke:'#34434e',strokeDasharray:'2 4'}),h('text',{x:278,y:22+t*82,fontSize:10,fill:'#a9bac7'},n(hi-span*t,0)))),
        ...pieces.map((pts,i)=>h('polyline',{key:i,points:pts.join(' '),stroke:color,strokeWidth:1.6,fill:'none'})),
        ...values.map((v,i)=>num(v)?h('circle',{key:i,cx:x(i),cy:y(v),r:2,fill:color},h('title',null,rows[i].trading_date+' '+balance(v))):null),
        ...rows.map((r,i)=>i===0||i===rows.length-1||i===10?h('text',{key:i,x:x(i),y:126,fontSize:9,fill:'#a9bac7',textAnchor:i===0?'start':i===rows.length-1?'end':'middle'},r.trading_date.slice(5)):null)),
      small('縱軸：張，獨立比例尺；增減不代表買賣方向。'));
  }
  return h(React.Fragment,null,small(date(rows[0].trading_date)+' ～ '+date(latest.trading_date)+' · '+rows.length+'/20 筆；可能有缺漏交易日。'),
    quote&&quote.trading_date!==latest.trading_date?h('p',{className:'warn'},'籌碼日期與最新行情不同，勿視為同日資料。'):null,
    plot('margin_balance','融資餘額','#efbb43'),plot('short_balance','融券餘額','#55c6dc'),
    provenance(latest),small('融資融券依官方報表以張計；近20筆首尾差不是20日交易累計。借券餘額尚未串接，與融券不同，不推估。'));
}


function sblRows(raw,symbol){
  return [...new Map(raw.filter(r=>r.symbol===symbol&&/^\d{4}-\d{2}-\d{2}$/.test(r.trading_date)&&/^https:\/\/(?:www\.twse\.com\.tw\/rwd\/zh\/marginTrading\/TWT93U|www\.tpex\.org\.tw\/www\/zh-tw\/margin\/sbl)(?:\?|$)/.test(String(r.source_url||''))&&['previous_balance_shares','sold_shares','returned_shares','adjustment_shares','balance_shares'].every(k=>num(r[k])&&Number.isSafeInteger(Number(r[k])))&&['previous_balance_shares','sold_shares','returned_shares','balance_shares'].every(k=>Number(r[k])>=0)&&Number(r.previous_balance_shares)+Number(r.sold_shares)-Number(r.returned_shares)+Number(r.adjustment_shares)===Number(r.balance_shares)).map(r=>[r.trading_date,r])).values()].sort((a,b)=>a.trading_date.localeCompare(b.trading_date)).slice(-20);
}
function sblWindow(rows,days,k){
  const ds=days.slice(-k),m=new Map(rows.map(r=>[r.trading_date,r]));
  const sample=ds.map(d=>m.get(d));
  const complete=ds.length===k&&sample.every(Boolean);
  if(!complete)return null;
  return {sold:sample.reduce((a,r)=>a+Number(r.sold_shares),0),returned:sample.reduce((a,r)=>a+Number(r.returned_shares),0),adjustment:sample.reduce((a,r)=>a+Number(r.adjustment_shares),0),delta:Number(sample.at(-1).balance_shares)-Number(sample[0].previous_balance_shares),first:ds[0],last:ds.at(-1)};
}
function sblTrend(raw,quotes,flows,margins,symbol,unit){
  const rows=sblRows(raw||[],symbol),latest=rows.at(-1);
  if(!latest)return small('尚無已驗證借券賣出資料；不以零代替。');
  const prices=historyRows(quotes||[],symbol),map=new Map(rows.map(r=>[r.trading_date,r]));
  const days=[...new Set([...prices.map(r=>r.trading_date),...rows.map(r=>r.trading_date)])].sort().slice(-20);
  const vals=days.map(d=>map.get(d)?.balance_shares??null).map(v=>num(v)?Number(v):null);
  const valid=vals.filter(num),lo=Math.min(...valid),hi=Math.max(...valid),span=Math.max(1,hi-lo);
  const x=i=>12+i*250/Math.max(1,days.length-1),y=v=>18+(hi-v)/span*82;
  const pieces=[];let p=[];
  vals.forEach((v,i)=>{if(!num(v)){if(p.length)pieces.push(p);p=[]}else p.push(x(i)+','+y(v))});if(p.length)pieces.push(p);
  const latestQuote=prices.at(-1),q=prices.find(r=>r.trading_date===latest.trading_date);
  const fullVolume=q&&(volumeUnit(q)||/^https:\/\/(?:www\.twse\.com\.tw\/rwd\/zh\/afterTrading\/MI_INDEX|www\.tpex\.org\.tw\/www\/zh-tw\/afterTrading\/dailyQuotes)\?/.test(String(q.source_url||'')));
  const ratio=fullVolume&&num(q.volume)&&Number(q.volume)>0?Number(latest.sold_shares)/Number(q.volume)*100:null;
  const f=(flows||[]).find(r=>r.symbol===symbol&&r.trading_date===latest.trading_date),m=marginRows(margins||[],symbol).find(r=>r.trading_date===latest.trading_date);
  const fprev=marginRows(margins||[],symbol).find(r=>r.trading_date===days.at(-2));
  const diff=Number(latest.balance_shares)-Number(latest.previous_balance_shares);
  const u=unit==='股'?'股':'張';
  const gap=symbol==='00662'&&days[0]<='2026-11-11'&&days.at(-1)>='2026-11-11';
  return h(React.Fragment,null,
    small(days[0]+' ～ '+days.at(-1)+' · 對齊已取得日期 '+valid.length+'/'+days.length+' 筆；非完整交易日曆。'),
    latestQuote&&latestQuote.trading_date!==latest.trading_date?h('p',{className:'warn'},'借券資料日期與最新行情不同。'):null,
    gap?h('p',{className:'warn'},'00662 2026-11-11 分割停牌異常已隔離；期間變化可能受公司行動影響，不作交易訊號。'):null,
    h('div',{className:'flow-panel'},h('h3',null,'借券賣出餘額'),h('div',{className:'value'},quantity(latest.balance_shares,u)),
      metric('當日餘額增減',quantity(diff,u,true)),metric('當日借券賣出',quantity(latest.sold_shares,u)),metric('當日還券',quantity(latest.returned_shares,u)),metric('當日調整',quantity(latest.adjustment_shares,u,true)),
      metric('借券賣出／同日成交股數',num(ratio)?n(ratio,2)+'%':'--'),
      h('svg',{viewBox:'0 0 350 135',role:'img','aria-label':'借券賣出餘額趨勢'},
        h('rect',{width:350,height:135,fill:'#080e13',rx:4}),
        ...[0,.5,1].map((t,i)=>h('g',{key:i},h('line',{x1:12,x2:262,y1:18+t*82,y2:18+t*82,stroke:'#34434e',strokeDasharray:'2 4'}),h('text',{x:267,y:22+t*82,fontSize:9,fill:'#a9bac7'},n((hi-span*t)/(u==='張'?1000:1),0)))),
        ...pieces.map((pts,i)=>h('polyline',{key:i,points:pts.join(' '),stroke:'#bc83e7',strokeWidth:1.6,fill:'none'})),
        ...vals.map((v,i)=>num(v)?h('circle',{key:i,cx:x(i),cy:y(v),r:2,fill:'#bc83e7'},h('title',null,days[i]+' '+quantity(v,u))):null),
        h('text',{x:12,y:126,fontSize:9,fill:'#a9bac7'},days[0].slice(5)),h('text',{x:262,y:126,fontSize:9,fill:'#a9bac7',textAnchor:'end'},days.at(-1).slice(5))),
      small('縱軸：'+u+'；缺漏斷線，原始股數計算。')),
    ...[5,20].map(k=>{const v=sblWindow(rows,days,k);return h('div',{className:'flow-panel',key:k},h('h3',null,'近'+k+'筆日期統計'),v&&!gap?h(React.Fragment,null,small(v.first+' ～ '+v.last),metric('借券賣出累計',quantity(v.sold,u)),metric('還券累計',quantity(v.returned,u)),metric('調整累計',quantity(v.adjustment,u,true)),metric('期初至期末餘額差',quantity(v.delta,u,true))):small('資料不足或區間含已知公司行動，不計算完整區間統計。'))}),
    h('div',{className:'flow-panel'},h('h3',null,'同日籌碼對照 · '+latest.trading_date),metric('收盤價',n(q?.close)),metric('外資買賣超',quantity(f?.foreign_net_shares,u,true)),metric('投信買賣超',quantity(f?.trust_net_shares,u,true)),metric('融資餘額',balance(m?.margin_balance)),metric('融券餘額',balance(m?.short_balance)),metric('借券賣出餘額增減',quantity(diff,u,true))),
    provenance(latest),small('借券賣出不等於一般借券；還券不等於當日買回。借券賣出可能含避險及鉅額交易；比例僅為報表對照，不推定放空動機。一般借券餘額尚未串接。'));
}

function candleStats(q){
  if(!q||![q.open,q.high,q.low,q.close].every(num))return null;
  const [o,H,L,c]=[q.open,q.high,q.low,q.close].map(Number);
  if(L<=0||H<L||Math.min(o,c)<L||Math.max(o,c)>H)return null;
  const range=H-L;
  return {o,H,L,c,range,body:range?Math.abs(c-o)/range*100:null,upper:range?(H-Math.max(o,c))/range*100:null,lower:range?(Math.min(o,c)-L)/range*100:null,closePos:range?(c-L)/range*100:null,direction:c>o?'紅K':c<o?'綠K':'平盤實體',color:c>o?'#ff8d91':c<o?'#75d9b5':'#dfe8ee'};
}
function levelChart(levels,q){
  const k=candleStats(q),C=num(q?.close)&&Number(q.close)>0?Number(q.close):null;
  const refs=levels.filter(r=>['R2','R1','S1','S2'].includes(r.level_type)).map(r=>({...r,p:(Number(r.low_price)+Number(r.high_price))/2}));
  const values=refs.flatMap(r=>[Number(r.low_price),Number(r.high_price)]).concat(k?[k.H,k.L]:C!==null?[C]:[]);
  if(!values.length)return small('尚無有效價位及行情。');
  const low=Math.min(...values),high=Math.max(...values),span=Math.max(high-low,Math.abs(high)*.001,.01),y=v=>25+(high-Number(v))/span*225;
  const labels=refs.map(r=>({...r,y:y(r.p),color:r.level_type.startsWith('R')?'#ff8d91':'#75d9b5'}));
  if(C!==null)labels.push({level_type:'收盤',p:C,y:y(C),color:'#dfe8ee'});
  labels.sort((a,b)=>a.y-b.y);
  let prev=-10;for(const r of labels){r.ly=Math.max(r.y,prev+29);prev=r.ly}
  if(labels.length&&prev>265){const shift=prev-265;for(const r of labels)r.ly-=shift}
  const delta=v=>C===null?'':((v-C)>0?'+':'')+n(v-C,4)+' 元 ('+((v-C)>0?'+':'')+n((v-C)/C*100,2)+'%)';
  const name={R2:'R2 壓力',R1:'R1 壓力',S1:'S1 支撐',S2:'S2 支撐',收盤:'收盤'};
  const chart=h('svg',{viewBox:'0 0 340 290',role:'img','aria-label':'實際日K棒與樞軸價位，等厚色帶非強度'},
    ...refs.map(r=>{const a=y(r.high_price),b=y(r.low_price),color=r.level_type.startsWith('R')?'#ff8d91':'#75d9b5';return h('g',{key:r.level_type},h('rect',{x:2,y:(a+b)/2-Math.max(8,b-a)/2,width:180,height:Math.max(8,b-a),rx:2,fill:color,opacity:.16}),h('line',{x1:2,x2:182,y1:y(r.p),y2:y(r.p),stroke:color,strokeDasharray:'4 3'}))}),
    C!==null?h('line',{x1:2,x2:182,y1:y(C),y2:y(C),stroke:'#dfe8ee',strokeDasharray:'2 2'}):null,
    k?h('g',null,h('line',{x1:90,x2:90,y1:y(k.H),y2:y(k.L),stroke:k.color,strokeWidth:2}),h('rect',{x:70,y:Math.min(y(k.o),y(k.c)),width:40,height:Math.max(2,Math.abs(y(k.o)-y(k.c))),fill:k.color,stroke:k.color,rx:1})):null,
    ...labels.map(r=>h('g',{key:r.level_type},h('path',{d:'M182 '+r.y+' L193 '+r.ly+' H200',stroke:r.color,fill:'none',opacity:.7}),h('text',{x:204,y:r.ly-2,fill:r.color,fontSize:11,fontWeight:'bold'},name[r.level_type]+' '+(r.low_price!=null&&Number(r.low_price)!==Number(r.high_price)?n(r.low_price,4)+'–'+n(r.high_price,4):n(r.p,4))),r.level_type!=='收盤'?h('text',{x:204,y:r.ly+10,fill:r.color,fontSize:9},delta(r.p)):null)));
  const r1=refs.find(r=>r.level_type==='R1'),s1=refs.find(r=>r.level_type==='S1');
  const location=C!==null&&r1&&s1&&r1.p>s1.p?(C>r1.p?'收盤高於 R1':C<s1.p?'收盤低於 S1':C===r1.p?'收盤位於 R1':C===s1.p?'收盤位於 S1':Math.abs(C-r1.p)<Math.abs(C-s1.p)?'收盤位於 R1／S1 區間偏上':Math.abs(C-r1.p)>Math.abs(C-s1.p)?'收盤位於 R1／S1 區間偏下':'收盤位於 R1／S1 區間中點'):null;
  return h(React.Fragment,null,chart,k?h('div',{className:'ohlc-grid'},...['開','高','低','收'].map((label,i)=>h('div',{key:label},small(label),h('strong',null,n([k.o,k.H,k.L,k.c][i],4))))):small('OHLC 不完整，未繪製K棒。'),
    k?h('div',{className:'flow-panel'},h('h3',null,'日K結構 · '+k.direction),k.range? h(React.Fragment,null,h('div',{className:'candle-parts','aria-label':'上影線、實體、下影線比例'},...[[k.upper,'#8ca4b3'],[k.body,k.color],[k.lower,'#8ca4b3']].map(([v,color],i)=>h('span',{key:i,style:{width:v+'%',background:color}}))),small('上影 '+n(k.upper,1)+'% · 實體 '+n(k.body,1)+'% · 下影 '+n(k.lower,1)+'%'),metric('收盤位於當日高低區間',n(k.closePos,1),'%')):small('高低價相同，比例不適用。')):null,
    location?h('p',{className:'position-note'},location):null,
    refs.length?small('價位線及等厚色帶為樞軸參考，非實證強度；距離為參考價減收盤。'):null);
}
function fold(title,...children){return h('details',{className:'card'},h('summary',null,title),...children)}
function historyRows(raw,symbol){
  const map=new Map();for(const r of raw){if(r.symbol===symbol&&/^\d{4}-\d{2}-\d{2}$/.test(r.trading_date)&&candleStats(r))map.set(r.trading_date,r)}
  return [...map.values()].sort((a,b)=>a.trading_date.localeCompare(b.trading_date)).map(r=>({...r,...candleStats(r)}));
}
function emaSeries(values,p){
  let e=null,buf=[];return values.map(v=>{if(!num(v)){e=null;buf=[];return null}v=Number(v);if(e===null){buf.push(v);if(buf.length<p)return null;e=buf.reduce((a,b)=>a+b,0)/p;return e}e+=(v-e)*2/(p+1);return e});
}
function historyIndicators(rows){
  const c=rows.map(r=>r.c),emas=Object.fromEntries([5,10,20,60,120].map(p=>[p,emaSeries(c,p)]));
  const a=emaSeries(c,12),b=emaSeries(c,26),dif=a.map((v,i)=>num(v)&&num(b[i])?v-b[i]:null),signal=emaSeries(dif,9),hist=dif.map((v,i)=>num(v)&&num(signal[i])?v-signal[i]:null);
  let running=0;const obv=rows.map((r,i)=>{if(!num(r.volume)||Number(r.volume)<0||running===null){running=null;return null}if(i)running+=Math.sign(r.c-rows[i-1].c)*Number(r.volume);return running});
  return {emas,dif,signal,hist,obv};
}
function priceZones(rows){
  const zones=[];
  for(let i=0;i<rows.length;i++){
    const r=rows[i];
    for(const z of zones){if(z.end!==null)continue;
      const broken=z.kind==='support'?r.c<z.lo:r.c>z.hi;
      z.breach=broken?z.breach+1:0;
      if(z.breach>=2){z.end=i;continue}
      const touch=r.L<=z.hi&&r.H>=z.lo;if(touch&&!z.touching&&!broken)z.tests++;z.touching=touch;
    }
    if(i<4)continue;
    const j=i-2,p=rows[j],neighbors=[rows[j-2],rows[j-1],rows[j+1],rows[j+2]];
    for(const kind of ['support','resistance']){
      const sup=kind==='support',anchor=sup?p.L:p.H;
      if(!(sup?neighbors.every(v=>anchor<v.L):neighbors.every(v=>anchor>v.H)))continue;
      const wick=sup?Math.min(p.o,p.c)-p.L:p.H-Math.max(p.o,p.c);
      const w=Math.min(anchor*.015,Math.max(anchor*.002,wick)),lo=sup?anchor:anchor-w,hi=sup?anchor+w:anchor;
      if((sup&&r.c<lo)||(!sup&&r.c>hi))continue;
      zones.push({kind,lo,hi,origin:j,start:i,end:null,breach:0,tests:0,touching:r.L<=hi&&r.H>=lo});
    }
  }
  return zones;
}
function HistoryView({raw,symbol}){
  const [count,setCount]=useState(30),[overlay,setOverlay]=useState(true),[emaOn,setEmaOn]=useState(true);
  const scroll=React.useRef(null);
  const rows=historyRows(raw||[],symbol),ind=historyIndicators(rows),zones=priceZones(rows),offset=Math.max(0,rows.length-count),visible=rows.slice(offset);
  useEffect(()=>{if(scroll.current)scroll.current.scrollLeft=scroll.current.scrollWidth},[symbol,count,rows.length]);
  if(!rows.length)return card(h('h2',null,'歷史日K與動態支撐壓力'),small('尚無可用 OHLC 資料。'));
  const active=zones.filter(z=>z.end===null),shown=zones.filter(z=>(z.end??rows.length-1)>=offset).slice(-40);
  const W=Math.max(340,visible.length*9+64),left=8,right=W-56,dx=(right-left)/visible.length,x=i=>left+(i-offset+.5)*dx;
  const prices=visible.flatMap(r=>[r.H,r.L]).concat(emaOn?Object.values(ind.emas).flatMap(v=>v.slice(offset).filter(num)):[]),lo=Math.min(...prices),hi=Math.max(...prices),span=Math.max(hi-lo,hi*.005,.01),y=v=>18+(hi-v)/span*270;
  const segment=(a,b)=>[Math.max(left,x(Math.max(offset,a))-.5*dx),Math.min(right,x(Math.min(rows.length-1,b))+.5*dx)];
  const band=(z,i,color,alpha)=>{const [x1,x2]=segment(z.start,z.end??rows.length-1),top=Math.max(18,y(z.hi)),bottom=Math.min(288,y(z.lo));return x2>x1&&bottom>top?h('g',{key:i},h('rect',{x:x1,y:top,width:x2-x1,height:bottom-top,fill:color,opacity:alpha}),h('line',{x1,x2,y1:top,y2:top,stroke:color,strokeWidth:.8,opacity:.8,strokeDasharray:z.end!=null?'3 3':undefined}),h('line',{x1,x2,y1:bottom,y2:bottom,stroke:color,strokeWidth:.8,opacity:.8,strokeDasharray:z.end!=null?'3 3':undefined})):null};
  const overlaps=[];if(overlay){for(const a of shown.filter(z=>z.kind==='support'))for(const b of shown.filter(z=>z.kind==='resistance')){
    const lo=Math.max(a.lo,b.lo),hi=Math.min(a.hi,b.hi),start=Math.max(a.start,b.start),end=Math.min(a.end??rows.length-1,b.end??rows.length-1);
    if(lo<hi&&start<=end&&end>=offset)overlaps.push({lo,hi,start,end});
  }}
  const line=(series,color,key,py=y)=>{let paths=[],points=[];for(let j=offset;j<rows.length;j++){const v=series[j];if(!num(v)){if(points.length)paths.push(points);points=[];continue}points.push(x(j)+','+py(v))}if(points.length)paths.push(points);return paths.map((p,i)=>h('polyline',{key:key+'-'+i,points:p.join(' '),fill:'none',stroke:color,strokeWidth:1.2}))};
  const emaColors={5:'#efbb43',10:'#55c6dc',20:'#bc83e7',60:'#c6ccd0',120:'#e16cae'};
  const latest=rows.at(-1),volOK=visible.every(r=>num(r.volume)&&Number(r.volume)>=0),vmax=Math.max(1,...visible.map(r=>Number(r.volume)||0));
  const macReady=ind.hist.some(num);const macValues=[...ind.dif.slice(offset),...ind.signal.slice(offset),...ind.hist.slice(offset)].filter(num),macMax=Math.max(.01,...macValues.map(Math.abs)),my=v=>404-v/macMax*27;
  const obs=ind.obv.slice(offset).filter(num),obMin=Math.min(...obs),obMax=Math.max(...obs),oy=v=>500-(v-obMin)/Math.max(1,obMax-obMin)*48;
  const grid=[0,1,2,3,4].map(i=>{const v=hi-span*i/4;return h('g',{key:i},h('line',{x1:left,x2:right,y1:y(v),y2:y(v),stroke:'#293943',strokeDasharray:'2 4'}),h('text',{x:right+4,y:y(v)+4,fill:'#a9bac7',fontSize:10},n(v,2)))});
  const svg=h('svg',{viewBox:'0 0 '+W+' 530',width:W,style:{maxWidth:'none',display:'block'},role:'img','aria-label':'未還原日K、歷史轉折參考區間、EMA、VOL、MACD與OBV'},
    h('rect',{width:W,height:530,fill:'#080e13',rx:4}),...grid,
    ...(overlay?shown.map((z,i)=>band(z,'zone'+i,z.kind==='support'?'#ef4141':'#26c35a',z.end===null?.42:.16)):[]),
    ...(overlay?overlaps.map((z,i)=>band(z,'overlap'+i,'#e6bf30',.58)):[]),
    ...(emaOn?Object.entries(ind.emas).flatMap(([p,series])=>line(series,emaColors[p],'ema'+p)):[]),
    ...visible.map((r,i)=>{const xx=x(offset+i),color=r.color;return h('g',{key:r.trading_date},h('title',null,r.trading_date+' 開 '+r.o+' 高 '+r.H+' 低 '+r.L+' 收 '+r.c),h('line',{x1:xx,x2:xx,y1:y(r.H),y2:y(r.L),stroke:color}),h('rect',{x:xx-Math.min(3,dx*.32),y:Math.min(y(r.o),y(r.c)),width:Math.min(6,dx*.64),height:Math.max(1.5,Math.abs(y(r.o)-y(r.c))),fill:color}))}),
    h('line',{x1:left,x2:right,y1:y(latest.c),y2:y(latest.c),stroke:'#dce7ee',strokeDasharray:'3 3'}),h('text',{x:right+4,y:y(latest.c)+4,fill:'#fff',fontSize:10},n(latest.c,2)),
    h('text',{x:left,y:306,fill:'#a9bac7',fontSize:10},'VOL'+(volOK?'':' · 缺資料')),
    ...(volOK?visible.map((r,i)=>h('rect',{key:'vol'+i,x:x(offset+i)-Math.min(3,dx*.32),y:358-Number(r.volume)/vmax*43,width:Math.min(6,dx*.64),height:Number(r.volume)/vmax*43,fill:r.color})):[]),
    h('text',{x:left,y:375,fill:'#a9bac7',fontSize:10},macReady?'MACD 12/26/9':'MACD · 至少需34筆日K'),
    h('line',{x1:left,x2:right,y1:404,y2:404,stroke:'#52646e'}),
    ...visible.map((r,i)=>{const v=ind.hist[offset+i];return num(v)?h('rect',{key:'mac'+i,x:x(offset+i)-Math.min(3,dx*.32),y:Math.min(404,my(v)),width:Math.min(6,dx*.64),height:Math.abs(my(v)-404),fill:v>=0?'#ff6666':'#36c66c'}):null}),
    ...(macReady?line(ind.dif,'#efbb43','dif',my):[]),...(macReady?line(ind.signal,'#55c6dc','signal',my):[]),
    h('text',{x:left,y:447,fill:'#a9bac7',fontSize:10},'OBV · 已取得序列起始為 0'),
    ...(obs.length>1?line(ind.obv,'#efbb43','obv',oy):[]),
    ...visible.map((r,i)=>i===0||i===visible.length-1||i%10===0?h('text',{key:'date'+i,x:x(offset+i),y:523,fill:'#a9bac7',fontSize:9,textAnchor:i===0?'start':'middle'},r.trading_date.slice(5)):null));
  const nearest=(kind)=>active.filter(z=>z.kind===kind).sort((a,b)=>Math.max(a.lo-latest.c,latest.c-a.hi,0)-Math.max(b.lo-latest.c,latest.c-b.hi,0)).slice(0,2);
  const zoneSummary=h('div',{className:'flow-panel'},h('h3',null,'近期未失效區間 · 參考'),
    ...['support','resistance'].map(kind=>h('div',{key:kind},h('strong',{style:{color:kind==='support'?'#ff8d91':'#55d978'}},kind==='support'?'紅色支撐':'綠色壓力'),...nearest(kind).map(z=>h('div',{key:z.start,className:'metric'},h('span',null,n(z.lo,2)+' – '+n(z.hi,2),h('small',{style:{display:'block'}},'確認 '+date(rows[z.start].trading_date)+' · 後續接觸 '+z.tests+' 次')),h('strong',null,latest.c<z.lo?'上方 '+n(z.lo-latest.c,2):latest.c>z.hi?'下方 '+n(latest.c-z.hi,2):'區內'))),nearest(kind).length?null:small('尚無符合條件區間'))),
    small('接觸次數並非回測成功次數；未失效不等於有效買賣訊號。'));
  return card(h('h2',null,'歷史日K與動態支撐壓力'),small('已取得 '+rows.length+' 筆日K · '+date(rows[0].trading_date)+' ～ '+date(latest.trading_date)),
    h('div',{className:'row history-controls'},...[30,60,120,250].map(c=>h('button',{key:c,'aria-pressed':c===count,onClick:()=>setCount(c)},c+'筆')),h('button',{'aria-pressed':overlay,onClick:()=>setOverlay(v=>!v)},'區間'),h('button',{'aria-pressed':emaOn,onClick:()=>setEmaOn(v=>!v)},'EMA')),
    rows.length<5?small('至少5筆有效日K才可能形成確認轉折區。'):small('顯示 '+visible.length+'/'+count+' 筆；可左右滑動圖表。'),
    h('div',{ref:scroll,className:'history-scroll'},svg),
    h('div',{className:'row'},h('small',{style:{color:'#ff7777'}},'■ 支撐'),h('small',{style:{color:'#55d978'}},'■ 壓力'),h('small',{style:{color:'#e6bf30'}},'■ 多空重疊（非換手證據）')),
    overlay?zoneSummary:null,
    emaOn?h('div',{className:'row'},...Object.entries(ind.emas).map(([p,v])=>h('small',{key:p,style:{color:emaColors[p]}},'EMA'+p+' '+n(v.at(-1),2)))):null,
    small('轉折區在右側2根日K完成後才確認；區寬依影線，限制為轉折價0.2%–1.5%。連續2筆收盤越界即失效，淡色為已失效；不自動轉換角色。'),
    small('目前有效支撐 '+active.filter(z=>z.kind==='support').length+' 區、壓力 '+active.filter(z=>z.kind==='resistance').length+' 區。圖上僅顯示最近40個相關區間。'),
    small('未還原權息、可能有缺漏交易日；EMA/MACD/OBV 為已取得序列計算，非券商完整歷史值。區間是研究假設，尚未回測。'));
}

function PeriodHistory({raw,symbol}){
  const [period,setPeriod]=useState('day');
  const options={day:'日 K',week:'週 K',month:'月 K'};
  return h(React.Fragment,null,card(h('div',{className:'row history-controls',role:'group','aria-label':'K 線週期'},
    ...Object.entries(options).map(([periodKey,label])=>h('button',{type:'button',key:periodKey,'aria-pressed':period===periodKey,onClick:()=>setPeriod(periodKey)},label)),
    small('原始行情 · 未還原'))),
    period==='day'?h(HistoryView,{key:symbol,raw,symbol}):h(AggregatedHistory,{key:symbol+period,raw,symbol,period,label:options[period]}));
}
function AggregatedHistory({raw,symbol,period,label}){
  const [include,setInclude]=useState(false),[limit,setLimit]=useState(period==='week'?30:12);
  const scroll=React.useRef(null);
  const asOf=taipeiDay(),days=historyRows(raw||[],symbol),bars=periodCandles(days,period,asOf);
  const prior=bars.filter(r=>!r.ongoing),current=bars.find(r=>r.ongoing),visible=(include?bars:prior).slice(-limit);
  const chart=h(React.Fragment,null);
  useEffect(()=>{if(scroll.current)scroll.current.scrollLeft=scroll.current.scrollWidth},[visible.length,limit,include]);
  const rec=(r,heading)=>h('div',{className:'flow-panel'},
    h('h3',null,heading),small(r.start+' ～ '+r.end+' · 實有日 K '+r.sessions+' 筆（'+r.first+' ～ '+r.last+'）'),
    h('div',{className:'ohlc-grid'},...[['開',r.o],['高',r.H],['低',r.L],['收',r.c]].map(([l,v])=>h('div',{key:l},small(l),h('br'),h('strong',null,n(v))))),
    small('已取得日 K 成交量：'+(r.volume===null?'來源單位未齊，不加總':n(r.volume,0)+' 股')),
    r.windowStart?h('p',{className:'warn'},'位於歷史資料起點，可能不是完整週期。'):null);
  let graph=chart;
  if(visible.length){
    const W=Math.max(340,visible.length*17+62),left=11,right=W-56,dx=(right-left)/visible.length;
    const hi=Math.max(...visible.map(r=>r.H)),lo=Math.min(...visible.map(r=>r.L)),span=Math.max(.01,hi*.005,hi-lo),y=v=>16+(hi-v)/span*213;
    const maxV=Math.max(1,...visible.map(r=>r.volume??0));
    graph=h('div',{ref:scroll,className:'history-scroll'},h('svg',{viewBox:'0 0 '+W+' 325',width:W,style:{maxWidth:'none',display:'block'},role:'img','aria-label':'原始'+label+'及可核成交量'},
      ...[0,1,2,3,4].map(i=>{const v=hi-span*i/4;return h('g',{key:'g'+i},h('line',{x1:left,x2:right,y1:y(v),y2:y(v),stroke:'#293943',strokeDasharray:'2 4'}),h('text',{x:right+4,y:y(v)+4,fill:'#a9bac7',fontSize:10},n(v)));}),
      h('text',{x:left,y:245,fill:'#a9bac7',fontSize:10},'VOL · 股'+(visible.some(r=>r.volume===null)?'（有缺值）':'')),
      ...visible.map((r,i)=>{
        const x=left+(i+.5)*dx,color=r.c>=r.o?'#ff7777':'#55d978',partial=r.ongoing||r.windowStart,w=Math.min(12,dx*.62);
        return h('g',{key:r.start},h('title',null,r.start+' ～ '+r.end+' 開 '+r.o+' 高 '+r.H+' 低 '+r.L+' 收 '+r.c+(partial?'（未完或窗口起點）':'')),
          h('line',{x1:x,x2:x,y1:y(r.H),y2:y(r.L),stroke:color}),
          h('rect',{x:x-w/2,y:Math.min(y(r.o),y(r.c)),width:w,height:Math.max(2,Math.abs(y(r.o)-y(r.c))),fill:partial?'none':color,stroke:color,strokeDasharray:partial?'2 2':undefined}),
          r.volume===null?h('text',{x,y:299,fill:'#a9bac7',fontSize:10,textAnchor:'middle'},'–'):h('rect',{x:x-w/2,y:301-(r.volume/maxV)*48,width:w,height:(r.volume/maxV)*48,fill:color,opacity:partial?.5:.9}),
          i===0||i===visible.length-1||i%Math.max(3,Math.ceil(visible.length/7))===0?h('text',{x,y:319,fill:'#a9bac7',fontSize:9,textAnchor:i===0?'start':'middle'},period==='week'?r.start.slice(5):r.start.slice(0,7)):null);
      })));
  }
  const verifiedWarmup=prior.filter(r=>!r.windowStart).length;
  const warmup=verifiedWarmup<34?'歷史已結束且非窗口起點的 '+label+' 只有 '+verifiedWarmup+' 根；MACD 12/26/9 至少需 34 根，資料不足。':'已有 '+verifiedWarmup+' 根已結束且非窗口起點的 '+label+'；週／月指標仍需核對缺日及暖機，這版不顯示。';
  return card(h('h2',null,'原始'+label),
    small(period==='week'?'以台北時間週一至週日分組。':'以台北時間的曆月分組。'),
    h('div',{className:'row history-controls'},...(period==='week'?[12,30,60]:[6,12,24]).map(x=>h('button',{type:'button',key:x,'aria-pressed':limit===x,onClick:()=>setLimit(x)},x+' 根')),current?h('button',{type:'button','aria-pressed':include,onClick:()=>setInclude(v=>!v)},'圖上顯示本期'):null),
    visible.length?graph:small('目前沒有可顯示的已結束週期。'),
    prior.length?rec(prior.at(-1),'最近已結束週期'):null,current?rec(current,period==='week'?'本週累計 · 不含未入庫行情':'本月累計 · 不含未入庫行情'):small('本期尚無已入庫日 K。'),
    h('p',{className:'warn'},warmup),
    small('圖上空心表示本期累計或歷史起點。週期已結束不代表逐日完整；停牌或缺日不補值。未還原權息、未接回測。'));
}

const monetaryNames=['上市法人','上櫃法人（全部有價證券）','上櫃法人（股票）'];
const monetaryKeys=['foreign_net','trust_net','dealer_net'];
const monetaryLabels=['外資','投信','自營商','三大法人合計'];
const monetaryColors=['#efbb43','#55c6dc','#bc83e7','#e0e6ed'];
const money=v=>num(v)?(Number(v)>0?'+':'')+n(Number(v)/1e8,2)+' 億元':'--';
function moneyValues(r){
  if(!r||!monetaryKeys.every(k=>num(r[k])&&Number.isSafeInteger(Number(r[k]))))return null;
  const v=monetaryKeys.map(k=>Number(r[k]));return [...v,v.reduce((a,b)=>a+b,0)];
}
function moneyRows(raw){
  return raw.filter(r=>r.session==='institutional'&&monetaryNames.includes(r.instrument)&&/^\d{4}-\d{2}-\d{2}$/.test(r.trading_date)&&moneyValues(r)&&(
    r.instrument===monetaryNames[0]?/^https:\/\/www\.twse\.com\.tw\/rwd\/zh\/fund\/BFI82U\?/.test(r.source_url||''):
    /^https:\/\/www\.tpex\.org\.tw\/www\/zh-tw\/insti\/summary\?/.test(r.source_url||'')&&new RegExp('(?:[?&])prod='+(r.instrument===monetaryNames[1]?'0':'1')+'(?:&|$)').test(r.source_url||'')
  ));
}
function moneyPeriod(map,days,k){
  const sample=days.slice(-k).map(d=>moneyValues(map.get(d)));
  return sample.length===k&&sample.every(Boolean)?monetaryLabels.map((_,i)=>sample.reduce((a,v)=>a+v[i],0)):null;
}
function MarketMoney({raw,indexRows,readError}){
  const [scope,setScope]=useState(0);
  const rows=moneyRows(raw||[]);
  const days=[...new Set(rows.map(r=>r.trading_date))].sort().slice(-20);
  const latest=days.at(-1);
  const indexDate=(indexRows||[]).filter(r=>r.instrument==='加權指數'&&num(r.close)).map(r=>r.trading_date).sort().at(-1);
  function renderMarket(name){
    const map=new Map(rows.filter(r=>r.instrument===name).map(r=>[r.trading_date,r]));
    const row=map.get(latest),v=moneyValues(row),coverage=days.filter(d=>map.has(d)).length;
    const vals=monetaryLabels.map((_,i)=>{let sum=0,gap=false;return days.map(d=>{const a=moneyValues(map.get(d));if(!a)gap=true;if(gap)return null;sum+=a[i];return sum})});
    const good=vals.flat().filter(num),hi=Math.max(0,...good),lo=Math.min(0,...good),span=Math.max(1,hi-lo);
    const x=i=>12+i*250/Math.max(1,days.length-1),y=a=>18+(hi-a)/span*92;
    return h('section',{className:'flow-panel',key:name},h('h3',null,name),small((latest||'未取得')+' · 歷史覆蓋 '+coverage+'/20 筆'),
      ...monetaryLabels.map((label,i)=>h('div',{className:'metric',key:label},h('span',null,label),h('strong',{className:cls(v?.[i])},money(v?.[i])))),
      row?provenance(row):small('最新共同日期無此市場資料，不沿用前一日。'),
      ...[5,20].map(k=>{const p=moneyPeriod(map,days,k);return h('details',{key:k},h('summary',null,'近'+k+'筆日期累計'),p?h(React.Fragment,null,small(days.at(-k)+' ～ '+latest),...monetaryLabels.map((label,i)=>metric(label,money(p[i])))):small('資料不足，不計算完整區間。'))}),
      good.length?h('details',null,h('summary',null,'法人累計趨勢圖'),
        h('svg',{viewBox:'0 0 350 145',role:'img','aria-label':name+'法人累計金額'},
          h('rect',{width:350,height:145,fill:'#080e13',rx:4}),
          ...[hi,0,lo].filter((a,i,b)=>b.indexOf(a)===i).map(a=>h('g',{key:a},h('line',{x1:12,x2:262,y1:y(a),y2:y(a),stroke:'#53616b',strokeDasharray:'3 4'}),h('text',{x:267,y:y(a)+4,fill:'#a9bac7',fontSize:9},n(a/1e8,1)))),
          ...vals.map((a,i)=>h('g',{key:i},h('polyline',{points:a.map((v,j)=>num(v)?x(j)+','+y(v):null).filter(Boolean).join(' '),stroke:monetaryColors[i],strokeWidth:1.6,fill:'none'}),...a.map((v,j)=>num(v)?h('circle',{key:j,cx:x(j),cy:y(v),r:1.8,fill:monetaryColors[i]},h('title',null,days[j]+' '+money(v))):null))),
          h('text',{x:12,y:135,fill:'#a9bac7',fontSize:9},days[0]?.slice(5)),h('text',{x:262,y:135,textAnchor:'end',fill:'#a9bac7',fontSize:9},latest?.slice(5))),
        h('div',{className:'row'},...monetaryLabels.map((label,i)=>h('small',{key:label,style:{color:monetaryColors[i]}},label))),small('縱軸：億元。缺漏後停止累計，不補零。')):null);
  }
  return card(h('h2',null,'大盤法人資金流向'),small('原始金額：新台幣元，顯示億元；外資不含外資自營商。'),readError,
    indexDate&&latest&&indexDate!==latest?h('p',{className:'warn'},'法人日期 '+latest+' 與加權指數 '+indexDate+' 不一致。'):null,
    days.length?null:small('尚未取得已驗證大盤法人資料。'),
    renderMarket(monetaryNames[0]),
    h('div',{className:'row',role:'group','aria-label':'上櫃統計範圍'},...['全部有價證券','股票'].map((label,i)=>h('button',{key:label,'aria-pressed':scope===i,onClick:()=>setScope(i)},label))),
    renderMarket(monetaryNames[scope+1]),small('上市官方報表與上櫃範圍分開顯示；不把股票與全部有價證券重複加總。近5／20筆以取得日期為準，不保證完整交易日曆。外資期貨部位尚未串接。'));
}

const codes=['總覽','消息','個股','價位','設定'];
function App(){
const [tab,T]=useState('總覽'),[mode,M]=useState('盤前'),[cfg,C]=useState(readConfig),[draft,D]=useState(readConfig),[notice,N]=useState(''),[busy,B]=useState(false),[refresh,F]=useState(0),[data,A]=useState({}),[errs,E]=useState({}),[stock,S]=useState(''),[symbol,Y]=useState(''),[detail,Q]=useState({}),[de,DE]=useState({}),[df,DF]=useState('全部');
const [unit,U]=useState(()=>{try{return localStorage.getItem('twsc-quantity-unit')==='股'?'股':'張'}catch{return '張'}});
const setUnit=u=>{U(u);try{localStorage.setItem('twsc-quantity-unit',u)}catch{}};
const unitControl=h('div',{className:'row',role:'group','aria-label':'股數顯示單位'},...['張','股'].map(u=>h('button',{key:u,'aria-pressed':unit===u,onClick:()=>setUnit(u),style:{padding:'5px 12px'}},u)));
const [searchOpen,SO]=useState(false),[searchMessage,SM]=useState('');
const connected=valid(cfg);
useEffect(()=>{let live=true;A({});E({});if(!connected)return;B(true);const items=[['market_daily',{session:'neq.institutional',order:'trading_date.desc,retrieved_at.desc',limit:'150'}],['market_flows',{session:'eq.institutional',order:'trading_date.desc,instrument.asc',limit:'90'},'market_daily'],['news_events',{order:'published_at.desc.nullslast',limit:'100'}]];Promise.all(items.map(async([t,p,table])=>{try{const v=await query(cfg,table||t,p);if(live)A(x=>({...x,[t]:v}))}catch(e){if(live)E(x=>({...x,[t]:e.message}))}})).finally(()=>{if(live)B(false)});return()=>{live=false}},[cfg,refresh]);
useEffect(()=>{let live=true;if(!connected)return;loadStockMaster(cfg).then(v=>{if(live)A(x=>({...x,stocks:v}))}).catch(e=>{if(live)E(x=>({...x,stocks:e.message}))});return()=>{live=false}},[cfg,refresh]);
useEffect(()=>{let live=true;Q({});DE({});if(!connected||!symbol)return;const items=[['stock_daily','trading_date',250],['fundamentals','period_end',12],['institutional_flows','trading_date',20],['margin_short','trading_date',20],['sbl_short_daily','trading_date',20],['shareholder_weekly','observation_date',12],['price_levels','trading_date',30]];Promise.all(items.map(async([t,d,l])=>{try{const v=await query(cfg,t,{symbol:'eq.'+symbol,order:d+'.desc',limit:String(l)});if(live)Q(x=>({...x,[t]:v}))}catch(e){if(live)DE(x=>({...x,[t]:e.message}))}}));return()=>{live=false}},[cfg,symbol,refresh]);
function save(){const c={url:draft.url.trim().replace(/\/$/,''),key:draft.key.trim()};if(!valid(c)){N('只接受 Supabase Project URL 與 publishable / anon key；請勿輸入私密金鑰。');return}localStorage.setItem('twsc-public-config',JSON.stringify(c));C(c);N('公開連線設定已儲存在此瀏覽器；讀取結果請查看總覽。');T('總覽')}
const err=(t,detailMode=false)=>{const e=(detailMode?de:errs)[t];return e?h('p',{className:'warn'},'讀取失敗：'+e):null};
const market=[...new Map((data.market_daily||[]).map(r=>[r.instrument+'|'+r.session,r]).reverse()).values()].reverse();
const quote=detail.stock_daily?.[0],month=detail.fundamentals?.find(r=>r.period_type==='monthly'),quarter=detail.fundamentals?.find(r=>r.period_type==='quarterly'),flow=detail.institutional_flows?.[0],margin=detail.margin_short?.[0],holder=detail.shareholder_weekly?.[0];
const savedLevels=(detail.price_levels||[]).filter(r=>quote?.trading_date&&r.trading_date===quote.trading_date&&num(r.low_price)&&num(r.high_price));const fallback=localPivot(quote);const hasAll=['R1','R2','S1','S2'].every(k=>savedLevels.some(r=>r.level_type===k));const useLocal=!hasAll&&fallback.length>0;const levels=useLocal?fallback:savedLevels;const ldate=levels[0]?.trading_date;
const levelsView=card(h('h2',null,'支撐壓力與日K結構'),small('依據交易日 '+date(quote?.trading_date)+' · '+(ldate?(useLocal?'本機備援計算':'資料庫已存價位'):'尚無樞軸價位')),err('price_levels',true),levelChart(levels,quote),h('div',{className:'muted'},source(levels[0]||quote)),small('失效條件：尚未建立交易假設；S1/S2 不自動視為停損價。未依跳動單位取整。'));
const matches=stockMatches(data.stocks||[],stock),selectedStock=data.stocks?.find(r=>r.symbol===symbol);
function chooseStock(r){const code=r.symbol;S(code+' '+r.name);SO(false);SM('');if(code!==symbol){Q({});DE({});Y(code)}}
function submitStock(e){e.preventDefault();const term=stockText(stock);if(!term){SM('請輸入股票名稱或代號');SO(true);return}
  const exact=matches.filter(r=>stockText(r.symbol)===term||stockText(r.name)===term||stockText(r.symbol+' '+r.name)===term);
  if(exact.length===1){chooseStock(exact[0]);return}
  if(matches.length===1){chooseStock(matches[0]);return}
  SO(true);SM(!data.stocks?'股票主檔尚未讀取完成，請稍後重試':matches.length?'請從搜尋結果選擇股票':'找不到符合的股票，請確認名稱或代號');
}
const stockPicker=card(h('h2',null,'查詢個股'),h('form',{onSubmit:submitStock},h('div',{className:'row'},h('input',{value:stock,onChange:e=>{S(e.target.value);SO(true);SM('')},onFocus:()=>SO(true),onKeyDown:e=>{if(e.key==='Escape')SO(false)},placeholder:'輸入中文名稱或代號',maxLength:60,autoComplete:'off',autoCapitalize:'off','aria-label':'股票名稱或代號',required:true,style:{flex:1,minWidth:0}}),h('button',{type:'submit'},'查詢'))),
  err('stocks'),small(data.stocks?'已載入 '+n(data.stocks.length,0)+' 檔股票／ETF 主檔':'正在取得股票主檔；若讀取失敗請按更新'),
  searchMessage?h('p',{className:'warn',role:'status'},searchMessage):null,
  searchOpen&&stockText(stock)&&data.stocks?h('div',{className:'stock-results',role:'group','aria-label':'股票搜尋結果'},
    matches.length?small('找到 '+n(matches.length,0)+' 檔'+(matches.length>20?'，先顯示20檔，請縮小關鍵字':'')):small('沒有符合的股票'),
    ...matches.slice(0,20).map(r=>h('button',{type:'button',className:'stock-result',key:r.symbol,onClick:()=>chooseStock(r)},h('span',null,h('strong',null,r.symbol+' '+r.name)),h('small',null,({TWSE:'上市',TPEx:'上櫃',ETF:'ETF'})[r.market]||r.market||'')))):null,
  symbol?h('small',null,'目前查詢：'+symbol+' '+(selectedStock?.name||'')):null);
let body;
if(tab==='總覽')body=h(React.Fragment,null,h('div',{className:'row'},...['盤前','盤中','盤後'].map(m=>h('button',{key:m,'aria-pressed':mode===m,onClick:()=>M(m)},m))),card(small('今日行動 · '+mode),h('div',{className:'value'},market.length?'先核對資料日期':'等待資料'),h('p',null,mode==='盤前'?'國際市場、期貨、重大消息、支撐壓力及不交易條件。':mode==='盤中'?'V1 非即時行情；盤中請以券商報價及量價為準。':'核對收盤、法人與事件，更新隔日關鍵價位。')),h('h2',null,'市場總覽'),err('market_daily'),h('div',{className:'grid'},...(market.length?market.map(r=>card(small(r.instrument+' · '+r.session),h('div',{className:'value '+cls(r.change_pct)},n(r.close)),h('div',{className:cls(r.change_pct)},num(r.change_pct)?n(r.change_pct)+'%':'--'),provenance(r))):['加權指數','櫃買指數','台指期','半導體30期','日經225','KOSPI','Nasdaq','費城半導體'].map(x=>card(small(x),h('div',{className:'value'},'--'),small('未取得'))))),h(MarketMoney,{raw:data.market_flows||[],indexRows:data.market_daily||[],readError:err('market_flows')}),card(h('h2',null,'重大消息'),...(data.news_events||[]).filter(x=>x.importance==='high').slice(0,3).map(x=>h('p',{key:x.id},x.title,' ',source(x))),!(data.news_events||[]).some(x=>x.importance==='high')?small('未匯入重大消息，不代表沒有重大事件。'):null));
else if(tab==='消息'){const rows=(data.news_events||[]).filter(r=>df==='全部'||df==='官方'&&r.verification==='official'||df==='國際'&&r.scope==='international'||df==='高重要'&&r.importance==='high');body=h(React.Fragment,null,h('div',{className:'row'},...['全部','官方','國際','高重要'].map(x=>h('button',{key:x,'aria-pressed':df===x,onClick:()=>DF(x)},x))),err('news_events'),...rows.map(r=>card(small(r.source_name+' · '+(r.published_at?new Date(r.published_at).toLocaleString('zh-TW',{timeZone:'Asia/Taipei'}):'未標示發布時間')),h('h2',null,r.title),h('p',null,r.summary||''),small('查證：'+r.verification+' · 重要度：'+r.importance+' · 事件：'+date(r.event_date)),h('p',null,source(r)))),rows.length?null:card('尚無符合條件的已匯入消息。'),card(h('h2',null,'指定來源'),...sites.map(([t,u])=>h('div',{className:'metric',key:t},h('a',{href:u,target:'_blank',rel:'noopener noreferrer'},t)))));}
else if(tab==='個股'||tab==='價位')body=h(React.Fragment,null,stockPicker,symbol?card(h('h2',null,symbol+' '+(selectedStock?.name||'')),h('div',{className:'value'},n(quote?.close)),provenance(quote),err('stock_daily',true),metric('成交量',volumeUnit(quote)?quantity(quote?.volume,unit):n(quote?.volume,0)),!volumeUnit(quote)&&num(quote?.volume)?small('原始成交量：來源單位未確認，不換算'):null):null,symbol?h(PeriodHistory,{key:symbol,raw:detail.stock_daily||[],symbol}):null,symbol?fold('每日樞軸與單日K棒參考',levelsView):null,tab==='個股'&&symbol?card(h('div',{className:'row spread'},h('h2',{style:{margin:0}},'籌碼面 · 優先'),unitControl),small('1 張＝1,000 股；顯示整數，累計採原始股數。外資不含外資自營商；自營商含自行及避險。各圖獨立比例尺。'),err('institutional_flows',true),...[1,5,20].map(count=>flowChart(detail.institutional_flows||[],count,unit)),provenance(flow),small('近5／20筆不保證為連續交易日。')):null,tab==='個股'&&symbol?fold('法人累計／連續買賣與交叉觀察',flowTrend(detail.institutional_flows||[],detail.stock_daily||[],detail.margin_short||[],symbol,unit)):null,tab==='個股'&&symbol?fold('融資融券／借券 · 20筆趨勢',err('margin_short',true),marginTrend(detail.margin_short||[],symbol,quote)):null,tab==='個股'&&symbol?fold('借券賣出 · 20筆趨勢',err('sbl_short_daily',true),sblTrend(detail.sbl_short_daily||[],detail.stock_daily||[],detail.institutional_flows||[],detail.margin_short||[],symbol,unit)):null,tab==='個股'&&symbol?fold('千張大戶／ETF',err('shareholder_weekly',true),metric('大戶持股比例（週）',n(holder?.large_holder_pct),'%'),provenance(holder),small('ETF 持股異動尚未串接。')):null,tab==='個股'&&symbol?fold('基本面 · 優先',err('fundamentals',true),monthlyRevenuePanel(month),metric('季毛利率',n(quarter?.gross_margin_pct),'%'),metric('季營益率',n(quarter?.operating_margin_pct),'%'),metric('季 EPS',n(quarter?.eps)),metric('營業現金流',n(quarter?.operating_cash_flow,0)),provenance(quarter)):null,tab==='個股'&&symbol?fold('技術面 · 輔助',small('日 K 保留 EMA、VOL、MACD、OBV。週／月 K 先顯示未還原價格及可核成交量；其他週期指標及分 K 尚待驗收。')):null);
else body=card(h('h2',null,'公開資料庫連線'),h('p',null,'僅使用公開 publishable key 或舊版 anon key；禁止 service_role、secret key 或資料庫密碼。'),h('label',null,'Project URL',h('input',{value:draft.url,onChange:e=>D({...draft,url:e.target.value}),placeholder:'https://xxxxx.supabase.co',autoCapitalize:'none'})),h('label',null,'Publishable / anon key',h('input',{type:'password',value:draft.key,onChange:e=>D({...draft,key:e.target.value}),autoComplete:'off'})),h('div',{className:'row'},h('button',{onClick:save},'儲存並測試'),h('button',{onClick:()=>{localStorage.removeItem('twsc-public-config');C({url:'',key:''});D({url:'',key:''});N('已移除本機連線設定')}} ,'清除設定')),h('p',{className:'warn'},notice),small('V1 公開市場資料唯讀；個人持股／交易不匯出至公開網站，登入模組尚未實作。'));
return h(React.Fragment,null,h('main',null,h('header',null,h('div',null,small('TW STOCK CONTROL · V1.2'),h('h1',null,'台股實戰總控台')),h('button',{disabled:busy,onClick:()=>F(x=>x+1)},busy?'讀取中':'更新')),h('p',{className:connected?'muted':'warn'},!connected?'未設定資料庫 · 所有數值為空，不是即時行情':busy?'正在讀取資料':Object.keys(errs).length?'部分讀取失敗 · 檢查設定':'已設定公開連線 · 資料日期依各筆標示'),body),h('nav',{'aria-label':'主選單'},...codes.map((t,i)=>h('button',{key:t,className:tab===t?'active':'',onClick:()=>T(t),'aria-pressed':tab===t},['▦','▤','◫','◎','⚙'][i],h('br'),t))));
}
createRoot(document.getElementById('root')).render(h(App));
if('serviceWorker'in navigator)window.addEventListener('load',()=>navigator.serviceWorker.register('./sw.js').catch(()=>{}));
