"""Read-only factor candidate audit. Never changes raw prices or enables adjusted signals."""
import os, json, re, hashlib, urllib.request, urllib.parse
from pathlib import Path
from collections import Counter, defaultdict
from decimal import Decimal
from datetime import date, timedelta, datetime, timezone
from bisect import bisect_left
from backfill_ohlc import get, endpoint, parse_date, retry_source
from validate_corporate_action_window import extract, SPECIAL, START, END
from assemble_corporate_action_evidence import FULL_HASHES, MONTH_HASHES, url_for
from repair_twse_corporate_actions import WINDOWS
from diagnose_corporate_actions import tables, normalize

JULY_HASH="c5177d0d05605d55f65ae44bfb1653002b65f872263fa03b80bce0674c936d78"
ROOT=Path("assembled")
OUT=Path("corporate-action-factor-audit")
CODE=re.compile(r"(?:[1-9][0-9]{3}|00[0-9]{2,4}[A-Z]?)")
BASE="https://wrozuvuogknpwzjfcjqn.supabase.co"
SPECIAL["TWSE_face"]=("恢復買賣日期","股票代號","停止買賣前收盤價格","恢復買賣參考價")
SPECIAL["TPEx_face"]=("恢復買賣日期","股票代號","最後交易日之收盤價格","恢復買賣開始參考價")

def read_snapshot(filename,expected):
    raw=(ROOT/filename).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=expected:
        raise ValueError("Source snapshot hash mismatch "+filename)
    return json.loads(raw)

def restored_events():
    summary=json.loads((ROOT/"summary.json").read_text())
    if (summary["start"],summary["end"],summary["row_count"],summary["cross_report_collisions"])!=(START,END,2049,[]):
        raise ValueError("Unexpected assembly summary")
    rows=[]; status={}
    def add(name,obj,url,start,end):
        parsed=extract(name,obj,url,start,end)
        rows.extend({"source_type":name,**r} for r in parsed)
        return len(parsed)
    for name,hashval in FULL_HASHES.items():
        obj=read_snapshot(name+".json",hashval)
        url=url_for(name,START,END)
        if name=="TWSE_face":
            params=obj.get("params",{})
            if params.get("controller")!="change" or params.get("action")!="TWTB8U" or params.get("startDate")!=START.replace("-","") or params.get("endDate")!=END.replace("-",""):
                raise ValueError("Listed face value response request identity mismatch")
            obj={**obj,"startDate":params["startDate"],"endDate":params["endDate"]}
        count=add(name,obj,url,START,END)
        status[name]={"count":count,"status":"validated_rows" if count else "empty_unconfirmed"}
    for start,end in WINDOWS:
        month=start[:7]
        filename="TWSE_ex_"+month+".json"
        digest=MONTH_HASHES.get(month)
        if month=="2026-07":
            filename="TWSE_ex_2026-07-01_2026-07-31.json"; digest=JULY_HASH
        count=add("TWSE_ex",read_snapshot(filename,digest),url_for("TWSE_ex",start,end),start,end)
        status[month]={"count":count,"status":"validated_rows"}
    if len(rows)!=2050:
        raise ValueError("Unexpected total after listed face value validation")
    # Candidate endpoint independently verified only after schema and range match.
    src=endpoint("https://www.tpex.org.tw/www/zh-tw/bulletin/pvChgRslt",startDate=START.replace("-","/"),endDate=END.replace("-","/"),response="json")
    try:
        obj=get(src)
        raw=json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
        (OUT/"TPEx_face.json").write_bytes(raw)
        print("OTC FACE SCHEMA",[(t.get("title"),t["fields"],len(t["data"])) for t in tables(obj)],flush=True)
        count=add("TPEx_face",obj,src,START,END)
        status["TPEx_face"]={"count":count,"status":"validated_rows" if count else "empty_unconfirmed","source_url":src,"sha256":hashlib.sha256(raw).hexdigest()}
    except Exception as exc:
        status["TPEx_face"]={"status":"unverified","error":type(exc).__name__+": "+str(exc)[:160]}
    return rows,status

def rest(table,params):
    # Only these two public market-data tables are read. No POST/PATCH/DELETE.
    if table not in ("stocks","stock_daily"):
        raise ValueError("Unexpected table")
    key=os.environ["SUPABASE_WRITE_KEY"]
    if not key:
        raise ValueError("Missing database access")
    headers={"apikey":key,"Accept":"application/json"}
    if key.startswith("ey"):
        headers["Authorization"]="Bearer "+key
    rows=[]
    for offset in range(0,300000,500):
        url=BASE+"/rest/v1/"+table+"?"+urllib.parse.urlencode({**params,"limit":500,"offset":offset})
        def load():
            with urllib.request.urlopen(urllib.request.Request(url,headers=headers,method="GET"),timeout=45) as response:
                return json.load(response,parse_float=Decimal)
        batch=retry_source(load,"public market-data GET")
        if not isinstance(batch,list):
            raise ValueError("Unexpected database response")
        rows.extend(batch)
        if len(batch)<500:
            return rows
    raise ValueError("Database query pagination limit exceeded")

