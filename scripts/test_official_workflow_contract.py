"""Offline contract for scheduled recovery and strict TPEx status. Requires PyYAML."""
from datetime import date
from unittest.mock import Mock
import import_tpex_index as hook
from pathlib import Path
import unittest
from unittest.mock import patch
import yaml

ROOT=Path(__file__).resolve().parents[1]
loader=yaml.BaseLoader
wf=yaml.load((ROOT/".github/workflows/official-daily.yml").read_text(),Loader=loader)

class RepairWorkflowContract(unittest.TestCase):
    def test_standalone_repair_event_only_and_never_needs_import(self):
        standalone=wf["jobs"]["repair"]
        self.assertNotIn("needs",standalone)
        self.assertEqual(standalone["if"],"github.event_name == 'push' || (github.event_name == 'workflow_dispatch' && inputs.repair_dates != '')")
        self.assertIn("github.event_name == 'push' && '1'",standalone["steps"][1]["env"]["DRY_RUN"])

    def test_scheduled_recovery_independent_of_prior_step_success(self):
        recovery=next(s for s in wf["jobs"]["import"]["steps"] if "Recover missing" in s.get("name",""))
        self.assertEqual(recovery["if"],"${{ !cancelled() && github.event_name == 'schedule' }}")
        self.assertIn("python3 scripts/repair_daily_gaps.py",recovery["run"])

    def test_wrong_date_failure_propagates_without_write(self):
        steps=wf["jobs"]["import"]["steps"]
        index=next(s for s in steps if s.get("id")=="tpex_index")
        self.assertNotIn("continue-on-error",index)
        self.assertEqual(index["if"],"${{ !cancelled() }}")
        sources={hook.INDEX:[{"Date":"1151216","TAIEX":"30100"}],
                 hook.TPEX_DAILY:[{"Date":"1151217","TPExIndex":"250","Change":"1"}]}
        preview=Mock()
        save=Mock()
        def validate():
            return hook.validated_latest(sources.__getitem__,preview,today=date(2026,12,18))
        def entry():
            return actual_run({"DRY_RUN":"0","SUPABASE_URL":"https://fixture.supabase.co",
                               "SUPABASE_WRITE_KEY":"fake"},validate,save)
        actual_run=hook.run
        with patch.object(hook,"run",side_effect=entry):
            with self.assertRaisesRegex(SystemExit,"TPEx index hook blocked: Official index sessions differ"):
                hook.main()
        preview.assert_not_called()
        save.assert_not_called()

if __name__=="__main__":
    unittest.main()
