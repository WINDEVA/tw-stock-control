"""Official closing snapshots; no simulated or live data. Run with Python 3.11+."""
import os, json, re, urllib.request, urllib.parse
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation

TWSE="https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
TPEX="https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"
INDEX="https://openapi.twse.com.tw/v1/exchangeReport/FMTQIK"
TODAY=datetime.now(ZoneInfo("Asia/Taipei")).date()

def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"TWStockControl/1.0","Accept":"application/json"}),timeout=45) as r:
        data=json.load(r)
    if not isinstance(data,list) or not data:
        raise ValueError("Unexpected or empty source: "+url)
    return data

def day(raw):
    s=re.sub(r"[^0-9]","",str(raw))
    if len(s)==7: s=str(int(s[:3])+1911)+s[3:]
    if len(s)!=8: raise ValueError("Missing/invalid source date")
    d=datetime.strptime(s,"%Y%m%d").date()
    if d>TODAY or d<TODAY-timedelta(days=45):
        raise ValueError("Source date outside accepted range")
    return d.isoformat()

def number(x,integer=False):
    try:
        d=Decimal(str(x).strip().replace(",",""))
        if not d.is_finite(): return None
        if integer: return int(d) if d==d.to_integral_value() else None
        return float(d)
    except (InvalidOperation,ValueError,OverflowError):
        return None

def quotes(raw,url,market):
    fields=("Code","Name","OpeningPrice","HighestPrice","LowestPrice","ClosingPrice","TradeVolume","TradeValue") if market=="TWSE" else ("SecuritiesCompanyCode","CompanyName","Open","High","Low","Close","TradingShares","TransactionAmount")
    required={"Date",*fields}
    if not required.issubset(raw[0]): raise ValueError("Unexpected source schema "+market)
    dates={day(r["Date"]) for r in raw}
    if len(dates)!=1: raise ValueError("Mixed source dates "+market)
    dt=dates.pop()
    master={}; prices={}
    for r in raw:
        code=str(r.get(fields[0],"")).strip()
        name=str(r.get(fields[1],"")).strip()
        # Regular stock and ETF-style numeric codes, not warrant series.
        if not re.fullmatch(r"(?:[1-9][0-9]{3}|00[0-9]{2,4}[A-Z]?)",code) or not name: continue
        o,hi,lo,c=(number(r.get(k)) for k in fields[2:6])
        volume=number(r.get(fields[6]),True); turnover=number(r.get(fields[7]))
        if any(v is None or v<=0 for v in (o,hi,lo,c)) or not lo<=min(o,c)<=max(o,c)<=hi or volume is None or volume<0: continue
        if code in prices: raise ValueError("Duplicate security "+code)
        master[code]={"symbol":code,"name":name,"market":market}
        prices[code]={"symbol":code,"trading_date":dt,"open":o,"high":hi,"low":lo,"close":c,"volume":volume,"turnover":turnover,"source_url":url,"retrieved_at":datetime.now(ZoneInfo("UTC")).isoformat()}
    if len(prices)<100: raise ValueError("Too few valid records "+market)
    return list(master.values()),list(prices.values()),dt

def index_rows(raw):
    rows=[]
    for r in raw:
        if "Date" not in r or "TAIEX" not in r: raise ValueError("Index schema changed")
        try: dt=day(r["Date"])
        except ValueError: continue
        c=number(r["TAIEX"]); ch=number(r.get("Change"))
        if c is None or c<=0: continue
        pct=round(ch/(c-ch)*100,4) if ch is not None and c-ch>0 else None
        rows.append({"instrument":"加權指數","trading_date":dt,"session":"regular","close":c,"change_pct":pct,"volume":number(r.get("TradeVolume")),"source_url":INDEX,"retrieved_at":datetime.now(ZoneInfo("UTC")).isoformat()})
    if not rows: raise ValueError("No valid index records")
    return sorted(rows,key=lambda r:r["trading_date"])[-1:]

def reference_levels(quotes):
    """Classic previous-session pivots. Reference only, not validated support.
    trading_date records the input session, not a predicted next session.
    Values are mathematical references, not exchange tick-rounded orders.
    """
    result=[]
    for row in quotes:
        h,l,c=(Decimal(str(row[k])) for k in ("high","low","close"))
        if h<=l or not l<=c<=h or not row["volume"]: continue
        p=(h+l+c)/3
        levels={"R1":2*p-l,"R2":p+h-l,"S1":2*p-h,"S2":p-h+l}
        if not levels["R2"]>=levels["R1"]>=c>=levels["S1"]>=levels["S2"]: raise ValueError("Pivot ordering error")
        for kind,price in levels.items():
            price=price.quantize(Decimal("0.0001"))
            if price<=0: continue
            result.append({"symbol":row["symbol"],"trading_date":row["trading_date"],"level_type":kind,
                "low_price":float(price),"high_price":float(price),
                "method":"前一已完成交易日 HLC 樞軸參考（未驗證；非下單價）",
                "evidence":{"version":"pivot-reference-v1","basis_date":row["trading_date"],"high":float(h),"low":float(l),"close":float(c),"pivot":float(p),"historical_confirmation":False,"intended_use":"next-session reference only","tick_rounded":False},
                "source_url":row["source_url"],"calculated_at":datetime.now(ZoneInfo("UTC")).isoformat()})
    return result

