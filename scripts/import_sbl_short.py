"""Borrowed-share short sales, not general lending. All quantities in shares."""
import os,re,time
from datetime import datetime
from zoneinfo import ZoneInfo
from import_daily import TWSE,TPEX,fetch,quotes,number,upsert,synchronize_source_dates,required_schedule_target
from backfill_ohlc import calendar,endpoint,report_dates
from diagnose_v11 import request,retry,tables
from import_margin import parse as margin_parse

TW_FIELDS=["代號","名稱","前日餘額","賣出","買進","現券","今日餘額","次一營業日限額","前日餘額","當日賣出","當日還券","當日調整","當日餘額","次一營業日可限額","備註"]
OT_FIELDS=["股票代號","股票名稱","前日餘額","賣出","買進","現券","當日餘額","限額","前日餘額","當日賣出","當日還券","當日調整數額","當日餘額","次一營業日可借券賣出限額","備註"]
# Reviewed exception: exact published row on first suspension day of 00662 1:5 split.
# Corporate action confirmed; accounting treatment remains unexplained. Never insert this row.
REVIEWED_EXCEPTION = ("2026-11-11","TWSE","00662",273000,0,0,0,0,"V!")
REVIEW_SOURCE = "https://www.twse.com.tw/zh/ETFortune/announcement?company=A00010&date=20261112&fund=00662&seq=1&type=value"
def reviewed_exception(e):
    return (e["date"],e["market"],e["symbol"],e["previous"],e["sold"],e["returned"],e["adjustment"],e["reported_balance"],e["note"].strip())==REVIEWED_EXCEPTION
def parse(obj,dt,market,allowed,src,diagnostic=False):
    if not isinstance(obj,dict) or str(obj.get("stat","")).lower()!="ok": raise ValueError("Official report unavailable")
    fields=TW_FIELDS if market=="TWSE" else OT_FIELDS
    candidates=[t for t in tables(obj) if t.get("fields")==fields and "信用額度總量管制餘額表" in str(t.get("title",""))]
    if len(candidates)!=1: raise ValueError("Unexpected SBL report schema "+market)
    t=candidates[0]
    if report_dates(obj,t)!={dt}: raise ValueError("SBL date mismatch")
    if market=="TWSE":
        if "單位：股" not in str(t.get("hints","")) or not any(g.get("title")=="借券賣出" and g.get("span")==6 for g in t.get("groups",[])): raise ValueError("Unverified TWSE unit/group")
    out={};short={};seen=set();anomalies=[]
    for r in t["data"]:
        code=str(r[0]).strip()
        if code not in allowed: continue
        if code in seen or len(r)!=len(fields): raise ValueError("Duplicate or malformed SBL row "+code)
        seen.add(code)
        short[code]=number(r[6],True)
        vals=[number(r[i],True) for i in (8,9,10,11,12)]
        if any(v is None for v in vals):
            # Missing or ineligible observations must not become zero.
            continue
        p,sold,ret,adj,bal=vals
        if min(p,sold,ret,bal)<0 or p+sold-ret+adj!=bal:
            evidence={"date":dt,"market":market,"symbol":code,"previous":p,"sold":sold,"returned":ret,"adjustment":adj,"reported_balance":bal,"computed_balance":p+sold-ret+adj,"note":str(r[-1]),"source":src}
            print("SBL QUARANTINE",evidence,flush=True)
            anomalies.append(evidence)
            if reviewed_exception(evidence):
                print("REVIEWED CORPORATE ACTION GAP",code,dt,REVIEW_SOURCE,flush=True)
            elif not diagnostic: raise ValueError("SBL identity mismatch "+code)
            continue
        out[code]={"symbol":code,"trading_date":dt,"previous_balance_shares":p,"sold_shares":sold,"returned_shares":ret,"adjustment_shares":adj,"balance_shares":bal,"source_url":src,"retrieved_at":datetime.now(ZoneInfo("UTC")).isoformat()}
    if len(out)<100: raise ValueError("Insufficient SBL rows "+market)
    print(market,"SBL valid",len(out),"omitted eligible report rows",sum(str(r[0]).strip() in allowed for r in t["data"])-len(out),flush=True)
    return out,short,anomalies

