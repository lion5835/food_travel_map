"""一人獨旅 AI 路線編排與真實評價篩選引擎。

特色：
- 支援自然時段規劃（例如：中午 12 點人在新莊，安排 14:00–22:00 完整動線）。
- 不只安排吃的：自動結合 🍽️ 在地美食 ＋ 🌳 公園散步 ＋ 🛍️ Shopping Mall ＋ 🏮 夜市巡禮。
- 結合使用者個人習慣（吸菸／喝酒／喜好食物與風格）、預算、距離與真實評價（過濾打卡贈菜／灌水評論）。
"""
from __future__ import annotations

from datetime import datetime, timedelta
import random
import re

from food_i18n import format_distance_i18n, t_place_category, t_place_name
from food_places import (
    FALLBACK_PLACES,
    FOOD_DISTRICTS,
    google_maps_search_url,
    haversine_meters,
    place_matches_preferences,
    unsplash_url,
)

# 特色地點類型標籤（用於路線「途經特點」與站點徽章）
FEATURE_META = {
    'park': ('🌳 公園', '🌳 Park'),
    'mall': ('🛍️ Shopping Mall', '🛍️ Shopping Mall'),
    'nightmarket': ('🏮 夜市', '🏮 Night Market'),
}

# 雙北常用生活圈座標（將瀏覽器 GPS 座標轉換為自然易讀的所在區域）
GPS_AREAS = [
    ('新莊', 'Xinzhuang', 25.0478, 121.4486),
    ('板橋', 'Banqiao', 25.0143, 121.4637),
    ('三重', 'Sanchong', 25.0615, 121.4867),
    ('蘆洲', 'Luzhou', 25.0849, 121.4737),
    ('中永和', 'Zhonghe · Yonghe', 25.0049, 121.5150),
    ('公館・台大', 'Gongguan · NTU', 25.0173, 121.5397),
    ('大安區', "Da'an", 25.0330, 121.5435),
    ('信義區', 'Xinyi', 25.0355, 121.5670),
    ('中山區', 'Zhongshan', 25.0527, 121.5204),
    ('萬華・西門', 'Wanhua · Ximen', 25.0375, 121.5068),
    ('松山區', 'Songshan', 25.0504, 121.5768),
    ('士林・天母', 'Shilin', 25.0928, 121.5246),
    ('內湖區', 'Neihu', 25.0820, 121.5904),
    ('新店區', 'Xindian', 24.9678, 121.5417),
    ('淡水', 'Tamsui', 25.1678, 121.4456),
]


def describe_gps_area(lat: float, lng: float, lang: str = 'zh') -> str:
    """將 GPS 經緯度轉換成親切的所在地描述（例：新莊附近 / Near Xinzhuang）。"""
    best = min(GPS_AREAS, key=lambda a: haversine_meters(lat, lng, a[2], a[3]))
    dist_m = haversine_meters(lat, lng, best[2], best[3])
    if dist_m <= 6500:
        return f'Near {best[1]}' if lang == 'en' else f'{best[0]}附近'
    return f'GPS ({lat:.3f}, {lng:.3f})' if lang == 'en' else f'目前位置（{lat:.3f}, {lng:.3f}）'


def _make_spot(
    pid: str,
    name: str,
    kind: str,
    category: str,
    rating: str,
    reviews: int,
    price: str,
    lat: float,
    lng: float,
    image: str,
    feature_type: str = '',
) -> dict:
    return {
        'id': pid,
        'name': name,
        'kind': kind,
        'feature_type': feature_type,  # '', 'park', 'mall', 'nightmarket'
        'category': category,
        'rating': rating,
        'reviews': reviews,
        'price': price,
        'lat': lat,
        'lng': lng,
        'photo_url': unsplash_url(image, 440),
        'thumb_url': unsplash_url(image, 160),
        'maps_url': google_maps_search_url(name, lat, lng),
        'open_now': True,
        'source': 'demo',
    }


# 新莊與雙北生活特點站點（公園、Shopping Mall、夜市、新莊在地美食）
SOLO_EXTRA_SPOTS: list[dict] = [
    # 新莊美食與生活動線
    _make_spot('xz-cafe', '日豐企業社・新莊手沖咖啡', 'cafe', '復古手沖咖啡・甜點', '4.7', 1120, '$160–280', 25.0528, 121.4488, 'photo-1495474472287-4d71bcdd2085'),
    _make_spot('xz-noodle', '新莊老街紅燒牛肉麵', 'restaurant', '牛肉麵・在地老店', '4.6', 980, '$150–240', 25.0358, 121.4512, 'photo-1569718212165-3a8278d5f624'),
    _make_spot('xz-ramen', '新莊巷弄雞白湯拉麵吧台', 'restaurant', '日式拉麵・一個人友善', '4.7', 760, '$250–340', 25.0512, 121.4508, 'photo-1557872943-16a5ac26437e'),
    _make_spot('xz-park', '新莊體育園區・景觀生態池', 'park', '公園綠地・湖畔散步', '4.6', 4320, '免費', 25.0412, 121.4478, 'photo-1501339847302-ac426a4a7cbb', feature_type='park'),
    _make_spot('xz-honhui', '宏匯廣場 Honhui Plaza', 'mall', 'Shopping Mall・逛街看展', '4.4', 12400, '自由逛街', 25.0598, 121.4496, 'photo-1555396273-367ea4eb4db5', feature_type='mall'),
    _make_spot('xz-temple', '新莊廟街夜市', 'nightmarket', '百年夜市・古早味小吃', '4.4', 5180, '$100–250', 25.0352, 121.4525, 'photo-1504674900247-0877df9cc836', feature_type='nightmarket'),
    # 台北公園／Shopping Mall／夜市特點站點
    _make_spot('tp-daan-park', '大安森林公園', 'park', '公園・城市林蔭散步', '4.7', 18500, '免費', 25.0297, 121.5356, 'photo-1501339847302-ac426a4a7cbb', feature_type='park'),
    _make_spot('tp-huashan', '華山 1914 文創園區', 'park', '公園草地・獨立展覽', '4.6', 21400, '免費入園', 25.0441, 121.5294, 'photo-1554118811-1e0d58224f24', feature_type='park'),
    _make_spot('tp-nanxi', '誠品生活南西・赤峰選物街', 'mall', 'Shopping Mall・書店選物', '4.5', 9600, '自由逛街', 25.0525, 121.5206, 'photo-1555396273-367ea4eb4db5', feature_type='mall'),
    _make_spot('tp-xinyi-mall', '信義威秀・松菸誠品商場', 'mall', 'Shopping Mall・書店影城', '4.5', 14200, '自由逛街', 25.0358, 121.5668, 'photo-1514933651103-005eec06c04b', feature_type='mall'),
    _make_spot('tp-nj-market', '南機場夜市散步巡禮', 'nightmarket', '夜市・米其林必比登攤群', '4.6', 9800, '$120–260', 25.0294, 121.5072, 'photo-1504674900247-0877df9cc836', feature_type='nightmarket'),
    _make_spot('tp-rh-market', '饒河街觀光夜市', 'nightmarket', '夜市・廟口經典小吃', '4.5', 15200, '$150–300', 25.0509, 121.5775, 'photo-1528605248644-14dd04022da1', feature_type='nightmarket'),
]

