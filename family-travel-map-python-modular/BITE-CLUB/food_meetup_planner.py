"""多人飯局「人數優先 → 1～2 站精簡行程」推薦引擎。

與「一人獨旅」的 4～5 站長路線不同，多人飯局核心在於：
1. 先決定人數規模（2–3 人小桌、4–6 人黃金飯局、7–10 人熱鬧大桌），依人數挑選真正好坐、好點菜的店型。
2. 行程刻意精簡為 1 站（單站主局，80% 最常見）或 2 站（主餐＋輕鬆續攤）。
"""
from __future__ import annotations

import math

from food_places import FALLBACK_PLACES, FOOD_DISTRICTS, google_maps_search_url

GROUP_TIERS: dict[str, dict] = {
    'small': {
        'key': 'small',
        'min_p': 2,
        'max_p': 3,
        'default_limit': 3,
        'emoji': '🪑',
        'range_zh': '2–3 人',
        'range_en': '2–3 ppl',
        'label_zh': '小桌深聊',
        'label_en': 'Cozy Table',
        'tip_zh': '好聊天不冷場，適合吧台拉麵、質感小店或安靜咖啡甜點。',
        'tip_en': 'Easy conversation—great for ramen counters, intimate bistros, or cozy cafes.',
        'seating_zh': '吧台 / 2–4 人小桌',
        'seating_en': 'Counter / 2–4 seat table',
    },
    'medium': {
        'key': 'medium',
        'min_p': 4,
        'max_p': 6,
        'default_limit': 5,
        'emoji': '🍻',
        'range_zh': '4–6 人',
        'range_en': '4–6 ppl',
        'label_zh': '黃金飯局',
        'label_en': 'Sweet Spot',
        'tip_zh': '最容易成團！適合分食串燒、居酒屋、火鍋或招牌合菜，點餐最豐富。',
        'tip_en': 'Easiest size to fill—ideal for yakitori, izakaya sharing plates, or hotpot.',
        'seating_zh': '一般方桌 / 共享大桌',
        'seating_en': 'Standard sharing table',
    },
    'large': {
        'key': 'large',
        'min_p': 7,
        'max_p': 12,
        'default_limit': 8,
        'emoji': '🎉',
        'range_zh': '7–10 人',
        'range_en': '7–10 ppl',
        'label_zh': '熱鬧大桌',
        'label_en': 'Big Feast',
        'tip_zh': '建議優先選可訂大桌／包廂的熱炒、燒肉或分食友善餐廳，避免拆桌。',
        'tip_en': 'Best for round-table stir-fry, BBQ, or big-group spots with reservations.',
        'seating_zh': '圓桌 / 併桌 / 包廂',
        'seating_en': 'Round table / Private room',
    },
}