def main():
    dry=os.getenv("DRY_RUN","1")=="1"
    count=20 if dry and os.getenv("GITHUB_EVENT_NAME")=="push" else int(os.getenv("SBL_COUNT","2"))
    if not 1<=count<=20: raise ValueError("Use 1–20 sessions")
    url=os.getenv("SUPABASE_URL","").rstrip("/")
    key=os.getenv("SUPABASE_WRITE_KEY","")
    if not dry and (not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co",url) or not key): raise ValueError("Missing DB configuration")
    feeds=synchronize_source_dates({
        "TWSE": (lambda: quotes(retry(lambda:fetch(TWSE),"TWSE quotes"),TWSE,"TWSE"), lambda x:x[2]),
        "TPEx": (lambda: quotes(retry(lambda:fetch(TPEX),"TPEx quotes"),TPEX,"TPEx"), lambda x:x[2]),
    }, ValueError)
    a,_,dt=feeds["TWSE"]
    b,_,od=feeds["TPEx"]
    anchor=("2026-11-27" if dry and os.getenv("GITHUB_EVENT_NAME")=="push" else os.getenv("SBL_ANCHOR","").strip()) or dt
    if required_schedule_target() and (anchor != dt or count != 1): raise ValueError("Scheduled anchor/count differs from target; no writes performed")
    if anchor>dt: raise ValueError("Invalid anchor")
    days=calendar(anchor,count)
    if len(days)!=count or days[0]!=anchor: raise ValueError("Calendar mismatch")
    allowed={"TWSE":{r["symbol"] for r in a},"TPEx":{r["symbol"] for r in b}}
    result=[]; quarantined=[]
    for d in days:
        sources={"TWSE":endpoint("https://www.twse.com.tw/rwd/zh/marginTrading/TWT93U",date=d.replace("-",""),response="json"),
                 "TPEx":endpoint("https://www.tpex.org.tw/www/zh-tw/margin/sbl",date=d.replace("-","/"),response="json")}
        margins={"TWSE":endpoint("https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN",date=d.replace("-",""),selectType="ALL",response="json"),
                 "TPEx":endpoint("https://www.tpex.org.tw/www/zh-tw/margin/balance",date=d.replace("-","/"),response="json")}
        for market,src in sources.items():
            data,short,anomalies=parse(request(src),d,market,allowed[market],src,diagnostic=dry)
            quarantined.extend(anomalies)
            if len(anomalies)>max(2,len(data)//100): raise ValueError('Excessive identity anomalies; possible schema or source issue')
            # Same report's margin-short shares must agree with independent official lots.
            ms=margin_parse(request(margins[market]),d,market,allowed[market],margins[market])
            comparable=[r for r in ms if r["symbol"] in short and short[r["symbol"]] is not None]
            bad=[r["symbol"] for r in comparable if short[r["symbol"]]!=r["short_balance"]*1000]
            if len(comparable)<100 or len(comparable)<len(ms)*.95 or bad: raise ValueError("Independent short-balance unit cross-check failed "+market+" "+str(bad[:10]))
            print(d,market,"unit cross-check",len(comparable),"matching securities",flush=True)
            result.extend(data.values())
            time.sleep(3)
    print("Validated SBL sessions",len(days),"rows",len(result),"dry",dry,"quarantined",len(quarantined),flush=True)
    unresolved=[e for e in quarantined if not reviewed_exception(e)]
    if unresolved:
        print("Unreviewed anomalies require review; writes blocked.",len(unresolved),flush=True)
        raise SystemExit(1)
    if quarantined:
        print("REVIEWED GAPS EXCLUDED",len(quarantined),"No numbers altered; these dates are missing, not zero.",flush=True)
    if not dry:
        upsert("stocks",a+b,"symbol",url,key)
        upsert("sbl_short_daily",result,"symbol,trading_date",url,key)
        print("SBL rows written",len(result),flush=True)

def selftest():
    e=dict(zip(("date","market","symbol","previous","sold","returned","adjustment","reported_balance","note"),REVIEWED_EXCEPTION))
    assert reviewed_exception(e)
    for k in e:
        wrong=dict(e)
        wrong[k]=str(e[k])+"x" if isinstance(e[k],str) else e[k]+1
        assert not reviewed_exception(wrong),k
    print("Exact exception selftest passed; changed dates/values/flags remain blocked.",flush=True)
if __name__=="__main__":
    selftest()
    main()
