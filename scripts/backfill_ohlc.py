"""Bounded, restartable official OHLCV history backfill. No adjusted prices."""
import os, re, json, time, urllib.request, urllib.parse, urllib.error, http.client
from unittest.mock import patch
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from import_daily import TWSE,TPEX,fetch,quotes,number,upsert

def parse_date(raw):
    text=str(raw).strip()
    m=re.fullmatch(r"(\d{3,4})[年/\-](\d{1,2})[月/\-](\d{1,2})日?",text)
    if m:
        y,mn,d=map(int,m.groups())
        return date(y+1911 if y<1911 else y,mn,d).isoformat()
    if re.fullmatch(r"\d{7,8}",text):
        y=int(text[:-4]); return date(y+1911 if y<1911 else y,int(text[-4:-2]),int(text[-2:])).isoformat()
    raise ValueError("Unknown date format")

class NonJSONResponse(ValueError):
    """Official response could not be decoded as JSON; never use as market data."""

def retry_source(operation, label):
    # Retry transient transport/non-JSON responses; never relax date/schema checks.
    for attempt in range(3):
        try:
            return operation()
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead, http.client.RemoteDisconnected, NonJSONResponse) as exc:
            if isinstance(exc,urllib.error.HTTPError) and exc.code not in (408,429) and not 500<=exc.code<=599:
                raise
            if attempt==2:
                raise
            delay=(15,45)[attempt]
            print("SOURCE RETRY",label,"attempt",attempt+2,"of 3",type(exc).__name__,"HTTP",getattr(exc,"code","-"),flush=True)
            time.sleep(delay)

def get_once(url):
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=45) as r:
        raw=r.read()
        content_type=r.headers.get_content_type()
        try:
            data=json.loads(raw)
        except (json.JSONDecodeError,UnicodeDecodeError) as exc:
            print("NON_JSON official response",url,"content_type",content_type,"bytes",len(raw),"html_like",raw.lstrip().startswith(b"<"),flush=True)
            raise NonJSONResponse("Official response is not valid JSON") from exc
    if not isinstance(data,dict) or str(data.get("stat","")).lower()!="ok":
        raise ValueError("Official response not OK")
    return data

def get(url):
    return retry_source(lambda:get_once(url),url)

def endpoint(base,**params):
    return base+"?"+urllib.parse.urlencode(params)

def _calendar_month_sessions(month,anchor):
    """Use the existing official month report and positive dated index evidence."""
    url=endpoint("https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK",date=month.strftime("%Y%m%d"),response="json")
    obj=get(url); f=obj["fields"]; di=f.index("日期"); ci=f.index("發行量加權股價指數")
    days=set()
    for row in obj["data"]:
        dt=parse_date(row[di])
        if dt[:7]==month.isoformat()[:7] and dt<=anchor and (number(row[ci]) or 0)>0: days.add(dt)
    return days

def current_month_sessions(anchor):
    """One dated monthly report only; no history search or cross-month fallback."""
    month=date.fromisoformat(anchor).replace(day=1)
    return sorted(_calendar_month_sessions(month,anchor),reverse=True)

def calendar(anchor,need):
    month=date.fromisoformat(anchor).replace(day=1)
    days=set()
    for _ in range(16):
        days.update(_calendar_month_sessions(month,anchor))
        if len(days)>=need: return sorted(days,reverse=True)[:need]
        month=(month-timedelta(days=1)).replace(day=1)
        time.sleep(3)
    raise ValueError("Incomplete official trading calendar")

FIELDS={"TWSE":["證券代號","開盤價","最高價","最低價","收盤價","成交股數","成交金額"],
        "TPEx":["代號","開盤","最高","最低","收盤","成交股數","成交金額(元)"]}
def report_dates(obj,table):
    found=set()
    for item in (obj,table):
        for k in ("date","dataDate","title","subtitle"):
            text=str(item.get(k,""))
            try: found.add(parse_date(text))
            except ValueError: pass
            for m in re.findall(r"\d{3,4}[年/\-]\d{1,2}[月/\-]\d{1,2}日?",text):
                try: found.add(parse_date(m))
                except ValueError: pass
    return found

def parse_report(obj,dt,market,allowed,url):
    fields=FIELDS[market]; candidates=[t for t in obj.get("tables",[]) if set(fields).issubset(t.get("fields",[])) and (market!="TPEx" or t.get("title")=="上櫃股票行情")]
    if len(candidates)!=1:
        print("Schema diagnostic",market,"top-level keys",list(obj.keys()),"table fields",[t.get("fields",[]) for t in obj.get("tables",[])],"top-level fields",obj.get("fields",[]),flush=True)
        raise ValueError("Unrecognized/ambiguous OHLC schema "+market)
    t=candidates[0]
    if report_dates(obj,t)!={dt}: raise ValueError("Report date missing or mismatched "+market)
    ix=[t["fields"].index(k) for k in fields]
    out={}
    for r in t["data"]:
        code=str(r[ix[0]]).strip()
        if code not in allowed: continue
        o,hi,lo,c=(number(r[i]) for i in ix[1:5])
        v=number(r[ix[5]],True); turnover=number(r[ix[6]])
        if any(x is None or x<=0 for x in (o,hi,lo,c)) or not lo<=min(o,c)<=max(o,c)<=hi or v is None or v<0 or turnover is None or turnover<0: continue
        if code in out: raise ValueError("Duplicate code "+code)
        out[code]={"symbol":code,"trading_date":dt,"open":o,"high":hi,"low":lo,"close":c,"volume":v,"turnover":turnover,"source_url":url,"retrieved_at":datetime.now(ZoneInfo("UTC")).isoformat()}
    if len(out)<100: raise ValueError("Insufficient valid market rows "+market)
    return list(out.values())

