import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {fixtures,previewModel} from '../research/v2-offline-plan-preview.mjs';
const html=readFileSync(new URL('../research/v2-offline-plan-preview.html',import.meta.url),'utf8');
const row=(id,label)=>Object.fromEntries(previewModel(id).rows)[label];
test('three fixed synthetic scenarios and no user-specific field',()=>{
  assert.deepEqual(Object.keys(fixtures),['baseline','overrun','unknown']);
  assert.match(html,/僅限合成情境/);
  assert.doesNotMatch(html,/<(?:input|select|form|textarea)\b/);
  assert.throws(()=>previewModel('__proto__'));
});
test('budget includes fees and equality; no approval label',()=>{
  assert.deepEqual(previewModel('baseline').problems,[]);
  assert.equal(row('baseline','上緣含費估算'),'102,102.00 元');
  assert.match(previewModel('baseline').summary,/不代表可以交易/);
});
test('cent overrun and time cutoff are explicit',()=>{
  assert.equal(previewModel('overrun').problems.length,2);
  assert.equal(row('baseline','09:30 後人工盯盤'),'不需要');
  assert.equal(row('overrun','09:30 後人工盯盤'),'需要');
});
test('unknown monitoring plus reversed price ordering do not imply readiness',()=>{
  const m=previewModel('unknown');
  assert.equal(row('unknown','09:30 後人工盯盤'),'未知');
  assert.equal(m.problems.length,3);
  assert.match(m.notice,/不是成交、下單或買賣訊號/);
});
test('standalone responsive page uses keyboard buttons and live status without network',()=>{
  assert.match(html,/name="viewport"/);
  assert.match(html,/aria-pressed="true"/);
  assert.match(html,/aria-live="polite"/);
  assert.match(html,/connect-src 'none'/);
  assert.match(html,/form-action 'none'/);
  assert.doesNotMatch(html,/(?:https?:\/\/|localStorage|sessionStorage)/);
});
test('scenario buttons update aria state and the status area without form submission',async()=>{
  const element=(tag)=>({tag,textContent:'',children:[],attributes:{},handlers:{},
    append(...nodes){this.children.push(...nodes)},replaceChildren(...nodes){this.children=nodes},
    addEventListener(name,fn){this.handlers[name]=fn},setAttribute(key,value){this.attributes[key]=value}});
  const target=element('div'),buttons=Object.keys(fixtures).map(id=>Object.assign(element('button'),{dataset:{case:id}}));
  globalThis.document={createElement:element,querySelector:()=>target,querySelectorAll:()=>buttons};
  try{
    await import('../research/v2-offline-plan-preview.mjs?dom-fixture');
    assert.equal(target.attributes['aria-busy'],'false');
    assert.equal(buttons[0].attributes['aria-pressed'],'true');
    buttons[1].handlers.click();
    assert.equal(buttons[0].attributes['aria-pressed'],'false');
    assert.equal(buttons[1].attributes['aria-pressed'],'true');
    assert.match(target.children[0].textContent,/有 2 項/);
    const list=target.children.find(e=>e.tag==='ul');
    assert.equal(list.children.length,2);
    buttons[2].handlers.click();
    assert.match(target.children[0].textContent,/有 3 項/);
  }finally{delete globalThis.document}
});
