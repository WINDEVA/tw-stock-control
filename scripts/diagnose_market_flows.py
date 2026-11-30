"""Read-only validation of official market-wide institutional monetary flows."""
import time,json
from import_daily import TWSE,TPEX,fetch,quotes,number
from backfill_ohlc import calendar,endpoint,report_dates
from diagnose_v11 import request,retry,tables

TW_FIELDS=["單位名稱","買進金額","賣出金額","買賣差額"]
OT_FIELDS=["單位名稱","買進金額(元)","賣出金額(元)","買賣超(元)"]
TW_NAMES=["自營商(自行買賣)","自營商(避險)","投信","外資及陸資(不含外資自營商)","外資自營商","合計"]
OT_NAMES=["外資及陸資合計","外資及陸資(不含自營商)","外資自營商","投信","自營商合計","自營商(自行買賣)","自營商(避險)","三大法人合計*"]

# Exact reviewed official report snapshot (run 46341510515).
# Published net amounts add up exactly; three buy-minus-sell residuals are +1 TWD.
# Cause not confirmed. No value is changed; any changed row or date remains subject
# to the original strict accounting check.
REVIEWED_MONETARY_ROWS=dict(zip(OT_NAMES,[
    (68831751870,65807633799,3024118071),
    (68831751870,65807633799,3024118071),
    (0,0,0),
    (3451688568,4341540723,-889852155),
    (7969830583,7589194500,380636082),
    (2295681700,1652710124,642971576),
    (5674148883,5936484376,-262335494),
    (80253271021,77738369022,2514901998),
]))
def reviewed_monetary(dt,market,prod,rows):
    return (dt,market,prod)==("2026-11-13","TPEx","0") and rows==REVIEWED_MONETARY_ROWS

def sumrows(*rows):
    return tuple(sum(x[i] for x in rows) for i in range(3))

def parse(obj,dt,market,prod=None):
    if not isinstance(obj,dict) or str(obj.get("stat","")).lower()!="ok": raise ValueError("Official monetary report unavailable")
    fields=TW_FIELDS if market=="TWSE" else OT_FIELDS
    candidates=[t for t in tables(obj) if t.get("fields")==fields]
    if len(candidates)!=1: raise ValueError("Unrecognized monetary report schema")
    t=candidates[0]
    actual=report_dates(obj,t)
    if actual!={dt}: raise ValueError("Requested "+dt+" but received "+str(sorted(actual)))
    if market=="TWSE":
        if "單位：元" not in str(t.get("hints","")): raise ValueError("TWSE unit not verified")
    else:
        if str(t.get("prod"))!=str(prod): raise ValueError("TPEx product scope mismatch")
        scope="上櫃股票" if prod=="1" else "上櫃有價證券"
        if scope not in str(t.get("subtitle","")): raise ValueError("TPEx subtitle scope mismatch")
    rows={}
    for r in t["data"]:
        if len(r)!=4: raise ValueError("Malformed monetary row")
        name=str(r[0]).strip()
        v=tuple(number(x,True) for x in r[1:])
        if name in rows or None in v or min(v[:2])<0: raise ValueError("Invalid monetary row "+name)
        rows[name]=v
    names=TW_NAMES if market=="TWSE" else OT_NAMES
    if set(rows)!=set(names): raise ValueError("Unexpected category names "+str(list(rows)))
    bad={name:v[0]-v[1]-v[2] for name,v in rows.items() if v[0]-v[1]!=v[2]}
    if bad:
        if not reviewed_monetary(dt,market,prod,rows): raise ValueError("Unreviewed monetary residuals "+str(bad))
        print("REVIEWED MONETARY RESIDUAL",dt,market,prod,bad,"Published net values preserved; cause unconfirmed.",flush=True)
    if market=="TWSE":
        f,t,d,total=rows[names[3]],rows[names[2]],sumrows(rows[names[0]],rows[names[1]]),rows[names[5]]
    else:
        f,t,d,total=rows[names[1]],rows[names[3]],rows[names[4]],rows[names[7]]
        if sumrows(f,rows[names[2]])!=rows[names[0]] or sumrows(rows[names[5]],rows[names[6]])!=d:
            raise ValueError("TPEx subgroup sum mismatch")
    if sumrows(f,t,d)!=total: raise ValueError("Institutional aggregate mismatch")
    return {"foreign_net":f[2],"trust_net":t[2],"dealer_net":d[2],"total_net":total[2]}