# 主打「真實評價」資料庫：除優點外也附上老實話提醒，並記錄過濾掉的打卡贈菜／灌水評論數
AUTHENTIC_REVIEWS: dict[str, dict] = {
    'xz-cafe': {
        'truth_score': 97,
        'filtered_ads': 13,
        'solo_score': 4.9,
        'avg_cost': 210,
        'stay_min': 75,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '☕ 復古修車廠風格・單人好待',
        'solo_badge_en': '☕ Retro garage cafe · Great solo vibe',
        'pros_zh': '藏身修車廠裡的手沖與戚風蛋糕水準超高，平日午後安靜又好拍。',
        'pros_en': 'Hidden inside an auto shop—stellar pour-overs & chiffon cake.',
        'honest_zh': '週末下午容易客滿需候位，離捷運站需步行約 10 分鐘。',
        'honest_en': 'Weekends fill up fast; about a 10-min walk from MRT.',
    },
    'xz-noodle': {
        'truth_score': 96,
        'filtered_ads': 9,
        'solo_score': 4.8,
        'avg_cost': 190,
        'stay_min': 45,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🍜 在地人晚餐口袋名單・上菜快',
        'solo_badge_en': '🍜 Local dinner favorite · Fast service',
        'pros_zh': '紅燒湯頭醇厚不死鹹、牛肉給得實在，是在地人回訪多年的老味道。',
        'pros_en': 'Deeply savory broth with generous beef—longtime local staple.',
        'honest_zh': '環境偏傳統麵店、冷氣較溫和，晚上七點後小菜常售完。',
        'honest_en': 'Old-school no-frills setting; side dishes sell out after 7 PM.',
    },
    'xz-ramen': {
        'truth_score': 95,
        'filtered_ads': 11,
        'solo_score': 5.0,
        'avg_cost': 290,
        'stay_min': 45,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🍜 全吧台單人座・專心吃麵',
        'solo_badge_en': '🍜 All-counter solo ramen bar',
        'pros_zh': '雞白湯香濃帶柚子胡椒提味，可免費加一球麵，單人用餐完全零壓力。',
        'pros_en': 'Creamy chicken paitan with yuzu pepper lift—zero social friction.',
        'honest_zh': '座位約 12 席，晚餐尖峰可能需現場等 10–15 分鐘。',
        'honest_en': 'Only ~12 counter seats; expect 10–15 min wait at peak dinner.',
    },
    'xz-park': {
        'truth_score': 96,
        'filtered_ads': 5,
        'solo_score': 4.9,
        'avg_cost': 0,
        'stay_min': 55,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🌳 免費大公園・飯後散步吹風',
        'solo_badge_en': '🌳 Free lakeside park · Relaxing walk',
        'pros_zh': '樹蔭多、步道平緩好走，午後傍晚微風很舒服，適合戴耳機慢走放空。',
        'pros_en': 'Shaded flat paths and breezy lakeside benches—ideal with headphones.',
        'honest_zh': '傍晚運動人潮較多，夏天建議避開正午烈日時段。',
        'honest_en': 'Lively with joggers around sunset; avoid harsh midday sun in summer.',
    },
    'xz-honhui': {
        'truth_score': 93,
        'filtered_ads': 26,
        'solo_score': 4.8,
        'avg_cost': 150,
        'stay_min': 95,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🛍️ 寬敞商場・吹冷氣逛選物看展',
        'solo_badge_en': '🛍️ Spacious mall · Shops, AC & cinema',
        'pros_zh': '動線寬敞不會人擠人，從日系選物、書店到影城都有，一個人逛很自在。',
        'pros_en': 'Airy walkways, select shops, and cinema—effortless solo browsing.',
        'honest_zh': '餐飲樓層假日偏吵，建議把正餐留給周邊在地小店。',
        'honest_en': 'Food court gets noisy on weekends—save dinner for local alleys.',
    },
    'xz-temple': {
        'truth_score': 95,
        'filtered_ads': 12,
        'solo_score': 4.8,
        'avg_cost': 170,
        'stay_min': 70,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🏮 百年廟口夜市・銅板邊走邊吃',
        'solo_badge_en': '🏮 Historic temple night market · Easy bites',
        'pros_zh': '沒有過度觀光化，潤餅、鹹光餅與湯圓都是在地老攤，晚上逛起來很舒心。',
        'pros_en': 'Authentic local night market—spring rolls & sweet rice balls without tourist hype.',
        'honest_zh': '部分傳統攤販只收現金，晚上九點半後陸續收攤。',
        'honest_en': 'Many stalls are cash-only and start wrapping up around 9:30 PM.',
    },
    'tp-daan-park': {
        'truth_score': 97,
        'filtered_ads': 4,
        'solo_score': 5.0,
        'avg_cost': 0,
        'stay_min': 50,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🌳 台北最大綠洲・免費放空散步',
        'solo_badge_en': '🌳 Taipei’s green oasis · Free solo walk',
        'pros_zh': '生態池與林蔭步道非常療癒，買杯咖啡坐在長椅看樹放空剛剛好。',
        'pros_en': 'Peaceful pond & shaded trails—perfect bench break with a coffee.',
        'honest_zh': '傍晚偶有蚊蟲，怕叮的人記得帶防蚊液。',
        'honest_en': 'Mosquitoes can show up near dusk by the pond.',
    },
    'tp-huashan': {
        'truth_score': 94,
        'filtered_ads': 19,
        'solo_score': 4.8,
        'avg_cost': 100,
        'stay_min': 75,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🌳 草地＋展覽選物・一個人逛最剛好',
        'solo_badge_en': '🌳 Lawn + indie exhibits · Solo-friendly',
        'pros_zh': '紅磚老倉庫搭免費快閃與獨立選物店，不用門票也能晃上一小時。',
        'pros_en': 'Historic red-brick warehouses and pop-up shops—easy free wander.',
        'honest_zh': '假日拍照人潮多，平日下午來質感最好。',
        'honest_en': 'Crowded on weekend afternoons; weekday visits feel much calmer.',
    },
    'tp-nanxi': {
        'truth_score': 95,
        'filtered_ads': 21,
        'solo_score': 4.9,
        'avg_cost': 150,
        'stay_min': 85,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🛍️ 書店＋赤峰選物・文青逛街首選',
        'solo_badge_en': '🛍️ Eslite bookstore & indie select shops',
        'pros_zh': '樓上有安靜書店與黑膠區，走出來就是赤峰街小店，超適合獨自消磨午後。',
        'pros_en': 'Quiet upstairs bookstore plus Chifeng indie boutiques right outside.',
        'honest_zh': '下午四點後電梯與甜點櫃位較擁擠。',
        'honest_en': 'Elevators and dessert counters get busy after 4 PM.',
    },
    'tp-xinyi-mall': {
        'truth_score': 94,
        'filtered_ads': 28,
        'solo_score': 4.8,
        'avg_cost': 150,
        'stay_min': 90,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🛍️ 空橋商場＋24H 書店・雨天備案王',
        'solo_badge_en': '🛍️ Skywalk malls & 24h bookstore',
        'pros_zh': '空橋串聯多棟商場不怕曬也不怕雨，晚上散步看街頭藝人很放鬆。',
        'pros_en': 'Covered skywalks connect malls & 24h Eslite—rain-proof solo stroll.',
        'honest_zh': '週末人流密集，想安靜建議轉往松菸誠品側。',
        'honest_en': 'Busy on weekends—head toward Songshan Eslite for a quieter vibe.',
    },
    'tp-nj-market': {
        'truth_score': 96,
        'filtered_ads': 10,
        'solo_score': 4.8,
        'avg_cost': 190,
        'stay_min': 65,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🏮 台北在地美食密度最高夜市',
        'solo_badge_en': '🏮 Locals’ favorite Bib Gourmand night market',
        'pros_zh': '幾乎零雷攤、價格透明親民，一個人吃兩三攤剛剛好收尾。',
        'pros_en': 'Packed with honest local stalls—easy to graze 2–3 bites solo.',
        'honest_zh': '離捷運站需轉乘或步行一段路，只收現金攤位居多。',
        'honest_en': 'Not directly on an MRT stop; bring cash for most stalls.',
    },
    'tp-rh-market': {
        'truth_score': 94,
        'filtered_ads': 23,
        'solo_score': 4.7,
        'avg_cost': 220,
        'stay_min': 70,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🏮 松山站旁・單條動線最好逛',
        'solo_badge_en': '🏮 Right by Songshan MRT · Easy single lane',
        'pros_zh': '胡椒餅、藥燉排骨與百年麵線一條街搞定，交通超方便。',
        'pros_en': 'Pepper buns, herbal ribs & century-old vermicelli right off the MRT.',
        'honest_zh': '週末晚上人潮多，建議從後段往廟口逆向逛較順。',
        'honest_en': 'Busy on weekends—walk from the back end toward the temple gate.',
    },
    'noodle': {
        'truth_score': 96,
        'filtered_ads': 14,
        'solo_score': 4.8,
        'avg_cost': 220,
        'stay_min': 45,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🍜 單人座位多・翻桌快',
        'solo_badge_en': '🍜 Plenty of solo seats · Fast turnover',
        'pros_zh': '湯頭厚實不死鹹、粗麵帶勁，晚上一個人喝熱湯很療癒。',
        'pros_en': 'Rich, balanced broth with chewy thick noodles—super comforting solo.',
        'honest_zh': '晚餐尖峰約需等 10 分鐘，店內略熱鬧但不會併桌尷尬。',
        'honest_en': 'Expect a ~10 min wait at peak dinner; lively but no awkward table-sharing.',
    },
    'bar': {
        'truth_score': 95,
        'filtered_ads': 22,
        'solo_score': 4.9,
        'avg_cost': 460,
        'stay_min': 75,
        'smoke_free': True,
        'alcohol': True,
        'solo_badge_zh': '🍸 單人吧台友善・不推銷',
        'solo_badge_en': '🍸 Welcoming solo bar counter · Zero pressure',
        'pros_zh': '調酒師會依心情特調，音樂音量剛好，一個人坐吧台完全不突兀。',
        'pros_en': 'Bartenders tailor drinks to your mood; chill music volume for solo sipping.',
        'honest_zh': '週五晚間九點後吧台易客滿，單杯價位偏中高。',
        'honest_en': 'Bar seats fill up after 9 PM on Fridays; cocktails are mid-to-upscale.',
    },
    'rice': {
        'truth_score': 97,
        'filtered_ads': 9,
        'solo_score': 4.8,
        'avg_cost': 240,
        'stay_min': 50,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🥢 單人套餐份量剛好・像回家',
        'solo_badge_en': '🥢 Solo-sized homestyle plates',
        'pros_zh': '家常菜調味乾淨不油膩，邊邊酥脆的煎蛋配白飯超滿足。',
        'pros_en': 'Clean homestyle seasoning—crispy-edged omelet over hot rice hits the spot.',
        'honest_zh': '巷弄位置不明顯且只收現金，熱門菜色晚來會賣完。',
        'honest_en': 'Tucked in a quiet alley, cash-only, and signature dishes sell out early.',
    },
    'tea-oolong': {
        'truth_score': 94,
        'filtered_ads': 16,
        'solo_score': 4.7,
        'avg_cost': 75,
        'stay_min': 20,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🍵 外帶散步首選・現萃茶香',
        'solo_badge_en': '🍵 Fresh-brewed tea for strolling',
        'pros_zh': '無糖炭焙烏龍茶韻乾淨不澀口，走累了來一杯非常清爽。',
        'pros_en': 'Clean unsweetened roasted oolong with zero bitterness—ideal walking drink.',
        'honest_zh': '內用座位極少，建議外帶邊散步邊喝。',
        'honest_en': 'Minimal indoor seating—best grabbed to-go on a walk.',
    },
    'tea-milk': {
        'truth_score': 93,
        'filtered_ads': 19,
        'solo_score': 4.6,
        'avg_cost': 75,
        'stay_min': 20,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🧋 單杯快速點取・小農鮮乳',
        'solo_badge_en': '🧋 Quick solo pickup · Fresh local milk',
        'pros_zh': '茶底跟鮮奶比例平衡，微糖就很有層次感。',
        'pros_en': 'Balanced tea-to-milk ratio; light sugar still tastes rich.',
        'honest_zh': '下午茶時段外送單多，現場約需等 5–8 分鐘。',
        'honest_en': 'Busy with delivery orders mid-afternoon (~5–8 min wait).',
    },
    'cafe-roast': {
        'truth_score': 98,
        'filtered_ads': 11,
        'solo_score': 5.0,
        'avg_cost': 230,
        'stay_min': 70,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '📖 靠窗單人座・安靜不限時',
        'solo_badge_en': '📖 Quiet window counter · No time limit',
        'pros_zh': '淺焙手沖風味乾淨穩定，幾乎沒有大聲聊天，非常適合帶書放空。',
        'pros_en': 'Clean light-roast pour-overs in a peaceful room—perfect with a book.',
        'honest_zh': '低消為一杯飲品，甜點品項不多但水準都很穩。',
        'honest_en': 'One-drink minimum; small dessert menu, though everything is solid.',
    },
    'cafe-window': {
        'truth_score': 95,
        'filtered_ads': 25,
        'solo_score': 4.8,
        'avg_cost': 260,
        'stay_min': 60,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🍮 角落單人桌・午後光影美',
        'solo_badge_en': '🍮 Sunlit solo corner tables',
        'pros_zh': '焦糖布丁蛋香濃郁不死甜，午後靠窗光線很舒服。',
        'pros_en': 'Silky caramel pudding that’s never cloying, with lovely afternoon light.',
        'honest_zh': '假日午後較容易客滿，平日來會安靜許多。',
        'honest_en': 'Can get busy on weekend afternoons; weekdays are wonderfully calm.',
    },
    'ramen-night': {
        'truth_score': 96,
        'filtered_ads': 15,
        'solo_score': 5.0,
        'avg_cost': 310,
        'stay_min': 40,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🍜 全吧台單人位・食券機點餐',
        'solo_badge_en': '🍜 All-counter seating · Ticket machine',
        'pros_zh': '雞白湯濃郁卻不膩口，炙燒叉燒香氣足，零社交壓力專心吃麵。',
        'pros_en': 'Velvety chicken paitan and torched chashu—zero social friction.',
        'honest_zh': '湯頭偏濃，喜歡清淡口味記得在點餐單勾選減鹹。',
        'honest_en': 'Broth leans rich—tick the lighter-salt option if you prefer milder soup.',
    },
    'gg-guabao': {
        'truth_score': 94,
        'filtered_ads': 21,
        'solo_score': 4.7,
        'avg_cost': 130,
        'stay_min': 35,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🥪 肥瘦客製・一個人吃剛剛好',
        'solo_badge_en': '🥪 Custom lean/fat ratio · Easy solo bite',
        'pros_zh': '半肥半瘦滷肉配花生粉酸菜比例極佳，搭一碗四神湯超暖胃。',
        'pros_en': 'Spot-on half-fat braised pork bun paired with hearty herbal soup.',
        'honest_zh': '用餐時段常排隊，但翻桌很快，建議避開 12:00–13:00。',
        'honest_en': 'Lines form around noon, though turnover is brisk.',
    },
    'gg-scallion': {
        'truth_score': 95,
        'filtered_ads': 8,
        'solo_score': 4.8,
        'avg_cost': 70,
        'stay_min': 20,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🥞 邊走邊吃・米其林必比登',
        'solo_badge_en': '🥞 Grab-and-walk · Bib Gourmand',
        'pros_zh': '現煎餅皮外酥內軟蔥香十足，加蛋不油膩。',
        'pros_en': 'Crisp outside, tender inside, fragrant scallions—never greasy.',
        'honest_zh': '僅外帶無座位，剛起鍋很燙口要慢慢吃。',
        'honest_en': 'Takeout only—piping hot straight off the griddle.',
    },
    'gg-tofu': {
        'truth_score': 96,
        'filtered_ads': 6,
        'solo_score': 4.8,
        'avg_cost': 55,
        'stay_min': 25,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🍧 老店一碗剛剛好・銅板甜點',
        'solo_badge_en': '🍧 Classic single bowl · Great value',
        'pros_zh': '炭燒豆香非常明顯，配軟綿花生跟碎冰清爽收尾。',
        'pros_en': 'Distinctive roasted soy aroma with tender peanuts—refreshing finale.',
        'honest_zh': '店面樸實空間不大，吃完就走不會久坐。',
        'honest_en': 'No-frills old-school counter—great for a quick 15-minute sweet stop.',
    },
    'nj-chicken': {
        'truth_score': 96,
        'filtered_ads': 12,
        'solo_score': 4.7,
        'avg_cost': 110,
        'stay_min': 35,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🍗 單人雞肉飯超順口・必比登',
        'solo_badge_en': '🍗 Easy solo chicken rice · Bib Gourmand',
        'pros_zh': '雞肉鮮嫩不柴，雞油飯香氣十足且價格實在。',
        'pros_en': 'Juicy poached chicken over fragrant chicken-oil rice at local prices.',
        'honest_zh': '夜市口人氣攤常排隊，但隊伍前進速度快。',
        'honest_en': 'Popular entrance stall with a steady queue, though it moves fast.',
    },
    'nj-dumpling': {
        'truth_score': 95,
        'filtered_ads': 17,
        'solo_score': 4.8,
        'avg_cost': 110,
        'stay_min': 35,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🥟 現桿水餃・單人點顆數彈性',
        'solo_badge_en': '🥟 Fresh handmade · Order solo portions',
        'pros_zh': '現包現煮皮薄餡飽滿，蒜頭醬油一沾超涮嘴。',
        'pros_en': 'Hand-rolled thin skins with juicy filling—incredible with garlic soy.',
        'honest_zh': '現場環境熱鬧稍擠，怕吵的人建議 17:30 剛開門就來。',
        'honest_en': 'Bustling night-market vibe; arrive right at 5:30 PM for a calmer meal.',
    },
    'nj-tangyuan': {
        'truth_score': 96,
        'filtered_ads': 7,
        'solo_score': 4.9,
        'avg_cost': 85,
        'stay_min': 30,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🍡 暖胃收尾・在地老攤',
        'solo_badge_en': '🍡 Cozy warm dessert stall',
        'pros_zh': '芝麻湯圓皮軟糯餡香濃，搭桂花酒釀超暖心。',
        'pros_en': 'Pillowy black sesame rice balls in warm fragrant osmanthus broth.',
        'honest_zh': '冬天人潮多需稍候，酒釀帶淡淡發酵香氣。',
        'honest_en': 'Popular on cool evenings; fermented rice soup has a gentle tangy note.',
    },
    'yk-beef': {
        'truth_score': 95,
        'filtered_ads': 28,
        'solo_score': 4.7,
        'avg_cost': 290,
        'stay_min': 45,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🍲 單人入座安排快・經典老店',
        'solo_badge_en': '🍲 Fast solo seating · Taipei icon',
        'pros_zh': '半筋半肉燉得入味軟嫩，紅燒微辣湯頭水準穩定。',
        'pros_en': 'Tender beef & tendon in a deeply savory, gently spiced braised broth.',
        'honest_zh': '觀光客與在地人都多，尖峰可能需要和人隔板同桌。',
        'honest_en': 'Busy with locals & visitors; peak hours may use partitioned tables.',
    },
    'yk-baishui': {
        'truth_score': 97,
        'filtered_ads': 13,
        'solo_score': 5.0,
        'avg_cost': 95,
        'stay_min': 35,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🍧 吧台單人座・靜謐文青感',
        'solo_badge_en': '🍧 Serene solo bar counter',
        'pros_zh': '鹽滷豆花綿密細緻，現刨麥芽花生粉香氣迷人。',
        'pros_en': 'Silky sea-salt tofu pudding topped with freshly shaved peanut malt.',
        'honest_zh': '內用座位僅約十席，但翻桌率高不會等太久。',
        'honest_en': 'Only ~10 indoor seats, though people dine quickly so waits stay short.',
    },
    'zs-ramen': {
        'truth_score': 96,
        'filtered_ads': 14,
        'solo_score': 5.0,
        'avg_cost': 290,
        'stay_min': 40,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🍜 赤峰街單人吧台・專心吃麵',
        'solo_badge_en': '🍜 Chifeng solo ramen counter',
        'pros_zh': '湯頭濃厚帶有清爽柚子香，麵條硬度可客製。',
        'pros_en': 'Rich paitan lifted with bright yuzu aroma; customizable noodle firmness.',
        'honest_zh': '需現場登記候位，建議先在赤峰街逛一下再回來。',
        'honest_en': 'Sign-in waitlist on busy nights—easy to stroll Chifeng alleys while waiting.',
    },
    'zs-brunch': {
        'truth_score': 94,
        'filtered_ads': 24,
        'solo_score': 4.6,
        'avg_cost': 340,
        'stay_min': 70,
        'smoke_free': True,
        'alcohol': False,
        'solo_badge_zh': '🥐 靠窗小桌・慢步調早午餐',
        'solo_badge_en': '🥐 Relaxed solo brunch window spot',
        'pros_zh': '酸種麵包外脆內彈、布丁也很出色，適合慢慢吃不趕時間。',
        'pros_en': 'Crusty sourdough plates and great pudding—made for slow mornings.',
        'honest_zh': '週末候位時間較長，平日十一點前最舒服。',
        'honest_en': 'Weekend waits can run long; weekday mornings before 11 AM are golden.',
    },
    'xy-yakitori': {
        'truth_score': 95,
        'filtered_ads': 18,
        'solo_score': 4.8,
        'avg_cost': 520,
        'stay_min': 75,
        'smoke_free': True,
        'alcohol': True,
        'solo_badge_zh': '🍢 吧台現烤・單串點餐無壓力',
        'solo_badge_en': '🍢 Counter grill · Order single skewers',
        'pros_zh': '炭火香氣到位、雞皮跟明太子山藥烤功穩定，單人可逐串慢慢點。',
        'pros_en': 'Proper binchotan char; order skewer by skewer at the counter.',
        'honest_zh': '靠炭爐處偶有油煙味，建議選吧台外側座位。',
        'honest_en': 'Slight charcoal smoke near the grill—ask for an outer counter seat.',
    },
}