def selected_feed_markets(market_filter):
    if market_filter not in ("TWSE","TPEx","both"):
        raise ValueError("Unknown market selection")
    return ["TWSE","TPEx"] if market_filter=="both" else [market_filter]

def resolve_anchor(requested, dates):
    if not dates:
        raise ValueError("No selected market dates")
    if not requested and len(set(dates.values()))!=1:
        raise ValueError("Latest market dates differ; specify a fixed historical anchor")
    anchor=requested or min(dates.values())
    if parse_date(anchor)!=anchor or any(anchor>dt for dt in dates.values()):
        raise ValueError("Invalid anchor for selected market dates")
    return anchor

def select_history_days(all_days, anchor, count, offset, requested):
    if len(all_days)!=offset+count or all_days[0]!=anchor:
        raise ValueError("Anchor not a verified session")
    window=all_days[offset:offset+count]
    if not requested:
        return window
    dates=requested.replace(","," ").split()
    if len(dates)!=len(set(dates)) or not dates or not set(dates)<=set(window):
        raise ValueError("Explicit history dates must be unique verified sessions in requested window")
    return [dt for dt in window if dt in dates]

def selftest():
    assert select_history_days(["2026-11-27","2026-11-26","2026-11-25"],"2026-11-27",3,0,"2026-11-25,2026-11-27")==["2026-11-27","2026-11-25"]
    for bad in ("2026-11-24","2026-11-25,2026-11-25"):
        try: select_history_days(["2026-11-27","2026-11-26","2026-11-25"],"2026-11-27",3,0,bad)
        except ValueError: pass
        else: raise AssertionError("Invalid explicit dates accepted")
    print("Explicit history dates selftest passed",flush=True)
    assert selected_feed_markets("TWSE")==["TWSE"]
    assert selected_feed_markets("TPEx")==["TPEx"]
    assert selected_feed_markets("both")==["TWSE","TPEx"]
    staggered={"TWSE":"2026-11-30","TPEx":"2026-11-27"}
    assert resolve_anchor("2026-11-27",staggered)=="2026-11-27"
    assert resolve_anchor("2026-08-21",{"TWSE":"2026-11-30"})=="2026-08-21"
    assert resolve_anchor("",{"TPEx":"2026-11-27"})=="2026-11-27"
    for invalid in ("","2026-11-30","2026-12-01","2026/11/27"):
        try: resolve_anchor(invalid,staggered)
        except ValueError: pass
        else: raise AssertionError("Unsafe anchor accepted")
    print("Independent market anchor selftest passed",flush=True)
    with patch("time.sleep"):
        calls=[]
        def transient():
            calls.append(1)
            if len(calls)==1: raise TimeoutError("test")
            if len(calls)==2: raise urllib.error.HTTPError("https://example.invalid",520,"test",None,None)
            return "ok"
        assert retry_source(transient,"selftest")== "ok" and len(calls)==3
        for error,expected in [(NonJSONResponse("invalid JSON"),3),(ValueError("schema"),1),(urllib.error.HTTPError("https://example.invalid",404,"test",None,None),1),(TimeoutError("persistent"),3)]:
            calls.clear()
            def fail():
                calls.append(1)
                raise error
            try: retry_source(fail,"selftest")
            except type(error): assert len(calls)==expected
            else: raise AssertionError("Failure swallowed")
    print("Source retry selftest passed",flush=True)
    fields=FIELDS["TWSE"]
    obj={"stat":"OK","date":"20261127","tables":[{"fields":fields,"data":[[str(1000+i),"100","110","90","105","1000","105000"] for i in range(101)]}]}
    assert len(parse_report(obj,"2026-11-27","TWSE",{str(1000+i) for i in range(101)},"test"))==101
    otc={"stat":"ok","date":"2026/11/27","tables":[{"title":"上櫃股票行情","fields":FIELDS["TPEx"],"data":obj["tables"][0]["data"]},{"title":"管理股票","fields":FIELDS["TPEx"],"data":[]}]}
    assert len(parse_report(otc,"2026-11-27","TPEx",{str(1000+i) for i in range(101)},"test"))==101
    try: parse_report(obj,"2026-11-26","TWSE",set(),"test")
    except ValueError: pass
    else: raise AssertionError("wrong date accepted")

