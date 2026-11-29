"""Read-only discovery: securities lending is not the same as borrowed-share short sales."""
import json,time
from import_daily import TWSE,TPEX,fetch,quotes
from backfill_ohlc import calendar,endpoint,report_dates
from diagnose_v11 import request,retry,describe,tables,probe_page

def inspect(label,src,dt):
    obj=request(src)
    describe(label+" "+dt,obj)
    if not isinstance(obj,dict) or str(obj.get("stat","")).lower()!="ok":
        raise ValueError("Report unavailable")
    candidates=[t for t in tables(obj) if len(t.get("data",[]))>=100 and report_dates(obj,t)=={dt}]
    if not candidates: raise ValueError("No dated populated table")
    for t in candidates:
        meta={k:v for k,v in t.items() if k!="data"}
        print(label,"header metadata",json.dumps(meta,ensure_ascii=False)[:15000],flush=True)
    print(label,"top notes",json.dumps({k:obj[k] for k in ("notes","note","subtitle","title") if k in obj},ensure_ascii=False)[:10000],flush=True)
    print(label,"source",src,flush=True)

def main():
    a,_,dt=quotes(retry(lambda:fetch(TWSE),"TWSE quotes"),TWSE,"TWSE")
    b,_,od=quotes(retry(lambda:fetch(TPEX),"TPEx quotes"),TPEX,"TPEx")
    if dt!=od: raise ValueError("Daily baseline dates differ")
    days=calendar(dt,2)
    if len(days)!=2 or days[0]!=dt: raise ValueError("Unverified calendar")
    print("Verified dates",days,flush=True)
    tasks=[
        ("TWSE borrowed-share short sales",lambda d:endpoint("https://www.twse.com.tw/rwd/zh/marginTrading/TWT93U",date=d.replace("-",""),response="json")),
        ("TPEx borrowed-share short sales",lambda d:endpoint("https://www.tpex.org.tw/www/zh-tw/margin/sbl",date=d.replace("-","/"),response="json")),
        ("TWSE lending balance candidate",lambda d:endpoint("https://www.twse.com.tw/rwd/zh/SBL/TWT72U",date=d.replace("-",""),response="json")),
    ]
    failures=[]
    for label,fn in tasks:
        for d in days:
            try: inspect(label,fn(d),d)
            except Exception as e:
                failures.append(label+" "+d);print("NEEDS REVIEW",label,d,type(e).__name__,str(e)[:200],flush=True)
            time.sleep(3)
    # Official report form discovery is a fallback for endpoint/parameter changes.
    if any(x.startswith("TPEx borrowed-share") for x in failures):
        try: probe_page("TPEx official short-sale report","https://www.tpex.org.tw/zh-tw/mainboard/trading/margin-trading/sbl_hist10110.html",dt,days[1])
        except Exception as e: print("NEEDS REVIEW TPEx form",type(e).__name__,str(e)[:160],flush=True)
    print("Read-only discovery finished. No database writes. Unresolved:",failures,flush=True)
    if failures: raise SystemExit(1)

if __name__=="__main__":main()
