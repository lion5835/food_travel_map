"""Google Maps Places API (New) 美食搜尋與店內照片代理模組。"""
import json
import math
import os
import re
from urllib import error, parse, request

from config import MAP_KEY

PLACES_NEARBY_URL = 'https://places.googleapis.com/v1/places:searchNearby'
PLACES_TEXT_URL = 'https://places.googleapis.com/v1/places:searchText'
PLACES_FIELD_MASK = ','.join([
    'places.id',
    'places.displayName',
    'places.location',
    'places.rating',
    'places.userRatingCount',
    'places.priceLevel',
    'places.primaryType',
    'places.primaryTypeDisplayName',
    'places.formattedAddress',
    'places.googleMapsUri',
    'places.photos',
    'places.currentOpeningHours',
])
PHOTO_NAME_RE = re.compile(r'^places/[A-Za-z0-9_-]+/photos/[A-Za-z0-9_-]+$')

CATEGORY_META = {
    'all': {'label': '全部', 'icon': '✨'},
    'restaurant': {'label': '餐廳', 'icon': '🍜'},
    'drink': {'label': '飲料店', 'icon': '🧋'},
    'cafe': {'label': '咖啡館', 'icon': '☕'},
    'bar': {'label': '酒吧', 'icon': '🍸'},
}

CATEGORY_TYPES = {
    'all': ['restaurant', 'cafe', 'coffee_shop', 'tea_house', 'bar', 'bakery'],
    'restaurant': ['restaurant'],
    'cafe': ['cafe', 'coffee_shop', 'bakery'],
    'bar': ['bar'],
}

PRICE_LABELS = {
    'PRICE_LEVEL_FREE': '免費',
    'PRICE_LEVEL_INEXPENSIVE': '$100–250',
    'PRICE_LEVEL_MODERATE': '$250–500',
    'PRICE_LEVEL_EXPENSIVE': '$500–1,000',
    'PRICE_LEVEL_VERY_EXPENSIVE': '$1,000 以上',
}

FALLBACK_INTERIOR_BY_KIND = {
    'restaurant': 'photo-1555396273-367ea4eb4db5',
    'drink': 'photo-1556679343-c7306c1976bc',
    'cafe': 'photo-1501339847302-ac426a4a7cbb',
    'bar': 'photo-1514933651103-005eec06c04b',
}

PREFERENCE_KEYWORDS = {
    '台式小吃': ['台菜', '小吃', '牛肉麵', '麵', '飯', '滷味', '熱炒', '夜市', '茶飲', '手搖', '台式'],
    '牛肉麵': ['牛肉麵', '牛麵'],
    '火鍋': ['火鍋', '鍋物', '麻辣', '涮涮鍋'],
    '日式料理': ['日式', '拉麵', '壽司', '居酒屋', '串燒', '燒肉', '丼飯'],
    '韓式料理': ['韓式', '燒肉', '炸雞', '豆腐鍋'],
    '熱炒': ['熱炒', '台菜', '居酒屋'],
    '燒肉': ['燒肉', '串燒', '炭火'],
    '海鮮': ['海鮮', '海產', '壽司'],
    '甜點': ['甜點', '烘焙', '蛋糕', '冰', '珈琲', '咖啡'],
    '咖啡': ['咖啡', '珈琲', 'cafe', 'coffee', '手沖'],
    '素食': ['素食', '蔬食'],
    '巷弄小店': ['巷', '飯桌', '老張', '手沖', '茶鋪', '小店', '家常'],
    '一個人友善': ['一個人', '拉麵', '牛肉麵', '咖啡', '茶飲', '酒場', '手搖'],
    '深夜食堂': ['深夜', '拉麵', '酒場', '酒吧', '熱炒', '串燒', '牛肉麵'],
    '平價高 CP': ['$55', '$60', '$100', '$150', '$200', '小吃', '手搖', '牛肉麵'],
    '在地老店': ['老張', '阿嬤', '家常', '台菜', '老店'],
    '約會餐廳': ['酒場', '酒吧', '珈琲', '咖啡', '甜點', '餐酒'],
    '酒吧微醺': ['酒場', '酒吧', 'bar', '微醺', '餐酒', '居酒屋'],
    '蔬食友善': ['蔬食', '素食', '咖啡', '茶飲'],
    '早午餐': ['早午餐', '咖啡', '珈琲', '烘焙'],
}

