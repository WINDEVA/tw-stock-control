# P2 A 縮限名目同月：新版本完整離線驗收（2026-12-29）
**最新候選取代 e33235c 中舊 A Freeze 行為；B 原樣。** 依使用者當日直接選擇先縮限日期當月再驗，完成候選與離線測試；正式合併、部署待新 head 美琴核對及使用者批准，不自動執行。

## 改動與驗收
- A：backfill_ohlc 新共用 `_calendar_month_sessions` 保留既有 FMTQIK 端點、報表欄位、parse_date、正 index、同月且不晚於 anchor 的驗證，`current_month_sessions(anchor)` 單獨只讀名目目標日所在月，不迴圈、無前月 fallback；scheduled_target 必須查得 exact target 才 export，缺日/來源不可用/錯 schema 不 export。無法判定法定休市，只能 fail closed，未接入預公告資料集11761。
- 舊 `calendar(anchor,need)` 使用相同 parser/helper，原 16 月歷史歷程、查詢與間隔原值保留；此變動只縮限新 Freeze 的路徑，正常主程式後續獨立 dated 驗證與 Repair 無更改。工作流 YAML、cron、DML、permissions、端點、資料來源範圍均未改。既有來源權利未證、正式時效未驗；不擴大抓取。
- B：資券 latest fetch 有界重試本次位元組不變（SHA256 a6bc5015618375903bbb15ccc72e5ac500d21bdb4eb54ec6318e2e0392fccb90）；dated get 不疊包，錯日/傳輸失敗零寫且不讀 dated reports，3+3 與雙端 lagging 6+6 仍保留並量測。
- 原 48 次/1008s 顯式 sleep 是舊 A 16 月 Freeze 極端風險，現 A Freeze 消除跨月搜索，不代表歷史 selector 本身被縮限。各正常流程原有 calendar 與 Repair 成本另計；不以新 A 上限冒充整 job 上限。

## 量測：A 單次 Freeze 的合成結果（測試日期為 fixture，非實際休市宣告）
| 情境 | 讀取嘗試 | 顯式 sleep | 結果 |
|---|---:|---:|---|
| 目標正日期，或同月有較早交易日＋目標列 | 1 | 0s | 正確 export |
| 當月目標缺失，即使前月 fixture 有資料 | 1 | 0s | 拒絕，零寫；前月未叫用 |
| 兩次暫時錯後 target 存在 | 3（皆當月） | 60s | 正確 export |
| 兩次暫時錯後 target 缺失或三次連續逾時 | 3（皆當月） | 60s | 拒絕，零寫；無跨月 |
| 錯月、未來日期、zero index、malformed schema/date | 1 | 0s | 拒絕、零寫 |
| 既有歷史 calendar fixture：當月缺且前月有日 | 2 | 3s | 原舊 caller 可查前月，非 Freeze |

每個月 get_once 的 45s urlopen timeout 為 socket 操作逾時，非牆鐘硬上限；60s 是明確 retry sleep，不含 I/O。B 未縮限：單 lagging 6 累積 135s、另一端穩定1；成功後 dated 間隔另6s；兩端各6共12、255s 且錯日零寫；詳原文。未驗 08:30 到站及整 job 時效。最大 3 次為新 Freeze 每次執行，不等於日更所有既有來源合計。Repair 與失敗分支條件未調整，仍須正式自然 run 驗證。

