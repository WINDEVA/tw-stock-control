"""Isolated latest-session TPEx price-index hook for official-daily.yml."""
import json
import os
import re
from datetime import datetime, timedelta
from decimal import Decimal
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from import_daily import INDEX, fetch, index_rows, required_schedule_target
from preview_tpex_index import INDEX as TPEX_NAME, decimal_field, iso_date, preview, report_url

TPEX_DAILY = "https://www.tpex.org.tw/openapi/v1/tpex_daily_trading_index"
COLUMNS = ("instrument", "trading_date", "session", "close", "change_pct", "volume", "source_url")
MATCH = ("instrument", "trading_date", "session")


def newest_tpex_date(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Missing TPEx index listing")
    dates = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("Date"), str):
            raise ValueError("Unexpected TPEx index listing schema")
        d = row["Date"]
        if not re.fullmatch(r"[0-9]{7}", d):
            raise ValueError("Unexpected TPEx index listing calendar")
        day = iso_date(f"{1911 + int(d[:3]):04d}-{d[3:5]}-{d[5:]}")
        if day in dates:
            raise ValueError("Duplicate TPEx index listing date")
        close = decimal_field(row.get("TPExIndex", ""))
        points = decimal_field(row.get("Change", ""))
        if close <= 0 or close - points <= 0:
            raise ValueError("Invalid TPEx index listing values")
        dates[day] = close
    latest = max(dates)
    return latest, dates[latest]


def validated_latest(load=fetch, crosscheck=preview, today=None, *, cutoff=None, select=None):
    now = datetime.now(ZoneInfo("Asia/Taipei"))
    if today is not None and cutoff is None:
        cutoff = today  # Explicit historical fixture clock.
    today = today or now.date()
    cutoff = cutoff or (today if (now.hour, now.minute) >= (21, 23) else today - timedelta(days=1))
    if cutoff > today:
        raise ValueError("Future TPEx settlement cutoff")
    tw_raw = load(INDEX)
    tw = iso_date(index_rows(tw_raw)[0]["trading_date"])
    otc, headline = newest_tpex_date(load(TPEX_DAILY))
    if tw > today or otc > cutoff or cutoff - otc > timedelta(days=7):
        raise ValueError("Stale or future official index session")
    # Do not silently certify a preceding weekday when tonight's report is missing.
    # A delayed weekend run may use the latest independently dated TWSE session.
    if cutoff.weekday() < 5 and otc != cutoff:
        raise ValueError(f"Official index sessions differ from target: cutoff {cutoff}, TWSE {tw}, TPEx {otc}")
    if tw > otc:
        raise ValueError(f"Official index sessions differ: TWSE {tw}, TPEx {otc}")
    if tw != otc or otc != cutoff:
        # A stale OpenAPI headline can be bypassed only by exact matching evidence
        # from the separately dated TWSE monthly session report.
        if select is None:
            from backfill_ohlc import calendar as select
        sessions = select(cutoff.isoformat(), 1)
        if sessions != [otc.isoformat()]:
            raise ValueError(f"Dated TWSE index session does not verify TPEx target {otc}")
    rows = crosscheck([otc.isoformat()], today=today)
    if len(rows) != 1:
        raise ValueError("TPEx preview did not return a unique validated day")
    row = rows[0]
    if set(row) != set(COLUMNS) or (row["instrument"], row["session"], row["trading_date"]) != (TPEX_NAME, "regular", str(otc)):
        raise ValueError("TPEx preview scope mismatch")
    if Decimal(row["close"]) != headline or row["volume"] is not None:
        raise ValueError("TPEx OpenAPI close differs from dated evidence or volume is unverified")
    return row


def rest_json(request):
    try:
        with urlopen(request, timeout=20) as response:
            return json.load(response, parse_float=Decimal)
    except HTTPError as exc:
        raise RuntimeError(f"Supabase request failed (HTTP {exc.code})") from None


def insert_only(row, url, key, send=rest_json):
    if (set(row) != set(COLUMNS) or (row["instrument"], row["session"], row["volume"]) != (TPEX_NAME, "regular", None)
            or row["source_url"] != report_url("indexSummary", row["trading_date"])
            or decimal_field(row["close"]) <= 0 or abs(decimal_field(row["change_pct"])) > 100):
        raise ValueError("Invalid TPEx index write scope")
    rest = url.rstrip("/") + "/rest/v1/market_daily"
    headers = {"apikey": key, "Content-Type": "application/json", "Accept": "application/json"}
    if key.startswith("ey"):
        headers["Authorization"] = "Bearer " + key
    args = urlencode({"on_conflict": ",".join(MATCH), "select": ",".join(MATCH)})
    post = Request(rest + "?" + args, method="POST",
                   headers={**headers, "Prefer": "resolution=ignore-duplicates,return=representation"},
                   data=json.dumps([row], ensure_ascii=False, allow_nan=False).encode("utf-8"))
    receipt = send(post)
    key_values = [row[k] for k in MATCH]
    if not isinstance(receipt, list) or len(receipt) > 1 or (receipt and [receipt[0].get(k) for k in MATCH] != key_values):
        raise RuntimeError("Unexpected TPEx index write receipt")
    query = urlencode({"select": ",".join(COLUMNS),
                       **{k: "eq." + row[k] for k in MATCH}, "limit": "2"})
    got = send(Request(rest + "?" + query, headers=headers))
    if not isinstance(got, list) or len(got) != 1:
        raise RuntimeError("TPEx index readback did not return exactly one row")
    try:
        resident = got[0]
        for k in COLUMNS:
            equal = (Decimal(str(resident[k])) == Decimal(row[k]) if k in ("close", "change_pct")
                     else resident[k] == row[k])
            if not equal:
                raise RuntimeError("Existing TPEx index row differs; preserved without overwrite")
    except (KeyError, ArithmeticError, TypeError) as exc:
        raise RuntimeError("Invalid TPEx index readback") from exc
    return bool(receipt)


def run(env=os.environ, validate=validated_latest, save=insert_only):
    dry = env.get("DRY_RUN", "1")
    if dry not in ("0", "1"):
        raise ValueError("DRY_RUN must be 0 or 1")
    if dry == "0":
        url = env.get("SUPABASE_URL", "").rstrip("/")
        key = env.get("SUPABASE_WRITE_KEY", "")
        if not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co", url) or not key:
            raise ValueError("Missing backend connection configuration")
    target = required_schedule_target(env)
    row = validate()
    if target and row["trading_date"] != target:
        raise ValueError("TPEx index date differs from scheduled target; no writes performed")
    if dry == "1":
        return row, "validated only"
    return row, "inserted and verified" if save(row, url, key) else "already present and verified"


def main():
    try:
        row, status = run()
    except (ValueError, OSError, RuntimeError) as exc:
        raise SystemExit(f"TPEx index hook blocked: {exc}") from None
    print(f"TPEx closing index {row['trading_date']}: {row['close']} ({row['change_pct']}%); {status}")


if __name__ == "__main__":
    main()
