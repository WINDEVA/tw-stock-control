import unittest
from datetime import date
from preview_monthly_revenue import SNAPSHOT, PERIOD, SYMBOL, REVENUE, PRIOR, YOY, parse, combine, preview_output, MarketSnapshotMismatch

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

    def test_diagnostic_preserves_two_snapshots_without_a_combined_output(self):
        samples = {"2330", "3264"}
        markets = {
            "TWSE": parse([row()], "TWSE", AS_OF),
            "TPEx": parse([row(symbol="3264", snapshot="1151118")], "TPEx", AS_OF),
        }
        with self.assertRaises(MarketSnapshotMismatch):
            preview_output(markets, {}, "observed", samples)
        result = preview_output(markets, {}, "observed", samples, True)
        self.assertEqual(result["alignment"], {
            "status": "unaligned", "combined": False, "reason": "snapshot_date_mismatch",
        })
        self.assertNotIn("rows", result)
        self.assertNotIn("unavailable_revenue", result)
        self.assertEqual(result["markets"]["TWSE"]["report_snapshot_date"], "2026-11-17")
        self.assertEqual(result["markets"]["TPEx"]["report_snapshot_date"], "2026-11-18")
        self.assertIsNone(result["markets"]["TPEx"]["rows"][0]["published_at"])

    def test_diagnostic_keeps_different_months_separate_even_when_snapshot_matches(self):
        result = preview_output({
            "TWSE": parse([row()], "TWSE", AS_OF),
            "TPEx": parse([row(symbol="3264", period="11509")], "TPEx", AS_OF),
        }, {}, "observed", {"2330", "3264"}, True)
        self.assertEqual(result["alignment"], {
            "status": "unaligned", "combined": False, "reason": "period_mismatch",
        })
        self.assertEqual(result["markets"]["TWSE"]["period_end"], "2026-10-31")
        self.assertEqual(result["markets"]["TPEx"]["period_end"], "2026-09-30")
        self.assertNotIn("rows", result)

    def test_aligned_diagnostic_compatible_and_market_overlap_still_fails(self):
        m = {"TWSE": parse([row()], "TWSE", AS_OF),
             "TPEx": parse([row(symbol="3264")], "TPEx", AS_OF)}
        r = preview_output(m, {}, "observed", {"2330", "3264"}, True)
        self.assertEqual(r["alignment"], {"status":"aligned", "combined":True})
        self.assertEqual(len(r["rows"]), 2)
        m["TPEx"] = parse([row()], "TPEx", AS_OF)
        with self.assertRaisesRegex(ValueError, "market symbol overlap"):
            preview_output(m, {}, "observed", {"2330"}, True)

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