FALLBACK_PLACES = [
    {
        'id': 'noodle',
        'name': '老張牛肉麵',
        'kind': 'restaurant',
        'category': '深夜熱湯',
        'rating': '4.7',
        'reviews': 1240,
        'price': '$150–250',
        'lat': 25.014,
        'lng': 121.534,
        'image': 'photo-1569718212165-3a8278d5f624',
        'interior_image': 'photo-1555396273-367ea4eb4db5',
        'open_now': True,
    },
    {
        'id': 'bar',
        'name': '小島酒場',
        'kind': 'bar',
        'category': '微醺酒吧',
        'rating': '4.8',
        'reviews': 680,
        'price': '$300–600',
        'lat': 25.033,
        'lng': 121.565,
        'image': 'photo-1514933651103-005eec06c04b',
        'interior_image': 'photo-1514933651103-005eec06c04b',
        'open_now': True,
    },
    {
        'id': 'rice',
        'name': '阿嬤的飯桌',
        'kind': 'restaurant',
        'category': '家常台菜',
        'rating': '4.6',
        'reviews': 890,
        'price': '$200–400',
        'lat': 25.052,
        'lng': 121.522,
        'image': 'photo-1517248135467-4c7edcad34c4',
        'interior_image': 'photo-1517248135467-4c7edcad34c4',
        'open_now': True,
    },
    {
        'id': 'tea-oolong',
        'name': '山霧烏龍茶飲',
        'kind': 'drink',
        'category': '手搖飲料店',
        'rating': '4.7',
        'reviews': 520,
        'price': '$60–95',
        'lat': 25.041,
        'lng': 121.551,
        'image': 'photo-1558857563-b371033873b8',
        'interior_image': 'photo-1556679343-c7306c1976bc',
        'open_now': True,
    },
    {
        'id': 'tea-milk',
        'name': '巷口鮮奶茶鋪',
        'kind': 'drink',
        'category': '鮮奶茶・茶飲',
        'rating': '4.5',
        'reviews': 410,
        'price': '$55–85',
        'lat': 25.026,
        'lng': 121.543,
        'image': 'photo-1544787219-7f47ccb76574',
        'interior_image': 'photo-1554118811-1e0d58224f24',
        'open_now': True,
    },
    {
        'id': 'cafe-roast',
        'name': '木光手沖咖啡館',
        'kind': 'cafe',
        'category': '自家烘焙咖啡館',
        'rating': '4.8',
        'reviews': 760,
        'price': '$160–300',
        'lat': 25.039,
        'lng': 121.531,
        'image': 'photo-1501339847302-ac426a4a7cbb',
        'interior_image': 'photo-1501339847302-ac426a4a7cbb',
        'open_now': True,
    },
    {
        'id': 'cafe-window',
        'name': '午後窗邊珈琲',
        'kind': 'cafe',
        'category': '甜點・咖啡館',
        'rating': '4.7',
        'reviews': 635,
        'price': '$180–350',
        'lat': 25.048,
        'lng': 121.538,
        'image': 'photo-1554118811-1e0d58224f24',
        'interior_image': 'photo-1554118811-1e0d58224f24',
        'open_now': True,
    },
    {
        'id': 'ramen-night',
        'name': '湯屋雞白湯拉麵',
        'kind': 'restaurant',
        'category': '日式拉麵',
        'rating': '4.6',
        'reviews': 1020,
        'price': '$260–380',
        'lat': 25.031,
        'lng': 121.555,
        'image': 'photo-1557872943-16a5ac26437e',
        'interior_image': 'photo-1552566626-52f8b828add9',
        'open_now': True,
    },
]

_runtime_api_key = ''


def set_runtime_key(api_key: str) -> None:
    """設定目前工作階段的 Google Places API 金鑰（僅存於記憶體）。"""
    global _runtime_api_key
    _runtime_api_key = (api_key or '').strip()


def resolve_api_key() -> str:
    """依序從工作階段設定、環境變數與預設設定取得 API 金鑰。"""
    return (
        _runtime_api_key
        or os.getenv('GOOGLE_PLACES_KEY', '').strip()
        or os.getenv('GOOGLE_MAPS_KEY', '').strip()
        or MAP_KEY
    )


def google_maps_search_url(name: str, lat: float, lng: float) -> str:
    """產生可直接開啟 Google Maps 的搜尋連結。"""
    query = parse.quote(f'{name} {lat:.5f},{lng:.5f}')
    return f'https://www.google.com/maps/search/?api=1&query={query}'


def unsplash_url(photo_id: str, width: int = 440) -> str:
    return f'https://images.unsplash.com/{photo_id}?auto=format&fit=crop&w={width}&q=80'


def infer_kind(primary_type: str, display_type: str = '', name: str = '', requested_category: str = 'all') -> str:
    """將 Google Places 類型對應為餐廳／飲料店／咖啡館／酒吧。"""
    p = (primary_type or '').lower()
    text = f'{display_type} {name}'.lower()
    if requested_category == 'drink' or any(k in p for k in ('tea', 'juice', 'bubble_tea', 'beverage')) or any(k in text for k in ('茶飲', '手搖', '飲料', '珍奶', '奶茶', '果汁', '豆花')):
        return 'drink'
    if any(k in p for k in ('cafe', 'coffee', 'bakery', 'dessert')) or any(k in text for k in ('咖啡', '珈琲', 'cafe', 'coffee', '甜點')):
        return 'cafe'
    if any(k in p for k in ('bar', 'pub', 'wine', 'night_club')) or any(k in text for k in ('酒場', '酒吧', '餐酒', '居酒屋')):
        return 'bar'
    return 'restaurant'


