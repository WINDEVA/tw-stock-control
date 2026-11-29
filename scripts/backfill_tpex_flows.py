"""Bounded TPEx institutional backfill; raw shares; fail closed on source mismatch."""
import os, re, time
from import_daily import TPEX,fetch,quotes,number,parse_tpex_flows,institutional_row,upsert
from backfill_ohlc import calendar,endpoint,report_dates
from diagnose_v11 import request,retry,tables

BASE="https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading"
HIST="https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade"
FIELDS=["代號","名稱"]+["買進股數","賣出股數","買賣超股數"]*7+["三大法人買賣超股數合計"]
KEYS=("foreign_net_shares","trust_net_shares","dealer_net_shares")

def history(dt,allowed):
    src=endpoint(HIST,type="Daily",sect="EW",date=dt.replace("-","/"),id="",response="json")
    obj=request(src)
    if not isinstance(obj,dict) or str(obj.get("stat","")).lower()!="ok": raise ValueError("Official OTC institutional report not OK")
    candidates=[t for t in tables(obj) if t.get("title")=="三大法人買賣明細資訊" and t.get("fields")==FIELDS]
    if len(candidates)!=1: raise ValueError("Unrecognized OTC institutional schema")
    t=candidates[0]
    if report_dates(obj,t)!={dt}: raise ValueError("Report date mismatch")
    if "含普通股、鉅額、零股、綜合帳戶之投信買賣成交量" not in str(t.get("subtitle","")): raise ValueError("Unverified transaction coverage")
    out={}
    for r in t["data"]:
        code=str(r[0]).strip()
        if code not in allowed: continue
        if code in out or len(r)!=len(FIELDS): raise ValueError("Duplicate or malformed security "+code)
        vals=[number(v,True) for v in r[2:]]
        if any(v is None for v in vals): raise ValueError("Invalid share counts "+code)
        groups=[vals[i:i+3] for i in range(0,21,3)]
        if any(b<0 or s<0 or b-s!=n for b,s,n in groups): raise ValueError("Buy/sell identity mismatch "+code)
        if any(groups[0][i]+groups[1][i]!=groups[2][i] or groups[4][i]+groups[5][i]!=groups[6][i] for i in range(3)):
            raise ValueError("Subgroup identity mismatch "+code)
        # Exclude foreign dealers from the foreign component; total must match the daily API convention.
        f,t,d,total=groups[0][2],groups[3][2],groups[6][2],vals[-1]
        out[code]=institutional_row(code,dt,(f,t,d,total),src)
    if len(out)<100: raise ValueError("Insufficient OTC institutional coverage")
    return out

def main():
    dry=os.getenv("DRY_RUN","1")=="1"
    count=int(os.getenv("FLOW_COUNT","2"))
    if not 1<=count<=20: raise ValueError("Use 1–20 sessions")
    url=os.getenv("SUPABASE_URL","").rstrip("/")
    key=os.getenv("SUPABASE_WRITE_KEY","")
    if not dry and (not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co",url) or not key): raise ValueError("Missing database configuration")
    master,_,dt=quotes(retry(lambda:fetch(TPEX),"OTC quotes"),TPEX,"TPEx")
    allowed={r["symbol"] for r in master}
    base={r["symbol"]:r for r in parse_tpex_flows(retry(lambda:fetch(BASE),"OTC flows"),dt,allowed,BASE)}
    anchor=os.getenv("FLOW_ANCHOR","").strip() or dt
    if anchor>dt: raise ValueError("Invalid anchor")
    days=calendar(anchor,count)
    if len(days)!=count or days[0]!=anchor: raise ValueError("Unverified anchor")
    latest=history(dt,allowed)
    if set(latest)!=set(base): raise ValueError("Latest report coverage differs: history "+str(len(latest))+" daily "+str(len(base)))
    bad=[c for c in base if any(latest[c][k]!=base[c][k] for k in KEYS)]
    if bad: raise ValueError("Latest full-market share comparison mismatch: "+str(bad[:10]))
    print("Preflight TPEx institutional exact match",len(base),"securities",dt,flush=True)
    result=[]
    for day in days:
        data=latest if day==dt else history(day,allowed)
        result.extend(data.values())
        print(day,"TPEx institutional validated",len(data),"raw shares",flush=True)
        time.sleep(3)
    print("All sessions validated",len(days),"rows",len(result),"dry",dry,flush=True)
    if not dry:
        upsert("stocks",master,"symbol",url,key)
        # Keep daily OpenAPI provenance for the latest session; insert validated history only.
        historical=[r for r in result if r["trading_date"]!=dt]
        upsert("institutional_flows",historical,"symbol,trading_date",url,key)
        print("Historical institutional rows written",len(historical),flush=True)
    print("Current OTC universe; missing records not zero-filled.",flush=True)

if __name__=="__main__": main()
