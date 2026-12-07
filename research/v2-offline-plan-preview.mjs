import {reviewOfflinePlan} from './v2-offline-plan-check.mjs';

const baseline=Object.freeze({acceptMinCents:10000,acceptMaxCents:10200,invalidationCents:9700,firstResistanceCents:10900,
  proposedEntryCents:10000,quantityShares:1000,budgetCents:10210200,buyFeeBps:10,buyMinimumFeeCents:2000,
  watchMode:'manual',watchStart:'09:05',watchUntilExclusive:'09:30'});
export const fixtures=Object.freeze({baseline,
  overrun:Object.freeze({...baseline,budgetCents:10210199,watchUntilExclusive:'09:31'}),
  unknown:Object.freeze({...baseline,invalidationCents:10000,firstResistanceCents:10200,watchMode:'unknown'})});
const i18n=Object.freeze({
  INVALID_ACCEPTABLE_RANGE:'可接受價區格式不正確。',
  INVALID_INVALIDATION_PRICE:'失效價必須低於可接受價區下緣。',
  INVALID_RESISTANCE_ORDER:'第一壓力必須高於可接受價區上緣。',
  PROPOSED_PRICE_OUTSIDE_RANGE:'假設價格超出可接受價區。',
  INVALID_QUANTITY:'股數必須是正整數。',
  INVALID_BUDGET:'預算金額無效。',
  MISSING_OR_INVALID_FEE:'買進費率或最低費用未確認。',
  AMOUNT_OVERFLOW:'金額超出可安全表示的範圍。',
  OVER_BUDGET_AT_RANGE_TOP:'價區上緣的含費金額超出預算。',
  WATCH_WINDOW_UNCONFIRMED:'無法驗證盯盤時段。',
  MANUAL_WATCH_AFTER_0930:'此情境需要在 09:30 後人工盯盤。',
  WATCH_REQUIREMENT_UNCONFIRMED:'是否需要盯盤尚未確認。'
});
const decimal=new Intl.NumberFormat('zh-TW',{minimumFractionDigits:2,maximumFractionDigits:2});
const money=cents=>cents==null?'未估算':decimal.format(cents/100)+' 元';
export function previewModel(id){
  if(!Object.hasOwn(fixtures,id))throw new Error('Unknown synthetic case');
  const p=fixtures[id],r=reviewOfflinePlan(p),c=r.costAtRangeTop;
  const monitoring=r.monitoringAfterCutoff===null?'未知':r.monitoringAfterCutoff?'需要':'不需要';
  return {summary:r.problems.length?'此範例有 '+r.problems.length+' 項需要檢查。':'檢查範圍內未發現輸入矛盾；不代表可以交易。',
    rows:[['可接受價區',money(p.acceptMinCents)+' 至 '+money(p.acceptMaxCents)],['失效價／第一壓力',money(p.invalidationCents)+' ／ '+money(p.firstResistanceCents)],
      ['假設價格',money(p.proposedEntryCents)],['配用量',p.quantityShares+' 股'],['預算',money(p.budgetCents)],['估計買進費',money(c?.estimatedBuyFeeCents)],
      ['上緣含費估算',money(c?.estimatedTotalCents)],['09:30 後人工盯盤',monitoring]],
    problems:r.problems.map(code=>i18n[code]??'有未分類的檢查結果。'),notice:r.notice};
}
if(typeof document!=='undefined'){
  const target=document.querySelector('#result');
  const buttons=[...document.querySelectorAll('button[data-case]')];
  const make=(tag,label)=>{
    const el=document.createElement(tag);
    if(label!==undefined)el.textContent=label;
    return el;
  };
  const render=id=>{
    for(const btn of buttons)btn.setAttribute('aria-pressed',String(btn.dataset.case===id));
    const m=previewModel(id),dl=make('dl');
    for(const [title,value] of m.rows)dl.append(make('dt',title),make('dd',value));
    const nodes=[make('p',m.summary),dl];
    if(m.problems.length){
      const list=make('ul');
      for(const problem of m.problems)list.append(make('li',problem));
      nodes.push(list);
    }
    nodes.push(make('p',m.notice));
    target.replaceChildren(...nodes);
    target.setAttribute('aria-busy','false');
  };
  for(const btn of buttons)btn.addEventListener('click',()=>render(btn.dataset.case));
  render('baseline');
}
