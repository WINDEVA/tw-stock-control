"""Refine only previously quarantined events and two OTC face-value rows.
Preserve all prior matched candidates without another full-market query.
No database writes or trading signal enablement.
"""
import json, hashlib
from pathlib import Path
from collections import Counter, defaultdict
from decimal import Decimal
from datetime import date, timedelta, datetime, timezone
from bisect import bisect_left
from audit_corporate_action_factors import (
    START, END, CODE, rest, market_sessions, read_bars, assess
)
from validate_corporate_action_window import SPECIAL, extract
from backfill_ohlc import endpoint

ROOT=Path("prior-factor-audit")
OUT=Path("corporate-action-refined-audit")
SPECIAL["TPEx_face"]=("恢復買賣日期","證券代號","最後交易日之收盤價格","恢復買賣開始參考價")
EXPECTED={"outside_auditable_session_window":23,"out_of_current_universe_or_market_mismatch":49,"price_matched_candidate":1953,"raw_bar_missing":25}

def review(row,master,sessions):
    dt=row["date"]; symbol=row["symbol"]; market=row["source_type"].split("_")[0]
    if not CODE.fullmatch(symbol):
        return {"audit_status":"outside_supported_code_format"}
    if symbol not in master:
        return {"audit_status":"absent_current_master_unverified_history"}
    if master[symbol]!=market:
        return {"audit_status":"market_membership_mismatch"}
    if dt==START:
        return {"audit_status":"window_start_prior_unavailable"}
    if dt not in sessions:
        return {"audit_status":"event_date_not_in_verified_session_sample"}
    previous=sessions[bisect_left(sessions,dt)-1]
    special=not row["source_type"].endswith("_ex")
    start=max(START,(date.fromisoformat(dt)-timedelta(days=45)).isoformat()) if special else previous
    bars=read_bars([symbol],start,dt)
    result=assess(row,bars,previous,special)
    if result["audit_status"]=="raw_bar_missing":
        result["missing_prior_bar"]=not any(s==symbol and d<dt for s,d in bars)
        result["missing_event_bar"]=(symbol,dt) not in bars
        result["audit_status"]=("missing_prior_and_event_bar" if result["missing_prior_bar"] and result["missing_event_bar"] else
                                "missing_prior_bar" if result["missing_prior_bar"] else "missing_event_bar")
    return result

def main():
    OUT.mkdir(exist_ok=True)
    prior=json.loads((ROOT/"summary.json").read_text())
    rows=json.loads((ROOT/"audited-candidates.json").read_text())
    counts=Counter(r["audit_status"] for r in rows)
    if dict(counts)!=EXPECTED or len(rows)!=2050 or prior["candidate_events"]!=2050 or prior["production_eligible"] is not False:
        raise ValueError("Unexpected prior audit counts or state")
    if any(r.get("production_eligible") is not False for r in rows):
        raise ValueError("Prior production state invalid")
    raw=(ROOT/"TPEx_face.json").read_bytes()
    source=endpoint("https://www.tpex.org.tw/www/zh-tw/bulletin/pvChgRslt",startDate=START.replace("-","/"),endDate=END.replace("-","/"),response="json")
    face=extract("TPEx_face",json.loads(raw),source)
    if len(face)!=2:
        raise ValueError("OTC face-value report count changed")
    rows.extend({"source_type":"TPEx_face",**r,"audit_status":"new_face_candidate","production_eligible":False} for r in face)
    keys=Counter((r["source_type"].split("_")[0],r["symbol"],r["date"]) for r in rows)
    master={r["symbol"]:r["market"] for r in rest("stocks",{"select":"symbol,market","order":"symbol"})}
    sessions=market_sessions()
    result=[]
    for row in rows:
        k=(row["source_type"].split("_")[0],row["symbol"],row["date"])
        old=row["audit_status"]
        if keys[k]>1:
            new={"audit_status":"same_day_event_collision"}
        elif old=="price_matched_candidate":
            result.append({**row,"audit_reused":True}); continue
        else:
            new=review(row,master,sessions)
        # Remove stale candidate fields from any reclassified row.
        clean={k:v for k,v in row.items() if k not in ("candidate_factor","raw_prior","raw_prior_date","raw_event_close")}
        result.append({**clean,**new,"prior_audit_status":old,"production_eligible":False})
    counts=Counter(r["audit_status"] for r in result)
    non_sessions=Counter(r["date"] for r in result if r["audit_status"]=="event_date_not_in_verified_session_sample")
    status={**prior["source_status"],"TPEx_face":{"count":2,"status":"validated_rows","source_url":source,"sha256":hashlib.sha256(raw).hexdigest()}}
    summary={"start":START,"end":END,"prior_run":46578089376,"candidate_events":len(result),
             "audit_counts":dict(counts),"reused_matched":sum(r.get("audit_reused",False) for r in result),
             "source_status":status,"non_session_date_counts":dict(non_sessions),
             "coverage_certified":False,"production_eligible":False,"first_known_at_verified":False,
             "audit_at":datetime.now(timezone.utc).isoformat()}
    (OUT/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    (OUT/"audited-candidates.json").write_text(json.dumps(result,ensure_ascii=False))
    (OUT/"TPEx_face.json").write_bytes(raw)
    print("REFINED SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
    print("UNRESOLVED",json.dumps([(r["symbol"],r["date"],r["source_type"],r["audit_status"]) for r in result if r["audit_status"]!="price_matched_candidate"],ensure_ascii=False),flush=True)
    print("No database writes. Missing and out-of-scope categories are not inferred as zero events.",flush=True)

if __name__=="__main__":
    main()