# 飯局精選主餐與續攤候選池（內建人數適配度與真實口碑亮點）
MEETUP_VENUES: list[dict] = [
    {
        'id': 'mv-yakitori-xy',
        'name': '炭火小町・信義',
        'name_en': 'Sumibi Komachi · Xinyi',
        'area': '信義',
        'role': 'main',
        'kinds': ['串燒', '酒吧小食', '日式料理'],
        'tiers': ['small', 'medium', 'large'],
        'budget': '$300–600',
        'rating': '4.7',
        'lat': 25.0365,
        'lng': 121.5642,
        'fit_zh': '備長炭串燒好分食，4–8 人併桌不擁擠',
        'fit_en': 'Charcoal skewers built for sharing; easy seating for 4–8',
    },
    {
        'id': 'mv-izakaya-daan',
        'name': '夜色串烤居酒屋・大安',
        'name_en': 'Night Glow Izakaya · Da’an',
        'area': '大安',
        'role': 'main',
        'kinds': ['串燒', '日式料理', '酒吧小食'],
        'tiers': ['medium', 'large'],
        'budget': '$600 以上',
        'rating': '4.8',
        'lat': 25.0332,
        'lng': 121.5458,
        'fit_zh': '半開放包廂設計，聊天不怕太吵，適合下班聚餐',
        'fit_en': 'Semi-private booths keep conversation lively without shouting',
    },
    {
        'id': 'mv-stirfry-zs',
        'name': '阿旺鮮炒百元熱炒・中山',
        'name_en': 'A-Wang Wok Stir-Fry · Zhongshan',
        'area': '中山',
        'role': 'main',
        'kinds': ['熱炒', '台式小吃'],
        'tiers': ['medium', 'large'],
        'budget': '$300–600',
        'rating': '4.6',
        'lat': 25.0518,
        'lng': 121.5255,
        'fit_zh': '圓桌大位超適合多人點滿整桌、人均分攤超划算',
        'fit_en': 'Big round tables made for ordering 8+ dishes to split cheaply',
    },
    {
        'id': 'mv-hotpot-xy',
        'name': '暖爐鴛鴦麻辣鍋・信義',
        'name_en': 'Warm Hearth Mala Hotpot · Xinyi',
        'area': '信義',
        'role': 'main',
        'kinds': ['火鍋'],
        'tiers': ['medium', 'large'],
        'budget': '$600 以上',
        'rating': '4.7',
        'lat': 25.0351,
        'lng': 121.5668,
        'fit_zh': '大鍋雙湯底照顧不吃辣的飯友，4–10 人最對味',
        'fit_en': 'Split broth keeps spicy & mild eaters happy—built for 4–10',
    },
    {
        'id': 'mv-bbq-daan',
        'name': '炭火和牛燒肉所・東區',
        'name_en': 'Charcoal Yakiniku Lab · East District',
        'area': '大安',
        'role': 'main',
        'kinds': ['燒肉', '日式料理'],
        'tiers': ['medium', 'large'],
        'budget': '$600 以上',
        'rating': '4.8',
        'lat': 25.0412,
        'lng': 121.5512,
        'fit_zh': '抽風強不沾味，桌邊代烤讓大家專心聊天',
        'fit_en': 'Strong vents & table grilling so everyone can focus on chatting',
    },
    {
        'id': 'mv-ramen-gg',
        'name': '湯屋雞白湯拉麵・公館',
        'name_en': 'Yuya Tori Paitan Ramen · Gongguan',
        'area': '公館',
        'role': 'main',
        'kinds': ['日式料理', '台式小吃'],
        'tiers': ['small', 'medium'],
        'budget': '$300 以下',
        'rating': '4.7',
        'lat': 25.0156,
        'lng': 121.5345,
        'fit_zh': '2–4 人小桌翻桌快，純吃飯輕鬆無壓力',
        'fit_en': 'Fast, cozy 2–4 seat booths for a low-pressure noodle hangout',
    },
    {
        'id': 'mv-homecook-zs',
        'name': '阿嬤的飯桌・中山',
        'name_en': "Grandma's Kitchen · Zhongshan",
        'area': '中山',
        'role': 'main',
        'kinds': ['台式小吃', '熱炒'],
        'tiers': ['small', 'medium'],
        'budget': '$300 以下',
        'rating': '4.6',
        'lat': 25.0528,
        'lng': 121.5221,
        'fit_zh': '巷弄溫暖家常菜，點四五道菜剛剛好',
        'fit_en': 'Warm alley homestyle Taiwanese dishes—perfect to share 4–5 plates',
    },
    {
        'id': 'mv-beef-yk',
        'name': '永康牛肉麵・永康街',
        'name_en': 'Yongkang Beef Noodles · Yongkang',
        'area': '大安',
        'role': 'main',
        'kinds': ['台式小吃'],
        'tiers': ['small', 'medium'],
        'budget': '$300 以下',
        'rating': '4.6',
        'lat': 25.0328,
        'lng': 121.5289,
        'fit_zh': '經典紅燒湯頭配小菜，2–4 人快聚首選',
        'fit_en': 'Classic braised beef noodles & sides—quick, hearty pick for 2–4',
    },
    {
        'id': 'mv-hotpot-xz',
        'name': '新莊老字號石頭火鍋・新莊',
        'name_en': 'Xinzhuang Heritage Stone Hotpot',
        'area': '新莊',
        'role': 'main',
        'kinds': ['火鍋', '台式小吃'],
        'tiers': ['medium', 'large'],
        'budget': '$300–600',
        'rating': '4.7',
        'lat': 25.0368,
        'lng': 121.4488,
        'fit_zh': '現炒爆香湯底＋寬敞圓桌，新莊在地多人聚餐王牌',
        'fit_en': 'Table-seared aromatic broth & spacious round tables in Xinzhuang',
    },
    # 續攤推薦池（酒吧、甜點、深夜咖啡、夜市散步）
    {
        'id': 'mv-after-bar-xy',
        'name': '小島酒場・信義',
        'name_en': 'Island Bar · Xinyi',
        'area': '信義',
        'role': 'after',
        'kinds': ['酒吧小食'],
        'tiers': ['small', 'medium', 'large'],
        'budget': '$300–600',
        'rating': '4.8',
        'lat': 25.0358,
        'lng': 121.5655,
        'fit_zh': '水果調酒順口、音樂音量剛好，吃完飯續攤零壓力',
        'fit_en': 'Easy-drinking fruit cocktails at conversation-friendly volume',
    },
    {
        'id': 'mv-after-tofu-yk',
        'name': '白水豆花・永康',
        'name_en': 'Baishui Tofu Pudding · Yongkang',
        'area': '大安',
        'role': 'after',
        'kinds': ['台式小吃'],
        'tiers': ['small', 'medium'],
        'budget': '$300 以下',
        'rating': '4.8',
        'lat': 25.0322,
        'lng': 121.5301,
        'fit_zh': '麥芽花生粉豆花收尾超解膩，散步續攤剛剛好',
        'fit_en': 'Silky peanut-brittle tofu pudding—the cleanest sweet finish',
    },
    {
        'id': 'mv-after-cafe-zs',
        'name': '木光深夜手沖咖啡・中山',
        'name_en': 'Muguang Late-Night Coffee · Zhongshan',
        'area': '中山',
        'role': 'after',
        'kinds': ['台式小吃', '酒吧小食'],
        'tiers': ['small', 'medium'],
        'budget': '$300 以下',
        'rating': '4.7',
        'lat': 25.0520,
        'lng': 121.5238,
        'fit_zh': '不喝酒也能續攤，開到深夜的手沖與巴斯克蛋糕',
        'fit_en': 'Non-alcoholic nightcap with pour-over coffee & Basque cheesecake',
    },
    {
        'id': 'mv-after-nm-gg',
        'name': '公館夜市散步續攤',
        'name_en': 'Gongguan Night Market Stroll',
        'area': '公館',
        'role': 'after',
        'kinds': ['台式小吃'],
        'tiers': ['small', 'medium', 'large'],
        'budget': '$300 以下',
        'rating': '4.6',
        'lat': 25.0148,
        'lng': 121.5349,
        'fit_zh': '吃飽邊走邊買黑糖珍奶、地瓜球，人多也不怕沒位子',
        'fit_en': 'Grab brown-sugar boba & sweet potato balls—fits any group size',
    },
    {
        'id': 'mv-after-nm-xz',
        'name': '新莊廟街夜市散步',
        'name_en': 'Xinzhuang Temple Street Night Market',
        'area': '新莊',
        'role': 'after',
        'kinds': ['台式小吃'],
        'tiers': ['small', 'medium', 'large'],
        'budget': '$300 以下',
        'rating': '4.6',
        'lat': 25.0342,
        'lng': 121.4525,
        'fit_zh': '百年老街配古早味甜湯，多人續攤輕鬆散步',
        'fit_en': 'Historic temple street snacks & sweet soup for an easy group walk',
    },
]


