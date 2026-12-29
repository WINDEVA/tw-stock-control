# P2 追加離線量測｜回覆 8175960472（2026-12-29）

> **歷史證據／已被新 A 縮限取代。** 此文保留當時版本及原始輸出；12/29 使用者後續選擇首先縮限名目日當月，最新候選、驗收及放行界線見 [P2 當月 Freeze 新版](p2-current-month-freeze-20261229.md)。本文舊 A 次數/延遲與測試數不適用於新 head，B 舊證據可參照但已重跑全回歸。

**僅量測、未改 production 程式、workflow 或正式設定。** 原驗收 head a24f865ee25d8e3a7eb6cf729669af421ff1ff65；本次只新增 test_p2_request_bounds.py 與本證據，待美琴針對新 head 再核對。無登入、網路來源抓取、正式庫讀寫、日更重跑、合併、部署。原 58/58 保留；追加 10/10（exit 0）。不是正式時效驗收。

測試於 `env -i PATH=/usr/bin:/bin python3 -B` 使用固定 commit 的 import_daily.py、import_margin.py、backfill_ohlc.py 與本新增測試之記憶體 loader；socket.connect/connect_ex/urlopen 一律以 AssertionError 阻止真實網路，測試使用 get_once/fetch/parse/upsert 合成 mock。固定名目日 2026-12-01 及前日 2026-11-30 僅合成 fixture，不宣稱當日實際休市或有交易。0.043s 是本機 mock 執行耗時，不是外部來源延遲。

## A calendar 邊界（單次 Freeze）
| 情境 | 實際模擬呼叫次數 | 程式顯式 sleep | 結果 |
|---|---:|---:|---|
| 當月有目標日 | 1 | 0s | target 正確 |
| 月初當月缺目標且前月有已證日 | 2（當月、前月各一） | 3s | 拒絕 export，不回退 |
| 上項每月先逾時兩次後回應 | 6（每月三次） | 123s | 拒絕 export、零寫 |
| 16 個月份皆成功回空，每月先逾時兩次 | 48（16×3） | 1008s = 16×(15+45+3) | 16 月有界失敗、零寫 |
| 首月持續逾時 | 3 | 60s | 不再查前月、零寫 |
裸空報表無重試的最壞 16 月為 16 次/月間與末次 loop sleep 16×3=48s（程式直接推導，非另行測試）。這些是既有 selector 的上界而不是允許擷取的頻次；本次無真實請求。正常日多一次已存在來源的 calendar 確認，主流程以後本來的 calendar/Repair 次數另計。
**風險**：精確 target 日只需要當月證據，原 selector 可前探 16 月並非必要；極端 1008s 顯式等待再加真實 I/O，可能壓縮甚至耗盡工作流時間，故 `!cancelled()` 條件雖保持獨立，不保證極端情境會有時間執行 Repair。請使用者先決定保守 gate 查詢範圍、授權與時效；建議另核准後才評估「只讀當月、缺 exact target 直接拒絕」的候選縮限，不在本次擅改 production。若需事前判定國定假日，另取授權的預公告日曆並版本封存。11761 未接入。

## B date sync + margin retry 邊界（僅 latest quote preflight）
| 情境 | TWSE / TPEx fetch | 程式顯式 sleep | mock 寫入 |
|---|---:|---:|---:|
| 另一端首讀正常，落後端兩輪都先逾時兩次才回傳且最後為 target | 1 / 6 | 135s（15+45+15同步+15+45），成功後 dated 報表額外兩次3s，合計141s | stocks + margin_short 各 1 |
| 同上，第二輪仍錯日 | 1 / 6 | 135s | 0，dated report 0 |
| 同上，第二輪持續傳輸錯誤 | 1 / 6 | 135s | 0，dated report 0 |
| 正常日期端先兩次逾時，第三次回 target | 3 / 6 | 195s | 0（另一端仍錯日）；正常日期端只載入一個邏輯批次 |
| TWSE/TPEx 皆落後，兩邊都用盡 3+3 次且仍有錯日 | 6 / 6 = 12 | 255s = 4×(15+45)+15同步 | 0，dated report 0 |
穩定端不會被同步重讀；兩端均落後可能各 3+3。上述 135/195/255s 僅顯式 preflight sleep，不含後續已存在 dated calendar、dated report、實際網路、解析及寫入。兩段 fetch/get_once 的 urlopen timeout=45s 是 socket 操作逾時，並非單次請求的牆鐘硬上界，不能用 45×attempts 當正式 SLA。整體超時/08:30 到站未驗。正式來源負擔及合併、部署須批准。

## 原始測試 stdout/stderr（exit 0）
```text
test_all_months_empty_finite_bound (test_p2_request_bounds.CalendarBounds.test_all_months_empty_finite_bound) ... SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261201&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261201&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261101&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261101&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261001&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261001&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260901&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260901&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260801&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260801&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260701&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260701&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260601&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260601&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260501&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260501&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260401&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260401&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260301&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260301&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260201&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260201&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260101&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20260101&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20251201&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20251201&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20251101&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20251101&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20251001&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20251001&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20250901&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20250901&response=json attempt 3 of 3 TimeoutError HTTP -
ok
test_first_business_day_missing_prior_month_present (test_p2_request_bounds.CalendarBounds.test_first_business_day_missing_prior_month_present) ... CALENDAR_BOUND {'20261201': 3, '20261101': 3, '20261001': 3, '20260901': 3, '20260801': 3, '20260701': 3, '20260601': 3, '20260501': 3, '20260401': 3, '20260301': 3, '20260201': 3, '20260101': 3, '20251201': 3, '20251101': 3, '20251001': 3, '20250901': 3} attempts 48 sleep_s 1008 writes 0
CALENDAR_BOUND {'20261201': 1, '20261101': 1} attempts 2 sleep_s 3 writes 0
ok
test_first_business_day_missing_prior_month_retries (test_p2_request_bounds.CalendarBounds.test_first_business_day_missing_prior_month_retries) ... SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261201&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261201&response=json attempt 3 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261101&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261101&response=json attempt 3 of 3 TimeoutError HTTP -
CALENDAR_BOUND {'20261201': 3, '20261101': 3} attempts 6 sleep_s 123 writes 0
ok
test_persistent_transport_stops_first_month (test_p2_request_bounds.CalendarBounds.test_persistent_transport_stops_first_month) ... SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261201&response=json attempt 2 of 3 TimeoutError HTTP -
SOURCE RETRY https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261201&response=json attempt 3 of 3 TimeoutError HTTP -
CALENDAR_BOUND {'20261201': 3} attempts 3 sleep_s 60 writes 0
ok
test_target_present_single_current_month_fetch (test_p2_request_bounds.CalendarBounds.test_target_present_single_current_month_fetch) ... CALENDAR_BOUND target present attempts 1 sleep_s 0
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
Ran 10 tests in 0.043s
SHA256 scripts/backfill_ohlc.py 35fa51ab5874b5a1e0dfe2007cc1e1153f338b6a8b322732156cc3b4c78935a7
SHA256 scripts/import_daily.py 64582b402bfffd001ac2c6a1b38bfd034620d6b93853638b687f10f670a39f05
SHA256 scripts/import_margin.py a6bc5015618375903bbb15ccc72e5ac500d21bdb4eb54ec6318e2e0392fccb90
SHA256 scripts/test_p2_request_bounds.py 5150de953d642a12de11a81d27706a66a6b71241310758643dc327144cf9c5ff

OK

```
