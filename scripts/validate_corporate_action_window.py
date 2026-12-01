"""Full-window corporate action validation; no database credentials or writes."""
import json, time, hashlib
from collections import Counter
from pathlib import Path
from datetime import datetime, timezone
from diagnose_corporate_actions import BASES, tables, schema_map, decimal, normalize
from backfill_ohlc import endpoint, get, parse_date

START, END = "2026-06-04", "2026-11-27"
SOURCES = {**BASES, "TWSE_face": ("https://www.twse.com.tw/rwd/zh/change/TWTB8U", False)}
SPECIAL = {
    "TWSE_split": ("恢復買賣日期","ETF代號","停止買賣前收盤價格","恢復買賣參考價"),
    "TWSE_reduction": ("恢復買賣日期","股票代號","停止買賣前收盤價格","恢復買賣參考價"),
    "TPEx_split": ("恢復買賣日期","證券代號","最後交易日之收盤價格","恢復買賣開始參考價"),
    "TPEx_reverse": ("恢復買賣日期","證券代號","最後交易日之收盤價格","恢復買賣開始參考價"),
    "TPEx_reduction": ("恢復買賣日期","股票代號","最後交易日之收盤價格","減資恢復買賣開始日參考價格"),
}
EXPECTED = {"TWSE_ex": (425,60), "TPEx_ex": (318,64)}
def range_echo(name,obj,start=START,end=END):
    if name.startswith("TPEx"):
        a,b=str(obj.get("date","")).split("~")
    else:
        a=obj.get("strDate",obj.get("startDate",""))
        b=obj.get("endDate","")
    if (parse_date(a),parse_date(b))!=(start,end):
        raise ValueError("Official response range does not match requested range")

def extract(name,obj,url,start=START,end=END):
    range_echo(name,obj,start,end)
    ts=tables(obj)
    if name.endswith("_ex"):
        matches=[(t,schema_map(t["fields"])) for t in ts]
        matches=[(t,m) for t,m in matches if m is not None]
    elif name in SPECIAL:
        needed=SPECIAL[name]
        matches=[]
        for t in ts:
            fields=[normalize(x) for x in t["fields"]]
            if all(fields.count(normalize(x))==1 for x in needed):
                matches.append((t,dict(zip(("date","code","prior","reference"),[fields.index(normalize(x)) for x in needed]))))
    else:
        raise ValueError("Face value report schema remains discovery-only")
    if len(matches)!=1:
        raise ValueError("Missing or ambiguous schema")
    t,m=matches[0]
    rows=[]
    for r in t["data"]:
        if len(r)!=len(t["fields"]):
            raise ValueError("Field count mismatch")
        dt=parse_date(r[m["date"]])
        if not start<=dt<=end:
            raise ValueError("Out of range event")
        code=str(r[m["code"]]).strip()
        prior,ref=decimal(r[m["prior"]]),decimal(r[m["reference"]])
        kind=str(r[m["kind"]]).strip() if "kind" in m else name
        if not code or not kind or prior is None or ref is None:
            raise ValueError("Missing or nonpositive price/identity: "+dt+" "+code)
        rows.append({"date":dt,"symbol":code,"label":kind,"prior":str(prior),"reference":str(ref),"source_url":url})
    if len({(r["date"],r["symbol"]) for r in rows})!=len(rows):
        raise ValueError("Same report duplicate event")
    if name in EXPECTED and (start,end)==(START,END):
        checks=(sum("2026-07-01"<=r["date"]<="2026-07-31" for r in rows),sum("2026-11-01"<=r["date"]<=END for r in rows))
        if checks!=EXPECTED[name]:
            raise ValueError("Full-range counts differ from prior verified sample: "+str(checks))
    return rows

def main():
    out=Path("corporate-action-diagnostics")
    out.mkdir(exist_ok=True)
    statuses={}
    all_rows=[]
    for name,(base,slash) in SOURCES.items():
        fmt=lambda d:d.replace("-","/" if slash else "")
        url=endpoint(base,startDate=fmt(START),endDate=fmt(END),response="json")
        print("FULL PROBE",name,url,flush=True)
        try:
            obj=get(url)
            raw=json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
            (out/(name+".json")).write_bytes(raw)
            meta={"sha256":hashlib.sha256(raw).hexdigest(),"source_url":url,"retrieved_at":datetime.now(timezone.utc).isoformat()}
            print("FULL SCHEMA",name,[(t.get("title"),t["fields"],len(t["data"])) for t in tables(obj)],flush=True)
            if name=="TWSE_face":
                statuses[name]={**meta,"status":"schema_discovery_only"}
            else:
                rows=extract(name,obj,url)
                statuses[name]={**meta,"status":"validated_rows" if rows else "empty_unconfirmed","count":len(rows),"month_counts":dict(Counter(r["date"][:7] for r in rows))}
                all_rows.extend({"source_type":name,**r} for r in rows)
        except Exception as exc:
            statuses[name]={"status":"failed","error":type(exc).__name__+": "+str(exc)[:200],"source_url":url}
        print("FULL RESULT",name,statuses[name],flush=True)
        time.sleep(12)
    statuses["TPEx_face"]={"status":"endpoint_not_verified"}
    keys=Counter((r["source_type"].split("_")[0],r["symbol"],r["date"]) for r in all_rows)
    collisions=[list(k) for k,v in keys.items() if v>1]
    report={"start":START,"end":END,"statuses":statuses,"cross_report_collisions":collisions,"row_count":len(all_rows),"coverage_certified":False}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    (out/"normalized-candidates.json").write_text(json.dumps(all_rows,ensure_ascii=False))
    print("FULL SUMMARY",json.dumps(report,ensure_ascii=False),flush=True)
    print("No database writes; candidate events only, not adjustment factors or complete coverage.",flush=True)
    if any(statuses[k]["status"]!="validated_rows" for k in EXPECTED):
        raise SystemExit("Ordinary ex-right full-range validation failed")
if __name__=="__main__":
    main()
