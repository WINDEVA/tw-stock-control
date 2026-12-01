"""Retry only missing TWSE ex-right report as six bounded monthly windows."""
import json, hashlib, time
from datetime import datetime, timezone
from pathlib import Path
from collections import Counter
from validate_corporate_action_window import START, END, SOURCES, extract
from backfill_ohlc import get, endpoint

WINDOWS=[("2026-06-04","2026-06-30"),("2026-07-01","2026-07-31"),
         ("2026-08-01","2026-08-31"),("2026-09-01","2026-09-30"),
         ("2026-10-01","2026-10-31"),("2026-11-01","2026-11-27")]
EXPECTED={"2026-07":425,"2026-11":60}
def main():
    out=Path("corporate-action-diagnostics")
    out.mkdir(exist_ok=True)
    all_rows=[]; statuses={}
    for start,end in WINDOWS:
        month=start[:7]
        url=endpoint(SOURCES["TWSE_ex"][0],startDate=start.replace("-",""),endDate=end.replace("-",""),response="json")
        print("MONTH PROBE",month,url,flush=True)
        try:
            obj=get(url)
            raw=json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
            (out/("TWSE_ex_"+month+".json")).write_bytes(raw)
            rows=extract("TWSE_ex",obj,url,start,end)
            if not rows or (month in EXPECTED and len(rows)!=EXPECTED[month]):
                raise ValueError("Monthly count empty or differs from verified sample")
            statuses[month]={"status":"validated_rows","count":len(rows),"source_url":url,"sha256":hashlib.sha256(raw).hexdigest(),"retrieved_at":datetime.now(timezone.utc).isoformat()}
            all_rows.extend({"source_type":"TWSE_ex",**r} for r in rows)
        except Exception as exc:
            statuses[month]={"status":"failed","error":type(exc).__name__+": "+str(exc)[:200],"source_url":url}
        print("MONTH RESULT",month,statuses[month],flush=True)
        time.sleep(15)
    keys=Counter((r["symbol"],r["date"]) for r in all_rows)
    collisions=[list(k) for k,v in keys.items() if v>1]
    summary={"start":START,"end":END,"source_type":"TWSE_ex","prior_evidence_run":46565701383,
             "statuses":statuses,"row_count":len(all_rows),"collisions":collisions,"coverage_certified":False}
    (out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    (out/"normalized-candidates.json").write_text(json.dumps(all_rows,ensure_ascii=False))
    print("MONTH SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
    if collisions or any(s["status"]!="validated_rows" for s in statuses.values()):
        raise SystemExit("Monthly validation incomplete")
    print("TWSE monthly report validation passed; no database writes. Other sources and factor coverage remain separate.",flush=True)
if __name__=="__main__":
    main()