def check_reference_levels():
    sample={"symbol":"TEST","trading_date":"2000-01-01","high":110,"low":90,"close":100,"volume":1,"source_url":TWSE}
    actual={r["level_type"]:r["low_price"] for r in reference_levels([sample])}
    if actual!={"R1":110.0,"R2":120.0,"S1":90.0,"S2":80.0}: raise AssertionError("Reference test failed")
    if reference_levels([{**sample,"high":100,"low":100}]): raise AssertionError("Flat range must be excluded")

def upsert(table,rows,conflict,url,key,*,ignore_duplicates=False):
    resolution='ignore-duplicates' if ignore_duplicates else 'merge-duplicates'
    for i in range(0,len(rows),200):
        body=json.dumps(rows[i:i+200],ensure_ascii=False,allow_nan=False).encode()
        u=url+"/rest/v1/"+table+"?"+urllib.parse.urlencode({"on_conflict":conflict})
        headers={"apikey":key,"Content-Type":"application/json","Prefer":f"resolution={resolution},return=minimal"}
        if key.startswith("ey"): headers["Authorization"]="Bearer "+key
        try:
            with urllib.request.urlopen(urllib.request.Request(u,data=body,headers=headers,method="POST"),timeout=45) as r:
                if r.status not in (200,201,204): raise RuntimeError("Unexpected database status")
        except urllib.error.HTTPError as e:
            raise RuntimeError("Database write failed "+table+" HTTP "+str(e.code)) from None

