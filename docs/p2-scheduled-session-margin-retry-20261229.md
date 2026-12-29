# P2 休市門檻、最新資券來源重試候選（2026-12-29）

> **歷史證據／已被新 A 縮限取代。** 此文保留當時版本及原始輸出；12/29 使用者後續選擇首先縮限名目日當月，最新候選、驗收及放行界線見 [P2 當月 Freeze 新版](p2-current-month-freeze-20261229.md)。本文舊 A 次數/延遲與測試數不適用於新 head，B 舊證據可參照但已重跑全回歸。

**離線驗證通過，未合併、未部署；正式使用待美琴驗收與使用者批准。** 範圍僅使用者 12/26 的 A/B 維護指示。基準 main fa13061af7505d5e7217001e605ec791186ab074。沒有重跑正式 workflow、寫正式庫、修改排程、權限或擴大擷取端點。

## 規格核對與最小改動
- A：scheduled_target 現行僅拒絕週末或不安全的台北名目時段。使用既有 backfill_ohlc.calendar(nominal,1)（既有 dated TWSE FMTQIK endpoint）在 Freeze scheduled Taipei target 中驗正確日期，結果必須恰為 [nominal]。日曆缺日、未發布、傳輸失敗直接拒絕，不把缺日武斷定為國定假日，不向前日回退。各主程式仍以 TARGET_TRADING_DATE 與來源實際日期雙重檢查；未輸出 target 的後續 scheduled primary 閘門拒寫。無更動 workflow YAML 或 cron；Repair 的 `!cancelled() && schedule` 條件保持，歷史缺漏補救獨立，不故意製造故障。
- A 侷限及風險：這是「實際已收盤交易日確認」，非獨立預公告休市清單。資料集 11761 預公告表、版本和許可未定案，**不新增該來源、不捏造交易日清單**。現有 FMTQIK 即便同一來源仍有額外少量查詢及延遲風險；日期證據落後時可能使正常主程式紅燈，須待使用者同意此保守策略及既有來源授權矩陣處置後才可合併部署。實際時效與休市自然 run 未驗。若確須在收盤前區分法定休市與資料尚未到站，應另提交有完整範圍/版本/授權的固定預公告交易日表。
- B：import_margin.py 兩個最新行情 fetch 包上既有 backfill_ohlc.retry_source；最多三次，15/45 秒等待，408/429/5xx 等可重試、404 一次失敗，驗證與寫入不重試，dated report get() 已包不得疊加。兩市場及日期驗證完才 upsert；錯日或缺 target 零寫。12/28 市場法人 IncompleteRead、TPEx index TLS 逾時屬另項風險，不混入本 PR。

## 測試原文
在連線環境以 `env -i PATH=/usr/bin:/bin python3 -B` 執行固定 main 原始檔及本候選四檔的記憶體 loader；所有實際 socket.connect/connect_ex/urlopen 皆設為 AssertionError（tests 自己的 mock 可覆蓋），workflow YAML 原文以 memory Path.read_text 載入，無寫磁碟或憑證。合成 fixture 所有資料寫入皆 mock。兩批 17+40 unittest 通過；Repair selftest 1/1。總計 57 unittest + 1 selftest = 58/58。原始 stdout/stderr 以下（無憑證與私人資料）。磁碟實體工作目錄唯讀，故不使用本機 checkout；可於固定 PR checkout 的 scripts 執行同名 tests 重驗，測試仍使用 mock，不執行 main 正式匯入。