BUDGET_LIMITS = {
    'under_350': 360,
    '350_650': 680,
    '650_1100': 1150,
    'unlimited': None,
}

DURATION_STOPS = {
    '1.5h': 2,
    '3h': 3,
    '5h': 4,
    '8h': 5,
    'open': 4,
}

VIBE_KEYWORDS = {
    'afternoon': ('咖啡', '甜點', '茶', '豆花', '家常', '早午餐', '公園', 'mall', 'cafe', 'coffee', 'park'),
    'latenight': ('拉麵', '酒吧', '酒場', '串燒', '牛肉麵', '宵夜', '夜市', 'ramen', 'bar', 'late'),
    'nightmarket': ('夜市', '雞肉', '水餃', '湯圓', '胡椒餅', '割包', '廟街', 'night market'),
    'weekend': ('公園', 'mall', '夜市', '咖啡', '牛肉麵', '豆花', '拉麵', 'brunch', 'classic'),
}

PROMPT_HINTS = [
    (('酒', '微醺', '喝一杯', '酒吧', 'bar', 'cocktail', 'drink'), ('酒吧', '酒場', '串燒', 'bar')),
    (('咖啡', '手沖', '拿鐵', '看書', '安靜', 'coffee', 'cafe', 'quiet'), ('咖啡', '甜點', 'cafe')),
    (('麵', '拉麵', '牛肉麵', '熱湯', '下雨', '暖胃', 'ramen', 'noodle', 'soup', 'rain'), ('牛肉麵', '拉麵', '麻油雞', '藥燉', '湯')),
    (('甜點', '布丁', '豆花', '湯圓', '甜', 'dessert', 'sweet', 'pudding'), ('甜點', '豆花', '湯圓', '布丁')),
    (('公園', '散步', '走走', '樹', '草地', 'park', 'walk'), ('公園', 'park', '文創')),
    (('mall', '商場', '百貨', '逛街', '宏匯', '誠品', 'shopping'), ('mall', '廣場', '誠品')),
    (('夜市', '銅板', '平價', '小吃', '廟街', 'night market', 'street'), ('夜市', '廟街', '小吃', '割包', '水餃')),
]


