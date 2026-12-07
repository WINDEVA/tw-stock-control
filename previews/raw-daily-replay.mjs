import { replayDailyBars } from '../raw-daily-replay.mjs';

const symbol='9999'; // Internal fixture identifier; never shown as a real security.
const bounds=Object.freeze({symbol,firstSession:'2026-07-06',latestCompletedSession:'2026-07-14',asOfTaipeiDate:'2026-07-15'});
const fixture=Object.freeze([
  ['2026-07-06',91,95,89,94,1500],
  ['2026-07-07',94,99,93,97,2200],
  ['2026-07-09',96,100,93,94,1500],
  ['2026-07-14',94,98,91,96,1800],
  ['2026-07-15',432,500,395,499,9999],
].map(([trading_date,open,high,low,close,volume])=>Object.freeze({symbol,trading_date,open,high,low,close,volume})));
const fmt=new Intl.NumberFormat('zh-TW',{maximumFractionDigits:2});

export function mountRawDailyReplayPreview(doc, rows=fixture, limits=bounds){
  const get=id=>doc.getElementById(id);
  const nodes=Object.fromEntries(['first','previous','next','cutoff','progress','candles','bars'].map(k=>[k,get(k)]));
  if(Object.values(nodes).some(x=>!x))throw new Error('Incomplete replay preview document');
  let step=0, reachedEnd=false;
  const svgNS='http://www.w3.org/2000/svg';
  function svg(tag,attrs,label){
    const e=doc.createElementNS(svgNS,tag);
    for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));
    if(label!==undefined)e.textContent=label;
    return e;
  }
  function draw(bars){
    nodes.candles.replaceChildren();
    if(!bars.length){
      nodes.candles.append(svg('text',{x:240,y:94,fill:'#bcd0df','text-anchor':'middle'},'尚未揭露日 K'));
      return;
    }
    // Scale only to visible observations, so axis bounds do not leak later prices.
    const hi=Math.max(...bars.map(b=>b.high)),lo=Math.min(...bars.map(b=>b.low));
    const range=Math.max(hi-lo,0.01), y=v=>20+(hi-v)/range*123, w=404/bars.length;
    for(const [i,b] of bars.entries()){
      const x=28+w*(i+0.5),color=b.close>=b.open?'#ff9198':'#66d6a5';
      const bar=svg('g',{});
      bar.append(svg('title',{},b.trading_date+' 開 '+b.open+' 高 '+b.high+' 低 '+b.low+' 收 '+b.close));
      bar.append(svg('line',{x1:x,x2:x,y1:y(b.high),y2:y(b.low),stroke:color,'stroke-width':2}));
      const width=Math.min(24,w*0.65);
      bar.append(svg('rect',{x:x-width/2,y:Math.min(y(b.open),y(b.close)),width,height:Math.max(2,Math.abs(y(b.open)-y(b.close))),fill:color}));
      if(bars.length<=5||i===0||i===bars.length-1)bar.append(svg('text',{x,y:171,fill:'#bcd0df','text-anchor':'middle','font-size':13},b.trading_date.slice(5)));
      nodes.candles.append(bar);
    }
  }
  function render(){
    const r=replayDailyBars(rows,{...limits,step});
    nodes.progress.textContent='目前第 '+r.displayed_step+' 步 · 最新已揭露 '+(r.last_visible_session??'尚無')+(reachedEnd?' · 已到資料尾端':'');
    nodes.first.disabled=step===0;
    nodes.previous.disabled=step===0;
    nodes.next.disabled=reachedEnd;
    nodes.bars.replaceChildren();
    draw(r.bars);
    for(const bar of r.bars){
      const tr=doc.createElement('tr');
      for(const value of [bar.trading_date,bar.open,bar.high,bar.low,bar.close,bar.volume]){
        const td=doc.createElement('td');
        td.textContent=typeof value==='number'?fmt.format(value):(value??'--');
        tr.append(td);
      }
      nodes.bars.append(tr);
    }
  }
  nodes.cutoff.textContent='範例資料截止：'+limits.latestCompletedSession+'（台北）';
  render();
  nodes.first.addEventListener('click',()=>{step=0;reachedEnd=false;render();});
  nodes.previous.addEventListener('click',()=>{if(step>0){step--;reachedEnd=false;render();}});
  nodes.next.addEventListener('click',()=>{
    const r=replayDailyBars(rows,{...limits,step:step+1});
    if(r.displayed_step===step)reachedEnd=true;
    else step=r.displayed_step;
    render();
  });
}
