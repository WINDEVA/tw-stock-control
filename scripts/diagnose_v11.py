"""Read-only diagnostics for V1.1. No database key or writes."""
import json, re, time, html, urllib.request, urllib.parse, urllib.error
from datetime import datetime
from zoneinfo import ZoneInfo
from import_daily import TWSE,TPEX,fetch,quotes,number,parse_tpex_flows
from backfill_ohlc import calendar,parse_date,report_dates

def retry(fn,label):
    for attempt in range(3):
        try: return fn()
        except (urllib.error.URLError,TimeoutError) as exc:
            status=getattr(exc,"code",None)
            if status is not None and status not in (408,429,500,502,503,504,520,521,522,523,524): raise
            print("Source retry",label,"attempt",attempt+1,"HTTP",status or type(exc).__name__,flush=True)
            if attempt==2: raise
            time.sleep(5*(attempt+1))

def request(url,as_json=True):
    def read():
        req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Accept":"application/json" if as_json else "text/html"})
        with urllib.request.urlopen(req,timeout=25) as r:
            raw=r.read()
        return json.loads(raw) if as_json else raw.decode("utf-8",errors="replace")
    return retry(read,urllib.parse.urlsplit(url).path)

def url(path,**params):
    return path+"?"+urllib.parse.urlencode(params)

def clean(x):
    return re.sub(r"\s+","",html.unescape(re.sub(r"<[^>]+>","",str(x)))).replace("（","(").replace("）",")")

def tables(obj):
    if not isinstance(obj,dict): return []
    items=[t for t in obj.get("tables",[]) if isinstance(t,dict)]
    if isinstance(obj.get("fields"),list) and isinstance(obj.get("data"),list): items.append(obj)
    return items

def describe(label,obj):
    if isinstance(obj,list):
        print(label,"list rows",len(obj),"keys",list(obj[0]) if obj else [],flush=True);return
    if not isinstance(obj,dict): raise ValueError("Unexpected JSON type")
    print(label,"status",obj.get("stat"),"keys",list(obj.keys()),flush=True)
    for i,t in enumerate(tables(obj)):
        rows=t.get("data",[])
        print("table",i,"title",str(t.get("title",""))[:160],"dates",sorted(report_dates(obj,t)),"rows",len(rows),"fields",t.get("fields"),flush=True)
        # Public market data only; no account or key information.
        for r in rows:
            if isinstance(r,list) and r and str(r[0]).strip() in {"2330","3264","4908","6488"}:
                print("public sample",r,flush=True)

def find_ohlc(obj,dt,base):
    required=["代號","開盤","最高","最低","收盤","成交股數","成交金額(元)"]
    candidates=[]
    for t in tables(obj):
        f=[clean(x) for x in t.get("fields",[])]
        if all(f.count(x)==1 for x in required): candidates.append((t,f))
    if len(candidates)!=1: raise ValueError("No unique normalized OTC OHLC table")
    t,f=candidates[0]
    if report_dates(obj,t)!={dt}: raise ValueError("Unverified report date")
    ix=[f.index(k) for k in required]
    stats={"matched_codes":0,"ohlc_match":0,"volume_equal":0,"volume_lower":0,"volume_higher":0,"volume_multiple_1000":0}
    for row in t["data"]:
        code=str(row[ix[0]]).strip()
        if code not in base: continue
        vals=[number(row[i]) for i in ix[1:5]]
        v=number(row[ix[5]],True)
        if any(x is None for x in vals) or v is None: continue
        old=base[code];stats["matched_codes"]+=1
        if vals==[old[k] for k in ("open","high","low","close")]: stats["ohlc_match"]+=1
        stats["volume_equal"]+=v==old["volume"];stats["volume_lower"]+=v<old["volume"];stats["volume_higher"]+=v>old["volume"];stats["volume_multiple_1000"]+=v%1000==0
    print("OTC latest vs OpenAPI",stats,flush=True)
    if stats["matched_codes"]<100 or stats["ohlc_match"]!=stats["matched_codes"]: raise ValueError("Insufficient or inconsistent OHLC comparison")
    return stats

def margin_table(obj,dt,allowed):
    # Official grouped header: stock code/name, six margin columns, six short columns, offset, note.
    expected=["代號","名稱","買進","賣出","現金償還","前日餘額","今日餘額","次一營業日限額","買進","賣出","現券償還","前日餘額","今日餘額","次一營業日限額","資券互抵","註記"]
    out=[]
    for t in tables(obj):
        fields=[clean(x) for x in t.get("fields",[])]
        if fields!=expected: continue
        if report_dates(obj,t)!={dt}: raise ValueError("Margin date mismatch")
        found={}
        for r in t["data"]:
            code=str(r[0]).strip()
            if code not in allowed: continue
            if code in found: raise ValueError("Duplicate margin code")
            vals=[number(r[i],True) for i in (5,6,11,12)]
            if any(v is None or v<0 for v in vals): raise ValueError("Invalid margin balances")
            found[code]=vals
        out.append(found)
    if len(out)!=1 or len(out[0])<100: raise ValueError("Margin header/coverage not yet verified")
    print("TWSE margin validated",len(out[0]),"rows; reported trading units, latest balance provisional; not written",flush=True)
    return out[0]