def tier_for_people(people_limit: int) -> dict:
    """依人數上限自動對應最適合的飯局規模層級。"""
    n = max(2, min(12, int(people_limit or 4)))
    if n <= 3:
        return dict(GROUP_TIERS['small'])
    if n <= 6:
        return dict(GROUP_TIERS['medium'])
    return dict(GROUP_TIERS['large'])


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _format_stop(v: dict, role: str, lang: str, walk_min: int | None = None) -> dict:
    name = v['name_en'] if lang == 'en' else v['name']
    return {
        'id': v['id'],
        'role': role,
        'role_label': (
            ('Main Table' if lang == 'en' else '第 1 站・主餐主局')
            if role == 'main'
            else ('After-Spot' if lang == 'en' else '第 2 站・輕鬆續攤')
        ),
        'name': name,
        'name_zh': v['name'],
        'area': v['area'],
        'budget': v['budget'],
        'rating': v['rating'],
        'group_fit': v['fit_en'] if lang == 'en' else v['fit_zh'],
        'walk_min': walk_min,
        'lat': v['lat'],
        'lng': v['lng'],
        'maps_url': google_maps_search_url(v['name'], v['lat'], v['lng']),
    }


def _score_venue(
    v: dict,
    tier_key: str,
    foods: list[str],
    budget: str,
    purposes: list[str],
    area_hint: str,
    ref_main: dict | None = None,
) -> float:
    score = float(v.get('rating', '4.6')) * 10.0
    # 人數優先：符合該人數規模加大幅度權重
    if tier_key in v.get('tiers', []):
        score += 30.0
    else:
        score -= 18.0

    # 食物偏好加分
    sel_foods = set(foods or [])
    if sel_foods and (sel_foods & set(v.get('kinds', []))):
        score += 18.0

    # 預算相符加分
    if budget and budget != '不限' and v.get('budget') == budget:
        score += 10.0

    # 目的偏好（下班小酌 / 約會 / 純吃飯）
    sel_purposes = set(purposes or [])
    if '下班小酌' in sel_purposes and '酒吧小食' in v.get('kinds', []):
        score += 14.0
    if '純吃飯' in sel_purposes and v.get('budget') == '$300 以下':
        score += 8.0

    # 使用者輸入的關鍵字（地區 / 食物 / 氣氛）
    hint = (area_hint or '').strip().lower()
    if hint:
        blob = f"{v['name']} {v['name_en']} {v['area']} {' '.join(v['kinds'])} {v['fit_zh']}".lower()
        for token in hint.replace('、', ' ').replace('，', ' ').split():
            if token and token in blob:
                score += 24.0
        if v['area'].lower() in hint:
            score += 26.0

    # 第 2 站（續攤）：優先離第 1 站越近越好
    if ref_main is not None:
        dist_km = _haversine_km(ref_main['lat'], ref_main['lng'], v['lat'], v['lng'])
        if v['area'] == ref_main['area']:
            score += 22.0
        score -= dist_km * 4.5

    return score


