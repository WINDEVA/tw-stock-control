// Offline input validation for a hypothetical long plan. No quote, broker, order or network integration.
// All monetary amounts are integer cents; fees and examples are supplied by the caller, not network defaults.
export const NOTICE = '僅驗證輸入與假設；不是成交、下單或買賣訊號。失效價不保證成交。';
const validMoney=x=>Number.isSafeInteger(x)&&x>0;
const validNonnegative=x=>Number.isSafeInteger(x)&&x>=0;
const bigMax=BigInt(Number.MAX_SAFE_INTEGER);
function minute(s) {
  if(typeof s!=='string'||!/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(s))return null;
  const [hh,mm]=s.split(':').map(Number);
  return hh*60+mm;
}
function charge(gross,bps,minimum) {
  // Round up to a cent; an actual broker fee schedule can differ.
  const pct=(gross*BigInt(bps)+9999n)/10000n;
  return pct<BigInt(minimum)?BigInt(minimum):pct;
}
export function reviewOfflinePlan(plan) {
  const p=plan&&typeof plan==='object'?plan:{};
  const problems=[];
  const low=p.acceptMinCents,high=p.acceptMaxCents,inval=p.invalidationCents,first=p.firstResistanceCents;
  if(!validMoney(low)||!validMoney(high)||low>high)problems.push('INVALID_ACCEPTABLE_RANGE');
  if(!validMoney(inval)||(!problems.includes('INVALID_ACCEPTABLE_RANGE')&&inval>=low))problems.push('INVALID_INVALIDATION_PRICE');
  if(!validMoney(first)||(!problems.includes('INVALID_ACCEPTABLE_RANGE')&&first<=high))problems.push('INVALID_RESISTANCE_ORDER');
  if(p.proposedEntryCents!=null&&(!validMoney(p.proposedEntryCents)||(!problems.includes('INVALID_ACCEPTABLE_RANGE')&&(p.proposedEntryCents<low||p.proposedEntryCents>high))))problems.push('PROPOSED_PRICE_OUTSIDE_RANGE');
  const qtyOk=Number.isSafeInteger(p.quantityShares)&&p.quantityShares>0;
  const budgetOk=validMoney(p.budgetCents);
  const feesOk=Number.isSafeInteger(p.buyFeeBps)&&p.buyFeeBps>=0&&p.buyFeeBps<=10000&&validNonnegative(p.buyMinimumFeeCents);
  if(!qtyOk)problems.push('INVALID_QUANTITY');
  if(!budgetOk)problems.push('INVALID_BUDGET');
  if(!feesOk)problems.push('MISSING_OR_INVALID_FEE');
  let costAtRangeTop=null;
  if(validMoney(high)&&qtyOk&&feesOk&&!problems.includes('INVALID_ACCEPTABLE_RANGE')){
    const principal=BigInt(high)*BigInt(p.quantityShares),fee=charge(principal,p.buyFeeBps,p.buyMinimumFeeCents),cost=principal+fee;
    if(cost>bigMax)problems.push('AMOUNT_OVERFLOW');
    else costAtRangeTop={principalCents:Number(principal),estimatedBuyFeeCents:Number(fee),estimatedTotalCents:Number(cost)};
    if(budgetOk&&cost>BigInt(p.budgetCents))problems.push('OVER_BUDGET_AT_RANGE_TOP');
  }
  // One same-day Taipei window only. The end is exclusive: [start, end).
  let monitoringAfterCutoff=null;
  if(p.watchMode==='none')monitoringAfterCutoff=false;
  else if(p.watchMode==='manual'){
    const start=minute(p.watchStart),end=minute(p.watchUntilExclusive);
    if(start===null||end===null||start>=end)problems.push('WATCH_WINDOW_UNCONFIRMED');
    else{
      monitoringAfterCutoff=end>9*60+30;
      if(monitoringAfterCutoff)problems.push('MANUAL_WATCH_AFTER_0930');
    }
  }else problems.push('WATCH_REQUIREMENT_UNCONFIRMED');
  return {problems,costAtRangeTop,monitoringAfterCutoff,notice:NOTICE};
}
