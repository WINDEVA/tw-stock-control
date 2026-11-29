"""Read-only market-wide institutional monetary-flow report discovery."""
import time,json
import diagnose_v11 as discovery
from import_daily import TWSE,TPEX,fetch,quotes
from backfill_ohlc import calendar,endpoint,report_dates
from diagnose_v11 import request,retry,describe,tables,probe_page

def main():
    _,_,dt=quotes(retry(lambda:fetch(TWSE),"TWSE quotes"),TWSE,"TWSE")
    _,_,od=quotes(retry(lambda:fetch(TPEX),"TPEx quotes"),TPEX,"TPEx")
    if dt!=od: raise ValueError("Market dates differ")
    days=calendar(dt,2)
    if len(days)!=2 or days[0]!=dt: raise ValueError("Calendar mismatch")
    failed=[]
    for d in days:
        src=endpoint("https://www.twse.com.tw/rwd/zh/fund/BFI82U",date=d.replace("-",""),type="day",response="json")
        try:
            obj=request(src)
            describe("TWSE market monetary flows "+d,obj)
            candidates=[t for t in tables(obj) if report_dates(obj,t)=={d} and len(t.get("data",[]))>=4]
            if len(candidates)!=1: raise ValueError("No unique dated monetary table")
            t=candidates[0]
            print("TWSE metadata",json.dumps({k:v for k,v in t.items() if k!="data"},ensure_ascii=False)[:12000],flush=True)
            print("TWSE monetary rows",json.dumps(t["data"],ensure_ascii=False)[:12000],flush=True)
        except Exception as e:
            failed.append("TWSE "+d);print("NEEDS REVIEW",str(e)[:160],flush=True)
        time.sleep(3)
    try:
        # Keep original schema diagnostics, additionally print small monetary tables in full.
        def describe_monetary(label,obj):
            describe(label,obj)
            for t in tables(obj):
                rows=t.get("data",[])
                if 3<=len(rows)<=30:
                    print("TPEx metadata",json.dumps({k:v for k,v in t.items() if k!="data"},ensure_ascii=False)[:12000],flush=True)
                    print("TPEx monetary rows",json.dumps(rows,ensure_ascii=False)[:12000],flush=True)
        discovery.describe=describe_monetary
        # Discover published form action, input names and options.
        probe_page("TPEx market monetary flow","https://www.tpex.org.tw/zh-tw/mainboard/trading/major-institutional/summary/day.html",dt,days[1])
    except Exception as e:
        failed.append("TPEx");print("NEEDS REVIEW TPEx",type(e).__name__,str(e)[:160],flush=True)
    print("Market report discovery complete; no writes; unresolved",failed,flush=True)
    if failed: raise SystemExit(1)

if __name__=="__main__":main()