def suggest_meetup_itinerary(
    *,
    people_limit: int = 5,
    stop_count: int = 1,
    budget: str = '$300–600',
    foods: list[str] | None = None,
    purposes: list[str] | None = None,
    area_hint: str = '',
    seed: int = 1,
    lang: str = 'zh',
) -> dict:
    """依人數優先原則，產出 1 站（主餐）或 2 站（主餐＋續攤）精簡飯局草案。"""
    n_people = max(2, min(12, int(people_limit or 5)))
    n_stops = 2 if int(stop_count or 1) >= 2 else 1
    tier = tier_for_people(n_people)
    tier_key = tier['key']

    mains = [v for v in MEETUP_VENUES if v['role'] == 'main']
    afters = [v for v in MEETUP_VENUES if v['role'] == 'after']

    mains_ranked = sorted(
        mains,
        key=lambda v: _score_venue(v, tier_key, foods or [], budget, purposes or [], area_hint),
        reverse=True,
    )
    # 用 seed 在前幾名高分候選中輪替，讓「換一組」能給出不同但仍貼合人數的好店
    top_main_pool = mains_ranked[: min(4, len(mains_ranked))]
    chosen_main = top_main_pool[(max(1, int(seed)) - 1) % len(top_main_pool)]

    stops = [_format_stop(chosen_main, 'main', lang)]

    if n_stops == 2:
        afters_ranked = sorted(
            afters,
            key=lambda v: _score_venue(v, tier_key, foods or [], budget, purposes or [], area_hint, ref_main=chosen_main),
            reverse=True,
        )
        top_after_pool = afters_ranked[: min(3, len(afters_ranked))]
        chosen_after = top_after_pool[(max(1, int(seed)) - 1) % len(top_after_pool)]
        dist_km = _haversine_km(chosen_main['lat'], chosen_main['lng'], chosen_after['lat'], chosen_after['lng'])
        walk_min = max(3, min(18, int(round(dist_km * 13))))
        stops.append(_format_stop(chosen_after, 'after', lang, walk_min=walk_min))

    main_short = chosen_main['name'].split('・')[0]
    area_zh = chosen_main['area']
    if lang == 'en':
        if n_stops == 2:
            title = f"{n_people}-Person {chosen_main['name_en'].split('·')[0].strip()} + After-Spot"
        else:
            title = f"{n_people}-Person {chosen_main['name_en'].split('·')[0].strip()} Table"
    else:
        if n_stops == 2:
            after_short = stops[1]['name_zh'].split('・')[0]
            title = f"{area_zh} {n_people} 人｜{main_short}＋{after_short}續攤局"
        else:
            title = f"{area_zh} {n_people} 人｜{main_short}飯局"

    return {
        'people_limit': n_people,
        'stop_count': n_stops,
        'tier': tier,
        'stops': stops,
        'suggested_title': title,
        'suggested_meeting_spot': stops[0]['name'],
    }


