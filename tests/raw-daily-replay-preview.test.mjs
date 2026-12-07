import { readFileSync } from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';
import { mountRawDailyReplayPreview } from '../previews/raw-daily-replay.mjs';

class Node {
  constructor(){this.textContent='';this.children=[];this.listeners={};this.disabled=false;this.attrs={};}
  addEventListener(k,v){this.listeners[k]=v;}
  click(){if(!this.disabled)this.listeners.click();}
  append(e){this.children.push(e);}
  replaceChildren(){this.children=[];}
  setAttribute(k,v){this.attrs[k]=v;}
}
function setup(){
  const n=Object.fromEntries(['first','previous','next','cutoff','progress','candles','bars'].map(k=>[k,new Node()]));
  const doc={getElementById:k=>n[k],createElement:()=>new Node(),createElementNS:()=>new Node()};
  mountRawDailyReplayPreview(doc);
  return n;
}
const reveal=n=>n.bars.children.map(row=>row.children.map(cell=>cell.textContent));
const chartText=n=>n.candles.children.flatMap(bar=>[bar.textContent,...bar.children.map(child=>child.textContent)]);
test('initial view shows only annotated cutoff with zero exposed observations',()=>{
  const n=setup();
  assert.match(n.cutoff.textContent,/2026-07-14/);
  assert.match(n.progress.textContent,/第 0 步.*尚無/);
  assert.deepEqual(reveal(n),[]);
  assert.deepEqual(chartText(n),['尚未揭露日 K']);
  assert.ok(n.previous.disabled);
});
test('next exposes exactly one row and candle without later values or missing-day fill',()=>{
  const n=setup();
  n.next.click();
  assert.deepEqual(reveal(n).map(r=>r[0]),['2026-07-06']);
  assert.equal(n.candles.children.length,1);
  assert.ok(!chartText(n).join('').includes('2026-07-07'));
  assert.equal(n.candles.children[0].children[1].attrs.y2,'143');
  n.next.click();n.next.click();
  assert.deepEqual(reveal(n).map(r=>r[0]),['2026-07-06','2026-07-07','2026-07-09']);
  assert.match(n.progress.textContent,/第 3 步.*2026-07-09/);
});
test('end does not show post-cutoff fixture rows, previous and reset return safely',()=>{
  const n=setup();
  for(let i=0;i<7;i++)n.next.click();
  assert.deepEqual(reveal(n).map(r=>r[0]),['2026-07-06','2026-07-07','2026-07-09','2026-07-14']);
  assert.ok(!chartText(n).join('').includes('499'));
  assert.match(n.progress.textContent,/第 4 步.*資料尾端/);
  assert.ok(n.next.disabled);
  n.previous.click();
  assert.equal(reveal(n).length,3);
  assert.ok(n.next.disabled===false);
  n.first.click();
  assert.equal(reveal(n).length,0);
  assert.match(n.progress.textContent,/第 0 步/);
});

test('standalone markup supplies all referenced nodes and one same-origin module',()=>{
  const html=readFileSync(new URL('../previews/raw-daily-replay.html',import.meta.url),'utf8');
  for(const id of ['first','previous','next','cutoff','progress','candles','bars'])assert.equal(html.split('id="'+id+'"').length-1,1);
  assert.match(html,/from '\.\/raw-daily-replay\.mjs'/);
  assert.ok(!html.includes('https://'));
});
