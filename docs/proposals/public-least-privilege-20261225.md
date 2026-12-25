# 公開資料庫最小權限提案（12/25，草稿）

**結論：候選 SQL 已備妥；正式移轉仍阻塞於獨立 PostgreSQL 17 實際 ACL 驗收。不得合併、部署或執行。** 此文件與同目錄 SQL 僅供審查，未放入自動執行 migration 運行路徑；SQL 最後為 ROLLBACK，只能在經核准的隔離目標演練。實際可提交的 migration 在驗收後才建立。

## 範圍和合約

- 對已明確列名的 11 張市場表，service_role 應保留 SELECT / INSERT / UPDATE（PostgREST upsert 包含 INSERT ON CONFLICT、更新及讀回）；移除 DELETE / TRUNCATE / REFERENCES / TRIGGER / MAINTAIN。
- 對 3 張個人表僅移除上述 4 種非日常用途權限，維持原本人資料 RLS / authenticated CRUD 合約，不增授任何權限。兩張隔離候選資料表與 staging RPC 不變。
- PostgreSQL 17 的 application creator public schema 預設 table ACL 僅取消 DELETE / TRUNCATE / REFERENCES / TRIGGER / MAINTAIN 對 anon/authenticated/service_role 的自動預設，不改預設 SELECT/INSERT/UPDATE；若日後改成完全明示 GRANT，另提案。其他 schema、global defaults、managed roles、權限繼承、平台設定、排程均不修改。
- 預設權限是每個創建者的設定。此案僅涵蓋由應用 creator postgres 建立的 public tables；平台管理的其他 creator 不在此 migration 的授權/可執行範圍，完整 creator 治理未驗證，不宣稱已解。若要求擴大到 managed creator，需由使用者另行確認平台支援做法，不自行改平台管理角色。
- preflight 檢查 PG17、actor、owner、RLS、原日常應用合約；若全域 default extras 或現有權限未達預期，直接拒絕。REVOKE 使用 RESTRICT，不級聯改其他角色；postflight 再用 effective privilege 檢查繼承與 PUBLIC 路徑，任一不符合即拋錯。只修改明確名單；設定 lock/statement timeout，失敗 transaction 不提交。無正式資料 DML、無新增/擴權。
- [PostgreSQL 17 ALTER DEFAULT PRIVILEGES](https://www.postgresql.org/docs/17/sql-alterdefaultprivileges.html)：schema-scoped REVOKE 無法扣除 global defaults；creator role 才決定新物件預設。 [INSERT](https://www.postgresql.org/docs/17/sql-insert.html)：ON CONFLICT UPDATE 所需 INSERT/UPDATE/SELECT。 [Supabase Data API](https://supabase.com/docs/guides/api/securing-your-api)：GRANT 與 RLS 必須一起作為控制，不以 RLS 取代最小權限。

## 開發證據（僅離線）

2026-12-25 以最新 main `0518f5dcfe9856b70dcc9ac4d7d6e5a51c1c7d8c` 為程式測試基準；此 docs branch 原自先前 main `7ab91b4f0a447885acd603db8b767ccfeccaaa23`，不覆寫新 holiday gate。測試從 GitHub 兩固定 SHA 的原始碼取得，在同一 Python process 以記憶體 import loader 讀入完整原檔、供 workflow 合約 tests 的兩 YAML 同樣從該 SHA 原文讀入、`env -i` 和 `python3 -B`、封鎖 socket connect 及 urllib.request.urlopen（mock 可覆蓋，非 mock 一律失敗）。未讀取任何憑證，不接正式端點。
 
舊 main 40 tests + Repair selftest 1/1；新 main 加入 holiday 測試後重新測：
 
```
Ran 40 tests in 0.026s

OK
```

```
test_all_stale_four_actual_main_paths_zero_write ... ok
test_daily_calendar_rejects_target_absent ... ok
test_equal_wrong_future_invalid ... ok
test_missing_target_fails_before_load ... ok
test_nominal_slots ... ok
test_target_aligned_preflight_allows_daily_write ... ok
test_tpex_index_rejects_stale_row_before_save ... ok
test_workflow_freeze_and_recovery_independence ... ok
Repair selftest ... ok
AUTO REPAIR SELFTEST passed: local cutoff, official sessions, duplicates and coverage alarms
Ran 9 tests in 0.015s

OK
```

即 49/49 **既有程式／排程合約回歸與純離線測試**（40 + 8 scheduled target + 1 自檢）。不等於 SQL 已執行或資料庫權限變更後驗證。包含 522/525、有界重試、錯日零寫、TPEx insert-only、借券/資券/法人同步、standalone Repair 獨立條件、holiday/target 等。可在乾淨固定 commit 以：
```sh
cd scripts
python3 -B -m unittest -v test_history_insert_only test_import_tpex_index test_official_date_sync test_official_source_retry test_official_workflow_contract test_preview_tpex_index test_secondary_daily_date_sync test_scheduled_target
SELFTEST_ONLY=1 python3 -B repair_daily_gaps.py
```
重現時須隔離網路、不提供任何真實憑證。另靜態檢閱 day update/Repair 呼叫鏈：HTTP GET 與 POST upsert/merge、insert-only 讀回；未見被撤除的資料表操作或 DDL。這是靜態相容性證據，不是權限變更後的 runtime 成功。

## 尚缺獨立執行證據 / 合併前必要驗收

現行可用離線環境無 PostgreSQL 17 server/client、initdb/pg_ctl、Docker/Podman、Supabase CLI、PGlite 等既有隔離 PostgreSQL runtime；不安裝、不開新專案、不用正式庫模擬。故 SQL parser/DDL/effective ACL runtime 一律未驗，建議先提供經使用者核准的可丟棄 PG17 相容環境（純合成資料、無 production credential），不付費。
1. 在隔離環境復刻 schema、role/ACL 與 RLS 合成基線；預設 CREATE role 與平台 role 邊界分別測。執行 rollback-only SQL；先確認 transaction 中 preflight/postflight 均通過；驗證外部 transaction 未改原始隔離狀態。另在可丟棄環境以單獨核准方式試可提交版本；驗收後才把候選移入正式 migration 路徑。
2. 用 service_role 合成資料驗證 INSERT、ON CONFLICT UPDATE、SELECT 讀回；DELETE/TRUNCATE/REFERENCES/TRIGGER/MAINTAIN 均拒；驗證 Repair 缺鍵補漏、已齊跳過、錯日拒寫、重跑不覆寫、櫃買 insert-only。以合成 JWT/owner 角色驗證本人 CRUD、非本人 RLS 拒絕、匿名仍只讀市場；其他隔離表及 RPC 不變。不得用真實帳號/持倉。
3. application creator public 新建合成表，確認取消指定 default extras，原本 SELECT/INSERT/UPDATE 預設不被本案擴權或縮權；若管理 creator 或 inherited/global ACL 尚有超出範圍，列阻塞另交使用者；不改 global/其他 schema/managed role。
4. 測 owner 或 RLS 前提不合、繼承權限導致 effective privilege 未下降時 transaction rollback。保存輸出原文及 before/after metadata，獨立 Muse 唯讀核對。未達成一項也不算正式驗收。
5. 需使用者再批准合併、正式 migration/deploy 各動作。此 branch 的 docs-only 合併至 main 仍可能觸發 GitHub Pages 自動重新發布（已有歷史證據）；即便 Pages 成功也不代表已執行 DB migration。正式日更/借券/Repair 路徑與排程未改，未觸發正式流程。

本案只放去識別預期最小權限與試驗，不發布實際權限弱點細節、金鑰、私人資料或帳號資訊。