def normalize_google_place(raw: dict, requested_category: str = 'all') -> dict | None:
    """將 Google Places API (New) 單筆回傳轉換為地圖元件格式。"""
    loc = raw.get('location') or {}
    lat, lng = loc.get('latitude'), loc.get('longitude')
    if lat is None or lng is None:
        return None
    name = (raw.get('displayName') or {}).get('text') or '未命名店家'
    primary_type = raw.get('primaryType') or ''
    display_type = (raw.get('primaryTypeDisplayName') or {}).get('text') or ''
    kind = infer_kind(primary_type, display_type, name, requested_category)
    photos = raw.get('photos') or []
    photo_name = photos[0].get('name', '') if photos else ''
    if photo_name and PHOTO_NAME_RE.match(photo_name):
        photo_url = f'/api/food/photo?name={parse.quote(photo_name, safe="")}&max_width=440'
        thumb_url = f'/api/food/photo?name={parse.quote(photo_name, safe="")}&max_width=160'
    else:
        fallback_photo = FALLBACK_INTERIOR_BY_KIND.get(kind, 'photo-1555396273-367ea4eb4db5')
        photo_url = unsplash_url(fallback_photo, 440)
        thumb_url = unsplash_url(fallback_photo, 160)
    rating_val = raw.get('rating')
    rating = f'{float(rating_val):.1f}' if rating_val is not None else '尚無'
    price = PRICE_LABELS.get(raw.get('priceLevel') or '', '依店內消費')
    opening = raw.get('currentOpeningHours') or {}
    open_now = opening.get('openNow') if isinstance(opening, dict) else None
    return {
        'id': raw.get('id') or f'g-{lat:.5f}-{lng:.5f}',
        'name': name,
        'kind': kind,
        'category': display_type or CATEGORY_META.get(kind, CATEGORY_META['restaurant'])['label'],
        'rating': rating,
        'reviews': int(raw.get('userRatingCount') or 0),
        'price': price,
        'lat': float(lat),
        'lng': float(lng),
        'photo_url': photo_url,
        'thumb_url': thumb_url,
        'maps_url': raw.get('googleMapsUri') or google_maps_search_url(name, float(lat), float(lng)),
        'open_now': open_now,
        'address': raw.get('formattedAddress') or '',
        'source': 'google',
    }


def fallback_places(category: str = 'all', query: str = '') -> list[dict]:
    """回傳內建精選台北餐廳／飲料店／咖啡館／酒吧資料（含 Google Maps 連結）。"""
    q = (query or '').strip().lower()
    items = []
    for place in FALLBACK_PLACES:
        if category != 'all' and place['kind'] != category:
            continue
        if q and q not in place['name'].lower() and q not in place['category'].lower():
            continue
        items.append({
            'id': place['id'],
            'name': place['name'],
            'kind': place['kind'],
            'category': place['category'],
            'rating': place['rating'],
            'reviews': place['reviews'],
            'price': place['price'],
            'lat': place['lat'],
            'lng': place['lng'],
            'photo_url': unsplash_url(place['interior_image'], 440),
            'thumb_url': unsplash_url(place['image'], 160),
            'maps_url': google_maps_search_url(place['name'], place['lat'], place['lng']),
            'open_now': place['open_now'],
            'address': '',
            'source': 'demo',
        })
    return items


def _post_places(url: str, payload: dict, api_key: str, referer: str = '') -> dict:
    headers = {
        'Content-Type': 'application/json',
        'X-Goog-Api-Key': api_key,
        'X-Goog-FieldMask': PLACES_FIELD_MASK,
    }
    if referer:
        headers['Referer'] = referer
    req = request.Request(url, data=json.dumps(payload).encode('utf-8'), headers=headers, method='POST')
    with request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read().decode('utf-8'))


