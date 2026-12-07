"""Preview confirmed TPEx closing price index rows. No writes. Python 3.9+."""
import argparse
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
import json
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

BASE = "https://www.tpex.org.tw/www/zh-tw/afterTrading/"
PRICE_FIELDS = ("指數", "收市指數", "漲跌", "漲跌幅度(%)")
MONTH_FIELDS = ("日期", "櫃買指數", "漲/跌")
INDEX = "櫃買指數"
MAX_DATES = 6
HUNDREDTH = Decimal("0.01")


def iso_date(s):
    if not isinstance(s, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", s):
        raise ValueError("Expected YYYY-MM-DD")
    return date.fromisoformat(s)


def roc_date(s):
    if not isinstance(s, str) or not re.fullmatch(r"[0-9]{3}/[0-9]{2}/[0-9]{2}", s):
        raise ValueError("Expected TPEx ROC YYYY/MM/DD")
    y, m, d = map(int, s.split("/"))
    return date(y + 1911, m, d)


def decimal_field(value):
    text = str(value).strip()
    if not re.fullmatch(r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?", text):
        raise ValueError("Invalid TPEx numeric field")
    return Decimal(text.replace(",", ""))


def payload_tables(payload):
    if not isinstance(payload, dict) or str(payload.get("stat", "")).lower() != "ok":
        raise ValueError("TPEx report did not confirm availability")
    tables = payload.get("tables")
    if not isinstance(tables, list) or not all(isinstance(x, dict) for x in tables):
        raise ValueError("Missing or invalid TPEx tables")
    return tables


def field_rows(table, required):
    fields, rows = table.get("fields"), table.get("data")
    if not isinstance(fields, list) or not all(isinstance(k, str) for k in fields):
        raise ValueError("Missing TPEx fields")
    if len(set(fields)) != len(fields) or not set(required) <= set(fields):
        raise ValueError("Missing or ambiguous TPEx fields")
    if not isinstance(rows, list) or not all(isinstance(r, list) and len(r) == len(fields) for r in rows):
        raise ValueError("Inconsistent TPEx report row width")
    return [dict(zip(fields, r)) for r in rows]


def parse_month(payload, selected_day):
    month = iso_date(selected_day).replace(day=1)
    tables = [t for t in payload_tables(payload) if t.get("title") == "日成交量值指數"]
    if len(tables) != 1 or tables[0].get("date") != month.strftime("%Y%m%d") or payload.get("date") != month.strftime("%Y%m%d"):
        raise ValueError("Ambiguous or mismatched month report")
    out = {}
    for row in field_rows(tables[0], MONTH_FIELDS):
        d = roc_date(row["日期"])
        if d.replace(day=1) != month or d.isoformat() in out:
            raise ValueError("Duplicate or out-of-month TPEx session")
        out[d.isoformat()] = (decimal_field(row[INDEX]), decimal_field(row["漲/跌"]))
    return out


def parse_price(payload, selected_day):
    d = iso_date(selected_day)
    # Both price and total-return tables use the label 櫃買指數; their first field differs.
    tables = [t for t in payload_tables(payload)
              if isinstance(t.get("fields"), list) and t["fields"][:1] == [PRICE_FIELDS[0]]]
    if len(tables) != 1 or roc_date(tables[0].get("date")) != d:
        raise ValueError("Ambiguous or mismatched price index report")
    rows = [r for r in field_rows(tables[0], PRICE_FIELDS) if r[PRICE_FIELDS[0]] == INDEX]
    if len(rows) != 1:
        raise ValueError("Missing or duplicate TPEx price index")
    p = rows[0]
    return tuple(decimal_field(p[k]) for k in PRICE_FIELDS[1:])


def confirmed_price(month_rows, price_payload, selected_day):
    try:
        month_close, month_points = month_rows[selected_day]
    except KeyError as exc:
        raise ValueError("Requested date is not in the official month report") from exc
    close, points, official_pct = parse_price(price_payload, selected_day)
    if close <= 0 or close - points <= 0 or (close, points) != (month_close, month_points):
        raise ValueError("Official month and day disagree on index close or points")
    expected = (points * 100 / (close - points)).quantize(HUNDREDTH, rounding=ROUND_HALF_UP)
    if official_pct != expected:
        raise ValueError("Official percentage disagrees with rounded point-change calculation")
    return close, official_pct


def report_url(report, selected_day):
    if report not in {"tradingIndex", "indexSummary"}:
        raise ValueError("Unknown TPEx preview report")
    d = iso_date(selected_day)
    return BASE + report + "?" + urlencode({"date": d.strftime("%Y/%m/%d"), "response": "json"})


def fetch(url):
    with urlopen(Request(url, headers={"Accept": "application/json", "User-Agent": "TWStockControl/1.0"}), timeout=25) as r:
        return json.load(r, parse_float=Decimal)


def preview(dates, load=fetch, today=None):
    days = [iso_date(d) for d in dates]
    today = today or datetime.now(ZoneInfo("Asia/Taipei")).date()
    if not 1 <= len(days) <= MAX_DATES or len(set(days)) != len(days) or any(d > today for d in days):
        raise ValueError("Supply one to six unique non-future Taipei trading dates")
    months, rows = {}, []
    for d in sorted(set(days), reverse=True):
        key = d.replace(day=1)
        day = d.isoformat()
        if key not in months:
            months[key] = parse_month(load(report_url("tradingIndex", day)), day)
        src = report_url("indexSummary", day)
        close, pct = confirmed_price(months[key], load(src), day)
        rows.append({"instrument": INDEX, "trading_date": day, "session": "regular", "close": str(close),
                     "change_pct": str(pct), "volume": None, "source_url": src})
    return sorted(rows, key=lambda r: r["trading_date"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dates", nargs="+", metavar="YYYY-MM-DD")
    args = parser.parse_args()
    try:
        rows = preview(args.dates)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Preview blocked: {exc}\n")
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
