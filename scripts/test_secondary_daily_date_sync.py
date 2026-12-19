"""Offline entry-point regressions for the 2026-12-18 scheduled date failures."""
from contextlib import ExitStack, contextmanager
import os
import unittest
from unittest.mock import patch

import import_margin as margin
import import_market_flows as flows
from diagnose_market_flows import TW_FIELDS as FLOW_FIELDS

OLD = "2026-12-17"
TARGET = "2026-12-18"
ENV = {
    "DRY_RUN": "0",
    "SUPABASE_URL": "https://fixture.supabase.co",
    "SUPABASE_WRITE_KEY": "fixture",
    "MARGIN_COUNT": "1",
    "MARKET_FLOW_COUNT": "1",
    "MARGIN_ANCHOR": "",
    "MARKET_FLOW_ANCHOR": "",
}


class SecondaryDailyDateSync(unittest.TestCase):
    @contextmanager
    def mock_io(self, mod, twse, tpex):
        fixtures = {mod.TWSE: iter(twse), mod.TPEX: iter(tpex)}
        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, ENV))
            stack.enter_context(patch("time.sleep"))
            fetch = stack.enter_context(patch.object(mod, "fetch", side_effect=lambda u: next(fixtures[u])))
            def quote(raw, _url, market):
                return ([{"symbol": market, "trading_date": raw}], [], raw)
            stack.enter_context(patch.object(mod, "quotes", side_effect=quote))
            calendar = stack.enter_context(patch.object(mod, "calendar", side_effect=lambda anchor, _count: [anchor]))
            source = stack.enter_context(patch.object(mod, "get" if mod is margin else "request"))
            write = stack.enter_context(patch.object(mod, "upsert"))
            yield fetch, calendar, source, write

    def recovery(self, mod, lagging):
        twse = [OLD, TARGET] if lagging == mod.TWSE else [TARGET]
        tpex = [OLD, TARGET] if lagging == mod.TPEX else [TARGET]
        parsed = ([{"trading_date": TARGET}] if mod is margin else
                  {"foreign_net": 2, "trust_net": 1, "dealer_net": 1})
        with self.mock_io(mod, twse, tpex) as (fetch, calendar, source, write):
            with patch.object(mod, "parse", return_value=parsed) as parse:
                mod.main()
            self.assertEqual([c.args[0] for c in fetch.call_args_list], [mod.TWSE, mod.TPEX, lagging])
            calendar.assert_called_once_with(TARGET, 1)
            self.assertEqual([c.args[1] for c in parse.call_args_list], [TARGET] * (2 if mod is margin else 3))
            self.assertEqual([c.args[0] for c in write.call_args_list],
                             ["stocks", "margin_short"] if mod is margin else ["market_daily"])
            self.assertTrue(all(r["trading_date"] == TARGET
                                for c in write.call_args_list for r in c.args[1]))
            self.assertEqual(source.call_count, 2 if mod is margin else 3)

    def blocked(self, mod, retried):
        with self.mock_io(mod, [TARGET], [OLD, retried]) as (fetch, calendar, source, write):
            with self.assertRaisesRegex(ValueError, r"Initial=.*12-17.*retry=.*" + retried):
                mod.main()
            self.assertEqual([c.args[0] for c in fetch.call_args_list], [mod.TWSE, mod.TPEX, mod.TPEX])
            calendar.assert_not_called()
            source.assert_not_called()
            write.assert_not_called()

    def wrong_report(self, mod, fields, message):
        with self.mock_io(mod, [TARGET], [TARGET]) as (fetch, calendar, source, write):
            source.return_value = {"stat": "OK", "date": OLD, "tables": [{"fields": fields}]}
            with self.assertRaisesRegex(ValueError, message):
                mod.main()
            self.assertEqual(fetch.call_count, 2)  # Same-day quotes: no refetch.
            calendar.assert_called_once_with(TARGET, 1)
            source.assert_called_once()
            write.assert_not_called()

    def test_margin_retries_only_lagging_tpex(self):
        self.recovery(margin, margin.TPEX)

    def test_flows_retries_only_lagging_twse(self):
        self.recovery(flows, flows.TWSE)

    def test_margin_persistent_mismatch_never_writes(self):
        self.blocked(margin, OLD)

    def test_flows_persistent_mismatch_never_writes(self):
        self.blocked(flows, OLD)

    def test_margin_refuses_moving_target(self):
        self.blocked(margin, "2026-12-21")

    def test_flows_refuses_date_regression(self):
        self.blocked(flows, "2026-12-16")

    def test_margin_wrong_dated_report_never_writes(self):
        self.wrong_report(margin, margin.TW_FIELDS, "Margin date mismatch")

    def test_flows_wrong_dated_report_never_writes(self):
        self.wrong_report(flows, FLOW_FIELDS, "Requested " + TARGET)


if __name__ == "__main__":
    unittest.main()