def search_places(
    lat: float = 25.035,
    lng: float = 121.545,
    radius: int = 1200,
    category: str = 'all',
    query: str = '',
    api_key: str | None = None,
    referer: str = '',
    language: str = 'zh-TW',
) -> dict:
    """搜尋 Google Maps 附近餐廳、飲料店、咖啡館或酒吧；若金鑰未開通則回傳狀態與精選備援資料。"""
    key = (api_key or resolve_api_key()).strip()
    cat = category if category in CATEGORY_META else 'all'
    q = (query or '').strip()
    lang_code = 'en' if (language or '').lower().startswith('en') else 'zh-TW'
    radius_m = max(300, min(int(radius), 5000))
    if not key:
        return {
            'source': 'demo',
            'status': 'missing_key',
            'message': (
                'No Google Places API key configured—showing curated Taipei picks.'
                if lang_code == 'en'
                else '尚未設定 Google Places API 金鑰，目前顯示精選店家。'
            ),
            'places': fallback_places(cat, q),
        }

    try:
        if q:
            payload = {
                'textQuery': q,
                'languageCode': lang_code,
                'regionCode': 'TW',
                'maxResultCount': 20,
                'locationBias': {
                    'circle': {
                        'center': {'latitude': float(lat), 'longitude': float(lng)},
                        'radius': float(radius_m),
                    }
                },
            }
            data = _post_places(PLACES_TEXT_URL, payload, key, referer)
        elif cat == 'drink':
            payload = {
                'textQuery': 'bubble tea drinks cafe' if lang_code == 'en' else '手搖飲料店 茶飲 咖啡飲品',
                'languageCode': lang_code,
                'regionCode': 'TW',
                'maxResultCount': 20,
                'locationBias': {
                    'circle': {
                        'center': {'latitude': float(lat), 'longitude': float(lng)},
                        'radius': float(radius_m),
                    }
                },
            }
            data = _post_places(PLACES_TEXT_URL, payload, key, referer)
        else:
            payload = {
                'includedTypes': CATEGORY_TYPES.get(cat, CATEGORY_TYPES['all']),
                'languageCode': lang_code,
                'regionCode': 'TW',
                'maxResultCount': 20,
                'rankPreference': 'POPULARITY',
                'locationRestriction': {
                    'circle': {
                        'center': {'latitude': float(lat), 'longitude': float(lng)},
                        'radius': float(radius_m),
                    }
                },
            }
            data = _post_places(PLACES_NEARBY_URL, payload, key, referer)

        places = [
            item
            for raw in data.get('places', [])
            if (item := normalize_google_place(raw, cat)) is not None
        ]
        return {
            'source': 'google',
            'status': 'ok',
            'message': (
                f'Loaded {len(places)} nearby spots from Google Maps'
                if lang_code == 'en'
                else f'已從 Google Maps 載入 {len(places)} 間店家'
            ),
            'places': places,
        }
    except error.HTTPError as exc:
        body = exc.read().decode('utf-8', errors='ignore')
        status = 'places_api_denied' if exc.code in (401, 403) else 'http_error'
        if lang_code == 'en':
            msg = (
                'Google Places API (New) isn’t enabled for this key (HTTP 403)—showing curated Taipei picks.'
                if status == 'places_api_denied'
                else f'Google Places API returned HTTP {exc.code}—showing curated Taipei picks.'
            )
        else:
            msg = (
                'Google Cloud 專案尚未啟用 Places API (New) 或金鑰權限不足（HTTP 403），目前先顯示精選店家。'
                if status == 'places_api_denied'
                else f'Google Places API 回應錯誤（HTTP {exc.code}），目前先顯示精選店家。'
            )
        return {
            'source': 'demo',
            'status': status,
            'message': msg,
            'detail': body[:300],
            'places': fallback_places(cat, q),
        }
    except Exception as exc:
        return {
            'source': 'demo',
            'status': 'network_error',
            'message': (
                'Couldn’t reach Google Places right now—showing curated Taipei picks.'
                if lang_code == 'en'
                else f'無法連線 Google Places API（{exc}），目前先顯示精選店家。'
            ),
            'places': fallback_places(cat, q),
        }


def fetch_google_photo(photo_name: str, max_width: int = 440, api_key: str | None = None, referer: str = '') -> tuple[bytes, str]:
    """向 Google Places API (New) 取得店內環境照片位元組，避免前端暴露金鑰。"""
    if not PHOTO_NAME_RE.match(photo_name or ''):
        raise ValueError('Invalid Google photo resource name')
    key = (api_key or resolve_api_key()).strip()
    if not key:
        raise ValueError('Missing Google Places API key')
    width = max(120, min(int(max_width), 1200))
    url = f'https://places.googleapis.com/v1/{photo_name}/media?maxWidthPx={width}'
    headers = {'X-Goog-Api-Key': key}
    if referer:
        headers['Referer'] = referer
    req = request.Request(url, headers=headers, method='GET')
    with request.urlopen(req, timeout=10) as resp:
        content_type = resp.headers.get('Content-Type', 'image/jpeg')
        return resp.read(), content_type


def place_matches_preferences(place: dict, preferences: list[str]) -> bool:
    """判斷店家名稱、類型或價位是否符合使用者的喜好食物／風格標籤。"""
    prefs = [p.strip() for p in (preferences or []) if p and p.strip()]
    if not prefs:
        return True
    haystack = ' '.join([
        str(place.get('name', '')),
        str(place.get('category', '')),
        str(place.get('kind', '')),
        str(place.get('price', '')),
        str(place.get('address', '')),
    ]).lower()
    for pref in prefs:
        if pref.lower() in haystack:
            return True
        for kw in PREFERENCE_KEYWORDS.get(pref, ()):
            if kw.lower() in haystack:
                return True
    return False


def filter_map_places(
    places: list[dict],
    saved_map: dict[str, dict],
    *,
    only_preferred: bool = False,
    preferences: list[str] | None = None,
    pin_saved: bool = True,
) -> list[dict]:
    """依喜好標籤篩選地圖店家，並依設定將珍藏餐廳固定保留於地圖上。"""
    saved_ids = set(saved_map.keys())
    prefs = [p for p in (preferences or []) if p]
    visible: list[dict] = []
    seen: set[str] = set()

    for place in places:
        pid = place['id']
        is_saved = pid in saved_ids
        matches_pref = place_matches_preferences(place, prefs)
        if only_preferred and prefs and not matches_pref and not (pin_saved and is_saved):
            continue
        item = dict(place)
        item['saved'] = is_saved
        item['matches_pref'] = matches_pref
        visible.append(item)
        seen.add(pid)

    if pin_saved:
        for pid, saved_place in saved_map.items():
            if pid not in seen:
                item = dict(saved_place)
                item['saved'] = True
                item['matches_pref'] = place_matches_preferences(item, prefs)
                visible.insert(0, item)
                seen.add(pid)

    return visible