## 版本與執行
基準 main fa13061af7505d5e7217001e605ec791186ab074；縮限前 head e33235c457766d12885ebee4b49199140c088877。固定原檔以記憶體 loader 執行，`env -i PATH=/usr/bin:/bin python3 -B`，socket.connect/connect_ex/urlopen 禁真實呼叫；全部 synthetic fixtures/mock DML，未執行正式源/DB。17 + 40 + 15 unittest + Repair selftest 1 = **73/73**，四批 exit 0；測試實際 elapsed 分別 0.027s、0.081s、0.013s 及自檢，不是源端延遲。
以下完整原始 stdout/stderr，含 SHA256。
### Target、margin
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
test_missing_freeze_target_zero_fetch_and_write (test_margin_latest_retry.MarginLatestRetryTest.test_missing_freeze_target_zero_fetch_and_write) ... SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
2026-12-24 TWSE margin rows validated 1 reported lots
2026-12-24 TPEx margin rows validated 1 reported lots
All reports validated 2 dry False
Margin balances written 2
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-24', 'TPEx': '2026-12-23'}
SHA256 scripts/import_daily.py 61fab2568cfa392c375464f061f1965b07c52bd3aefc146b6f4eb1f1673e3c98
SHA256 scripts/import_margin.py a6bc5015618375903bbb15ccc72e5ac500d21bdb4eb54ec6318e2e0392fccb90
SHA256 scripts/test_margin_latest_retry.py d0e8e95810db03784573026d5206a1a891c5d870cb80cdccfa2794c7f20e61ba
SHA256 scripts/test_scheduled_target.py 256e538c20e82dbec2124d7d7e355f3d861195fc1b29fc883909b0d677f3d216
ok
test_persistent_timeout_three_attempts_zero_write (test_margin_latest_retry.MarginLatestRetryTest.test_persistent_timeout_three_attempts_zero_write) ... ok
test_timeout_then_success (test_margin_latest_retry.MarginLatestRetryTest.test_timeout_then_success) ... ok
test_wrong_date_after_retry_zero_write (test_margin_latest_retry.MarginLatestRetryTest.test_wrong_date_after_retry_zero_write) ... ok

----------------------------------------------------------------------
Ran 17 tests in 0.027s

OK

```
### Existing 40 regression
```text
test_404_is_not_retried (test_official_source_retry.OfficialRetryTest.test_404_is_not_retried) ... ok
test_522_and_525_retry_then_validated_write_once_per_table (test_official_source_retry.OfficialRetryTest.test_522_and_525_retry_then_validated_write_once_per_table) ... ok
test_existing_diagnostic_retry_branch_retries_525 (test_official_source_retry.OfficialRetryTest.test_existing_diagnostic_retry_branch_retries_525) ... ok
test_lagging_tpex_quotes_recover_without_rewriting_other_sources (test_official_source_retry.OfficialRetryTest.test_lagging_tpex_quotes_recover_without_rewriting_other_sources) ... ok
test_persistent_525_stops_after_three_attempts_and_writes_nothing (test_official_source_retry.OfficialRetryTest.test_persistent_525_stops_after_three_attempts_and_writes_nothing) ... ok
test_wrong_source_date_after_retry_writes_nothing (test_official_source_retry.OfficialRetryTest.test_wrong_source_date_after_retry_writes_nothing) ... ok
test_borrowing_recovers (test_official_date_sync.DateSync.test_borrowing_recovers) ... ok
test_two_initial_dates_never_regress (test_official_date_sync.DateSync.test_two_initial_dates_never_regress) ... Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-16', 'TPEx': '2026-12-15'}
Official source dates synchronized: {'TWSE': '2026-12-16', 'TPEx': '2026-12-16'}
2026-12-16 TWSE unit cross-check 100 matching securities
2026-12-16 TPEx unit cross-check 100 matching securities
Validated SBL sessions 1 rows 2 dry True quarantined 0
Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-15', 'TPEx': '2026-12-16'}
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
test_margin_refuses_moving_target (test_secondary_daily_date_sync.SecondaryDailyDateSync.test_margin_refuses_moving_target) ... ok
test_margin_retries_only_lagging_tpex (test_secondary_daily_date_sync.SecondaryDailyDateSync.test_margin_retries_only_lagging_tpex) ... Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-18', 'TPEx': '2026-12-17'}
Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-18', 'TPEx': '2026-12-17'}
Official source dates synchronized: {'TWSE': '2026-12-18', 'TPEx': '2026-12-18'}
2026-12-18 TWSE margin rows validated 1 reported lots
2026-12-18 TPEx margin rows validated 1 reported lots
All reports validated 2 dry False
Margin balances written 2
ok
test_margin_wrong_dated_report_never_writes (test_secondary_daily_date_sync.SecondaryDailyDateSync.test_margin_wrong_dated_report_never_writes) ... ok