def fetch_object(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Accept":"application/json"}),timeout=45) as r:
        data=json.load(r)
    if not isinstance(data,dict) or data.get("stat")!="OK":
        raise ValueError("Official report not available")
    return data

def institutional_row(code, dt, vals, source):
    f,t,d,total=(number(x,True) for x in vals)
    if None in (f,t,d,total) or f+t+d!=total:
        raise ValueError("Invalid institutional components: "+code)
    return {"symbol":code,"trading_date":dt,"foreign_net_shares":f,"trust_net_shares":t,"dealer_net_shares":d,"source_url":source,"retrieved_at":datetime.now(ZoneInfo("UTC")).isoformat()}

def parse_twse_flows(payload,dt,allowed,source):
    if day(payload.get("date"))!=dt: raise ValueError("T86 date mismatch")
    fields=payload["fields"]
    names=["證券代號","外陸資買賣超股數(不含外資自營商)","投信買賣超股數","自營商買賣超股數","三大法人買賣超股數"]
    ix=[fields.index(k) for k in names]
    out={}
    for row in payload["data"]:
        code=str(row[ix[0]]).strip()
        if code not in allowed: continue
        if code in out: raise ValueError("Duplicate T86 code")
        out[code]=institutional_row(code,dt,[row[i] for i in ix[1:]],source)
    if len(out)<100: raise ValueError("Too few valid TWSE flow rows")
    return list(out.values())

def parse_tpex_flows(payload,dt,allowed,source):
    keys=["Foreign Investors include Mainland Area Investors (Foreign Dealers excluded)-Difference","SecuritiesInvestmentTrustCompanies-Difference","Dealers-Difference","TotalDifference"]
    if {day(row["Date"]) for row in payload}!={dt}: raise ValueError("TPEx flow date mismatch")
    out={}
    for row in payload:
        code=str(row["SecuritiesCompanyCode"]).strip()
        if code not in allowed: continue
        if code in out: raise ValueError("Duplicate TPEx flow code")
        out[code]=institutional_row(code,dt,[row[k] for k in keys],source)
    if len(out)<100: raise ValueError("Too few valid TPEx flow rows")
    return list(out.values())

def import_institutional(dt,listed,otc,url,key,dry):
    from backfill_ohlc import retry_source, get
    t86="https://www.twse.com.tw/rwd/zh/fund/T86?"+urllib.parse.urlencode({"date":dt.replace("-",""),"selectType":"ALLBUT0999","response":"json"})
    tpex="https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading"
    tasks=[("TWSE",lambda:parse_twse_flows(get(t86),dt,{r["symbol"] for r in listed},t86)),
           ("TPEx",lambda:parse_tpex_flows(retry_source(lambda:fetch(tpex),"TPEx institutional"),dt,{r["symbol"] for r in otc},tpex))]
    errors=[]
    for market,load in tasks:
        try:
            rows=load()
            print(market,"institutional shares:",len(rows),"date:",dt)
            if not dry: upsert("institutional_flows",rows,"symbol,trading_date",url,key)
        except Exception as e:
            print(market,"institutional import failed:",type(e).__name__,str(e)[:180])
            errors.append(market)
    if errors: raise SystemExit("Institutional sources incomplete: "+",".join(errors)+"; validated closing data unaffected.")

def scheduled_target(now, cutoff):
    """Bounded Taipei nominal slot; never roll a scheduled run to an earlier session."""
    local = now.astimezone(ZoneInfo("Asia/Taipei"))
    clock = (local.hour, local.minute)
    if clock >= cutoff:
        target = local.date()
    elif clock < (8, 30):
        target = local.date() - timedelta(days=1)
    else:
        raise ValueError("Scheduled primary outside safe nominal slot; dated recovery remains independent")
    if target.weekday() >= 5:
        raise ValueError("Scheduled target is a weekend; no primary writes")
    # Verify only the nominal date's own month. No previous-month fallback:
    # absence is not proof of civil holiday, only an unverified session.
    from backfill_ohlc import current_month_sessions
    nominal = target.isoformat()
    if nominal not in current_month_sessions(nominal):
        raise ValueError("Scheduled target not verified by dated official index calendar; no primary writes")
    return nominal


def required_schedule_target(env=os.environ):
    if env.get("GITHUB_EVENT_NAME") != "schedule":
        return None
    raw = env.get("TARGET_TRADING_DATE", "")
    try:
        target = date.fromisoformat(raw)
    except ValueError:
        raise ValueError("Scheduled target missing or invalid; no primary writes") from None
    if target.isoformat() != raw or target.weekday() >= 5:
        raise ValueError("Scheduled target invalid or weekend; no primary writes")
    return raw


def synchronize_source_dates(sources, failure):
    """Retry lagging official feeds once; never roll a batch back to an older date."""
    import time
    expected = required_schedule_target()
    values = {name: load() for name, (load, _) in sources.items()}
    def dates():
        return {name: get_date(values[name]) for name, (_, get_date) in sources.items()}
    observed = dates()
    target = expected or max(observed.values())
    if any(value > target for value in observed.values()):
        raise failure(f"Source exceeds scheduled target; no writes performed. target={target}; observed={observed}")
    if all(value == target for value in observed.values()):
        return values
    print("Official source dates differ; retrying lagging feeds:", observed, flush=True)
    time.sleep(15)
    for name, (load, _) in sources.items():
        if observed[name] < target:
            values[name] = load()
    final = dates()
    if any(value != target for value in final.values()):
        raise failure(f"Source dates differ; no writes performed. Initial={observed}; retry={final}")
    print("Official source dates synchronized:", final, flush=True)
    return values


def main():
    url=os.getenv("SUPABASE_URL","").rstrip("/")
    key=os.getenv("SUPABASE_WRITE_KEY","")
    dry=os.getenv("DRY_RUN","")=="1"
    if not dry and (not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co",url) or not key):
        raise SystemExit("Missing backend connection configuration")
    # Retry official reads only; validation and writes are not retried here.
    from backfill_ohlc import retry_source
    feeds=synchronize_source_dates({
        "TWSE": (lambda: quotes(retry_source(lambda:fetch(TWSE),TWSE),TWSE,"TWSE"), lambda x:x[2]),
        "TPEx": (lambda: quotes(retry_source(lambda:fetch(TPEX),TPEX),TPEX,"TPEx"), lambda x:x[2]),
        "INDEX": (lambda: index_rows(retry_source(lambda:fetch(INDEX),INDEX)), lambda x:x[0]["trading_date"]),
    }, SystemExit)
    a,b,d1=feeds["TWSE"]
    if required_schedule_target():
        from backfill_ohlc import calendar
        if calendar(d1,1) != [d1]:
            raise SystemExit("Scheduled target not in dated official index calendar; no writes performed")
    c,d,d2=feeds["TPEx"]
    idx=feeds["INDEX"]
    if set(r["symbol"] for r in a)&set(r["symbol"] for r in c): raise SystemExit("Overlapping securities; no writes performed")
    print("Official source date:",d1,"TWSE:",len(b),"TPEx:",len(d),"Index:",len(idx))
    check_reference_levels()
    levels=reference_levels(b+d)
    print("Reference pivot rows:",len(levels),"(not validated support/resistance)")
    if dry:
        import_institutional(d1,a,c,url,key,True)
        return
    upsert("stocks",a+c,"symbol",url,key)
    upsert("stock_daily",b+d,"symbol,trading_date",url,key)
    upsert("market_daily",idx,"instrument,trading_date,session",url,key)
    upsert("price_levels",levels,"symbol,trading_date,level_type",url,key)
    print("Closing and pivot import complete. Existing rows upserted.")
    import_institutional(d1,a,c,url,key,False)
    print("Institutional import complete.")

if __name__=="__main__":
    main()
