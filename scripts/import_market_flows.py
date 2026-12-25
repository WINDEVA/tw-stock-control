"""Market-wide institutional monetary flows in original TWD, separate from index rows."""
import os,re,time
from datetime import datetime
from zoneinfo import ZoneInfo
from import_daily import TWSE,TPEX,fetch,quotes,synchronize_source_dates,upsert,required_schedule_target
from backfill_ohlc import calendar,endpoint
from diagnose_v11 import request,retry
from diagnose_market_flows import parse

def main():
    dry=os.getenv("DRY_RUN","1")=="1"
    count=int(os.getenv("MARKET_FLOW_COUNT","2"))
    if not 1<=count<=20: raise ValueError("Use 1–20 sessions")
    url=os.getenv("SUPABASE_URL","").rstrip("/")
    key=os.getenv("SUPABASE_WRITE_KEY","")
    if not dry and (not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co",url) or not key): raise ValueError("Missing DB configuration")
    feeds=synchronize_source_dates({
        "TWSE": (lambda: quotes(retry(lambda:fetch(TWSE),"TWSE quotes"),TWSE,"TWSE"), lambda x:x[2]),
        "TPEx": (lambda: quotes(retry(lambda:fetch(TPEX),"TPEx quotes"),TPEX,"TPEx"), lambda x:x[2]),
    }, ValueError)
    _,_,dt=feeds["TWSE"]
    anchor=os.getenv("MARKET_FLOW_ANCHOR","").strip() or dt
    if required_schedule_target() and (anchor != dt or count != 1): raise ValueError("Scheduled anchor/count differs from target; no writes performed")
    if anchor>dt: raise ValueError("Invalid anchor")
    days=calendar(anchor,count)
    if len(days)!=count or days[0]!=anchor: raise ValueError("Calendar mismatch")
    result=[]
    for d in days:
        ds=d.replace("-","")
        tasks=[("TWSE",None,"上市法人",endpoint("https://www.twse.com.tw/rwd/zh/fund/BFI82U",date=ds,dayDate=ds,type="day",response="json")),
               ("TPEx","0","上櫃法人（全部有價證券）",endpoint("https://www.tpex.org.tw/www/zh-tw/insti/summary",type="Daily",prod="0",date=d.replace("-","/"),response="json")),
               ("TPEx","1","上櫃法人（股票）",endpoint("https://www.tpex.org.tw/www/zh-tw/insti/summary",type="Daily",prod="1",date=d.replace("-","/"),response="json"))]
        for market,prod,name,src in tasks:
            v=parse(request(src),d,market,prod)
            result.append({"instrument":name,"session":"institutional","trading_date":d,"foreign_net":v["foreign_net"],"trust_net":v["trust_net"],"dealer_net":v["dealer_net"],"source_url":src,"retrieved_at":datetime.now(ZoneInfo("UTC")).isoformat()})
            print("Market flows validated",d,name,v,"TWD",flush=True)
            time.sleep(3)
    if len(result)!=count*3 or len({(r["instrument"],r["trading_date"],r["session"]) for r in result})!=len(result): raise ValueError("Duplicate or incomplete rows")
    print("Validated market flow sessions",len(days),"rows",len(result),"dry",dry,flush=True)
    if not dry:
        upsert("market_daily",result,"instrument,trading_date,session",url,key)
        print("Market monetary rows written",len(result),flush=True)
if __name__=="__main__":main()
