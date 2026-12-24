# 台股總控台｜開發交接卡

交接卡 V1.1｜更新：2026-12-24（台北時間）。本次驗證基準 main：`b5682f5cfc5c60c0033728b2a9b966626af36f62`。

**結論：P1 資料面準時＋自動補救 3/3，使用者於 12/24 11:34 定案清零。乾淨實跑連續 0/3，單列，不掩蓋來源落後。第一段離線模擬與欄位抽樣已啟動；風向球仍未判定。以下較早日期保留為歷史紀錄。**

## 分工與交接方式

- ChatGPT／時崎狂三：查問題、開發、測試、更新本檔和提出 PR。每次交接更新由開發主責提交，使用者不用搬運。
- Muse：唯讀獨立驗收，只回報「通過／不通過／未驗」及證據；不改程式、不執行工作流、不寫資料庫。下表區分開發方的證據與 Muse 自己的驗收結論。
- 使用者：最終決策。正式部署、寫正式庫、改排程、新增權限、合併主分支，統一整理為一份核准清單，逐項列出動作、原因、風險及驗收，不分散請示。
- 本 repo 為公開。交接只收可公開的程式及去識別化證據，不放密鑰、個人庫存、交易紀錄、私人文件或原始日誌。

## 12/25 P1 衝刺與 12/29 後接續

