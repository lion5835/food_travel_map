# 使用獨立測試專案；不包含原家庭地圖的雲端設定。
import os
from dotenv import load_dotenv
load_dotenv()
MAP_KEY = os.getenv('GOOGLE_MAPS_KEY', '')
MAP_IDS = {k: os.getenv('GOOGLE_MAP_ID_' + k, '') for k in ['0000', '1111', '0001', '0010', '0011', '0100', '0101', '0110', '0111', '1000', '1001', '1010', '1011', '1100', '1101', '1110']}
FIREBASE = {k: os.getenv(v, '') for k, v in {'apiKey':'FIREBASE_API_KEY','authDomain':'FIREBASE_AUTH_DOMAIN','projectId':'FIREBASE_PROJECT_ID','messagingSenderId':'FIREBASE_SENDER_ID','appId':'FIREBASE_APP_ID'}.items()}
PRESETS = {"回憶": "0000", "規劃": "0111", "旅途": "1111"}
LAYERS = ["道路名稱", "城市・區域名", "車站・機場", "公園・景點名"]
STATUS = {"visited": "已去過", "wishlist": "想去", "planning": "計畫中"}
COLORS = {"visited": "#37B87C", "wishlist": "#C9C2B4", "planning": "#FFD335"}
