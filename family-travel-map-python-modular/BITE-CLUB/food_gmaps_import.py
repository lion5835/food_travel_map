"""Google Maps 珍藏清單解析與一鍵轉移模組。

支援三種匯入來源：
1. Google Takeout 匯出檔（Saved Places.json / GeoJSON，以及「想去的地點.csv」「已儲存的地點.csv」等 CSV）
2. 貼上的 Google Maps 分享連結或店名清單（每行一筆）
3. 示範 Google Maps 珍藏清單組（用於原型快速體驗一鍵轉移流程）
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from urllib import parse

from food_places import (
    FALLBACK_INTERIOR_BY_KIND,
    FALLBACK_PLACES,
    FOOD_DISTRICTS,
    google_maps_search_url,
    infer_kind,
    unsplash_url,
)

_COORD_AT_RE = re.compile(r'@(-?\d+\.\d+),(-?\d+\.\d+)')
_COORD_BANG_RE = re.compile(r'!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)')
_COORD_Q_RE = re.compile(r'[?&](?:q|ll)=(-?\d+\.\d+),(-?\d+\.\d+)')
_PLACE_PATH_RE = re.compile(r'/maps/place/([^/@?]+)')

# 供原型快速體驗的模擬 Google Maps 珍藏清單
DEMO_GMAPS_LISTS: dict[str, dict] = {
    'starred': {
        'label_zh': '⭐ 星號地點',
        'label_en': '⭐ Starred Places',
        'place_ids': ['yk-beef', 'gg-guabao', 'cafe-roast'],
    },
    'want_to_go': {
        'label_zh': '🚩 想去的店',
        'label_en': '🚩 Want to Go',
        'place_ids': ['zs-ramen', 'nj-chicken', 'yk-baishui'],
    },
    'favorites': {
        'label_zh': '❤️ 口袋愛店',
        'label_en': '❤️ Favorites',
        'place_ids': ['noodle', 'xy-yakitori'],
    },
}


def _known_place_index() -> dict[str, dict]:
    idx: dict[str, dict] = {}
    for p in FALLBACK_PLACES:
        idx[p['id']] = dict(p)
    for d in FOOD_DISTRICTS:
        for p in d['places']:
            idx.setdefault(p['id'], dict(p))
    return idx


def _match_known_by_name(name: str) -> dict | None:
    clean = (name or '').strip().lower()
    if not clean:
        return None
    for p in _known_place_index().values():
        pname = (p.get('name') or '').lower()
        if clean == pname or (len(clean) >= 2 and (clean in pname or pname in clean)):
            return dict(p)
    return None


def _extract_coords_from_url(url: str) -> tuple[float, float] | None:
    if not url:
        return None
    for pattern in (_COORD_BANG_RE, _COORD_AT_RE, _COORD_Q_RE):
        m = pattern.search(url)
        if m:
            try:
                return float(m.group(1)), float(m.group(2))
            except ValueError:
                pass
    return None


def _extract_name_from_url(url: str) -> str:
    m = _PLACE_PATH_RE.search(url or '')
    if m:
        return parse.unquote_plus(m.group(1)).strip()
    return ''


def _stable_demo_coords(name: str) -> tuple[float, float]:
    """若匯入資料僅有店名無座標，先給予台北核心區內可點擊檢視的穩定預設座標。"""
    digest = hashlib.md5(name.encode('utf-8')).hexdigest()
    off_lat = (int(digest[:4], 16) % 360 - 180) * 0.00018
    off_lng = (int(digest[4:8], 16) % 360 - 180) * 0.00018
    return round(25.036 + off_lat, 5), round(121.535 + off_lng, 5)


def _build_imported_place(
    name: str,
    lat: float | None = None,
    lng: float | None = None,
    maps_url: str = '',
    note: str = '',
    list_name: str = 'Google Maps 珍藏',
) -> dict:
    clean_name = (name or '').strip()
    matched = _match_known_by_name(clean_name)
    if matched:
        matched['saved'] = True
        matched['imported_from'] = list_name
        if note:
            matched['import_note'] = note
        if maps_url:
            matched['maps_url'] = maps_url
        return matched

    if lat is None or lng is None:
        coords = _extract_coords_from_url(maps_url)
        if coords:
            lat, lng = coords
        else:
            lat, lng = _stable_demo_coords(clean_name)

    kind = infer_kind('', note, clean_name, 'all')
    photo_id = FALLBACK_INTERIOR_BY_KIND.get(kind, 'photo-1555396273-367ea4eb4db5')
    pid = 'gimp-' + hashlib.sha1(f'{clean_name}:{lat:.4f}:{lng:.4f}'.encode('utf-8')).hexdigest()[:10]
    return {
        'id': pid,
        'name': clean_name,
        'kind': kind,
        'category': note[:24] if note else list_name,
        'rating': '4.6',
        'reviews': 0,
        'price': '$200–450',
        'lat': float(lat),
        'lng': float(lng),
        'photo_url': unsplash_url(photo_id, 440),
        'thumb_url': unsplash_url(photo_id, 160),
        'maps_url': maps_url or google_maps_search_url(clean_name, float(lat), float(lng)),
        'open_now': True,
        'saved': True,
        'imported_from': list_name,
        'import_note': note,
        'source': 'google_import',
    }


def parse_google_takeout_json(raw_text: str, list_name: str = 'Google Maps 珍藏') -> list[dict]:
    """解析 Google Takeout 匯出的 Saved Places.json (GeoJSON FeatureCollection)。"""
    data = json.loads(raw_text)
    features = data.get('features') if isinstance(data, dict) else (data if isinstance(data, list) else [])
    imported: list[dict] = []
    seen: set[str] = set()
    for feat in features or []:
        if not isinstance(feat, dict):
            continue
        props = feat.get('properties') or {}
        loc = props.get('Location') or props.get('location') or {}
        name = (
            props.get('Title')
            or loc.get('Business Name')
            or props.get('name')
            or ''
        ).strip()
        maps_url = (
            props.get('Google Maps URL')
            or props.get('google_maps_url')
            or props.get('url')
            or ''
        ).strip()
        if not name and maps_url:
            name = _extract_name_from_url(maps_url)
        if not name:
            continue

        lat = lng = None
        geom = feat.get('geometry') or {}
        coords = geom.get('coordinates')
        if isinstance(coords, (list, tuple)) and len(coords) >= 2:
            try:
                c_lng, c_lat = float(coords[0]), float(coords[1])
                if -90 <= c_lat <= 90 and -180 <= c_lng <= 180 and (c_lat != 0 or c_lng != 0):
                    lat, lng = c_lat, c_lng
            except (TypeError, ValueError):
                pass
        if lat is None and isinstance(loc, dict):
            geo = loc.get('Geo Coordinates') or {}
            if geo.get('Latitude') and geo.get('Longitude'):
                try:
                    lat, lng = float(geo['Latitude']), float(geo['Longitude'])
                except (TypeError, ValueError):
                    pass

        note = (props.get('Comment') or props.get('Note') or loc.get('Address') or '').strip()
        place = _build_imported_place(name, lat, lng, maps_url, note, list_name)
        if place['id'] not in seen:
            seen.add(place['id'])
            imported.append(place)
    return imported


def parse_google_takeout_csv(raw_text: str, list_name: str = 'Google Maps 清單') -> list[dict]:
    """解析 Google Takeout 匯出的珍藏清單 CSV（欄位：Title, Note, URL, Tags, Comment）。"""
    text = raw_text.lstrip('\ufeff')
    reader = csv.DictReader(io.StringIO(text))
    imported: list[dict] = []
    seen: set[str] = set()
    for row in reader:
        if not isinstance(row, dict):
            continue
        flat_vals: list[str] = []
        norm: dict[str, str] = {}
        for k, v in row.items():
            if k is None:
                if isinstance(v, list):
                    flat_vals.extend(str(item or '').strip() for item in v)
                elif v:
                    flat_vals.append(str(v).strip())
                continue
            val = str(v or '').strip()
            norm[str(k).strip().lower()] = val
            if val:
                flat_vals.append(val)
        name = norm.get('title') or norm.get('name') or norm.get('標題') or norm.get('名稱') or ''
        url = norm.get('url') or norm.get('google maps url') or norm.get('網址') or ''
        note = norm.get('note') or norm.get('comment') or norm.get('tags') or norm.get('備註') or ''
        if not name and url:
            name = _extract_name_from_url(url)
        if not name:
            continue
        coords = _extract_coords_from_url(url) or _extract_coords_from_url(','.join(flat_vals))
        lat, lng = coords if coords else (None, None)
        place = _build_imported_place(name, lat, lng, url, note, list_name)
        if place['id'] not in seen:
            seen.add(place['id'])
            imported.append(place)
    return imported


def parse_pasted_gmaps_text(raw_text: str, list_name: str = 'Google Maps 貼上匯入') -> list[dict]:
    """解析使用者直接貼上的 Google Maps 連結或多行店名清單。"""
    imported: list[dict] = []
    seen: set[str] = set()
    for raw_line in (raw_text or '').splitlines():
        line = raw_line.strip().lstrip('•-·*0123456789.、 ')
        if not line:
            continue
        url = ''
        name = ''
        if 'http://' in line or 'https://' in line:
            parts = line.split()
            url = next((p for p in parts if p.startswith(('http://', 'https://'))), '')
            non_url = ' '.join(p for p in parts if p != url).strip(' -—｜|')
            name = non_url or _extract_name_from_url(url)
        else:
            name = line
        if not name:
            continue
        place = _build_imported_place(name, None, None, url, '', list_name)
        if place['id'] not in seen:
            seen.add(place['id'])
            imported.append(place)
    return imported


def parse_uploaded_gmaps_file(filename: str, content_bytes: bytes) -> list[dict]:
    """自動依副檔名與內容格式解析 Google Takeout JSON / CSV 珍藏檔案。"""
    text = content_bytes.decode('utf-8-sig', errors='replace').strip()
    if not text:
        return []
    fname = (filename or '').strip()
    list_label = fname.rsplit('.', 1)[0] if '.' in fname else (fname or 'Google Maps 珍藏')
    if fname.lower().endswith('.json') or text.startswith('{') or text.startswith('['):
        return parse_google_takeout_json(text, list_name=list_label)
    if fname.lower().endswith('.csv') or ',' in text.splitlines()[0]:
        return parse_google_takeout_csv(text, list_name=list_label)
    return parse_pasted_gmaps_text(text, list_name=list_label)


def get_demo_gmaps_places(selected_lists: list[str] | None = None) -> list[dict]:
    """回傳示範 Google Maps 珍藏清單中的店家（供無 OAuth 金鑰時一鍵體驗完整轉移流程）。"""
    idx = _known_place_index()
    keys = selected_lists if selected_lists is not None else list(DEMO_GMAPS_LISTS.keys())
    places: list[dict] = []
    seen: set[str] = set()
    for key in keys:
        meta = DEMO_GMAPS_LISTS.get(key)
        if not meta:
            continue
        for pid in meta['place_ids']:
            if pid in idx and pid not in seen:
                p = dict(idx[pid])
                p['saved'] = True
                p['imported_from'] = meta['label_zh']
                places.append(p)
                seen.add(pid)
    return places