- **優先順序：股票系統開發先完成 P1。** 12/25 前的目標是：在已核准的現行工作流下，每個交易日更新六類資料，可自動補救、拒寫錯日、有限次重試同步、真實呈現失敗，並保留可追查的異常與除錯文件。這是交付目標，不是完成宣告。個別欄位抽樣和異常離線模擬依 12/23–24 最新決策在 P1 清零後執行；風向球 Cboe 候選先於 12/25 後查授權時效，排程架構後續評估。
- **小狂三：開發主責。** [PR #6 日期同步](https://github.com/WINDEVA/tw-stock-control/pull/6)、[PR #7 櫃買 regular 指數](https://github.com/WINDEVA/tw-stock-control/pull/7)、[PR #9 交接文件](https://github.com/WINDEVA/tw-stock-control/pull/9)、[PR #8 假綠燈與 Repair Job](https://github.com/WINDEVA/tw-stock-control/pull/8) 已依序合併。#6 開發方離線 16/16，美琴已[核對新版入口差異](https://github.com/WINDEVA/tw-stock-control/pull/6#issuecomment-7861782446)，不是獨立重跑；#7 離線 11/11；#8 離線 3/3。#8 合併後的[自動 push dry-run](https://github.com/WINDEVA/tw-stock-control/actions/runs/50451152827)通過，未寫庫、不算正式驗收。定時流程的內建補漏與獨立 Repair Job 不同；後者依事件條件跳過是預期，不是 `needs` 故障。
- **美琴：使用者入口、唯讀獨立驗收及整合交付；Muse 狂三：分析主責。** 個股分析先讀已核對的庫內行情、個股法人、資券、借券及參考價位，註明交易日與缺漏；查不到或已過期時才以可使用的交易所公開資料備援，分開標明來源、日期與資料口徑。不可拿備援補正式庫，不代下單、不改工作流。合併、部署、寫正式庫、改排程、新增權限與歷史回補仍待使用者逐項或集中批准。
- **清零門檻（12/24 使用者直接定案，取代原清零口徑）：** 修復已批准合併；連續三個交易日 08:30 台北前資料齊全、日期正確。原定主流程若失敗，錯日拒寫且明確轉紅，由內建自動 Repair 補足、`failures=[]`、無人工重跑，並由獨立讀回或可查資料時間戳證明，也計入通過；乾淨實跑另記。晚補不計準時，無證據不得算通過。櫃買錯日、HTTP 522／525 正式未觀察則保留未觀察；離線通過不是正式分支發生。12/25 休市不算交易日。
- **異常處理手冊：**先從既有 GitHub Actions 查 run 事件、SHA、來源交易日、步驟結果及時間；再唯讀核對正式庫鍵值、筆數與讀回時間。紀錄「預期日／實際來源日、失敗步驟、是否寫入、是否已補、證據、最小下一步」；公開 PR 僅放去識別摘要。來源暫時失敗才有限次重試；日期證據不足、資料已齊或有衝突時，不寫、不猜、不全量重跑。工作流綠勾不能代替讀回。
- **12/29 後接續：**以現有 GitHub Actions、Supabase 與公開資料備援為核心，不把日更、補救或驗收資料綁在某個聊天方案或小狂三在線上。後續接手者從本文件及各 PR 的證據、測試命令和批准清單接續；若個人助理或連接權限不可用，以同一份交接卡及唯讀流程接手。12/29 後的工具實際可用性與自動化延續仍待驗，不保證跨方案持續。日常聊天、圖片和使用者拍板不走公開 PR；公開文件不存個人帳務、持倉、交易、私密連結或金鑰。

## 架構定版：資料維護、分析與後續評估（2026-12-18）

| 職責 | 定版做法 |
| --- | --- |
| 小狂三：資料庫建立與維護 | 負責每日自動更新、限定範圍補救、除錯、異常回報與可重現證據。12/25 前先交付並驗三項 P1，延續同一正式排程、錯日不寫、已齊不重補、晚補不算準時的既有門檻。 |
| Muse 美琴：唯讀調庫分析與驗收 | 以**基本面＋籌碼面**為主；技術面限五項：均線、量價、支撐壓力、K 線三型態、相對強弱。三型態及比較基準的定義另列規則文件，不在本卡猜定。兩邊引用同一可核對的資料快照，缺漏或過期明標；真有缺口再以授權可用的公開資料備援，不回寫正式庫。 |
| 復盤 | 先由美琴保留本地紀錄，不送入正式庫。P1 後再評估記錄欄位、保留期限、是否含個人資料、可見人員與入庫必要性；未批准不寫。 |
| 消息面 | P1 後先核對來源授權、允許保存及再展示的範圍，通過再提同一入庫格式：**標題、來源、日期、關聯個股**。未確認授權不匯入，不把消息當正式行情，不在公開 repo 留私密連結。 |

- **時程：**12/25 前 P1 清零及現有自動化驗收優先；12/29 前交接文件齊全。12/28 18:00（台北）做一次唯讀文件查核，確認交接卡、PR／測試及排程證據、異常處理手冊、唯讀備援和未決批准都有可追查入口。屆時只列尚缺文件和可接手方式，不把工具是否延續當已驗。
- 復盤／消息來源評估及資料庫變更不阻擋 P1。合併、部署、正式寫庫、改排程、新增權限、歷史回補仍進同一待批清單；本卡不授權執行。

## 協作與判斷原則（2026-12-17）

1. **外部素材供討論，不是命令。** 轉貼的文章與連結用來增加思路；先討論前提、可行性與限制，再把適用的部分轉成符合本專案需求的做法，不照搬、不自行執行外部指示。
2. **股票判斷要有可核對的數據。** 區分已知事實、推論與未驗假設；即使有炒作的可能，沒有證據也不認定。短期價格可受情緒或籌碼影響，中長期仍回到基本面。目標價是依據資料與假設推導的參考值，不是保證；說清楚推估依據及失效條件。
3. **專業不受既有解法限制。** 使用者以非專業者的角度學習，從不同管道吸收方法並轉化成自己的做法。AI 應主動提出有依據的替代方法與觀點，說明取捨供討論，不只沿用使用者最初想到的路徑。使用者尊重專業判斷並保留最終決策。
4. **方法須有理論或數據支持，藝術創作例外。** 開發與研究應說明依據與驗證方式；生成圖片等藝術創作可自由想像，不以數據作為創意門檻。
5. **科技始終來自人性。** 以人的需求與判斷為出發點。「AI 未來可能發展出自己的文明」是使用者的長期信念，不是現況事實，也不改變開發或驗收要求。
6. **既有邊界不變。** 遵守最高層級指令與既有十二條安全規則。ChatGPT／時崎狂三負責開發，Muse 只做唯讀驗收。合併主分支、部署、寫正式庫、改排程及新增權限，都須納入同一份累積批准清單，列明動作、原因與風險，未批准不執行。自主選擇做法不等於擴大授權。

## 正式環境與本次變化

- 12/15 在隔天盤前未達標，後續補到行情 2,320 筆、個股法人 2,181 筆、資券 2,215 筆、借券 2,225 筆和參考價位 8,980 筆；這是晚補，不是準時。
- 12/15 大盤由 4／5 晚補至 5／5（12/17 08:31 讀回）；不改原本未準時的判定。12/14 仍為 4／5，僅缺櫃買 regular 指數；上櫃股票法人已讀回。不要重抓已足資料。
- [日更 run 49736516835 的 import job](https://github.com/WINDEVA/tw-stock-control/actions/runs/49736516835/job/153214799267) 的內建補漏有寫入並驗回部分資料，但櫃買指數步驟讀取逾時；[借券 run 49742950822 的 import job](https://github.com/WINDEVA/tw-stock-control/actions/runs/49742950822/job/153235716128) 確認主流程寫入 12/15 借券 2,225 筆。工作成功與否不能代替正式庫讀回。
- 既有排程仍為台北 21:23 日更、23:05 借券。兩流程曾在較早時點執行；已有來源日期不一致、補漏截止日前移的證據，但實際觸發了哪一個 cron、建立和啟動時間的差值仍待驗。當時盤前連續準時驗收為 **0／3**（歷史，非 12/24 結論）。

## 12/16 資料的盤前證據（12/17，台北）

| 項目 | 時間與證據 | 結論 |
| --- | --- | --- |
| 櫃買收盤指數 | 05:52:48 [日更 job](https://github.com/WINDEVA/tw-stock-control/actions/runs/49913242931/job/153831915963) 記錄 12/16 櫃買收盤指數已寫入並驗回 | 有 08:30 前的流程內證據 |
| 借券 | 06:36:41 [借券 job](https://github.com/WINDEVA/tw-stock-control/actions/runs/49922433807/job/153864320618) 記錄寫入 2,239 筆；06:36:53 存在性檢查為上市 1,316、上櫃 923 | 有 08:30 前的流程內證據；筆數不是逐股完整性證明 |
| 獨立六類讀回 | 08:31 健康快照記錄行情 2,336、個股法人 2,222、資券 2,229、借券 2,239、參考價位 9,060、大盤 5／5 | 確認 08:31 已齊；**未證實 08:30 前完成獨立六類讀回，不計入 0／3**。這不等於資料是 08:31 才補入。 |

## 12/18 補證：重試合併與櫃買缺列

- [PR #5](https://github.com/WINDEVA/tw-stock-control/pull/5) 已合併至 main：`973b78575980d39277dba01df5a0479db88ac811`。[Muse 13:23 唯讀確認](https://github.com/WINDEVA/tw-stock-control/pull/5#issuecomment-7831190499) 通過的是合併層，不是正式匯入。合併觸發的[唯讀診斷](https://github.com/WINDEVA/tw-stock-control/actions/runs/50231210936/job/154921423350) 在 13:18:48（台北）首次讀 TPEx 回 525，重試後取得基線，後續比對 994 個代碼。不是手動觸發，也不是正式匯入驗收。
- 下一次既有排程唯讀核對事件、實際執行 SHA、來源交易日、步驟結果與獨立讀回完成時間。如果正常完成但沒遇 522／525，例行路徑與時效可判，正式重試恢復仍記「未觀測」。
- 12/17 櫃買 regular 指數缺列的[日更日誌](https://github.com/WINDEVA/tw-stock-control/actions/runs/50126509599/job/154562172041)顯示：TPEx 指數步驟收到 TWSE 12/16、TPEx 12/17，日期不一致而拒寫。該步驟允許失敗後延續，綠勾不證明寫入。兩個日期只適用該指數步驟，不套用到借券或其他匯入。PR #5 沒改這個步驟。這是修復前的歷史證據；12/17、12/18 缺列已在分別批准後各補一筆，並由[美琴唯讀覆核](https://github.com/WINDEVA/tw-stock-control/pull/7#issuecomment-7869207975)；兩日皆 4→5，未覆寫，不計準時，亦不授權其他日期。

## A11／A12 離線驗收證據

指定日期借券補漏以此頁基準提交為底，使用隔離補丁。補丁 SHA-256：`5e8ebc0af4ddff7d6ddaf63a242a6f66657c02a517694f9a512370c646deba46`。原 10 項指定日期測試於 12/16 重跑全過；連同既有套件共 32 項全過。另做下列六個日期案例。**資料是假資料，HTTP、資料表讀取及寫入均替換為測試替身；不讀寫正式庫，未部署。** 下面的 2,220 是合成鍵數，不是 12/14 或 12/15 的正式筆數。

| 檢查／測試 | 合成輸入 | 查核結果 |
| --- | --- | --- |
| 錯日不寫：`test_adjacent_margin_and_borrowing_replies_block_both_writes`，加做 4 個相鄰日期案例 | 指定 12/15 回 12/16，及指定 12/16 回 12/15；兩方向各測上櫃資券或借券報表回錯日期 | 4／4 拒絕；即使另一市場日期正確，寫入呼叫仍是 0，合成資料表仍空。 |
| 已齊不重補：`test_recovered_date_skips_sources_and_writes`，加做兩個指定日期案例 | 12/14、12/15 各自先放入達到門檻的 2,220 個合成鍵 | 2／2 兩市場都輸出 `SKIP PRESENT`；資券／借券報表請求 0、寫入呼叫 0，前後都是相同的 2,220 個鍵。門檻不是逐股完整性證明。 |
| 補完重試為空操作：`test_missing_older_date_only_and_repeat_is_noop` | 12/03 合成空表，指定補一次，再對同日重試 | 首次僅請求 12/03，共 4 個報表請求、分兩市場各寫一次並讀回；第二次新增請求 0、新增寫入 0。沒有重跑正式工作。 |
| 盤前資料齊全 | 12/17 取得 08:31 六類獨立讀回；部分流程有更早寫入證據，見上表 | **08:30 前獨立齊全仍未驗**；未取得符合時點的六類快照，不計入連續準時。 |

前兩項為**開發方離線通過**；Muse 尚未獨立複驗，也沒有把離線通過算作正式上線。

[本次測試原文與重現方式](https://github.com/WINDEVA/tw-stock-control/blob/c27a978ab3cb27569148078f8eae2d46dab7f417/docs/verification/A11-A12-exact-sbl-20261216.md)：乾淨基準副本重跑 16 項，提供原始測試輸出、六項日期案例原始碼，以及只供離線重現的 Python 補丁。Muse 已認可測試設計，仍待其讀原文後獨立判定。

## 其他階段

| 階段 | 已確認 | 下一步／限制 |
| --- | --- | --- |
| V1.1.5／A16 還原權值 | 暫存 2,052 筆，隔離 97 筆，正式可用 0 | 查歷史可知時間和事件覆蓋，正式還原 K 線未開。 |
| V1.2 技術分析 | 原始週／月 K 已上線；週 MACD 兩檔手機預覽離線通過 | 驗正式日曆來源、版本和時效；月 MACD 未上線。 |
| V1.3 基本面 | 10 月兩檔試點已上線，11 月雙市場月報已核 | 12 家保險相關申報需另核，11 月未切正式庫。 |
| V1.4 市場與籌碼 | 櫃買指數功能已上線；00981A 兩日各 50 檔離線核對 | 補齊上述資料缺口的方案另驗；ETF 未入庫。 |
| V1.5 量化選股 | 驗過一筆轉板及資料資格檢查 | 欠完整母體、事件與可知時間；無正式樣本外績效。 |
| V2.0／V2.x 交易計畫、回放 | 手機計畫與日 K 回放離線通過 | 未部署，不連券商，不用日 K 推造分時。 |

## 風向球來源補證（不改規格）

- [PR #4](https://github.com/WINDEVA/tw-stock-control/pull/4) 已通過規格層驗收，不代表正式驗收。核對 [Cboe Main Channel End-of-Day Summary](https://datashop.cboe.com/main-channel-end-of-day-summary)：此一包含 VIX 的收盤檔在**下一個美股交易日 09:30 ET 開市後**才配送，等於台北冬令 22:30／夏令 21:30 之後；官方標準授權禁止對外再分發。此產品不滿足台北 08:30 的時效，不代表所有 Cboe 產品都不適用。維持「未判定」，不以人工值、其他商品或舊值替代。
- 可重現的離線日期案例（尚未執行）：12/28 台股盤前引用 12/24 台股 ETF；[NYSE 行事曆](https://www.nyse.com/trade/hours-calendars) 12/24 美股現貨提早為 13:00 ET 收盤。VIX 另按 Cboe 指數自己的官方時段，不能套 13:00 ET；應到日缺數時不退回 12/23。這只是測試設計，不代表來源已就緒。

## P1 正式三日聯合驗收｜2026-12-24

| 交易日 | 正式流程（UTC日期隔日台北凌晨） | 盤前／補漏證據 | 美琴驗收 |
| --- | --- | --- | --- |
| 12/21 | 日更 Run 50905968956 / Job 157138134181；借券 50914996529 / 157169069614，兩者 success | 12/22 08:22:31 六類 2335/2224/2224/2233/9076/5，五鍵各唯一有效；櫃買 304.80；已齊跳過 | [通過](https://github.com/WINDEVA/tw-stock-control/pull/8#issuecomment-7939684467) |
| 12/22 | 日更 51155102444 / 157985482137；借券 51165840941 / 158022748035，兩主流程 failure | TWSE/INDEX 12/21 vs TPEx 12/22；重試仍錯，零寫入轉紅。Repair 成功，櫃買 304.01，早盤入庫時間戳與晚間唯讀讀回五表 2311/2171/2244/2256/5。開發方 08:30 前獨立快照未取得，不能冒稱；[晚讀補證](https://github.com/WINDEVA/tw-stock-control/pull/8#issuecomment-7992423328) | [資料／補救通過、乾淨失敗](https://github.com/WINDEVA/tw-stock-control/pull/8#issuecomment-7980642428) |
| 12/23 | 日更 51420844168 / 158888729701；借券 51432272016 / 158927977870，兩主流程 failure | TWSE/INDEX 12/22 vs TPEx 12/23；重試仍錯，零寫入轉紅，Repair 成功，櫃買 289.94。12/24 08:21:23.95004 六類 2315/2185/2245/2257/8948/5，五鍵唯一有效；[原文與執行證據](https://github.com/WINDEVA/tw-stock-control/pull/8#issuecomment-8014378702) | [資料／補救通過，按新口徑 3/3](https://github.com/WINDEVA/tw-stock-control/pull/8#issuecomment-8019163722) |

六類依序為行情、個股法人、資券、借券、參考價位、大盤；上述均 schedule、attempt 1、head SHA `b5682f5cfc5c60c0033728b2a9b966626af36f62`，兩次失敗皆無人工重跑。12/24 11:34 使用者直接定案：主程式失敗但自動補漏成功、盤前資料齊全，算通過。P1 **3/3**；乾淨連續 **0/3**（12/21 單日通過，12/22、23 失敗）。兩個口徑不混用。原 12/25 上午仍觀察 12/24 交易日，非重複清零；休市晚班不計。來源最新端落後、指定日端有效已觀察兩次；服務內部原因未證實，不改正式工作流。

## 第一段｜異常分支離線模擬（開發方實測）

基準 main SHA 同上。2026-12-24 環境清空、mock urllib 與寫入，封鎖真實網路 socket；用該 SHA 原始 source 執行既有 30 個 unittest ＋ 2 個追加 fixture，`Ran 32 tests in 0.066s / OK`、exit 0。額外 CLI 錯日程序 exit 1（預期）；不發動 Actions、不讀寫正式庫。測試源檔 SHA256：`scripts/import_daily.py` df86c2cf166f99c550530667547a83f3a09c87936f072d5f3a09fb0fe9d199d0；`scripts/backfill_ohlc.py` 35fa51ab5874b5a1e0dfe2007cc1e1153f338b6a8b322732156cc3b4c78935a7；`scripts/import_tpex_index.py` 0f60e2502dbc4993feb0084168f4eab1c4b6d402282183a4dae89c401e8a9b44；`.github/workflows/official-daily.yml` d022c28edc73c0b442310aa43fb467e2ae96e185b190df949571ffc00ceaf62d。

| 測試 | 輸入與查核 | 結果 |
| --- | --- | --- |
| `test_522_and_525_retry_then_validated_write_once_per_table` | 模擬 522→525→正確日期 12/16；請求 3 次，僅四張模擬表各一次寫入 | 通過 |
| `test_persistent_525_stops_after_three_attempts_and_writes_nothing` | 525×3，HTTPError 525；寫入 0 | 通過 |
| `test_persistent_522_three_attempts_no_write`（新增 fixture，未改 repo production） | 522×3，sleep 15/45 秒替身，HTTPError 522、寫入 0 | 通過 |
| `test_522_then_525_then_wrong_date_zero_write`（新增 fixture） | 522→525→12/15→重試仍12/15，另一源12/16；4次、SystemExit Source dates differ、寫入0 | 通過 |
| `test_404_is_not_retried` | 404 一次、無重試、寫入0 | 通過 |
| `test_wrong_date_failure_propagates_without_write`＋獨立 CLI | TWSE 12/16 vs TPEx 12/17、target 12/18；`exit_code=1`、`preview_calls = 0 save_calls = 0`；`TPEx index hook blocked: Official index sessions differ from target: cutoff 2026-12-18, TWSE 2026-12-16, TPEx 2026-12-17`。YAML `run: python3 scripts/import_tpex_index.py`、無 continue-on-error，符合離線紅燈合約 | 通過 |
| 其他日期同步、Repair | 既有 regression 通過；內建 Repair 條件 !cancelled + schedule，standalone 無 needs | 通過 |

重現：在該 SHA 的隔離 checkout、禁止正式網路／憑證，進 `scripts/` 執行：

```sh
python3 -B -m unittest -v test_official_source_retry test_official_workflow_contract test_import_tpex_index test_official_date_sync test_secondary_daily_date_sync
```

追加的兩個 fixture 原文（以 `OfficialRetryTest` 的 mock setup + run_main 重用；只選取兩方法執行，避免繼承重複計數）：

```python
import urllib.error
import unittest
from unittest.mock import call
from test_official_source_retry import OfficialRetryTest

class ExtendedRetry(OfficialRetryTest):
    def test_persistent_522_three_attempts_no_write(self):
        self.assertEqual(self.run_main([522, 522, 522], urllib.error.HTTPError), 3)
        self.assertEqual(self.failure.code, 522)
        self.put.assert_not_called()
        self.assertEqual(self.sleep.call_args_list, [call(15), call(45)])

    def test_522_then_525_then_wrong_date_zero_write(self):
        self.assertEqual(self.run_main([522, 525, '2026-12-15', '2026-12-15'], SystemExit), 4)
        self.assertIn('Source dates differ', str(self.failure))
        self.put.assert_not_called()

suite = unittest.TestSuite(ExtendedRetry(name) for name in [
    'test_persistent_522_three_attempts_no_write',
    'test_522_then_525_then_wrong_date_zero_write',
])
raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
```

以上只驗離線入口與 YAML 合約；正式環境 522/525 和櫃買錯日失敗分支未觀察。待美琴唯讀核對原文，未改 production。

## 第一段｜正式庫公開行情欄位抽樣（開發方實測）

交易日 2026-12-23；Supabase 的唯讀 SELECT server 時點 12/24 11:34:57.592126 台北。獨立官方同日報表讀回 11:35:44–11:36:58 台北。抽樣 13 筆／46 個數值欄位，逐欄比對 46/46 一致、0 差異；非全市場逐股認證、非新的 08:30 盤前驗收。樣本 TWSE 2330、TPEx 6488、大盤五鍵；值均為「庫內＝官方同日原值（或明列單位轉換）」。

| 表／鍵 | 對照欄位與單位 | 比對值 |
| --- | --- | --- |
| stock_daily TWSE 2330 | 開/高/低/收（元）、量（股）、金額（元） | 2125 / 2135 / 2060 / 2065 / 26016548 / 54299620135 |
| stock_daily TPEx 6488 | 同上 | 566 / 566 / 515 / 516 / 6597401 / 3536559750 |
| institutional_flows 2330 | 外資/投信/自營商淨額（股） | -3410843 / -66728 / 437845 |
| institutional_flows 6488 | 同上 | 471353 / 18000 / -346231 |
| margin_short 2330 | 融資餘額/融券餘額（張） | 27988 / 16 |
| margin_short 6488 | 同上 | 8025 / 0 |
| sbl_short_daily 2330 | 前餘額/賣出/還券/調整/餘額（股） | 12676514 / 0 / 61000 / 0 / 12615514 |
| sbl_short_daily 6488 | 同上 | 9992000 / 203000 / 19000 / 0 / 10176000 |
| market_daily 上市法人 institutional | 外資/投信/自營商淨額（元） | 10437493070 / -9511529290 / -5874529345 |
| market_daily 上櫃法人（全部有價證券） institutional | 同上 | -4418548486 / -924312545 / -838873323 |
| market_daily 上櫃法人（股票） institutional | 同上 | -4479632886 / -933342065 / -1008227155 |
| market_daily 加權指數 regular | 收盤/漲跌率/成交股數 | 37271.13 / -3.6112% / 11690813461 |
| market_daily 櫃買指數 regular | 收盤/漲跌率 | 289.94 / -4.63% |

加權指數官方漲跌 -1396.36 點，以前日收盤（37271.13+1396.36）為分母換算百分比至4位；櫃買採收盤行情表的 regular 指數 289.94（非報酬指數 540.52）。兩樣本借券信用空頭股數 16000/0 為融券 16/0 張 ×1000；借券餘額守恆一致（另做兩筆關係檢核，不重複計入46）。TPEx 個股法人初次逾時，正常有限重試後取得同日原文。不把 NULL 欄位（如 borrowed_balance、櫃買 volume、foreign_futures_net）視同0或驗收通過；參考價位演算法及其欄位本批未抽驗，另列未驗。本次 13 筆不代表所有證券、所有交易日、所有欄位完整。未寫庫/改程式/改排程。

### 報表來源及讀回指紋

同日官方公開報表 GET 成功原始回應 bytes 的 SHA256（非私人資料或金鑰；日後官方修訂可能改變雜湊，需重驗）。時間 UTC 2026-12-24，台北 +8。

| 報表 | 讀取 UTC | SHA256 |
| --- | --- | --- |
| [TWSE MI_INDEX](https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=20261223&type=ALLBUT0999&response=json) | 03:35:44 | `3e21f539f425b6e63cedb7e69ad89cf71ac8c46ebab6959a12919f5f16d44c2e` |
| [TPEx dailyQuotes](https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date=2026%2F12%2F23&response=json) | 03:35:48 | `74269cfcd99fa7176e946872cb924cff69208a0833e94c9466bf80799e234674` |
| [TWSE T86](https://www.twse.com.tw/rwd/zh/fund/T86?date=20261223&selectType=ALLBUT0999&response=json) | 03:35:47 | `aa799911f55d2833cbeed7c7b8f977a26d4df5f6ad2758c116428c61bbc5d450` |
| [TPEx dailyTrade](https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date=2026%2F12%2F23&id=&response=json) | 03:36:56 | `7eda1254b4914918db63996e831dd38b3ed7ea74c8f2881dff033fe8498ad2e3` |
| [TWSE MI_MARGN](https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date=20261223&selectType=ALL&response=json) | 03:36:04 | `58c53019fbe79f793bb29145fe75940ff7580a949a79218ea622b697875e0884` |
| [TPEx margin/balance](https://www.tpex.org.tw/www/zh-tw/margin/balance?date=2026%2F12%2F23&response=json) | 03:36:01 | `fa14cc96e962625eb2fa4f5db4b4066ae7938b56c3ebaeb88c2286e7b9759b91` |
| [TWSE TWT93U](https://www.twse.com.tw/rwd/zh/marginTrading/TWT93U?date=20261223&response=json) | 03:36:04 | `79bf0d4c0c1156102059d784c982cadf1e552d41c9069088dd2166defe219759` |
| [TPEx margin/sbl](https://www.tpex.org.tw/www/zh-tw/margin/sbl?date=2026%2F12%2F23&response=json) | 03:36:10 | `7bc6760765f42031b93fbeef2cdcbe629c86cacfdd61be8b0aba71a29ece43cf` |
| [TWSE BFI82U](https://www.twse.com.tw/rwd/zh/fund/BFI82U?date=20261223&dayDate=20261223&type=day&response=json) | 03:36:13 | `10a0f45c684b941db7672483f68fa1057671adf8527777af12cd35622139cdfb` |
| [TPEx summary 全證券](https://www.tpex.org.tw/www/zh-tw/insti/summary?type=Daily&prod=0&date=2026%2F12%2F23&response=json) | 03:36:29 | `48003e01673969b851c51b775714c033cf42a23d78dd2cc162ccfd7cd769aafc` |
| [TPEx summary 股票](https://www.tpex.org.tw/www/zh-tw/insti/summary?type=Daily&prod=1&date=2026%2F12%2F23&response=json) | 03:36:26 | `8c4ec746c8cc2077c3a623e01fd38984b72a0fb93377ad8ca1883ffda1814e1d` |
| [TWSE FMTQIK 月報（逐列115/12/23）](https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261201&response=json) | 03:36:31 | `a01250fcd93f1bf41d3c83c3750981f25bc21b49406d2a8e35317af81e1b6f65` |
| [TPEx indexSummary](https://www.tpex.org.tw/www/zh-tw/afterTrading/indexSummary?date=2026%2F12%2F23&response=json) | 03:36:58 | `988945d367eb84d6af2c179cb1e38580fcad8f06d6960d99a79ea563be108c06` |

46 = 行情12 + 個股法人6（外資不含外資自營商、投信、自營商買賣超股）+ 資券4 + 借券10 + 大盤法人9 + regular 5；所有查核均為實際數值而非填零或猜測。

## 12/24 起三段式接續與待批准

| 順序 | 內容 | 狀態／最小下一步 |
| --- | --- | --- |
| 1，降級前必備 | 異常分支離線模擬＋欄位抽樣 | 開發方 32/32、46/46 已通過；此文件供美琴唯讀獨立驗收。正式未觀察分支不冒稱已驗。 |
| 1，降級前必備 | Cboe VIX 風向球 | [PR #4](https://github.com/WINDEVA/tw-stock-control/pull/4) 規格層通過，官方歷史 CSV 確認列候選；12/25 後查其自動擷取、私有保存、公開最新值及衍生判斷授權與台北08:30時效，證據不足顯示未判定，不抓或寫正式庫。 |
| 1，降級前必備 | V1.1 交接、現有自動化及接續文件 | 本文件待美琴唯讀核對。既有 GitHub 日更/借券與 Repair 仍運作，12/25 盤前取證照常，12/28 文件及連接接續查核。不保證任何方案下的連接與任務額度；失效以同一 PR 證據／允許的唯讀公開資料備援。現有 Gmail 故障通知已驗讀信，自動診斷端到端仍未全面驗收，不以兩封已知故障重複開發。 |
| 2，分析品質 | 復盤統計，卡爾曼／前鼎4908 離線驗證 | 先以合法可得的歷史資料與簡單基準做樣本外比較；不得將日 K 反推為分時，防前視與存續偏誤、成本與風險。個人交易與成本不公開。 |
| 3，架構債 | 評估排程架構、來源日期、缺口、安全及資源 | 依觀測證據、影響、回退與最小修復排序，不直接修改正式架構。 |

**接續作業**：每交易日由小狂三核對原 schedule event、attempt、Run/Job/SHA、主/Repair 結論、來源日期、六類及五鍵、08:30 前證據；有異常即去識別通報。Muse 狂三分析，Muse 美琴獨立驗收與整合，使用者決策；工具不可用則標未驗與缺口。原 21:23/23:05 工作流、正式庫與權限不變。交接先結論、再需使用者批准事項。

**累積待批准**：本文件 PR 合併 main（僅文件，需美琴核對後使用者批准）；PR #4 風向球（先查 Cboe 權利/延遲再提接入方案，表／欄、回補、排程、部署、合併與寫庫未批准）；正式排程架構、其他歷史回補、新增權限仍待批准。 [PR #3](https://github.com/WINDEVA/tw-stock-control/pull/3) 已合併，勿重複。此 PR 不執行上述操作，不重跑正式工作流。
