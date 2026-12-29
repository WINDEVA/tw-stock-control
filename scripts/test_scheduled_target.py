"""Offline fixtures for the scheduled target gate (no real transport or writes)."""
import unittest
from pathlib import Path
import yaml
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import Mock, patch
import import_daily as daily
import import_margin as margin
import import_market_flows as flows
import import_sbl_short as sbl
import import_tpex_index as hook

class ScheduledTargetTest(unittest.TestCase):
    def setUp(self):
        self.env={"GITHUB_EVENT_NAME":"schedule","TARGET_TRADING_DATE":"2026-12-24","DRY_RUN":"0","SUPABASE_URL":"https://fixture.supabase.co","SUPABASE_WRITE_KEY":"fake","MARGIN_COUNT":"1","MARKET_FLOW_COUNT":"1","SBL_COUNT":"1"}
        self.addCleanup(patch.stopall)
        patch.dict("os.environ",self.env,clear=True).start()
        patch("time.sleep").start()
    @patch("backfill_ohlc.current_month_sessions", side_effect=lambda day: [day])
    def test_nominal_slots(self, calendar):
        tz=ZoneInfo("Asia/Taipei")
        self.assertEqual(daily.scheduled_target(datetime(2026,12,24,21,23,tzinfo=tz),(21,23)),"2026-12-24")
        self.assertEqual(daily.scheduled_target(datetime(2026,12,25,3,33,tzinfo=tz),(21,23)),"2026-12-24")
        self.assertEqual(daily.scheduled_target(datetime(2026,12,25,4,34,tzinfo=tz),(23,5)),"2026-12-24")
        
        with self.assertRaises(ValueError): daily.scheduled_target(datetime(2026,12,26,21,23,tzinfo=tz),(21,23))
        with self.assertRaises(ValueError): daily.scheduled_target(datetime(2026,12,25,12,0,tzinfo=tz),(21,23))
    def test_holiday_or_unpublished_session_blocked_before_target_export(self):
        tz=ZoneInfo("Asia/Taipei")
        # Synthetic official selector: a preceding completed day is not today's target.
        with patch("backfill_ohlc.current_month_sessions", return_value=["2026-12-24"]) as select:
            for now, cutoff in ((datetime(2026,12,25,21,23,tzinfo=tz),(21,23)),
                                (datetime(2026,12,26,3,33,tzinfo=tz),(21,23)),
                                (datetime(2026,12,26,4,34,tzinfo=tz),(23,5))):
                with self.assertRaisesRegex(ValueError, "not verified by dated official index calendar"):
                    daily.scheduled_target(now,cutoff)
            self.assertEqual(select.call_count,3)
            self.assertTrue(all(call.args==("2026-12-25",) for call in select.call_args_list))

    def test_calendar_transport_failure_does_not_fallback(self):
        tz=ZoneInfo("Asia/Taipei")
        with patch("backfill_ohlc.current_month_sessions",side_effect=TimeoutError("fixture")):
            with self.assertRaises(TimeoutError):
                daily.scheduled_target(datetime(2026,12,24,21,23,tzinfo=tz),(21,23))

    def test_all_stale_four_actual_main_paths_zero_write(self):
        with patch.dict("os.environ",{"TARGET_TRADING_DATE":"2026-12-25"}):
            for mod in (daily,margin,flows,sbl):
                with self.subTest(module=mod.__name__), patch.object(mod,"fetch",return_value=[{}]), patch.object(mod,"quotes",return_value=([],[],"2026-12-24")), patch.object(daily,"index_rows",return_value=[{"trading_date":"2026-12-24"}]), patch.object(mod,"upsert") as put:
                    with self.assertRaises((ValueError,SystemExit)): mod.main()
                    put.assert_not_called()
    def test_missing_target_fails_before_load(self):
        load=Mock()
        with patch.dict("os.environ",{"TARGET_TRADING_DATE":""}):
            with self.assertRaisesRegex(ValueError,"missing or invalid"):
                daily.synchronize_source_dates({"TWSE":(load,lambda x:x)},SystemExit)
        load.assert_not_called()
    def test_equal_wrong_future_invalid(self):
        with self.assertRaisesRegex(ValueError,"exceeds scheduled target"):
            daily.synchronize_source_dates({"TWSE":(lambda:"2026-12-25",lambda x:x)},ValueError)
    def test_daily_calendar_rejects_target_absent(self):
        with patch.object(daily,"fetch",return_value=[{}]), patch.object(daily,"quotes",return_value=([],[],"2026-12-24")), patch.object(daily,"index_rows",return_value=[{"trading_date":"2026-12-24"}]), patch("backfill_ohlc.calendar",return_value=["2026-12-23"]), patch.object(daily,"upsert") as put:
            with self.assertRaisesRegex(SystemExit,"dated official index calendar"): daily.main()
            put.assert_not_called()
    def test_target_aligned_preflight_allows_daily_write(self):
        with patch.object(daily,"fetch",return_value=[{}]), patch.object(daily,"quotes",side_effect=lambda raw,url,market:([{"symbol":market}],[],"2026-12-24")), patch.object(daily,"index_rows",return_value=[{"trading_date":"2026-12-24"}]), patch("backfill_ohlc.calendar",return_value=["2026-12-24"]), patch.object(daily,"upsert") as put, patch.object(daily,"import_institutional"), patch.object(daily,"reference_levels",return_value=[]), patch.object(daily,"check_reference_levels"):
            daily.main()
            self.assertEqual(put.call_count,4)
    def test_workflow_freeze_and_recovery_independence(self):
        root=Path(__file__).resolve().parents[1]
        for file in ("official-daily.yml","daily-sbl-short.yml"):
            wf=yaml.load((root/".github/workflows"/file).read_text(),Loader=yaml.BaseLoader)
            steps=wf["jobs"]["import"]["steps"]
            gate=next(s for s in steps if s.get("name")=="Freeze scheduled Taipei target")
            primary=next(s for s in steps if s.get("id")=="primary")
            recovery=next(s for s in steps if "Recover missing" in s.get("name",""))
            self.assertLess(steps.index(gate),steps.index(primary))
            self.assertIn("TARGET_TRADING_DATE=$target",gate["run"])
            self.assertIn('GITHUB_RUN_ATTEMPT',gate["run"])
            self.assertEqual(recovery["if"],"${{ !cancelled() && github.event_name == 'schedule' }}")
    def test_tpex_index_rejects_stale_row_before_save(self):
        save=Mock()
        with self.assertRaisesRegex(ValueError,"differs from scheduled target"):
            hook.run(self.env,lambda:{"trading_date":"2026-12-23"},save)
        save.assert_not_called()

if __name__=="__main__": unittest.main()
