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

def upsert(table,rows,conflict,url,key):
    for i in range(0,len(rows),200):
        body=json.dumps(rows[i:i+200],ensure_ascii=False,allow_nan=False).encode()
        u=url+"/rest/v1/"+table+"?"+urllib.parse.urlencode({"on_conflict":conflict})
        headers={"apikey":key,"Content-Type":"application/json","Prefer":"resolution=merge-duplicates,return=minimal"}
        if key.startswith("ey"): headers["Authorization"]="Bearer "+key
        try:
            with urllib.request.urlopen(urllib.request.Request(u,data=body,headers=headers,method="POST"),timeout=45) as r:
                if r.status not in (200,201,204): raise RuntimeError("Unexpected database status")
        except urllib.error.HTTPError as e:
            raise RuntimeError("Database write failed "+table+" HTTP "+str(e.code)) from None

def main():
    url=os.getenv("SUPABASE_URL","").rstrip("/")
    key=os.getenv("SUPABASE_WRITE_KEY","")
    dry=os.getenv("DRY_RUN","")=="1"
    if not dry and (not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co",url) or not key):
        raise SystemExit("Missing backend connection configuration")
    a,b,d1=quotes(fetch(TWSE),TWSE,"TWSE")
    c,d,d2=quotes(fetch(TPEX),TPEX,"TPEx")
    idx=index_rows(fetch(INDEX))
    if d1!=d2 or idx[0]["trading_date"]!=d1: raise SystemExit("Source dates differ; no writes performed. Retry after official updates.")
    if set(r["symbol"] for r in a)&set(r["symbol"] for r in c): raise SystemExit("Overlapping securities; no writes performed")
    print("Official source date:",d1,"TWSE:",len(b),"TPEx:",len(d),"Index:",len(idx))
    if dry: return
    upsert("stocks",a+c,"symbol",url,key)
    upsert("stock_daily",b+d,"symbol,trading_date",url,key)
    upsert("market_daily",idx,"instrument,trading_date,session",url,key)
    print("Import complete. Existing date/symbol rows upserted, not duplicated.")

if __name__=="__main__":
    main()