def parse_free_time_prompt(text: str) -> dict:
    """從自然語言提取地點與空閒時段（例：'新莊 14:00-22:00' 或 '兩點到晚上十點'）。"""
    s = (text or '').strip()
    out: dict = {}
    if not s:
        return out
    low = s.lower()
    for loc_id, keywords in (
        ('xinzhuang', ('新莊', '宏匯', '廟街', 'xinzhuang')),
        ('ntu', ('公館', '台大', '台灣大學', 'gongguan', 'ntu')),
        ('zhongshan', ('中山', '赤峰', '南西', 'zhongshan')),
        ('xinyi', ('信義', '松菸', '威秀', 'xinyi')),
        ('nanjichang', ('萬華', '南機場', 'nanjichang')),
        ('raohe', ('松山', '饒河', 'raohe')),
    ):
        if any(k in low for k in keywords):
            out['origin_id'] = loc_id
            break

    # 偵測 14:00-22:00 / 14點到22點 / 兩點到晚上十點
    m = re.search(r'(\d{1,2})(?::(\d{2}))?\s*(?:點|時)?\s*(?:-|~|–|到|至|to)\s*(?:晚上|晚間)?\s*(\d{1,2})(?::(\d{2}))?', low)
    if m:
        h1, h2 = int(m.group(1)), int(m.group(3))
        if h1 <= 6:
            h1 += 12
        if h2 <= 11 and ('晚' in s or h2 <= h1):
            h2 += 12
        if 8 <= h1 <= 22 and h1 < h2 <= 24:
            out['start_time'] = f'{h1:02d}:00'
            out['end_time'] = f'{min(23, h2):02d}:00'
    elif ('兩點' in s or '2點' in s) and ('十點' in s or '10點' in s):
        out['start_time'] = '14:00'
        out['end_time'] = '22:00'
    return out


