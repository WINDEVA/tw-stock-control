import unittest
from datetime import date
from preview_monthly_revenue import SNAPSHOT, PERIOD, SYMBOL, REVENUE, PRIOR, YOY, parse, combine

AS_OF = date(2026,12,7)

def row(symbol="2330", snapshot="1151117", period="11510", rev="1,857,240", prior="1,256,013", yoy="47.867896271774256"):
    return {SYMBOL:symbol, SNAPSHOT:snapshot, PERIOD:period, REVENUE:rev, PRIOR:prior, YOY:yoy}

class RevenuePreviewTest(unittest.TestCase):
    def test_factual_time_is_distinct_and_thousands_convert(self):
        [r] = parse([row()], "TWSE", AS_OF)
        self.assertEqual((r["period_end"],r["report_snapshot_date"],r["published_at"]), ("2026-10-31","2026-11-17",None))
        self.assertEqual((r["revenue"],r["revenue_yoy"]), (1857240000,"47.867896271774256"))

    def test_legitimate_negative_preserved_and_undefined_yoy_null(self):
        [r] = parse([row(rev="-73", prior="0", yoy="0")], "TPEx", AS_OF)
        self.assertEqual(r["revenue"], -73000)
        self.assertIsNone(r["revenue_yoy"])

    def test_missing_value_is_not_zero(self):
        [r] = parse([row(rev="--", yoy="")], "TWSE", AS_OF)
        self.assertIsNone(r["revenue"])
        self.assertIsNone(r["revenue_yoy"])

    def test_mixed_snapshot_and_period(self):
        with self.assertRaises(ValueError):
            parse([row(),row(symbol="2454",snapshot="1151118")], "TWSE", AS_OF)
        with self.assertRaises(ValueError):
            parse([row(),row(symbol="2454",period="11509")], "TWSE", AS_OF)

    def test_future_and_unclosed_month(self):
        for r in (row(snapshot="1151208"),row(snapshot="1151206",period="11512")):
            with self.assertRaises(ValueError):
                parse([r], "TWSE", AS_OF)

    def test_duplicate_sample_and_conflicting_yoy(self):
        with self.assertRaises(ValueError):
            parse([row(), row()], "TWSE", AS_OF)
        with self.assertRaises(ValueError):
            parse([row(yoy="0")], "TWSE", AS_OF)

    def test_exchange_preserves_tdr_identity(self):
        [actual] = parse([row(symbol="912000")], "TWSE", AS_OF)
        self.assertEqual(actual['symbol'], '912000')

    def test_cross_market_consistency(self):
        a = parse([row()], "TWSE", AS_OF)
        b = parse([row(symbol="3264")], "TPEx", AS_OF)
        self.assertEqual(len(combine({"TWSE": a, "TPEx": b})),2)
        with self.assertRaises(ValueError):
            combine({"TWSE":a,"TPEx":parse([row(symbol="3264",snapshot="1151118")],"TPEx",AS_OF)})
        with self.assertRaises(ValueError):
            combine({"TWSE":a,"TPEx":parse([row()],"TPEx",AS_OF)})

if __name__ == "__main__":
    unittest.main()