def probe_page(label,page,dt,old):
    markup=request(page,False)
    actions=re.findall(r'''action\s*:\s*["']([A-Za-z0-9/_-]+)["']''',markup)
    forms=re.findall(r'''<form\b[^>]*id=["']tables-form["'][^>]*>(.*?)</form>''',markup,re.S|re.I)
    print(label,"actions",actions,"form names",[re.findall(r'''name=["']([^"']+)["']''',f) for f in forms],flush=True)
    if len(set(actions))!=1 or not forms: raise ValueError("Official form discovery needs review")
    action=actions[0];form=forms[0]
    # Discover actual published select/input values instead of guessing EW/Daily.
    params={"date":dt.replace("-","/"),"response":"json"}
    for attrs,body in re.findall(r'<select\b([^>]*)>(.*?)</select>',form,re.S|re.I):
        m=re.search(r'\bname=["\']([^"\']+)["\']',attrs)
        if not m: continue
        options=[]
        for oa,ob in re.findall(r'<option\b([^>]*)>(.*?)</option>',body,re.S|re.I):
            v=re.search(r'\bvalue=["\']([^"\']*)["\']',oa)
            if v: options.append((v.group(1),clean(ob),bool(re.search(r'\bselected\b',oa))))
        print(label,"select",m.group(1),"options",options,flush=True)
        if m.group(1) in ("type","cate","sect"):
            selected=[v for v,t,sel in options if sel and v]
            full=[v for v,t,sel in options if v and ("全部" in t or t in ("日報表","日報","每日","全市場","所有"))]
            values=full or selected or [v for v,t,sel in options if v]
            if values: params[m.group(1)]=values[0]
    for attrs in re.findall(r'<input\b([^>]*)>',form,re.I):
        name=re.search(r'\bname=["\']([^"\']+)["\']',attrs)
        val=re.search(r'\bvalue=["\']([^"\']*)["\']',attrs)
        typ=re.search(r'\btype=["\']([^"\']+)["\']',attrs)
        if not name or name.group(1) in params: continue
        if name.group(1) in ("type","cate","sect","id","code"):
            if typ and typ.group(1)=="radio" and not re.search(r'\bchecked\b',attrs): continue
            params[name.group(1)]=val.group(1) if val else ""
    for day in (dt,old):
        params["date"]=day.replace("-","/")
        src=url("https://www.tpex.org.tw/www/zh-tw/"+action,**params)
        print(label,"parameters",params,flush=True)
        obj=request(src);describe(label+" "+day,obj)
        if not isinstance(obj,dict) or str(obj.get("stat","")).lower()!="ok" or not tables(obj):
            raise ValueError("Report unavailable or invalid parameters")
        time.sleep(3)
    print(label,"report schemas captured; manual mapping review required",flush=True)

def main():
    failures=[]
    listed,base,dt,od=[],[],None,None
    def run(label,fn):
        try: return fn()
        except Exception as e:
            failures.append(label);print("NEEDS REVIEW",label,type(e).__name__,str(e)[:160],flush=True)
            return None
    a=run("TWSE daily baseline",lambda:quotes(retry(lambda:fetch(TWSE),"TWSE daily"),TWSE,"TWSE"))
    if a: listed,_,dt=a
    b=run("TPEx daily baseline",lambda:quotes(retry(lambda:fetch(TPEX),"TPEx daily"),TPEX,"TPEx"))
    if b: _,base,od=b
    if dt and od and dt!=od:
        failures.append("Market dates differ");print("NEEDS REVIEW market dates differ",dt,od,flush=True)
    # Use an independently verified completed session, never invent today's close.
    anchor=dt or od
    if not anchor:
        raise SystemExit("Neither official daily baseline available; no session verified")
    days=run("Official calendar",lambda:retry(lambda:calendar(anchor,2),"TWSE calendar"))
    if not days or len(days)!=2 or days[0]!=anchor:
        raise SystemExit("No verified two-session calendar")
    old=days[1]
    print("Official sessions",anchor,old,flush=True)
    def ohlc():
        for d in (anchor,old):
            src=url("https://www.tpex.org.tw/www/zh-tw/afterTrading/otc",date=d.replace("-","/"),type="EW",response="json")
            obj=request(src);describe("OTC OHLC "+d,obj)
            if d==anchor:
                if base and od==anchor: run("OTC OHLC cross-check",lambda:find_ohlc(obj,d,{r["symbol"]:r for r in base}))
                else: print("OTC OHLC cross-check deferred: no matching daily baseline",flush=True)
            time.sleep(3)
    def margin():
        src=url("https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN",date=anchor.replace("-",""),selectType="ALL",response="json")
        obj=request(src);describe("TWSE margin",obj)
        if listed and dt==anchor: margin_table(obj,anchor,{r["symbol"] for r in listed})
        else: print("TWSE margin cross-check deferred: no matching baseline",flush=True)
    tasks=[("OTC OHLC",ohlc),("OTC all-session OHLC",lambda:probe_page("OTC all-session OHLC","https://www.tpex.org.tw/zh-tw/mainboard/trading/info/pricing.html",anchor,old)),("OTC institutional",lambda:probe_page("OTC institutional","https://www.tpex.org.tw/zh-tw/mainboard/trading/major-institutional/3itrade/day.html",anchor,old)),("TWSE margin",margin),("OTC margin",lambda:probe_page("OTC margin","https://www.tpex.org.tw/zh-tw/mainboard/trading/margin-trading/transactions.html",anchor,old))]
    for label,fn in tasks:
        run(label,fn)
        time.sleep(3)
    print("Diagnostics finished; no database writes. Unresolved:",failures,flush=True)
    if failures: raise SystemExit(1)

if __name__=="__main__":main()