DEMO_LOCATIONS = [
    {'id': 'ntu', 'label': '台灣大學（公館）', 'lat': 25.0173, 'lng': 121.5397},
    {'id': 'xinzhuang', 'label': '新莊（宏匯／廟街）', 'lat': 25.0598, 'lng': 121.4496},
    {'id': 'nanjichang', 'label': '萬華・南機場附近', 'lat': 25.0294, 'lng': 121.5072},
    {'id': 'zhongshan', 'label': '中山捷運站', 'lat': 25.0527, 'lng': 121.5204},
    {'id': 'xinyi', 'label': '信義威秀商圈', 'lat': 25.0355, 'lng': 121.5670},
    {'id': 'raohe', 'label': '松山・饒河周邊', 'lat': 25.0504, 'lng': 121.5768},
]

_RAW_DISTRICTS = [
    {
        'id': 'gongguan',
        'name': '公館商圈',
        'kind': '商圈',
        'icon': '🏮',
        'rating': '4.6',
        'rank_label': '台北商圈第 2 名',
        'lat': 25.0149,
        'lng': 121.5342,
        'summary': '台大周邊最熱鬧的學生美食聚落，割包、牛肉麵、手搖飲與咖啡館密集。',
        'places': [
            {'id': 'gg-guabao', 'name': '藍家割包', 'kind': 'restaurant', 'category': '台式小吃・排隊名店', 'rating': '4.5', 'reviews': 4620, 'price': '$70–150', 'lat': 25.0148, 'lng': 121.5336, 'image': 'photo-1555396273-367ea4eb4db5', 'hot': '排隊人氣', 'open_now': True},
            {'id': 'noodle', 'name': '老張牛肉麵・公館', 'kind': 'restaurant', 'category': '牛肉麵・深夜熱湯', 'rating': '4.7', 'reviews': 1240, 'price': '$150–250', 'lat': 25.0140, 'lng': 121.5340, 'image': 'photo-1569718212165-3a8278d5f624', 'hot': '必吃熱湯', 'open_now': True},
            {'id': 'gg-scallion', 'name': '雄記蔥抓餅', 'kind': 'restaurant', 'category': '台式小吃・必比登推薦', 'rating': '4.4', 'reviews': 2180, 'price': '$50–90', 'lat': 25.0145, 'lng': 121.5348, 'image': 'photo-1504674900247-0877df9cc836', 'hot': '米其林必比登', 'open_now': True},
            {'id': 'gg-shuiyuan', 'name': '水源市場祥記美食', 'kind': 'restaurant', 'category': '熱炒・平價高 CP', 'rating': '4.5', 'reviews': 980, 'price': '$100–220', 'lat': 25.0138, 'lng': 121.5344, 'image': 'photo-1517248135467-4c7edcad34c4', 'hot': '在地人推薦', 'open_now': True},
            {'id': 'gg-tofu', 'name': '龍潭豆花', 'kind': 'drink', 'category': '古早味甜點・豆花', 'rating': '4.5', 'reviews': 3150, 'price': '$45–60', 'lat': 25.0149, 'lng': 121.5353, 'image': 'photo-1551024709-8f23befc6f87', 'hot': '經典老店', 'open_now': True},
            {'id': 'cafe-roast', 'name': '木光手沖咖啡館', 'kind': 'cafe', 'category': '自家烘焙咖啡館・一個人友善', 'rating': '4.8', 'reviews': 760, 'price': '$160–300', 'lat': 25.0162, 'lng': 121.5338, 'image': 'photo-1501339847302-ac426a4a7cbb', 'hot': '高分靜謐', 'open_now': True},
        ],
    },
    {
        'id': 'nanjichang',
        'name': '南機場夜市',
        'kind': '夜市',
        'icon': '🌙',
        'rating': '4.7',
        'rank_label': '台北夜市第 1 名',
        'lat': 25.0289,
        'lng': 121.5061,
        'summary': '台北老饕公認高 CP 夜市，米其林必比登小吃與深夜熱食雲集。',
        'places': [
            {'id': 'nj-chicken', 'name': '山內雞肉', 'kind': 'restaurant', 'category': '台式小吃・必比登推薦', 'rating': '4.3', 'reviews': 5240, 'price': '$90–180', 'lat': 25.0291, 'lng': 121.5063, 'image': 'photo-1547592180-85f173990554', 'hot': '人氣排隊王', 'open_now': True},
            {'id': 'nj-dumpling', 'name': '來來水餃館', 'kind': 'restaurant', 'category': '台式小吃・在地老店', 'rating': '4.2', 'reviews': 3890, 'price': '$80–160', 'lat': 25.0286, 'lng': 121.5059, 'image': 'photo-1496116218417-1a781b1c416c', 'hot': '現桿必吃', 'open_now': True},
            {'id': 'nj-sesame', 'name': '阿男麻油雞', 'kind': 'restaurant', 'category': '深夜食堂・熱湯補身', 'rating': '4.5', 'reviews': 2760, 'price': '$130–220', 'lat': 25.0284, 'lng': 121.5062, 'image': 'photo-1569718212165-3a8278d5f624', 'hot': '夜市超人氣', 'open_now': True},
            {'id': 'nj-ricecake', 'name': '曉迪筒仔米糕', 'kind': 'restaurant', 'category': '台式小吃・平價高 CP', 'rating': '4.4', 'reviews': 1940, 'price': '$50–120', 'lat': 25.0292, 'lng': 121.5060, 'image': 'photo-1555396273-367ea4eb4db5', 'hot': '必吃米糕', 'open_now': True},
            {'id': 'nj-oyster', 'name': '好佳蚵嗲', 'kind': 'restaurant', 'category': '台式小吃・海鮮炸物', 'rating': '4.4', 'reviews': 1420, 'price': '$60–110', 'lat': 25.0282, 'lng': 121.5060, 'image': 'photo-1504674900247-0877df9cc836', 'hot': '酥脆現炸', 'open_now': True},
            {'id': 'nj-tangyuan', 'name': '八棟圓仔湯', 'kind': 'drink', 'category': '古早味甜點・湯圓甜品', 'rating': '4.5', 'reviews': 2310, 'price': '$65–110', 'lat': 25.0285, 'lng': 121.5064, 'image': 'photo-1551024709-8f23befc6f87', 'hot': '收尾必喝', 'open_now': True},
        ],
    },
    {
        'id': 'shida',
        'name': '師大夜市商圈',
        'kind': '夜市',
        'icon': '✨',
        'rating': '4.5',
        'rank_label': '台北夜市第 3 名',
        'lat': 25.0243,
        'lng': 121.5288,
        'summary': '文青巷弄與夜市小吃交錯，滷味、生煎包、鹽酥雞與深夜咖啡應有盡有。',
        'places': [
            {'id': 'sd-luwei', 'name': '燈籠滷味', 'kind': 'restaurant', 'category': '台式小吃・深夜食堂', 'rating': '4.3', 'reviews': 2850, 'price': '$100–200', 'lat': 25.0245, 'lng': 121.5289, 'image': 'photo-1555396273-367ea4eb4db5', 'hot': '師大代表', 'open_now': True},
            {'id': 'sd-bun', 'name': '許記生煎包', 'kind': 'restaurant', 'category': '台式小吃・排隊小吃', 'rating': '4.4', 'reviews': 1920, 'price': '$55–100', 'lat': 25.0241, 'lng': 121.5286, 'image': 'photo-1496116218417-1a781b1c416c', 'hot': '剛出爐必搶', 'open_now': True},
            {'id': 'sd-bolo', 'name': '好好味港式菠蘿包', 'kind': 'cafe', 'category': '甜點・港式點心', 'rating': '4.5', 'reviews': 2640, 'price': '$50–95', 'lat': 25.0244, 'lng': 121.5291, 'image': 'photo-1554118811-1e0d58224f24', 'hot': '冰火必點', 'open_now': True},
            {'id': 'sd-chicken', 'name': '師園鹽酥雞', 'kind': 'restaurant', 'category': '深夜食堂・台式小吃', 'rating': '4.4', 'reviews': 3120, 'price': '$100–220', 'lat': 25.0247, 'lng': 121.5293, 'image': 'photo-1504674900247-0877df9cc836', 'hot': '蒜香宵夜', 'open_now': True},
        ],
    },
    {
        'id': 'yongkang',
        'name': '永康商圈',
        'kind': '商圈',
        'icon': '🥟',
        'rating': '4.7',
        'rank_label': '台北商圈第 1 名',
        'lat': 25.0332,
        'lng': 121.5297,
        'summary': '牛肉麵、小籠包、蔥抓餅與質感甜點咖啡林立的台北經典美食街。',
        'places': [
            {'id': 'yk-beef', 'name': '永康牛肉麵', 'kind': 'restaurant', 'category': '牛肉麵・在地老店', 'rating': '4.4', 'reviews': 6820, 'price': '$240–360', 'lat': 25.0328, 'lng': 121.5289, 'image': 'photo-1569718212165-3a8278d5f624', 'hot': '紅燒經典', 'open_now': True},
            {'id': 'yk-tianjin', 'name': '天津蔥抓餅', 'kind': 'restaurant', 'category': '台式小吃・排隊小吃', 'rating': '4.5', 'reviews': 5410, 'price': '$45–75', 'lat': 25.0330, 'lng': 121.5296, 'image': 'photo-1504674900247-0877df9cc836', 'hot': '超高人氣', 'open_now': True},
            {'id': 'yk-baishui', 'name': '白水豆花・永康', 'kind': 'drink', 'category': '甜點・巷弄小店', 'rating': '4.5', 'reviews': 1760, 'price': '$75–110', 'lat': 25.0322, 'lng': 121.5301, 'image': 'photo-1551024709-8f23befc6f87', 'hot': '麥芽花生', 'open_now': True},
            {'id': 'yk-dtf', 'name': '鼎泰豐・信義永康', 'kind': 'restaurant', 'category': '台菜點心・約會餐廳', 'rating': '4.7', 'reviews': 11200, 'price': '$400–750', 'lat': 25.0336, 'lng': 121.5300, 'image': 'photo-1496116218417-1a781b1c416c', 'hot': '世界名店', 'open_now': True},
        ],
    },
    {
        'id': 'zhongshan',
        'name': '中山南西商圈',
        'kind': '商圈',
        'icon': '☕',
        'rating': '4.6',
        'rank_label': '台北商圈第 3 名',
        'lat': 25.0527,
        'lng': 121.5204,
        'summary': '赤峰街老宅拉麵、家常台菜、風格早午餐與手沖咖啡最密集的散步區。',
        'places': [
            {'id': 'rice', 'name': '阿嬤的飯桌・中山', 'kind': 'restaurant', 'category': '家常台菜・巷弄小店', 'rating': '4.6', 'reviews': 890, 'price': '$200–400', 'lat': 25.0520, 'lng': 121.5220, 'image': 'photo-1517248135467-4c7edcad34c4', 'hot': '人氣家常', 'open_now': True},
            {'id': 'zs-ramen', 'name': '赤峰街濃厚雞白湯拉麵', 'kind': 'restaurant', 'category': '日式料理・一個人友善', 'rating': '4.7', 'reviews': 1640, 'price': '$260–360', 'lat': 25.0534, 'lng': 121.5198, 'image': 'photo-1557872943-16a5ac26437e', 'hot': '赤峰必排', 'open_now': True},
            {'id': 'cafe-window', 'name': '午後窗邊珈琲', 'kind': 'cafe', 'category': '甜點・咖啡館', 'rating': '4.7', 'reviews': 635, 'price': '$180–350', 'lat': 25.0518, 'lng': 121.5210, 'image': 'photo-1554118811-1e0d58224f24', 'hot': '布丁必點', 'open_now': True},
            {'id': 'zs-brunch', 'name': '南西巷弄早午餐', 'kind': 'cafe', 'category': '早午餐・約會餐廳', 'rating': '4.6', 'reviews': 920, 'price': '$280–450', 'lat': 25.0529, 'lng': 121.5216, 'image': 'photo-1501339847302-ac426a4a7cbb', 'hot': '假日熱門', 'open_now': True},
        ],
    },
    {
        'id': 'xinyi',
        'name': '信義商圈',
        'kind': '商圈',
        'icon': '🍸',
        'rating': '4.6',
        'rank_label': '台北商圈第 4 名',
        'lat': 25.0358,
        'lng': 121.5674,
        'summary': '下班微醺小酒館、日式串燒、人氣拉麵與高質感聚餐首選地帶。',
        'places': [
            {'id': 'bar', 'name': '小島酒場・信義', 'kind': 'bar', 'category': '酒吧微醺・深夜食堂', 'rating': '4.8', 'reviews': 680, 'price': '$300–600', 'lat': 25.0330, 'lng': 121.5650, 'image': 'photo-1514933651103-005eec06c04b', 'hot': '微醺首選', 'open_now': True},
            {'id': 'xy-yakitori', 'name': '炭火小町・信義', 'kind': 'restaurant', 'category': '燒肉・日式串燒居酒屋', 'rating': '4.7', 'reviews': 1150, 'price': '$350–650', 'lat': 25.0362, 'lng': 121.5668, 'image': 'photo-1552566626-52f8b828add9', 'hot': '下班必約', 'open_now': True},
            {'id': 'ramen-night', 'name': '湯屋雞白湯拉麵', 'kind': 'restaurant', 'category': '日式料理・深夜食堂', 'rating': '4.6', 'reviews': 1020, 'price': '$260–380', 'lat': 25.0348, 'lng': 121.5642, 'image': 'photo-1557872943-16a5ac26437e', 'hot': '濃郁熱湯', 'open_now': True},
            {'id': 'tea-oolong', 'name': '山霧烏龍茶飲', 'kind': 'drink', 'category': '手搖飲料店・茶飲', 'rating': '4.7', 'reviews': 520, 'price': '$60–95', 'lat': 25.0369, 'lng': 121.5660, 'image': 'photo-1558857563-b371033873b8', 'hot': '炭焙必喝', 'open_now': True},
        ],
    },
    {
        'id': 'raohe',
        'name': '饒河街觀光夜市',
        'kind': '夜市',
        'icon': '🔥',
        'rating': '4.6',
        'rank_label': '台北夜市第 2 名',
        'lat': 25.0509,
        'lng': 121.5776,
        'summary': '松山慈祐宮旁經典夜市，胡椒餅、藥燉排骨與百年麵線一條街吃透。',
        'places': [
            {'id': 'rh-pepper', 'name': '福州世祖胡椒餅', 'kind': 'restaurant', 'category': '台式小吃・排隊名店', 'rating': '4.4', 'reviews': 7840, 'price': '$60–120', 'lat': 25.0508, 'lng': 121.5774, 'image': 'photo-1504674900247-0877df9cc836', 'hot': '入口必買', 'open_now': True},
            {'id': 'rh-ribs', 'name': '陳董藥燉排骨', 'kind': 'restaurant', 'category': '深夜食堂・必比登推薦', 'rating': '4.3', 'reviews': 3290, 'price': '$100–180', 'lat': 25.0510, 'lng': 121.5762, 'image': 'photo-1569718212165-3a8278d5f624', 'hot': '暖胃名攤', 'open_now': True},
            {'id': 'rh-noodle', 'name': '東發號蚵仔麵線', 'kind': 'restaurant', 'category': '台式小吃・在地老店', 'rating': '4.2', 'reviews': 2410, 'price': '$70–140', 'lat': 25.0509, 'lng': 121.5758, 'image': 'photo-1555396273-367ea4eb4db5', 'hot': '百年老店', 'open_now': True},
            {'id': 'rh-luwei', 'name': '阿國滷味', 'kind': 'restaurant', 'category': '台式小吃・必比登推薦', 'rating': '4.3', 'reviews': 1680, 'price': '$80–180', 'lat': 25.0507, 'lng': 121.5771, 'image': 'photo-1547592180-85f173990554', 'hot': '冰鎮入味', 'open_now': True},
        ],
    },
]


