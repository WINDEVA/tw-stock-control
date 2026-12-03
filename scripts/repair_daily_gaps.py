"""Repair explicitly missing completed sessions with dated official reports.
Current stored universe only. Never relabel stale data. Dry-run by default.
"""
import os,json,time,re,urllib.request,urllib.parse
from datetime import datetime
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
def index_for_month():
    url=endpoint("https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK",date="20261201",response="json")
    obj=get(url); fields=obj["fields"]
    names=["日期","成交股數","發行量加權股價指數","漲跌點數"]
    ix=[fields.index(n) for n in names]
    out={}
    for row in obj["data"]:
        dt=parse_date(row[ix[0]])
        if dt not in GAPS:continue
        close,change,volume=number(row[ix[2]]),number(row[ix[3]]),number(row[ix[1]],True)
        if dt in out or close is None or close<=0 or change is None or close-change<=0 or volume is None or volume<=0:
            raise ValueError("Invalid dated index row")
        out[dt]={"instrument":"加權指數","trading_date":dt,"session":"regular","close":close,"change_pct":round(change/(close-change)*100,4),"volume":volume,"source_url":url,"retrieved_at":datetime.now(TZ).isoformat()}
    return out
def guard(rows,table,market,dt):
    if len(rows)<BASELINE[table][market]*.90:
        raise ValueError("Unexpectedly low report coverage "+table+" "+market)
    if any(r["trading_date"]!=dt for r in rows) or len({r["symbol"] for r in rows})!=len(rows):
        raise ValueError("Date or duplicate-key validation failed")
def main():
    dry=os.getenv("DRY_RUN","1")=="1"
    dates=os.getenv("REPAIR_DATES",",".join(GAPS)).replace(","," ").split()
    if not dates or len(dates)!=len(set(dates)) or not set(dates)<=set(GAPS):
        raise ValueError("Only verified gap dates allowed")
    key=os.environ["SUPABASE_WRITE_KEY"]
    master=read("stocks",{"select":"symbol,market","order":"symbol"})
    allowed={m:{r["symbol"] for r in master if r["market"]==m} for m in ("TWSE","TPEx")}
    if len(allowed["TWSE"])<1000 or len(allowed["TPEx"])<800 or allowed["TWSE"]&allowed["TPEx"]:
        raise ValueError("Current stored universe invalid")
    idx=index_for_month()
    if not set(dates)<=set(idx):raise ValueError("Official index does not confirm all requested sessions")
    failures=[]
    for dt in sorted(dates):
        ds=dt.replace("-",""); slash=dt.replace("-","/")
        # Every scope independently validated; existing rows never silently overwritten.
        existing={}
        for table in BASELINE:
            rows=read(table,{"select":"symbol","trading_date":"eq."+dt,"order":"symbol"})
            existing[table]={r["symbol"] for r in rows}
        def save(table,market,rows):
            guard(rows,table,market,dt)
            old=existing[table]&allowed[market]
            missing=[r for r in rows if r["symbol"] not in old]
            print("REPAIR",dt,market,table,"validated",len(rows),"existing",len(old),"missing",len(missing),"dry",dry,flush=True)
            if not dry and missing:upsert(table,missing,"symbol,trading_date",BASE,key)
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
                save("margin_short",market,rows)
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
            for label,fn in [("OHLC",ohlc),("institutional",flows),("margin",margin),("SBL",sbl)]:
                attempt(market+" "+label,fn)
                time.sleep(6)
        old=read("market_daily",{"select":"instrument,session","trading_date":"eq."+dt,"order":"instrument,session"})
        keys={(r["instrument"],r["session"]) for r in old}
        if not dry and ("加權指數","regular") not in keys:
            upsert("market_daily",[idx[dt]],"instrument,trading_date,session",BASE,key)
        for market,prod,name,src in [
            ("TWSE",None,"上市法人",endpoint("https://www.twse.com.tw/rwd/zh/fund/BFI82U",date=ds,dayDate=ds,type="day",response="json")),
            ("TPEx","0","上櫃法人（全部有價證券）",endpoint("https://www.tpex.org.tw/www/zh-tw/insti/summary",type="Daily",prod="0",date=slash,response="json")),
            ("TPEx","1","上櫃法人（股票）",endpoint("https://www.tpex.org.tw/www/zh-tw/insti/summary",type="Daily",prod="1",date=slash,response="json"))]:
            def monetary():
                vals=market_parse(request(src),dt,market,prod)
                row={"instrument":name,"session":"institutional","trading_date":dt,"foreign_net":vals["foreign_net"],"trust_net":vals["trust_net"],"dealer_net":vals["dealer_net"],"source_url":src,"retrieved_at":datetime.now(TZ).isoformat()}
                print("REPAIR",dt,name,"validated",flush=True)
                if not dry and (name,"institutional") not in keys:upsert("market_daily",[row],"instrument,trading_date,session",BASE,key)
            attempt(name,monetary)
            time.sleep(6)
    print("REPAIR SUMMARY","dry",dry,"dates",dates,"failures",failures,flush=True)
    if failures:raise SystemExit("Incomplete repair: "+", ".join(failures))
if __name__=="__main__":
    main()
