"""Offline regression tests; all transport, delays and writes are mocked."""
import io
import json
import unittest
import urllib.error
from unittest.mock import patch

import backfill_ohlc
import diagnose_v11
import import_daily as daily


class OfficialRetryTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        patch.dict("os.environ", {
            "SUPABASE_URL": "https://fixture.supabase.co",
            "SUPABASE_WRITE_KEY": "fixture-not-a-real-key",
            "DRY_RUN": "0",
        }).start()
        self.sleep = patch.object(backfill_ohlc.time, "sleep").start()
        self.put = patch.object(daily, "upsert").start()
        patch.object(daily, "import_institutional").start()
        patch.object(daily, "check_reference_levels").start()
        patch.object(daily, "reference_levels", return_value=[]).start()
        self.quotes = patch.object(daily, "quotes", side_effect=lambda raw, url, market:
            ([{"symbol": market}], [], raw[0]["fixture_date"])).start()
        patch.object(daily, "index_rows", side_effect=lambda raw:
            [{"trading_date": raw[0]["fixture_date"]}]).start()

    def run_main(self, tpex_effects, error=None):
        urls = []
        effects = iter(tpex_effects)

        def response(request, timeout):
            url = request.full_url
            urls.append(url)
            value = next(effects) if url == daily.TPEX else "2026-12-16"
            if isinstance(value, int):
                raise urllib.error.HTTPError(url, value, "fixture", {}, None)
            return io.BytesIO(json.dumps([{"fixture_date": value}]).encode())

        with patch.object(daily.urllib.request, "urlopen", side_effect=response), patch("sys.stdout", new=io.StringIO()):
            if error is None:
                daily.main()
            else:
                with self.assertRaises(error) as caught:
                    daily.main()
                self.failure = caught.exception
        return urls.count(daily.TPEX)

    def test_522_and_525_retry_then_validated_write_once_per_table(self):
        self.assertEqual(self.run_main([522, 525, "2026-12-16"]), 3)
        self.assertEqual([args.args[0] for args in self.put.call_args_list],
                         ["stocks", "stock_daily", "market_daily", "price_levels"])
        self.assertEqual(self.sleep.call_count, 2)

    def test_persistent_525_stops_after_three_attempts_and_writes_nothing(self):
        self.assertEqual(self.run_main([525, 525, 525], urllib.error.HTTPError), 3)
        self.assertEqual(self.failure.code, 525)
        self.put.assert_not_called()

    def test_404_is_not_retried(self):
        self.assertEqual(self.run_main([404], urllib.error.HTTPError), 1)
        self.sleep.assert_not_called()
        self.put.assert_not_called()

    def test_wrong_source_date_after_retry_writes_nothing(self):
        self.assertEqual(self.run_main([525, "2026-12-15", "2026-12-15"], SystemExit), 3)
        self.assertIn("Source dates differ", str(self.failure))
        self.put.assert_not_called()

    def test_lagging_tpex_quotes_recover_without_rewriting_other_sources(self):
        self.assertEqual(self.run_main(["2026-12-15", "2026-12-16"]), 2)
        self.assertEqual(self.quotes.call_count, 3)
        self.assertEqual(self.put.call_count, 4)

    def test_existing_diagnostic_retry_branch_retries_525(self):
        with patch("sys.stdout", new=io.StringIO()), patch(
            "builtins.print"
        ), patch.object(diagnose_v11.time, "sleep") as sleep:
            from unittest.mock import Mock
            op = Mock(side_effect=[urllib.error.HTTPError(daily.TPEX, 525, "fixture", {}, None), "ok"])
            self.assertEqual(diagnose_v11.retry(op, "fixture"), "ok")
            self.assertEqual(op.call_count, 2)
            sleep.assert_called_once()


if __name__ == "__main__":
    unittest.main()