def _hydrate_district_place(raw: dict, district_name: str) -> dict:
    item = dict(raw)
    photo_id = item.get('image') or FALLBACK_INTERIOR_BY_KIND.get(item.get('kind', 'restaurant'), 'photo-1555396273-367ea4eb4db5')
    item['photo_url'] = item.get('photo_url') or unsplash_url(photo_id, 440)
    item['thumb_url'] = item.get('thumb_url') or unsplash_url(photo_id, 180)
    item['maps_url'] = item.get('maps_url') or google_maps_search_url(item['name'], item['lat'], item['lng'])
    item['address'] = item.get('address') or district_name
    item['district_name'] = district_name
    item['source'] = item.get('source') or 'district'
    return item


FOOD_DISTRICTS = [
    {
        **d,
        'places': [_hydrate_district_place(p, d['name']) for p in d['places']],
    }
    for d in _RAW_DISTRICTS
]


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    """計算兩組經緯度之間的大圓距離（公尺）。"""
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return int(round(2 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))))


def format_distance(meters: int) -> str:
    """將公尺格式化為易讀距離文字（如 580 公尺、2.4 公里）。"""
    m = max(0, int(meters))
    if m < 1000:
        return f'{m} 公尺'
    return f'{m / 1000:.1f} 公里'


def nearby_districts(lat: float, lng: float, max_meters: int = 3000) -> tuple[list[dict], list[dict]]:
    """依目前位置回傳 (附近 max_meters 公尺內商圈／夜市, 其他台北熱門商圈／夜市)。"""
    within: list[dict] = []
    others: list[dict] = []
    for d in FOOD_DISTRICTS:
        dist = haversine_meters(lat, lng, d['lat'], d['lng'])
        entry = {**d, 'distance_m': dist, 'distance_text': format_distance(dist)}
        if dist <= max_meters:
            within.append(entry)
        else:
            others.append(entry)
    within.sort(key=lambda item: item['distance_m'])
    others.sort(key=lambda item: item['distance_m'])
    return within, others


