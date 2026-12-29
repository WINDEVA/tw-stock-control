"""P2 offline request-count and explicit sleep bounds; no live transport or DB."""
import unittest
from collections import Counter
from datetime import datetime
from urllib.parse import urlsplit, parse_qs
from unittest.mock import patch
from zoneinfo import ZoneInfo
import backfill_ohlc as backfill
import import_daily as daily
import import_margin as margin

TARGET="2026-12-01"
PRIOR="2026-11-30"
TZ=ZoneInfo("Asia/Taipei")
FIELDS=["日期","發行量加權股價指數"]

class CalendarBounds(unittest.TestCase):
    def measure(self, prior_exists, fail_twice=False, persistent=False):
        calls=Counter()
        def synthetic(url):
            month=parse_qs(urlsplit(url).query)["date"][0]
            calls[month]+=1
            if persistent or (fail_twice and calls[month]<=2):
                raise TimeoutError("fixture transport")
            dates=[[PRIOR,100]] if prior_exists and month=="20261101" else []
            return {"stat":"OK","fields":FIELDS,"data":dates}
        with patch.object(backfill,"get_once",side_effect=synthetic), patch.object(backfill.time,"sleep") as sleep, patch.object(daily,"upsert") as save:
            with self.assertRaises(TimeoutError if persistent else ValueError):
                daily.scheduled_target(datetime(2026,12,1,21,23,tzinfo=TZ),(21,23))
            save.assert_not_called()
        delays=[x.args[0] for x in sleep.call_args_list]
        print("CALENDAR_BOUND",dict(calls),"attempts",sum(calls.values()),"sleep_s",sum(delays),"writes",save.call_count,flush=True)
        return calls,delays

    def test_first_business_day_missing_prior_month_present(self):
        calls,delays=self.measure(prior_exists=True)
        self.assertEqual(calls,{"20261201":1,"20261101":1})
        self.assertEqual(delays,[3])

    def test_first_business_day_missing_prior_month_retries(self):
        calls,delays=self.measure(prior_exists=True,fail_twice=True)
        self.assertEqual(calls,{"20261201":3,"20261101":3})
        self.assertEqual(delays,[15,45,3,15,45])

    def test_all_months_empty_finite_bound(self):
        calls,delays=self.measure(prior_exists=False,fail_twice=True)
        self.assertEqual(len(calls),16)
        self.assertTrue(all(n==3 for n in calls.values()))
        self.assertEqual(sum(calls.values()),48)
        self.assertEqual(delays,[15,45,3]*16)

    def test_persistent_transport_stops_first_month(self):
        calls,delays=self.measure(prior_exists=False,persistent=True)
        self.assertEqual(calls,{"20261201":3})
        self.assertEqual(delays,[15,45])

    def test_target_present_single_current_month_fetch(self):
        with patch.object(backfill,"get_once",return_value={"stat":"OK","fields":FIELDS,"data":[[TARGET,100]]}) as get, patch.object(backfill.time,"sleep") as sleep:
            self.assertEqual(daily.scheduled_target(datetime(2026,12,1,21,23,tzinfo=TZ),(21,23)),TARGET)
            self.assertEqual(get.call_count,1)
            sleep.assert_not_called()
        print("CALENDAR_BOUND target present attempts",get.call_count,"sleep_s",0,flush=True)

class MarginComposedBounds(unittest.TestCase):
    def measure(self, tw_values, tp_values, success):
        effects={daily.TWSE:iter(tw_values),daily.TPEX:iter(tp_values)}
        calls=Counter()
        def read(url):
            calls[url]+=1
            value=next(effects[url])
            if isinstance(value,Exception): raise value
            return value
        with patch.dict("os.environ",{"GITHUB_EVENT_NAME":"schedule","TARGET_TRADING_DATE":TARGET,
                  "DRY_RUN":"0","SUPABASE_URL":"https://fixture.supabase.co","SUPABASE_WRITE_KEY":"fixture-fake","MARGIN_COUNT":"1"},clear=True), \
             patch.object(margin,"fetch",side_effect=read), patch.object(margin,"quotes",side_effect=lambda data,url,market:([{"symbol":market}],[],data)), \
             patch.object(margin,"calendar",return_value=[TARGET]) as dated_calendar, patch.object(margin,"get",return_value={}) as dated_get, \
             patch.object(margin,"parse",return_value=[{"symbol":"fixture"}]), patch.object(backfill.time,"sleep") as sleep, patch.object(margin,"upsert") as save:
            if success:
                margin.main()
                self.assertEqual([c.args[0] for c in save.call_args_list],["stocks","margin_short"])
                self.assertEqual(dated_calendar.call_count,1)
                self.assertEqual(dated_get.call_count,2)
            else:
                with self.assertRaises((TimeoutError,ValueError)): margin.main()
                save.assert_not_called()
                dated_calendar.assert_not_called()
                dated_get.assert_not_called()
        delays=[x.args[0] for x in sleep.call_args_list]
        print("MARGIN_BOUND TWSE",calls[daily.TWSE],"TPEx",calls[daily.TPEX],"sleep_s",sum(delays),"delays",delays,"writes",save.call_count,flush=True)
        return calls,delays

    def test_lagging_feed_3_plus_3_then_current(self):
        e=TimeoutError("fixture")
        calls,delays=self.measure([TARGET],[e,e,PRIOR,e,e,TARGET],True)
        self.assertEqual((calls[daily.TWSE],calls[daily.TPEX]),(1,6))
        self.assertEqual(delays,[15,45,15,15,45,3,3])

    def test_lagging_feed_3_plus_3_remains_wrong_date(self):
        e=TimeoutError("fixture")
        calls,delays=self.measure([TARGET],[e,e,PRIOR,e,e,PRIOR],False)
        self.assertEqual((calls[daily.TWSE],calls[daily.TPEX]),(1,6))
        self.assertEqual(delays,[15,45,15,15,45])

    def test_lagging_feed_3_plus_3_second_transport_fails(self):
        e=TimeoutError("fixture")
        calls,delays=self.measure([TARGET],[e,e,PRIOR,e,e,e],False)
        self.assertEqual((calls[daily.TWSE],calls[daily.TPEX]),(1,6))
        self.assertEqual(delays,[15,45,15,15,45])

    def test_stable_feed_retry_once_logical_load_only(self):
        e=TimeoutError("fixture")
        calls,delays=self.measure([e,e,TARGET],[e,e,PRIOR,e,e,PRIOR],False)
        self.assertEqual((calls[daily.TWSE],calls[daily.TPEX]),(3,6))
        self.assertEqual(delays,[15,45,15,45,15,15,45])

    def test_both_lagging_12_attempt_upper_bound(self):
        e=TimeoutError("fixture")
        calls,delays=self.measure([e,e,PRIOR,e,e,PRIOR],[e,e,PRIOR,e,e,TARGET],False)
        self.assertEqual((calls[daily.TWSE],calls[daily.TPEX]),(6,6))
        self.assertEqual(delays,[15,45,15,45,15,15,45,15,45])

if __name__=="__main__":
    unittest.main()
