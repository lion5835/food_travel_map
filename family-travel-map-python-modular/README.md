# 家庭旅行地圖｜Python 模組化版

從 family-travel-map-firestore-rest 延伸。保留 Google Maps 16 組 Map ID、回憶／規劃／旅途、地圖／衛星切換、街景、手動定位、景點清單與表單。本機模式仍使用 SQLite；雲端模式使用原站 Firestore places。原站與資料庫規則沒有修改或部署。

## Mac 安裝

解壓縮後，VS Code → File → Open Folder，選擇含 main.py 的目錄。建議 Python 3.11/3.12。先停止舊版伺服器（Ctrl+C）。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

用 Chrome 開啟 http://localhost:8788（不要用 VS Code 內嵌瀏覽器）。本機模式不需要 OAuth 設定。舊版 data/ 可在備份並停止兩版後自行複製到新目錄；本 ZIP 無任何私人旅行資料。修改 Python 後 Cmd+S、Ctrl+C、再執行 python main.py。Cmd+J 隱藏終端機。

## Google OAuth 設定（雲端及唯讀匯入才需要）

1. 請原 Firebase 專案管理員登入 https://console.cloud.google.com/auth/clients ，確認選擇與 config.py 的 FIREBASE 相對應的專案。Google Auth Platform 設定品牌及受眾；若為 External / Testing，將獲授權的 Google 帳號加入測試使用者。
2. 建立 OAuth client，類型 Web application；Authorized redirect URI 填 **http://localhost:8788/oauth/callback**（完全一致）。不需修改原站 OAuth client。請管理員確認 Firebase Google provider 可接受此 OAuth client；若使用另一個 client，需依 Firebase 專案的 provider 設定確認允許的用戶端 ID，勿覆蓋原站憑證。
3. Firebase Console → Authentication → Settings → Authorized domains，確認 localhost 已授權；Google 登入 provider 已啟用。勿降低既有 Firestore 安全規則。
4. 在終端機 `cp .env.example .env`，用 VS Code 開啟 .env，填入自己的 GOOGLE_OAUTH_CLIENT_ID 及 GOOGLE_OAUTH_CLIENT_SECRET。勿提交 .env 或把秘密貼到聊天、截圖或 GitHub。各協作者需要自己的獲准設定；如不能取得憑證，請只用本機模式。OAuth 測試使用者與 Firebase 白名單是兩種不同權限。
5. 重啟伺服器，點雲端共享模式或唯讀匯入；閱讀警告後登入。Python 使用 authorization code + PKCE、state 與 cookie 綁定，交換 Firebase ID Token；憑證僅存在伺服器記憶體，刷新 token 由 Python 處理，session 最長 12 小時。返回本機會清除 session；重新整理預設回本機（登入回呼的一次性模式除外）。

若登入失敗：確認 client 類型、回呼 URI、測試使用者、Firebase provider / client ID、Web API key 權限與 localhost 授權。Google Maps 錯誤請查看 Chrome Console；金鑰可透過 .env 的 GOOGLE_MAPS_KEY 覆蓋，不要取消網域限制。

## 資料與媒體

- 本機：SQLite、data/media；不寫入正式站。
- 唯讀匯入：Python REST GET 讀取原站 places，複製到本機，保留原媒體連結，不回寫；重複來源 ID 不再匯入。
- 雲端：Python REST GET/POST/PATCH/DELETE，使用使用者 ID Token，受原 Firestore rules 控制；15 秒輪詢、可手動更新；更新及刪除帶 updateTime 條件。正式寫入會影響所有家庭成員，請先備份且在獨立測試專案驗證。
- R2：選擇媒體後先存本機，按儲存時 Python 向原站 https://family-travel-map.pages.dev/api/upload-url 取得限時 PUT URL，再由 Python 上傳 R2，最後儲存 HTTPS 媒體連結到 Firestore。沿用既有後端授權，不須 R2 私密金鑰。照片長邊 1600px、WebP；原始照片最多 30 MB，影片最多 200 MB。需原站 API 可用、白名單授權及 R2 正常。若使用獨立測試 Firebase，原站簽名服務通常會拒絕不同專案 token；請勿拿正式 R2 測試，須另建測試簽名服務並在 cloud_media.py 修改 SIGN_URL。
- 刪除景點或移除媒體只移除資料庫連結，不刪除 R2 實體。R2 上傳成功但 Firestore 儲存失敗或放棄重試可能產生孤兒檔；目前沒有自動清除。媒體網址持有人可能可直接觀看。大影片經 Python 本機伺服器暫存，上傳時間較久。

## 測試與限制

`python -m unittest test_core test_firestore_rest test_python_integrations`：離線測試，不會請求正式服務。本次 10 項測試及 Python/JS 語法檢查通過；製作環境無 NiceGUI，未執行完整瀏覽器測試或真實 Google OAuth / Firestore / R2。此為 localhost 開發版，不可直接公開網際網路（本機資料、媒體未設公開伺服器級存取控制）。正式部署需要 HTTPS、session 與媒體權限、持久儲存、OAuth 憑證管理及 WebSocket 支援。原 Cloudflare Pages 靜態部署腳本不適用。

官方參考：
- https://developers.google.com/identity/protocols/oauth2/web-server
- https://firebase.google.com/docs/reference/rest/auth/
- https://firebase.google.com/docs/firestore/use-rest-api

詳見《協作說明.md》。
