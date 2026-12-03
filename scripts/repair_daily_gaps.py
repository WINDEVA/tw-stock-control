"""Repair explicitly missing completed sessions with dated official reports.
Current stored universe only. Never relabel stale data. Dry-run by default.
"""
import os,json,time,re,urllib.request,urllib.parse
from datetime import datetime, date, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo
from import_daily import number,upsert,reference_levels,parse_twse_flows
from backfill_ohlc import endpoint,get,parse_date,parse_report,retry_source
from backfill_tpex_flows import history as tpex_history
from import_margin import parse as margin_parse
from import_sbl_short import parse as sbl_parse,reviewed_exception
from diagnose_market_flows import parse as market_parse
from diagnose_v11 import request

BASE="https://wrozuvuogknpwzjfcjqn.supabase.co"
GAPS=("2026-12-01","2026-12-02")
MARKETS=("TWSE","TPEx")
MONEY_KEYS={("上市法人","institutional"),("上櫃法人（全部有價證券）","institutional"),("上櫃法人（股票）","institutional")}
INDEX_KEY=("加權指數","regular")
# Fixed floor is a truncation alarm, not a completeness certificate.
MAX_LOOKBACK_DAYS=14
AUTO_WINDOW=4
# Prior verified 11/30 counts. Guard against gross truncation, not a full-universe certificate.
BASELINE={"stock_daily":{"TWSE":1334,"TPEx":992},"institutional_flows":{"TWSE":1324,"TPEx":900},
          "margin_short":{"TWSE":1301,"TPEx":906},"sbl_short_daily":{"TWSE":1303,"TPEx":917}}
TZ=ZoneInfo("UTC")
def read(table,params):
    if table not in ("stocks","stock_daily","institutional_flows","margin_short","sbl_short_daily","market_daily","price_levels"):
        raise ValueError("Unexpected read table")
    key=os.environ["SUPABASE_WRITE_KEY"]
    headers={"apikey":key,"Accept":"application/json"}
    if key.startswith("ey"): headers["Authorization"]="Bearer "+key
    result=[]
    for offset in range(0,20000,500):
        url=BASE+"/rest/v1/"+table+"?"+urllib.parse.urlencode({**params,"limit":500,"offset":offset})
        def load():
            with urllib.request.urlopen(urllib.request.Request(url,headers=headers,method="GET"),timeout=45) as r:
                return json.load(r)
        rows=retry_source(load,"repair database GET")
        if not isinstance(rows,list): raise ValueError("Unexpected read response")
        result.extend(rows)
        if len(rows)<500:return result
    raise ValueError("Read pagination exceeded")
def index_for_month(month):
    url=endpoint("https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK",date=month.strftime("%Y%m%d"),response="json")
    obj=get(url); fields=obj["fields"]
    names=["日期","成交股數","發行量加權股價指數","漲跌點數"]
    ix=[fields.index(n) for n in names]
    out={}
    for row in obj["data"]:
        dt=parse_date(row[ix[0]])
        if dt[:7]!=month.isoformat()[:7]:continue
        close,change,volume=number(row[ix[2]]),number(row[ix[3]]),number(row[ix[1]],True)
        if dt in out or close is None or close<=0 or change is None or close-change<=0 or volume is None or volume<=0:
            raise ValueError("Invalid dated index row")
        out[dt]={"instrument":"加權指數","trading_date":dt,"session":"regular","close":close,"change_pct":round(change/(close-change)*100,4),"volume":volume,"source_url":url,"retrieved_at":datetime.now(TZ).isoformat()}
    return out

def completed_cutoff(now,scope):
    # Local clock is a safety gate, not proof that sources have published.
    threshold=(23,5) if scope in ("sbl","all") else (21,23)
    return now.date() if (now.hour,now.minute)>=threshold else now.date()-timedelta(days=1)

