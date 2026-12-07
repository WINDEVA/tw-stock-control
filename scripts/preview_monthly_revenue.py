"""Read and validate official current monthly revenue; never writes any data."""
import argparse
import calendar
import hashlib
import json
import re
import urllib.request
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

SOURCES = {
    "TWSE": "https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
    "TPEx": "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O",
}
SNAPSHOT = "出表日期"
PERIOD = "資料年月"
SYMBOL = "公司代號"
REVENUE = "營業收入-當月營收"
PRIOR = "營業收入-去年當月營收"
YOY = "營業收入-去年同月增減(%)"
MISSING = {"", "-", "--", "---", "－", "不適用", "N/A"}
REQUIRED = {SNAPSHOT, PERIOD, SYMBOL, REVENUE, PRIOR, YOY}
MAX_BYTES = 8 * 1024 * 1024

def roc(text, is_month=False):
    s = "" if text is None else str(text).strip()
    if not re.fullmatch(r"[0-9]{5}" if is_month else r"[0-9]{7}", s):
        raise ValueError("invalid ROC report date")
    y, m = int(s[:3]) + 1911, int(s[3:5])
    return date(y, m, calendar.monthrange(y, m)[1] if is_month else int(s[5:]))

def decimal_value(value):
    if value is None:
        return None
    s = str(value).strip()
    if s in MISSING:
        return None
    if not re.fullmatch(r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?", s):
        raise ValueError("invalid numeric representation")
    try:
        n = Decimal(s.replace(",", ""))
    except InvalidOperation as e:
        raise ValueError("invalid decimal") from e
    if not n.is_finite():
        raise ValueError("non-finite decimal")
    return n

def parse(records, market, as_of):
    if not isinstance(records, list) or not records:
        raise ValueError("empty or invalid feed")
    dates = set()
    seen = set()
    rows = []
    for row in records:
        if not isinstance(row, dict) or not REQUIRED <= row.keys():
            raise ValueError("missing required fields")
        snapshot, period_end = roc(row[SNAPSHOT]), roc(row[PERIOD], True)
        dates.add((snapshot, period_end))
        if not period_end < snapshot <= as_of:
            raise ValueError("inconsistent or future dates")
        symbol = str(row[SYMBOL]).strip()
        if not re.fullmatch(r"(?:[1-9][0-9]{3}|91[0-9]{4})", symbol):
            raise ValueError("unsupported company code")
        key = (symbol, period_end)
        if key in seen:
            raise ValueError("duplicate company/month")
        seen.add(key)
        revenue, prior, stated_yoy = (decimal_value(row[k]) for k in (REVENUE, PRIOR, YOY))
        # Official numeric amounts are thousands of TWD. Preserve real zero and negative values.
        nt = None if revenue is None else revenue * 1000
        if nt is not None and nt != nt.to_integral_value():
            raise ValueError("revenue not representable as whole TWD")
        yoy = None
        if revenue is not None and prior is not None and prior > 0 and stated_yoy is not None:
            computed = (revenue / prior - 1) * 100
            if abs(computed - stated_yoy) > Decimal("0.01"):
                raise ValueError("reported YoY conflicts with amounts")
            yoy = str(stated_yoy)
        rows.append({
            "market": market, "symbol": symbol, "period_type": "monthly",
            "period_end": period_end.isoformat(), "revenue": int(nt) if nt is not None else None,
            "revenue_yoy": yoy, "report_snapshot_date": snapshot.isoformat(),
            "published_at": None, "source_url": SOURCES[market],
        })
    if len(dates) != 1:
        raise ValueError("mixed snapshot dates or periods")
    return sorted(rows, key=lambda x:x["symbol"])

class MarketSnapshotMismatch(ValueError):
    """Validated markets describe different report snapshots or months."""


def combine(series):
    if set(series) != SOURCES.keys() or not all(series.values()):
        raise ValueError("one market missing")
    all_rows = [r for market in sorted(series) for r in series[market]]
    if len({(r["period_end"], r["report_snapshot_date"]) for r in all_rows}) != 1:
        raise MarketSnapshotMismatch("market snapshots or periods differ")
    keys = {(r["symbol"], r["period_end"]) for r in all_rows}
    if len(keys) != len(all_rows):
        raise ValueError("market symbol overlap")
    return all_rows

def preview_output(markets, hashes, retrieved_at, symbols, diagnose_mismatch=False):
    """Use separate diagnostics only on cross-market period/snapshot mismatch."""
    base = {
        "read_only": True, "retrieved_at": retrieved_at, "source_sha256": hashes,
        "source_counts": {market: len(rows) for market, rows in markets.items()},
    }
    try:
        rows = combine(markets)
    except MarketSnapshotMismatch:
        if not diagnose_mismatch:
            raise
        per_market = {}
        for market, data in sorted(markets.items()):
            per_market[market] = {
                "period_end": data[0]["period_end"],
                "report_snapshot_date": data[0]["report_snapshot_date"],
                "unavailable_revenue": sum(r["revenue"] is None for r in data),
                "unavailable_yoy": sum(r["revenue_yoy"] is None for r in data),
                "rows": [r for r in data if r["symbol"] in symbols],
            }
        periods_match = len({m["period_end"] for m in per_market.values()}) == 1
        dates_match = len({m["report_snapshot_date"] for m in per_market.values()}) == 1
        return dict(base, alignment={
            "status": "unaligned", "reason": "snapshot_date_mismatch" if periods_match
            else "period_mismatch" if dates_match else "period_and_snapshot_date_mismatch",
            "combined": False,
        }, markets=per_market)
    return dict(base, alignment={"status": "aligned", "combined": True},
                unavailable_revenue=sum(r["revenue"] is None for r in rows),
                unavailable_yoy=sum(r["revenue_yoy"] is None for r in rows),
                rows=[r for r in rows if r["symbol"] in symbols])


def fetch(market):
    req = urllib.request.Request(SOURCES[market], headers={"Accept": "application/json", "User-Agent": "tw-stock-control-revenue-preview/1"})
    with urllib.request.urlopen(req, timeout=20) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("oversize official feed")
    return json.loads(raw), hashlib.sha256(raw).hexdigest()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sample", default="2330,3264", help="comma-separated output symbols; at most 10")
    p.add_argument("--diagnose-market-mismatch", action="store_true",
                   help="report each valid market separately when periods or snapshot dates differ")
    opts = p.parse_args()
    symbols = {s.strip() for s in opts.sample.split(",")}
    if not 1 <= len(symbols) <= 10 or not all(re.fullmatch(r"(?:[1-9][0-9]{3}|91[0-9]{4})", s) for s in symbols):
        p.error("sample must include 1 to 10 supported company codes")
    now = datetime.now(timezone.utc)
    as_of = now.astimezone(ZoneInfo("Asia/Taipei")).date()
    markets, hashes = {}, {}
    for market in SOURCES:
        data, hashes[market] = fetch(market)
        markets[market] = parse(data, market, as_of)
    output = preview_output(markets, hashes, now.isoformat(), symbols, opts.diagnose_market_mismatch)
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