----------------------------------------------------------------------
Ran 40 tests in 0.081s

OK
SHA256 scripts/import_daily.py 61fab2568cfa392c375464f061f1965b07c52bd3aefc146b6f4eb1f1673e3c98
SHA256 scripts/import_margin.py a6bc5015618375903bbb15ccc72e5ac500d21bdb4eb54ec6318e2e0392fccb90

```
### Request bounds 15
```text
test_empty_month_terminates_no_sixteen_month_search (test_p2_request_bounds.CalendarBounds.test_empty_month_terminates_no_sixteen_month_search) ... CALENDAR_BOUND {'20261201': 1} attempts 1 sleep_s 0 writes 0
ok
test_exact_target_with_earlier_session_in_same_month (test_p2_request_bounds.CalendarBounds.test_exact_target_with_earlier_session_in_same_month) ... ok
test_existing_history_calendar_still_uses_previous_month (test_p2_request_bounds.CalendarBounds.test_existing_history_calendar_still_uses_previous_month) ... HISTORY_BOUND existing caller unchanged ['20261201', '20261101'] sleep_s 3
ok
test_first_business_day_missing_after_two_transient_errors (test_p2_request_bounds.CalendarBounds.test_first_business_day_missing_after_two_transient_errors) ... SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261201&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261201&response=json attempt 3 of 3 TimeoutError HTTP -
CALENDAR_BOUND {'20261201': 3} attempts 3 sleep_s 60 writes 0
ok
test_first_business_day_missing_no_prior_month_fallback (test_p2_request_bounds.CalendarBounds.test_first_business_day_missing_no_prior_month_fallback) ... CALENDAR_BOUND {'20261201': 1} attempts 1 sleep_s 0 writes 0
ok
test_malformed_schema_and_date_abort_without_retry (test_p2_request_bounds.CalendarBounds.test_malformed_schema_and_date_abort_without_retry) ... CALENDAR_BOUND malformed attempts 1 sleep_s 0 writes 0
ok
test_persistent_transport_stops_first_month (test_p2_request_bounds.CalendarBounds.test_persistent_transport_stops_first_month) ... CALENDAR_BOUND malformed attempts 1 sleep_s 0 writes 0
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261201&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261201&response=json attempt 3 of 3 TimeoutError HTTP -
CALENDAR_BOUND {'20261201': 3} attempts 3 sleep_s 60 writes 0
ok
test_target_present_after_two_transient_errors (test_p2_request_bounds.CalendarBounds.test_target_present_after_two_transient_errors) ... SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261201&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261201&response=json attempt 3 of 3 TimeoutError HTTP -
CALENDAR_BOUND target present with retries attempts 3 sleep_s 60
ok
test_target_present_single_current_month_fetch (test_p2_request_bounds.CalendarBounds.test_target_present_single_current_month_fetch) ... CALENDAR_BOUND target present attempts 1 sleep_s 0
ok
test_wrong_month_future_same_month_and_zero_index_refused (test_p2_request_bounds.CalendarBounds.test_wrong_month_future_same_month_and_zero_index_refused) ... CALENDAR_BOUND wrong month/future/zero attempts 1 sleep_s 0 writes 0
ok
test_both_lagging_12_attempt_upper_bound (test_p2_request_bounds.MarginComposedBounds.test_both_lagging_12_attempt_upper_bound) ... SOURCE RETRY https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 3 of 3 TimeoutError HTTP -
Official source dates differ; retrying lagging feeds: {'TWSE': '2026-11-30', 'TPEx': '2026-11-30'}
SOURCE RETRY https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 3 of 3 TimeoutError HTTP -
MARGIN_BOUND TWSE 6 TPEx 6 sleep_s 255 delays [15, 45, 15, 45, 15, 15, 45, 15, 45] writes 0
ok
test_lagging_feed_3_plus_3_remains_wrong_date (test_p2_request_bounds.MarginComposedBounds.test_lagging_feed_3_plus_3_remains_wrong_date) ... SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 3 of 3 TimeoutError HTTP -
Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-01', 'TPEx': '2026-11-30'}
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 3 of 3 TimeoutError HTTP -
MARGIN_BOUND TWSE 1 TPEx 6 sleep_s 135 delays [15, 45, 15, 15, 45] writes 0
ok
test_lagging_feed_3_plus_3_second_transport_fails (test_p2_request_bounds.MarginComposedBounds.test_lagging_feed_3_plus_3_second_transport_fails) ... SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 3 of 3 TimeoutError HTTP -
Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-01', 'TPEx': '2026-11-30'}
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 3 of 3 TimeoutError HTTP -
MARGIN_BOUND TWSE 1 TPEx 6 sleep_s 135 delays [15, 45, 15, 15, 45] writes 0
ok
test_lagging_feed_3_plus_3_then_current (test_p2_request_bounds.MarginComposedBounds.test_lagging_feed_3_plus_3_then_current) ... SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 3 of 3 TimeoutError HTTP -
Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-01', 'TPEx': '2026-11-30'}
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 3 of 3 TimeoutError HTTP -
Official source dates synchronized: {'TWSE': '2026-12-01', 'TPEx': '2026-12-01'}
2026-12-01 TWSE margin rows validated 1 reported lots
2026-12-01 TPEx margin rows validated 1 reported lots
All reports validated 2 dry False
Margin balances written 2
MARGIN_BOUND TWSE 1 TPEx 6 sleep_s 141 delays [15, 45, 15, 15, 45, 3, 3] writes 2
ok
test_stable_feed_retry_once_logical_load_only (test_p2_request_bounds.MarginComposedBounds.test_stable_feed_retry_once_logical_load_only) ... SOURCE RETRY https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 3 of 3 TimeoutError HTTP -
Official source dates differ; retrying lagging feeds: {'TWSE': '2026-12-01', 'TPEx': '2026-11-30'}
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes attempt 3 of 3 TimeoutError HTTP -
MARGIN_BOUND TWSE 3 TPEx 6 sleep_s 195 delays [15, 45, 15, 45, 15, 15, 45] writes 0
ok

