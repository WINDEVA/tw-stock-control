"""One-time TWSE institutional history backfill; separate from daily import."""
import os, time, urllib.parse, re
from backfill_ohlc import retry_source, get, calendar, parse_date
from datetime import date, timedelta
from import_daily import (TODAY, TWSE, INDEX, fetch, fetch_object, quotes, index_rows,
                          day, parse_twse_flows, upsert)

CALENDAR="https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK"
T86="https://www.twse.com.tw/rwd/zh/fund/T86"

def sessions(anchor):
    d=date.fromisoformat(anchor)
    months=[d.replace(day=1),(d.replace(day=1)-timedelta(days=1)).replace(day=1)]
    found=set()
    for month in months:
        url=CALENDAR+"?"+urllib.parse.urlencode({"date":month.strftime("%Y%m%d"),"response":"json"})
        obj=fetch_object(url)
        idx=obj["fields"].index("日期")
        ci=obj["fields"].index("發行量加權股價指數")
        for row in obj["data"]:
            try: dt=day(row[idx])
            except ValueError: continue
            from import_daily import number
            if dt[:7]==month.isoformat()[:7] and dt<=anchor and (number(row[ci]) or 0)>0:
                found.add(dt)
        time.sleep(3)
    days=sorted(found)[-20:]
    if len(days)!=20 or days[-1]!=anchor: raise ValueError("Official calendar coverage incomplete")
    return days

def main():
    dry=os.getenv("DRY_RUN","1")=="1"
    url=os.getenv("SUPABASE_URL","").rstrip("/")
    key=os.getenv("SUPABASE_WRITE_KEY","")
    if not dry and (not url.startswith("https://") or not key): raise SystemExit("Missing database credentials")
    master,_,anchor=quotes(retry_source(lambda:fetch(TWSE),"TWSE latest"),TWSE,"TWSE")
    if index_rows(retry_source(lambda:fetch(INDEX),"TWSE index"))[0]["trading_date"]!=anchor: raise ValueError("Latest index/quotes date mismatch")
    allowed={r["symbol"] for r in master}
    requested=os.getenv("TWSE_FLOW_DATE","").strip()
    if requested:
        if parse_date(requested)!=requested or requested>anchor or requested not in calendar(anchor,20):
            raise ValueError("Requested repair date is not a verified recent trading session")
        days=[requested]
    else:
        days=sessions(anchor)
    print("TWSE calendar:",", ".join(days),flush=True)
    if not dry and not requested: upsert("stocks",master,"symbol",url,key)
    count=0; completed=[]; failures=[]
    for dt in days:
        endpoint=T86+"?"+urllib.parse.urlencode({"date":dt.replace("-",""),"selectType":"ALLBUT0999","response":"json"})
        try:
            rows=parse_twse_flows(get(endpoint),dt,allowed,endpoint)
            if not dry: upsert("institutional_flows",rows,"symbol,trading_date",url,key)
            completed.append(dt); count+=len(rows)
            print(dt,len(rows),"validated" if dry else "upserted",flush=True)
        except Exception as exc:
            print(dt,"FAILED",type(exc).__name__,str(exc)[:160],flush=True)
            failures.append(dt)
        time.sleep(12 if requested else 4)
    print("TWSE sessions",len(completed),"/"+str(len(days))+"; rows",count,"; dry run",dry,flush=True)
    if failures: raise SystemExit("Incomplete sessions: "+",".join(failures))
    print("Coverage per stock may differ; no missing record is imputed as zero. TPEx history not included.",flush=True)

if __name__=="__main__":
    main()
