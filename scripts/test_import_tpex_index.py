import json
from datetime import date
from unittest import TestCase, main
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from import_tpex_index import INDEX, TPEX_DAILY, insert_only, run, validated_latest

DAY = date(2026, 12, 4)
SOURCE = "https://www.tpex.org.tw/www/zh-tw/afterTrading/indexSummary?date=2026%2F12%2F04&response=json"
ROW = {"instrument": "櫃買指數", "trading_date": str(DAY), "session": "regular",
       "close": "317.90", "change_pct": "-2.16", "volume": None, "source_url": SOURCE}


def source(u, tpex_date="1151204", close="317.90"):
    if u == INDEX:
        return [{"Date": "1151204", "TAIEX": "40286.32", "Change": "-1062.17"}]
    if u == TPEX_DAILY:
        return [{"Date": tpex_date, "TPExIndex": close, "Change": "-7.02"}]
    raise AssertionError("unexpected URL")


class DailyHookTest(TestCase):
    def cross(self, dates, *, today):
        self.assertEqual(dates, [str(DAY)])
        self.assertEqual(today, DAY)
        return [ROW]

    def test_daily_sources_align(self):
        with patch("import_daily.TODAY", DAY):
            self.assertEqual(validated_latest(source, self.cross, DAY), ROW)

    def test_market_date_mismatch_does_not_load_preview(self):
        with patch("import_daily.TODAY", DAY), self.assertRaisesRegex(ValueError, "sessions differ"):
            validated_latest(lambda u: source(u, "1151203"), lambda *_, **kw: self.fail("should not crosscheck"), DAY)

    def test_stale_calendar_do_not_process(self):
        with patch("import_daily.TODAY", DAY), self.assertRaisesRegex(ValueError, "Stale"):
            validated_latest(source, lambda *_, **kw: self.fail("should not crosscheck"), date(2026, 12, 12))

    def test_wrong_preview_instrument_or_price_fails_closed(self):
        for bad in (dict(ROW, close="317.91"), dict(ROW, instrument="櫃買報酬指數"), dict(ROW, volume=0)):
            with self.subTest(bad=bad), patch("import_daily.TODAY", DAY), self.assertRaises(ValueError):
                validated_latest(source, lambda *_, **kw: [bad], DAY)

    def test_dry_default_never_needs_key_or_talks_to_database(self):
        self.assertEqual(run({}, lambda: ROW, lambda *args: self.fail("must not write")),
                         (ROW, "validated only"))
        with self.assertRaises(ValueError):
            run({"DRY_RUN": "typo"}, lambda: self.fail("invalid mode must not fetch"))
        with self.assertRaises(ValueError):
            run({"DRY_RUN": "0"}, lambda: self.fail("need credentials before fetch"))

    def test_stale_twse_headline_can_use_exact_dated_twse_session(self):
        def delayed(url):
            if url == INDEX:
                return [{"Date": "1151203", "TAIEX": "40286.32", "Change": "-1062.17"}]
            return source(url)
        def dated(anchor, size):
            self.assertEqual((anchor, size), (str(DAY), 1))
            return [str(DAY)]
        with patch("import_daily.TODAY", DAY):
            self.assertEqual(validated_latest(delayed, self.cross, DAY, select=dated), ROW)
            with self.assertRaisesRegex(ValueError, "Dated TWSE"):
                validated_latest(delayed, lambda *a, **kw: self.fail("must not preview"),
                                 DAY, select=lambda *a: ["2026-12-03"])

    def test_both_stale_sources_do_not_count_as_current_weekday(self):
        with patch("import_daily.TODAY", DAY), self.assertRaisesRegex(ValueError, "cutoff"):
            validated_latest(source, lambda *a, **kw: self.fail("must not preview"), date(2026, 12, 7))

    def test_early_target_rejects_tpex_beyond_cutoff(self):
        with patch("import_daily.TODAY", DAY), self.assertRaisesRegex(ValueError, "future"):
            validated_latest(source, lambda *a, **kw: self.fail("must not preview"),
                             DAY, cutoff=date(2026, 12, 3))

    def test_insert_only_exact_and_replay_same_values(self):
        for is_new in (False, True):
            calls = []
            def send(req):
                calls.append(req.get_method())
                params = parse_qs(urlsplit(req.full_url).query)
                self.assertEqual(urlsplit(req.full_url).path, "/rest/v1/market_daily")
                if req.get_method() == "POST":
                    self.assertEqual(params["on_conflict"], ["instrument,trading_date,session"])
                    self.assertEqual(req.headers["Prefer"], "resolution=ignore-duplicates,return=representation")
                    self.assertEqual(json.loads(req.data), [ROW])
                    return [{k: ROW[k] for k in ("instrument", "trading_date", "session")}] if is_new else []
                self.assertEqual(params["instrument"], ["eq.櫃買指數"])
                self.assertEqual(params["trading_date"], ["eq.2026-12-04"])
                self.assertEqual(params["session"], ["eq.regular"])
                return [dict(ROW, close=317.9, change_pct=-2.16)]
            self.assertEqual(insert_only(ROW, "https://fixture.supabase.co", "fixture", send), is_new)
            self.assertEqual(calls, ["POST", "GET"])

    def test_insert_rejects_wrong_scope_without_database_contact(self):
        for row in (dict(ROW, session="institutional"), dict(ROW, volume=0),
                    dict(ROW, source_url="https://example.invalid/"), dict(ROW, foreign_net="0")):
            with self.subTest(row=row), self.assertRaises(ValueError):
                insert_only(row, "https://fixture.supabase.co", "fixture",
                            lambda *_: self.fail("scope must be validated before connecting"))

    def test_existing_conflict_reports_and_never_retries_write(self):
        methods = []
        def send(req):
            methods.append(req.get_method())
            return [] if req.get_method() == "POST" else [dict(ROW, close="317.91")]
        with self.assertRaisesRegex(RuntimeError, "preserved without overwrite"):
            insert_only(ROW, "https://fixture.supabase.co", "fixture", send)
        self.assertEqual(methods, ["POST", "GET"])


if __name__ == "__main__":
    main()