def main():
    selftest()
    dry=os.getenv("DRY_RUN","1")=="1"
    count=int(os.getenv("HISTORY_COUNT","20")); offset=int(os.getenv("HISTORY_OFFSET","0"))
    if not 1<=count<=30 or not 0<=offset<=249 or count+offset>250: raise ValueError("Use 1–30 sessions per batch; offset+count <=250")
    url=os.getenv("SUPABASE_URL","").rstrip("/"); key=os.getenv("SUPABASE_WRITE_KEY","")
    if not dry and (not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co",url) or not key): raise ValueError("Missing credentials")
    market_filter=os.getenv("HISTORY_MARKET","TWSE")
    feeds={"TWSE":TWSE,"TPEx":TPEX}
    snapshots={}
    # A single-market repair must not depend on the other market's availability.
    for market in selected_feed_markets(market_filter):
        feed=feeds[market]
        snapshots[market]=quotes(retry_source(lambda:fetch(feed),market+" latest"),feed,market)
        print("Latest completed source",market,snapshots[market][2],flush=True)
    dates={market:values[2] for market,values in snapshots.items()}
    anchor=resolve_anchor(os.getenv("HISTORY_ANCHOR","").strip(),dates)
    all_days=calendar(anchor,offset+count)
    requested=os.getenv("HISTORY_DATES","").strip()
    days=select_history_days(all_days,anchor,count,offset,requested)
    if requested and market_filter=="both":
        raise ValueError("Explicit date repair must specify one market")
    if requested and any(dt==dates[market_filter] for dt in days):
        raise ValueError("Explicit repair must target historical dates, not latest closing snapshot")
    allowed={market:{r["symbol"] for r in values[0]} for market,values in snapshots.items()}
    if len(allowed)==2 and allowed["TWSE"]&allowed["TPEx"]:
        raise ValueError("Market snapshots have overlapping security codes; retry with synchronized market membership")
    symbols=set(os.getenv("HISTORY_SYMBOLS","").replace(","," ").split())
    if symbols and not symbols<=set().union(*allowed.values()): raise ValueError("Unknown selected symbols")
    print("Anchor:",anchor,"offset:",offset,"days:",days,"selected symbols:",len(symbols),"dry:",dry,flush=True)
    def sources(dt):
        return {"TWSE":endpoint("https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX",date=dt.replace("-",""),type="ALLBUT0999",response="json"),
                "TPEx":endpoint("https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes",date=dt.replace("-","/"),response="json")}
    selected_markets=[m for m in allowed if not symbols or symbols&allowed[m]]
    if not selected_markets: raise ValueError("No selected symbols in selected market")
    if symbols and not symbols<=set().union(*(allowed[m] for m in selected_markets)): raise ValueError("Selected symbols do not match market")
    # Preflight both selected feeds on the latest completed date before ANY writes.
    latest={}
    for market in selected_markets:
        market_day=dates[market]
        src=sources(market_day)[market]
        rows=parse_report(get(src),market_day,market,allowed[market],src)
        base={r["symbol"]:r for r in snapshots[market][1]}
        overlap=[r for r in rows if r["symbol"] in base]
        mismatches=[r["symbol"] for r in overlap if any(r[k]!=base[r["symbol"]][k] for k in ("open","high","low","close","volume"))]
        if len(overlap)<100 or len(overlap)<len(base)*0.98 or mismatches:
            raise ValueError("Preflight "+market+" daily sources differ; mismatched symbols "+str(mismatches[:10])+"; no writes")
        latest[market]=rows
        print("Preflight",market,market_day,"matching OHLCV",len(overlap),flush=True)
        time.sleep(4)
    if not dry: upsert("stocks",[r for market in selected_markets for r in snapshots[market][0]],"symbol",url,key)
    completed=0; failures=[]; written=0
    for dt in days:
        for market in selected_markets:
            src=sources(dt)[market]
            try:
                is_latest=dt==dates[market]
                rows=latest[market] if is_latest else parse_report(get(src),dt,market,allowed[market],src)
                chosen=[r for r in rows if not symbols or r["symbol"] in symbols]
                if not dry and not is_latest and chosen: upsert("stock_daily",chosen,"symbol,trading_date",url,key,ignore_duplicates=True)
                completed+=1; written+=len(chosen)
                print(dt,market,len(chosen),"validated" if dry or is_latest else "insert-only submitted (read-back required)",flush=True)
            except Exception as exc:
                failures.append(dt+" "+market); print("FAILED",dt,market,type(exc).__name__,str(exc)[:180],flush=True)
            time.sleep(12 if requested else 4)
    print("Market sessions validated:",completed,"selected rows:",written,"dry:",dry,flush=True)
    if failures: raise SystemExit("Incomplete batches: "+", ".join(failures))
    print("Current listed universe only; missing/suspended rows are not zero-filled. Unadjusted OHLC.",flush=True)

if __name__=="__main__": main()