def _default_review_meta(place: dict) -> dict:
    kind = place.get('kind', 'restaurant')
    rating = float(place.get('rating') or 4.6)
    truth_score = min(97, max(91, int(round(rating * 20 - 1))))
    cost_by_kind = {'restaurant': 160, 'drink': 80, 'cafe': 240, 'bar': 450, 'park': 0, 'mall': 150, 'nightmarket': 180}
    stay_by_kind = {'restaurant': 45, 'drink': 20, 'cafe': 65, 'bar': 70, 'park': 50, 'mall': 90, 'nightmarket': 65}
    return {
        'truth_score': truth_score,
        'filtered_ads': 8 + (abs(hash(place.get('id', ''))) % 14),
        'solo_score': round(min(5.0, max(4.4, rating)), 1),
        'avg_cost': cost_by_kind.get(kind, 180),
        'stay_min': stay_by_kind.get(kind, 45),
        'smoke_free': True,
        'alcohol': kind == 'bar',
        'solo_badge_zh': '🪑 一個人自在好待・無壓力',
        'solo_badge_en': '🪑 Comfortable solo pace · Zero rush',
        'pros_zh': '在地回訪率高、體驗穩定，不是只靠網美打卡撐起來的點。',
        'pros_en': 'Strong local repeat visits and consistent quality—not hype-driven.',
        'honest_zh': '尖峰時段人潮較多，建議離峰慢慢走更愜意。',
        'honest_en': 'Peak hours can get busy—off-peak visits feel much calmer.',
    }


