# 台股實戰總控台 V1

React 18 ES modules / GitHub Pages / Supabase Data API. 無需本機編譯。此版本為線上唯讀原型，非即時交易服務。

1. Supabase SQL Editor 執行 supabase/migrations/001_initial.sql。
2. GitHub Settings → Pages → Deploy from a branch → main → / (root) → Save。
3. 開啟 Pages 網址，在設定輸入自己的 Project URL 與 publishable key（或 legacy anon key）。禁止 secret/service_role/資料庫密碼。
4. 更新並檢查每張資料卡的日期與來源。空表只會顯示未取得。

公開市場資料可匿名讀取；個人資料由 RLS 限制，V1 前端尚未實作登入、個人交易或資料寫入。勿在公開 repo 提交持股或金鑰。尚未實作資料擷取排程、支撐壓力計算器、完整離線模式、即時行情；React CDN 需網路。PWA 安裝需實機驗證。