def market_sessions():
    rows=rest("stock_daily",{"select":"symbol,trading_date","symbol":"in.(2330,6488)","and":"(trading_date.gte."+START+",trading_date.lte."+END+")","order":"symbol,trading_date"})
    dates={s:sorted({r["trading_date"] for r in rows if r["symbol"]==s}) for s in ("2330","6488")}
    if len(dates["2330"])!=120 or dates["2330"]!=dates["6488"] or dates["2330"][0]!=START or dates["2330"][-1]!=END:
        raise ValueError("Historical session samples disagree; no factor audit")
    return dates["2330"]

def read_bars(symbols,start,end):
    result={}
    for i in range(0,len(symbols),40):
        batch=symbols[i:i+40]
        rows=rest("stock_daily",{"select":"symbol,trading_date,close","symbol":"in.("+",".join(batch)+")","and":"(trading_date.gte."+start+",trading_date.lte."+end+")","order":"symbol,trading_date"})
        for r in rows:
            k=(r["symbol"],r["trading_date"])
            if k in result:
                raise ValueError("Duplicate raw price key")
            result[k]=Decimal(str(r["close"]))
    return result

def assess(row,bars,prior_session,special=False):
    dt=row["date"]; code=row["symbol"]
    actual=bars.get((code,dt))
    previous=[(d,v) for (s,d),v in bars.items() if s==code and d<dt]
    if not previous or actual is None:
        return {"audit_status":"raw_bar_missing"}
    prior_dt,prior=max(previous)
    evidence={"raw_prior_date":prior_dt,"raw_prior":str(prior),"raw_event_close":str(actual)}
    if prior<=0 or actual<=0 or prior!=Decimal(row["prior"]):
        return {**evidence,"audit_status":"prior_price_mismatch"}
    if not special and prior_dt!=prior_session:
        return {**evidence,"audit_status":"prior_session_unverified"}
    factor=Decimal(row["reference"])/prior
    if factor<=0:
        raise ValueError("Invalid factor")
    # Cash/rights/combined/special events require separate policy and coverage gates.
    return {**evidence,"audit_status":"price_matched_candidate","candidate_factor":str(factor),"production_eligible":False}

def selftest():
    row={"date":"2026-11-17","symbol":"00662","prior":"117.80","reference":"23.56"}
    bars={("00662","2026-11-10"):Decimal("117.80"),("00662","2026-11-17"):Decimal("23.1")}
    assert Decimal(assess(row,bars,"2026-11-16",True)["candidate_factor"])==Decimal("0.2")
    assert assess(row,bars,"2026-11-16")["audit_status"]=="prior_session_unverified"
    assert assess({**row,"prior":"117.81"},bars,"2026-11-16",True)["audit_status"]=="prior_price_mismatch"
    assert assess(row,{},"2026-11-16",True)["audit_status"]=="raw_bar_missing"

def main():
    selftest()
    OUT.mkdir(exist_ok=True)
    rows,status=restored_events()
    keys=Counter((r["source_type"].split("_")[0],r["symbol"],r["date"]) for r in rows)
    sessions=market_sessions()
    master={r["symbol"]:r["market"] for r in rest("stocks",{"select":"symbol,market","order":"symbol"})}
    groups=defaultdict(list); audited=[]
    for r in rows:
        market=r["source_type"].split("_")[0]
        key=(market,r["symbol"],r["date"])
        reason=None
        if keys[key]>1:
            reason="same_day_event_collision"
        elif not CODE.fullmatch(r["symbol"]) or master.get(r["symbol"])!=market:
            reason="out_of_current_universe_or_market_mismatch"
        elif r["date"] not in sessions or r["date"]==START:
            reason="outside_auditable_session_window"
        if reason:
            audited.append({**r,"audit_status":reason,"production_eligible":False})
        else:
            groups[(r["date"],not r["source_type"].endswith("_ex"))].append(r)
    for (dt,special),events in sorted(groups.items()):
        previous=sessions[bisect_left(sessions,dt)-1]
        start=max(START,(date.fromisoformat(dt)-timedelta(days=45)).isoformat()) if special else previous
        bars=read_bars(sorted({r["symbol"] for r in events}),start,dt)
        for r in events:
            audited.append({**r,**assess(r,bars,previous,special),"production_eligible":False})
    counts=Counter(r["audit_status"] for r in audited)
    summary={"source_status":status,"candidate_events":len(rows),"audit_counts":dict(counts),"coverage_certified":False,"production_eligible":False,"first_known_at_verified":False,"price_audit_basis":"raw prior close; special events use last available prior trading bar up to 45 calendar days","audit_at":datetime.now(timezone.utc).isoformat()}
    (OUT/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    (OUT/"audited-candidates.json").write_text(json.dumps(audited,ensure_ascii=False))
    print("FACTOR AUDIT SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
    print("UNMATCHED EXAMPLES",[(r["symbol"],r["date"],r["source_type"],r["audit_status"]) for r in audited if r["audit_status"]!="price_matched_candidate"][:30],flush=True)
    print("No data writes; all candidates remain disabled for production.",flush=True)

if __name__=="__main__":
    main()