def recent_index(cutoff,requested=None):
    month=cutoff.replace(day=1)
    floor=cutoff-timedelta(days=MAX_LOOKBACK_DAYS)
    found={}
    for _ in range(2):
        found.update(index_for_month(month))
        if requested is not None and set(requested)<=set(found):
            break
        if requested is None and len([d for d in found if floor.isoformat()<=d<=cutoff.isoformat()])>=AUTO_WINDOW:
            break
        month=(month-timedelta(days=1)).replace(day=1)
    return {d:r for d,r in found.items() if floor.isoformat()<=d<=cutoff.isoformat()}

def choose_dates(raw,idx,cutoff):
    if raw=="auto":
        return sorted(idx)[-AUTO_WINDOW:]
    dates=raw.replace(","," ").split()
    if not dates or len(dates)>5 or len(dates)!=len(set(dates)):
        raise ValueError("Specify 1–5 unique completed sessions or auto")
    if any(parse_date(d)!=d or d>cutoff.isoformat() for d in dates) or not set(dates)<=set(idx):
        raise ValueError("Dates must be in the verified recent official calendar")
    return sorted(dates)

def scope_needs_repair(count,table,market):
    # Counts identify missing/truncated scopes only; partial coverage above
    # this threshold is not certified complete.
    return count<BASELINE[table][market]*.90

def selftest():
    local=ZoneInfo("Asia/Taipei")
    assert completed_cutoff(datetime(2026,12,3,21,22,tzinfo=local),"daily")==date(2026,12,2)
    assert completed_cutoff(datetime(2026,12,3,21,23,tzinfo=local),"daily")==date(2026,12,3)
    assert completed_cutoff(datetime(2026,12,3,23,4,tzinfo=local),"sbl")==date(2026,12,2)
    assert completed_cutoff(datetime(2026,12,3,23,5,tzinfo=local),"sbl")==date(2026,12,3)
    assert completed_cutoff(datetime(2026,12,3,22,0,tzinfo=local),"all")==date(2026,12,2)
    idx={d:{} for d in ("2026-11-27","2026-11-30","2026-12-01","2026-12-02")}
    assert choose_dates("auto",idx,date(2026,12,2))==sorted(idx)
    assert choose_dates("2026-12-02,2026-12-01",idx,date(2026,12,2))==["2026-12-01","2026-12-02"]
    for bad in ("2026-11-29","2026-12-03","2026-12-02,2026-12-02","2026/12/02"):
        try:choose_dates(bad,idx,date(2026,12,2))
        except ValueError:pass
        else:raise AssertionError("Unverified date accepted")
    assert scope_needs_repair(0,"stock_daily","TWSE")
    assert not scope_needs_repair(1335,"stock_daily","TWSE")
    print("AUTO REPAIR SELFTEST passed: local cutoff, official sessions, duplicates and coverage alarms",flush=True)
def guard(rows,table,market,dt):
    if len(rows)<BASELINE[table][market]*.90:
        raise ValueError("Unexpectedly low report coverage "+table+" "+market)
    if any(r["trading_date"]!=dt for r in rows) or len({r["symbol"] for r in rows})!=len(rows):
        raise ValueError("Date or duplicate-key validation failed")
