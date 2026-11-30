# 家庭旅行地圖｜NiceGUI + Firestore REST API

本版由 NiceGUI 地圖修正版延伸，保留 Google Maps 與本機 SQLite，新增獨立的雲端模式。原站及資料庫規則未部署、未修改。預設啟動為本機模式；雲端模式登入後直接讀寫原站 `places`，不是測試資料庫。請先備份正式資料，開發時不要在正式雲端模式測試刪除。

## 安裝與啟動（Mac）

解壓縮後用 VS Code 的 File → Open Folder 開啟含 main.py 的資料夾。建議 Python 3.11/3.12。停止原本使用 8788 的伺服器（Ctrl+C）。在終端機逐行執行：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Chrome 開啟 http://localhost:8788（不要使用 VS Code 內嵌預覽）。每次重開只需啟用虛擬環境並執行 main.py。修改後 Cmd+S，Ctrl+C，再執行 python main.py；Cmd+J 隱藏終端機。既有本機資料要移轉時，停止舊伺服器後自行備份並複製舊 `data/` 至新版；ZIP 不含旅行資料。不要同時執行兩版。

## 使用模式

- 本機獨立版：SQLite；照片、影片在 data/media；不向正式站寫入。
- Google 登入／匯入副本：原有唯讀匯入（JavaScript Firebase SDK），複製至 SQLite，不會自動上傳本機資料。
- 雲端共享模式：點右上角按鈕、閱讀警告、登入已授權的 Google 帳號。Python 使用 Firebase ID Token 呼叫 Firestore REST API，讀取同一個 `places` 集合。新增、修改、刪除均直接影響原站與其他成員。返回本機會登出雲端登入，重新整理頁面後預設回本機模式。沒有自動合併或搬移本機資料。
- 雲端資料每 15 秒輪詢一次（完整集合，網路時間另計）；亦可按「更新雲端資料」。不是即時推播，可能增加 Firestore 讀取量，請留意配額；不使用時返回本機模式。若顯示連線異常，資料可能已過時。
- 編輯與刪除使用 updateTime 前置條件；如資料已被別人更新，重新整理並重新開啟編輯視窗，不會無聲覆蓋新版。
- 雲端模式可顯示原本 R2 照片及影片網址、修改 YouTube 連結；目前不支援新增 R2 媒體，故隱藏本機媒體上傳欄。移除媒體連結或刪除景點不會刪除 R2 實體檔案。既有媒體網址須仍有效才能觀看。

## 權限及疑難排解

登入帳號必須符合目前 Firebase 專案實際部署的 Firestore 安全規則；原始規則要求已驗證 email 與家庭白名單。GitHub 協作者權限不等於 Firebase 存取權。由管理者確認 Firebase Authentication Google provider、Authorized domains 包含 localhost，以及 Firestore 已啟用。403 代表可能未授權；401 請重新登入；412 或版本衝突請重開景點。Google Maps 授權問題請使用 Chrome 開啟 localhost 並看 Console，管理者確認 API 金鑰允許 localhost。不要停用安全規則或金鑰限制。

本版不需要 firebase-admin 或 service account；HTTP 使用 Python 標準函式庫 urllib。Token 從瀏覽器取得，僅用於當次請求，不寫入 SQLite 或 GitHub。請勿分享 token、私人憑證、data/ 或 .venv/。本版僅供本機可信任環境使用，不能直接開放到網際網路；正式部署須另行處理登入、媒體存取、HTTPS 與權限等。

## 開發及測試

見《協作說明.md》。執行 `python -m unittest test_core test_firestore_rest`（使用模擬 HTTP，不會連線正式資料庫）。本版已通過六項單元測試、Python 與 JavaScript 語法檢查；尚未實際啟動 NiceGUI 或驗證 Google 登入、正式 Firestore 讀寫。建議先在獨立 Firebase 測試專案驗證，正式環境先只讀，經管理者同意後再測試寫入。若改用測試專案，須在 config.py 更換完整 FIREBASE 用戶端設定，並由管理者建立相應登入和安全規則；Google Maps 設定可保持不變。

官方文件：https://firebase.google.com/docs/firestore/use-rest-api?hl=zh-TW