def _infer_budget_bucket(price_text: str) -> str:
    nums = [int(x) for x in ''.join(c if c.isdigit() else ' ' for c in (price_text or '')).split() if x.isdigit()]
    if not nums:
        return '$300–600'
    avg = sum(nums) / len(nums)
    if avg <= 300:
        return '$300 以下'
    if avg <= 620:
        return '$300–600'
    return '$600 以上'


def _build_full_venue_pool() -> list[dict]:
    pool: list[dict] = [dict(v) for v in MEETUP_VENUES]
    seen_names = {v['name'].split('・')[0].strip() for v in pool}

    def _add_place(p: dict, area_fallback: str = '台北'):
        pname = (p.get('name') or '').strip()
        short = pname.split('・')[0].strip()
        if not pname or short in seen_names:
            return
        seen_names.add(short)
        kind = p.get('kind', 'restaurant')
        cat = p.get('category', '')
        role = 'after' if kind in ('bar', 'cafe', 'drink') else 'main'
        kinds: list[str] = []
        blob = f'{pname} {cat}'
        if any(k in blob for k in ('串燒', '燒鳥', '居酒屋')):
            kinds.extend(['串燒', '日式料理'])
        if any(k in blob for k in ('拉麵', '壽司', '日本', '日式', '咖哩')):
            kinds.append('日式料理')
        if any(k in blob for k in ('鍋', '火鍋')):
            kinds.append('火鍋')
        if any(k in blob for k in ('燒肉', '烤肉')):
            kinds.append('燒肉')
        if any(k in blob for k in ('熱炒', '合菜', '家常')):
            kinds.append('熱炒')
        if any(k in blob for k in ('酒', '吧', 'Bar', 'bar', '微醺')):
            kinds.append('酒吧小食')
        if any(k in blob for k in ('牛肉麵', '刈包', '滷肉', '小吃', '豆花', '夜市', '台式', '麵')):
            kinds.append('台式小吃')
        if any(k in blob for k in ('咖啡', '茶', '甜點', '蛋糕')):
            kinds.append('咖啡甜點')
        if not kinds:
            kinds = ['台式小吃']
        tiers = ['small', 'medium'] if kind in ('cafe', 'drink') else ['small', 'medium', 'large']
        pool.append({
            'id': p.get('id') or f'fp-{len(pool)}',
            'name': pname,
            'name_en': p.get('name_en') or pname,
            'area': area_fallback,
            'role': role,
            'kinds': list(dict.fromkeys(kinds)),
            'tiers': tiers,
            'budget': _infer_budget_bucket(p.get('price', '$300–600')),
            'rating': str(p.get('rating', '4.6')),
            'lat': float(p.get('lat', 25.033)),
            'lng': float(p.get('lng', 121.535)),
            'fit_zh': cat or '聚餐氛圍輕鬆、評價真實穩定',
            'fit_en': cat or 'Solid local reviews & easy group seating',
        })

    for p in FALLBACK_PLACES:
        _add_place(p, '台北')
    for d in FOOD_DISTRICTS:
        d_area = (d.get('name') or '台北').replace('商圈', '').replace('夜市', '').strip()
        for p in d.get('places') or []:
            _add_place(p, d_area)
    return pool


_STYLE_KEYWORDS: dict[str, tuple[str, ...]] = {
    '深夜食堂': ('深夜', '酒', '居酒屋', '串燒', '燒肉', '夜市'),
    '巷弄小店': ('巷弄', '家常', '豆花', '咖啡', '牛肉麵', '拉麵', '老字號'),
    '一個人友善': ('吧台', '拉麵', '咖啡', '豆花', '牛肉麵'),
    '聚餐熱鬧': ('圓桌', '熱炒', '火鍋', '串燒', '包廂', '燒肉', '夜市'),
    '老店控': ('老字號', '經典', '百年', '牛肉麵', '刈包', '阿嬤'),
    '不踩雷': ('4.7', '4.8', '評價'),
}


