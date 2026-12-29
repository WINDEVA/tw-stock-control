"""Daily official margin/short balances in reported trading lots. No borrowed shares inferred."""
import os, re, time
from datetime import datetime
from zoneinfo import ZoneInfo
from import_daily import TWSE,TPEX,fetch,quotes,number,synchronize_source_dates,upsert,required_schedule_target
from backfill_ohlc import calendar,endpoint,get,report_dates,retry_source

TW_FIELDS=["代號","名稱","買進","賣出","現金償還","前日餘額","今日餘額","次一營業日限額","買進","賣出","現券償還","前日餘額","今日餘額","次一營業日限額","資券互抵","註記"]
OT_FIELDS=["代號","名稱","前資餘額(張)","資買","資賣","現償","資餘額","資屬證金","資使用率(%)","資限額","前券餘額(張)","券賣","券買","券償","券餘額","券屬證金","券使用率(%)","券限額","資券相抵(張)","備註"]

def parse(obj,dt,market,allowed,src):
    fields=TW_FIELDS if market=="TWSE" else OT_FIELDS
    tables=[t for t in obj.get("tables",[]) if [str(f).strip().replace("（","(").replace("）",")") for f in t.get("fields",[])]==fields]
    if len(tables)!=1: raise ValueError("Unexpected or ambiguous margin header "+market)
    t=tables[0]
    if report_dates(obj,t)!={dt}: raise ValueError("Margin date mismatch")
    out={}
    for r in t["data"]:
        code=str(r[0]).strip()
        if code not in allowed: continue
        if code in out: raise ValueError("Duplicate margin code "+code)
        # Keep official lots, not shares. Validate accounting identity, fail closed.
        indices=(5,2,3,4,6,11,9,8,10,12) if market=="TWSE" else (2,3,4,5,6,10,11,12,13,14)
        vals=[number(r[i],True) for i in indices]
        if any(v is None or v<0 for v in vals): raise ValueError("Invalid balances "+code)
        mp,mb,ms,mr,mc,sp,sb,ss,sr,sc=vals
        if mp+mb-ms-mr!=mc or sp+sb-ss-sr!=sc:
            raise ValueError("Balance identity mismatch "+code)
        out[code]={"symbol":code,"trading_date":dt,"margin_balance":mc,"short_balance":sc,"source_url":src,"retrieved_at":datetime.now(ZoneInfo("UTC")).isoformat()}
    if len(out)<100: raise ValueError("Insufficient margin coverage "+market)
    return list(out.values())

def main():
    dry=os.getenv("DRY_RUN","1")=="1"
    url=os.getenv("SUPABASE_URL","").rstrip("/")
    key=os.getenv("SUPABASE_WRITE_KEY","")
    if not dry and (not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co",url) or not key): raise ValueError("Missing credentials")
    count=int(os.getenv("MARGIN_COUNT","2"))
    if not 1<=count<=20: raise ValueError("Use 1–20 sessions")
    feeds=synchronize_source_dates({
        "TWSE": (lambda: quotes(retry_source(lambda:fetch(TWSE),TWSE),TWSE,"TWSE"), lambda x:x[2]),
        "TPEx": (lambda: quotes(retry_source(lambda:fetch(TPEX),TPEX),TPEX,"TPEx"), lambda x:x[2]),
    }, ValueError)
    a,_,dt=feeds["TWSE"]
    b,_,_=feeds["TPEx"]
    anchor=os.getenv("MARGIN_ANCHOR","").strip() or dt
    if required_schedule_target() and (anchor != dt or count != 1): raise ValueError("Scheduled anchor/count differs from target; no writes performed")
    if anchor>dt: raise ValueError("Invalid anchor")
    days=calendar(anchor,count)
    if len(days)!=count or days[0]!=anchor: raise ValueError("Anchor not verified")
    allowed={"TWSE":{r["symbol"] for r in a},"TPEx":{r["symbol"] for r in b}}
    result=[]
    for d in days:
        sources={"TWSE":endpoint("https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN",date=d.replace("-",""),selectType="ALL",response="json"),
                 "TPEx":endpoint("https://www.tpex.org.tw/www/zh-tw/margin/balance",date=d.replace("-","/"),response="json")}
        for market,src in sources.items():
            rows=parse(get(src),d,market,allowed[market],src)
            print(d,market,"margin rows validated",len(rows),"reported lots",flush=True)
            result.extend(rows)
            time.sleep(3)
    print("All reports validated",len(result),"dry",dry,flush=True)
    if not dry:
        upsert("stocks",a+b,"symbol",url,key)
        # borrowed_balance deliberately omitted. Existing data is not overwritten with fake zero.
        upsert("margin_short",result,"symbol,trading_date",url,key)
        print("Margin balances written",len(result),flush=True)

if __name__=="__main__": main()