def matching_preference_tags(place: dict, preferences: list[str]) -> list[str]:
    """回傳店家符合的所有使用者喜好標籤清單。"""
    prefs = [p.strip() for p in (preferences or []) if p and p.strip()]
    if not prefs:
        return []
    haystack = ' '.join([
        str(place.get('name', '')),
        str(place.get('category', '')),
        str(place.get('kind', '')),
        str(place.get('price', '')),
        str(place.get('address', '')),
        str(place.get('hot', '')),
    ]).lower()
    matched: list[str] = []
    for pref in prefs:
        if pref.lower() in haystack or any(kw.lower() in haystack for kw in PREFERENCE_KEYWORDS.get(pref, ())):
            matched.append(pref)
    return matched


def recommend_places_by_tags(
    places: list[dict],
    lat: float,
    lng: float,
    preferences: list[str],
    *,
    max_meters: int | None = 10000,
    selected_tag: str = '',
) -> list[dict]:
    """彙整店家並依使用者喜好標籤推薦附近 max_meters（預設 10 公里；None 表不限距離）內的美食。"""
    pool: list[dict] = []
    seen_ids: set[str] = set()
    seen_names: set[str] = set()

    def _add(item: dict) -> None:
        if item.get('lat') is None or item.get('lng') is None:
            return
        pid = str(item.get('id', ''))
        name = str(item.get('name', '')).strip()
        if pid in seen_ids or (name and name in seen_names):
            return
        seen_ids.add(pid)
        if name:
            seen_names.add(name)
        pool.append(dict(item))

    for p in places or []:
        _add(p)
    for d in FOOD_DISTRICTS:
        for p in d['places']:
            _add(p)
    for p in fallback_places('all'):
        _add(p)

    active_prefs = [selected_tag] if selected_tag else [p for p in (preferences or []) if p]
    results: list[dict] = []
    for p in pool:
        dist = haversine_meters(lat, lng, float(p['lat']), float(p['lng']))
        if max_meters is not None and dist > max_meters:
            continue
        matched = matching_preference_tags(p, active_prefs)
        if active_prefs and not matched:
            continue
        rating_num = 0.0
        try:
            rating_num = float(p.get('rating', 0))
        except (TypeError, ValueError):
            rating_num = 0.0
        results.append({
            **p,
            'distance_m': dist,
            'distance_text': format_distance(dist),
            'matched_tags': matched,
            '_rating_num': rating_num,
        })

    results.sort(key=lambda item: (-len(item['matched_tags']), -item['_rating_num'], item['distance_m']))
    for item in results:
        item.pop('_rating_num', None)
    return results
