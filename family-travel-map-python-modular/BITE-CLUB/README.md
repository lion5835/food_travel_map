# BITE CLUB 咬一口

NTU 課程專案：美食探索、串文、飯局及社群交流的 Python / NiceGUI 網頁原型。

## 本機啟動

建議 Python 3.11 或 3.12。解壓縮後進入含 main.py 的資料夾。

```bash
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell 請改用 .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

瀏覽器開啟 http://localhost:8788/food 。地圖及部分圖片需連網。若未設定 Google Places 金鑰，使用備援資料。可將 `.env.example` 複製為 `.env` 並填入自己的測試金鑰，再重啟程式。

## 模組

- `food_app.py`：主要介面及互動狀態。
- `food_places.py`：搜尋、標籤推薦及距離計算。
- `food_gmaps_import.py`：收藏資料解析。
- `food_solo_planner.py`、`food_meetup_planner.py`：一人及多人飯局規劃。
- `food_i18n.py`：語言處理。
- `assets/food_map.js`：地圖互動。
- `main.py` 及其餘模組：原旅行地圖與共用基礎，保留以維持依賴關係。

## 測試

安裝依賴後執行 `python -m unittest discover -v`。測試與網頁實際操作驗收不同。

## 目前限制

此為開發原型。部分資料為示範資料，社群資料主要存在頁面狀態；照片實際上傳、跨帳號同步、好友邀請後自動建群及持久化仍待整合。行程規劃目前採規則式運算。原旅行地圖的雲端設定已移除，不應連接私人正式資料庫。未配置獨立測試專案時，請勿使用原旅行地圖的雲端功能。此版本不適合直接公開部署；GitHub 儲存庫並不等於網站部署。

## 安全與協作

勿提交 `.env`、金鑰、OAuth 憑證、資料庫、私人媒體或虛擬環境。建議先建立 Private Repository。保留 OpenStreetMap attribution，並確認外部圖片與資料的使用權限。