def main():
    _,_,dt=quotes(retry(lambda:fetch(TWSE),"TWSE quotes"),TWSE,"TWSE")
    _,_,od=quotes(retry(lambda:fetch(TPEX),"TPEx quotes"),TPEX,"TPEx")
    if dt!=od: raise ValueError("Market dates differ")
    anchor="2026-11-27"
    if anchor>dt: raise ValueError("Historical anchor not yet available")
    days=calendar(anchor,20)
    if len(days)!=20 or days[0]!=anchor: raise ValueError("Calendar mismatch")
    # Probe known failed day first, then finish all other dates without writes.
    days=["2026-11-13"]+[d for d in days if d!="2026-11-13"]
    failed=[]; validated=0
    for d in days:
        ds=d.replace("-","")
        tasks=[("TWSE",None,endpoint("https://www.twse.com.tw/rwd/zh/fund/BFI82U",date=ds,dayDate=ds,type="day",response="json")),
               ("TPEx","1",endpoint("https://www.tpex.org.tw/www/zh-tw/insti/summary",type="Daily",prod="1",date=d.replace("-","/"),response="json")),
               ("TPEx","0",endpoint("https://www.tpex.org.tw/www/zh-tw/insti/summary",type="Daily",prod="0",date=d.replace("-","/"),response="json"))]
        for market,prod,src in tasks:
            try:
                obj=request(src)
                result=parse(obj,d,market,prod)
                validated+=1
                print("MONETARY VALIDATED",d,market,"prod",prod,json.dumps(result,ensure_ascii=False),"unit TWD",src,flush=True)
            except Exception as e:
                failed.append((d,market,prod))
                print("NEEDS REVIEW",d,market,prod,type(e).__name__,str(e)[:240],flush=True)
                if "obj" in locals() and isinstance(obj,dict):
                    for t in tables(obj):
                        print("Report metadata",json.dumps({k:v for k,v in t.items() if k!="data"},ensure_ascii=False)[:10000],flush=True)
                        raw=t.get("data",[])
                        if len(raw)<=30:
                            print("OFFICIAL RAW MONETARY ROWS",d,market,prod,json.dumps(raw,ensure_ascii=False),flush=True)
                            for row in raw:
                                if len(row)!=4: continue
                                vals=[number(x,True) for x in row[1:]]
                                if None not in vals:
                                    print("ROW RESIDUAL",str(row[0]).strip(),"buy-minus-sell-minus-net",vals[0]-vals[1]-vals[2],flush=True)
            finally:
                obj=None
            time.sleep(3)
    print("Read-only validation complete; validated",validated,"of",len(days)*3,"unresolved",failed,"No database writes",flush=True)
    if failed: raise SystemExit(1)

def selftest():
    snapshot=REVIEWED_MONETARY_ROWS.copy()
    assert reviewed_monetary("2026-11-13","TPEx","0",snapshot)
    assert not reviewed_monetary("2026-11-12","TPEx","0",snapshot)
    assert not reviewed_monetary("2026-11-13","TPEx","1",snapshot)
    for name in snapshot:
        changed=snapshot.copy()
        a,b,c=changed[name]
        changed[name]=(a+1,b,c)
        assert not reviewed_monetary("2026-11-13","TPEx","0",changed)
    obj={"stat":"ok","date":"2026/11/13","tables":[{"date":"115/11/13","prod":"0","subtitle":"上櫃有價證券","fields":OT_FIELDS,"data":[[k,*v] for k,v in snapshot.items()]}]}
    assert parse(obj,"2026-11-13","TPEx","0")["total_net"]==2514901998
    obj["tables"][0]["data"][0][1]+=1
    try: parse(obj,"2026-11-13","TPEx","0")
    except ValueError: pass
    else: raise AssertionError("Changed report was accepted")
    print("Exact monetary exception selftest passed.",flush=True)
if __name__=="__main__":
    selftest()
    main()