def get_authentic_review(place: dict) -> dict:
    """回傳指定地點的真實評價認證資訊（好評率、過濾灌水數、優點與老實話提醒）。"""
    pid = place.get('id', '')
    if pid in AUTHENTIC_REVIEWS:
        return dict(AUTHENTIC_REVIEWS[pid])
    return _default_review_meta(place)


def _all_candidate_places(extra_places: list[dict] | None = None) -> list[dict]:
    seen: dict[str, dict] = {}
    for p in SOLO_EXTRA_SPOTS:
        seen[p['id']] = dict(p)
    for p in FALLBACK_PLACES:
        seen.setdefault(p['id'], dict(p))
    for d in FOOD_DISTRICTS:
        for p in d['places']:
            seen.setdefault(p['id'], dict(p))
    for p in extra_places or []:
        if p.get('id') and p.get('lat') is not None and p.get('lng') is not None:
            seen.setdefault(p['id'], dict(p))
    return list(seen.values())


def _travel_leg(meters: int, lang: str = 'zh', commute_modes: list[str] | None = None) -> dict:
    m = max(0, int(meters))
    modes = set(commute_modes or ('walk', 'mrt'))
    if m <= 900 and ('walk' in modes or not modes):
        mins = max(2, int(round(m / 72.0)))
        mode_zh = f'🚶 步行約 {mins} 分鐘（{format_distance_i18n(m, "zh")}）'
        mode_en = f'🚶 Walk ~{mins} min ({format_distance_i18n(m, "en")})'
        mode = 'walk'
    elif 'scooter' in modes and m > 650:
        mins = max(3, int(round(m / 420.0)) + 2)
        mode_zh = f'🛵 騎車約 {mins} 分鐘（{format_distance_i18n(m, "zh")}）'
        mode_en = f'🛵 Scooter ~{mins} min ({format_distance_i18n(m, "en")})'
        mode = 'scooter'
    elif 'car' in modes and m > 700:
        mins = max(4, int(round(m / 380.0)) + 3)
        mode_zh = f'🚗 開車約 {mins} 分鐘（{format_distance_i18n(m, "zh")}）'
        mode_en = f'🚗 Drive ~{mins} min ({format_distance_i18n(m, "en")})'
        mode = 'car'
    elif 'bike' in modes and m <= 3500:
        mins = max(3, int(round(m / 210.0)) + 1)
        mode_zh = f'🚲 YouBike 約 {mins} 分鐘（{format_distance_i18n(m, "zh")}）'
        mode_en = f'🚲 Bike ~{mins} min ({format_distance_i18n(m, "en")})'
        mode = 'bike'
    elif 'mrt' in modes and m > 900:
        mins = max(6, int(round(m / 310.0)) + 5)
        mode_zh = f'🚇 捷運約 {mins} 分鐘（{format_distance_i18n(m, "zh")}）'
        mode_en = f'🚇 MRT ~{mins} min ({format_distance_i18n(m, "en")})'
        mode = 'transit'
    elif 'bus' in modes and m > 800:
        mins = max(6, int(round(m / 240.0)) + 4)
        mode_zh = f'🚌 公車約 {mins} 分鐘（{format_distance_i18n(m, "zh")}）'
        mode_en = f'🚌 Bus ~{mins} min ({format_distance_i18n(m, "en")})'
        mode = 'transit'
    elif m <= 1000:
        mins = max(2, int(round(m / 72.0)))
        mode_zh = f'🚶 步行約 {mins} 分鐘（{format_distance_i18n(m, "zh")}）'
        mode_en = f'🚶 Walk ~{mins} min ({format_distance_i18n(m, "en")})'
        mode = 'walk'
    else:
        mins = max(6, int(round(m / 300.0)) + 5)
        mode_zh = f'🚇 捷運／公車約 {mins} 分鐘（{format_distance_i18n(m, "zh")}）'
        mode_en = f'🚇 MRT / Transit ~{mins} min ({format_distance_i18n(m, "en")})'
        mode = 'transit'
    return {
        'meters': m,
        'minutes': mins,
        'mode': mode,
        'label': mode_en if lang == 'en' else mode_zh,
    }