### Target + margin (exit 0)
```text
test_all_stale_four_actual_main_paths_zero_write (test_scheduled_target.ScheduledTargetTest.test_all_stale_four_actual_main_paths_zero_write) ... Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-24', 'TPEx': '2026-12-24', 'INDEX': '2026-12-24'}
Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-24', 'TPEx': '2026-12-24'}
Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-24', 'TPEx': '2026-12-24'}
Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-24', 'TPEx': '2026-12-24'}
ok
test_calendar_transport_failure_does_not_fallback (test_scheduled_target.ScheduledTargetTest.test_calendar_transport_failure_does_not_fallback) ... ok
test_daily_calendar_rejects_target_absent (test_scheduled_target.ScheduledTargetTest.test_daily_calendar_rejects_target_absent) ... ok
test_equal_wrong_future_invalid (test_scheduled_target.ScheduledTargetTest.test_equal_wrong_future_invalid) ... ok
test_holiday_or_unpublished_session_blocked_before_target_export (test_scheduled_target.ScheduledTargetTest.test_holiday_or_unpublished_session_blocked_before_target_export) ... ok
test_missing_target_fails_before_load (test_scheduled_target.ScheduledTargetTest.test_missing_target_fails_before_load) ... ok
test_nominal_slots (test_scheduled_target.ScheduledTargetTest.test_nominal_slots) ... ok
test_target_aligned_preflight_allows_daily_write (test_scheduled_target.ScheduledTargetTest.test_target_aligned_preflight_allows_daily_write) ... ok
test_tpex_index_rejects_stale_row_before_save (test_scheduled_target.ScheduledTargetTest.test_tpex_index_rejects_stale_row_before_save) ... ok
test_workflow_freeze_and_recovery_independence (test_scheduled_target.ScheduledTargetTest.test_workflow_freeze_and_recovery_independence) ... ok
test_404_one_attempt_zero_write (test_margin_latest_retry.MarginLatestRetryTest.test_404_one_attempt_zero_write) ... ok
test_522_525_then_success (test_margin_latest_retry.MarginLatestRetryTest.test_522_525_then_success) ... Official source date: 2026-12-24 TWSE: 0 TPEx: 0 Index: 1
Reference pivot rows: 0 (not validated support/resistance)
Closing and pivot import complete. Existing rows upserted.
Institutional import complete.
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 HTTPError HTTP 522
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 3 of 3 HTTPError HTTP 525
2026-12-24 TWSE margin rows validated 1 reported lots
2026-12-24 TPEx margin rows validated 1 reported lots
All reports validated 2 dry False
Margin balances written 2
ok
test_dated_get_not_wrapped_again (test_margin_latest_retry.MarginLatestRetryTest.test_dated_get_not_wrapped_again) ... ok
test_missing_freeze_target_zero_fetch_and_write (test_margin_latest_retry.MarginLatestRetryTest.test_missing_freeze_target_zero_fetch_and_write) ... ok
test_persistent_timeout_three_attempts_zero_write (test_margin_latest_retry.MarginLatestRetryTest.test_persistent_timeout_three_attempts_zero_write) ... SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 3 of 3 TimeoutError HTTP -
ok
test_timeout_then_success (test_margin_latest_retry.MarginLatestRetryTest.test_timeout_then_success) ... SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
2026-12-24 TWSE margin rows validated 1 reported lots
2026-12-24 TPEx margin rows validated 1 reported lots
All reports validated 2 dry False
Margin balances written 2
ok
test_wrong_date_after_retry_zero_write (test_margin_latest_retry.MarginLatestRetryTest.test_wrong_date_after_retry_zero_write) ... SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-24', 'TPEx': '2026-12-23'}
ok

----------------------------------------------------------------------
Ran 17 tests in 0.040s

OK
SHA256 scripts/import_daily.py 64582b402bfffd001ac2c6a1b38bfd034620d6b93853638b687f10f670a39f05
SHA256 scripts/import_margin.py a6bc5015618375903bbb15ccc72e5ac500d21bdb4eb54ec6318e2e0392fccb90
SHA256 scripts/test_margin_latest_retry.py d0e8e95810db03784573026d5206a1a891c5d870cb80cdccfa2794c7f20e61ba
SHA256 scripts/test_scheduled_target.py fcb8ef550c978b42590e1dc5ab97d6be0a26f50f7a29241186ca7b6ef4832f19

```
### Existing regression (exit 0)
```text
test_404_is_not_retried (test_official_source_retry.OfficialRetryTest.test_404_is_not_retried) ... ok
test_522_and_525_retry_then_validated_write_once_per_table (test_official_source_retry.OfficialRetryTest.test_522_and_525_retry_then_validated_write_once_per_table) ... ok
test_existing_diagnostic_retry_branch_retries_525 (test_official_source_retry.OfficialRetryTest.test_existing_diagnostic_retry_branch_retries_525) ... ok
test_lagging_tpex_quotes_recover_without_rewriting_other_sources (test_official_source_retry.OfficialRetryTest.test_lagging_tpex_quotes_recover_without_rewriting_other_sources) ... ok
test_persistent_525_stops_after_three_attempts_and_writes_nothing (test_official_source_retry.OfficialRetryTest.test_persistent_525_stops_after_three_attempts_and_writes_nothing) ... ok
test_wrong_source_date_after_retry_writes_nothing (test_official_source_retry.OfficialRetryTest.test_wrong_source_date_after_retry_writes_nothing) ... ok
test_borrowing_recovers (test_official_date_sync.DateSync.test_borrowing_recovers) ... Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-16', 'TPEx': '2026-12-15'}
Official source dates synchronized: {'TWSE': '2026-12-16', 'TPEx': '2026-12-16'}
2026-12-16 TWSE unit cross-check 100 matching securities
2026-12-16 TPEx unit cross-check 100 matching securities
Validated SBL sessions 1 rows 2 dry True quarantined 0
ok
test_two_initial_dates_never_regress (test_official_date_sync.DateSync.test_two_initial_dates_never_regress) ... Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-15', 'TPEx': '2026-12-16'}
ok
test_scheduled_recovery_independent_of_prior_step_success (test_official_workflow_contract.RepairWorkflowContract.test_scheduled_recovery_independent_of_prior_step_success) ... ok
test_standalone_repair_event_only_and_never_needs_import (test_official_workflow_contract.RepairWorkflowContract.test_standalone_repair_event_only_and_never_needs_import) ... ok
test_wrong_date_failure_propagates_without_write (test_official_workflow_contract.RepairWorkflowContract.test_wrong_date_failure_propagates_without_write) ... ok
test_empty_payload_does_not_write (test_history_insert_only.ImportContract.test_empty_payload_does_not_write) ... ok
test_historical_insert_never_merges (test_history_insert_only.ImportContract.test_historical_insert_never_merges) ... ok
test_other_existing_callers_keep_merge_behavior (test_history_insert_only.ImportContract.test_other_existing_callers_keep_merge_behavior) ... ok
test_both_stale_sources_do_not_count_as_current_weekday (test_import_tpex_index.DailyHookTest.test_both_stale_sources_do_not_count_as_current_weekday) ... ok
test_daily_sources_align (test_import_tpex_index.DailyHookTest.test_daily_sources_align) ... ok
test_dry_default_never_needs_key_or_talks_to_database (test_import_tpex_index.DailyHookTest.test_dry_default_never_needs_key_or_talks_to_database) ... ok
test_early_target_rejects_tpex_beyond_cutoff (test_import_tpex_index.DailyHookTest.test_early_target_rejects_tpex_beyond_cutoff) ... ok
test_existing_conflict_reports_and_never_retries_write (test_import_tpex_index.DailyHookTest.test_existing_conflict_reports_and_never_retries_write) ... ok
test_insert_only_exact_and_replay_same_values (test_import_tpex_index.DailyHookTest.test_insert_only_exact_and_replay_same_values) ... ok
test_insert_rejects_wrong_scope_without_database_contact (test_import_tpex_index.DailyHookTest.test_insert_rejects_wrong_scope_without_database_contact) ... ok
test_market_date_mismatch_does_not_load_preview (test_import_tpex_index.DailyHookTest.test_market_date_mismatch_does_not_load_preview) ... ok
test_stale_calendar_do_not_process (test_import_tpex_index.DailyHookTest.test_stale_calendar_do_not_process) ... ok
test_stale_twse_headline_can_use_exact_dated_twse_session (test_import_tpex_index.DailyHookTest.test_stale_twse_headline_can_use_exact_dated_twse_session) ... ok
test_wrong_preview_instrument_or_price_fails_closed (test_import_tpex_index.DailyHookTest.test_wrong_preview_instrument_or_price_fails_closed) ... ok
test_fails_if_amounts_or_published_percentage_inconsistent (test_preview_tpex_index.TestPreview.test_fails_if_amounts_or_published_percentage_inconsistent) ... ok
test_missing_ambiguity_and_inconsistent_date_are_blocked (test_preview_tpex_index.TestPreview.test_missing_ambiguity_and_inconsistent_date_are_blocked) ... ok
test_month_rejects_stale_month_or_duplicate_date (test_preview_tpex_index.TestPreview.test_month_rejects_stale_month_or_duplicate_date) ... ok
test_preview_matches_expected_data_and_never_infers_volume (test_preview_tpex_index.TestPreview.test_preview_matches_expected_data_and_never_infers_volume) ... ok
test_preview_missing_dates_and_future_fail (test_preview_tpex_index.TestPreview.test_preview_missing_dates_and_future_fail) ... ok
test_rounds_half_away_from_zero (test_preview_tpex_index.TestPreview.test_rounds_half_away_from_zero) ... ok
test_uses_price_not_total_return (test_preview_tpex_index.TestPreview.test_uses_price_not_total_return) ... ok
test_flows_persistent_mismatch_never_writes (test_secondary_daily_date_sync.SecondaryDailyDateSync.test_flows_persistent_mismatch_never_writes) ... Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-18', 'TPEx': '2026-12-17'}
ok
test_flows_refuses_date_regression (test_secondary_daily_date_sync.SecondaryDailyDateSync.test_flows_refuses_date_regression) ... Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-18', 'TPEx': '2026-12-17'}
ok
test_flows_retries_only_lagging_twse (test_secondary_daily_date_sync.SecondaryDailyDateSync.test_flows_retries_only_lagging_twse) ... Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-17', 'TPEx': '2026-12-18'}
Official source dates synchronized: {'TWSE': '2026-12-18', 'TPEx': '2026-12-18'}
Market flows validated 2026-12-18 上市法人 {'foreign_net': 2, 'trust_net': 1, 'dealer_net': 1} TWD
Market flows validated 2026-12-18 上櫃法人（全部有價證券） {'foreign_net': 2, 'trust_net': 1, 'dealer_net': 1} TWD
Market flows validated 2026-12-18 上櫃法人（股票） {'foreign_net': 2, 'trust_net': 1, 'dealer_net': 1} TWD
Validated market flow sessions 1 rows 3 dry False
Market monetary rows written 3
ok
test_flows_wrong_dated_report_never_writes (test_secondary_daily_date_sync.SecondaryDailyDateSync.test_flows_wrong_dated_report_never_writes) ... ok
test_margin_persistent_mismatch_never_writes (test_secondary_daily_date_sync.SecondaryDailyDateSync.test_margin_persistent_mismatch_never_writes) ... Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-18', 'TPEx': '2026-12-17'}
ok
test_margin_refuses_moving_target (test_secondary_daily_date_sync.SecondaryDailyDateSync.test_margin_refuses_moving_target) ... Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-18', 'TPEx': '2026-12-17'}
ok
test_margin_retries_only_lagging_tpex (test_secondary_daily_date_sync.SecondaryDailyDateSync.test_margin_retries_only_lagging_tpex) ... Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-18', 'TPEx': '2026-12-17'}
Official source dates synchronized: {'TWSE': '2026-12-18', 'TPEx': '2026-12-18'}
2026-12-18 TWSE margin rows validated 1 reported lots
2026-12-18 TPEx margin rows validated 1 reported lots
All reports validated 2 dry False
Margin balances written 2
ok
test_margin_wrong_dated_report_never_writes (test_secondary_daily_date_sync.SecondaryDailyDateSync.test_margin_wrong_dated_report_never_writes) ... SHA256 scripts/import_daily.py 64582b402bfffd001ac2c6a1b38bfd034620d6b93853638b687f10f670a39f05
SHA256 scripts/import_margin.py a6bc5015618375903bbb15ccc72e5ac500d21bdb4eb54ec6318e2e0392fccb90
ok

----------------------------------------------------------------------
Ran 40 tests in 0.062s

OK

```
### Repair selftest (exit 0；本批專為 selftest，0 unittest 屬預期)
```text

----------------------------------------------------------------------
Ran 0 tests in 0.000s

NO TESTS RAN
AUTO REPAIR SELFTEST passed: local cutoff, official sessions, duplicates and coverage alarms
SHA256 scripts/import_daily.py 64582b402bfffd001ac2c6a1b38bfd034620d6b93853638b687f10f670a39f05
SHA256 scripts/import_margin.py a6bc5015618375903bbb15ccc72e5ac500d21bdb4eb54ec6318e2e0392fccb90

```

## 交接
請美琴依候選原文與雜湊獨立測試；權限/正式端點與 ACL 不在本案變更。合併會自動觸發 Pages 等既有機制，使用者需批准才執行；正式寫入、重跑、排程、回補另行批准。保留乾跑/失敗紀錄。