"""Offline margin latest-quote retry tests; all reads and writes mocked."""
import unittest
import urllib.error
from unittest.mock import patch
import import_daily as daily
import import_margin as margin
import backfill_ohlc as backfill

class MarginLatestRetryTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        patch.dict("os.environ",{"GITHUB_EVENT_NAME":"schedule","TARGET_TRADING_DATE":"2026-12-24",
                  "DRY_RUN":"0","SUPABASE_URL":"https://fixture.supabase.co",
                  "SUPABASE_WRITE_KEY":"fixture-fake","MARGIN_COUNT":"1"},clear=True).start()
        self.sleep=patch.object(backfill.time,"sleep").start()
        self.save=patch.object(margin,"upsert").start()
        self.calendar=patch.object(margin,"calendar",return_value=["2026-12-24"]).start()
        self.dated=patch.object(margin,"get",return_value={}).start()
        patch.object(margin,"parse",return_value=[{"symbol":"fixture"}]).start()
        patch.object(margin,"quotes",side_effect=lambda data, url, market:([{"symbol":market}],[],data)).start()

    def run_margin(self, effects, error=None):
        values=iter(effects)
        def read(url):
            if url==daily.TWSE: return "2026-12-24"
            value=next(values)
            if isinstance(value,Exception): raise value
            return value
        with patch.object(margin,"fetch",side_effect=read) as get:
            if error:
                with self.assertRaises(error): margin.main()
            else: margin.main()
        return [x.args[0] for x in get.call_args_list].count(daily.TPEX)

    def test_timeout_then_success(self):
        self.assertEqual(self.run_margin([TimeoutError("fixture"),"2026-12-24"]),2)
        self.assertEqual([c.args[0] for c in self.save.call_args_list],["stocks","margin_short"])
        self.assertEqual(self.dated.call_count,2)
        self.assertEqual(self.sleep.call_args_list[0].args,(15,))

    def test_persistent_timeout_three_attempts_zero_write(self):
        self.assertEqual(self.run_margin([TimeoutError("fixture")]*3,TimeoutError),3)
        self.save.assert_not_called()
        self.dated.assert_not_called()

    def test_404_one_attempt_zero_write(self):
        self.assertEqual(self.run_margin([urllib.error.HTTPError(daily.TPEX,404,"fixture",None,None)],urllib.error.HTTPError),1)
        self.sleep.assert_not_called()
        self.save.assert_not_called()

    def test_522_525_then_success(self):
        errors=[urllib.error.HTTPError(daily.TPEX,s,"fixture",None,None) for s in (522,525)]
        self.assertEqual(self.run_margin(errors+["2026-12-24"]),3)
        self.assertEqual(self.save.call_count,2)
        self.assertEqual([x.args for x in self.sleep.call_args_list[:2]],[(15,),(45,)])

    def test_wrong_date_after_retry_zero_write(self):
        self.assertEqual(self.run_margin([TimeoutError("fixture"),"2026-12-23","2026-12-23"],ValueError),3)
        self.save.assert_not_called()
        self.dated.assert_not_called()

    def test_missing_freeze_target_zero_fetch_and_write(self):
        with patch.dict("os.environ",{"TARGET_TRADING_DATE":""}), patch.object(margin,"fetch") as get:
            with self.assertRaises(ValueError): margin.main()
            get.assert_not_called()
        self.save.assert_not_called()

    def test_dated_get_not_wrapped_again(self):
        self.dated.side_effect=TimeoutError("fixture exhausted existing dated retries")
        self.assertEqual(self.run_margin(["2026-12-24"],TimeoutError),1)
        self.assertEqual(self.dated.call_count,1)
        self.save.assert_not_called()

if __name__=="__main__": unittest.main()