----------------------------------------------------------------------
Ran 15 tests in 0.013s

OK
SHA256 scripts/backfill_ohlc.py 10bf985d4fd65aff7b99dcf9d3746ed4bd08307d6fca625ad12d0a0f17eb57b9
SHA256 scripts/import_daily.py 61fab2568cfa392c375464f061f1965b07c52bd3aefc146b6f4eb1f1673e3c98
SHA256 scripts/import_margin.py a6bc5015618375903bbb15ccc72e5ac500d21bdb4eb54ec6318e2e0392fccb90
SHA256 scripts/test_p2_request_bounds.py e6174d96973b00a26c0b66e6457e298f6aed4ee750779e81e6e731530fc88552

```
### Repair selftest (0 unittest 為自檢獨立批次預期)
```text

----------------------------------------------------------------------
Ran 0 tests in 0.000s

NO TESTS RAN
AUTO REPAIR SELFTEST passed: local cutoff, official sessions, duplicates and coverage alarms
SHA256 scripts/import_daily.py 61fab2568cfa392c375464f061f1965b07c52bd3aefc146b6f4eb1f1673e3c98
SHA256 scripts/import_margin.py a6bc5015618375903bbb15ccc72e5ac500d21bdb4eb54ec6318e2e0392fccb90

```

## 交美琴
請讀取新 head 與本證據，確認 A 縮限、舊 caller 行為與 B byte hash，獨立回覆原文證據後才由使用者決定正式放行。未合併/部署、未正式重跑、不寫庫、不改排程、不更動權限、不增加端點。
