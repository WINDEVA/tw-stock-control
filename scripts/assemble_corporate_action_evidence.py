"""Reuse hashed public snapshots and repair only missing July; no DB writes."""
import json, hashlib, time
from datetime import datetime, timezone
from collections import Counter
from pathlib import Path
from validate_corporate_action_window import START, END, SOURCES, SPECIAL, extract
from repair_twse_corporate_actions import WINDOWS
from backfill_ohlc import get, endpoint

FULL_HASHES={"TPEx_ex":"179a59d5fe704179981e9324a713ab59ff92f47682d673eb21168e184c8c98da","TWSE_split":"37d85c04bb969b8652745fd54390d1b5b86e911702579fb5edea5dfc9c820842","TWSE_reduction":"f4cce1de10888c89b8a6cd5c2239e630d7acc3259a655d472be92495e92e785e","TPEx_split":"58cb0ba03a73367151d2e58508ae4109ea1bbebac12af9b78ea609d7937b7b77","TPEx_reverse":"8c5afe88b6c122bb0cb486f6d66d21e04aab341a89a872c67fb442eb1c3885e9","TPEx_reduction":"f23af450bfc20a5bc571cd9b463d69611a9d1edbe5695729aaa9a673f9d6c525","TWSE_face":"5e5025e92d14111e1bff319538b7a1ecfbb0539d8c0f214e623d2304d7d1372a"}
MONTH_HASHES={"2026-06":"83a13f8437f5824eb2fc910efc26e92edc779e929ccf0282dd32027f9514902a","2026-08":"48d921194388a08cdf865d891ff0920a16a8dd08e341d7cba7c7d0656e5e2ef1","2026-09":"ab246a9b3857f8edf1d52a68998317c73559f239e698e0be7a67b73786f0b773","2026-10":"83dee6e9f5df5656303b221e782e50ae4ba9bd65dab8b1a40c939631bbc4ef22","2026-11":"5227a324b1f428a8311605d876d09cf476be1b3a9a812fa12a45e8e171e222ee"}
SPECIAL["TWSE_face"]=("恢復買賣日期","股票代號","停止買賣前收盤價格","恢復買賣參考價")
COUNTS={"TPEx_ex":900,"TWSE_split":2,"TWSE_reduction":16,"TPEx_split":0,"TPEx_reverse":0,"TPEx_reduction":21,"TWSE_face":1,
        "2026-06":257,"2026-07":425,"2026-08":192,"2026-09":109,"2026-10":67,"2026-11":60}
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def url_for(name,start,end):
    base,slash=SOURCES[name]
    fmt=lambda d:d.replace("-","/" if slash else "")
    return endpoint(base,startDate=fmt(start),endDate=fmt(end),response="json")
def saved(root,filename,expected,out):
    raw=(root/filename).read_bytes()
    if sha(raw)!=expected:
        raise ValueError("Saved snapshot hash mismatch: "+filename)
    (out/filename).write_bytes(raw)
    return json.loads(raw)
def fetch_july(out,start,end):
    url=url_for("TWSE_ex",start,end)
    obj=get(url)
    raw=json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
    filename="TWSE_ex_"+start+"_"+end+".json"
    (out/filename).write_bytes(raw)
    rows=extract("TWSE_ex",obj,url,start,end)
    return rows,{"source_url":url,"sha256":sha(raw),"retrieved_at":datetime.now(timezone.utc).isoformat(),"count":len(rows),"file":filename}
def main():
    out=Path("corporate-action-diagnostics")
    out.mkdir(exist_ok=True)
    full=Path("prior-full")
    month=Path("prior-month")
    fs=json.loads((full/"summary.json").read_text())
    ms=json.loads((month/"summary.json").read_text())
    if (fs["start"],fs["end"],ms["start"],ms["end"])!=(START,END,START,END):
        raise ValueError("Saved snapshots cover wrong period")
    statuses={}
    all_rows=[]
    def add(name,key,rows,meta):
        if len(rows)!=COUNTS[key]:
            raise ValueError("Unexpected event count for "+key)
        statuses[key]={**meta,"status":"validated_rows" if rows else "empty_unconfirmed","count":len(rows)}
        all_rows.extend({"source_type":name,**r} for r in rows)
    for name,expected in FULL_HASHES.items():
        obj=saved(full,name+".json",expected,out)
        url=url_for(name,START,END)
        meta={"source_url":url,"sha256":expected,"retrieved_at":fs["statuses"][name]["retrieved_at"],"evidence_run":46565701383}
        try:
            add(name,name,extract(name,obj,url),meta)
        except Exception as exc:
            if name!="TWSE_face":
                raise
            # Face report metadata may use a different range schema. Retain
            # its exact hashed snapshot but do not infer range coverage.
            statuses[name]={**meta,"status":"range_schema_unverified","error":type(exc).__name__+": "+str(exc)[:200]}
            print("FACE RANGE DIAGNOSTIC",json.dumps({k:v for k,v in obj.items() if k not in ("data","tables","notes","formula","fields")},ensure_ascii=False)[:1800],flush=True)
            print("FACE SCHEMA",[(t.get("title"),t.get("fields"),len(t.get("data",[]))) for t in __import__("diagnose_corporate_actions").tables(obj)],flush=True)
    for start,end in WINDOWS:
        key=start[:7]
        if key not in MONTH_HASHES:
            continue
        expected=MONTH_HASHES[key]
        obj=saved(month,"TWSE_ex_"+key+".json",expected,out)
        url=url_for("TWSE_ex",start,end)
        add("TWSE_ex",key,extract("TWSE_ex",obj,url,start,end),{"source_url":url,"sha256":expected,"retrieved_at":ms["statuses"][key]["retrieved_at"],"evidence_run":46573229605})
    try:
        try:
            rows,meta=fetch_july(out,"2026-07-01","2026-07-31")
            add("TWSE_ex","2026-07",rows,{"parts":[meta]})
        except Exception as exc:
            print("JULY MONTH FAILED",type(exc).__name__,str(exc)[:160],flush=True)
            time.sleep(20)
            combined=[]; parts=[]
            for a,b in [("2026-07-01","2026-07-15"),("2026-07-16","2026-07-31")]:
                rows,meta=fetch_july(out,a,b)
                combined.extend(rows); parts.append(meta)
                time.sleep(15)
            add("TWSE_ex","2026-07",combined,{"parts":parts})
    except Exception as exc:
        statuses["2026-07"]={"status":"failed","error":type(exc).__name__+": "+str(exc)[:200]}
    keys=Counter((r["source_type"].split("_")[0],r["symbol"],r["date"]) for r in all_rows)
    collisions=[list(k) for k,v in keys.items() if v>1]
    statuses["TPEx_face"]={"status":"endpoint_not_verified"}
    report={"start":START,"end":END,"statuses":statuses,"row_count":len(all_rows),"cross_report_collisions":collisions,"coverage_certified":False,"candidate_rows_only":True,"prior_runs":[46565701383,46573229605]}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    (out/"normalized-candidates.json").write_text(json.dumps(all_rows,ensure_ascii=False))
    print("ASSEMBLED SUMMARY",json.dumps(report,ensure_ascii=False),flush=True)
    if statuses["2026-07"]["status"]!="validated_rows" or collisions:
        raise SystemExit("Candidate evidence incomplete or overlapping")
    print("All retained samples plus July revalidated. No production coverage or factors certified.",flush=True)
if __name__=="__main__":
    main()