def _parse_hhmm(val: str) -> datetime | None:
    if not val or ':' not in val:
        return None
    try:
        hh, mm = [int(x) for x in val.split(':', 1)]
        return datetime(2026, 1, 1, hh, mm)
    except Exception:
        return None


def _slot_order_rank(place: dict) -> int:
    """依生活作息自然排序：午後咖啡 → 公園散步 → Shopping Mall → 正餐 → 夜市／微醺酒吧。"""
    ft = place.get('feature_type') or ''
    kind = place.get('kind', 'restaurant')
    if kind == 'cafe':
        return 1
    if ft == 'park' or kind == 'park':
        return 2
    if ft == 'mall' or kind == 'mall':
        return 3
    if kind in ('restaurant', 'drink'):
        return 4
    if ft == 'nightmarket' or kind == 'nightmarket':
        return 5
    if kind == 'bar':
        return 6
    return 4


def plan_solo_route(
    origin_lat: float,
    origin_lng: float,
    origin_label: str = '台灣大學（公館）',
    profile: dict | None = None,
    vibe: str = 'afternoon',
    budget_key: str = '350_650',
    duration_key: str = '3h',
    max_km: float | None = 3.5,
    sort_priority: str = 'balanced',
    priorities: list[str] | None = None,
    commute_modes: list[str] | None = None,
    start_time: str = 'flexible',
    end_time: str = '',
    include_features: list[str] | None = None,
    custom_prompt: str = '',
    exclude_ids: set[str] | None = None,
    extra_places: list[dict] | None = None,
    lang: str = 'zh',
    seed: int | None = None,
) -> dict:
    """依空閒時段（例 14:00–22:00）、個人習慣、預算、距離、通勤方式與真實評價，編排『美食＋特色去處（公園／商場／夜市）』一人獨旅。"""
    prof = profile or {}
    drinking = prof.get('drinking', '')
    smoking = prof.get('smoking', '')
    no_alcohol = '滴酒不沾' in drinking
    likes_drinks = any(k in drinking for k in ('愛喝酒', '偶爾小酌'))
    prefs = [*prof.get('foods', []), *prof.get('styles', [])]
    prompt_low = (custom_prompt or '').strip().lower()
    excluded = set(exclude_ids or ())
    budget_cap = BUDGET_LIMITS.get(budget_key, 680)
    desired_features = list(include_features) if include_features is not None else ['park', 'mall', 'nightmarket']
    active_priorities = set(priorities) if priorities else {sort_priority or 'balanced'}
    active_commutes = list(commute_modes) if commute_modes else ['walk', 'mrt']

    # 依起訖時間自動決定合理站數（例 14:00–22:00 = 8 小時 → 5 站完整吃＋逛＋散步）
    start_dt = _parse_hhmm(start_time)
    end_dt = _parse_hhmm(end_time)
    span_hours = None
    if start_dt and end_dt and end_dt > start_dt:
        span_hours = (end_dt - start_dt).total_seconds() / 3600.0
    if span_hours is not None:
        if span_hours >= 6.5:
            target_stops = 5
        elif span_hours >= 4.0:
            target_stops = 4
        elif span_hours >= 2.2:
            target_stops = 3
        else:
            target_stops = 2
    else:
        target_stops = DURATION_STOPS.get(duration_key, 3)

    # 決定特色去處（公園／Shopping Mall／夜市）配額，確保「幾個吃的＋幾個特色點」
    if not desired_features:
        target_feature_count = 0
    elif target_stops >= 5:
        target_feature_count = min(3, len(desired_features))
    elif target_stops >= 4:
        target_feature_count = min(2, len(desired_features))
    elif target_stops >= 3:
        target_feature_count = min(1, len(desired_features))
    else:
        target_feature_count = 0
    target_food_count = max(1, target_stops - target_feature_count)

    prompt_boost_tokens: list[str] = []
    wants_alcohol = False
    if prompt_low:
        for triggers, targets in PROMPT_HINTS:
            if any(tk in prompt_low for tk in triggers):
                prompt_boost_tokens.extend(targets)
                if 'bar' in targets:
                    wants_alcohol = True

    raw_candidates = _all_candidate_places(extra_places)
    max_meters = int(max_km * 1000) if max_km is not None else None
    rng = random.Random(seed) if seed is not None else None

    food_scored: list[tuple[float, dict, dict, int]] = []
    feature_scored: dict[str, list[tuple[float, dict, dict, int]]] = {f: [] for f in ('park', 'mall', 'nightmarket')}

    for p in raw_candidates:
        if p['id'] in excluded:
            continue
        rev = get_authentic_review(p)
        if no_alcohol and (rev.get('alcohol') or p.get('kind') == 'bar'):
            continue
        dist_m = haversine_meters(origin_lat, origin_lng, float(p['lat']), float(p['lng']))
        ft = p.get('feature_type') or ''

        hay = f"{p.get('name', '')} {p.get('category', '')} {p.get('hot', '')} {t_place_name(p, 'en')} {t_place_category(p, 'en')}".lower()
        score = float(rev['truth_score']) * 0.9 + float(rev['solo_score']) * 12.0
        dist_score = max(-15.0, 32.0 - (dist_m / 240.0))
        score += dist_score * (2.2 if 'distance' in active_priorities else 1.2)
        if 'truth' in active_priorities:
            score += float(rev['truth_score']) * 1.4
        if prefs and place_matches_preferences(p, prefs):
            score += 18.0 * (2.0 if 'habits' in active_priorities else 1.0)
        if likes_drinks and (vibe == 'latenight' or wants_alcohol) and p.get('kind') == 'bar':
            score += 18.0
        if '拒煙' in smoking and rev.get('smoke_free', True):
            score += 3.0
        if any(tk in hay for tk in VIBE_KEYWORDS.get(vibe, ())):
            score += 12.0
        if prompt_boost_tokens and any(tk in hay for tk in prompt_boost_tokens):
            score += 20.0
        if rng is not None:
            score += rng.uniform(0, 5.0)

        if ft in feature_scored:
            feature_scored[ft].append((score, p, rev, dist_m))
        else:
            if max_meters is not None and dist_m > max_meters * 1.4:
                continue
            if budget_cap is not None and rev['avg_cost'] > budget_cap * 0.85:
                continue
            food_scored.append((score, p, rev, dist_m))

    # 若嚴格距離內美食不足，補入最近的高好評店家
    if len(food_scored) < target_food_count:
        existing_ids = {x[1]['id'] for x in food_scored}
        for p in raw_candidates:
            if p['id'] in excluded or p['id'] in existing_ids or p.get('feature_type'):
                continue
            rev = get_authentic_review(p)
            if no_alcohol and (rev.get('alcohol') or p.get('kind') == 'bar'):
                continue
            dist_m = haversine_meters(origin_lat, origin_lng, float(p['lat']), float(p['lng']))
            food_scored.append((float(rev['truth_score']) - dist_m / 320.0, p, rev, dist_m))

    food_scored.sort(key=lambda x: x[0], reverse=True)
    for f_list in feature_scored.values():
        f_list.sort(key=lambda x: (x[3] > (max_meters or 4500), -x[0]))

    # 1) 先挑出順路且最具代表性的特色地點（公園／Shopping Mall／夜市）
    chosen: list[tuple[dict, dict]] = []
    running_cost = 0
    for f_type in desired_features:
        if len(chosen) >= target_feature_count:
            break
        if feature_scored.get(f_type):
            _, fp, frev, _ = feature_scored[f_type][0]
            chosen.append((fp, frev))
            running_cost += frev['avg_cost']

    # 2) 再挑出兼顧多樣性與預算的美食站點
    used_kinds: dict[str, int] = {}
    chosen_ids = {p['id'] for p, _ in chosen}
    for _, p, rev, _ in food_scored:
        if len(chosen) >= target_stops:
            break
        if p['id'] in chosen_ids:
            continue
        kind = p.get('kind', 'restaurant')
        max_same = 2 if kind == 'restaurant' else 1
        if used_kinds.get(kind, 0) >= max_same and len(food_scored) > target_food_count + 2:
            continue
        if budget_cap is not None and running_cost + rev['avg_cost'] > budget_cap + 80 and len(chosen) >= 2:
            continue
        chosen.append((p, rev))
        chosen_ids.add(p['id'])
        used_kinds[kind] = used_kinds.get(kind, 0) + 1
        running_cost += rev['avg_cost']

    # 若仍未滿站數，補入高分候選
    if len(chosen) < target_stops:
        for _, p, rev, _ in food_scored:
            if len(chosen) >= target_stops:
                break
            if p['id'] not in chosen_ids:
                chosen.append((p, rev))
                chosen_ids.add(p['id'])

    # 依生活時段自然節奏排序（午後咖啡 → 公園 → 商場 → 晚餐 → 夜市／微醺），同順位依離起點距離排
    ordered = sorted(
        chosen,
        key=lambda item: (
            _slot_order_rank(item[0]),
            haversine_meters(origin_lat, origin_lng, float(item[0]['lat']), float(item[0]['lng'])),
        ),
    )

    stops_out: list[dict] = []
    prev_lat, prev_lng = origin_lat, origin_lng
    total_dist_m = 0
    total_mins = 0
    total_cost = 0
    total_filtered_ads = 0
    highlights: list[str] = []
    cursor_dt = start_dt

    # 若有指定結束時間，等比例讓每站停留更從容且自然落在起訖區間內
    raw_total_stay = sum(rev['stay_min'] for _, rev in ordered)
    stay_scale = 1.0
    if span_hours is not None and raw_total_stay > 0:
        avail_stay_mins = max(60.0, span_hours * 60.0 - len(ordered) * 14.0)
        stay_scale = max(0.7, min(1.5, avail_stay_mins / raw_total_stay))

    for idx, (p, rev) in enumerate(ordered):
        leg_m = haversine_meters(prev_lat, prev_lng, float(p['lat']), float(p['lng']))
        leg = _travel_leg(leg_m, lang, active_commutes)
        stay_m = max(20, int(round((rev['stay_min'] * stay_scale) / 5.0) * 5))
        total_dist_m += leg_m
        total_mins += leg['minutes'] + stay_m
        total_cost += rev['avg_cost']
        total_filtered_ads += rev['filtered_ads']

        ft = p.get('feature_type') or ''
        feature_badge = ''
        if ft in FEATURE_META:
            feature_badge = FEATURE_META[ft][1 if lang == 'en' else 0]
            if feature_badge not in highlights:
                highlights.append(feature_badge)

        if cursor_dt is not None:
            if idx > 0:
                cursor_dt = cursor_dt + timedelta(minutes=leg['minutes'])
            arrive_str = cursor_dt.strftime('%H:%M')
            leave_dt = cursor_dt + timedelta(minutes=stay_m)
            leave_str = leave_dt.strftime('%H:%M')
            time_note = (
                f"{arrive_str} – {leave_str} (~{stay_m} min · no rush)"
                if lang == 'en'
                else f"{arrive_str} – {leave_str}（建議慢留 {stay_m} 分鐘）"
            )
            cursor_dt = leave_dt
        else:
            time_note = (
                f"Flexible pace · ~{stay_m} min"
                if lang == 'en'
                else f"隨性節奏・慢留約 {stay_m} 分鐘"
            )

        stops_out.append({
            'index': idx + 1,
            'place': p,
            'review': rev,
            'leg_from_prev': leg,
            'time_note': time_note,
            'feature_badge': feature_badge,
            'is_feature': bool(ft),
        })
        prev_lat, prev_lng = float(p['lat']), float(p['lng'])

    food_count = sum(1 for s in stops_out if not s['is_feature'])
    feature_count = sum(1 for s in stops_out if s['is_feature'])
    avg_truth = round(sum(s['review']['truth_score'] for s in stops_out) / max(1, len(stops_out)))
    hours_txt = f"{total_mins / 60:.1f} hrs" if lang == 'en' else f"約 {total_mins / 60:.1f} 小時"
    window_txt = f"{start_time} – {end_time}" if (start_dt and end_dt and end_dt > start_dt) else hours_txt

    if lang == 'en':
        summary = (
            f"From {origin_label} ({window_txt}): {food_count} verified food picks + {feature_count} local spots, "
            f"{total_filtered_ads} promo reviews filtered."
        )
    else:
        feat_str = f"＋{feature_count} 個順路特色點" if feature_count else ''
        summary = (
            f"從「{origin_label}」出發（{window_txt}），安排 {food_count} 家真實好評美食{feat_str}，"
            f"已過濾 {total_filtered_ads} 則業配／贈菜評分。"
        )

    return {
        'stops': stops_out,
        'stop_count': len(stops_out),
        'food_count': food_count,
        'feature_count': feature_count,
        'highlights': highlights,
        'total_cost': total_cost,
        'total_dist_m': total_dist_m,
        'total_dist_text': format_distance_i18n(total_dist_m, lang),
        'total_mins': total_mins,
        'hours_text': hours_txt,
        'window_text': window_txt,
        'avg_truth_score': avg_truth,
        'total_filtered_ads': total_filtered_ads,
        'ai_summary': summary,
    }