def main():
    dry=os.getenv("DRY_RUN","1")=="1"
    selftest()
    if os.getenv("SELFTEST_ONLY")=="1":return
    mode=os.getenv("REPAIR_DATES",",".join(GAPS)).strip()
    auto=mode=="auto"
    scope=os.getenv("REPAIR_SCOPE","all")
    if scope not in ("all","daily","sbl"):raise ValueError("Unknown repair scope")
    now=datetime.now(ZoneInfo("Asia/Taipei"))
    cutoff=completed_cutoff(now,scope)
    requested=None if auto else mode.replace(","," ").split()
    idx=recent_index(cutoff,requested)
    dates=choose_dates(mode,idx,cutoff)
    if not dates:raise ValueError("No verified recent completed sessions")
    forced=set(os.getenv("REPAIR_FORCE_LATEST","").replace(","," ").split())
    if not forced<=set(BASELINE):raise ValueError("Unknown forced repair table")
    if forced:print("REVIEW LATEST AFTER PRIMARY FAILURE",sorted(forced),flush=True)
    if dates[-1]!=cutoff.isoformat():print("LATEST VERIFIED SESSION",dates[-1],"cutoff",cutoff.isoformat(),"holiday or unpublished data: do not infer today complete",flush=True)
    print("REPAIR PLAN",scope,"auto",auto,"local",now.isoformat(),"cutoff",cutoff.isoformat(),"sessions",dates,flush=True)
    key=os.environ["SUPABASE_WRITE_KEY"]
    master=read("stocks",{"select":"symbol,market","order":"symbol"})
    allowed={m:{r["symbol"] for r in master if r["market"]==m} for m in ("TWSE","TPEx")}
    if len(allowed["TWSE"])<1000 or len(allowed["TPEx"])<800 or allowed["TWSE"]&allowed["TPEx"]:
        raise ValueError("Current stored universe invalid")
    failures=[]
    for dt in sorted(dates):
        ds=dt.replace("-",""); slash=dt.replace("-","/")
        # Every scope independently validated; existing rows never silently overwritten.
        existing={}
        for table in BASELINE:
            if scope=="sbl" and table!="sbl_short_daily":continue
            if scope=="daily" and table=="sbl_short_daily":continue
            rows=read(table,{"select":"symbol","trading_date":"eq."+dt,"order":"symbol"})
            existing[table]={r["symbol"] for r in rows}
        old=read("market_daily",{"select":"instrument,session","trading_date":"eq."+dt,"order":"instrument,session"}) if scope!="sbl" else []
        keys={(r["instrument"],r["session"]) for r in old}
        def needed(table,market):
            if table not in existing:return False
            if not auto:return True
            if dt==dates[-1] and table in forced:
                print("RECHECK LATEST",dt,market,table,"primary failure",flush=True)
                return True
            count=len(existing[table]&allowed[market])
            if not scope_needs_repair(count,table,market):
                print("SKIP PRESENT",dt,market,table,count,"presence check only",flush=True)
                return False
            return True
        def save(table,market,rows):
            guard(rows,table,market,dt)
            old=existing[table]&allowed[market]
            missing=[r for r in rows if r["symbol"] not in old]
            print("REPAIR",dt,market,table,"validated",len(rows),"existing",len(old),"missing",len(missing),"dry",dry,flush=True)
            if not dry and missing:
                upsert(table,missing,"symbol,trading_date",BASE,key)
                actual={r["symbol"] for r in read(table,{"select":"symbol","trading_date":"eq."+dt,"order":"symbol"})}
                if not {r["symbol"] for r in rows}<=actual:raise ValueError("Post-write key coverage incomplete "+table+" "+market)
                print("READBACK KEYS OK",dt,market,table,len(rows),flush=True)
        def attempt(label,fn):
            try:fn()
            except Exception as exc:
                failures.append(dt+" "+label)
                print("REPAIR FAILED",dt,label,type(exc).__name__,str(exc)[:180],flush=True)
        for market in ("TWSE","TPEx"):
            symbols=allowed[market]
            def ohlc():
                if market=="TWSE":
                    src=endpoint("https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX",date=ds,type="ALLBUT0999",response="json")
                else:
                    src=endpoint("https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes",date=slash,response="json")
                rows=parse_report(get(src),dt,market,symbols,src)
                save("stock_daily",market,rows)
                levels=reference_levels(rows)
                prev=read("price_levels",{"select":"symbol,level_type","trading_date":"eq."+dt,"order":"symbol,level_type"})
                keys={(r["symbol"],r["level_type"]) for r in prev}
                missing=[r for r in levels if (r["symbol"],r["level_type"]) not in keys]
                if not dry and missing:upsert("price_levels",missing,"symbol,trading_date,level_type",BASE,key)
            def flows():
                if market=="TWSE":
                    src=endpoint("https://www.twse.com.tw/rwd/zh/fund/T86",date=ds,selectType="ALLBUT0999",response="json")
                    rows=parse_twse_flows(get(src),dt,symbols,src)
                else:rows=list(tpex_history(dt,symbols).values())
                save("institutional_flows",market,rows)
            margin_src=endpoint("https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN",date=ds,selectType="ALL",response="json") if market=="TWSE" else endpoint("https://www.tpex.org.tw/www/zh-tw/margin/balance",date=slash,response="json")
            margin_rows=[]
            def margin():
                rows=margin_parse(get(margin_src),dt,market,symbols,margin_src)
                if do_margin:save("margin_short",market,rows)
                margin_rows.extend(rows)
            def sbl():
                if not margin_rows:raise ValueError("Independent margin check unavailable")
                src=endpoint("https://www.twse.com.tw/rwd/zh/marginTrading/TWT93U",date=ds,response="json") if market=="TWSE" else endpoint("https://www.tpex.org.tw/www/zh-tw/margin/sbl",date=slash,response="json")
                rows,short,anomalies=sbl_parse(get(src),dt,market,symbols,src,diagnostic=True)
                if any(not reviewed_exception(a) for a in anomalies):raise ValueError("Unreviewed SBL accounting anomaly")
                comp=[r for r in margin_rows if short.get(r["symbol"]) is not None]
                if len(comp)<100 or len(comp)<.95*len(margin_rows) or any(short[r["symbol"]]!=1000*r["short_balance"] for r in comp):
                    raise ValueError("SBL independent unit check failed")
                save("sbl_short_daily",market,list(rows.values()))
            do_ohlc=needed("stock_daily",market)
            do_flow=needed("institutional_flows",market)
            do_margin=needed("margin_short",market)
            do_sbl=needed("sbl_short_daily",market)
            for label,fn,run in [("OHLC",ohlc,do_ohlc),("institutional",flows,do_flow),("margin",margin,do_margin or do_sbl),("SBL",sbl,do_sbl)]:
                if run:
                    attempt(market+" "+label,fn)
                    time.sleep(6)
        if scope=="sbl":continue
        if INDEX_KEY not in keys:
            print("REPAIR",dt,"index validated",flush=True)
            if not dry:upsert("market_daily",[idx[dt]],"instrument,trading_date,session",BASE,key)
        for market,prod,name,src in [
            ("TWSE",None,"上市法人",endpoint("https://www.twse.com.tw/rwd/zh/fund/BFI82U",date=ds,dayDate=ds,type="day",response="json")),
            ("TPEx","0","上櫃法人（全部有價證券）",endpoint("https://www.tpex.org.tw/www/zh-tw/insti/summary",type="Daily",prod="0",date=slash,response="json")),
            ("TPEx","1","上櫃法人（股票）",endpoint("https://www.tpex.org.tw/www/zh-tw/insti/summary",type="Daily",prod="1",date=slash,response="json"))]:
            def monetary():
                vals=market_parse(request(src),dt,market,prod)
                row={"instrument":name,"session":"institutional","trading_date":dt,"foreign_net":vals["foreign_net"],"trust_net":vals["trust_net"],"dealer_net":vals["dealer_net"],"source_url":src,"retrieved_at":datetime.now(TZ).isoformat()}
                print("REPAIR",dt,name,"validated",flush=True)
                if not dry and (name,"institutional") not in keys:upsert("market_daily",[row],"instrument,trading_date,session",BASE,key)
            if not auto or (name,"institutional") not in keys:
                attempt(name,monetary)
                time.sleep(6)
            else:print("SKIP PRESENT",dt,name,flush=True)
    print("REPAIR SUMMARY","dry",dry,"scope",scope,"dates",dates,"failures",failures,flush=True)
    if auto:print("Auto scan is bounded to four recent official sessions; presence counts do not certify per-security completeness.",flush=True)
    if failures:raise SystemExit("Incomplete repair: "+", ".join(failures))
if __name__=="__main__":
    main()
