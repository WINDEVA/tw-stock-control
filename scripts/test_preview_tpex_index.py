import copy
from datetime import date
from decimal import Decimal
import unittest

from preview_tpex_index import confirmed_price, parse_month, parse_price, preview


def monthly():
    return {"stat": "ok", "date": "20261201", "tables": [{
        "title": "日成交量值指數", "date": "20261201", "fields": ["日期", "成交張數", "櫃買指數", "漲/跌"],
        "data": [["115/12/03", "845,214", "324.92", "14.00"], ["115/12/04", "883,039", "317.90", "-7.02"]],
    }]}


def daily():
    fields = ["指數", "收市指數", "漲跌", "漲跌幅度(%)", "大盤資訊連結"]
    return {"stat": "ok", "tables": [
        {"date": "115/12/04", "fields": fields, "data": [["櫃買指數", "317.90", "-7.02", "-2.16", ""]]},
        {"date": "115/12/04", "fields": ["報酬指數", *fields[1:]], "data": [["櫃買指數", "591.43", "-13.03", "-2.16", ""]]},
    ]}


class TestPreview(unittest.TestCase):
    def test_uses_price_not_total_return(self):
        rows = parse_month(monthly(), "2026-12-04")
        self.assertEqual(confirmed_price(rows, daily(), "2026-12-04"), (Decimal("317.90"), Decimal("-2.16")))

    def test_rounds_half_away_from_zero(self):
        day = daily()
        day["tables"][0]["data"][0][1:4] = ["999.95", "-0.05", "-0.01"]
        self.assertEqual(confirmed_price({"2026-12-04": (Decimal("999.95"), Decimal("-.05"))},
                                         day, "2026-12-04")[1], Decimal("-.01"))

    def test_fails_if_amounts_or_published_percentage_inconsistent(self):
        for col, value in [(1, "317.91"), (2, "-7.03"), (3, "-2.17")]:
            with self.subTest(col=col):
                day = daily()
                day["tables"][0]["data"][0][col] = value
                with self.assertRaises(ValueError):
                    confirmed_price(parse_month(monthly(), "2026-12-04"), day, "2026-12-04")

    def test_missing_ambiguity_and_inconsistent_date_are_blocked(self):
        for case in ("wrong date", "duplicate table", "duplicate row", "total return only", "duplicate field", "bad status"):
            day = daily()
            if case == "wrong date":
                day["tables"][0]["date"] = "115/12/03"
            elif case == "duplicate table":
                day["tables"].append(copy.deepcopy(day["tables"][0]))
            elif case == "duplicate row":
                day["tables"][0]["data"] *= 2
            elif case == "total return only":
                del day["tables"][0]
            elif case == "duplicate field":
                day["tables"][0]["fields"][4] = day["tables"][0]["fields"][0]
            else:
                day["stat"] = "no data"
            with self.subTest(case=case), self.assertRaises(ValueError):
                parse_price(day, "2026-12-04")

    def test_month_rejects_stale_month_or_duplicate_date(self):
        for case in ("duplicate", "stale"):
            data = monthly()
            if case == "duplicate":
                data["tables"][0]["data"] *= 2
            else:
                data["date"] = "20261101"
            with self.subTest(case=case), self.assertRaises(ValueError):
                parse_month(data, "2026-12-04")

    def test_preview_missing_dates_and_future_fail(self):
        for dates in ([], ["2026-12-04", "2026-12-04"], ["2026-12-08"], ["2026/12/04"]):
            with self.subTest(dates=dates), self.assertRaises(ValueError):
                preview(dates, lambda _: self.fail("invalid request must not fetch"), date(2026, 12, 7))
        with self.assertRaises(ValueError):
            preview(["2026-12-02"], lambda u: monthly() if "tradingIndex" in u else daily(), date(2026, 12, 7))

    def test_preview_matches_expected_data_and_never_infers_volume(self):
        hits = []
        def load(url):
            hits.append(url)
            if "tradingIndex" in url:
                return monthly()
            data = daily()
            if "12%2F03" in url:
                t = data["tables"][0]
                t["date"] = "115/12/03"
                t["data"][0][1:4] = ["324.92", "14.00", "4.50"]
            return data
        rows = preview(["2026-12-04", "2026-12-03"], load, date(2026, 12, 7))
        self.assertEqual(len(hits), 3)
        self.assertEqual([(r["trading_date"], r["close"], r["volume"]) for r in rows],
                         [("2026-12-03", "324.92", None), ("2026-12-04", "317.90", None)])
        self.assertIn("date=2026%2F12%2F04", rows[1]["source_url"])


if __name__ == "__main__":
    unittest.main()
