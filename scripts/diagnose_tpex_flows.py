"""Read-only discovery of TPEx historical institutional flow report."""
import json
from import_daily import TPEX,fetch,quotes,parse_tpex_flows
from backfill_ohlc import calendar,endpoint,report_dates
from diagnose_v11 import request,retry,describe,tables

def main():
    master,_,dt=quotes(retry(lambda:fetch(TPEX),"OTC quote baseline"),TPEX,"TPEx")
    allowed={r["symbol"] for r in master}
    src="https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading"
    base={r["symbol"]:r for r in parse_tpex_flows(retry(lambda:fetch(src),"OTC flow baseline"),dt,allowed,src)}
    days=calendar(dt,2)
    if len(days)!=2 or days[0]!=dt: raise ValueError("Calendar mismatch")
    for day in days:
        src=endpoint("https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade",type="Daily",sect="EW",date=day.replace("-","/"),id="",response="json")
        obj=request(src)
        describe("OTC institutional detail "+day,obj)
        if not isinstance(obj,dict) or str(obj.get("stat","")).lower()!="ok": raise ValueError("Invalid institutional report")
        candidates=[t for t in tables(obj) if len(t.get("data",[]))>=100 and report_dates(obj,t)=={day}]
        if len(candidates)!=1: raise ValueError("Missing or ambiguous dated institutional table")
        t=candidates[0]
        print("Header metadata",json.dumps({k:v for k,v in t.items() if k!="data"},ensure_ascii=False)[:12000],flush=True)
        rows={str(r[0]).strip():r for r in t["data"] if isinstance(r,list) and r and str(r[0]).strip() in allowed}
        if len(rows)<100: raise ValueError("Insufficient current OTC universe")
        print("Eligible universe",len(rows),flush=True)
        if day==dt:
            for code in ("3264","4908","6488"):
                print("OpenAPI comparison",code,{k:base.get(code,{}).get(k) for k in ("foreign_net_shares","trust_net_shares","dealer_net_shares")},flush=True)
    print("Report discovery complete; grouped headers and values require mapping before writes.",flush=True)

if __name__=="__main__":main()