def recommend_meetup_venues(
    *,
    people_limit: int = 5,
    budget: str = '$300–600',
    max_km: float | None = 5.0,
    origin_lat: float = 25.0155,
    origin_lng: float = 121.5338,
    profile: dict | None = None,
    query: str = '',
    role: str = 'main',
    seed: int = 1,
    limit: int = 10,
    lang: str = 'zh',
) -> list[dict]:
    """依人數、預算、距離與使用者個人標籤推薦聚餐地點（支援即時關鍵字搜尋）。"""
    tier = tier_for_people(people_limit)
    tier_key = tier['key']
    prof = profile or {}
    user_foods = [str(x).strip() for x in (prof.get('foods') or []) if str(x).strip()]
    user_styles = [str(x).strip() for x in (prof.get('styles') or []) if str(x).strip()]
    q = (query or '').strip().lower()
    pool = _build_full_venue_pool()

    scored: list[tuple[float, dict]] = []
    for idx, v in enumerate(pool):
        blob = f"{v['name']} {v['name_en']} {v['area']} {' '.join(v['kinds'])} {v['fit_zh']}".lower()
        if q:
            tokens = [tok for tok in q.replace('、', ' ').replace('，', ' ').split() if tok]
            if not all(tok in blob for tok in tokens):
                continue

        dist_km = _haversine_km(origin_lat, origin_lng, float(v['lat']), float(v['lng']))
        dist_m = int(round(dist_km * 1000))
        in_range = (max_km is None or float(max_km) <= 0 or dist_km <= float(max_km))

        score = float(v.get('rating', '4.6')) * 10.0

        # 角色相符（主餐 vs 續攤）
        if v.get('role') == role:
            score += 18.0

        # 人數規模適配
        if tier_key in v.get('tiers', []):
            score += 24.0
        else:
            score -= 14.0

        # 預算相符（支援自訂區間如 $250–500 自動對應價位帶）
        if budget and budget != '不限':
            target_bucket = budget if budget in ('$300 以下', '$300–600', '$600 以上') else _infer_budget_bucket(budget)
            if v.get('budget') == target_bucket:
                score += 15.0

        # 距離範圍加分／超距降權
        if in_range:
            score += max(4.0, 18.0 - dist_km * 2.5)
        else:
            score -= 22.0 + min(20.0, dist_km * 1.5)

        # 個人標籤配對（食物偏好 + 風格標籤）
        matched_tags: list[str] = []
        for uf in user_foods:
            if uf in v.get('kinds', []) or uf.lower() in blob:
                score += 14.0
                if uf not in matched_tags:
                    matched_tags.append(uf)
        for us in user_styles:
            kws = _STYLE_KEYWORDS.get(us, (us,))
            if any(kw.lower() in blob for kw in kws):
                score += 9.0
                if us not in matched_tags:
                    matched_tags.append(us)

        # 若按下「刷新」，給一個溫和的輪替偏移，保持高相關但換順序
        if seed > 1 and not q:
            score += ((idx * 7 + int(seed) * 13) % 11) * 1.4

        scored.append((
            score,
            {
                'id': v['id'],
                'name': v['name_en'] if lang == 'en' else v['name'],
                'name_zh': v['name'],
                'area': v['area'],
                'role': v['role'],
                'budget': v['budget'],
                'rating': v['rating'],
                'distance_m': dist_m,
                'distance_km': round(dist_km, 2),
                'in_range': in_range,
                'group_fit': v['fit_en'] if lang == 'en' else v['fit_zh'],
                'matched_tags': matched_tags[:3],
                'lat': v['lat'],
                'lng': v['lng'],
                'maps_url': google_maps_search_url(v['name'], v['lat'], v['lng']),
            },
        ))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    # 若沒有關鍵字搜尋，優先回傳距離範圍內的店；若範圍內不足再補最近的
    if not q and max_km and float(max_km) > 0:
        in_items = [item for _, item in scored if item['in_range']]
        out_items = [item for _, item in scored if not item['in_range']]
        ordered = in_items + out_items
    else:
        ordered = [item for _, item in scored]
    return ordered[: max(1, int(limit))]
