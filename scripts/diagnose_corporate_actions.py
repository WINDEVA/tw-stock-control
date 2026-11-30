"""Read-only discovery of official corporate-action range reports.
No DB access, no adjusted price production. Candidate paths need runtime validation.
"""
import json, time, hashlib, re
from collections import Counter
from decimal import Decimal, InvalidOperation
from backfill_ohlc import endpoint, get, parse_date

BASES = {
    "TWSE_ex": ("https://www.twse.com.tw/rwd/zh/exRight/TWT49U", False),
    "TPEx_ex": ("https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ", True),
    "TWSE_split": ("https://www.twse.com.tw/rwd/zh/split/TWTCAU", False),
    "TWSE_reduction": ("https://www.twse.com.tw/rwd/zh/reducation/TWTAUU", False),
    "TPEx_split": ("https://www.tpex.org.tw/www/zh-tw/bulletin/etfSplitRslt", True),
    "TPEx_reverse": ("https://www.tpex.org.tw/www/zh-tw/bulletin/etfRvsRslt", True),
    "TPEx_reduction": ("https://www.tpex.org.tw/www/zh-tw/bulletin/revivt", True),
}
WINDOWS = [("2026-07-01","2026-07-31"), ("2026-11-01","2026-11-27")]
ALIASES = {
    "date": ("資料日期","除權息日期","除權除息日期","除權息日"),
    "code": ("股票代號","代號","證券代號"),
    "prior": ("除權息前收盤價","除權息前收盤價格"),
    "reference": ("除權息參考價","除權息參考價格"),
    "kind": ("權/息","權或息","權息","權／息"),
}
def normalize(s):
    return re.sub(r"\s+","",str(s)).replace("／","/")

def tables(obj):
    out = []
    if isinstance(obj.get("fields"),list) and isinstance(obj.get("data"),list):
        out.append(obj)
    for t in obj.get("tables",[]):
        if isinstance(t,dict) and isinstance(t.get("fields"),list) and isinstance(t.get("data"),list):
            out.append(t)
    return out

def schema_map(fields):
    keys=[normalize(x) for x in fields]
    out={}
    for k,aliases in ALIASES.items():
        matches=[i for i,v in enumerate(keys) if v in {normalize(x) for x in aliases}]
        if len(matches)!=1:
            return None
        out[k]=matches[0]
    return out

def decimal(value):
    try:
        d=Decimal(str(value).strip().replace(",",""))
        if d.is_finite() and d>0:
            return d
    except (InvalidOperation,ValueError):
        pass
    return None

def inspect_ex(obj,start,end):
    candidates=[(t,schema_map(t["fields"])) for t in tables(obj)]
    candidates=[(t,m) for t,m in candidates if m is not None]
    if len(candidates)!=1:
        raise ValueError("Unrecognized or ambiguous ex-right schema")
    t,m=candidates[0]
    events=[]
    anomalies=[]
    for row in t["data"]:
        if len(row)!=len(t["fields"]):
            raise ValueError("Field count mismatch")
        dt=parse_date(row[m["date"]])
        if not start<=dt<=end:
            raise ValueError("Report returned out-of-range date "+dt)
        code=str(row[m["code"]]).strip()
        prior=decimal(row[m["prior"]]); ref=decimal(row[m["reference"]])
        kind=str(row[m["kind"]]).strip()
        if not code or not kind or prior is None or ref is None:
            anomalies.append([dt,code,kind])
        events.append((dt,code,kind,str(prior),str(ref)))
    keys=Counter((r[0],r[1]) for r in events)
    collisions=[k for k,v in keys.items() if v>1]
    print("EX summary",len(events),"date range",min((x[0] for x in events),default=None),max((x[0] for x in events),default=None),
          "event labels",dict(Counter(x[2] for x in events)),"nonpositive/missing",len(anomalies),"same-day collisions",len(collisions),flush=True)
    print("EX sample",events[:3],"anomaly sample",anomalies[:5],"collision sample",collisions[:5],flush=True)
    return events

def probe(name,start,end):
    base,slash=BASES[name]
    fmt=lambda d:d.replace("-","/" if slash else "")
    url=endpoint(base,startDate=fmt(start),endDate=fmt(end),response="json")
    print("PROBE",name,start,end,url,flush=True)
    obj=get(url)
    ts=tables(obj)
    print("RESPONSE", "keys",list(obj.keys()),"stat",obj.get("stat"),"date",obj.get("date"),"title",str(obj.get("title",""))[:200],flush=True)
    print("TABLES",[(t.get("title"),t["fields"],len(t["data"]),t.get("total")) for t in ts],flush=True)
    if name.endswith("_ex"):
        return inspect_ex(obj,start,end)
    # Special-event schemas are deliberately not normalized before evidence.
    for t in ts:
        print("DISCOVERY sample",t["data"][:2],flush=True)
    if not ts or not any(t["data"] for t in ts):
        print("SPECIAL EMPTY: not evidence of complete zero-event coverage",flush=True)
    return None

def selftest():
    obj={"stat":"OK","fields":["資料日期","股票代號","權/息","除權息前收盤價","除權息參考價"],"data":[["115年11月24日","00930","息","20.18","19.43"]]}
    rows=inspect_ex(obj,"2026-11-01","2026-11-27")
    assert rows==[("2026-11-24","00930","息","20.18","19.43")]
    try: inspect_ex(obj,"2026-07-01","2026-07-31")
    except ValueError: pass
    else: raise AssertionError("Accepted wrong date range")
    assert schema_map(["代號","權或息"]) is None
    print("SELFTEST passed (synthetic inputs only)",flush=True)

def main():
    selftest()
    failures=[]
    results={}
    for name in BASES:
        windows=WINDOWS if name.endswith("_ex") else [("2026-11-01","2026-11-27")]
        for start,end in windows:
            try:
                rows=probe(name,start,end)
                if name.endswith("_ex"):
                    if not rows:
                        raise ValueError("Empty monthly sample; completeness unverified")
                    results[(name,start)]=rows
            except Exception as exc:
                print("PROBE FAILED",name,start,end,type(exc).__name__,str(exc)[:240],flush=True)
                if name.endswith("_ex"): failures.append((name,start))
            time.sleep(12)
    try:
        day=probe("TWSE_ex","2026-11-24","2026-11-24")
        month=results.get(("TWSE_ex","2026-11-01"),[])
        if not day or sorted(day)!=sorted(x for x in month if x[0]=="2026-11-24"):
            raise ValueError("Monthly and single-day samples differ")
        if ("2026-11-24","00930","息","20.18","19.43") not in day:
            raise ValueError("Known official example did not match")
        print("TWSE known example and date-range crosscheck passed",flush=True)
    except Exception as exc:
        failures.append(("TWSE_ex","single-day-crosscheck"))
        print("CROSSCHECK FAILED",type(exc).__name__,str(exc)[:240],flush=True)
    print("No database writes. Special-event coverage, full historical coverage and adjustment factors remain unverified.",flush=True)
    if failures:
        raise SystemExit("Mandatory ex-right probe failures: "+str(failures))
    print("Ordinary ex-right sampled endpoints passed; not full coverage certification.",flush=True)

if __name__=="__main__":
    main()
