import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";
import test from "node:test";

const app=readFileSync(new URL("../app.js",import.meta.url),"utf8");
const bounds=app.indexOf("function monthlyRevenuePanel(");
assert.ok(bounds>=0);
const body=app.slice(bounds,app.indexOf("const sites=",bounds));
const ctx=vm.createContext({
  h:(tag,props,...children)=>({tag,props,children}),
  small:value=>value, source:r=>r.source_url??null,
  n:(v,d)=>Number(v).toLocaleString('zh-TW',{maximumFractionDigits:d}),
  metric:(name,x,unit)=>({name,value:x==="--"?x:x+unit}),
});
const render=vm.runInContext(body+"\nmonthlyRevenuePanel",ctx);
const encoded=x=>JSON.stringify(x);
const sample=(revenue,revenue_yoy)=>({period_end:"2026-10-31",revenue,revenue_yoy,published_at:null,source_url:"https://official.example/preview"});
test("renders both verified pilot amounts, TWD and published percentage",()=>{
  for(const [amount,yoy,twd,pct] of [
    [586890319000,"59.709757600700904","586,890,319,000 元","59.71%"],
    ["1857240000","47.867896271774256","1,857,240,000 元","47.87%"],
  ]){
    const s=encoded(render(sample(amount,yoy)));
    for(const val of [twd,pct,"2026-10（合併）","https://official.example/preview","不供回測"])assert.ok(s.includes(val),val);
  }
});
test("does not render an unverified timestamp, missing data or units on a dash",()=>{
  let s=encoded(render({...sample("",null),published_at:"2099-01-01T10:23:45"}));
  for(const x of ["2099","10:23:45","0 元","0%","--%","-- 元"])assert.ok(!s.includes(x),x);
  assert.ok(s.includes('"value":"--"'));
  assert.equal(render(null),"尚無已匯入月營收。");
});
test("real zero and negative amounts are not lost",()=>{
  assert.ok(encoded(render(sample(0,0))).includes("0 元"));
  assert.ok(encoded(render(sample(-1000,-1))).includes("-1,000 元"));
});
test("PWA calls pilot panel without discarding quarterly metrics",()=>{
  assert.ok(app.includes("monthlyRevenuePanel(month),metric('季毛利率'"));
  const idx=readFileSync(new URL("../index.html",import.meta.url),"utf8");
  const worker=readFileSync(new URL("../sw.js",import.meta.url),"utf8");
  const version=idx.match(/src="\.\/app\.js\?v=([^"]+)"/)[1];
  assert.equal(version,"1.3-revenue-pilot1");
  assert.ok(worker.includes("./app.js?v="+version));
});
