"""生活化美食地圖互動原型；支援連結 Google Maps Places API (New) 搜尋附近餐廳、飲料店與咖啡館。"""
from datetime import date, datetime
import calendar
import json
import os
import random
import re

from fastapi import HTTPException, Request, Response
from nicegui import app, run, ui

import auth
from food_gmaps_import import (
    DEMO_GMAPS_LISTS,
    get_demo_gmaps_places,
    parse_pasted_gmaps_text,
    parse_uploaded_gmaps_file,
)
from food_i18n import (
    detect_text_lang,
    format_distance_i18n,
    localize_place,
    t_chat_text,
    t_district_field,
    t_event_field,
    t_person_name,
    t_place_category,
    t_place_name,
    t_post_comment,
    t_post_place,
    t_post_text,
    t_profile_field,
    t_profile_name,
    t_term,
    tr,
    translate_chat_message,
)
from food_meetup_planner import GROUP_TIERS, recommend_meetup_venues, suggest_meetup_itinerary, tier_for_people
from food_solo_planner import FEATURE_META, describe_gps_area, parse_free_time_prompt, plan_solo_route
from food_places import (
    CATEGORY_META,
    DEMO_LOCATIONS,
    FOOD_DISTRICTS,
    fallback_places,
    fetch_google_photo,
    filter_map_places,
    format_distance,
    haversine_meters,
    nearby_districts,
    recommend_places_by_tags,
    search_places,
    set_runtime_key,
)


@app.get('/api/food/photo')
async def food_photo_proxy(request: Request, name: str, max_width: int = 440):
    referer = f'{request.url.scheme}://{request.url.netloc}/'
    try:
        data, content_type = await run.io_bound(fetch_google_photo, name, max_width, None, referer)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail='無法載入 Google Maps 店家照片') from exc
    return Response(content=data, media_type=content_type, headers={'Cache-Control': 'public, max-age=3600'})


PLACES = fallback_places('all')

POSTS = [
    {'id': 'p0', 'creators': ['me'], 'user': '林同學', 'handle': '@today.bite', 'avatar': '林', 'place': '木光手沖咖啡館', 'lat': 25.0206, 'lng': 121.5356, 'text': '午後找了個靠窗座位喝手沖耶加雪菲，安靜又舒服，一個人坐著看書剛剛好。', 'image': 'photo-1495474472287-4d71bcdd2085', 'images': ['photo-1495474472287-4d71bcdd2085', 'photo-1501339847302-ac426a4a7cbb', 'photo-1551024709-8f23befc6f87'], 'collage_style': 'split3', 'card_h': 245, 'likes': 19, 'comments': 4, 'reposts': 3, 'shares': 2, 'comment_list': [{'user': '米米散步中', 'text': '靠窗位置超棒！'}], 'time': '8 分鐘前', 'tag': '一個人的咖啡時光', 'from_friend': True},
    {'id': 'p1', 'creators': ['fish'], 'user': '小魚今天吃什麼', 'handle': '@fish.eats', 'avatar': '🐟', 'place': '老張牛肉麵・公館', 'lat': 25.0155, 'lng': 121.5338, 'text': '下雨天就是要來一碗紅燒牛肉麵。麵條可以選粗的，湯頭喝到最後一口還是很香。有人也有公館口袋名單嗎？', 'image': 'photo-1569718212165-3a8278d5f624', 'images': ['photo-1569718212165-3a8278d5f624', 'photo-1528605248644-14dd04022da1', 'photo-1496116218417-1a781b1c416c'], 'collage_style': 'split3', 'card_h': 285, 'likes': 28, 'comments': 6, 'reposts': 5, 'shares': 4, 'comment_list': [{'user': '阿凱', 'text': '這家粗麵真的 Q！'}], 'time': '12 分鐘前', 'tag': '雨天療癒', 'from_friend': True},
    {'id': 'p2', 'creators': ['zhe'], 'user': '阿哲的下班地圖', 'handle': '@zhe.afterwork', 'avatar': '🧑🏻‍🍳', 'place': '小島酒場・信義', 'lat': 25.0358, 'lng': 121.5655, 'text': '今晚想找人一起喝一杯，不用尬聊的那種。吧台有幾款很順口的水果調酒，一個人來也很舒服。', 'image': 'photo-1515169067868-5387ec356754', 'images': ['photo-1515169067868-5387ec356754', 'photo-1514933651103-005eec06c04b', 'photo-1511632765486-a01980e01a18', 'photo-1552566626-52f8b828add9'], 'collage_style': 'grid4', 'card_h': 235, 'likes': 43, 'comments': 12, 'reposts': 9, 'shares': 7, 'comment_list': [{'user': '小安', 'text': '已收藏，下次下班去！'}], 'time': '38 分鐘前', 'tag': '今晚有人嗎', 'from_friend': False},
    {'id': 'p3', 'creators': ['mimi', 'me'], 'user': '米米散步中', 'handle': '@mimi.walks', 'avatar': '🐈', 'place': '阿嬤的飯桌・中山', 'lat': 25.0528, 'lng': 121.5221, 'text': '和林同學一起來吃巷子裡的家常菜，點了四道剛剛好。最喜歡那盤煎蛋，邊邊脆脆的，像回家吃飯。', 'image': 'photo-1528605248644-14dd04022da1', 'images': ['photo-1528605248644-14dd04022da1', 'photo-1547592180-85f173990554', 'photo-1543269865-cbf427effbad', 'photo-1504674900247-0877df9cc836'], 'collage_style': 'grid4', 'card_h': 275, 'likes': 24, 'comments': 5, 'reposts': 4, 'shares': 3, 'comment_list': [{'user': '小魚今天吃什麼', 'text': '煎蛋看起來超下飯～'}], 'time': '1 小時前', 'tag': '聯合打卡', 'from_friend': True},
    {'id': 'p4', 'creators': ['anna', 'me'], 'user': '小安', 'handle': '@anna.bites', 'avatar': '🧑🏻‍🦰', 'place': '山霧烏龍茶飲', 'lat': 25.0341, 'lng': 121.5435, 'text': '下班散步順路買一杯無糖炭焙烏龍，茶香超乾淨，還遇到剛出爐的小點心！', 'image': 'photo-1543269865-cbf427effbad', 'images': ['photo-1543269865-cbf427effbad', 'photo-1558857563-b371033873b8', 'photo-1554118811-1e0d58224f24'], 'collage_style': 'split3', 'card_h': 250, 'likes': 31, 'comments': 7, 'reposts': 6, 'shares': 5, 'comment_list': [], 'time': '2 小時前', 'tag': '聯合打卡', 'from_friend': True},
    {'id': 'p5', 'creators': ['kai'], 'user': '阿凱', 'handle': '@kai.ramen', 'avatar': '🧑🏻', 'place': '湯屋雞白湯拉麵', 'lat': 25.0156, 'lng': 121.5345, 'text': '濃郁但不膩口的雞白湯，叉燒炙燒過香氣十足，配半熟溏心蛋完美收尾。', 'image': 'photo-1557872943-16a5ac26437e', 'images': ['photo-1557872943-16a5ac26437e', 'photo-1552566626-52f8b828add9', 'photo-1555396273-367ea4eb4db5'], 'collage_style': 'split3', 'card_h': 230, 'likes': 36, 'comments': 9, 'reposts': 8, 'shares': 6, 'comment_list': [], 'time': '3 小時前', 'tag': '拉麵控', 'from_friend': True},
]

EVENT_FOODS = ['串燒', '台式小吃', '火鍋', '日式料理', '燒肉', '熱炒', '酒吧小食']
EVENT_BUDGETS = ['不限', '$300 以下', '$300–600', '$600 以上']
EVENT_PURPOSES = ['朋友聚餐', '交友', '約會', '下班小酌', '純吃飯']

HOST_PROFILES = {
    'anna': {'name':'小安', 'avatar':'🧑🏻‍🦰', 'age':'27 歲', 'area':'台北・信義', 'bio':'下班後想認識新飯友，最常找串燒和居酒屋。', 'foods':['串燒','日式料理'], 'stats':[('貼文','18'),('飯友','126'),('飯局','4')]},
    'kai': {'name':'阿凱', 'avatar':'🧑🏻', 'age':'29 歲', 'area':'台北・公館', 'bio':'拉麵愛好者，週末喜歡邊散步邊找巷弄小店。', 'foods':['台式小吃','牛肉麵'], 'stats':[('貼文','12'),('飯友','84'),('飯局','3')]},
    'mimi': {'name':'米米散步中', 'avatar':'🐈', 'age':'25 歲', 'area':'台北・中山', 'bio':'喜歡巷弄家常菜和午後手沖咖啡。', 'foods':['家常台菜','咖啡','甜點'], 'stats':[('貼文','21'),('飯友','95'),('飯局','2')]},
    'zhe': {'name':'阿哲的下班地圖', 'avatar':'🧑🏻‍🍳', 'age':'30 歲', 'area':'台北・信義', 'bio':'收集台北適合一個人坐吧台的小酒館與深夜食堂。', 'foods':['酒吧微醺','燒肉','拉麵'], 'stats':[('貼文','34'),('飯友','210'),('飯局','6')]},
    'fish': {'name':'小魚今天吃什麼', 'avatar':'🐟', 'age':'26 歲', 'area':'台北・公館', 'bio':'熱愛熱湯麵食與巷弄老店，雨天必吃紅燒牛肉麵。', 'foods':['牛肉麵','台式小吃'], 'stats':[('貼文','15'),('飯友','72'),('飯局','2')]},
    'alex': {'name':'Alex', 'avatar':'🗽', 'age':'28 歲', 'area':'台北・大安', 'bio':'來自紐約的吃貨旅人，正在台北尋找必吃牛肉麵、夜市小吃與手沖咖啡。', 'foods':['牛肉麵','台式小吃','咖啡'], 'stats':[('貼文','9'),('飯友','64'),('飯局','2')]},
}

FRIEND_CHATS = [
    {
        'id': 'f1',
        'profile_id': 'anna',
        'name': '小安',
        'avatar': '🧑🏻‍🦰',
        'online': True,
        'unread': 2,
        'last_time': '剛剛',
        'last_ts': 10000,
        'last_message': '那家串燒我訂 19:30，捷運站見！',
        'messages': [
            {'sender': '小安', 'avatar': '🧑🏻‍🦰', 'is_me': False, 'text': '哈囉！今晚下班有空一起吃串燒嗎？', 'time': '18:05'},
            {'sender': 'me', 'avatar': '林', 'is_me': True, 'text': '好呀！大概幾點方便？', 'time': '18:10', 'read': True},
            {'sender': '小安', 'avatar': '🧑🏻‍🦰', 'is_me': False, 'text': '那家串燒我訂 19:30，捷運站見！', 'time': '剛剛'},
        ],
    },
    {
        'id': 'f4',
        'profile_id': 'alex',
        'name': 'Alex',
        'avatar': '🗽',
        'online': True,
        'unread': 1,
        'last_time': '5 分鐘前',
        'last_ts': 9700,
        'last_message': "Let's grab dinner tonight if you're free!",
        'messages': [
            {'sender': 'Alex', 'avatar': '🗽', 'is_me': False, 'text': "Hey! Just landed in Taipei—any must-try beef noodle spots near NTU?", 'time': '12:40'},
            {'sender': 'Alex', 'avatar': '🗽', 'is_me': False, 'text': "Let's grab dinner tonight if you're free!", 'time': '12:42'},
        ],
    },
    {
        'id': 'f2',
        'profile_id': 'mimi',
        'name': '米米散步中',
        'avatar': '🐈',
        'online': True,
        'unread': 1,
        'last_time': '18 分鐘',
        'last_ts': 8900,
        'last_message': '傳了一份中山區吃喝地圖給你',
        'messages': [
            {'sender': '米米散步中', 'avatar': '🐈', 'is_me': False, 'text': '這家阿嬤的飯桌煎蛋真的超好吃，推薦你去！', 'time': '17:40', 'place_id': 'rice'},
            {'sender': '米米散步中', 'avatar': '🐈', 'is_me': False, 'text': '傳了一份中山區吃喝地圖給你', 'time': '18 分鐘'},
        ],
    },
    {
        'id': 'f3',
        'profile_id': 'zhe',
        'name': '阿哲的下班地圖',
        'avatar': '🧑🏻‍🍳',
        'online': False,
        'unread': 0,
        'last_time': '昨天',
        'last_ts': 3000,
        'last_message': '你也喜歡吧台位嗎？',
        'messages': [
            {'sender': 'me', 'avatar': '林', 'is_me': True, 'text': '你上次分享的小島酒場看起來超放鬆！', 'time': '昨天 21:12', 'read': True},
            {'sender': '阿哲的下班地圖', 'avatar': '🧑🏻‍🍳', 'is_me': False, 'text': '你也喜歡吧台位嗎？', 'time': '昨天'},
        ],
    },
]

CHAT_GROUPS = [
    {'id':'g1','name':'台北夜市散步團','avatar':'🍢','topic':'夜市吃喝與週末覓食','members':42,'last_time':'38 分鐘前','last_ts':7700,'last_message':'阿凱：我晚點到，先幫我留一份。','messages':[{'sender':'小安','avatar':'🧑🏻‍🦰','is_me':False,'text':'今天饒河見！我想吃胡椒餅。','time':'18:20'},{'sender':'阿凱','avatar':'🧑🏻','is_me':False,'text':'我晚點到，先幫我留一份。','time':'18:26'}]},
    {'id':'g2','name':'一個人也要吃好','avatar':'🍜','topic':'分享一個人用餐友善的店','members':18,'last_time':'昨天','last_ts':2800,'last_message':'米米：中山站附近新開了一家。','messages':[{'sender':'米米散步中','avatar':'🐈','is_me':False,'text':'中山站附近新開了一家小店，下次來試試。','time':'昨天'}]},
    {'id':'g3','name':'甜點週末巡禮','avatar':'🍰','topic':'甜點、咖啡與週末約吃','members':31,'last_time':'週一','last_ts':1000,'last_message':'本週想去大安區吃巴斯克。','messages':[{'sender':'甜點控小柔','avatar':'🍰','is_me':False,'text':'本週想去大安區吃巴斯克，有人一起嗎？','time':'週一'}]},
]

STRANGER_CHATS = [
    {
        'id': 's1',
        'name': '甜點控小柔',
        'avatar': '🍰',
        'online': False,
        'last_time': '2 小時前',
        'last_ts': 6000,
        'last_message': '嗨！看到你打卡木光咖啡，那家巴斯克好吃嗎？',
        'messages': [
            {'sender': '甜點控小柔', 'avatar': '🍰', 'is_me': False, 'text': '嗨！看到你打卡木光咖啡，那家巴斯克好吃嗎？', 'time': '10:15'},
        ],
    },
    {
        'id': 's2',
        'name': '拉麵獵人小宇',
        'avatar': '🍜',
        'online': True,
        'last_time': '昨天',
        'last_ts': 2500,
        'last_message': '請問週六公館拉麵散步團還可以加一嗎？',
        'messages': [
            {'sender': '拉麵獵人小宇', 'avatar': '🍜', 'is_me': False, 'text': '請問週六公館拉麵散步團還可以加一嗎？', 'time': '昨天 22:05'},
        ],
    },
]


@ui.page('/food',title='咬一口｜BITE CLUB')
async def food_home(request: Request):
    origin_referer = f'{request.url.scheme}://{request.url.netloc}/'
    ui.colors(primary='#1d6b52',secondary='#d8f16a',accent='#ed684f')
    ui.add_head_html(
        '<meta name="referrer" content="strict-origin-when-cross-origin">'
        '<link rel="preconnect" href="https://fonts.googleapis.com">'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
        '<link href="https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=Noto+Sans+TC:wght@400;500;600;700&display=swap" rel="stylesheet">'
        '<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">'
        '<link rel="stylesheet" href="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css">'
        '<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>'
        '<script src="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js"></script>'
        '<script src="https://unpkg.com/@maplibre/maplibre-gl-leaflet@0.0.22/leaflet-maplibre-gl.js"></script>'
        '<script src="/travel-assets/food_map.js?v=26"></script>'
        '<script>(function(){if(window.__biteRotInit)return;window.__biteRotInit=true;var io=null,rootEl=null;function ensureIO(){var r=document.querySelector(".bite-shell");if(io&&rootEl===r)return io;if(io)io.disconnect();rootEl=r;io=new IntersectionObserver(function(entries){entries.forEach(function(en){en.target.classList.toggle("is-rotating",en.isIntersecting);});},{root:r||null,rootMargin:"0px 0px -50% 0px",threshold:0});return io;}function scan(){var obs=ensureIO();document.querySelectorAll(".bite-media-rotator").forEach(function(el){if(!el.dataset.rotObs){el.dataset.rotObs="1";obs.observe(el);}});}window.addEventListener("DOMContentLoaded",function(){scan();new MutationObserver(scan).observe(document.body,{childList:true,subtree:true});});setTimeout(scan,300);})();</script>'
    )
    ui.add_css('''
        :root{--ink:#172e29;--muted:#75817c;--paper:#f4f6f2;--white:#fff;--line:#e6ebe6;--leaf:#1d6b52;--lime:#d8f16a;--coral:#ed684f;--sun:#f6c64c;--phone-w:402px;--phone-h:min(874px,calc(100dvh - 28px))}
        html,body{margin:0;padding:0;min-height:100dvh;background:radial-gradient(circle at 50% 0%,#e9efe9 0%,#d7e0da 100%);color:var(--ink);font-family:'Noto Sans TC',sans-serif}
        .q-notifications__list--top{top:22px!important;left:50%!important;right:auto!important;transform:translateX(-50%)!important;width:min(366px,calc(100vw - 28px))!important}
        .q-notification{border-radius:14px!important;box-shadow:0 8px 24px rgba(23,46,41,.18)!important}
        .q-dialog__inner>.q-card{max-width:min(374px,calc(100vw - 24px))!important;border-radius:20px!important}
        .nicegui-content{padding:14px 0!important;gap:0!important;min-height:100dvh;display:flex!important;align-items:center;justify-content:center}
        .bite-phone-stage{width:100%;display:flex;align-items:center;justify-content:center}
        .bite-phone-bezel{position:relative;padding:10px;border-radius:56px;background:linear-gradient(145deg,#2a2e33 0%,#15181b 55%,#25292e 100%);box-shadow:0 28px 72px rgba(14,32,26,.34),0 4px 16px rgba(14,32,26,.18),inset 0 0 0 1.5px rgba(255,255,255,.16);flex:none}
        .bite-phone-screen{position:relative;width:var(--phone-w);height:var(--phone-h);border-radius:46px;overflow:hidden;background:var(--paper);transform:translateZ(0);box-shadow:inset 0 0 0 1px rgba(0,0,0,.08)}
        .bite-phone-statusbar{position:sticky;top:0;z-index:960;height:38px;width:100%;padding:0 22px;display:flex;align-items:center;justify-content:space-between;background:#fff;color:#172e29;font-size:12px;font-weight:700;letter-spacing:.2px;user-select:none;flex:none}
        .bite-phone-island{position:absolute;left:50%;top:8px;transform:translateX(-50%);width:104px;height:24px;border-radius:999px;background:#0d0f11;box-shadow:inset 0 0 0 1px rgba(255,255,255,.08)}
        .bite-phone-status-icons{display:flex;align-items:center;gap:5px;font-size:11px}
        .bite-phone-homebar{position:fixed;left:50%;bottom:5px;transform:translateX(-50%);z-index:1010;width:124px;height:4px;border-radius:999px;background:rgba(23,46,41,.22);pointer-events:none}
        .bite-shell{height:100%;width:100%;display:flex;flex-direction:column;overflow-y:auto;overflow-x:hidden;scrollbar-width:none;background:var(--paper)}
        .bite-shell::-webkit-scrollbar{display:none}
        .bite-shell:has(.bite-body.map-focus){overflow:hidden}
        .bite-shell:has(.bite-profile-head){background:#ffffff!important}
        .bite-profile-head{width:100%;background:#ffffff;border:none;border-radius:0;box-shadow:none;padding:6px 2px 14px;margin-bottom:8px}
        .bite-ig-stat-num{font-size:17px;font-weight:800;color:#172e29;line-height:1.15}
        .bite-ig-stat-lbl{font-size:11px;font-weight:600;color:#75817c;margin-top:2px}
        .bite-social-chip{display:inline-flex;align-items:center;gap:5px;padding:4px 10px 4px 7px;border-radius:999px;background:#f4f7f5;border:1px solid #e3ece7;color:#1c332b;font-size:11.5px;font-weight:600;text-decoration:none;transition:background .12s,border-color .12s}
        .bite-social-chip:hover{background:#e7f2ec;border-color:#bdd8c9;color:#14513f}
        .bite-pm-tabs{display:grid;grid-template-columns:repeat(4,1fr);border-bottom:1px solid #e6ece8;width:100%;margin-top:4px}
        .bite-pm-tab{text-align:center;padding:8px 2px;font-size:12.5px;font-weight:700;color:#75817c;cursor:pointer;border-bottom:2px solid transparent;transition:color .14s,border-color .14s;user-select:none}
        .bite-pm-tab.is-active{color:#14513f;border-bottom-color:#14513f}
        .bite-pm-photo-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:4px;width:100%}
        .bite-pm-photo-tile{position:relative;aspect-ratio:1/1;border-radius:8px;overflow:hidden;background:#eef3f0;cursor:pointer}
        .bite-pm-photo-tile img{width:100%;height:100%;object-fit:cover;display:block}
        .bite-pm-lightbox{position:relative;width:100vw;height:100dvh;background:#f7f8f6;overflow:hidden;display:flex;align-items:center;justify-content:center;cursor:pointer}
        .body--dark .bite-pm-lightbox{background:#0a0e0c}
        @media (prefers-color-scheme:dark){.bite-pm-lightbox{background:#0a0e0c}}
        .bite-pm-lb-hud{transition:opacity .2s ease}
        .bite-pm-lb-hud.is-hidden{opacity:0;pointer-events:none}
        .bite-pm-lb-bottom{position:absolute;left:0;right:0;bottom:0;z-index:5;padding:28px 18px 26px;background:linear-gradient(to top,rgba(10,18,14,.78) 0%,rgba(10,18,14,.32) 60%,rgba(10,18,14,0) 100%);display:flex;align-items:flex-end;justify-content:space-between;gap:12px}
        .bite-shell:has(.bite-body.map-focus) .bite-phone-statusbar{position:fixed;top:0;left:0;right:0;background:rgba(255,255,255,.72);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px)}
        .bite-top{height:50px;width:100%;flex:none;background:#fff;border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;padding:0 12px;position:sticky;top:38px;z-index:900}
        .bite-shell:has(.bite-body.map-focus) .bite-top{position:fixed;top:38px;left:0;right:0;background:rgba(255,255,255,.76);border-bottom-color:rgba(255,255,255,.45);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px)}
        .bite-brand{display:flex;align-items:center;gap:6px;font-weight:700;font-size:17px;letter-spacing:0}
        .bite-top-center-title{position:absolute;left:50%;transform:translateX(-50%);font-size:16px;font-weight:700;color:#172e29;letter-spacing:.5px;pointer-events:none}
        .bite-top-discover-search{width:34px;height:34px;min-width:34px!important;min-height:34px!important;border-radius:999px!important;background:#f0f4f1!important;color:#14513f!important}
        .bite-top-discover-search .q-icon{font-size:20px!important;color:#14513f!important}
        .bite-top-pill-search{flex:1 1 auto;min-width:0;max-width:214px}
        .bite-top-pill-search .q-field__control{height:32px!important;min-height:32px!important;border-radius:999px!important;background:#f3f6f4!important;padding:0 10px!important}
        .bite-top-pill-search .q-field__marginal{height:32px!important}
        .bite-top-pill-search input{font-size:12px!important}
        .bite-mark{width:30px;height:30px;border-radius:10px;background:var(--leaf);color:var(--lime);display:grid;place-items:center;font-size:16px}
        .bite-search{width:100%}
        .bite-body{display:flex;flex-direction:column;width:100%;min-width:0;margin:0;padding:10px 12px 104px;flex:1;align-items:stretch;gap:12px}
        .bite-body.map-hidden{display:flex;flex-direction:column;align-items:stretch;width:100%;max-width:none;margin:0;padding:8px 12px 104px;gap:0}
        .bite-body.map-hidden:has(.bite-chat-room){padding:4px 12px 92px;height:calc(100% - 88px);min-height:0}
        .bite-body.map-hidden .bite-map-panel{display:none!important}
        .bite-body.map-hidden .bite-main{width:100%;margin:0;padding:0}
        .bite-body.map-hub{display:flex;flex-direction:column;align-items:stretch;width:100%;max-width:none;margin:0;padding:10px 12px 104px;gap:14px}
        .bite-body.map-hub .bite-map-panel{order:1;position:relative;top:auto;width:100%;height:244px;border-radius:20px;overflow:hidden;border:1px solid var(--line);box-shadow:0 6px 20px rgba(23,46,41,.08);padding:0!important;gap:0!important;background:#eef0f2}
        .bite-body.map-hub .bite-map{height:100%;width:100%;border-radius:20px;overflow:hidden}
        .bite-body.map-hub .bite-map-head,.bite-body.map-hub .bite-map-filters,.bite-body.map-hub .leaflet-control-zoom{display:none!important}
        .bite-body.map-hub .bite-main{order:2;width:100%;margin:0;padding:0}
        .bite-hub-map-overlay{display:none}
        .bite-body.map-hub .bite-hub-map-overlay{position:absolute;inset:0;z-index:650;display:flex;flex-direction:column;justify-content:space-between;padding:10px;pointer-events:none}
        .bite-hub-map-hit{position:absolute;inset:0;z-index:0;cursor:pointer;pointer-events:auto}
        .bite-hub-map-top,.bite-hub-map-bottom{position:relative;z-index:2;display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap}
        .bite-hub-map-top>*,.bite-hub-map-bottom>*{pointer-events:auto}
        .bite-hub-map-badge{display:inline-flex;align-items:center;gap:5px;padding:5px 10px;border-radius:999px;background:rgba(255,255,255,.92);color:#17372b;font-size:11px;font-weight:700;box-shadow:0 4px 12px rgba(23,46,41,.14);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px)}
        .bite-hub-loc-btn{min-height:30px!important;padding:0 10px!important;border-radius:999px!important;background:rgba(255,255,255,.94)!important;border:1px solid rgba(230,235,230,.95)!important;color:#17372b!important;font-size:11px!important;font-weight:700!important;box-shadow:0 4px 12px rgba(23,46,41,.14);backdrop-filter:blur(10px)}
        .bite-hub-expand-btn{width:34px!important;height:34px!important;min-width:34px!important;min-height:34px!important;padding:0!important;border-radius:50%!important;background:rgba(20,81,63,.92)!important;color:#fff!important;box-shadow:0 5px 14px rgba(20,81,63,.34);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px)}
        .bite-hub-expand-btn .q-btn__content,.bite-hub-expand-btn .q-icon{color:#fff!important;font-size:17px!important}
        .bite-hub-itin-btn{min-height:32px!important;padding:0 16px!important;min-width:146px;border-radius:999px!important;background:rgba(255,255,255,.95)!important;border:1px solid rgba(230,235,230,.95)!important;color:#14513f!important;font-size:11.5px!important;font-weight:700!important;box-shadow:0 4px 12px rgba(23,46,41,.14);backdrop-filter:blur(10px)}
        .bite-hub-sec{width:100%;margin-bottom:16px}
        .bite-hub-sec-head{display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:8px;width:100%}
        .bite-hub-sec-title{font-size:15px;font-weight:700;color:#172e29;display:flex;align-items:center;gap:5px}
        .bite-hub-sec-sub{font-size:11px;color:#75817c}
        .bite-hscroll{display:flex;gap:8px;overflow-x:auto;overscroll-behavior-x:contain;-webkit-overflow-scrolling:touch;padding:2px 0 6px;width:100%;scrollbar-width:none}
        .bite-hscroll::-webkit-scrollbar{display:none}
        .bite-recent-card{flex:none;width:142px;background:#fff;border:1px solid var(--line);border-radius:14px;overflow:hidden;cursor:pointer;transition:transform .15s ease,box-shadow .15s ease}
        .bite-recent-card:hover{transform:translateY(-2px);box-shadow:0 6px 16px rgba(23,46,41,.08)}
        .bite-recent-thumb{width:100%;height:78px;object-fit:cover;display:block;background:#e8eee8}
        .bite-recent-body{padding:7px 9px 8px}
        .bite-district-grid{display:grid;grid-template-columns:1fr;gap:8px;width:100%}
        .bite-district-card{position:relative;overflow:hidden;background:#fff;border:1px solid var(--line);border-radius:14px;padding:12px 13px;cursor:pointer;transition:transform .15s ease,box-shadow .15s ease;display:flex;flex-direction:column;gap:7px}
        .bite-district-card:hover{transform:translateY(-1px);box-shadow:0 6px 16px rgba(23,46,41,.08)}
        .bite-district-bg{position:absolute;top:0;bottom:0;left:0;width:88%;background-size:cover;background-position:center;filter:brightness(.66) saturate(.95);pointer-events:none;z-index:0}
        .bite-district-fade{position:absolute;inset:0;pointer-events:none;z-index:1;background:linear-gradient(50deg,rgba(16,28,24,.20) 0%,rgba(16,28,24,.10) 42%,rgba(255,255,255,.35) 56%,rgba(255,255,255,.88) 72%,#ffffff 82%)}
        .bite-district-body{position:relative;z-index:2;display:flex;flex-direction:column;gap:7px;width:100%}
        .bite-district-star{display:inline-flex;align-items:center;padding:2px 8px;border-radius:999px;background:rgba(255,255,255,.94);color:#14513f;font-size:11px;font-weight:700;box-shadow:0 1px 4px rgba(0,0,0,.12)}
        .bite-district-dist{display:inline-flex;align-items:center;gap:3px;padding:2px 8px;border-radius:999px;background:#14513f;color:#fff;font-size:10px;font-weight:700;flex:none}
        .bite-district-rank{display:inline-flex;align-items:center;padding:2px 7px;border-radius:999px;background:#eaf4ee;color:#14513f;font-size:10px;font-weight:700}
        .bite-district-chip{flex:none;display:inline-flex;align-items:center;gap:5px;padding:6px 10px;border-radius:999px;background:#fff;border:1px solid var(--line);color:#172e29;font-size:11px;font-weight:600;cursor:pointer;transition:background .15s ease,border-color .15s ease}
        .bite-district-chip:hover{background:#eff6f1;border-color:#c6ddd0}
        .bite-rec-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px;width:100%}
        .bite-rec-card{background:#fff;border:1px solid var(--line);border-radius:15px;overflow:hidden;cursor:pointer;transition:transform .15s ease,box-shadow .15s ease;display:flex;flex-direction:column}
        .bite-rec-card:hover{transform:translateY(-2px);box-shadow:0 6px 16px rgba(23,46,41,.08)}
        .bite-rec-media{position:relative;width:100%;height:106px;background:#e8eee8;overflow:hidden}
        .bite-rec-media img{width:100%;height:100%;object-fit:cover;display:block}
        .bite-rec-dist{position:absolute;left:6px;bottom:6px;padding:2px 7px;border-radius:999px;background:rgba(16,28,24,.64);color:#fff;font-size:10px;font-weight:700;backdrop-filter:blur(6px)}
        .bite-hot-pill{position:absolute;left:6px;top:6px;padding:2px 7px;border-radius:999px;background:rgba(237,104,79,.92);color:#fff;font-size:10px;font-weight:700}
        .bite-rec-save{position:absolute!important;right:5px;top:5px;width:26px;height:26px;min-width:26px!important;min-height:26px!important;border-radius:50%!important;background:rgba(255,255,255,.9)!important;box-shadow:0 2px 6px rgba(0,0,0,.15)}
        .bite-rec-body{padding:8px 9px 9px;display:flex;flex-direction:column;gap:3px}
        .bite-rec-tag{display:inline-flex;align-items:center;padding:2px 6px;border-radius:999px;background:#eef5f0;color:#14513f;font-size:10px;font-weight:700}
        .bite-rec-head-wrap{display:flex;align-items:center;justify-content:space-between;gap:8px;width:100%;margin-bottom:10px}
        .bite-rec-filter-btn{min-height:24px!important;padding:0 8px!important;border-radius:999px!important;border:1px solid var(--line)!important;background:#fff!important;color:#17372b!important;font-size:11px!important;font-weight:700!important}
        .bite-rec-filter-btn.is-filtered{background:#14513f!important;border-color:#14513f!important;color:#fff!important}
        .bite-rec-filter-btn.is-filtered .q-btn__content,.bite-rec-filter-btn.is-filtered .q-icon{color:#fff!important}
        .bite-rec-filter-btn .q-icon{font-size:13px!important;margin-right:3px!important}
        .bite-spectrum-card{background:#fff;border:1px solid var(--line);border-radius:12px;padding:4px 8px 3px;width:146px;flex:none;box-shadow:0 2px 6px rgba(23,46,41,.04)}
        .bite-spectrum-head{display:flex;align-items:center;justify-content:space-between;gap:4px;margin-bottom:0}
        .bite-spectrum-badge{padding:0 6px;border-radius:999px;background:#14513f;color:#fff;font-size:9px;font-weight:700;line-height:15px}
        .bite-spectrum-rand{padding:0 7px;border-radius:999px;background:#e8efeb;color:#82968d;font-size:9px;font-weight:700;line-height:15px;cursor:pointer;transition:background .14s,color .14s;user-select:none}
        .bite-spectrum-rand.is-on{background:#14513f;color:#fff}
        .bite-dist-row{display:flex;align-items:stretch;gap:7px;width:100%;margin:6px 0 10px}
        .bite-dist-box{flex:1;min-width:0;display:flex;align-items:center;justify-content:space-between;gap:4px;padding:4px 8px;background:#fff;border:1px solid var(--line);border-radius:12px;box-shadow:0 2px 6px rgba(23,46,41,.04)}
        .bite-dist-lbl{font-size:11px;font-weight:700;color:#75817c;white-space:nowrap;flex:none;margin-right:2px}
        .bite-dist-num{flex:1;text-align:center;font-size:11.5px;font-weight:700;color:#52665e;padding:3px 2px;border-radius:8px;cursor:pointer;transition:background .14s,color .14s;user-select:none}
        .bite-dist-num:hover{background:#eef4f0}
        .bite-dist-num.active{background:#14513f;color:#fff}
        .bite-rand-box{flex:none;display:flex;align-items:center;justify-content:center;padding:0 12px;border-radius:12px;font-size:11.5px;font-weight:700;background:#eef3f0;color:#82968d;border:1px solid #dfe7e2;cursor:pointer;transition:background .14s,color .14s,border-color .14s;user-select:none;white-space:nowrap}
        .bite-rand-box.is-on{background:#14513f;color:#fff;border-color:#14513f}
        .bite-flt-panel{width:352px;max-width:calc(100vw - 24px);padding:12px 14px 10px;background:#fff}
        .bite-flt-row{display:flex;align-items:center;gap:8px;width:100%;padding:3px 0}
        .bite-flt-key{width:46px;flex:none;font-size:11.5px;font-weight:700;color:#82948c}
        .bite-flt-opts{display:flex;align-items:center;gap:4px;flex-wrap:wrap;flex:1;min-width:0}
        .bite-flt-opt{font-size:12px;font-weight:600;color:#5c6e66;padding:3px 9px;border-radius:999px;cursor:pointer;transition:background .12s,color .12s;user-select:none}
        .bite-flt-opt:hover{background:#f2f6f4;color:#172e29}
        .bite-flt-opt.is-active{background:#e7f3ec;color:#14513f;font-weight:800}
        .bite-flt-div{height:1px;width:100%;background:#edf2ef;margin:8px 0}
        .bite-flt-foot{display:flex;align-items:center;justify-content:space-between;width:100%;padding-top:6px}
        .bite-flt-link{font-size:12px;font-weight:700;color:#14513f;cursor:pointer;user-select:none}
        .bite-flt-link:hover{text-decoration:underline}
        .bite-flt-cancel{font-size:12.5px;font-weight:600;color:#7d8e87;cursor:pointer;padding:4px 6px;user-select:none}
        .bite-flt-cancel:hover{color:#172e29}
        .bite-share-sheet{width:min(402px,100vw)!important;max-width:100vw!important;border-radius:22px 22px 0 0!important;padding:10px 16px 20px!important;background:#fff!important;box-shadow:0 -12px 36px rgba(14,32,26,.2)!important}
        .bite-share-handle{width:38px;height:4px;border-radius:999px;background:#d8e0dc;margin:0 auto 8px}
        .bite-share-grid{display:flex;gap:14px;overflow-x:auto;padding:6px 2px 10px;scrollbar-width:none;width:100%}
        .bite-share-grid::-webkit-scrollbar{display:none}
        .bite-share-person{display:flex;flex-direction:column;align-items:center;gap:5px;width:62px;flex:none;cursor:pointer;user-select:none}
        .bite-share-ava-wrap{position:relative;width:52px;height:52px;border-radius:50%;background:#eef5f0;border:2px solid transparent;display:flex;align-items:center;justify-content:center;font-size:24px;transition:border-color .14s,transform .14s}
        .bite-share-person.is-sel .bite-share-ava-wrap{border-color:#14513f;background:#e1f1e7;transform:scale(1.04)}
        .bite-share-check{position:absolute;right:-2px;bottom:-2px;width:18px;height:18px;border-radius:50%;background:#14513f;color:#fff;font-size:11px;font-weight:800;display:flex;align-items:center;justify-content:center;border:2px solid #fff}
        .bite-share-name{font-size:11px;font-weight:600;color:#2a3c35;width:62px;text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
        .bite-share-social-row{display:flex;gap:14px;overflow-x:auto;padding:8px 2px 4px;scrollbar-width:none;width:100%}
        .bite-share-social-row::-webkit-scrollbar{display:none}
        .bite-share-social{display:flex;flex-direction:column;align-items:center;gap:5px;width:60px;flex:none;cursor:pointer;user-select:none}
        .bite-share-social-ico{width:46px;height:46px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:18px;font-weight:800;transition:transform .14s}
        .bite-share-social:hover .bite-share-social-ico{transform:scale(1.06)}
        .bite-share-social-lbl{font-size:10.5px;font-weight:600;color:#4a5d55;white-space:nowrap;text-align:center}
        .bite-chat-shared-card{width:274px;max-width:100%;margin-top:6px;text-align:left;color:#172e29}
        .bite-chat-shared-card .bite-card,.bite-chat-shared-card .bite-event{margin-bottom:0!important;box-shadow:0 2px 10px rgba(0,0,0,.1)}
        .bite-spectrum-slider{margin:0!important;padding:0!important}
        .bite-spectrum-slider .q-slider__track-container{padding:7px 0!important}
        .bite-spectrum-slider .q-slider__track{height:4px!important;border-radius:999px!important;background:linear-gradient(90deg,#5fd38d 0%,#2ab799 25%,#3898ec 50%,#8c6ff7 76%,#ed684f 100%)!important;opacity:1!important}
        .bite-spectrum-slider .q-slider__selection{background:transparent!important}
        .bite-spectrum-slider .q-slider__markers{background:rgba(255,255,255,.8)!important;height:3px!important;top:50%!important;transform:translateY(-50%)!important}
        .bite-spectrum-slider .q-slider__thumb{width:14px!important;height:14px!important;color:#14513f!important}
        .bite-spectrum-slider .q-slider__thumb-shape{fill:#ffffff!important;stroke:#14513f!important;stroke-width:2.6px!important;filter:drop-shadow(0 1px 4px rgba(20,81,63,.35))}
        .bite-spectrum-ticks{display:grid;grid-template-columns:repeat(6,1fr);width:100%;margin-top:-3px}
        .bite-spectrum-tick{font-size:9px;color:#86938d;font-weight:600;text-align:center;cursor:pointer;user-select:none;padding:1px 0;transition:color .12s ease}
        .bite-spectrum-tick.active{color:#14513f;font-weight:800}
        .bite-district-banner{background:linear-gradient(135deg,#14513f 0%,#1f6e56 100%);color:#fff;border-radius:16px;padding:14px 15px;margin-bottom:12px;width:100%}
        .bite-body.map-focus{display:block;width:100%;max-width:none;height:100%;padding:0;margin:0;gap:0}
        .bite-body.map-focus .bite-map-panel{position:fixed;z-index:1;inset:0;width:100%;height:100%;min-height:0;display:block;border:0;border-radius:0;background:transparent;overflow:hidden;gap:0!important;padding:0!important}
        .bite-body.map-focus .bite-map-head{position:fixed;z-index:700;top:96px;left:10px;right:10px;width:auto!important;padding:0;display:flex;align-items:center;justify-content:space-between;flex-wrap:nowrap;gap:6px;pointer-events:none}
        .bite-body.map-focus .bite-map-head>*{pointer-events:auto}
        .bite-map-head-left{display:flex;align-items:center;gap:6px;flex-wrap:nowrap;min-width:0}
        .bite-body.map-focus .bite-map-head .bite-location-control,.bite-body.map-focus .bite-map-head .bite-settings-btn{min-height:36px;padding:0 10px;font-size:11px;border:1px solid rgba(230,235,230,.92);border-radius:999px;background:rgba(255,255,255,.92);color:#17372b;box-shadow:0 5px 16px rgba(23,55,43,.16);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);font-weight:700}
        .bite-body.map-focus .bite-map-head .bite-location-control .q-btn__content,.bite-body.map-focus .bite-map-head .bite-location-control .q-icon,.bite-body.map-focus .bite-map-head .bite-settings-btn .q-btn__content,.bite-body.map-focus .bite-map-head .bite-settings-btn .q-icon{color:#17372b}
        .bite-body.map-focus .bite-map-head .bite-settings-btn.is-filtered{border-color:#14513f;background:#eff7f2}
        .bite-settings-menu{background:rgba(255,255,255,.96)!important;border:1px solid #e6ebe6;border-radius:18px!important;box-shadow:0 14px 36px rgba(23,55,43,.2)!important;backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);overflow:hidden}
        .bite-settings-panel{width:min(324px,calc(100vw - 24px));padding:14px}
        .bite-info-icon-btn{width:20px;height:20px;min-width:20px!important;min-height:20px!important;padding:0!important;border-radius:50%!important;color:#8a9991!important;transition:color .15s ease,background .15s ease}
        .bite-info-icon-btn:hover{color:#14513f!important;background:#eef5f0!important}
        .bite-info-icon-btn svg{display:block;width:15px;height:15px}
        .bite-info-popover{max-width:270px;padding:10px 12px;border-radius:14px!important;background:rgba(255,255,255,.97)!important;border:1px solid #e2e9e4;box-shadow:0 10px 26px rgba(23,46,41,.16)!important;font-size:12px;line-height:1.6;color:#394842}
        .bite-detail-tabs{display:grid;grid-template-columns:repeat(3,1fr);gap:4px;padding:4px;background:#eef3ee;border-radius:12px;width:100%}
        .bite-detail-tabs .q-btn{border-radius:9px;font-size:12px;font-weight:700;min-height:32px;color:#51615b}
        .bite-detail-tabs .q-btn.active{background:#14513f;color:#fff!important}
        .bite-detail-tabs .q-btn.active .q-btn__content{color:#fff!important}
        .bite-saved-list{max-height:140px;overflow-y:auto;width:100%}
        .bite-saved-row{display:flex;align-items:center;justify-content:space-between;gap:6px;padding:5px 8px;border-radius:10px;background:#f7faf7;cursor:pointer}
        .bite-saved-row:hover{background:#ebf3ec}
        .bite-body.map-focus .bite-map-head .bite-itinerary-island{min-height:36px;padding:0 11px;font-size:11px;border:1px solid rgba(255,255,255,.22);border-radius:999px;background:#14513f;color:#fff;box-shadow:0 6px 18px rgba(20,81,63,.32);font-weight:700;transition:transform .16s ease,box-shadow .16s ease}
        .bite-body.map-focus .bite-map-head .bite-itinerary-island:hover{transform:translateY(-1px);box-shadow:0 8px 22px rgba(20,81,63,.4)}
        .bite-body.map-focus .bite-map-head .bite-itinerary-island .q-btn__content,.bite-body.map-focus .bite-map-head .bite-itinerary-island .q-icon{color:#fff}
        .bite-body.map-focus .bite-map-filters{position:fixed;z-index:680;top:140px;left:10px;right:52px;display:flex;align-items:center;gap:5px;flex-wrap:nowrap;overflow-x:auto;overscroll-behavior-x:contain;-webkit-overflow-scrolling:touch;scrollbar-width:none;padding:2px 0;pointer-events:none}
        .bite-body.map-focus .bite-map-filters::-webkit-scrollbar{display:none}
        .bite-body.map-focus .bite-map-filters>*{pointer-events:auto;flex:none}
        .bite-filter-chip{min-height:30px;padding:0 10px;border-radius:999px;border:1px solid rgba(230,235,230,.92);background:rgba(255,255,255,.9);color:#17372b;font-size:11px;font-weight:700;box-shadow:0 4px 12px rgba(23,55,43,.12);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px)}
        .bite-filter-chip .q-btn__content{color:#17372b}
        .bite-filter-chip.active{background:#14513f;border-color:#14513f;color:#fff}
        .bite-filter-chip.active .q-btn__content{color:#fff}
        .bite-gmap-chip{min-height:30px;padding:0 10px;border-radius:999px;border:1px solid rgba(29,107,82,.25);background:rgba(244,249,245,.92);color:#1d6b52;font-size:11px;font-weight:700;box-shadow:0 4px 12px rgba(23,55,43,.1);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px)}
        .bite-gmap-chip.warn{border-color:rgba(217,138,0,.35);background:rgba(255,250,238,.94);color:#9a5e00}
        .bite-body.map-focus .bite-map{position:fixed;inset:0;width:100%;height:100%;min-height:0;border-radius:0}
        .bite-body.map-focus #food-map{height:100%;width:100%}
        .bite-body.map-focus .leaflet-top.leaflet-right{top:140px;right:10px}
        .bite-body.map-focus .leaflet-control-zoom{border:1px solid rgba(230,235,230,.9)!important;border-radius:12px!important;overflow:hidden;box-shadow:0 4px 14px rgba(23,55,43,.16)!important}
        .bite-body.map-focus .leaflet-control-zoom a{background:rgba(255,255,255,.92)!important;color:#17372b!important;width:28px!important;height:28px!important;line-height:28px!important}
        .bite-nearby-menu{background:rgba(255,255,255,.95)!important;border:1px solid #e6ebe6;border-radius:18px!important;box-shadow:0 12px 32px rgba(23,55,43,.18)!important;backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);overflow:hidden}
        .bite-nearby-panel{width:min(310px,calc(100vw - 28px));padding:10px 12px}
        .bite-nearby-list{max-height:300px;overflow-y:auto;width:100%}
        .bite-nearby-header{padding:2px 2px 8px}
        .bite-nearby-panel .bite-place{padding:9px 8px;border-radius:12px;transition:background .15s ease}
        .bite-nearby-panel .bite-place:hover{background:#f2f6f3}
        .bite-bottom-dock{position:fixed;left:50%;bottom:14px;transform:translateX(-50%);z-index:1000;width:calc(100% - 18px);height:70px;padding:5px 6px;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:2px;align-items:center;background:rgba(20,81,63,.72);border:1px solid rgba(255,255,255,.26);border-radius:26px;box-shadow:0 10px 28px rgba(14,52,40,.24),inset 0 1px 0 rgba(255,255,255,.28);backdrop-filter:blur(18px) saturate(160%);-webkit-backdrop-filter:blur(18px) saturate(160%)}
        .bite-dock-slider{position:absolute;top:5px;bottom:5px;left:6px;width:calc((100% - 12px) / 5);border-radius:19px;background:rgba(255,255,255,.24);box-shadow:inset 0 1px 0 rgba(255,255,255,.32),0 4px 12px rgba(10,40,31,.16);pointer-events:none;z-index:0;transform:translateX(calc(var(--tab-idx,2) * 100% + var(--swipe-shift,0%)));transition:transform .38s cubic-bezier(.22,1,.36,1),opacity .24s ease}
        .bite-dock-slider.is-dragging{transition:none}
        .bite-nav{position:relative;z-index:1;min-width:0;height:100%;display:flex;align-items:center;justify-content:center}
        .bite-nav-badge{position:absolute;top:5px;right:8px;min-width:16px;height:16px;padding:0 4px;border-radius:999px;background:#ed684f;color:#fff;font-size:10px;font-weight:700;display:grid;place-items:center;pointer-events:none;box-shadow:0 2px 6px rgba(0,0,0,.22)}
        .bite-bottom-dock .bite-nav .q-btn{width:100%;height:54px;padding:0 2px;border-radius:18px;color:rgba(241,248,244,.86)!important;font-size:10px;font-weight:600;text-shadow:0 1px 2px rgba(10,40,31,.25);transition:color .22s ease,transform .22s ease}
        .bite-bottom-dock .bite-nav .q-btn .q-btn__content,.bite-bottom-dock .bite-nav .q-btn .q-icon{color:rgba(241,248,244,.86)!important;transition:color .22s ease}
        .bite-nav .q-btn__content{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;white-space:nowrap}
        .bite-nav .q-btn__content .block{white-space:nowrap;word-break:keep-all}
        .bite-nav .q-icon{font-size:19px}
        .bite-bottom-dock .bite-nav.active .q-btn{color:#fff!important;background:transparent!important;box-shadow:none!important}
        .bite-bottom-dock .bite-nav.active .q-btn .q-btn__content,.bite-bottom-dock .bite-nav.active .q-btn .q-icon{color:#fff!important}
        .bite-main{min-width:0}
        .bite-map-panel{position:sticky;top:90px;min-width:0;background:white;border:1px solid var(--line);border-radius:18px;overflow:hidden}
        .bite-map-head{padding:17px 18px 10px;display:flex;justify-content:space-between;align-items:center}
        .bite-map{height:360px;position:relative;background:#e8eee8;width:100%;flex:none}
        #food-map{height:100%;width:100%}
        .bite-leaflet-pin{background:transparent;border:0}
        .bite-pin-inner{position:relative;width:40px;height:40px;border:3px solid #fff;border-radius:50%;box-shadow:0 3px 12px rgba(23,46,41,.36);color:#fff;display:grid;place-items:center;font-size:17px}
        .bite-pin-inner.is-saved{border-color:#f6c64c;box-shadow:0 0 0 3px rgba(246,198,76,.38),0 4px 14px rgba(23,46,41,.42)}
        .bite-pin-star{position:absolute;top:-6px;right:-6px;width:18px;height:18px;border-radius:50%;background:#f6c64c;color:#172e29;font-style:normal;font-size:11px;font-weight:700;display:grid;place-items:center;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,.22)}
        .bite-map .leaflet-container{font-family:'Noto Sans TC',sans-serif;background:#eef0f2}
        #food-map.bite-map-tone-minimal .leaflet-tile-pane{filter:saturate(.55) contrast(.96) brightness(1.02)}
        #food-map.bite-map-tone-balanced .leaflet-tile-pane{filter:saturate(.75) contrast(.98) brightness(1.01)}
        #food-map.bite-map-tone-minimal .leaflet-maplibre-gl{filter:saturate(.9) brightness(1.01)}
        #food-map.bite-map-tone-balanced .leaflet-maplibre-gl{filter:saturate(.97)}
        #food-map.bite-map-tone-detailed .leaflet-maplibre-gl{filter:saturate(1)}
        .bite-map .leaflet-popup-content-wrapper{border-radius:16px;padding:0;overflow:hidden;box-shadow:0 10px 28px rgba(23,46,41,.2)}
        .bite-map .leaflet-popup-content{margin:10px;width:230px!important}
        .bite-popup-card{display:flex;flex-direction:column;gap:6px}
        .bite-popup-photo{width:100%;height:118px;object-fit:cover;border-radius:10px;display:block;background:#e8eee8}
        .bite-popup-head{display:flex;align-items:flex-start;justify-content:space-between;gap:6px}
        .bite-popup-title{font-size:15px;font-weight:700;color:#172e29;line-height:1.3}
        .bite-popup-badges{display:flex;align-items:center;gap:5px;flex-wrap:wrap}
        .bite-popup-saved-chip{display:inline-flex;align-items:center;padding:2px 7px;border-radius:999px;background:#fff4d2;color:#9a6200;font-size:10px;font-weight:700}
        .bite-popup-chip{display:inline-flex;align-items:center;padding:2px 7px;border-radius:999px;background:#eff4e8;color:#355943;font-size:10px;font-weight:700}
        .bite-popup-open{display:inline-flex;align-items:center;padding:2px 7px;border-radius:999px;font-size:10px;font-weight:700}
        .bite-popup-open.is-open{background:#e3f5ea;color:#146c43}
        .bite-popup-open.is-closed{background:#f7e8e6;color:#a53a2a}
        .bite-popup-meta{display:flex;align-items:center;gap:6px;font-size:12px;color:#57665f}
        .bite-popup-star{color:#d98a00;font-weight:700}
        .bite-popup-actions{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:2px}
        .bite-popup-save{display:inline-flex;align-items:center;justify-content:center;padding:6px 8px;border:1px solid #d9e3dc;border-radius:10px;background:#fff;color:#17372b;font-size:11px;font-weight:700;cursor:pointer;font-family:inherit}
        .bite-popup-save:hover{background:#f3f7f4}
        .bite-popup-save.is-saved{background:#fff4d2;border-color:#f0c44d;color:#8a5600}
        .bite-popup-link{display:inline-flex;align-items:center;justify-content:center;padding:6px 8px;border-radius:10px;background:#f0f6f2;color:#14513f!important;font-size:11px;font-weight:700;text-decoration:none}
        .bite-popup-link:hover{background:#e2efe7}
        .bite-nearby{padding:10px 16px 16px}
        .bite-place{display:flex;align-items:center;gap:10px;padding:9px 2px;border-top:1px solid #f0f2ef;cursor:pointer}
        .bite-place .q-img{width:44px!important;height:44px!important;min-width:44px;min-height:44px;flex:none;border-radius:11px;overflow:hidden}
        .bite-place .q-img img{width:100%;height:100%;object-fit:cover}
        .bite-card{background:white;border:1px solid var(--line);border-radius:16px;margin-bottom:14px;overflow:hidden}
        .bite-card-head{display:flex;align-items:center;gap:10px;padding:16px 17px 10px}
        .bite-avatar{width:38px;height:38px;border-radius:50%;display:grid;place-items:center;background:#e7f1e9;font-size:20px;flex:none}
        .bite-co-avatars{display:flex;align-items:center;flex:none}
        .bite-co-avatars .bite-avatar{border:2px solid #fff;font-size:17px}
        .bite-co-avatars .bite-avatar:not(:first-child){margin-left:-12px}
        .bite-collab-badge{display:inline-flex;align-items:center;gap:3px;padding:3px 9px;border-radius:999px;background:#e7f3ec;color:#14513f;font-size:11px;font-weight:700;flex:none}
        .bite-photo{width:100%;height:270px;object-fit:cover;display:block;background:#e8eee8}
        .bite-photo-tall{width:100%;height:410px;object-fit:cover;display:block;background:#e8eee8}
        .bite-vertical-feed{width:min(440px,100%);margin:0 auto;display:flex;flex-direction:column}
        .bite-masonry{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px;width:100%;align-items:start}
        .bite-masonry-col{display:flex;flex-direction:column;gap:9px;min-width:0}
        .bite-wf-card{background:#fff;border:1px solid var(--line);border-radius:16px;overflow:hidden;width:100%;box-shadow:0 2px 10px rgba(23,46,41,.04);transition:transform .15s ease,box-shadow .15s ease}
        .bite-wf-card:hover{transform:translateY(-2px);box-shadow:0 8px 22px rgba(23,46,41,.09)}
        .bite-wf-media,.bite-post-media{position:relative;width:100%;overflow:hidden;background:#e8eee8}
        .bite-post-media{height:265px}
        .bite-wf-media img,.bite-post-media img{width:100%;height:100%;object-fit:cover;display:block}
        .bite-collage{position:relative;width:100%;height:100%;cursor:pointer;background:#fff;overflow:hidden}
        .bite-collage-tile{position:relative;width:100%;height:100%;overflow:hidden;background:#e8eee8}
        .bite-collage-tile .q-img{width:100%!important;height:100%!important}
        .bite-collage.is-split3{display:grid;grid-template-columns:1fr 1fr;grid-template-rows:58% 42%;gap:2px}
        .bite-collage.is-split3 .bite-collage-tile:first-child{grid-column:1 / -1}
        .bite-collage.is-split3.is-wide{grid-template-columns:60% 40%;grid-template-rows:1fr 1fr}
        .bite-collage.is-split3.is-wide .bite-collage-tile:first-child{grid-column:1;grid-row:1 / -1}
        .bite-collage.is-grid4{display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;gap:2px}
        .bite-media-scrim{position:absolute;left:0;right:0;top:0;height:40%;background:linear-gradient(to bottom,rgba(14,24,20,.56) 0%,rgba(14,24,20,.18) 58%,rgba(14,24,20,0) 100%);pointer-events:none;z-index:4}
        .bite-media-tl{position:absolute;top:7px;left:7px;right:42px;z-index:5;display:flex;align-items:center;gap:6px;min-width:0}
        .bite-media-rotator{position:relative;flex:1;min-width:0;height:22px;overflow:hidden;cursor:pointer;-webkit-mask-image:linear-gradient(to right,#000 72%,transparent 100%);mask-image:linear-gradient(to right,#000 72%,transparent 100%)}
        .bite-rot-item{position:absolute;left:0;top:0;right:0;height:22px;line-height:22px;font-size:12px;font-weight:700;color:#fff;white-space:nowrap;text-shadow:0 1px 4px rgba(0,0,0,.55)}
        .bite-rot-id{animation:biteRotId 6s -2s infinite ease-in-out}
        .bite-rot-place{animation:biteRotPlace 6s -2s infinite ease-in-out}
        .bite-rot-id{opacity:1;transform:translateY(0)}
        .bite-rot-place{opacity:0;transform:translateY(4px)}
        .bite-media-rotator.is-rotating .bite-rot-id{animation:biteRotId 6s -2s infinite ease-in-out}
        .bite-media-rotator.is-rotating .bite-rot-place{animation:biteRotPlace 6s -2s infinite ease-in-out}
        @keyframes biteRotId{0%,45%{opacity:1;transform:translateY(0)}50%,95%{opacity:0;transform:translateY(-4px)}100%{opacity:1;transform:translateY(0)}}
        @keyframes biteRotPlace{0%,45%{opacity:0;transform:translateY(4px)}50%,95%{opacity:1;transform:translateY(0)}100%{opacity:0;transform:translateY(4px)}}
        .bite-media-br{position:absolute;right:8px;bottom:8px;z-index:5;padding:3px 9px;border-radius:999px;background:rgba(16,28,24,.58);color:#fff;font-size:11px;font-weight:700;backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);box-shadow:0 2px 8px rgba(0,0,0,.22);pointer-events:none}
        .bite-wf-collab{padding:2px 7px;border-radius:999px;background:rgba(20,81,63,.86);color:#fff;font-size:10px;font-weight:700;backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px)}
        .bite-collage-count{padding:2px 7px;border-radius:999px;background:rgba(16,28,24,.56);color:#fff;font-size:10px;font-weight:700;backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px)}
        .bite-media-tr{position:absolute;top:7px;right:7px;z-index:5;display:flex;align-items:center;gap:5px}
        .bite-float-avatars{display:flex;align-items:center;flex:none}
        .bite-float-avatar{width:32px;height:32px;border-radius:50%;background:rgba(255,255,255,.94);border:2px solid #fff;box-shadow:0 4px 12px rgba(0,0,0,.28);display:grid;place-items:center;font-size:17px;cursor:pointer;transition:transform .16s ease,box-shadow .16s ease;flex:none}
        .bite-float-avatar:hover{transform:translateY(-2px) scale(1.05);box-shadow:0 6px 16px rgba(0,0,0,.34)}
        .bite-float-avatars .bite-float-avatar:not(:first-child),.bite-float-avatars .bite-float-more{margin-left:-10px}
        .bite-float-more{min-width:30px;height:30px;padding:0 7px;border-radius:999px;background:rgba(20,81,63,.92);color:#fff;border:2px solid #fff;box-shadow:0 4px 12px rgba(0,0,0,.28);display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;flex:none;cursor:pointer}
        .bite-wf-more{width:28px;height:28px;min-height:28px!important;min-width:28px!important;border-radius:50%!important;background:rgba(16,28,24,.48)!important;color:#fff!important;backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);box-shadow:0 2px 8px rgba(0,0,0,.2)}
        .bite-wf-more .q-icon{color:#fff!important;font-size:17px!important}
        .bite-media-bottom{position:absolute;left:7px;right:7px;bottom:7px;z-index:5;display:flex;align-items:flex-end;justify-content:flex-start;pointer-events:none}
        .bite-post-actions-row{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));align-items:center;gap:2px;margin-top:6px;padding-top:5px;border-top:1px solid #f0f2ef;width:100%}
        .bite-post-actions-row .q-btn{min-height:24px!important;min-width:0!important;padding:0 2px!important;font-size:11px!important;font-weight:600;color:#5c6b64!important;border-radius:8px!important}
        .bite-post-actions-row .q-btn__content{gap:3px!important;flex-wrap:nowrap!important}
        .bite-post-actions-row .q-icon{font-size:14px!important;margin:0!important}
        .bite-post-actions-row .q-btn.is-liked,.bite-post-actions-row .q-btn.is-liked .q-icon{color:#ed684f!important}
        .bite-post-actions-row .q-btn.is-reposted,.bite-post-actions-row .q-btn.is-reposted .q-icon{color:#14513f!important;font-weight:700}
        .bite-wf-copy-hit,.bite-post-copy-hit{cursor:pointer;border-radius:8px;transition:background .12s ease}
        .bite-wf-copy-hit:hover,.bite-post-copy-hit:hover{background:rgba(20,81,63,.035)}
        @keyframes biteSlideInRight{from{opacity:.4;transform:translateX(26px)}to{opacity:1;transform:translateX(0)}}
        .bite-slide-page{width:100%;animation:biteSlideInRight .2s cubic-bezier(.2,.8,.2,1)}
        .bite-thread-detail-bar{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:4px 0 10px;border-bottom:1px solid var(--line);width:100%;margin-bottom:10px}
        .bite-thread-reply-row{display:flex;align-items:flex-start;gap:10px;padding:11px 2px;border-bottom:1px solid var(--line);width:100%}
        .bite-thread-reply-row:last-child{border-bottom:0}
        .bite-photo-page{position:fixed;inset:0;z-index:985;background:#f7f8f6;color:#172e29;border-radius:0;overflow:hidden;width:100%;height:100%;touch-action:pan-x}
        .body--dark .bite-photo-page{background:#0a0e0c;color:#fff}
        @media (prefers-color-scheme:dark){.bite-photo-page{background:#0a0e0c;color:#fff}}
        .bite-photo-track{display:flex;width:100%;height:100%;overflow-x:auto;overflow-y:hidden;scroll-snap-type:x mandatory;scrollbar-width:none;-webkit-overflow-scrolling:touch;touch-action:pan-x;cursor:grab}
        .bite-photo-track:active{cursor:grabbing}
        .bite-photo-track::-webkit-scrollbar{display:none}
        .bite-photo-slide{flex:0 0 100%;min-width:100%;width:100%;height:100%;scroll-snap-align:center;display:flex;align-items:center;justify-content:center;overflow:hidden;position:relative}
        .bite-photo-slide img{width:100%;height:100%;object-fit:contain;display:block;pointer-events:none;user-select:none;-webkit-user-drag:none}
        .bite-story-bars{display:grid;gap:4px;width:100%;padding:10px 12px 6px;background:#111714}
        .bite-story-bar{height:3px;border-radius:999px;background:rgba(255,255,255,.28)}
        .bite-story-bar.active{background:#fff}
        .bite-story-thumbs{display:flex;gap:6px;padding:8px 12px;background:#111714;overflow-x:auto;overscroll-behavior-x:contain;-webkit-overflow-scrolling:touch;scrollbar-width:none}
        .bite-story-thumb{width:48px;height:48px;border-radius:8px;overflow:hidden;border:2px solid transparent;cursor:pointer;flex:none;opacity:.65;transition:all .15s ease}
        .bite-story-thumb.active{border-color:#d8f16a;opacity:1}
        .bite-media-place{display:inline-flex;align-items:center;gap:4px;padding:3px 8px;border-radius:999px;background:rgba(16,28,24,.54);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);color:#fff;font-size:11px;font-weight:700;line-height:1.25;text-shadow:0 1px 3px rgba(0,0,0,.55);max-width:100%;min-width:0;flex:0 1 auto;overflow:hidden;pointer-events:auto}
        .bite-media-place-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0;flex:1 1 auto}
        .bite-media-place-dist{flex:none;font-size:10px;font-weight:700;color:#d8f16a;padding-left:5px;border-left:1px solid rgba(255,255,255,.34);white-space:nowrap}
        .bite-media-actions{display:inline-flex;align-items:center;gap:1px;padding:2px 5px;border-radius:999px;background:rgba(16,28,24,.56);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);box-shadow:0 2px 8px rgba(0,0,0,.22);pointer-events:auto;flex:none;margin-left:auto}
        .bite-media-actions .q-btn{min-height:22px!important;min-width:0!important;padding:0 4px!important;font-size:10px!important;font-weight:700;color:rgba(255,255,255,.94)!important;border-radius:999px!important}
        .bite-media-actions .q-btn__content{gap:2px!important;flex-wrap:nowrap!important}
        .bite-media-actions .q-icon{font-size:13px!important;margin:0!important}
        .bite-media-actions .q-btn.is-liked,.bite-media-actions .q-btn.is-liked .q-icon{color:#ff7b66!important}
        .bite-media-actions .q-btn.is-reposted,.bite-media-actions .q-btn.is-reposted .q-icon{color:#6ee7b7!important}
        .bite-wf-body{padding:8px 10px 9px;display:flex;flex-direction:column;gap:4px}
        .bite-wf-copy{font-size:13px;font-weight:600;color:#172e29;line-height:1.45;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
        .bite-layout-switch{display:inline-flex;align-items:center;gap:2px;padding:2px;border-radius:999px;background:#fff;border:1px solid var(--line)}
        .bite-layout-switch .q-btn{width:28px;height:28px;min-width:28px!important;min-height:28px!important;padding:0!important;border-radius:999px!important;color:#627069!important}
        .bite-layout-switch .q-btn .q-icon{font-size:17px!important}
        .bite-layout-switch .q-btn.active{background:#14513f!important;color:#fff!important}
        .bite-layout-switch .q-btn.active .q-icon{color:#fff!important}
        .bite-layout-menu{border-radius:14px!important;border:1px solid var(--line);box-shadow:0 10px 28px rgba(23,46,41,.14)!important;min-width:196px;padding:4px}
        .bite-post-copy{padding:10px 14px 12px;line-height:1.65;font-size:14px}
        .bite-post-meta{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:6px;flex-wrap:wrap}
        .bite-tag{display:inline-flex;align-items:center;border-radius:999px;background:#eff4e8;color:#45644e;padding:4px 9px;font-size:11px;font-weight:600}
        .bite-tag-trait{display:inline-flex;align-items:center;border-radius:999px;background:#f4efe6;color:#5c4a32;padding:4px 10px;font-size:11px;font-weight:700}
        .bite-section-title{font-family:'DM Serif Display','Noto Sans TC',serif;font-size:28px;line-height:1.2;margin:5px 0 4px;letter-spacing:0}
        .bite-section-sub{font-size:13px;color:var(--muted);margin-bottom:18px}
        .bite-action{border:1px solid var(--line);border-radius:14px;background:white;padding:16px;margin:10px 0}
        .bite-action .q-btn{border-radius:10px}
        .bite-pref-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px 8px}
        .bite-pref-grid-3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
        .bite-pref-grid-4{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px}
        .bite-pref-choice .q-btn{width:100%;justify-content:center;border-radius:11px;background:white;color:#51615b;font-size:12px;font-weight:600}
        .bite-pref-choice.selected .q-btn{background:#14513f!important;color:white!important}
        .bite-pref-choice.selected .q-btn__content,.bite-pref-choice.selected .q-icon{color:white!important}
        .bite-event{background:#fff;border:1px solid var(--line);border-radius:15px;padding:16px;margin-bottom:12px}
        .bite-chat-list{width:100%}
        .bite-chat-row{display:flex;align-items:center;gap:12px;padding:14px 4px;background:transparent;border:0;border-bottom:1px solid var(--line);border-radius:0;margin:0;cursor:pointer;transition:background .15s ease;-webkit-touch-callout:none;user-select:none}
        .bite-ctx-item{width:100%;justify-content:flex-start!important;padding:10px 12px!important;border-radius:12px!important;font-size:13px!important;font-weight:600!important;color:#172e29!important}
        .bite-ctx-item:hover{background:#f1f5f2!important}
        .bite-ctx-item.is-warn{color:#b85d00!important}
        .bite-ctx-item.is-danger{color:#c0392b!important;font-weight:700!important}
        .bite-ctx-item.is-danger:hover{background:#fff1ef!important}
        .bite-muted-badge{font-size:12px;color:#8a9991;margin-left:3px}
        .bite-truth-box{margin-top:8px;padding:8px 10px;border-radius:11px;background:#f5faf7;border:1px solid #d9ebe0;display:flex;flex-direction:column;gap:4px}
        .bite-truth-pill{display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:999px;background:#14513f;color:#fff;font-size:10px;font-weight:700}
        .bite-leg-pill{display:inline-flex;align-items:center;gap:5px;margin:2px 0 8px 14px;padding:3px 10px;border-radius:999px;background:#eaf2ec;color:#1d6b52;font-size:11px;font-weight:700}
        .bite-solo-draft-card{background:#fff;border:1px solid var(--line);border-radius:14px;padding:10px 11px;margin-bottom:8px;transition:border-color .15s ease,box-shadow .15s ease}
        .bite-solo-draft-card:hover{border-color:#c8ddd1;box-shadow:0 4px 12px rgba(23,46,41,.06)}
        .bite-solo-view-select{width:104px;flex:none}
        .bite-solo-view-select .q-field__control{min-height:30px!important;height:30px!important;border-radius:999px!important;background:#fff!important;padding:0 10px!important}
        .bite-solo-view-select .q-field__native,.bite-solo-view-select .q-field__marginal{min-height:30px!important;height:30px!important;font-size:12px!important;font-weight:700;color:#14513f!important}
        .bite-solo-trash-btn{width:28px;height:28px;min-width:28px!important;min-height:28px!important;color:#8a9991!important;border-radius:8px!important}
        .bite-solo-trash-btn:hover{color:#c0392b!important;background:#fff1ef!important}
        .bite-prio-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;width:100%}
        .bite-prio-tile{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;padding:7px 4px;border-radius:11px;border:1px solid var(--line);background:#fff;color:#4a5d54;cursor:pointer;text-align:center;user-select:none;transition:all .15s ease}
        .bite-prio-tile:hover{border-color:#b8d4c5;background:#f4f9f6}
        .bite-prio-tile.active{background:#14513f;border-color:#14513f;color:#fff;box-shadow:0 3px 10px rgba(20,81,63,.2)}
        .bite-chat-row:last-child{border-bottom:0}
        .bite-chat-row:hover{background:rgba(20,81,63,.035)}
        .bite-avatar-wrap{position:relative;flex:none}
        .bite-online-dot{position:absolute;right:0;bottom:0;width:11px;height:11px;border-radius:50%;background:#27ae60;border:2px solid var(--paper)}
        .bite-unread-pill{min-width:20px;height:20px;padding:0 6px;border-radius:999px;background:#14513f;color:#fff;font-size:10px;font-weight:700;display:grid;place-items:center}
        .bite-chat-room{display:flex;flex-direction:column;width:100%;height:100%;min-height:0;background:transparent}
        .bite-chat-header{flex:none;display:flex;align-items:center;gap:10px;padding:6px 0 12px;border-bottom:1px solid var(--line);width:100%}
        .bite-chat-thread{flex:1 1 auto;min-height:0;max-height:none;display:flex;flex-direction:column;gap:12px;width:100%;padding:14px 2px;overflow-y:auto}
        .bite-msg-row{position:relative;display:flex;align-items:center;width:100%;overflow:visible}
        .bite-msg-swipe-body{position:relative;z-index:1;display:flex;align-items:flex-end;gap:8px;width:100%;will-change:transform}
        .bite-msg-row.is-me .bite-msg-swipe-body{justify-content:flex-end}
        .bite-swipe-reply-badge{position:absolute;left:4px;top:50%;margin-top:-14px;width:28px;height:28px;border-radius:50%;background:#e4f0e8;color:#14513f;display:grid;place-items:center;opacity:0;transform:scale(.75);pointer-events:none;z-index:0;transition:opacity .12s ease,transform .12s ease}
        .bite-bubble{max-width:min(76%,420px);padding:10px 14px;border-radius:18px;font-size:13px;line-height:1.55;word-break:break-word;cursor:pointer;transition:filter .12s ease}
        .bite-bubble:hover{filter:brightness(.98)}
        .bite-bubble.is-other{background:#fff;color:var(--ink);border:1px solid var(--line);border-bottom-left-radius:6px}
        .bite-bubble.is-me{background:#14513f;color:#fff;border-bottom-right-radius:6px}
        .bite-reply-quote{padding:5px 8px;margin-bottom:6px;border-radius:10px;border-left:3px solid #1d6b52;background:rgba(20,81,63,.08);font-size:11px;line-height:1.4}
        .bite-bubble.is-me .bite-reply-quote{border-left-color:#d8f16a;background:rgba(255,255,255,.14);color:rgba(255,255,255,.94)}
        .bite-msg-trans{margin-top:7px;padding-top:6px;border-top:1px dashed rgba(23,46,41,.14);font-size:12px;line-height:1.5;color:#35564a}
        .bite-bubble.is-me .bite-msg-trans{border-top-color:rgba(255,255,255,.26);color:rgba(236,247,241,.94)}
        .bite-msg-trans-badge{display:inline-flex;align-items:center;gap:3px;font-size:10px;font-weight:700;opacity:.76;margin-bottom:2px}
        .bite-reply-bar{flex:none;display:flex;align-items:center;justify-content:space-between;gap:8px;width:100%;padding:7px 10px;margin-bottom:4px;border-radius:12px;background:#eef5f0;border-left:3px solid #14513f}
        .bite-trans-toggle{min-height:26px!important;padding:0 9px!important;border-radius:999px!important;font-size:11px!important;font-weight:700!important;flex:none}
        .bite-trans-toggle.is-on{background:#e7f3ec!important;color:#14513f!important;border:1px solid #c2dfd0!important}
        .bite-trans-toggle.is-off{background:#f0f2f0!important;color:#75817c!important;border:1px solid var(--line)!important}
        .bite-msg-meta{font-size:10px;color:var(--muted);white-space:nowrap;flex:none}
        .bite-chat-place-card{display:flex;align-items:center;gap:10px;margin-top:8px;padding:8px;border-radius:12px;background:rgba(244,246,242,.95);color:var(--ink);border:1px solid var(--line);cursor:pointer}
        .bite-chat-place-card img{width:50px;height:50px;border-radius:9px;object-fit:cover;flex:none}
        .bite-quick-replies{flex:none;display:flex;gap:6px;flex-wrap:nowrap;overflow-x:auto;overscroll-behavior-x:contain;-webkit-overflow-scrolling:touch;padding:6px 0 8px;width:100%;scrollbar-width:none}
        .bite-quick-replies::-webkit-scrollbar{display:none}
        .bite-quick-chip{flex:none;border-radius:999px!important;background:#fff!important;border:1px solid var(--line)!important;color:#17372b!important;font-size:11px!important;padding:0 11px!important;min-height:30px!important}
        .bite-chat-composer{flex:none;display:flex;align-items:center;gap:8px;width:100%;padding:10px 0 2px;border-top:1px solid var(--line)}
        .bite-stranger-bar{flex:none;display:flex;align-items:center;justify-content:space-between;gap:10px;width:100%;padding:12px 4px 4px;border-top:1px solid var(--line)}
        .bite-msg-subbar{display:flex;align-items:center;justify-content:space-between;gap:8px;width:100%;margin:0 0 8px}
        .bite-msg-subbar-left,.bite-msg-subbar-right{display:flex;align-items:center;gap:6px}
        .bite-msg-chip{min-height:28px!important;padding:0 11px!important;border-radius:9px!important;border:1px solid var(--line)!important;background:#fff!important;color:#4a5d54!important;font-size:12px!important;font-weight:700!important}
        .bite-msg-chip.active{background:#14513f!important;border-color:#14513f!important;color:#fff!important}
        .bite-msg-chip.active .q-btn__content{color:#fff!important}
        .bite-msg-icon-btn{width:30px;height:30px;min-height:30px!important;padding:0!important;border-radius:9px!important;border:1px solid var(--line)!important;background:#fff!important;color:#1d6b52!important}
        .bite-msg-icon-btn svg{display:block;width:19px;height:19px}
        .bite-msg-stranger{min-height:28px!important;padding:0 10px!important;border-radius:9px!important;font-size:12px!important;font-weight:700!important;transition:all .15s ease}
        .bite-msg-stranger.has-items{background:#fff0ec!important;border:1px solid #f4b7a9!important;color:#d64527!important}
        .bite-msg-stranger.has-items.active{background:#ed684f!important;border-color:#ed684f!important;color:#fff!important}
        .bite-msg-stranger.has-items.active .q-btn__content{color:#fff!important}
        .bite-msg-stranger.is-empty{background:#ecefec!important;border:1px solid transparent!important;color:#99a59e!important;font-weight:600!important}
        .bite-msg-stranger.is-empty.active{background:#c9d2cc!important;color:#4a5851!important}
        .bite-group-pill{display:inline-flex;align-items:center;padding:1px 6px;border-radius:999px;background:#e8f2ec;color:#1d6b52;font-size:10px;font-weight:700}
        .bite-notice{display:flex;gap:12px;padding:15px 3px;border-bottom:1px solid var(--line)}
        .bite-notice-icon{width:38px;height:38px;border-radius:12px;background:#e8f0e9;display:grid;place-items:center;color:var(--leaf);flex:none}
        .bite-prompt{background:#e8f0e9;border-radius:15px;padding:15px;margin-bottom:14px}
        .bite-find-tabs{display:grid;grid-template-columns:1fr 1fr;gap:4px;padding:4px;background:#e8eee8;border-radius:13px;margin:0 0 12px}
        .bite-find-tabs .q-btn{border-radius:10px;font-weight:600}
        .bite-find-tabs .q-btn.is-active,.bite-find-tabs .q-btn.is-active .q-btn__content{background:#14513f!important;color:#ffffff!important}
        .bite-find-tabs .q-btn.is-inactive,.bite-find-tabs .q-btn.is-inactive .q-btn__content{background:transparent!important;color:#51615b!important}
        .bite-photo-dots{position:absolute;left:50%;bottom:12px;transform:translateX(-50%);display:flex;align-items:center;gap:7px;padding:5px 10px;border-radius:999px;background:rgba(0,0,0,.42);backdrop-filter:blur(4px);z-index:3}
        .bite-photo-dot{width:7px;height:7px;border-radius:50%;background:rgba(255,255,255,.45);cursor:pointer;transition:transform .15s,background .15s}
        .bite-photo-dot.active{background:#ffffff;transform:scale(1.28)}
        .bite-thread-filter{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:0 0 12px;width:100%}
        .bite-event-filters{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin:0 0 12px;align-items:start}
        .bite-event-create-btn{height:40px;width:100%;background:#d8f16a!important;color:#172e29!important;font-weight:700;border-radius:10px}
        .bite-host-avatar{cursor:pointer}
        .bite-vis-badge{display:inline-flex;align-items:center;gap:4px;border-radius:999px;padding:3px 9px;font-size:11px;font-weight:700;line-height:1.2}
        .bite-vis-badge.is-public{background:#eaf4ee;color:#185642;border:1px solid #c7e2d3}
        .bite-vis-badge.is-anon{background:#eef0f8;color:#454c7a;border:1px solid #d4daf0}
        .bite-member-box{background:#f8faf9;border:1px solid #e6eee9;border-radius:12px;padding:10px 11px;margin-top:10px}
        .bite-member-box.is-anon{background:#f5f6fb;border-color:#e0e4f2}
        .bite-member-chip{display:inline-flex;align-items:center;gap:6px;padding:3px 10px 3px 4px;border-radius:999px;background:#fff;border:1px solid #dde7e1;font-size:12px;color:#1c2d27;cursor:pointer;transition:transform .12s,box-shadow .12s,border-color .12s}
        .bite-member-chip:hover{border-color:#8cb9a5;box-shadow:0 2px 6px rgba(20,81,63,.09)}
        .bite-member-chip.is-host{background:#e9f4ee;border-color:#b7dac6;font-weight:700}
        .bite-member-chip.is-me{background:#f3fae1;border-color:#c6de7c;font-weight:700}
        .bite-member-chip.is-anon{background:#eef0f7;border-color:#d8dceb;color:#495177;cursor:pointer}
        .bite-ava-stack{display:inline-flex;align-items:center;cursor:pointer;flex:none}
        .bite-ava{width:30px;height:30px;border-radius:50%;border:2px solid #fff;background:#e3efe8;color:#14513f;display:flex;align-items:center;justify-content:center;font-size:15px;font-weight:700;box-shadow:0 1px 3px rgba(0,0,0,.08);flex:none}
        .bite-ava + .bite-ava{margin-left:-11px}
        .bite-ava.is-host{background:#cfe8da}
        .bite-ava.is-me{background:#e4f5b5}
        .bite-ava.is-anon{background:#e6e9f4;color:#495177}
        .bite-ava.is-more{background:#172e29;color:#fff;font-size:11.5px;font-weight:800}
        .bite-member-row{display:flex;align-items:center;gap:10px;padding:7px 12px;min-width:200px;cursor:pointer}
        .bite-member-row:hover{background:#f2f7f4}
        .bite-plan-btn{position:relative;height:38px;border-radius:12px;background:#fff;border:1px solid #d5e1da;color:#3d534a;display:flex;align-items:center;justify-content:center;cursor:pointer;transition:background .14s,border-color .14s}
        .bite-plan-btn:hover{border-color:#9fc4b2;background:#f5faf7}
        .bite-plan-btn.is-active{background:#172e29;border-color:#172e29;color:#fff}
        .bite-plan-badge{position:absolute;top:-5px;right:-5px;min-width:17px;height:17px;padding:0 4px;border-radius:999px;font-size:10px;font-weight:800;line-height:17px;text-align:center;border:1.5px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.15);pointer-events:none}
        .bite-plan-badge.is-zero{background:#d7e0db;color:#4f6159}
        .bite-plan-badge.has-items{background:#f28b82;color:#fff}
        .bite-card-plan-btn{width:30px;height:30px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;cursor:pointer;transition:background .12s,color .12s;color:#7a8b84}
        .bite-card-plan-btn:hover{background:rgba(20,81,63,.08)}
        .bite-card-plan-btn.is-added{color:#e06666;background:#fdf0ef}
        .bite-cal-btn{display:inline-flex;align-items:center;gap:0;padding:3px 4px 3px 6px;border-radius:7px;background:#e6ebe8;color:#3d534a;cursor:pointer;transition:background .12s;flex:none}
        .bite-cal-btn:hover{background:#d6dfd9}
        .bite-cal-grid{display:grid;grid-template-columns:repeat(7,1fr);gap:2px;width:100%;text-align:center}
        .bite-cal-dow{font-size:11px;font-weight:700;color:#8a9b94;padding:4px 0}
        .bite-cal-day{height:32px;line-height:32px;border-radius:50%;font-size:12.5px;font-weight:600;color:#172e29;cursor:pointer;transition:background .12s,color .12s}
        .bite-cal-day:hover{background:#eaf3ee}
        .bite-cal-day.is-selected{background:#14513f;color:#fff;font-weight:700}
        .bite-cal-day.is-disabled{color:#c9d3ce;cursor:not-allowed;pointer-events:none}
        .bite-cal-ym-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;width:100%}
        .bite-cal-ym{padding:8px 4px;border-radius:10px;text-align:center;font-size:12.5px;font-weight:600;color:#172e29;cursor:pointer;background:#f5f8f6}
        .bite-cal-ym:hover{background:#e6f0ea}
        .bite-cal-ym.is-selected{background:#14513f;color:#fff;font-weight:700}
        .bite-cal-ym.is-disabled{color:#c9d3ce;background:#fafbfa;cursor:not-allowed;pointer-events:none}
        .bite-wheel-stage{position:relative;width:100%;padding:2px 0}
        .bite-wheel-band{position:absolute;left:6px;right:6px;top:50%;height:34px;transform:translateY(-50%);border-top:1px solid #dfe7e2;border-bottom:1px solid #dfe7e2;pointer-events:none}
        .bite-wheel-grid{display:grid;grid-template-columns:1fr 1fr 1fr;gap:4px;width:100%}
        .bite-wheel-col{height:136px;overflow-y:auto;scroll-snap-type:y mandatory;padding:51px 0;scrollbar-width:none;background:transparent;border:none;-webkit-mask-image:linear-gradient(to bottom,transparent 0%,#000 32%,#000 68%,transparent 100%);mask-image:linear-gradient(to bottom,transparent 0%,#000 32%,#000 68%,transparent 100%)}
        .bite-wheel-col::-webkit-scrollbar{display:none}
        .bite-wheel-opt{scroll-snap-align:center;height:34px;line-height:34px;text-align:center;font-size:17px;font-weight:500;color:#8a9b94;cursor:pointer;transition:color .14s,transform .14s}
        .bite-wheel-opt:hover{color:#172e29}
        .bite-wheel-opt.is-active{color:#14513f;font-size:20px;font-weight:800}
        .bite-member-slot{display:inline-flex;align-items:center;padding:4px 10px;border-radius:999px;border:1px dashed #c4d0ca;font-size:11px;color:#75817c}
        .bite-role-pill{font-size:10px;font-weight:700;padding:1px 6px;border-radius:999px;background:#14513f;color:#fff;line-height:1.3}
        .bite-role-pill.is-me{background:#5d7f1f;color:#fff}
        .bite-role-pill.is-anon{background:#535c8d;color:#fff}
        .bite-event-route{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:6px;padding:6px 10px;border-radius:10px;background:#f4f8f5;border:1px solid #e1ece5;font-size:11.5px;color:#27463a}
        .bite-host-tier{border:1.5px solid #dce6e0;border-radius:14px;padding:10px 8px;background:#fff;cursor:pointer;transition:all .15s;text-align:center}
        .bite-host-tier:hover{border-color:#7fb49c}
        .bite-host-tier.is-active{background:#eaf5ee;border-color:#14513f;box-shadow:0 2px 8px rgba(20,81,63,.10)}
        .bite-host-seg{border:1.5px solid #dce6e0;border-radius:12px;padding:9px 10px;background:#fff;cursor:pointer;transition:all .15s}
        .bite-host-seg.is-active{background:#14513f;border-color:#14513f;color:#fff}
        .bite-host-stop-card{border:1px solid #dfeae3;border-radius:13px;padding:11px 12px;background:#fbfdfb}
        .bite-vis-switch{display:inline-flex;align-items:center;background:#edf3ef;border-radius:999px;padding:3px;gap:2px}
        .bite-vis-opt{padding:4px 11px;border-radius:999px;font-size:11.5px;font-weight:600;color:#52695f;cursor:pointer;line-height:1.25;transition:all .14s;user-select:none}
        .bite-vis-opt.is-active{background:#14513f;color:#fff;font-weight:700}
        .bite-venue-field{display:flex;align-items:center;justify-content:space-between;gap:10px;width:100%;padding:11px 12px;border:1px solid #cfdcd5;border-radius:11px;background:#fbfdfb;cursor:pointer;transition:border-color .14s,background .14s}
        .bite-venue-field:hover{border-color:#14513f;background:#f3f9f5}
        .bite-venue-pick-card{width:100%;padding:12px 13px;border:1px solid #e0ebe4;border-radius:14px;background:#fff;cursor:pointer;transition:border-color .14s,box-shadow .14s}
        .bite-venue-pick-card:hover{border-color:#14513f;box-shadow:0 3px 10px rgba(20,81,63,.08)}
        .bite-empty{padding:30px 16px;text-align:center;color:var(--muted)}
        @media(max-width:520px){
            html,body{background:var(--paper)}
            .nicegui-content{padding:0!important}
            .bite-phone-bezel{padding:0;border-radius:0;background:transparent;box-shadow:none;width:100%;height:100dvh}
            .bite-phone-screen{width:100vw;height:100dvh;border-radius:0;box-shadow:none}
            .bite-phone-statusbar,.bite-phone-homebar{display:none!important}
            .bite-top{top:0!important}
            .bite-shell:has(.bite-body.map-focus) .bite-top{top:0!important}
            .bite-body.map-focus .bite-map-head{top:60px}
            .bite-body.map-focus .bite-map-filters,.bite-body.map-focus .leaflet-top.leaflet-right{top:104px}
            .bite-body.map-hidden:has(.bite-chat-room){height:calc(100% - 50px)}
        }
    ''')

    def notify(message, **kwargs):
        kwargs.setdefault('position', 'top')
        kwargs.setdefault('timeout', 2400)
        ui.notify(message, **kwargs)

    default_saved = {p['id']: dict(p) for p in PLACES if p['id'] == 'bar'}
    default_recent = [dict(p) for p in FOOD_DISTRICTS[0]['places'][:3]]
    initial_google_user = None
    try:
        sid = request.cookies.get(auth.COOKIE)
        if sid:
            ident = auth.identity(sid)
            if ident and ident.get('email'):
                initial_google_user = {
                    'email': ident['email'],
                    'name': ident['email'].split('@')[0],
                    'mode': 'oauth',
                }
    except Exception:
        initial_google_user = None
    has_real_google_oauth = bool(os.getenv('GOOGLE_OAUTH_CLIENT_ID', '').strip() and os.getenv('GOOGLE_OAUTH_CLIENT_SECRET', '').strip())
    state = {
        'view': 'discover',
        'find_mode': 'hub',
        'user_loc': dict(DEMO_LOCATIONS[0]),
        'active_district': None,
        'district_kind_filter': 'all',
        'rec_tag_filter': '',
        'rec_dist_idx': 0,
        'recent_food': default_recent,
        'place_category': 'all',
        'places': [dict(place) for place in PLACES],
        'visible_places': [],
        'places_source': 'demo',
        'places_status': 'init',
        'places_message': '準備連線 Google Maps 附近店家…',
        'google_user': initial_google_user,
        'gmaps_import_tab': 'quick',
        'gmaps_selected_demo_lists': ['starred', 'want_to_go', 'favorites'],
        'gmaps_imported_count': 0,
        'search_query': '',
        'lang': 'zh',
        'notifications_enabled': True,
        'map_style': 'minimal',
        'only_preferred': False,
        'pin_saved': True,
        'saved_places': default_saved,
        'thread_filter': 'all',
        'post_layout': 'waterfall',
        'chat_mode': 'all',
        'chat_search': '',
        'active_friend': None,
        'active_group': None,
        'active_stranger': None,
        'chat_auto_translate': True,
        'chat_reply_target': None,
        'chat_msg_translations': {},
        'muted_chats': set(),
        'blocked_chats': set(),
        'friend_chats': [dict(chat, messages=[dict(m) for m in chat['messages']]) for chat in FRIEND_CHATS],
        'stranger_chats': [dict(chat, messages=[dict(m) for m in chat['messages']]) for chat in STRANGER_CHATS],
        'joined_groups': {'g1'},
        'groups': [dict(group,messages=[dict(message) for message in group['messages']]) for group in CHAT_GROUPS],
        'profile': {
            'name': '林同學',
            'bio': '台北｜一個人吃飯也很認真',
            'smoking': '🚭 拒煙',
            'drinking': '🥂 偶爾小酌',
            'mbti': 'ENFP',
            'zodiac': '♎ 天秤',
            'foods': ['台式小吃', '牛肉麵', '日式料理'],
            'styles': ['巷弄小店', '一個人友善', '深夜食堂'],
        },
        'profile_draft': {'smoking': '', 'drinking': '', 'mbti': '', 'zodiac': '', 'foods': [], 'styles': []},
        'profile_preview': None,
        'posts': [dict(post, comment_list=[dict(c) for c in post.get('comment_list', [])]) for post in POSTS],
        'liked': set(),
        'reposted': set(),
        'hidden_posts': set(),
        'reported_posts': set(),
        'active_comment_post': None,
        'active_report_post': None,
        'active_edit_post': None,
        'active_delete_post': None,
        'active_thread_post': None,
        'active_photo_post': None,
        'joined': set(),
        'starred_events': set(),
        'reported_events': set(),
        'event_show_starred': False,
        'prev_view': 'discover',
        'notif_filter': 'all',
        'notifications': [
            ('💬', '小安在你的貼文留言：「這家湯頭真的超濃！」', '關於公館那碗牛肉麵・10 分鐘前', 'comments'),
            ('💬', '阿哲回覆了你的留言：「下次一起去吃！」', '小島酒場・信義・32 分鐘前', 'comments'),
            ('✉️', '小安邀請你參加「下班後的串燒局」', '信義區・今晚 19:30', 'following'),
            ('❤️', '阿哲和另外 27 人喜歡你的貼文', '關於公館那碗牛肉麵', 'following'),
            ('🧭', '米米傳了一份中山區散步吃喝路線給你', '3 間店・約 2.5 小時', 'following'),
            ('👤', '小魚要求追蹤你', '同在台北・都愛拉麵與咖啡', 'requests'),
            ('👤', '凱文要求追蹤你', '共同飯友：阿哲', 'requests'),
        ],
        'events': [
            {
                'id': 'e1',
                'title': '下班後的串燒局',
                'place': '炭火小町・信義',
                'time': '今晚 19:30',
                'people': 3,
                'limit': 5,
                'host': '小安',
                'host_id': 'anna',
                'participants': ['zhe', 'mimi'],
                'anonymous': False,
                'stops': [{'role': 'main', 'name': '炭火小町・信義'}],
                'foods': ['串燒', '酒吧小食'],
                'budget': '$300–600',
                'purposes': ['交友', '下班小酌'],
            },
            {
                'id': 'e2',
                'title': '公館拉麵散步團',
                'place': '公館捷運站 1 號出口',
                'time': '週六 12:00',
                'people': 2,
                'limit': 4,
                'host': '阿凱',
                'host_id': 'kai',
                'participants': ['fish'],
                'anonymous': False,
                'stops': [
                    {'role': 'main', 'name': '湯屋雞白湯拉麵・公館'},
                    {'role': 'after', 'name': '公館夜市散步續攤'},
                ],
                'foods': ['台式小吃', '日式料理'],
                'budget': '$300 以下',
                'purposes': ['朋友聚餐', '純吃飯'],
            },
            {
                'id': 'e3',
                'title': '深夜微醺盲盒局',
                'place': '大安區・小酒館（成團後通知）',
                'time': '週五 21:00',
                'people': 3,
                'limit': 4,
                'host': '阿哲的下班地圖',
                'host_id': 'zhe',
                'participants': ['alex', 'mimi'],
                'anonymous': True,
                'stops': [{'role': 'main', 'name': '大安區・小酒館（成團後通知）'}],
                'foods': ['酒吧小食', '日式料理'],
                'budget': '$600 以上',
                'purposes': ['交友', '下班小酌'],
            },
        ],
        'event_filters': {'foods': [], 'budget': '不限', 'purposes': []},
        'event_search': '',
        'event_search_open': False,
        'event_solo_open': False,
        'event_host_open': False,
        'event_host_picker_slot': None,
        'host_picker_query': '',
        'host_draft': {
            'limit': 5,
            'stop_count': 1,
            'anonymous': False,
            'time': '今晚 19:30',
            'budget': '$300–600',
            'budget_min': 300,
            'budget_max': 600,
            'max_km': 3.0,
            'foods': ['串燒'],
            'purposes': ['朋友聚餐'],
            'note': '',
            'area_hint': '',
            'seed': 1,
            'custom_title': '',
            'custom_stop1': '',
            'custom_stop2': '',
        },
        'solo_vibe': 'afternoon',
        'solo_mode': 'custom',
        'solo_just_opened': False,
        'solo_origin_id': 'current',
        'solo_locating': False,
        'solo_gps_ready': False,
        'solo_budget': '650_1100',
        'solo_duration': '8h',
        'solo_max_km': 4.0,
        'solo_priority': 'balanced',
        'solo_priorities': ['balanced'],
        'solo_commutes': ['walk', 'mrt'],
        'solo_start_time': '14:00',
        'solo_end_time': '22:00',
        'solo_features': ['park', 'mall', 'nightmarket'],
        'solo_prompt': '',
        'solo_detail_view': 'compact',
        'solo_expanded_stops': set(),
        'solo_removed_ids': set(),
        'solo_exclude_ids': set(),
        'solo_seed': 1,
        'event_recent_searches': ['串燒', '公館拉麵', '下班小酌'],
    }

    def t(zh, en):
        return tr(zh, en, state['lang'])

    def cur_lang():
        return state['lang']

    refresh_events_ref = {'fn': None}
    with ui.element('div').classes('bite-phone-stage'):
      with ui.element('div').classes('bite-phone-bezel'):
        with ui.element('div').classes('bite-phone-screen'):
          with ui.element('div').classes('bite-shell'):
            with ui.element('div').classes('bite-phone-statusbar'):
                ui.label('9:41')
                ui.element('div').classes('bite-phone-island')
                with ui.element('div').classes('bite-phone-status-icons'):
                    ui.icon('signal_cellular_alt', size='14px')
                    ui.icon('wifi', size='14px')
                    ui.icon('battery_full', size='15px')
            with ui.element('header').classes('bite-top'):
                top_brand_label = ui.label('咬一口').classes('bite-brand')
                with ui.button(icon='add').props('flat round dense').classes('bite-top-discover-search').tooltip('建立串文') as top_threads_add_btn:
                    with ui.menu().props('anchor="bottom left" self="top left" :offset="[0, 6]"').classes('bite-layout-menu'):
                        with ui.menu_item(on_click=lambda: open_post_composer(collab=False)).style('border-radius:10px'):
                            with ui.row().classes('items-center gap-2 no-wrap'):
                                ui.icon('edit_note', size='18px').style('color:#14513f')
                                top_add_post_lbl = ui.label('發布貼文').style('font-size:13px;font-weight:700;color:#172e29')
                        with ui.menu_item(on_click=lambda: open_post_composer(collab=True)).style('border-radius:10px'):
                            with ui.row().classes('items-center gap-2 no-wrap'):
                                ui.icon('group_add', size='18px').style('color:#14513f')
                                top_add_collab_lbl = ui.label('聯合打卡').style('font-size:13px;font-weight:700;color:#172e29')
                top_threads_logo = ui.label('咬一口').classes('bite-top-center-title')
                with ui.input(placeholder='搜尋餐廳、飲料店、咖啡…').props('rounded outlined dense clearable').classes('bite-top-pill-search') as top_discover_search:
                    with top_discover_search.add_slot('prepend'):
                        ui.icon('search', size='16px').style('color:#57665f')
                top_discover_search.on('keydown.enter', lambda: search_from_bar(top_discover_search.value))
                with ui.input(placeholder='搜尋飯局、地點…', on_change=lambda e: on_event_search_change(e.value)).props('rounded outlined dense clearable').classes('bite-top-pill-search') as top_events_search:
                    with top_events_search.add_slot('prepend'):
                        ui.icon('search', size='16px').style('color:#57665f')
                top_events_search.on('focus', lambda: open_event_search_page())
                top_events_search.on('click', lambda: open_event_search_page())
                top_events_search.on('keydown.enter', lambda: apply_event_search_and_close())
                top_solo_back_btn = ui.button(icon='arrow_back', on_click=lambda: close_events_subpage()).props('flat round dense').classes('bite-top-discover-search').tooltip('返回')
                with ui.row().classes('items-center gap-1 no-wrap').style('margin-left:auto'):
                    top_right_search_btn = ui.button(icon='search', on_click=lambda: search_dialog.open()).props('flat round dense size=sm').tooltip('搜尋美食')
                    saved_top_btn = ui.button(icon='star_border', on_click=lambda: toggle_top_view('saved')).props('flat round dense size=sm').style('color:#14513f').tooltip('珍藏餐廳列表')
                    add_friend_top_btn = ui.button(icon='group_add', on_click=lambda: open_add_friend_dialog()).props('flat round dense size=sm').tooltip('新增好友')
                    notif_bell_btn = ui.button(icon='notifications',on_click=lambda: toggle_top_view('notifications')).props('flat round dense size=sm').tooltip('通知')
                    more_top_btn = ui.button(icon='more_horiz',on_click=lambda: toggle_top_view('more')).props('flat round dense size=sm').tooltip('更多與設定')
            with ui.element('div').classes('bite-body') as body_layout:
                content = ui.column().classes('bite-main w-full gap-0')
                with ui.column().classes('bite-map-panel') as map_panel:
                    hub_demo_loc_labels = {}
                    with ui.element('div').classes('bite-hub-map-overlay'):
                        ui.element('div').classes('bite-hub-map-hit').on('click', lambda: set_find_mode('map'))
                        with ui.element('div').classes('bite-hub-map-top'):
                            hub_map_badge = ui.label('🗺️ 地圖查詢附近美食').classes('bite-hub-map-badge')
                            hub_expand_btn = ui.button(icon='open_in_full', on_click=lambda: set_find_mode('map')).props('flat round dense').classes('bite-hub-expand-btn').tooltip('展開地圖')
                        with ui.element('div').classes('bite-hub-map-bottom'):
                            with ui.button(f"📍 {state['user_loc']['label']}", icon='my_location').props('flat dense no-caps icon-right="arrow_drop_down"').classes('bite-hub-loc-btn') as hub_loc_btn:
                                with ui.menu().props('anchor="top left" self="bottom left" :offset="[0, 6]"').classes('bite-layout-menu'):
                                    with ui.menu_item(on_click=lambda: locate_nearby(notify=True)).style('border-radius:10px'):
                                        with ui.row().classes('items-center gap-2 no-wrap'):
                                            ui.icon('gps_fixed', size='16px').style('color:#14513f')
                                            hub_gps_lbl = ui.label('使用目前 GPS 定位').style('font-size:12px;font-weight:700;color:#14513f')
                                    ui.separator().classes('q-my-xs')
                                    for loc_opt in DEMO_LOCATIONS:
                                        with ui.menu_item(on_click=lambda loc_opt=loc_opt: set_user_location(loc_opt)).style('border-radius:10px'):
                                            with ui.row().classes('items-center gap-2 no-wrap'):
                                                ui.icon('place', size='16px').style('color:#57665f')
                                                hub_demo_loc_labels[loc_opt['id']] = ui.label(loc_opt['label']).style('font-size:12px;font-weight:600;color:#172e29')
                            hub_itinerary_btn = ui.button('規劃活動行程', icon='route', on_click=lambda: set_find_mode('itinerary')).props('flat dense no-caps').classes('bite-hub-itin-btn')
                    with ui.row().classes('bite-map-head'):
                        with ui.element('div').classes('bite-map-head-left'):
                            map_back_btn = ui.button('返回', icon='arrow_back', on_click=lambda: set_find_mode('hub')).props('flat dense no-caps').classes('bite-location-control').tooltip('返回找吃的頁面')
                            with ui.button('定位附近美食',icon='my_location',on_click=lambda: locate_nearby()).props('flat dense no-caps').classes('bite-location-control') as locate_btn:
                                locate_btn.tooltip('定位並查看附近店家')
                                with ui.menu().props('anchor="bottom left" self="top left" :offset="[0, 10]"').classes('bite-nearby-menu') as nearby_menu:
                                    with ui.column().classes('bite-nearby-panel gap-0'):
                                        with ui.row().classes('bite-nearby-header items-center justify-between w-full'):
                                            nearby_heading = ui.label('附近店家').style('font-size:13px;font-weight:700;color:#172e29')
                                            nearby_relocate_btn = ui.button('重新定位',icon='my_location',on_click=lambda: locate_nearby(notify=True)).props('flat dense no-caps size=sm').style('color:#1d6b52;font-weight:600')
                                        nearby_list = ui.column().classes('bite-nearby-list gap-0')
                        itinerary_btn = ui.button('吃貨行程',icon='route',on_click=lambda:set_find_mode('itinerary')).props('flat dense no-caps').classes('bite-itinerary-island').tooltip('規劃吃貨行程')
                    category_buttons = {}
                    with ui.row().classes('bite-map-filters'):
                        for cat_key, meta in CATEGORY_META.items():
                            btn_cls = 'bite-filter-chip active' if cat_key == 'all' else 'bite-filter-chip'
                            btn = ui.button(f"{meta['icon']} {meta['label']}", on_click=lambda cat_key=cat_key: select_category(cat_key)).props('flat dense no-caps').classes(btn_cls)
                            category_buttons[cat_key] = btn
                        search_area_btn = ui.button('搜尋此區', icon='travel_explore', on_click=lambda: search_this_area()).props('flat dense no-caps').classes('bite-filter-chip').tooltip('依目前地圖範圍搜尋 Google Maps 店家')
                    with ui.element('div').classes('bite-map'):
                        ui.element('div').props('id=food-map')
            nav_items = [
                ('threads', 'dynamic_feed', '串文'),
                ('events', 'groups', '飯局'),
                ('discover', 'restaurant', '找吃的'),
                ('messages', 'forum', '訊息'),
                ('profile', 'person', '我的頁面'),
            ]
            nav_buttons = {}
            nav_btn_elements = {}
            messages_badge = None
            with ui.row().classes('bite-bottom-dock'):
                ui.element('div').classes('bite-dock-slider')
                for key, icon, label in nav_items:
                    with ui.element('div').classes('bite-nav') as nav:
                        nav_btn_elements[key] = ui.button(label,icon=icon,on_click=lambda key=key: switch_view(key)).props('flat no-caps')
                        if key == 'messages':
                            messages_badge = ui.label('').classes('bite-nav-badge')
                    nav_buttons[key] = nav
            ui.element('div').classes('bite-phone-homebar')

    with ui.dialog() as search_dialog, ui.card().classes('w-full'):
        search_dialog_title = ui.label('搜尋附近美食').classes('text-h6')
        search_input = ui.input(placeholder='搜尋 Google Maps 餐廳、飲料店、咖啡館…').props('rounded outlined dense clearable autofocus').classes('bite-search')
        search_input.on('keydown.enter', lambda: search_from_bar())
        with ui.row().classes('justify-end w-full q-mt-sm'):
            search_cancel_btn = ui.button('取消', on_click=search_dialog.close).props('flat no-caps')
            search_go_btn = ui.button('搜尋', icon='search', on_click=lambda: search_from_bar()).props('unelevated no-caps').style('background:#14513f;color:#fff;border-radius:10px')

    coauthor_options = {pid: f"{p['avatar']} {p['name']}" for pid, p in HOST_PROFILES.items()}
    photo_theme_presets = {
        'friends_food': ('🍽️ 聚餐美食＋好友合照', ['photo-1528605248644-14dd04022da1', 'photo-1547592180-85f173990554', 'photo-1543269865-cbf427effbad', 'photo-1504674900247-0877df9cc836']),
        'cafe_vibe': ('☕ 咖啡日常＋氛圍', ['photo-1495474472287-4d71bcdd2085', 'photo-1501339847302-ac426a4a7cbb', 'photo-1551024709-8f23befc6f87', 'photo-1554118811-1e0d58224f24']),
        'drinks_night': ('🍸 微醺舉杯＋酒場', ['photo-1515169067868-5387ec356754', 'photo-1511632765486-a01980e01a18', 'photo-1514933651103-005eec06c04b', 'photo-1552566626-52f8b828add9']),
        'ramen_solo': ('🍜 熱湯拉麵＋小菜', ['photo-1557872943-16a5ac26437e', 'photo-1569718212165-3a8278d5f624', 'photo-1496116218417-1a781b1c416c', 'photo-1555396273-367ea4eb4db5']),
    }
    collage_style_labels = {'split3': '🖼️ 三圖拼貼', 'grid4': '⊞ 四圖網格', 'single': '📷 單張照片'}
    with ui.dialog() as post_dialog, ui.card().classes('w-full max-w-lg'):
        post_dialog_title = ui.label('建立串文').classes('text-h6')
        post_text = ui.textarea('寫下你的美食日常',placeholder='分享今天的餐點、心情或照片故事…').props('outlined autogrow').classes('w-full')
        with ui.row().classes('w-full'):
            post_place = ui.input('標記店家',value='老張牛肉麵').props('outlined dense').classes('col')
            post_tag = ui.input('貼文標籤',value='我的日常').props('outlined dense').classes('col')
        with ui.row().classes('w-full'):
            post_photo_theme = ui.select(
                {k: v[0] for k, v in photo_theme_presets.items()},
                value='friends_food',
                label='加入照片組',
            ).props('outlined dense options-dense').classes('col')
            post_collage_style = ui.select(
                collage_style_labels,
                value='split3',
                label='拼貼方式',
            ).props('outlined dense options-dense').classes('col')
        post_photo_preview = ui.row().classes('w-full gap-1 no-wrap')
        ui.separator().classes('q-my-xs')
        post_add_collab_switch = ui.switch('要加入其他共同創作者嗎？（聯合打卡）', value=False).props('dense color=primary')
        with ui.column().classes('w-full gap-1') as post_coauthor_box:
            post_coauthors = ui.select(coauthor_options, value=[], multiple=True, label='選擇共同創作者（將同步顯示在對方主頁）').props('outlined dense options-dense use-chips clearable').classes('w-full')
        post_coauthor_box.bind_visibility_from(post_add_collab_switch, 'value')
        with ui.row().classes('justify-end w-full q-mt-sm'):
            post_cancel_btn = ui.button('取消',on_click=post_dialog.close).props('flat no-caps')
            post_publish_btn = ui.button('發布串文',on_click=lambda: publish_post()).props('unelevated no-caps').style('background:#14513f;color:#fff;border-radius:10px')

    with ui.dialog() as host_profile_dialog, ui.card().classes('w-full max-w-sm'):
        host_profile_body = ui.column().classes('w-full gap-2')

    with ui.dialog().props('position="top"') as place_detail_dialog, ui.card().classes('w-full max-w-sm').style('margin-top:20px;padding:0;overflow:hidden;border-radius:18px;max-height:86vh'):
        place_detail_body = ui.column().classes('w-full gap-0').style('max-height:86vh;overflow-y:auto')

    with ui.dialog() as comment_dialog, ui.card().classes('w-full max-w-md'):
        comment_dialog_body = ui.column().classes('w-full gap-2')

    with ui.dialog() as gallery_dialog, ui.card().classes('w-full').style('padding:0;overflow:hidden;background:#111714;color:#fff'):
        gallery_dialog_body = ui.column().classes('w-full gap-0')

    with ui.dialog() as chat_context_dialog, ui.card().classes('w-full max-w-sm').style('padding:14px 14px 12px;border-radius:22px'):
        chat_context_body = ui.column().classes('w-full gap-1')

    with ui.dialog() as chat_report_dialog, ui.card().classes('w-full max-w-sm').style('border-radius:20px'):
        chat_report_body = ui.column().classes('w-full gap-2')

    with ui.dialog() as google_sync_dialog, ui.card().classes('w-full max-w-md').style('border-radius:22px;max-height:86vh;overflow-y:auto'):
        google_sync_body = ui.column().classes('w-full gap-2')

    with ui.dialog() as edit_post_dialog, ui.card().classes('w-full max-w-lg'):
        edit_post_dialog_title = ui.label('編輯貼文').classes('text-h6')
        edit_post_text = ui.textarea('貼文內容', placeholder='修改你的美食日常…').props('outlined autogrow').classes('w-full')
        with ui.row().classes('w-full'):
            edit_post_place = ui.input('標記店家').props('outlined dense').classes('col')
            edit_post_tag = ui.input('貼文標籤').props('outlined dense').classes('col')
        edit_post_coauthors = ui.select(coauthor_options, value=[], multiple=True, label='聯合打卡創作者（可複選）').props('outlined dense options-dense use-chips clearable').classes('w-full')
        with ui.row().classes('justify-end w-full q-mt-sm'):
            edit_post_cancel_btn = ui.button('取消', on_click=edit_post_dialog.close).props('flat no-caps')
            edit_post_save_btn = ui.button('儲存變更', on_click=lambda: save_edited_post()).props('unelevated no-caps')

    with ui.dialog() as delete_post_dialog, ui.card().classes('w-full max-w-sm'):
        delete_post_dialog_title = ui.label('刪除貼文').classes('text-h6')
        delete_target_label = ui.label('').style('font-size:13px;color:#57665f;line-height:1.5')
        with ui.row().classes('justify-end w-full q-mt-sm'):
            delete_post_cancel_btn = ui.button('取消', on_click=delete_post_dialog.close).props('flat no-caps')
            delete_post_confirm_btn = ui.button('確認刪除', on_click=lambda: confirm_delete_post()).props('unelevated no-caps color=negative')

    report_reasons = ['垃圾廣告或推銷內容', '不實店家或價格資訊', '不當、冒犯或騷擾言論', '重複或洗版內容']
    with ui.dialog() as report_dialog, ui.card().classes('w-full max-w-sm'):
        report_dialog_title = ui.label('檢舉貼文').classes('text-h6')
        report_target_label = ui.label('').style('font-size:12px;color:#75817c')
        report_reason = ui.radio({r: r for r in report_reasons}, value=report_reasons[0]).props('dense')
        with ui.row().classes('justify-end w-full q-mt-sm'):
            report_cancel_btn = ui.button('取消', on_click=report_dialog.close).props('flat no-caps')
            report_submit_btn = ui.button('送出檢舉', on_click=lambda: submit_report()).props('unelevated no-caps color=negative')

    with ui.dialog() as add_friend_dialog, ui.card().classes('w-full max-w-md'):
        add_friend_dialog_title = ui.label('新增好友').classes('text-h6')
        with ui.row().classes('items-center gap-2 w-full no-wrap'):
            add_friend_input = ui.input(placeholder='輸入飯友名稱或帳號（例：@foodie）').props('outlined dense').classes('col')
            add_friend_go_btn = ui.button('加入', on_click=lambda: add_friend_by_name()).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:10px;padding:0 14px;height:40px')
        add_friend_input.on('keydown.enter', lambda: add_friend_by_name())
        add_friend_rec_lbl = ui.label('推薦飯友').style('font-size:12px;font-weight:700;color:#75817c;margin-top:8px')
        add_friend_list = ui.column().classes('w-full gap-0')
        with ui.row().classes('justify-end w-full q-mt-sm'):
            add_friend_close_btn = ui.button('關閉', on_click=add_friend_dialog.close).props('flat no-caps')

    with ui.dialog() as group_dialog, ui.card().classes('w-full max-w-md'):
        group_dialog_title = ui.label('建立新的吃貨群組').classes('text-h6')
        new_group_name = ui.input('群組名稱', placeholder='例：台北拉麵巡禮團').classes('w-full')
        new_group_topic = ui.input('群組主題', placeholder='例：每週探訪一間巷弄拉麵').classes('w-full')
        new_group_avatar = ui.select(['🍜', '🧋', '☕', '🍢', '🍰', '🍻', '🥘'], value='🍜', label='群組頭像').classes('w-full')
        with ui.row().classes('justify-end w-full q-mt-sm'):
            group_cancel_btn = ui.button('取消', on_click=group_dialog.close).props('flat no-caps')
            group_create_btn = ui.button('建立群組', on_click=lambda: create_group()).props('unelevated no-caps')

    with ui.dialog() as plan_dialog, ui.card().classes('w-full max-w-xl'):
        plan_dialog_title = ui.label('把「我現在想吃什麼」變成一條路線').classes('text-h6')
        with ui.row().classes('w-full'):
            plan_origin = ui.input('我現在在',value='公館').classes('col')
            plan_area = ui.input('想去的區域',value='信義區').classes('col')
        plan_need = ui.textarea('今天的狀態',value='現在中午，今晚想一個人去喝一杯，不想跑太多地方。',placeholder='時間、預算、同行人數、想吃的類型…').classes('w-full')
        plan_results = ui.column().classes('w-full gap-2')
        with ui.row().classes('justify-end w-full'):
            plan_close_btn = ui.button('關閉',on_click=plan_dialog.close).props('flat no-caps')
            plan_go_btn = ui.button('幫我排一條',on_click=lambda: make_plan()).props('unelevated no-caps')

    smoking_options = ['🚭 拒煙', '不介意二手菸', '偶爾抽菸']
    drinking_options = ['🍷 愛喝酒', '🥂 偶爾小酌', '🍵 滴酒不沾']
    mbti_options = [
        'INTJ', 'INTP', 'ENTJ', 'ENTP',
        'INFJ', 'INFP', 'ENFJ', 'ENFP',
        'ISTJ', 'ISFJ', 'ESTJ', 'ESFJ',
        'ISTP', 'ISFP', 'ESTP', 'ESFP',
    ]
    zodiac_options = [
        '♈ 牡羊', '♉ 金牛', '♊ 雙子', '♋ 巨蟹',
        '♌ 獅子', '♍ 處女', '♎ 天秤', '♏ 天蠍',
        '♐ 射手', '♑ 摩羯', '♒ 水瓶', '♓ 雙魚',
    ]
    food_options = ['台式小吃', '牛肉麵', '火鍋', '日式料理', '韓式料理', '熱炒', '燒肉', '海鮮', '甜點', '咖啡', '素食']
    style_options = ['巷弄小店', '一個人友善', '深夜食堂', '平價高 CP', '在地老店', '約會餐廳', '酒吧微醺', '蔬食友善', '早午餐']
    single_choice_groups = {'smoking', 'drinking', 'mbti', 'zodiac'}
    preference_buttons = {
        'smoking': {},
        'drinking': {},
        'mbti': {},
        'zodiac': {},
        'foods': {},
        'styles': {},
    }
    preference_btn_widgets = {k: {} for k in preference_buttons}
    with ui.dialog() as profile_dialog, ui.card().classes('w-full max-w-lg').style('max-height:86vh;overflow-y:auto'):
        profile_dialog_title = ui.label('編輯主頁').classes('text-h6')
        profile_name = ui.input('顯示名稱').classes('w-full')
        profile_bio = ui.textarea('個人簡介').props('autogrow').classes('w-full')

        pref_lbl_smoking = ui.label('吸菸習慣（單選）').style('font-size:13px;font-weight:700;margin-top:6px')
        with ui.element('div').classes('bite-pref-grid-3 w-full'):
            for option in smoking_options:
                with ui.element('div').classes('bite-pref-choice') as choice:
                    preference_btn_widgets['smoking'][option] = ui.button(option, on_click=lambda option=option: toggle_profile_preference('smoking', option)).props('outline dense no-caps')
                preference_buttons['smoking'][option] = choice

        pref_lbl_drinking = ui.label('喝酒習慣（單選）').style('font-size:13px;font-weight:700;margin-top:8px')
        with ui.element('div').classes('bite-pref-grid-3 w-full'):
            for option in drinking_options:
                with ui.element('div').classes('bite-pref-choice') as choice:
                    preference_btn_widgets['drinking'][option] = ui.button(option, on_click=lambda option=option: toggle_profile_preference('drinking', option)).props('outline dense no-caps')
                preference_buttons['drinking'][option] = choice

        pref_lbl_mbti = ui.label('MBTI（16 型單選）').style('font-size:13px;font-weight:700;margin-top:8px')
        with ui.element('div').classes('bite-pref-grid-4 w-full'):
            for option in mbti_options:
                with ui.element('div').classes('bite-pref-choice') as choice:
                    preference_btn_widgets['mbti'][option] = ui.button(option, on_click=lambda option=option: toggle_profile_preference('mbti', option)).props('outline dense no-caps')
                preference_buttons['mbti'][option] = choice

        pref_lbl_zodiac = ui.label('星座（12 星座單選）').style('font-size:13px;font-weight:700;margin-top:8px')
        with ui.element('div').classes('bite-pref-grid-4 w-full'):
            for option in zodiac_options:
                with ui.element('div').classes('bite-pref-choice') as choice:
                    preference_btn_widgets['zodiac'][option] = ui.button(option, on_click=lambda option=option: toggle_profile_preference('zodiac', option)).props('outline dense no-caps')
                preference_buttons['zodiac'][option] = choice

        pref_lbl_foods = ui.label('喜好食物（可複選）').style('font-size:13px;font-weight:700;margin-top:8px')
        with ui.element('div').classes('bite-pref-grid-3 w-full'):
            for option in food_options:
                with ui.element('div').classes('bite-pref-choice') as choice:
                    preference_btn_widgets['foods'][option] = ui.button(option, on_click=lambda option=option: toggle_profile_preference('foods', option)).props('outline dense no-caps')
                preference_buttons['foods'][option] = choice

        pref_lbl_styles = ui.label('喜好風格（可複選）').style('font-size:13px;font-weight:700;margin-top:8px')
        with ui.element('div').classes('bite-pref-grid w-full'):
            for option in style_options:
                with ui.element('div').classes('bite-pref-choice') as choice:
                    preference_btn_widgets['styles'][option] = ui.button(option, on_click=lambda option=option: toggle_profile_preference('styles', option)).props('outline dense no-caps')
                preference_buttons['styles'][option] = choice

        with ui.row().classes('justify-end w-full q-mt-sm'):
            profile_cancel_btn = ui.button('取消', on_click=profile_dialog.close).props('flat no-caps')
            profile_save_btn = ui.button('儲存主頁', on_click=lambda: save_profile()).props('unelevated no-caps')

    with ui.dialog() as gmap_dialog, ui.card().classes('w-full max-w-lg'):
        gmap_dialog_title = ui.label('Google Maps 店家連線狀態').classes('text-h6')
        gmap_status_label = ui.label('').style('font-size:13px;line-height:1.6;color:#172e29')
        gmap_intro_lbl = ui.label('若要即時載入 Google Maps 真實餐廳、飲料店、咖啡館、星星評分與店內環境照片：').style('font-size:12px;font-weight:600;margin-top:6px')
        gmap_steps_lbl = ui.label('1. 在 Google Cloud Console 啟用「Places API (New)」。\n2. 確認 API 金鑰的 API 限制已勾選「Places API (New)」。\n3. 在專案 .env 加入 GOOGLE_PLACES_KEY=你的金鑰，或直接貼在下方即時測試（僅暫存於記憶體）。').style('font-size:12px;color:#57665f;white-space:pre-line;line-height:1.7')
        gmap_key_input = ui.input('Google Places API (New) 金鑰（選填，即時生效）', password=True, password_toggle_button=True).props('outlined dense').classes('w-full')
        with ui.row().classes('justify-end w-full q-mt-sm'):
            gmap_close_btn = ui.button('關閉', on_click=gmap_dialog.close).props('flat no-caps')
            gmap_test_btn = ui.button('測試並重新載入', icon='refresh', on_click=lambda: apply_google_key()).props('unelevated no-caps')

    def update_google_status_ui():
        gmap_status_label.set_text(state['places_message'])
        if state['view'] == 'more':
            render_content()

    GOOGLE_G_SVG = (
        '<svg viewBox="0 0 24 24" style="width:18px;height:18px;display:block;flex:none">'
        '<path fill="#4285F4" d="M23.5 12.3c0-.8-.1-1.6-.2-2.3H12v4.5h6.5c-.3 1.5-1.1 2.8-2.4 3.6v3h3.9c2.3-2.1 3.5-5.2 3.5-8.8z"/>'
        '<path fill="#34A853" d="M12 24c3.2 0 6-1.1 8-2.9l-3.9-3c-1.1.7-2.5 1.2-4.1 1.2-3.2 0-5.8-2.1-6.8-5H1.2v3.1C3.2 21.3 7.3 24 12 24z"/>'
        '<path fill="#FBBC05" d="M5.2 14.3c-.2-.7-.4-1.5-.4-2.3s.1-1.6.4-2.3V6.6H1.2C.4 8.2 0 10 0 12s.4 3.8 1.2 5.4l4-3.1z"/>'
        '<path fill="#EA4335" d="M12 4.8c1.8 0 3.3.6 4.6 1.8l3.4-3.4C18 1.2 15.2 0 12 0 7.3 0 3.2 2.7 1.2 6.6l4 3.1c1-2.9 3.6-4.9 6.8-4.9z"/>'
        '</svg>'
    )

    def import_places_to_saved(places_list, source_label=''):
        if not places_list:
            notify(t('沒有解析到可匯入的店家，請確認檔案或文字內容', 'No places found to import—please check your file or text'), type='warning')
            return 0
        added = 0
        for p in places_list:
            pid = p.get('id')
            if not pid:
                continue
            if pid not in state['saved_places']:
                added += 1
            state['saved_places'][pid] = dict(p, saved=True)
            if all(existing.get('id') != pid for existing in state['places']):
                state['places'].append(dict(p))
        state['pin_saved'] = True
        state['gmaps_imported_count'] = int(state.get('gmaps_imported_count', 0)) + added
        state['notifications'].insert(
            0,
            (
                '🗺️',
                t(f"已從 Google Maps 轉移 {len(places_list)} 間珍藏餐廳", f"Imported {len(places_list)} Google Maps saved spots"),
                source_label or t('已自動釘選於地圖', 'Pinned to your map'),
            ),
        )
        refresh_map_display(push_to_js=True)
        notify(
            t(
                f"✨ 成功轉移 {len(places_list)} 間 Google Maps 珍藏（新增 {added} 間），已釘選在地圖上！",
                f"✨ Transferred {len(places_list)} saved spots ({added} new) & pinned to your map!",
            ),
            type='positive',
        )
        render_content()
        render_google_sync_dialog()
        return added

    def sign_in_google_demo():
        state['google_user'] = {
            'email': 'demo.foodie@example.com',
            'name': state['profile']['name'],
            'mode': 'demo',
        }
        notify(t('已登入 Google 帳號（demo.foodie@example.com）', 'Signed in with Google (demo.foodie@example.com)'), type='positive')
        render_content()
        render_google_sync_dialog()

    def sign_out_google():
        sid = request.cookies.get(auth.COOKIE)
        if sid:
            auth.logout(sid)
        state['google_user'] = None
        notify(t('已登出 Google 帳號', 'Signed out of Google'), type='info')
        render_content()
        render_google_sync_dialog()

    def render_google_sync_dialog():
        lang = cur_lang()
        guser = state.get('google_user')
        google_sync_body.clear()
        with google_sync_body:
            with ui.row().classes('items-center justify-between w-full no-wrap'):
                with ui.row().classes('items-center gap-2 no-wrap'):
                    ui.html(GOOGLE_G_SVG, sanitize=False, tag='span')
                    ui.label(t('Google 帳號與珍藏轉移', 'Google Sign-In & Maps Import')).style('font-size:16px;font-weight:700;color:#172e29')
                ui.button(icon='close', on_click=google_sync_dialog.close).props('flat round dense size=sm')

            if not guser:
                ui.label(t(
                    '登入 Google 帳號後，就能將你原本在 Google Maps 累積的星號、想去清單與口袋愛店一鍵搬家到「咬一口」，打開地圖立刻看得到！',
                    'Sign in with Google to bring your Google Maps Starred, Want to Go, and Favorite spots straight into Bite Club—pinned right on your map.',
                )).style('font-size:12.5px;color:#57665f;line-height:1.6')

                with ui.column().classes('w-full gap-2 q-mt-xs'):
                    if has_real_google_oauth:
                        with ui.button(on_click=lambda: ui.navigate.to('/oauth/start/food')).props('unelevated no-caps').classes('w-full').style('background:#fff;color:#172e29;border:1px solid #d5ded8;border-radius:12px;height:42px;font-weight:700'):
                            with ui.row().classes('items-center gap-2 no-wrap'):
                                ui.html(GOOGLE_G_SVG, sanitize=False, tag='span')
                                ui.label(t('使用 Google 帳號登入', 'Continue with Google'))
                    else:
                        with ui.button(on_click=sign_in_google_demo).props('unelevated no-caps').classes('w-full').style('background:#14513f;color:#fff;border-radius:12px;height:42px;font-weight:700'):
                            with ui.row().classes('items-center gap-2 no-wrap'):
                                ui.html(GOOGLE_G_SVG, sanitize=False, tag='span')
                                ui.label(t('登入 Google 帳號（快速體驗）', 'Sign in with Google (Demo)'))
                        ui.label(t(
                            '提示：若要在正式環境啟用真實 Google OAuth，只需在 .env 填入 GOOGLE_OAUTH_CLIENT_ID 與 GOOGLE_OAUTH_CLIENT_SECRET 即可自動切換。',
                            'Tip: Add GOOGLE_OAUTH_CLIENT_ID & GOOGLE_OAUTH_CLIENT_SECRET in .env to switch automatically to live Google OAuth.',
                        )).style('font-size:11px;color:#75817c;line-height:1.5')
                return

            # 已登入 Google 帳號：顯示帳號列＋三種一鍵轉移方式
            with ui.row().classes('items-center justify-between w-full no-wrap').style('background:#eef5f0;padding:8px 11px;border-radius:12px'):
                with ui.row().classes('items-center gap-2 no-wrap').style('min-width:0'):
                    ui.icon('verified_user', size='18px').style('color:#14513f;flex:none')
                    with ui.column().classes('gap-0').style('min-width:0'):
                        ui.label(guser['email']).style('font-size:12px;font-weight:700;color:#172e29;white-space:nowrap;overflow:hidden;text-overflow:ellipsis')
                        ui.label(t(f"目前咬一口共有 {len(state['saved_places'])} 間珍藏", f"{len(state['saved_places'])} saved spots in Bite Club")).style('font-size:10.5px;color:#57665f')
                ui.button(t('登出', 'Sign out'), on_click=sign_out_google).props('flat dense no-caps size=xs').style('color:#75817c;font-weight:600;flex:none')

            # 三種轉移方式切換
            tab = state.get('gmaps_import_tab', 'quick')
            with ui.element('div').classes('bite-detail-tabs q-mt-xs'):
                for tk, t_zh, t_en in (
                    ('quick', '⚡ 一鍵轉移', '⚡ 1-Click'),
                    ('file', '📂 Takeout 檔', '📂 Takeout'),
                    ('paste', '🔗 貼上清單', '🔗 Paste'),
                ):
                    ui.button(
                        t_en if lang == 'en' else t_zh,
                        on_click=lambda k=tk: (state.__setitem__('gmaps_import_tab', k), render_google_sync_dialog()),
                    ).props('flat dense no-caps').classes('active' if tab == tk else '')

            if tab == 'quick':
                ui.label(t('勾選要從 Google Maps 搬進咬一口的珍藏清單：', 'Pick which Google Maps lists to transfer:')).style('font-size:12px;font-weight:700;color:#172e29;margin-top:4px')
                sel_lists = list(state.get('gmaps_selected_demo_lists') or [])

                def toggle_demo_list(lk):
                    cur = list(state.get('gmaps_selected_demo_lists') or [])
                    if lk in cur:
                        cur.remove(lk)
                    else:
                        cur.append(lk)
                    state['gmaps_selected_demo_lists'] = cur
                    render_google_sync_dialog()

                with ui.column().classes('w-full gap-1'):
                    for lk, meta in DEMO_GMAPS_LISTS.items():
                        checked = lk in sel_lists
                        cnt = len(meta['place_ids'])
                        lbl = f"{meta['label_en'] if lang == 'en' else meta['label_zh']}（{cnt}）"
                        with ui.row().classes('items-center justify-between w-full').style('padding:6px 10px;border-radius:10px;border:1px solid #e6ebe6;background:#fff;cursor:pointer').on('click', lambda _, k=lk: toggle_demo_list(k)):
                            ui.label(lbl).style('font-size:13px;font-weight:600;color:#172e29')
                            ui.icon('check_circle' if checked else 'radio_button_unchecked', size='20px').style('color:#14513f' if checked else 'color:#b5c0ba')

                preview_places = get_demo_gmaps_places(sel_lists)
                ui.button(
                    t(f"✨ 一鍵全部轉移（共 {len(preview_places)} 間）", f"✨ Transfer All ({len(preview_places)} Spots)"),
                    on_click=lambda ps=preview_places: import_places_to_saved(ps, t('Google Maps 一鍵同步', 'Google Maps 1-Click Sync')),
                ).props('unelevated no-caps').classes('w-full q-mt-xs').style('background:#14513f;color:#fff;border-radius:12px;height:40px;font-weight:700')

            elif tab == 'file':
                ui.label(t(
                    '上傳你從 Google Takeout 匯出的真實珍藏檔案（支援 Saved Places.json 或「想去的地點.csv / 收藏.csv」），系統會一鍵全部解析並釘選到地圖！',
                    'Upload your real Google Takeout file (Saved Places.json or any Saved List .csv)—all places will be imported & pinned to your map.',
                )).style('font-size:12px;color:#57665f;line-height:1.55;margin-top:4px')
                ui.link(
                    t('前往 Google Takeout 下載珍藏 ↗', 'Open Google Takeout ↗'),
                    'https://takeout.google.com/',
                    new_tab=True,
                ).style('font-size:12px;font-weight:700;color:#14513f;text-decoration:none')

                async def handle_takeout_upload(e):
                    try:
                        fname = getattr(e, 'name', '') or (getattr(e, 'file', None) and e.file.name) or 'saved.json'
                        if hasattr(e, 'file') and hasattr(e.file, 'read'):
                            raw_bytes = await e.file.read()
                        elif hasattr(e, 'content'):
                            raw_bytes = e.content.read()
                        else:
                            raw_bytes = b''
                        places = parse_uploaded_gmaps_file(fname, raw_bytes)
                        import_places_to_saved(places, fname)
                    except Exception:
                        notify(t('無法解析該檔案，請確認為 Google Takeout 匯出的 JSON 或 CSV 檔', 'Could not parse file—please upload a Google Takeout JSON or CSV'), type='negative')

                ui.upload(
                    label=t('點此上傳 Saved Places.json 或清單 .csv', 'Upload Saved Places.json or .csv'),
                    auto_upload=True,
                    on_upload=handle_takeout_upload,
                ).props('accept=".json,.csv,.txt" flat bordered color=primary').classes('w-full')

            else:
                ui.label(t(
                    '直接從 Google Maps 複製店家分享連結或店名清單（每行一間），一鍵批次匯入珍藏：',
                    'Paste Google Maps share links or restaurant names (one per line) to import in bulk:',
                )).style('font-size:12px;color:#57665f;line-height:1.5;margin-top:4px')
                paste_box = ui.textarea(
                    placeholder=t('例：\n永康牛肉麵\n木光手沖咖啡館\nhttps://www.google.com/maps/place/...', 'e.g.\nYongkang Beef Noodles\nhttps://www.google.com/maps/place/...'),
                ).props('outlined autogrow').classes('w-full')
                ui.button(
                    t('✨ 一鍵解析並匯入珍藏', '✨ Parse & Import All'),
                    on_click=lambda box=paste_box: import_places_to_saved(parse_pasted_gmaps_text(box.value or ''), t('貼上清單匯入', 'Pasted List Import')),
                ).props('unelevated no-caps').classes('w-full').style('background:#14513f;color:#fff;border-radius:12px;height:40px;font-weight:700')

            ui.label(t(
                '說明：Google 官方未開放第三方 App 透過 OAuth 直接讀取私人地圖珍藏；真實帳號可使用上方的「Takeout 檔案」或「貼上清單」一鍵無痛匯入。',
                'Note: Google does not expose private Maps Saved Lists via OAuth API—use Takeout upload or Paste List above for real personal lists.',
            )).style('font-size:10.5px;color:#829089;line-height:1.45;margin-top:4px')

            with ui.row().classes('items-center justify-between w-full q-mt-xs'):
                ui.button(
                    t('🗺️ 去地圖看珍藏', '🗺️ View on Map'),
                    on_click=lambda: (google_sync_dialog.close(), state.__setitem__('find_mode', 'map'), switch_view('discover')),
                ).props('flat dense no-caps').style('color:#14513f;font-weight:700')
                ui.button(t('完成', 'Done'), on_click=google_sync_dialog.close).props('flat dense no-caps')

    def open_google_sync_dialog():
        render_google_sync_dialog()
        google_sync_dialog.open()

    def update_notification_bell():
        enabled = state['notifications_enabled']
        notif_bell_btn.props(f"icon={'notifications' if enabled else 'notifications_off'}")
        notif_bell_btn.style('color:#172e29' if enabled else 'color:#9aa7a0')

    def set_notifications_enabled(enabled):
        state['notifications_enabled'] = bool(enabled)
        update_notification_bell()
        is_en = state['lang'] == 'en'
        notify(
            ('Notifications enabled' if enabled else 'Notifications muted')
            if is_en
            else ('已開啟通知提醒' if enabled else '已關閉通知提醒'),
            type='positive' if enabled else 'info',
        )
        if state['view'] in ('more', 'notifications'):
            render_content()

    def current_preferences():
        return [*state['profile']['foods'], *state['profile']['styles']]

    def render_nearby_list():
        nearby_list.clear()
        lang = cur_lang()
        visible = state['visible_places']
        source_tag = 'Google Maps' if state['places_source'] == 'google' else t('精選店家', 'Curated Picks')
        pref_tag = t('・喜好', ' · Picks') if state['only_preferred'] else ''
        nearby_heading.set_text(
            f"Nearby Spots ({len(visible)} · {source_tag}{pref_tag})"
            if lang == 'en'
            else f"附近店家（{len(visible)}・{source_tag}{pref_tag}）"
        )
        with nearby_list:
            if not visible:
                ui.label(t(
                    '目前沒有符合篩選條件的店家，試試關閉「僅顯示喜好標籤」或切換分類。',
                    'No spots match these filters yet—try turning off preferred tags or switching categories.',
                )).style('font-size:12px;color:#75817c;padding:12px 4px')
                return
            for place in visible:
                meta_icon = CATEGORY_META.get(place.get('kind', 'restaurant'), CATEGORY_META['restaurant'])['icon']
                reviews = f" ({place['reviews']})" if place.get('reviews') else ''
                is_saved = place['id'] in state['saved_places']
                with ui.row().classes('bite-place w-full').on('click', lambda _, place=place: select_nearby_place(place)):
                    ui.image(place.get('thumb_url') or place.get('photo_url', ''))
                    with ui.column().classes('gap-0 col'):
                        ui.label(f"{meta_icon} {t_place_name(place, lang)}").style('font-size:13px;font-weight:700;color:#172e29')
                        ui.label(f"★ {place['rating']}{reviews}・{t_place_category(place, lang)}").style('font-size:11px;color:#75817c')
                    ui.button(
                        icon='star' if is_saved else 'star_border',
                        on_click=lambda _, pid=place['id']: toggle_saved_place(pid),
                    ).props('flat round dense size=sm').style('color:#d98a00' if is_saved else 'color:#98a59e').on('click.stop', lambda: None).tooltip(
                        t('取消珍藏', 'Remove from Saved') if is_saved else t('珍藏餐廳', 'Save Spot')
                    )

    def refresh_map_display(push_to_js=True):
        state['visible_places'] = filter_map_places(
            state['places'],
            state['saved_places'],
            only_preferred=state['only_preferred'],
            preferences=current_preferences(),
            pin_saved=state['pin_saved'],
        )
        render_nearby_list()
        if state['view'] == 'more':
            render_content()
        if push_to_js:
            js_places = [localize_place(p, cur_lang()) for p in state['visible_places']]
            ui.run_javascript('window.foodMap.setPlaces(' + json.dumps(js_places, ensure_ascii=True) + ')')
            push_districts_to_map()

    def build_js_districts():
        lang = cur_lang()
        u_lat = float(state['user_loc']['lat'])
        u_lng = float(state['user_loc']['lng'])
        out = []
        for d in FOOD_DISTRICTS:
            d_lat = float(d['lat'])
            d_lng = float(d['lng'])
            spread = 0.0
            for p in d.get('places') or []:
                if p.get('lat') is not None and p.get('lng') is not None:
                    spread = max(spread, haversine_meters(d_lat, d_lng, float(p['lat']), float(p['lng'])))
            radius_m = int(max(260, min(680, spread + 140)))
            dist_m = haversine_meters(u_lat, u_lng, d_lat, d_lng)
            out.append({
                'id': d['id'],
                'name': t_district_field(d, 'name', lang),
                'lat': d_lat,
                'lng': d_lng,
                'radius_m': radius_m,
                'distance_text': format_distance_i18n(dist_m, lang),
                'spot_count': len(d.get('places') or []),
            })
        return out

    def push_districts_to_map():
        body_layout.client.run_javascript(
            'window.foodMap && window.foodMap.setDistricts && window.foodMap.setDistricts('
            + json.dumps(build_js_districts(), ensure_ascii=True)
            + ')'
        )

    def set_map_style(style_key):
        state['map_style'] = style_key
        t_detail = LANG_TEXT['en' if state['lang'] == 'en' else 'zh']['detail']
        notify(
            f"Map detail: {t_detail.get(style_key, style_key)}"
            if state['lang'] == 'en'
            else f"地圖顯示已切換為「{t_detail.get(style_key, style_key)}」",
            type='info',
        )
        ui.run_javascript(f"window.foodMap.setStyle({json.dumps(style_key)}, {json.dumps(state['lang'])})")

    def set_only_preferred(enabled):
        state['only_preferred'] = bool(enabled)
        refresh_map_display(push_to_js=True)

    def set_pin_saved(enabled):
        state['pin_saved'] = bool(enabled)
        refresh_map_display(push_to_js=True)

    def toggle_saved_place(place_id, extra_place=None):
        if not place_id:
            return
        lang = cur_lang()
        if place_id in state['saved_places']:
            removed = state['saved_places'].pop(place_id)
            pname = t_place_name(removed, lang)
            notify(t(f"已將「{pname}」移出珍藏", f'Removed "{pname}" from Saved'), type='info')
        else:
            all_district_places = [p for d in FOOD_DISTRICTS for p in d['places']]
            found = (
                extra_place
                or next((p for p in state['places'] if p['id'] == place_id), None)
                or next((p for p in all_district_places if p['id'] == place_id), None)
                or next((p for p in PLACES if p['id'] == place_id), None)
            )
            if not found:
                return
            state['saved_places'][place_id] = dict(found)
            pname = t_place_name(found, lang)
            notify(t(f"已珍藏「{pname}」並固定顯示於地圖", f'Saved "{pname}" & pinned to your map'), type='positive')
        refresh_map_display(push_to_js=True)
        if state['view'] in ('profile', 'discover', 'events'):
            render_content()

    ui.on('food_toggle_save', lambda e: toggle_saved_place((e.args or {}).get('id')))

    tab_order = [key for key, _, _ in nav_items]

    def on_swipe_tab(direction):
        d = int(direction or 0)
        if d == 0:
            return
        # 若正在子頁（串文詳情、照片檢視、聊天室、商圈詳情），向右滑（d < 0）優先優雅返回上一層
        if d < 0:
            if state.get('active_photo_post'):
                close_post_photo_page()
                ui.run_javascript('window.foodGestures && window.foodGestures.animateEnter(-1)')
                return
            if state.get('active_thread_post'):
                close_thread_detail()
                ui.run_javascript('window.foodGestures && window.foodGestures.animateEnter(-1)')
                return
            if state['view'] == 'messages':
                if state['active_friend']:
                    close_friend_chat()
                    ui.run_javascript('window.foodGestures && window.foodGestures.animateEnter(-1)')
                    return
                if state['active_group']:
                    close_group_chat()
                    ui.run_javascript('window.foodGestures && window.foodGestures.animateEnter(-1)')
                    return
                if state['active_stranger']:
                    close_stranger_chat()
                    ui.run_javascript('window.foodGestures && window.foodGestures.animateEnter(-1)')
                    return
            if state['view'] in ('saved', 'notifications', 'more'):
                toggle_top_view(state['view'])
                return
            if state['view'] == 'profile' and state.get('profile_preview'):
                switch_view('profile', animate_dir=-1)
                return
            if state['view'] == 'discover' and state['find_mode'] in ('district', 'itinerary', 'other_districts', 'map'):
                set_find_mode('hub')
                body_layout.client.run_javascript('window.foodGestures && window.foodGestures.animateEnter(-1)')
                return
            if state['view'] == 'events' and state.get('event_search_open'):
                close_event_search_page()
                body_layout.client.run_javascript('window.foodGestures && window.foodGestures.animateEnter(-1)')
                return
            if state['view'] == 'events' and state.get('event_solo_open'):
                close_solo_trip_page()
                body_layout.client.run_javascript('window.foodGestures && window.foodGestures.animateEnter(-1)')
                return
            if state['view'] == 'events' and state.get('event_host_open'):
                if state.get('event_host_picker_slot') is not None:
                    close_host_venue_picker()
                else:
                    close_host_meetup_page()
                body_layout.client.run_javascript('window.foodGestures && window.foodGestures.animateEnter(-1)')
                return

        if state['view'] not in tab_order:
            body_layout.client.run_javascript('window.foodGestures && window.foodGestures.animateEnter(0)')
            return
        idx = tab_order.index(state['view'])
        next_idx = idx + (1 if d > 0 else -1)
        if next_idx < 0 or next_idx >= len(tab_order):
            body_layout.client.run_javascript('window.foodGestures && window.foodGestures.animateEnter(0)')
            return
        switch_view(tab_order[next_idx], animate_dir=1 if d > 0 else -1)

    ui.on('food_swipe_tab', lambda e: on_swipe_tab((e.args or {}).get('dir', 0)))

    LANG_TEXT = {
        'zh': {
            'nav': {'threads': '串文', 'events': '飯局', 'discover': '找吃的', 'messages': '訊息', 'profile': '我的頁面', 'more': '更多'},
            'locate': '定位附近美食',
            'map_settings': '地圖設定',
            'itinerary': '吃貨行程',
            'search_area': '搜尋此區',
            'search_placeholder': '搜尋 Google Maps 餐廳、飲料店、咖啡館…',
            'categories': {'all': '全部', 'restaurant': '餐廳', 'drink': '飲料店', 'cafe': '咖啡館', 'bar': '酒吧'},
            'detail': {'minimal': '極簡', 'balanced': '簡潔', 'detailed': '完整'},
        },
        'en': {
            'nav': {'threads': 'Feed', 'events': 'Meetups', 'discover': 'Explore', 'messages': 'Chats', 'profile': 'Profile', 'more': 'More'},
            'locate': 'Nearby',
            'map_settings': 'Map Settings',
            'itinerary': 'Food Route',
            'search_area': 'Search Area',
            'search_placeholder': 'Search restaurants, boba, cafes…',
            'categories': {'all': 'All', 'restaurant': 'Food', 'drink': 'Drinks', 'cafe': 'Cafes', 'bar': 'Bars'},
            'detail': {'minimal': 'Minimal', 'balanced': 'Clean', 'detailed': 'Full'},
        },
    }

    def apply_language_ui():
        lang = cur_lang()
        lt = LANG_TEXT['en' if lang == 'en' else 'zh']
        # 頂部導覽與搜尋列
        brand_txt = t('咬一口', 'Bite Club')
        top_brand_label.set_text(brand_txt)
        top_threads_logo.set_text(brand_txt)
        top_add_post_lbl.set_text(t('發布貼文', 'New Post'))
        top_add_collab_lbl.set_text(t('聯合打卡', 'Co-authored Check-in'))
        top_discover_search.props(f'placeholder="{t("搜尋餐廳、飲料店、咖啡…", "Search food, drinks, cafes…")}"')
        top_events_search.props(f'placeholder="{t("搜尋飯局、地點…", "Search meetups, areas…")}"')
        # 找吃的地圖卡片與全螢幕控制
        hub_map_badge.set_text(t('🗺️ 地圖查詢附近美食', '🗺️ Explore Nearby Food Map'))
        hub_loc_btn.set_text(f"📍 {t_term(state['user_loc']['label'], lang)}")
        hub_gps_lbl.set_text(t('使用目前 GPS 定位', 'Use Current GPS Location'))
        for loc_opt in DEMO_LOCATIONS:
            lbl_el = hub_demo_loc_labels.get(loc_opt['id'])
            if lbl_el is not None:
                lbl_el.set_text(t_term(loc_opt['label'], lang))
        hub_itinerary_btn.set_text(t('規劃活動行程', 'Plan Activity Route'))
        map_back_btn.set_text(t('返回', 'Back'))
        nearby_relocate_btn.set_text(t('重新定位', 'Relocate'))
        # 底部動態島與全螢幕地圖按鈕
        for key, btn in nav_btn_elements.items():
            if key in lt['nav']:
                btn.set_text(lt['nav'][key])
        locate_btn.set_text(lt['locate'])
        itinerary_btn.set_text(lt['itinerary'])
        search_area_btn.set_text(lt['search_area'])
        search_input.props(f'placeholder="{lt["search_placeholder"]}"')
        for cat_key, btn in category_buttons.items():
            icon = CATEGORY_META[cat_key]['icon']
            btn.set_text(f"{icon} {lt['categories'][cat_key]}")
        # 靜態彈窗雙語更新
        search_dialog_title.set_text(t('搜尋附近美食', 'Search Nearby Eats'))
        search_cancel_btn.set_text(t('取消', 'Cancel'))
        search_go_btn.set_text(t('搜尋', 'Search'))

        co_opts = {pid: f"{p['avatar']} {t_profile_name(pid, p['name'], lang)}" for pid, p in HOST_PROFILES.items()}
        post_text.props(f'label="{t("寫下你的美食日常", "What’s on your table?")}" placeholder="{t("分享今天的餐點、心情或照片故事…", "Share what you ate, the vibe, or a quick note…")}"')
        post_place.props(f'label="{t("標記店家", "Spot Name")}"')
        post_tag.props(f'label="{t("貼文標籤", "Tag")}"')
        post_photo_theme.props(f'label="{t("加入照片組", "Photo Set")}"')
        post_photo_theme.set_options({k: t_term(v[0], lang) for k, v in photo_theme_presets.items()}, value=post_photo_theme.value)
        post_collage_style.props(f'label="{t("拼貼方式", "Layout")}"')
        post_collage_style.set_options({k: t_term(v, lang) for k, v in collage_style_labels.items()}, value=post_collage_style.value)
        post_add_collab_switch.set_text(t('要加入其他共同創作者嗎？（聯合打卡）', 'Tag co-authors? (Co-authored Check-in)'))
        post_coauthors.props(f'label="{t("選擇共同創作者（將同步顯示在對方主頁）", "Pick co-authors (shows on their profile too)")}"')
        post_coauthors.set_options(co_opts, value=post_coauthors.value)
        post_cancel_btn.set_text(t('取消', 'Cancel'))
        post_publish_btn.set_text(t('發布串文', 'Post'))

        edit_post_dialog_title.set_text(t('編輯貼文', 'Edit Post'))
        edit_post_text.props(f'label="{t("貼文內容", "Caption")}" placeholder="{t("修改你的美食日常…", "Update your caption…")}"')
        edit_post_place.props(f'label="{t("標記店家", "Spot Name")}"')
        edit_post_tag.props(f'label="{t("貼文標籤", "Tag")}"')
        edit_post_coauthors.props(f'label="{t("聯合打卡創作者（可複選）", "Co-authors")}"')
        edit_post_coauthors.set_options(co_opts, value=edit_post_coauthors.value)
        edit_post_cancel_btn.set_text(t('取消', 'Cancel'))
        edit_post_save_btn.set_text(t('儲存變更', 'Save Changes'))

        delete_post_dialog_title.set_text(t('刪除貼文', 'Delete Post'))
        delete_post_cancel_btn.set_text(t('取消', 'Cancel'))
        delete_post_confirm_btn.set_text(t('確認刪除', 'Delete'))

        report_dialog_title.set_text(t('檢舉貼文', 'Report Post'))
        report_reason.set_options({r: t_term(r, lang) for r in report_reasons}, value=report_reason.value)
        report_cancel_btn.set_text(t('取消', 'Cancel'))
        report_submit_btn.set_text(t('送出檢舉', 'Submit Report'))

        add_friend_dialog_title.set_text(t('新增好友', 'Add Food Buddies'))
        add_friend_input.props(f'placeholder="{t("輸入飯友名稱或帳號（例：@foodie）", "Enter name or handle (e.g. @foodie)")}"')
        add_friend_go_btn.set_text(t('加入', 'Add'))
        add_friend_rec_lbl.set_text(t('推薦飯友', 'Suggested Foodies'))
        add_friend_close_btn.set_text(t('關閉', 'Close'))

        group_dialog_title.set_text(t('建立新的吃貨群組', 'Start a Foodie Group'))
        new_group_name.props(f'label="{t("群組名稱", "Group Name")}" placeholder="{t("例：台北拉麵巡禮團", "e.g., Taipei Ramen Hunters")}"')
        new_group_topic.props(f'label="{t("群組主題", "Topic")}" placeholder="{t("例：每週探訪一間巷弄拉麵", "e.g., Exploring a new ramen spot every week")}"')
        new_group_avatar.props(f'label="{t("群組頭像", "Group Icon")}"')
        group_cancel_btn.set_text(t('取消', 'Cancel'))
        group_create_btn.set_text(t('建立群組', 'Create Group'))

        plan_dialog_title.set_text(t('把「我現在想吃什麼」變成一條路線', 'Turn Cravings Into a Food Route'))
        plan_origin.props(f'label="{t("我現在在", "Starting From")}"')
        plan_area.props(f'label="{t("想去的區域", "Target Area")}"')
        plan_need.props(f'label="{t("今天的狀態", "Your Mood & Plan")}" placeholder="{t("時間、預算、同行人數、想吃的類型…", "Time, budget, group size, cravings…")}"')
        plan_close_btn.set_text(t('關閉', 'Close'))
        plan_go_btn.set_text(t('幫我排一條', 'Build Route'))
        # 同步尚未被使用者改寫的預設範例輸入值
        for inp, zh_def, en_def in (
            (post_place, '老張牛肉麵', 'Lao Zhang Beef Noodles'),
            (post_tag, '我的日常', 'DailyBites'),
            (plan_origin, '公館', 'Gongguan'),
            (plan_area, '信義區', 'Xinyi'),
            (plan_need, '現在中午，今晚想一個人去喝一杯，不想跑太多地方。', "It's noon—tonight I want a chill solo drink nearby without going too far."),
        ):
            if inp.value in (zh_def, en_def):
                inp.set_value(en_def if lang == 'en' else zh_def)

        profile_dialog_title.set_text(t('編輯主頁', 'Edit Profile'))
        profile_name.props(f'label="{t("顯示名稱", "Display Name")}"')
        profile_bio.props(f'label="{t("個人簡介", "Bio")}"')
        pref_lbl_smoking.set_text(t('吸菸習慣（單選）', 'Smoking (Single Choice)'))
        pref_lbl_drinking.set_text(t('喝酒習慣（單選）', 'Drinking (Single Choice)'))
        pref_lbl_mbti.set_text(t('MBTI（16 型單選）', 'MBTI'))
        pref_lbl_zodiac.set_text(t('星座（12 星座單選）', 'Zodiac Sign'))
        pref_lbl_foods.set_text(t('喜好食物（可複選）', 'Favorite Foods'))
        pref_lbl_styles.set_text(t('喜好風格（可複選）', 'Dining Vibes'))
        for grp, btn_map in preference_btn_widgets.items():
            for opt, btn_w in btn_map.items():
                btn_w.set_text(t_term(opt, lang))
        profile_cancel_btn.set_text(t('取消', 'Cancel'))
        profile_save_btn.set_text(t('儲存主頁', 'Save Profile'))

        gmap_dialog_title.set_text(t('Google Maps 店家連線狀態', 'Google Maps Connection'))
        gmap_intro_lbl.set_text(t(
            '若要即時載入 Google Maps 真實餐廳、飲料店、咖啡館、星星評分與店內環境照片：',
            'To pull live restaurants, cafes, ratings, and photos from Google Maps:',
        ))
        gmap_steps_lbl.set_text(t(
            '1. 在 Google Cloud Console 啟用「Places API (New)」。\n2. 確認 API 金鑰的 API 限制已勾選「Places API (New)」。\n3. 在專案 .env 加入 GOOGLE_PLACES_KEY=你的金鑰，或直接貼在下方即時測試（僅暫存於記憶體）。',
            '1. Enable "Places API (New)" in Google Cloud Console.\n2. Allow "Places API (New)" in your API key restrictions.\n3. Add GOOGLE_PLACES_KEY to .env, or paste a key below to test live (kept in memory only).',
        ))
        gmap_key_input.props(f'label="{t("Google Places API (New) 金鑰（選填，即時生效）", "Google Places API (New) Key (optional)")}"')
        gmap_close_btn.set_text(t('關閉', 'Close'))
        gmap_test_btn.set_text(t('測試並重新載入', 'Test & Reload'))

    async def set_language(lang):
        lang_key = 'en' if lang == 'en' else 'zh'
        if state['lang'] == lang_key:
            return
        state['lang'] = lang_key
        apply_language_ui()
        ui.run_javascript('window.foodMap.setLanguage(' + json.dumps(lang_key) + ')')
        refresh_map_display(push_to_js=True)
        render_content()
        notify(
            'Switched to English across the app & map'
            if lang_key == 'en'
            else '已切換為繁體中文（純中文地圖，不含英文）',
            type='positive',
        )
        await load_places(quiet=True)

    async def load_places(lat=None, lng=None, radius=1200, category=None, query=None, quiet=False):
        if category is not None:
            state['place_category'] = category
            for cat_key, btn in category_buttons.items():
                btn.classes(replace='bite-filter-chip active' if cat_key == category else 'bite-filter-chip')
        if query is not None:
            state['search_query'] = query
        if lat is None or lng is None:
            try:
                view = await ui.run_javascript('window.foodMap.getView()', timeout=5)
                lat = view.get('lat', 25.035)
                lng = view.get('lng', 121.545)
                radius = view.get('radius', radius)
            except Exception:
                lat, lng = 25.035, 121.545
        result = await run.io_bound(
            search_places,
            lat,
            lng,
            radius,
            state['place_category'],
            state['search_query'],
            None,
            origin_referer,
            'en' if state['lang'] == 'en' else 'zh-TW',
        )
        state['places'] = result['places']
        state['places_source'] = result['source']
        state['places_status'] = result['status']
        state['places_message'] = result['message']
        update_google_status_ui()
        refresh_map_display(push_to_js=True)
        if not quiet:
            notify(result['message'], type='positive' if result['source'] == 'google' else 'info')

    def update_top_header():
        v = state['view']
        in_events_sub = v == 'events' and (bool(state.get('event_solo_open')) or bool(state.get('event_host_open')))
        top_threads_add_btn.set_visibility(v == 'threads')
        top_threads_logo.set_visibility(v == 'threads')
        top_events_search.set_visibility(v == 'events' and not in_events_sub)
        top_solo_back_btn.set_visibility(in_events_sub)
        top_discover_search.set_visibility(v == 'discover')
        keep_logo = v not in ('threads', 'events', 'discover')
        top_brand_label.set_visibility(keep_logo)
        top_right_search_btn.set_visibility(keep_logo)
        saved_top_btn.props(f"icon={'star' if v == 'saved' else 'star_border'}")

    def record_event_search(term):
        cleaned = (term or '').strip()
        if not cleaned:
            return
        state['event_recent_searches'] = [cleaned, *[x for x in state['event_recent_searches'] if x != cleaned]][:8]

    def open_event_search_page():
        if state['view'] != 'events':
            return
        state['event_solo_open'] = False
        state['event_host_open'] = False
        if not state.get('event_search_open'):
            state['event_search_open'] = True
            render_content()

    def close_event_search_page():
        if state.get('event_search_open'):
            state['event_search_open'] = False
            render_content()

    async def auto_locate_for_solo(show_toast=False):
        if show_toast:
            state['solo_locating'] = True
            render_content()
        try:
            res = await ui.run_javascript('window.foodMap && window.foodMap.getCurrentPosition()', timeout=8)
        except Exception:
            res = {'ok': False}
        state['solo_locating'] = False
        if isinstance(res, dict) and res.get('ok') and res.get('lat') is not None and res.get('lng') is not None:
            lat = float(res['lat'])
            lng = float(res['lng'])
            area_zh = describe_gps_area(lat, lng, 'zh')
            area_shown = describe_gps_area(lat, lng, cur_lang())
            state['user_loc'] = {'id': 'gps', 'label': area_zh, 'lat': lat, 'lng': lng, 'source': 'gps'}
            state['solo_origin_id'] = 'current'
            state['solo_gps_ready'] = True
            state['solo_exclude_ids'] = set()
            hub_loc_btn.set_text(f"📍 {area_shown}")
            if show_toast:
                notify(t(f"已自動定位你目前所在位置：{area_shown}", f"Auto-located: {area_shown}"), type='positive')
            render_content()
        elif show_toast:
            notify(t('無法取得瀏覽器 GPS 權限，目前以預設位置為準（可在瀏覽器允許定位）', 'Browser GPS unavailable—using current area (enable location permission to auto-locate)'), type='info')
            render_content()

    async def open_solo_trip_page():
        state['event_search_open'] = False
        state['event_host_open'] = False
        state['event_solo_open'] = True
        state['solo_mode'] = 'custom'
        state['solo_just_opened'] = True
        state['solo_origin_id'] = 'current'
        render_content()
        if not state.get('solo_gps_ready'):
            await auto_locate_for_solo(show_toast=False)

    def close_solo_trip_page():
        state['event_solo_open'] = False
        render_content()

    def open_host_meetup_page(prefill: dict | None = None):
        state['event_search_open'] = False
        state['event_solo_open'] = False
        state['event_host_open'] = True
        state['event_host_picker_slot'] = None
        if prefill:
            state['host_draft'].update(prefill)
        render_content()

    def close_host_meetup_page():
        state['event_host_open'] = False
        state['event_host_picker_slot'] = None
        render_content()

    def open_host_venue_picker(slot: int = 1):
        state['event_host_picker_slot'] = 2 if int(slot) == 2 else 1
        state['host_picker_query'] = ''
        render_content()

    def close_host_venue_picker():
        state['event_host_picker_slot'] = None
        render_content()

    def close_events_subpage():
        if state.get('event_host_open') and state.get('event_host_picker_slot') is not None:
            state['event_host_picker_slot'] = None
            render_content()
            return
        state['event_solo_open'] = False
        state['event_host_open'] = False
        state['event_host_picker_slot'] = None
        render_content()

    def publish_host_meetup():
        lang = cur_lang()
        d = state['host_draft']
        loc = state.get('user_loc') or DEMO_LOCATIONS[0]
        rec_main = recommend_meetup_venues(
            people_limit=d['limit'],
            budget=d['budget'],
            max_km=d.get('max_km', 3.0),
            origin_lat=float(loc['lat']),
            origin_lng=float(loc['lng']),
            profile=state['profile'],
            role='main',
            seed=d['seed'],
            limit=3,
            lang=lang,
        )
        fallback_s1 = rec_main[0]['name'] if rec_main else t('炭火小町・信義', 'Sumibi Komachi · Xinyi')
        stop1_name = (d.get('custom_stop1') or '').strip() or fallback_s1
        stops_payload = [{'role': 'main', 'name': stop1_name}]
        if int(d['stop_count']) >= 2:
            rec_after = recommend_meetup_venues(
                people_limit=d['limit'],
                budget=d['budget'],
                max_km=d.get('max_km', 3.0),
                origin_lat=float(loc['lat']),
                origin_lng=float(loc['lng']),
                profile=state['profile'],
                role='after',
                seed=d['seed'],
                limit=3,
                lang=lang,
            )
            fallback_s2 = rec_after[0]['name'] if rec_after else t('小島酒場・信義', 'Island Bar · Xinyi')
            stop2_name = (d.get('custom_stop2') or '').strip() or fallback_s2
            stops_payload.append({'role': 'after', 'name': stop2_name})
        short_s1 = stop1_name.split('・')[0].split('·')[0].strip()
        auto_title = (
            t(f"{d['limit']} 人｜{short_s1}＋續攤局", f"{d['limit']}-Person {short_s1} + After")
            if len(stops_payload) >= 2
            else t(f"{d['limit']} 人｜{short_s1}飯局", f"{d['limit']}-Person {short_s1} Table")
        )
        title = (d.get('custom_title') or '').strip() or auto_title
        is_anon = bool(d.get('anonymous'))
        foods = list(state['profile'].get('foods') or d.get('foods') or ['不限'])[:2]
        purposes = list(d.get('purposes') or ['朋友聚餐'])
        state['events'].insert(0, {
            'id': f'local-{len(state["events"])}',
            'title': title,
            'place': stop1_name,
            'time': (d.get('time') or '').strip() or '時間待確認',
            'people': 1,
            'limit': int(d['limit']),
            'host': state['profile']['name'],
            'host_id': 'me',
            'participants': [],
            'anonymous': is_anon,
            'stops': stops_payload,
            'foods': foods,
            'budget': d.get('budget') or '$300–600',
            'purposes': purposes,
            'note': (d.get('note') or '').strip(),
        })
        state['notifications'].insert(0, ('🍽️', '你發起了新飯局', f'{title}・{stop1_name}'))
        d['custom_title'] = ''
        d['custom_stop1'] = ''
        d['custom_stop2'] = ''
        d['note'] = ''
        state['event_host_open'] = False
        state['event_host_picker_slot'] = None
        notify(
            t(
                f"匿名飯局已發起（{d['limit']} 人・{len(stops_payload)} 站）",
                f"Anonymous meetup posted ({d['limit']} guests · {len(stops_payload)} stop{'s' if len(stops_payload) > 1 else ''})",
            )
            if is_anon
            else t(
                f"飯局已發起（{d['limit']} 人・{len(stops_payload)} 站・公開飯局）",
                f"Meetup posted ({d['limit']} guests · {len(stops_payload)} stop{'s' if len(stops_payload) > 1 else ''})",
            ),
            type='positive',
        )
        render_content()

    def set_solo_vibe(vibe_key):
        state['solo_vibe'] = vibe_key
        state['solo_exclude_ids'] = set()
        render_content()

    def set_solo_mode(mode_key):
        state['solo_mode'] = 'custom' if mode_key == 'custom' else 'ai'
        render_content()

    def regenerate_solo_route(clear_excluded=False):
        if clear_excluded:
            state['solo_exclude_ids'] = set()
        state['solo_removed_ids'] = set()
        state['solo_expanded_stops'] = set()
        state['solo_seed'] = int(state.get('solo_seed', 1)) + 1
        notify(t('✨ AI 已依你的習慣與真實評價重新編排路線', '✨ AI refreshed your solo route with verified picks'), type='positive')
        render_content()

    def swap_solo_stop(place_id):
        state['solo_exclude_ids'].add(place_id)
        state['solo_removed_ids'].discard(place_id)
        state['solo_expanded_stops'].discard(place_id)
        notify(t('已更換為另一家高真實好評的順路地點', 'Swapped for another top verified spot nearby'), type='info')
        render_content()

    def remove_solo_stop(place_id):
        state['solo_removed_ids'].add(place_id)
        state['solo_expanded_stops'].discard(place_id)
        notify(t('已從草稿移除此站點', 'Removed stop from your draft'), type='info')
        render_content()

    def restore_removed_solo_stops():
        state['solo_removed_ids'] = set()
        notify(t('已復原草稿中的所有站點', 'Restored all removed stops'), type='positive')
        render_content()

    def set_solo_detail_view(view_mode):
        state['solo_detail_view'] = 'detailed' if view_mode == 'detailed' else 'compact'
        state['solo_expanded_stops'] = set()
        render_content()

    def toggle_solo_stop_expand(place_id):
        if place_id in state['solo_expanded_stops']:
            state['solo_expanded_stops'].remove(place_id)
        else:
            state['solo_expanded_stops'].add(place_id)
        render_content()

    def solo_stop_short_type(stop, lang):
        if stop.get('feature_badge'):
            return stop['feature_badge']
        kind = stop['place'].get('kind', 'restaurant')
        kind_labels = {
            'cafe': ('☕ 咖啡館', '☕ Cafe'),
            'drink': ('🍵 飲品甜點', '🍵 Drinks & Sweets'),
            'bar': ('🍸 酒吧', '🍸 Cocktail Bar'),
            'restaurant': ('🍜 美食餐廳', '🍜 Local Eats'),
        }
        zh_l, en_l = kind_labels.get(kind, ('🍽️ 美食', '🍽️ Food'))
        return en_l if lang == 'en' else zh_l

    def toggle_solo_feature(feat_key):
        feats = list(state.get('solo_features') or [])
        if feat_key in feats:
            feats.remove(feat_key)
        else:
            feats.append(feat_key)
        state['solo_features'] = feats
        render_content()

    def toggle_solo_priority(prio_key):
        cur = list(state.get('solo_priorities') or [])
        if prio_key in cur:
            if len(cur) > 1:
                cur.remove(prio_key)
        else:
            cur.append(prio_key)
        state['solo_priorities'] = cur or ['balanced']
        render_content()

    def set_solo_time_window(win_key):
        if not win_key or win_key == 'flexible':
            state['solo_start_time'] = 'flexible'
            state['solo_end_time'] = ''
        elif '-' in win_key:
            s_t, e_t = win_key.split('-', 1)
            state['solo_start_time'] = s_t
            state['solo_end_time'] = e_t
        render_content()

    def apply_xinzhuang_demo_plan():
        state['solo_origin_id'] = 'xinzhuang'
        state['solo_start_time'] = '14:00'
        state['solo_end_time'] = '22:00'
        state['solo_budget'] = '650_1100'
        state['solo_features'] = ['park', 'mall', 'nightmarket']
        state['solo_exclude_ids'] = set()
        state['solo_prompt'] = ''
        state['solo_seed'] = int(state.get('solo_seed', 1)) + 1
        notify(t('✨ 已為你排好新莊 14:00–22:00 一人獨旅（含美食＋公園＋商場＋夜市）', '✨ Planned your Xinzhuang 2–10 PM solo day!'), type='positive')
        render_content()

    def run_solo_ai_input(raw_text):
        txt = (raw_text or '').strip()
        state['solo_prompt'] = txt
        parsed = parse_free_time_prompt(txt)
        if parsed.get('origin_id'):
            state['solo_origin_id'] = parsed['origin_id']
        if parsed.get('start_time'):
            state['solo_start_time'] = parsed['start_time']
        if parsed.get('end_time'):
            state['solo_end_time'] = parsed['end_time']
        regenerate_solo_route(clear_excluded=True)

    def open_solo_buddy_meetup(vibe_title):
        open_host_meetup_page({
            'limit': 2,
            'stop_count': 1,
            'purposes': ['純吃飯'],
            'custom_title': t(f"一人獨旅微約：{vibe_title}", f"Quiet 1-on-1: {vibe_title}"),
        })

    def open_solo_moment_composer(vibe_title, first_place_name):
        post_place.set_value(first_place_name)
        post_tag.set_value(t('一人獨旅', 'SoloFoodEscape'))
        open_post_composer(collab=False)

    def apply_event_search_and_close():
        record_event_search(state.get('event_search', ''))
        state['event_search_open'] = False
        render_content()

    def select_recent_event_search(term):
        state['event_search'] = term
        top_events_search.set_value(term)
        record_event_search(term)
        state['event_search_open'] = False
        render_content()

    def clear_event_recent_searches():
        state['event_recent_searches'] = []
        render_content()

    def reset_event_filters():
        state['event_filters'] = {'foods': [], 'budget': '不限', 'purposes': []}
        state['event_search'] = ''
        top_events_search.set_value('')
        render_content()

    def on_event_search_change(value):
        state['event_search'] = (value or '').strip()
        if state['view'] == 'events' and refresh_events_ref['fn'] is not None:
            refresh_events_ref['fn']()

    def sync_discover_layout():
        in_post_subpage = bool(state.get('active_thread_post') or state.get('active_photo_post'))
        in_discover = state['view'] == 'discover' and not in_post_subpage
        mode = state['find_mode']
        show_full_map = in_discover and mode == 'map'
        show_hub_map = in_discover and mode == 'hub'
        map_panel.set_visibility(show_full_map or show_hub_map)
        content.set_visibility(not show_full_map)
        if show_full_map:
            body_layout.classes(replace='bite-body map-focus')
        elif show_hub_map:
            body_layout.classes(replace='bite-body map-hub')
        else:
            body_layout.classes(replace='bite-body map-hidden')
        if show_full_map or show_hub_map:
            body_layout.client.run_javascript('requestAnimationFrame(() => window.foodMap.resize()); setTimeout(() => window.foodMap.resize(), 140);')

    def record_recent_food(place):
        if not place or not place.get('name'):
            return
        entry = dict(place)
        state['recent_food'] = [entry] + [
            item for item in state['recent_food']
            if item.get('id') != entry.get('id') and item.get('name') != entry.get('name')
        ][:9]

    def clear_recent_food():
        state['recent_food'] = []
        notify(t('已清空最近查詢紀錄', 'Cleared recently viewed spots'), type='info')
        render_content()

    def open_place_detail(place):
        record_recent_food(place)
        lang = cur_lang()
        loc = state['user_loc']
        pid = place.get('id') or place.get('name') or 'spot'
        dist_m = place.get('distance_m')
        if dist_m is None and place.get('lat') is not None and place.get('lng') is not None:
            dist_m = haversine_meters(loc['lat'], loc['lng'], float(place['lat']), float(place['lng']))
        dist_text = format_distance_i18n(dist_m, lang) if dist_m is not None else ''
        is_saved = place['id'] in state['saved_places']

        # 店家預設營業資訊（店家可在「營業資訊」分頁內自行編輯儲存）
        merchant_store = state.setdefault('merchant_info', {})
        if pid not in merchant_store:
            slug = re.sub(r'[^a-zA-Z0-9]+', '', str(pid)).lower() or 'bitespot'
            kind = place.get('kind', 'restaurant')
            default_hours = (
                '週一至週日 18:00–01:00（週一公休）' if kind == 'bar'
                else '週一至週日 10:00–20:00' if kind == 'cafe'
                else '週一至週日 11:30–21:30（週二公休）'
            )
            merchant_store[pid] = {
                'hours': default_hours,
                'rules': '每人低消一份主餐或飲品・尖峰用餐限時 90 分鐘・無服務費・禁帶外食',
                'bio': f"歡迎來到{place.get('name', '本店')}！堅持每日新鮮現做，無論是一個人慢慢吃或找朋友聚餐都很適合。",
                'ig': f'@{slug}.tw',
                'line': f'@{slug}_line',
                'phone': '02-2368-1234',
                'fb': f"{place.get('name', '本店')} 官方粉專",
            }
        minfo = merchant_store[pid]
        pm_state = {'tab': 'photos', 'editing': False}
        tab_btns: dict = {}
        tab_box = None

        def _collect_public_photos():
            p_name = place.get('name', '')
            items = []  # (url, full_url, author_name, author_handle, post_id)
            for post in state['posts']:
                if post['id'] in state['hidden_posts']:
                    continue
                post_place = post.get('place', '')
                if p_name and (p_name in post_place or post_place in p_name):
                    a_name = post.get('user') or '公開用戶'
                    a_handle = post.get('handle') or f"@{post.get('id', 'foodie')}"
                    for ph in post_photo_ids(post):
                        items.append((
                            f"https://images.unsplash.com/{ph}?auto=format&fit=crop&w=400&q=75",
                            f"https://images.unsplash.com/{ph}?auto=format&fit=max&w=1400&q=85",
                            a_name,
                            a_handle,
                            post['id'],
                        ))
            main_ph = place.get('photo_url') or place.get('thumb_url')
            if main_ph:
                items.append((main_ph, main_ph, t_place_name(place, lang), minfo.get('ig') or '@official', None))
            if len(items) < 6:
                for post in state['posts']:
                    if post['id'] in state['hidden_posts']:
                        continue
                    a_name = post.get('user') or '公開用戶'
                    a_handle = post.get('handle') or f"@{post.get('id', 'foodie')}"
                    for ph in post_photo_ids(post)[:2]:
                        thumb_u = f"https://images.unsplash.com/{ph}?auto=format&fit=crop&w=400&q=75"
                        full_u = f"https://images.unsplash.com/{ph}?auto=format&fit=max&w=1400&q=85"
                        if all(u != thumb_u for u, _, _, _, _ in items):
                            items.append((thumb_u, full_u, a_name, a_handle, post['id']))
                        if len(items) >= 6:
                            break
                    if len(items) >= 6:
                        break
            return items[:9]

        def _open_public_photo_lightbox(full_url, author_name, author_handle, src_post_id):
            hud_state = {'shown': True}
            hud_els = []

            def _toggle_hud():
                hud_state['shown'] = not hud_state['shown']
                for el in hud_els:
                    if hud_state['shown']:
                        el.classes(remove='is-hidden')
                    else:
                        el.classes(add='is-hidden')

            with ui.dialog().props('maximized') as lb_dlg:
                with ui.element('div').classes('bite-pm-lightbox').on('click', _toggle_hud):
                    ui.element('img').props(f'src="{full_url}" alt=""').style('width:100%;height:100%;object-fit:contain;display:block;pointer-events:none;user-select:none')

                    # 左上返回箭頭（點擊照片時跟著隱藏／顯示）
                    top_back = ui.button(
                        icon='arrow_back',
                        on_click=lb_dlg.close,
                    ).props('flat round dense').classes('bite-pm-lb-hud').style(
                        'position:absolute;left:14px;top:42px;z-index:6;background:rgba(0,0,0,.42);color:#fff'
                    ).on('click.stop', lambda: None).tooltip(t('返回', 'Back'))
                    hud_els.append(top_back)

                    # 下方浮動覆蓋資訊列：左下作者與 ID、右下前往貼文符號（點擊照片可一鍵隱藏／恢復）
                    bottom_hud = ui.element('div').classes('bite-pm-lb-bottom bite-pm-lb-hud').on('click.stop', lambda: None)
                    hud_els.append(bottom_hud)
                    with bottom_hud:
                        with ui.column().classes('gap-0').style('min-width:0'):
                            ui.label(author_name).style('font-size:14px;font-weight:700;color:#fff;text-shadow:0 1px 4px rgba(0,0,0,.5)')
                            ui.label(author_handle).style('font-size:12px;font-weight:600;color:rgba(255,255,255,.85);text-shadow:0 1px 4px rgba(0,0,0,.5)')
                        if src_post_id:
                            def _go_src_post(pid=src_post_id):
                                lb_dlg.close()
                                place_detail_dialog.close()
                                open_thread_detail(pid)

                            ui.button(
                                icon='open_in_new',
                                on_click=_go_src_post,
                            ).props('flat round dense').style(
                                'background:rgba(255,255,255,.22);color:#fff;backdrop-filter:blur(6px);flex:none'
                            ).tooltip(t('前往貼文', 'Go to Post'))
            lb_dlg.open()

        def _default_menu_items():
            kind = place.get('kind', 'restaurant')
            if kind == 'cafe':
                return [('單品手沖咖啡', '$160'), ('西西里檸檬氣泡咖啡', '$150'), ('焦糖布丁', '$110'), ('巴斯克乳酪蛋糕', '$140')]
            if kind == 'drink':
                return [('山霧烏龍鮮奶茶', '$65'), ('黑糖珍珠鮮奶', '$75'), ('四季春青茶', '$45'), ('季節水果冰茶', '$70')]
            if kind == 'bar':
                return [('季節水果特調', '$320'), ('柚子威士忌酸酒', '$340'), ('鹽酥唐揚雞', '$220'), ('明太子烤飯糰', '$160')]
            return [('招牌人氣主餐', '$180'), ('主廚特製拼盤', '$240'), ('季節時蔬小菜', '$75'), ('手作冷泡茶', '$60')]

        def _render_pm_tab():
            if tab_box is None:
                return
            for tk, tel in tab_btns.items():
                tel.classes(replace='bite-pm-tab is-active' if tk == pm_state['tab'] else 'bite-pm-tab')
            tab_box.clear()
            with tab_box:
                if pm_state['tab'] == 'photos':
                    pub_photos = _collect_public_photos()
                    with ui.element('div').classes('bite-pm-photo-grid'):
                        for p_thumb, p_full, p_name_a, p_handle_a, p_src_id in pub_photos:
                            with ui.element('div').classes('bite-pm-photo-tile').on(
                                'click',
                                lambda _, fu=p_full, an=p_name_a, ah=p_handle_a, spid=p_src_id: _open_public_photo_lightbox(fu, an, ah, spid),
                            ):
                                ui.html(f'<img src="{p_thumb}" alt="">', sanitize=False)

                elif pm_state['tab'] == 'menu':
                    for dish, pr in _default_menu_items():
                        with ui.row().classes('items-center justify-between w-full no-wrap').style('padding:7px 2px;border-bottom:1px solid #f0f4f1'):
                            ui.label(dish).style('font-size:13px;font-weight:600;color:#172e29')
                            ui.label(pr).style('font-size:13px;font-weight:700;color:#14513f')

                elif pm_state['tab'] == 'reviews':
                    with ui.row().classes('items-center gap-3 w-full q-mb-sm').style('background:#f6faf7;border-radius:12px;padding:10px 12px'):
                        ui.label(str(place.get('rating', '4.6'))).style('font-size:26px;font-weight:800;color:#14513f;line-height:1')
                        with ui.column().classes('gap-0'):
                            ui.label('★★★★★').style('font-size:13px;color:#14513f;letter-spacing:1px')
                            ui.label(t(f"共 {place.get('reviews', 320)} 則真實評論", f"{place.get('reviews', 320)} reviews")).style('font-size:11px;color:#75817c')
                    sample_revs = [
                        ('小安', '5.0', '口味很穩、出餐快，一個人來吃完全不會有壓力！'),
                        ('阿哲', '4.6', '尖峰時間稍微排隊 10 分鐘，但真的很值得再訪。'),
                    ]
                    for r_u, r_s, r_t in sample_revs:
                        with ui.column().classes('w-full gap-0').style('padding:7px 2px;border-bottom:1px solid #f0f4f1'):
                            with ui.row().classes('items-center justify-between w-full'):
                                ui.label(r_u).style('font-size:12px;font-weight:700;color:#172e29')
                                ui.label(f'★ {r_s}').style('font-size:11px;font-weight:700;color:#14513f')
                            ui.label(r_t).style('font-size:12px;color:#4a5d55;line-height:1.45;margin-top:2px')

                else:
                    # 營業資訊：營業時間、基本規章、店家自介、店家編輯功能、IG / LINE / 電話 / FB
                    if not pm_state['editing']:
                        with ui.row().classes('items-center justify-between w-full q-mb-xs'):
                            ui.label(t('店家資訊與規章', 'Hours & House Rules')).style('font-size:12px;font-weight:700;color:#75817c')
                            ui.button(
                                t('編輯店家資訊', 'Edit Store Info'),
                                icon='edit',
                                on_click=lambda: (pm_state.__setitem__('editing', True), _render_pm_tab()),
                            ).props('flat dense no-caps size=xs').style('color:#14513f;font-weight:700')
                        with ui.column().classes('w-full gap-2'):
                            with ui.row().classes('items-start gap-2 w-full no-wrap'):
                                ui.icon('schedule', size='16px').style('color:#14513f;margin-top:2px;flex:none')
                                with ui.column().classes('gap-0 col'):
                                    ui.label(t('營業時間', 'Hours')).style('font-size:11px;font-weight:700;color:#75817c')
                                    ui.label(minfo['hours']).style('font-size:12.5px;color:#172e29;line-height:1.45')
                            with ui.row().classes('items-start gap-2 w-full no-wrap'):
                                ui.icon('rule', size='16px').style('color:#14513f;margin-top:2px;flex:none')
                                with ui.column().classes('gap-0 col'):
                                    ui.label(t('基本規章', 'House Rules')).style('font-size:11px;font-weight:700;color:#75817c')
                                    ui.label(minfo['rules']).style('font-size:12.5px;color:#172e29;line-height:1.45')
                            with ui.row().classes('items-start gap-2 w-full no-wrap'):
                                ui.icon('storefront', size='16px').style('color:#14513f;margin-top:2px;flex:none')
                                with ui.column().classes('gap-0 col'):
                                    ui.label(t('店家自介', 'About')).style('font-size:11px;font-weight:700;color:#75817c')
                                    ui.label(minfo['bio']).style('font-size:12.5px;color:#2b3e36;line-height:1.5')

                        ui.separator().classes('q-my-xs')
                        with ui.row().classes('flex-wrap gap-2 w-full'):
                            if minfo.get('ig'):
                                ig_handle = minfo['ig'].lstrip('@')
                                ui.html(f'<a href="https://instagram.com/{ig_handle}" target="_blank" rel="noopener noreferrer" class="bite-social-chip">📷 {minfo["ig"]}</a>', sanitize=False)
                            if minfo.get('line'):
                                ui.html(f'<a href="https://line.me/R/ti/p/{minfo["line"]}" target="_blank" rel="noopener noreferrer" class="bite-social-chip">💬 LINE {minfo["line"]}</a>', sanitize=False)
                            if minfo.get('phone'):
                                ui.html(f'<a href="tel:{minfo["phone"]}" class="bite-social-chip">📞 {minfo["phone"]}</a>', sanitize=False)
                            if minfo.get('fb'):
                                ui.html(f'<a href="https://facebook.com" target="_blank" rel="noopener noreferrer" class="bite-social-chip">📘 {minfo["fb"]}</a>', sanitize=False)
                    else:
                        # 店家編輯表單
                        ui.label(t('編輯店家資訊', 'Edit Store Info')).style('font-size:13px;font-weight:700;color:#14513f;margin-bottom:4px')
                        h_in = ui.input(label=t('營業時間', 'Hours'), value=minfo['hours']).props('outlined dense').classes('w-full')
                        r_in = ui.textarea(label=t('基本規章', 'House Rules'), value=minfo['rules']).props('outlined dense autogrow').classes('w-full')
                        b_in = ui.textarea(label=t('店家自介', 'About'), value=minfo['bio']).props('outlined dense autogrow').classes('w-full')
                        with ui.element('div').style('display:grid;grid-template-columns:1fr 1fr;gap:6px;width:100%'):
                            ig_in = ui.input(label='IG', value=minfo.get('ig', '')).props('outlined dense')
                            ln_in = ui.input(label='LINE', value=minfo.get('line', '')).props('outlined dense')
                            ph_in = ui.input(label=t('電話', 'Phone'), value=minfo.get('phone', '')).props('outlined dense')
                            fb_in = ui.input(label='FB', value=minfo.get('fb', '')).props('outlined dense')

                        def _save_merchant():
                            minfo['hours'] = (h_in.value or '').strip() or minfo['hours']
                            minfo['rules'] = (r_in.value or '').strip()
                            minfo['bio'] = (b_in.value or '').strip()
                            minfo['ig'] = (ig_in.value or '').strip()
                            minfo['line'] = (ln_in.value or '').strip()
                            minfo['phone'] = (ph_in.value or '').strip()
                            minfo['fb'] = (fb_in.value or '').strip()
                            pm_state['editing'] = False
                            notify(t('已更新店家資訊', 'Store info updated'), type='positive')
                            _render_pm_tab()

                        with ui.row().classes('justify-end gap-2 w-full q-mt-xs'):
                            ui.button(t('取消', 'Cancel'), on_click=lambda: (pm_state.__setitem__('editing', False), _render_pm_tab())).props('flat dense no-caps size=sm')
                            ui.button(t('儲存', 'Save'), color=None, on_click=_save_merchant).props('unelevated dense no-caps size=sm').style('background:#14513f;color:#fff;border-radius:999px;padding:0 14px;font-weight:700')

        place_detail_body.clear()
        with place_detail_body:
            photo = place.get('photo_url') or place.get('thumb_url') or ''
            if photo:
                ui.image(photo).style('width:100%;height:150px;object-fit:cover;flex:none')
            with ui.column().classes('w-full gap-2').style('padding:12px 16px 14px'):
                ui.label(t_place_name(place, lang)).style('font-size:17px;font-weight:700;color:#172e29')
                meta_parts = [f"★ {place.get('rating', '4.6')}"]
                if place.get('reviews'):
                    meta_parts[0] += f" ({place['reviews']})"
                if place.get('price'):
                    meta_parts.append(place['price'])
                if dist_text:
                    meta_parts.append(f"{dist_text} away" if lang == 'en' else f"距離 {dist_text}")
                ui.label(' · '.join(meta_parts) if lang == 'en' else '・'.join(meta_parts)).style('font-size:12px;color:#57665f;font-weight:600')
                with ui.row().classes('w-full gap-2 q-mt-xs no-wrap'):
                    ui.button(
                        t('★ 已珍藏', '★ Saved') if is_saved else t('☆ 珍藏餐廳', '☆ Save Spot'),
                        on_click=lambda p=place: (toggle_saved_place(p['id'], extra_place=p), open_place_detail(p)),
                    ).props('outline dense no-caps').classes('col').style('border-radius:10px;color:#8a5600' if is_saved else 'border-radius:10px;color:#17372b')
                    ui.button(
                        t('在地圖查看', 'Show on Map'),
                        icon='map',
                        on_click=lambda p=place: (place_detail_dialog.close(), show_place(p)),
                    ).props('unelevated dense no-caps').classes('col').style('background:#14513f;color:#fff;border-radius:10px')
                with ui.row().classes('w-full justify-between items-center'):
                    if place.get('maps_url'):
                        ui.link(t('開啟 Google Maps ↗', 'Open in Google Maps ↗'), place['maps_url'], new_tab=True).style('font-size:12px;color:#14513f;font-weight:700;text-decoration:none')
                    else:
                        ui.space()
                    ui.button(t('關閉', 'Close'), on_click=place_detail_dialog.close).props('flat dense no-caps size=sm')

                # 參考 Google Maps 的四個分頁：照片｜菜單｜評分｜營業資訊
                with ui.element('div').classes('bite-pm-tabs'):
                    for tk, tlbl in (
                        ('photos', t('照片', 'Photos')),
                        ('menu', t('菜單', 'Menu')),
                        ('reviews', t('評分', 'Reviews')),
                        ('info', t('營業資訊', 'Info')),
                    ):
                        tel = ui.label(tlbl).classes('bite-pm-tab is-active' if tk == pm_state['tab'] else 'bite-pm-tab').on(
                            'click', lambda _, k=tk: (pm_state.__setitem__('tab', k), pm_state.__setitem__('editing', False), _render_pm_tab())
                        )
                        tab_btns[tk] = tel
                tab_box = ui.column().classes('w-full gap-1').style('padding-top:8px')
                _render_pm_tab()
        place_detail_dialog.open()

    async def set_user_location(loc_opt):
        state['user_loc'] = dict(loc_opt)
        loc_lbl = t_term(loc_opt['label'], cur_lang())
        hub_loc_btn.set_text(f"📍 {loc_lbl}")
        notify(t(f"已切換查詢位置：{loc_lbl}", f"Location set to {loc_lbl}"), type='positive')
        ui.run_javascript(f"window.foodMap.setCenter({loc_opt['lat']}, {loc_opt['lng']}, 14)")
        await load_places(lat=loc_opt['lat'], lng=loc_opt['lng'], radius=1200, quiet=True)
        render_content()

    def open_district(district_id):
        state['active_district'] = district_id
        state['district_kind_filter'] = 'all'
        state['view'] = 'discover'
        state['find_mode'] = 'district'
        sync_discover_layout()
        render_content()

    def open_district_on_map(district):
        state['places'] = [dict(p) for p in district['places']]
        refresh_map_display(push_to_js=True)
        state['view'] = 'discover'
        state['find_mode'] = 'map'
        sync_discover_layout()
        ui.run_javascript(f"window.foodMap.setCenter({district['lat']}, {district['lng']}, 15)")
        render_content()

    def set_rec_tag_filter(tag_name):
        state['rec_tag_filter'] = '' if state['rec_tag_filter'] == tag_name else tag_name
        render_content()

    def set_district_kind_filter(kind_key):
        state['district_kind_filter'] = kind_key
        render_content()

    async def locate_nearby(notify=False):
        try:
            loc = await ui.run_javascript('window.foodMap.locate(14)', timeout=10)
        except Exception:
            loc = {'lat': state['user_loc']['lat'], 'lng': state['user_loc']['lng']}
        lat = loc.get('lat', state['user_loc']['lat'])
        lng = loc.get('lng', state['user_loc']['lng'])
        if loc.get('source') == 'gps':
            area_zh = describe_gps_area(float(lat), float(lng), 'zh')
            area_shown = describe_gps_area(float(lat), float(lng), cur_lang())
            state['user_loc'] = {'id': 'gps', 'label': area_zh, 'lat': lat, 'lng': lng, 'source': 'gps'}
            state['solo_gps_ready'] = True
            hub_loc_btn.set_text(f"📍 {area_shown}")
        await load_places(lat=lat, lng=lng, radius=1200, quiet=not notify)
        if state['view'] == 'discover':
            render_content()

    async def select_category(cat_key):
        state['search_query'] = ''
        search_input.set_value('')
        await load_places(category=cat_key, query='', quiet=False)

    async def search_this_area():
        await load_places(quiet=False)

    async def search_from_bar(custom_query=None):
        q = (custom_query if custom_query is not None else search_input.value or '').strip()
        if not q:
            return
        search_input.set_value(q)
        top_discover_search.set_value(q)
        search_dialog.close()
        if state['view'] != 'discover':
            state['view'] = 'discover'
            state['find_mode'] = 'hub'
        await load_places(lat=state['user_loc']['lat'], lng=state['user_loc']['lng'], radius=2500, query=q, quiet=False)
        if state['places']:
            record_recent_food(state['places'][0])
        sync_discover_layout()
        render_content()

    async def apply_google_key():
        key = (gmap_key_input.value or '').strip()
        if key:
            set_runtime_key(key)
        gmap_dialog.close()
        await load_places(quiet=False)

    def select_nearby_place(place):
        nearby_menu.close()
        show_place(place)

    def show_place(place):
        record_recent_food(place)
        lang = cur_lang()
        if place.get('id') and all(p.get('id') != place['id'] for p in state['places']):
            state['places'] = [dict(place)] + state['places']
            refresh_map_display(push_to_js=True)
        state['view'] = 'discover'
        state['find_mode'] = 'map'
        sync_discover_layout()
        loc_place = localize_place(place, lang)
        notify(f"{loc_place['name']} · ★ {loc_place['rating']} · {loc_place['price']}",type='positive')
        ui.run_javascript('window.foodMap.focus('+json.dumps(loc_place,ensure_ascii=True)+')')
        render_content()

    def switch_view(view, profile_id=None, animate_dir=None):
        old_view = state['view']
        if old_view not in ('notifications', 'more', 'saved') and view != old_view:
            state['prev_view'] = old_view
        if animate_dir is None and old_view in tab_order and view in tab_order and old_view != view:
            animate_dir = 1 if tab_order.index(view) > tab_order.index(old_view) else -1
        state['active_thread_post'] = None
        state['active_photo_post'] = None
        state['event_search_open'] = False
        state['event_solo_open'] = False
        state['event_host_open'] = False
        if view == 'discover' and state['view'] == 'discover' and state['find_mode'] != 'hub':
            state['find_mode'] = 'hub'
        state['view'] = view
        state['profile_preview'] = profile_id if view == 'profile' and profile_id not in (None,'me') else None
        sync_discover_layout()
        render_content()
        if view in tab_order:
            ui.run_javascript(f'window.foodGestures && window.foodGestures.setTabIndex({tab_order.index(view)}, true)')
        else:
            ui.run_javascript('window.foodGestures && window.foodGestures.setTabIndex(-1, false)')
        if animate_dir:
            ui.run_javascript(f'window.foodGestures && window.foodGestures.animateEnter({int(animate_dir)})')

    def toggle_top_view(target_view):
        if state['view'] == target_view:
            back_to = state.get('prev_view') or 'discover'
            if back_to == target_view:
                back_to = 'discover'
            switch_view(back_to, animate_dir=-1)
        else:
            switch_view(target_view)

    def set_notif_filter(flt_key):
        state['notif_filter'] = flt_key
        render_content()

    def handle_follow_request(idx_in_all, accept=True):
        if 0 <= idx_in_all < len(state['notifications']):
            item = state['notifications'].pop(idx_in_all)
            who = item[1].split('要求')[0] if '要求' in item[1] else ''
            if accept:
                notify(t(f'已接受 {who} 的追蹤要求', f'Accepted follow request'), type='positive')
            else:
                notify(t(f'已忽略 {who} 的追蹤要求', f'Declined follow request'), type='info')
            render_content()

    def set_find_mode(mode):
        state['find_mode'] = mode
        sync_discover_layout()
        render_content()

    def set_thread_filter(filter_name):
        state['thread_filter'] = filter_name
        render_content()

    def set_post_layout(layout):
        state['post_layout'] = layout
        render_content()

    def set_event_filter(key, value):
        state['event_filters'][key] = value
        render_content()

    def now_hhmm():
        return datetime.now().strftime('%H:%M')

    def update_unread_badge():
        if messages_badge is None:
            return
        total_unread = sum(int(chat.get('unread', 0)) for chat in state['friend_chats'])
        messages_badge.set_text(str(total_unread) if total_unread < 100 else '99+')
        messages_badge.set_visibility(total_unread > 0)

    def resolve_place_by_id(place_id):
        if not place_id:
            return None
        return (
            state['saved_places'].get(place_id)
            or next((p for p in state['places'] if p['id'] == place_id), None)
            or next((p for p in PLACES if p['id'] == place_id), None)
        )

    def shareable_places():
        seen = set()
        items = []
        for p in [*state['saved_places'].values(), *state['places'], *PLACES]:
            if p['id'] not in seen:
                seen.add(p['id'])
                items.append(p)
        return items[:8]

    def render_add_friend_suggestions():
        add_friend_list.clear()
        lang = cur_lang()
        existing_pids = {c.get('profile_id') for c in state['friend_chats'] if c.get('profile_id')}
        existing_names = {c.get('name') for c in state['friend_chats']}
        suggestions = [
            (pid, prof) for pid, prof in HOST_PROFILES.items()
            if pid not in existing_pids and prof['name'] not in existing_names
        ]
        with add_friend_list:
            if not suggestions:
                ui.label(t(
                    '推薦飯友都已加入你的好友列表囉！也可以在上方直接輸入名稱新增。',
                    "You've already added all suggested foodies! Enter a name or handle above to add someone new.",
                )).style('font-size:12px;color:#75817c;padding:10px 2px')
                return
            for pid, prof in suggestions:
                pname = t_profile_name(pid, prof['name'], lang)
                parea = t_profile_field(pid, 'area', prof['area'], lang)
                pbio = t_profile_field(pid, 'bio', prof['bio'], lang)
                with ui.row().classes('bite-chat-row items-center w-full no-wrap').style('cursor:default'):
                    ui.label(prof['avatar']).classes('bite-avatar')
                    with ui.column().classes('gap-0 col'):
                        ui.label(pname).style('font-weight:700;font-size:13px;color:#172e29')
                        ui.label(f"{parea} · {pbio[:32]}" if lang == 'en' else f"{parea}・{pbio[:24]}").style('font-size:11px;color:#75817c')
                    ui.button(t('加好友', 'Add'), on_click=lambda _, pid=pid: add_friend_profile(pid)).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:10px;padding:0 12px')

    def open_add_friend_dialog():
        add_friend_input.set_value('')
        render_add_friend_suggestions()
        add_friend_dialog.open()

    def add_friend_profile(profile_id):
        prof = HOST_PROFILES.get(profile_id)
        if not prof:
            return
        pname = t_profile_name(profile_id, prof['name'], cur_lang())
        if any(c.get('profile_id') == profile_id for c in state['friend_chats']):
            notify(t(f"「{prof['name']}」已經在你的好友列表中", f"{pname} is already in your friends list"), type='info')
            return
        state['friend_chats'].insert(0, {
            'id': f'f-{profile_id}',
            'profile_id': profile_id,
            'name': prof['name'],
            'avatar': prof['avatar'],
            'online': True,
            'unread': 0,
            'last_time': '剛剛',
            'last_ts': datetime.now().timestamp(),
            'last_message': '已成為好友，打聲招呼吧！',
            'messages': [],
        })
        state['notifications'].insert(0, ('🤝', f"你與「{prof['name']}」成為了好友", '現在'))
        notify(t(f"已將「{prof['name']}」加入好友列表", f"Added {pname} as a friend"), type='positive')
        render_add_friend_suggestions()
        render_content()

    def add_friend_by_name():
        raw = (add_friend_input.value or '').strip()
        if not raw:
            notify(t('請輸入飯友名稱或帳號', 'Enter a name or handle first'), type='warning')
            return
        clean = raw.lstrip('@').strip()
        for pid, prof in HOST_PROFILES.items():
            if clean.lower() in (prof['name'].lower(), pid.lower(), t_profile_name(pid, prof['name'], 'en').lower()):
                add_friend_input.set_value('')
                add_friend_profile(pid)
                return
        if any(c.get('name') == clean for c in state['friend_chats']):
            notify(t(f"「{clean}」已經在你的好友列表中", f"{clean} is already in your friends list"), type='info')
            return
        state['friend_chats'].insert(0, {
            'id': f'f-custom-{len(state["friend_chats"]) + 1}',
            'profile_id': None,
            'name': clean,
            'avatar': clean[:1] or '🍽️',
            'online': True,
            'unread': 0,
            'last_time': '剛剛',
            'last_ts': datetime.now().timestamp(),
            'last_message': '已成為好友，打聲招呼吧！',
            'messages': [],
        })
        state['notifications'].insert(0, ('🤝', f"你已新增好友「{clean}」", '現在'))
        add_friend_input.set_value('')
        notify(t(f"已將「{clean}」加入好友列表", f"Added {clean} as a friend"), type='positive')
        render_add_friend_suggestions()
        render_content()

    def set_chat_mode(mode):
        state['chat_mode'] = 'all' if state['chat_mode'] == mode else mode
        state['active_friend'] = None
        state['active_group'] = None
        state['active_stranger'] = None
        state['chat_reply_target'] = None
        render_content()

    def open_stranger_chat(stranger_id):
        state['chat_mode'] = 'strangers'
        state['active_friend'] = None
        state['active_group'] = None
        state['active_stranger'] = stranger_id
        state['chat_reply_target'] = None
        render_content()

    def close_stranger_chat():
        state['active_stranger'] = None
        state['chat_reply_target'] = None
        render_content()

    def accept_stranger(stranger_id):
        req = next((s for s in state['stranger_chats'] if s['id'] == stranger_id), None)
        if not req:
            return
        state['stranger_chats'] = [s for s in state['stranger_chats'] if s['id'] != stranger_id]
        new_friend = {
            'id': f"f-{req['id']}",
            'profile_id': None,
            'name': req['name'],
            'avatar': req['avatar'],
            'online': req.get('online', False),
            'unread': 0,
            'last_time': req.get('last_time', '剛剛'),
            'last_ts': datetime.now().timestamp(),
            'last_message': req.get('last_message', ''),
            'messages': list(req['messages']),
        }
        state['friend_chats'].insert(0, new_friend)
        state['chat_mode'] = 'friends'
        state['active_stranger'] = None
        state['active_friend'] = new_friend['id']
        notify(
            t(
                f"已接受「{req['name']}」的陌生訊息並移至好友列表",
                f"Accepted {t_person_name(req['name'], cur_lang())}'s request—moved to Friends",
            ),
            type='positive',
        )
        render_content()

    def dismiss_stranger(stranger_id):
        req = next((s for s in state['stranger_chats'] if s['id'] == stranger_id), None)
        state['stranger_chats'] = [s for s in state['stranger_chats'] if s['id'] != stranger_id]
        state['active_stranger'] = None
        if req:
            notify(
                t(
                    f"已刪除「{req['name']}」的陌生訊息",
                    f"Deleted message request from {t_person_name(req['name'], cur_lang())}",
                ),
                type='info',
            )
        render_content()

    def set_chat_search(value):
        state['chat_search'] = (value or '').strip()
        render_content()

    def open_friend_chat(friend_id):
        chat = next((c for c in state['friend_chats'] if c['id'] == friend_id), None)
        if not chat:
            return
        chat['unread'] = 0
        if state['chat_mode'] == 'strangers':
            state['chat_mode'] = 'all'
        state['active_friend'] = friend_id
        state['active_group'] = None
        state['active_stranger'] = None
        state['chat_reply_target'] = None
        update_unread_badge()
        render_content()

    def close_friend_chat():
        state['active_friend'] = None
        state['chat_reply_target'] = None
        render_content()

    def mark_all_friends_read():
        for chat in state['friend_chats']:
            chat['unread'] = 0
        update_unread_badge()
        notify(t('所有好友訊息已標記為已讀', 'All messages marked as read'))
        render_content()

    def start_dm_with_profile(profile_id):
        if not profile_id or profile_id == 'me':
            return
        host_profile_dialog.close()
        existing = next((c for c in state['friend_chats'] if c.get('profile_id') == profile_id), None)
        if not existing:
            profile = HOST_PROFILES.get(profile_id)
            if not profile:
                return
            existing = {
                'id': f'f-{profile_id}',
                'profile_id': profile_id,
                'name': profile['name'],
                'avatar': profile['avatar'],
                'online': True,
                'unread': 0,
                'last_time': '剛剛',
                'last_ts': datetime.now().timestamp(),
                'last_message': '開始新的吃飯對話吧！',
                'messages': [],
            }
            state['friend_chats'].insert(0, existing)
        state['view'] = 'messages'
        state['chat_mode'] = 'friends'
        state['active_friend'] = existing['id']
        state['active_group'] = None
        existing['unread'] = 0
        update_unread_badge()
        switch_view('messages')

    def send_friend_message(friend_id, text_or_input, place=None):
        if hasattr(text_or_input, 'value'):
            text = (text_or_input.value or '').strip()
            input_el = text_or_input
        else:
            text = (text_or_input or '').strip()
            input_el = None
        if not text and not place:
            return
        chat = next((c for c in state['friend_chats'] if c['id'] == friend_id), None)
        if not chat:
            return
        ts = now_hhmm()
        lang = cur_lang()
        pname = t_place_name(place, lang) if place else ''
        msg = {
            'sender': 'me',
            'avatar': state['profile']['name'][:1] or '林',
            'is_me': True,
            'text': text or t(f"分享了「{pname}」給你，一起去吃吧！", f'Shared "{pname}"—wanna check it out?'),
            'time': ts,
            'read': True,
        }
        if place:
            msg['place_id'] = place['id']
            msg['place_snapshot'] = dict(place)
        reply_target = state.get('chat_reply_target')
        if reply_target and reply_target.get('room_key') == f'friend:{friend_id}':
            msg['reply_to'] = {'sender': reply_target['sender'], 'text': reply_target['text']}
            state['chat_reply_target'] = None
        chat['messages'].append(msg)
        chat['last_message'] = (f"[Spot] {pname}" if lang == 'en' else f"[餐廳] {pname}") if place and not text else msg['text']
        chat['last_time'] = ts
        chat['last_ts'] = datetime.now().timestamp()
        state['friend_chats'] = [chat, *[c for c in state['friend_chats'] if c['id'] != friend_id]]
        if input_el is not None:
            input_el.set_value('')
        render_content()

    def close_group_chat():
        state['active_group'] = None
        state['chat_reply_target'] = None
        render_content()

    def open_group(group_id):
        if state['chat_mode'] == 'strangers':
            state['chat_mode'] = 'all'
        state['active_friend'] = None
        state['active_stranger'] = None
        state['active_group'] = group_id
        state['chat_reply_target'] = None
        render_content()

    def join_group(group_id):
        if group_id in state['joined_groups']:
            open_group(group_id)
            return
        group = next(group for group in state['groups'] if group['id'] == group_id)
        state['joined_groups'].add(group_id)
        group['members'] += 1
        state['notifications'].insert(0,('👥',f"你加入了「{group['name']}」",group['topic']))
        state['active_friend'] = None
        state['active_group'] = group_id
        state['chat_mode'] = 'groups'
        notify(t(f"已加入「{group['name']}」", f"Joined {t_chat_text(group['name'], cur_lang())}"))
        render_content()

    def leave_group(group_id):
        if group_id in state['joined_groups']:
            state['joined_groups'].remove(group_id)
            group = next((g for g in state['groups'] if g['id'] == group_id), None)
            if group:
                group['members'] = max(1, group['members'] - 1)
                notify(t(f"已退出「{group['name']}」", f"Left {t_chat_text(group['name'], cur_lang())}"), type='info')
        state['active_group'] = None
        render_content()

    def create_group():
        name = (new_group_name.value or '').strip()
        topic = (new_group_topic.value or '').strip() or t('一起探索好吃的店', 'Exploring tasty spots together')
        if not name:
            notify(t('請輸入群組名稱', 'Please enter a group name'), type='warning')
            return
        gid = f"g-local-{len(state['groups']) + 1}"
        ts = now_hhmm()
        me_name = t_profile_name('me', state['profile']['name'], cur_lang())
        group = {
            'id': gid,
            'name': name,
            'avatar': new_group_avatar.value or '🍜',
            'topic': topic,
            'members': 1,
            'last_time': ts,
            'last_ts': datetime.now().timestamp(),
            'last_message': t(f"{state['profile']['name']} 建立了群組", f"{me_name} created the group"),
            'messages': [
                {
                    'sender': state['profile']['name'],
                    'avatar': state['profile']['name'][:1] or '林',
                    'is_me': True,
                    'text': t(f"歡迎加入「{name}」！{topic}", f'Welcome to "{name}"! {topic}'),
                    'time': ts,
                    'read': True,
                }
            ],
        }
        state['groups'].insert(0, group)
        state['joined_groups'].add(gid)
        new_group_name.set_value('')
        new_group_topic.set_value('')
        group_dialog.close()
        notify(t(f"已建立群組「{name}」", f'Created group "{name}"'), type='positive')
        open_group(gid)

    def send_group_message(group_id, text_or_input, place=None):
        if hasattr(text_or_input, 'value'):
            text = (text_or_input.value or '').strip()
            input_el = text_or_input
        else:
            text = (text_or_input or '').strip()
            input_el = None
        if not text and not place:
            return
        group = next(group for group in state['groups'] if group['id'] == group_id)
        ts = now_hhmm()
        lang = cur_lang()
        pname = t_place_name(place, lang) if place else ''
        me_name = t_profile_name('me', state['profile']['name'], lang)
        msg = {
            'sender': state['profile']['name'],
            'avatar': state['profile']['name'][:1] or '林',
            'is_me': True,
            'text': text or t(f"推薦大家這間「{pname}」！", f'Recommending "{pname}" to everyone!'),
            'time': ts,
            'read': True,
        }
        if place:
            msg['place_id'] = place['id']
            msg['place_snapshot'] = dict(place)
        reply_target = state.get('chat_reply_target')
        if reply_target and reply_target.get('room_key') == f'group:{group_id}':
            msg['reply_to'] = {'sender': reply_target['sender'], 'text': reply_target['text']}
            state['chat_reply_target'] = None
        group['messages'].append(msg)
        group['last_message'] = f"{me_name}: {msg['text']}" if lang == 'en' else f"{state['profile']['name']}：{msg['text']}"
        group['last_time'] = ts
        group['last_ts'] = datetime.now().timestamp()
        state['groups'] = [group, *[g for g in state['groups'] if g['id'] != group_id]]
        if input_el is not None:
            input_el.set_value('')
        render_content()

    def show_host_profile(profile_id):
        lang = cur_lang()
        if profile_id == 'me':
            own = state['profile']
            profile = {
                'name': t_profile_name('me', own['name'], lang),
                'avatar': own['name'][:1],
                'age': t('24 歲', '24'),
                'area': t('台北', 'Taipei'),
                'bio': t_profile_field('me', 'bio', own['bio'], lang),
                'foods': own['foods'],
                'stats': [('貼文', str(len(posts_for_creator('me')))), ('飯友', '126'), ('飯局', str(sum(event.get('host_id') == 'me' for event in state['events'])))],
            }
        else:
            raw_p = HOST_PROFILES[profile_id]
            profile = {
                'name': t_profile_name(profile_id, raw_p['name'], lang),
                'avatar': raw_p['avatar'],
                'age': t_profile_field(profile_id, 'age', raw_p['age'], lang),
                'area': t_profile_field(profile_id, 'area', raw_p['area'], lang),
                'bio': t_profile_field(profile_id, 'bio', raw_p['bio'], lang),
                'foods': raw_p['foods'],
                'stats': raw_p['stats'],
            }
        host_profile_body.clear()
        with host_profile_body:
            with ui.row().classes('items-center gap-3 w-full'):
                ui.avatar(profile['avatar'],color='green-2',text_color='green-10').props('size=58px')
                with ui.column().classes('gap-0'):
                    ui.label(profile['name']).style('font-size:18px;font-weight:700')
                    ui.label(f"{profile['age']} · {profile['area']}" if lang == 'en' else f"{profile['age']}・{profile['area']}").style('font-size:12px;color:#75817c')
            ui.label(profile['bio']).style('font-size:13px;line-height:1.6;margin:8px 0')
            ui.label(t('喜歡的食物', 'Favorite Foods')).style('font-size:12px;font-weight:700')
            with ui.row().classes('flex-wrap gap-2'):
                for food in profile['foods']:
                    ui.label(t_term(food, lang)).classes('bite-tag')
            with ui.row().classes('w-full justify-between q-mt-sm'):
                for label, number in profile['stats']:
                    with ui.column().classes('items-center gap-0'):
                        ui.label(number).style('font-size:17px;font-weight:700')
                        ui.label(t_term(label, lang)).style('font-size:11px;color:#75817c')
            with ui.row().classes('w-full justify-end q-mt-sm gap-2'):
                ui.button(t('關閉', 'Close'),on_click=host_profile_dialog.close).props('flat no-caps')
                if profile_id != 'me':
                    ui.button(t('傳訊息', 'Message'),icon='forum',on_click=lambda: start_dm_with_profile(profile_id)).props('outline no-caps')
                ui.button(t('前往頁面', 'View Profile'),icon='person',on_click=lambda: visit_host_profile(profile_id)).props('unelevated no-caps')
        host_profile_dialog.open()

    def visit_host_profile(profile_id):
        host_profile_dialog.close()
        switch_view('profile',profile_id)

    def open_profile_editor():
        profile = state['profile']
        state['profile_draft'] = {
            'smoking': profile.get('smoking', ''),
            'drinking': profile.get('drinking', ''),
            'mbti': profile.get('mbti', ''),
            'zodiac': profile.get('zodiac', ''),
            'foods': list(profile['foods']),
            'styles': list(profile['styles']),
        }
        profile_name.set_value(profile['name'])
        profile_bio.set_value(profile['bio'])
        for group, options in preference_buttons.items():
            for option, choice in options.items():
                if group in single_choice_groups:
                    selected = state['profile_draft'][group] == option
                else:
                    selected = option in state['profile_draft'][group]
                choice.classes(replace='bite-pref-choice selected' if selected else 'bite-pref-choice')
        profile_dialog.open()

    def toggle_profile_preference(group, option):
        if group in single_choice_groups:
            current = state['profile_draft'][group]
            state['profile_draft'][group] = '' if current == option else option
            for opt, choice in preference_buttons[group].items():
                choice.classes(replace='bite-pref-choice selected' if state['profile_draft'][group] == opt else 'bite-pref-choice')
            return
        selected_options = state['profile_draft'][group]
        if option in selected_options:
            selected_options.remove(option)
        else:
            selected_options.append(option)
        choice = preference_buttons[group][option]
        choice.classes(replace='bite-pref-choice selected' if option in selected_options else 'bite-pref-choice')

    def save_profile():
        name = (profile_name.value or '').strip()
        if not name:
            notify(t('請輸入顯示名稱', 'Please enter a display name'),type='warning')
            return
        state['profile'] = {
            'name': name,
            'bio': (profile_bio.value or '').strip(),
            'smoking': state['profile_draft']['smoking'],
            'drinking': state['profile_draft']['drinking'],
            'mbti': state['profile_draft']['mbti'],
            'zodiac': state['profile_draft']['zodiac'],
            'foods': list(state['profile_draft']['foods']),
            'styles': list(state['profile_draft']['styles']),
        }
        profile_dialog.close()
        notify(t('個人主頁已更新', 'Profile updated'))
        refresh_map_display(push_to_js=True)
        render_content()

    def like_post(post_id):
        post = next(item for item in state['posts'] if item['id'] == post_id)
        if post_id in state['liked']:
            state['liked'].remove(post_id)
            post['likes'] -= 1
        else:
            state['liked'].add(post_id)
            post['likes'] += 1
        render_content()

    def repost_post(post_id):
        post = next(item for item in state['posts'] if item['id'] == post_id)
        if post_id in state['reposted']:
            state['reposted'].remove(post_id)
            post['reposts'] = max(0, post.get('reposts', 0) - 1)
            notify(t('已取消轉推', 'Removed repost'), type='info')
        else:
            state['reposted'].add(post_id)
            post['reposts'] = post.get('reposts', 0) + 1
            notify(t('已轉推此貼文', 'Reposted to your feed'), type='positive')
        render_content()

    def open_share_sheet(kind: str, item: dict):
        lang = cur_lang()
        if kind == 'event':
            item_title = t_event_field(item, 'title', lang)
        else:
            item_title = t_post_place(item, lang)
        sel_chat_ids: list[str] = []
        person_refs: dict = {}
        composer_box = None
        composer_to_lbl = None
        msg_inp = None

        with ui.dialog().props('position="bottom"') as share_dlg, ui.card().classes('bite-share-sheet'):
            ui.element('div').classes('bite-share-handle')
            with ui.row().classes('items-center justify-between w-full no-wrap q-mb-xs'):
                ui.button(icon='close', on_click=share_dlg.close).props('flat round dense size=sm').style('color:#52665e').tooltip(t('關閉', 'Close'))
                ui.label(t('分享給', 'Share to')).style('font-size:15px;font-weight:800;color:#172e29')
                ui.element('div').style('width:28px')

            recipients = list(state.get('friend_chats') or [])

            def _sync_share_selection():
                for cid, (wrap_el, chk_el) in person_refs.items():
                    is_on = cid in sel_chat_ids
                    wrap_el.classes(replace='bite-share-person is-sel' if is_on else 'bite-share-person')
                    chk_el.set_visibility(is_on)
                if composer_box is not None:
                    composer_box.set_visibility(bool(sel_chat_ids))
                if composer_to_lbl is not None and sel_chat_ids:
                    names = [c['name'] for c in recipients if c['id'] in sel_chat_ids]
                    composer_to_lbl.set_text(
                        t(f"傳送給：{'、'.join(names)}", f"Send to: {', '.join(names)}")
                    )

            def _toggle_recipient(cid):
                if cid in sel_chat_ids:
                    sel_chat_ids.remove(cid)
                else:
                    sel_chat_ids.append(cid)
                _sync_share_selection()

            with ui.element('div').classes('bite-share-grid'):
                for chat in recipients:
                    cid = chat['id']
                    c_name = t_chat_name(chat, lang) if 't_chat_name' in globals() else chat.get('name', '飯友')
                    c_av = chat.get('avatar') or (c_name[:1] if c_name else '👤')
                    p_wrap = ui.element('div').classes('bite-share-person').on('click', lambda _, k=cid: _toggle_recipient(k))
                    with p_wrap:
                        with ui.element('div').classes('bite-share-ava-wrap'):
                            ui.label(c_av)
                            chk = ui.label('✓').classes('bite-share-check')
                            chk.set_visibility(False)
                        ui.label(c_name).classes('bite-share-name')
                    person_refs[cid] = (p_wrap, chk)

            def _send_to_selected():
                if not sel_chat_ids:
                    return
                note_txt = (msg_inp.value or '').strip() if msg_inp is not None else ''
                now_lbl = datetime.now().strftime('%H:%M')
                sent_names = []
                for chat in state['friend_chats']:
                    if chat['id'] in sel_chat_ids:
                        msg_obj = {
                            'from': 'me',
                            'text': note_txt,
                            'time': now_lbl,
                        }
                        if kind == 'event':
                            msg_obj['shared_event_id'] = item['id']
                            preview_lbl = f"🍽️ 分享飯局「{item_title}」" + (f"：{note_txt}" if note_txt else '')
                        else:
                            msg_obj['shared_post_id'] = item['id']
                            preview_lbl = f"📌 分享貼文「{item_title}」" + (f"：{note_txt}" if note_txt else '')
                        chat.setdefault('messages', []).append(msg_obj)
                        chat['last_message'] = preview_lbl
                        chat['last_time'] = '剛剛'
                        chat['last_ts'] = datetime.now().timestamp()
                        sent_names.append(chat.get('name', ''))
                if kind == 'post':
                    item['shares'] = item.get('shares', 0) + 1
                share_dlg.close()
                notify(
                    t(f"已分享給 {'、'.join(sent_names)}", f"Shared with {', '.join(sent_names)}"),
                    type='positive',
                )
                render_content()

            composer_box = ui.column().classes('w-full gap-2 q-my-xs').style('background:#f6f9f7;border:1px solid #e3ece7;border-radius:14px;padding:10px')
            composer_box.set_visibility(False)
            with composer_box:
                composer_to_lbl = ui.label('').style('font-size:11.5px;font-weight:700;color:#14513f')
                with ui.row().classes('items-center gap-2 w-full no-wrap'):
                    msg_inp = ui.input(
                        placeholder=t('順便說點什麼…（例：這局超讚，一起去？）', 'Add a message…'),
                    ).props('outlined dense rounded').classes('col')
                    msg_inp.on('keydown.enter', _send_to_selected)
                    ui.button(
                        t('傳送', 'Send'),
                        color=None,
                        on_click=_send_to_selected,
                    ).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:999px;padding:0 14px;height:36px;font-weight:700;flex:none')

            ui.separator().classes('q-my-xs')

            def _do_external_share(label_zh, label_en):
                if kind == 'post':
                    item['shares'] = item.get('shares', 0) + 1
                share_dlg.close()
                notify(t(f"已{label_zh}：「{item_title}」", f"{label_en}: {item_title}"), type='positive')
                render_content()

            def _toggle_save_from_share():
                share_dlg.close()
                if kind == 'event':
                    toggle_event_star(item)
                else:
                    notify(t(f"已儲存「{item_title}」貼文到珍藏", f'Saved "{item_title}" post'), type='positive')

            social_actions = (
                ('bookmark_border', None, '#eef4f0', '#14513f', t('加入規劃', 'Plan') if kind == 'event' else t('儲存', 'Save'), _toggle_save_from_share),
                ('add_circle_outline', None, '#e7f3ec', '#14513f', t('發限動', 'Story'), lambda: _do_external_share('加入限時動態', 'Added to Story')),
                (None, 'IG', 'linear-gradient(135deg,#f58529,#dd2a7b,#8134af)', '#ffffff', t('IG 限動', 'IG Story'), lambda: _do_external_share('連結至 IG 限動', 'Shared to IG Story')),
                (None, 'f', '#1877f2', '#ffffff', t('FB 貼文', 'Facebook'), lambda: _do_external_share('分享至 Facebook 貼文', 'Shared to Facebook')),
                (None, 'LINE', '#06c755', '#ffffff', 'LINE', lambda: _do_external_share('分享至 LINE', 'Shared to LINE')),
                (None, '@', '#111111', '#ffffff', t('Threads', 'Threads'), lambda: _do_external_share('分享至 Threads 私訊', 'Shared via Threads DM')),
                ('link', None, '#f1f4f2', '#3d534a', t('複製連結', 'Copy Link'), lambda: _do_external_share('複製連結', 'Copied link')),
            )
            with ui.element('div').classes('bite-share-social-row'):
                for m_ico, txt_ico, bg, fg, lbl, handler in social_actions:
                    with ui.element('div').classes('bite-share-social').on('click', lambda _, fn=handler: fn()):
                        with ui.element('div').classes('bite-share-social-ico').style(f'background:{bg};color:{fg}'):
                            if m_ico:
                                ui.icon(m_ico, size='22px')
                            else:
                                fs = '12px' if len(txt_ico) >= 3 else '18px'
                                ui.label(txt_ico).style(f'font-size:{fs};font-weight:800;letter-spacing:-.3px')
                        ui.label(lbl).classes('bite-share-social-lbl')

        share_dlg.open()

    def share_post(post_id):
        post = next((item for item in state['posts'] if item['id'] == post_id), None)
        if post:
            open_share_sheet('post', post)

    def share_event(event):
        if event:
            open_share_sheet('event', event)

    def mark_not_interested(post_id):
        state['hidden_posts'].add(post_id)
        notify(t('已標記為不感興趣，將隱藏此貼文', "Got it—we'll hide this post"), type='info')
        render_content()

    def is_own_post(post):
        creators = post.get('creators') or []
        return bool(creators) and creators[0] == 'me'

    def open_edit_post_dialog(post_id):
        post = next((item for item in state['posts'] if item['id'] == post_id), None)
        if not post or not is_own_post(post):
            return
        lang = cur_lang()
        state['active_edit_post'] = post_id
        edit_post_text.set_value(t_post_text(post, lang))
        edit_post_place.set_value(t_post_place(post, lang))
        edit_post_tag.set_value(t_term(post.get('tag', ''), lang))
        other_creators = [cid for cid in post.get('creators', []) if cid != 'me' and cid in HOST_PROFILES]
        edit_post_coauthors.set_value(other_creators)
        edit_post_dialog.open()

    def save_edited_post():
        pid = state['active_edit_post']
        post = next((item for item in state['posts'] if item['id'] == pid), None)
        if not post or not is_own_post(post):
            edit_post_dialog.close()
            return
        text = (edit_post_text.value or '').strip()
        if not text:
            notify(t('貼文內容不能為空', "Caption can't be empty"), type='warning')
            return
        coauthors = [cid for cid in (edit_post_coauthors.value or []) if cid in HOST_PROFILES]
        post['text'] = text
        post['place'] = (edit_post_place.value or '').strip() or post.get('place', '台北')
        post['tag'] = (edit_post_tag.value or '').strip() or post.get('tag', '我的日常')
        post['creators'] = ['me', *dict.fromkeys(coauthors)]
        post['edited'] = True
        edit_post_dialog.close()
        notify(t('貼文已更新', 'Post updated'), type='positive')
        render_content()

    def open_delete_post_dialog(post_id):
        post = next((item for item in state['posts'] if item['id'] == post_id), None)
        if not post or not is_own_post(post):
            return
        state['active_delete_post'] = post_id
        p_place = t_post_place(post, cur_lang())
        delete_target_label.set_text(
            t(
                f"確定要刪除「{p_place}」這篇貼文嗎？刪除後將無法復原。",
                f'Delete your post about "{p_place}"? This cannot be undone.',
            )
        )
        delete_post_dialog.open()

    def confirm_delete_post():
        pid = state['active_delete_post']
        post = next((item for item in state['posts'] if item['id'] == pid), None)
        if post and is_own_post(post):
            state['posts'] = [item for item in state['posts'] if item['id'] != pid]
            state['liked'].discard(pid)
            state['reposted'].discard(pid)
            state['hidden_posts'].discard(pid)
            notify(t('貼文已刪除', 'Post deleted'), type='info')
        state['active_delete_post'] = None
        delete_post_dialog.close()
        render_content()

    def open_report_dialog(post_id):
        post = next((item for item in state['posts'] if item['id'] == post_id), None)
        if not post:
            return
        lang = cur_lang()
        state['active_report_post'] = post_id
        report_target_label.set_text(
            t(
                f"貼文：{post['place']}｜{post['text'][:28]}…",
                f"Post: {t_post_place(post, lang)} · {t_post_text(post, lang)[:36]}…",
            )
        )
        report_dialog.open()

    def submit_report():
        pid = state['active_report_post']
        if pid:
            state['reported_posts'].add(pid)
            state['hidden_posts'].add(pid)
            reason_txt = t_term(report_reason.value, cur_lang())
            notify(
                t(
                    f'已收到你的檢舉（{reason_txt}），並隱藏該貼文',
                    f'Thanks for reporting ({reason_txt}). Post hidden.',
                ),
                type='warning',
            )
        report_dialog.close()
        render_content()

    def open_comments(post_id):
        post = next((item for item in state['posts'] if item['id'] == post_id), None)
        if not post:
            return
        lang = cur_lang()
        state['active_comment_post'] = post_id
        comment_dialog_body.clear()
        with comment_dialog_body:
            ui.label(t(f"留言（{post['comments']}）", f"Comments ({post['comments']})")).classes('text-h6')
            ui.label(f"{t_post_place(post, lang)} · {t_post_text(post, lang)}").style('font-size:12px;color:#57665f;line-height:1.5')
            ui.separator()
            clist = post.get('comment_list') or []
            if not clist:
                ui.label(t('還沒有人留言，搶先留言吧！', 'No comments yet—be the first to chime in!')).style('font-size:12px;color:#75817c;padding:8px 0')
            else:
                for c_idx, c in enumerate(clist):
                    with ui.row().classes('items-start gap-2 w-full'):
                        ui.label(t_person_name(c['user'], lang)).style('font-size:12px;font-weight:700;color:#172e29;flex:none')
                        ui.label(t_post_comment(post, c_idx, c['text'], lang)).style('font-size:12px;color:#45544d')
            with ui.row().classes('items-center gap-2 w-full q-mt-sm no-wrap'):
                c_input = ui.input(placeholder=t('寫下你的留言…', 'Add a comment…')).props('rounded outlined dense').classes('col')

                def send_comment():
                    txt = (c_input.value or '').strip()
                    if not txt:
                        return
                    post.setdefault('comment_list', []).append({'user': state['profile']['name'], 'text': txt})
                    post['comments'] = post.get('comments', 0) + 1
                    c_input.set_value('')
                    render_content()
                    open_comments(post_id)

                c_input.on('keydown.enter', send_comment)
                ui.button(t('送出', 'Post'), on_click=send_comment).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:10px')
            with ui.row().classes('justify-end w-full'):
                ui.button(t('關閉', 'Close'), on_click=comment_dialog.close).props('flat no-caps')
        comment_dialog.open()

    def creator_info(creator_id):
        lang = cur_lang()
        if creator_id == 'me':
            own = state['profile']
            return {'id': 'me', 'name': t_profile_name('me', own['name'], lang), 'avatar': own['name'][:1] or '林'}
        prof = HOST_PROFILES.get(creator_id)
        if prof:
            return {'id': creator_id, 'name': t_profile_name(creator_id, prof['name'], lang), 'avatar': prof['avatar']}
        return {'id': creator_id, 'name': str(creator_id), 'avatar': '🍽️'}

    def posts_for_creator(creator_id):
        return [post for post in state['posts'] if post['id'] not in state['hidden_posts'] and creator_id in post.get('creators', [])]

    def render_post_photo_preview():
        post_photo_preview.clear()
        theme_key = post_photo_theme.value or 'friends_food'
        style_key = post_collage_style.value or 'split3'
        photos = photo_theme_presets.get(theme_key, photo_theme_presets['friends_food'])[1]
        count = 1 if style_key == 'single' else 4 if style_key == 'grid4' else 3
        with post_photo_preview:
            for pid in photos[:count]:
                ui.image(f"https://images.unsplash.com/{pid}?auto=format&fit=crop&w=160&q=75").style('width:54px;height:54px;border-radius:10px;object-fit:cover;flex:none')

    post_photo_theme.on_value_change(lambda _: render_post_photo_preview())
    post_collage_style.on_value_change(lambda _: render_post_photo_preview())
    render_post_photo_preview()

    def open_post_composer(collab=False):
        post_dialog_title.set_text(
            t('建立聯合打卡', 'New Co-authored Check-in') if collab else t('建立串文', 'New Post')
        )
        post_add_collab_switch.set_value(bool(collab))
        if not collab:
            post_coauthors.set_value([])
        render_post_photo_preview()
        post_dialog.open()

    def publish_post():
        text = (post_text.value or '').strip()
        if not text:
            notify(t('先寫下一點今天的吃飯日常吧', 'Write a quick note about your meal first!'),type='warning')
            return
        lang = cur_lang()
        coauthors = [pid for pid in (post_coauthors.value or []) if pid in HOST_PROFILES] if post_add_collab_switch.value else []
        creators = ['me', *dict.fromkeys(coauthors)]
        tag = (post_tag.value or '').strip() or ('聯合打卡' if coauthors else '我的日常')
        c_style = post_collage_style.value or 'split3'
        theme_key = post_photo_theme.value or 'friends_food'
        base_photos = photo_theme_presets.get(theme_key, photo_theme_presets['friends_food'])[1]
        count = 1 if c_style == 'single' else 4 if c_style == 'grid4' else 3
        chosen_images = list(base_photos[:count])
        place_label = (post_place.value or '').strip() or t('巷口小店', 'Local Spot')
        matched_lat = float(state['user_loc']['lat'])
        matched_lng = float(state['user_loc']['lng'])
        for cand in [*state['places'], *(p for d in FOOD_DISTRICTS for p in d['places'])]:
            if cand.get('name') and (cand['name'] in place_label or place_label in cand['name']):
                if cand.get('lat') and cand.get('lng'):
                    matched_lat = float(cand['lat'])
                    matched_lng = float(cand['lng'])
                    break
        state['posts'].insert(0,{
            'id': f'local-{len(state["posts"])}',
            'creators': creators,
            'user': state['profile']['name'],
            'lat': matched_lat,
            'lng': matched_lng,
            'handle': '@today.bite',
            'avatar': state['profile']['name'][:1] or '林',
            'place': (post_place.value or '').strip() or t('台北', 'Taipei'),
            'text': text,
            'image': chosen_images[0],
            'images': list(chosen_images),
            'collage_style': c_style,
            'likes': 0,
            'comments': 0,
            'reposts': 0,
            'shares': 0,
            'comment_list': [],
            'time': '剛剛',
            'tag': tag,
            'from_friend': True,
            'edited': True,
        })
        if coauthors:
            names = (', ' if lang == 'en' else '、').join(t_profile_name(pid, HOST_PROFILES[pid]['name'], lang) for pid in coauthors)
            state['notifications'].insert(0, ('🤝', f'你與 {names} 發布了聯合打卡', (post_place.value or '台北').strip()))
            notify(
                t(
                    f'已發布聯合打卡，同步顯示在你的與 {names} 的日常',
                    f'Co-authored check-in posted! Shared on yours & {names}\'s profile',
                ),
                type='positive',
            )
        else:
            state['notifications'].insert(0, ('✨', '你的打卡貼文已發布', '現在'))
            notify(t('貼文已發布到串文與你的日常', 'Posted to Feed & your Moments!'), type='positive')
        post_text.set_value('')
        post_coauthors.set_value([])
        post_add_collab_switch.set_value(False)
        post_tag.set_value(t('我的日常', 'DailyBites'))
        post_dialog.close()
        target_view = state['view'] if state['view'] in ('threads', 'profile') else 'threads'
        switch_view(target_view)

    def make_plan():
        lang = cur_lang()
        plan_results.clear()
        with plan_results:
            origin_txt = t_term(plan_origin.value or '目前位置', lang)
            area_txt = t_term(plan_area.value or '目的地', lang)
            need_txt = plan_need.value or t('依照附近熱門店家安排', 'Curated from top spots nearby')
            ui.label(t(f"路線草案｜{origin_txt} → {area_txt}", f"Draft Route · {origin_txt} → {area_txt}")).style('font-weight:700;padding:4px 0')
            ui.label(t(f"需求：{need_txt}", f"Vibe: {need_txt}")).style('font-size:12px;color:#75817c;line-height:1.6')
            sample_places = state['places'][:2] if len(state['places']) >= 2 else PLACES[:2]
            for index,place in enumerate(sample_places,start=1):
                with ui.row().classes('items-center w-full').style('padding:10px;border:1px solid #e6ebe6;border-radius:12px'):
                    ui.label(f'{index:02}').style('font-family:DM Serif Display;font-size:20px;color:#1d6b52')
                    with ui.column().classes('gap-0 col'):
                        ui.label(t_place_name(place, lang)).style('font-weight:700')
                        ui.label(f"★ {place['rating']} · {t_place_category(place, lang)} · {place['price']}" if lang == 'en' else f"★ {place['rating']}・{place['category']}・{place['price']}").style('font-size:11px;color:#75817c')
                    ui.button(icon='near_me',on_click=lambda place=place: show_place(place)).props('flat round dense').tooltip(t('地圖查看', 'Show on Map'))
            ui.label(t(
                '這是依示範資料產生的行程草案，尚未串接即時交通、營業時間或生成式推薦。',
                'Sample draft route based on demo spots—live transit & opening hours are not connected yet.',
            )).style('font-size:11px;color:#75817c')

    PLAN_PAPER_SVG = (
        '<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" style="display:block">'
        '<path d="M12 4H18a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-6" fill="#ffffff"/>'
        '<path d="M3.5 9.2l4.8-4.8 2.4 2.4-4.8 4.8L3 12.2z" fill="#ffffff"/>'
        '<path d="M9 13h6M9 16.5h4.5"/>'
        '</svg>'
    )

    def toggle_event_star(event):
        eid = event['id']
        if eid in state['starred_events']:
            state['starred_events'].discard(eid)
            notify(t('已移出規劃', 'Removed from plan'))
        else:
            state['starred_events'].add(eid)
            notify(t('已加入規劃！', 'Added to plan!'), type='positive')
        render_content()

    def toggle_starred_filter():
        state['event_show_starred'] = not state.get('event_show_starred')
        render_content()

    def dm_event_host(event):
        host_id = event.get('host_id')
        if event.get('anonymous'):
            notify(t('這是匿名飯局，報名後可在群組內與局主聯繫', 'Anonymous meetup: join to chat with the host in the group.'))
            return
        if not host_id or host_id == 'me' or host_id not in HOST_PROFILES:
            notify(t('無法私訊這位發起人', "Can't message this host"), type='warning')
            return
        start_dm_with_profile(host_id)

    def open_event_report(event):
        reasons = [
            t('內容不實／詐騙', 'Fake / scam'),
            t('騷擾或不當內容', 'Harassment / inappropriate'),
            t('廣告推銷', 'Spam / advertising'),
            t('其他', 'Other'),
        ]
        with ui.dialog() as dlg, ui.card().style('min-width:300px;border-radius:16px'):
            ui.label(t(f"檢舉「{event.get('title', '')}」", f"Report \"{event.get('title', '')}\"")).classes('text-h6')
            ui.label(t('請選擇檢舉原因：', 'Select a reason:')).style('font-size:12px;color:#75817c')
            reason_radio = ui.radio(reasons, value=reasons[0])

            def _submit():
                state['reported_events'].add(event['id'])
                state['starred_events'].discard(event['id'])
                notify(t(f'已收到你的檢舉（{reason_radio.value}），並隱藏這場飯局', f'Thanks for reporting ({reason_radio.value}). Meetup hidden.'), type='warning')
                dlg.close()
                render_content()

            with ui.row().classes('justify-end w-full q-mt-sm'):
                ui.button(t('取消', 'Cancel'), on_click=dlg.close).props('flat no-caps')
                ui.button(t('送出檢舉', 'Submit Report'), on_click=_submit).props('unelevated no-caps color=negative')
        dlg.open()

    def join_event(event):
        if event.get('host_id') == 'me':
            notify(t('你是這桌的局主喔！', "You're hosting this meetup!"))
            return
        participants = event.setdefault('participants', [])
        if event['id'] in state['joined']:
            state['joined'].discard(event['id'])
            if 'me' in participants:
                participants.remove('me')
            event['people'] = max(1, 1 + len(participants))
            notify(t('已取消報名這場飯局', 'Canceled your spot for this meetup'))
            render_content()
            return
        current_count = 1 + len(participants)
        if current_count >= event['limit']:
            notify(t('這桌已經滿團囉！', 'This table is already full!'), type='warning')
            return
        state['joined'].add(event['id'])
        if 'me' not in participants:
            participants.append('me')
        event['people'] = min(1 + len(participants), event['limit'])
        state['notifications'].insert(0, ('🥢', f"你加入了「{event['title']}」", event['time']))
        if event.get('anonymous'):
            notify(t('已匿名報名！你的真實身分會保持隱藏', "You're in anonymously! Your identity stays hidden."), type='positive')
        else:
            notify(t('報名成功！你已加入這桌的成員名單', "You're in! Your profile now appears in the guest list."), type='positive')
        render_content()

    POST_LAYOUTS = [
        ('waterfall', '瀑布流', 'Masonry Grid', 'dashboard'),
        ('standard', '標準寬幅', 'Wide Feed', 'view_agenda'),
    ]

    def render_layout_dropdown():
        current_key = state['post_layout'] if state['post_layout'] in ('waterfall', 'standard') else 'waterfall'
        with ui.element('div').classes('bite-layout-switch'):
            for key, zh_lbl, en_lbl, icon_name in POST_LAYOUTS:
                cls = 'active' if key == current_key else ''
                ui.button(icon=icon_name, on_click=lambda key=key: set_post_layout(key)).props('flat round dense').classes(cls).tooltip(t(zh_lbl, en_lbl))

    def render_post_more_menu(post):
        post_id = post['id']
        own_post = is_own_post(post)
        with ui.menu().props('anchor="bottom right" self="top right" :offset="[0, 4]"').classes('bite-layout-menu'):
            if own_post:
                with ui.menu_item(on_click=lambda pid=post_id: open_edit_post_dialog(pid)).style('border-radius:10px'):
                    with ui.row().classes('items-center gap-2 no-wrap'):
                        ui.icon('edit', size='17px').style('color:#14513f')
                        ui.label(t('編輯貼文', 'Edit Post')).style('font-size:13px;font-weight:600;color:#172e29')
                with ui.menu_item(on_click=lambda pid=post_id: open_delete_post_dialog(pid)).style('border-radius:10px'):
                    with ui.row().classes('items-center gap-2 no-wrap'):
                        ui.icon('delete_outline', size='17px').style('color:#c0392b')
                        ui.label(t('刪除貼文', 'Delete Post')).style('font-size:13px;font-weight:700;color:#c0392b')
            else:
                with ui.menu_item(on_click=lambda pid=post_id: mark_not_interested(pid)).style('border-radius:10px'):
                    with ui.row().classes('items-center gap-2 no-wrap'):
                        ui.icon('visibility_off', size='17px').style('color:#57665f')
                        ui.label(t('不感興趣', 'Not Interested')).style('font-size:13px;font-weight:600;color:#172e29')
                with ui.menu_item(on_click=lambda pid=post_id: open_report_dialog(pid)).style('border-radius:10px'):
                    with ui.row().classes('items-center gap-2 no-wrap'):
                        ui.icon('flag', size='17px').style('color:#c0392b')
                        ui.label(t('檢舉', 'Report')).style('font-size:13px;font-weight:700;color:#c0392b')

    PAPER_PLANE_SVG = (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round" style="width:14px;height:14px;display:block">'
        '<path d="M21 3L10 14"/>'
        '<path d="M21 3L14.5 21L10 14L3 9.5L21 3Z"/>'
        '</svg>'
    )

    def post_photo_ids(post):
        imgs = [pid for pid in (post.get('images') or []) if pid]
        if imgs:
            return imgs
        return [post['image']] if post.get('image') else ['photo-1547592180-85f173990554']

    def open_post_photo_page(post_id, start_idx=0, from_thread=False):
        state['active_photo_post'] = {'post_id': post_id, 'idx': int(start_idx), 'from_thread': bool(from_thread)}
        render_content()

    def close_post_photo_page():
        info = state.get('active_photo_post') or {}
        state['active_photo_post'] = None
        if not info.get('from_thread'):
            state['active_thread_post'] = None
        render_content()

    def open_thread_detail(post_id):
        state['active_photo_post'] = None
        state['active_thread_post'] = post_id
        render_content()

    def close_thread_detail():
        state['active_thread_post'] = None
        state['active_photo_post'] = None
        state['event_search_open'] = False
        state['event_solo_open'] = False
        state['event_host_open'] = False
        render_content()

    def open_post_gallery(post_id, start_idx=0):
        open_post_photo_page(post_id, start_idx, from_thread=bool(state.get('active_thread_post')))

    def render_post_action_bar(post, in_detail=False):
        liked = post['id'] in state['liked']
        reposted = post['id'] in state['reposted']
        with ui.element('div').classes('bite-post-actions-row'):
            ui.button(
                f"{post['likes']}",
                icon='favorite' if liked else 'favorite_border',
                on_click=lambda post_id=post['id']: like_post(post_id),
            ).props('flat dense size=xs').classes('is-liked' if liked else '').tooltip(t('愛心', 'Like'))
            ui.button(
                f"{post['comments']}",
                icon='chat_bubble_outline',
                on_click=lambda post_id=post['id']: (None if in_detail else open_thread_detail(post_id)),
            ).props('flat dense size=xs').tooltip(t('留言', 'Reply'))
            ui.button(
                f"{post.get('reposts', 0)}",
                icon='repeat',
                on_click=lambda post_id=post['id']: repost_post(post_id),
            ).props('flat dense size=xs').classes('is-reposted' if reposted else '').tooltip(t('轉推', 'Repost'))
            with ui.button(on_click=lambda post_id=post['id']: share_post(post_id)).props('flat dense size=xs').tooltip(t('分享', 'Share')):
                ui.html(PAPER_PLANE_SVG, sanitize=False, tag='span')
                ui.label(f"{post.get('shares', 0)}").style('font-size:11px;font-weight:600;margin-left:2px')

    def render_post_collage(post, is_wide=False):
        photos = post_photo_ids(post)
        style = post.get('collage_style') or ('grid4' if len(photos) >= 4 else 'split3' if len(photos) == 3 else 'single')
        w = 720 if is_wide else 480
        wide_cls = ' is-wide' if is_wide else ''
        if len(photos) >= 4 and style == 'grid4':
            with ui.element('div').classes(f'bite-collage is-grid4{wide_cls}'):
                for i, pid in enumerate(photos[:4]):
                    with ui.element('div').classes('bite-collage-tile').on('click', lambda _, post_id=post['id'], idx=i: open_post_gallery(post_id, idx)):
                        ui.image(f"https://images.unsplash.com/{pid}?auto=format&fit=crop&w=420&q=80")
        elif len(photos) >= 3:
            with ui.element('div').classes(f'bite-collage is-split3{wide_cls}'):
                for i, pid in enumerate(photos[:3]):
                    with ui.element('div').classes('bite-collage-tile').on('click', lambda _, post_id=post['id'], idx=i: open_post_gallery(post_id, idx)):
                        ui.image(f"https://images.unsplash.com/{pid}?auto=format&fit=crop&w={w if i == 0 else 400}&q=80")
        else:
            with ui.element('div').classes(f'bite-collage{wide_cls}').on('click', lambda _, pid=post['id']: open_post_gallery(pid, 0)):
                ui.image(f"https://images.unsplash.com/{photos[0]}?auto=format&fit=crop&w={w}&q=80").style('width:100%;height:100%;object-fit:cover')

    def post_distance_text(post, lang):
        loc = state.get('user_loc') or DEMO_LOCATIONS[0]
        p_lat = post.get('lat')
        p_lng = post.get('lng')
        if p_lat is None or p_lng is None:
            pname = (post.get('place') or '').strip()
            for cand in [*state['places'], *(p for d in FOOD_DISTRICTS for p in d['places'])]:
                cname = (cand.get('name') or '').strip()
                if pname and cname and (pname in cname or cname in pname):
                    if cand.get('lat') and cand.get('lng'):
                        p_lat, p_lng = float(cand['lat']), float(cand['lng'])
                        break
        if p_lat is None or p_lng is None:
            p_lat = float(loc['lat']) + 0.0022
            p_lng = float(loc['lng']) + 0.0018
        dist_m = haversine_meters(float(loc['lat']), float(loc['lng']), float(p_lat), float(p_lng))
        return format_distance_i18n(dist_m, lang)

    def render_post_media_overlays(post, creators):
        lang = cur_lang()
        ui.element('div').classes('bite-media-scrim')
        dist_lbl = post_distance_text(post, lang)
        user_id_lbl = post.get('handle') or ' × '.join(c['name'] for c in creators)
        place_lbl = t_post_place(post, lang)
        with ui.element('div').classes('bite-media-tl'):
            with ui.element('div').classes('bite-float-avatars'):
                if len(creators) > 3:
                    first = creators[0]
                    ui.label(first['avatar']).classes('bite-float-avatar').on(
                        'click',
                        lambda _, cid=first['id']: switch_view('profile', None if cid == 'me' else cid) if cid else None,
                    ).tooltip(first['name'])
                    all_names = (', ' if lang == 'en' else '、').join(c['name'] for c in creators)
                    ui.label(f"+{len(creators) - 1}").classes('bite-float-more').on(
                        'click',
                        lambda _, names=all_names: notify(t(f'共同打卡：{names}', f'Co-authored by {names}'), type='info'),
                    ).tooltip(all_names)
                else:
                    for c in creators:
                        ui.label(c['avatar']).classes('bite-float-avatar').on(
                            'click',
                            lambda _, cid=c['id']: switch_view('profile', None if cid == 'me' else cid) if cid else None,
                        ).tooltip(c['name'])
            with ui.element('div').classes('bite-media-rotator').on('click', lambda _, pid=post['id']: open_thread_detail(pid)):
                ui.label(user_id_lbl).classes('bite-rot-item bite-rot-id')
                ui.label(place_lbl).classes('bite-rot-item bite-rot-place')
        with ui.element('div').classes('bite-media-tr'):
            with ui.button(icon='more_horiz').props('flat round dense').classes('bite-wf-more'):
                render_post_more_menu(post)
        ui.label(dist_lbl).classes('bite-media-br')

    def render_waterfall_card(post, index=0):
        lang = cur_lang()
        creators = [creator_info(cid) for cid in post.get('creators', [])]
        if not creators:
            creators = [{'id': None, 'name': t_person_name(post.get('user', '飯友'), lang), 'avatar': post.get('avatar', '🍽️')}]
        heights = (235, 290, 215, 275, 250, 225)
        card_h = int(post.get('card_h') or heights[index % len(heights)])
        with ui.element('article').classes('bite-wf-card'):
            with ui.element('div').classes('bite-wf-media').style(f'height:{card_h}px'):
                render_post_collage(post, is_wide=False)
                render_post_media_overlays(post, creators)
            with ui.element('div').classes('bite-wf-body').style('padding:4px 8px 6px'):
                render_post_action_bar(post)

    def render_post(post):
        lang = cur_lang()
        creators = [creator_info(cid) for cid in post.get('creators', [])]
        if not creators:
            creators = [{'id': None, 'name': t_person_name(post.get('user', '飯友'), lang), 'avatar': post.get('avatar', '🍽️')}]
        with ui.element('article').classes('bite-card w-full'):
            with ui.element('div').classes('bite-post-media'):
                render_post_collage(post, is_wide=True)
                render_post_media_overlays(post, creators)
            with ui.div().classes('bite-post-copy').style('padding:4px 12px 6px') if False else ui.element('div').classes('bite-post-copy').style('padding:4px 12px 6px'):
                render_post_action_bar(post)

    def resolve_event_member(pid: str, fallback_name: str, cur_lang_code: str) -> tuple[str, str]:
        if pid == 'me':
            own_name = state['profile']['name']
            return own_name[:1], t_profile_name('me', own_name, cur_lang_code)
        prof = HOST_PROFILES.get(pid)
        if prof:
            return prof['avatar'], t_profile_name(pid, prof['name'], cur_lang_code)
        clean = fallback_name or '飯友'
        return clean[:1], t_profile_name(pid, clean, cur_lang_code)

    def render_single_event_card(event):
        lang = cur_lang()
        ev_foods = event.get('foods') or ([event['food']] if event.get('food') else ['不限'])
        ev_purposes = event.get('purposes') or ([event['purpose']] if event.get('purpose') else ['找飯友'])
        host_id = event.get('host_id', 'me')
        participants = list(event.get('participants') or [])
        is_anon = bool(event.get('anonymous'))
        total_people = 1 + len(participants)
        event['people'] = total_people
        limit_num = int(event.get('limit', 4))
        remaining = max(0, limit_num - total_people)
        is_joined = event['id'] in state['joined']
        host_avatar, host_display = resolve_event_member(host_id, event.get('host', ''), lang)
        is_starred = event['id'] in state['starred_events']
        with ui.element('article').classes('bite-event w-full'):
            with ui.row().classes('items-start justify-between w-full gap-2 no-wrap'):
                with ui.column().classes('gap-1 col').style('min-width:0'):
                    with ui.row().classes('items-center gap-2 flex-wrap'):
                        ui.label(t_event_field(event, 'title', lang)).style('font-size:16px;font-weight:700;color:#172e29')
                        if is_anon:
                            ui.label(t('匿名飯局', 'Anonymous')).classes('bite-vis-badge is-anon')
                        else:
                            ui.label(t('公開飯局', 'Public')).classes('bite-vis-badge is-public')
                    ui.label(f"📍 {t_event_field(event, 'place', lang)}").style('font-size:12px;color:#586b61')
                    ui.label(
                        f"🕒 {t_term(event['time'], lang)}  👥 {total_people}/{limit_num} going"
                        if lang == 'en'
                        else f"🕒 {event['time']}　👥 {total_people}/{limit_num} 人"
                    ).style('font-size:12px;color:#75817c')
                    ev_stops = event.get('stops') or []
                    if len(ev_stops) >= 2:
                        with ui.element('div').classes('bite-event-route'):
                            ui.label(t('① 主餐', '① Main')).style('font-weight:700;color:#14513f')
                            ui.label(ev_stops[0]['name'])
                            ui.label('→').style('color:#8a9b94;font-weight:700')
                            ui.label(t('② 續攤', '② After')).style('font-weight:700;color:#14513f')
                            ui.label(ev_stops[1]['name'])
                    elif len(ev_stops) == 1:
                        ui.label(t('🍽️ 單站主局（1 個行程）', '🍽️ Single-Stop Meetup (1 spot)')).style('font-size:11px;color:#527063;font-weight:600')
                # 右上角：紙飛機分享 ＋ 加入規劃（白紙＋左上鉛筆 icon）＋ ⋮ 更多（檢舉／私訊發起人）
                with ui.row().classes('items-center gap-0 no-wrap').style('flex:none;margin:-6px -8px 0 0'):
                    ui.button(
                        icon='send',
                        on_click=lambda event=event: share_event(event),
                    ).props('flat round dense size=sm').style('color:#5c6d66').tooltip(t('分享飯局', 'Share Meetup'))
                    with ui.element('div').classes(
                        'bite-card-plan-btn is-added' if is_starred else 'bite-card-plan-btn'
                    ).on('click', lambda _, event=event: toggle_event_star(event)).tooltip(
                        t('移出規劃', 'Remove from plan') if is_starred else t('加入規劃', 'Add to plan')
                    ):
                        ui.html(PLAN_PAPER_SVG, sanitize=False)
                    with ui.button(icon='more_vert').props('flat round dense').style('color:#5c6d66'):
                        with ui.menu().props('anchor="bottom right" self="top right"'):
                            if host_id != 'me':
                                ui.menu_item(t('私訊發起人', 'Message Host'), on_click=lambda event=event: dm_event_host(event))
                            ui.menu_item(t('檢舉這場飯局', 'Report Meetup'), on_click=lambda event=event: open_event_report(event)).style('color:#c0392b')
            # 標籤集中成一行：目的｜類型｜預算
            sep = '・'
            budget_txt = t_term(event.get('budget', '未設定'), lang)
            tag_parts = [
                sep.join(t_term(p, lang) for p in ev_purposes),
                sep.join(t_term(f, lang) for f in ev_foods),
                f"{budget_txt} / person" if lang == 'en' else f"每人 {budget_txt}",
            ]
            ui.label('　｜　'.join(p for p in tag_parts if p)).style(
                'font-size:11.5px;color:#4a5d55;background:#f3f7f4;border-radius:8px;padding:5px 9px;margin-top:8px;width:100%;line-height:1.5'
            )
            if event.get('note'):
                ui.label(
                    t(f"備註：{event['note']}", f"Note: {event['note']}")
                ).style('font-size:12px;color:#4a5d55;background:#f6f9f7;border-radius:8px;padding:6px 9px;margin-top:8px;line-height:1.45;width:100%')

            members = []
            if is_anon:
                members.append(('anon', '🎭', t('匿名局主', 'Anon Host'), t('局主', 'Host'), 'is-anon'))
                for idx_p, pid in enumerate(participants, start=1):
                    if pid == 'me':
                        members.append(('anon', '🎭', t('你（匿名中）', 'You (Anon)'), t('你', 'You'), 'is-me'))
                    else:
                        members.append(('anon', '👤', t(f'匿名飯友 #{idx_p}', f'Anon Guest #{idx_p}'), '', 'is-anon'))
            else:
                members.append((host_id, host_avatar, host_display, t('局主', 'Host'), 'is-me' if host_id == 'me' else 'is-host'))
                for pid in participants:
                    if pid == host_id:
                        continue
                    p_avatar, p_display = resolve_event_member(pid, '', lang)
                    members.append((pid, p_avatar, p_display, t('你', 'You') if pid == 'me' else '', 'is-me' if pid == 'me' else ''))

            def _on_member_click(pid):
                if pid == 'anon':
                    notify(t('此為匿名飯局，發起人設定隱藏成員真實身分', 'Anonymous meetup: host chose to hide guest identities.'))
                else:
                    show_host_profile(pid)

            shown = members if len(members) <= 3 else members[:2]
            extra = len(members) - len(shown)
            seat_txt = (
                t(f'還缺 {remaining} 位', f'{remaining} left') if remaining > 0 else t('已額滿', 'Full')
            )

            with ui.row().classes('items-center justify-between w-full q-mt-sm no-wrap gap-2'):
                with ui.row().classes('items-center gap-2 no-wrap').style('min-width:0'):
                    with ui.element('div').classes('bite-ava-stack'):
                        for _k, m_av, _n, _r, m_css in shown:
                            ui.label(m_av).classes(f'bite-ava {m_css}')
                        if extra > 0:
                            ui.label(f'+{extra}').classes('bite-ava is-more')
                        with ui.menu().props('anchor="top left" self="bottom left" :offset="[0, 6]"'):
                            ui.label(
                                t(f'已報名成員（{len(members)}/{limit_num}）', f'Who’s Going ({len(members)}/{limit_num})')
                            ).style('font-size:11px;font-weight:700;color:#75817c;padding:8px 12px 4px')
                            for m_key, m_av, m_name, m_role, m_css in members:
                                with ui.element('div').classes('bite-member-row').on('click', lambda _, k=m_key: _on_member_click(k)):
                                    ui.label(m_av).classes(f'bite-ava {m_css}')
                                    ui.label(m_name).style('font-size:13px;font-weight:600;color:#1c2d27')
                                    if m_role:
                                        ui.label(m_role).classes('bite-role-pill' + (' is-me' if m_css == 'is-me' else ' is-anon' if m_css == 'is-anon' else ''))
                    ui.label(
                        t(f'{len(members)}/{limit_num} 人・{seat_txt}', f'{len(members)}/{limit_num} · {seat_txt}')
                    ).style('font-size:11.5px;color:#75817c;white-space:nowrap')
                if host_id == 'me':
                    ui.button(t('你是局主', 'Hosting'), on_click=lambda event=event: join_event(event)).props('flat dense no-caps').style('background:#eef4f0;color:#14513f;border-radius:10px;padding:0 12px;font-weight:700;flex:none')
                elif is_joined:
                    ui.button(t('已報名・取消', 'Joined · Leave'), on_click=lambda event=event: join_event(event)).props('outline dense no-caps').style('border-radius:10px;padding:0 12px;color:#14513f;font-weight:700;flex:none')
                elif remaining == 0:
                    ui.button(t('已額滿', 'Full')).props('unelevated dense no-caps disable').style('border-radius:10px;padding:0 12px;flex:none')
                else:
                    ui.button(
                        t('匿名報名', 'Join Anon') if is_anon else t('我也想去', 'Count Me In'),
                        on_click=lambda event=event: join_event(event),
                    ).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:10px;padding:0 14px;font-weight:700;flex:none')

    def render_posts_collection(posts):
        if state['post_layout'] == 'standard':
            for post in posts:
                render_post(post)
        else:
            left_posts = [(i, p) for i, p in enumerate(posts) if i % 2 == 0]
            right_posts = [(i, p) for i, p in enumerate(posts) if i % 2 == 1]
            with ui.element('div').classes('bite-masonry'):
                with ui.element('div').classes('bite-masonry-col'):
                    for idx, post in left_posts:
                        render_waterfall_card(post, idx)
                with ui.element('div').classes('bite-masonry-col'):
                    for idx, post in right_posts:
                        render_waterfall_card(post, idx)

    def get_room_messages(room_key):
        if not room_key or ':' not in room_key:
            return []
        kind, rid = room_key.split(':', 1)
        if kind == 'friend':
            item = next((c for c in state['friend_chats'] if c['id'] == rid), None)
        elif kind == 'group':
            item = next((g for g in state['groups'] if g['id'] == rid), None)
        elif kind == 'stranger':
            item = next((s for s in state['stranger_chats'] if s['id'] == rid), None)
        else:
            item = None
        return item['messages'] if item else []

    def set_reply_to_message(room_key, msg_idx):
        msgs = get_room_messages(room_key)
        if msg_idx < 0 or msg_idx >= len(msgs):
            return
        msg = msgs[msg_idx]
        sender_raw = state['profile']['name'] if msg.get('is_me') else (msg.get('sender') or '')
        snippet = (msg.get('text') or '').strip()
        if not snippet and (msg.get('place_snapshot') or msg.get('place_id')):
            sp = msg.get('place_snapshot') or resolve_place_by_id(msg.get('place_id'))
            snippet = f"📍 {sp['name']}" if sp else '📍 Spot'
        state['chat_reply_target'] = {
            'room_key': room_key,
            'sender': sender_raw,
            'is_me': bool(msg.get('is_me')),
            'text': snippet,
        }
        render_content()

    def clear_reply_target():
        state['chat_reply_target'] = None
        render_content()

    ui.on('food_chat_reply', lambda e: set_reply_to_message((e.args or {}).get('room_key', ''), int((e.args or {}).get('msg_idx', -1))))

    def resolve_chat_ctx(ctx):
        if not ctx or ':' not in ctx:
            return None
        kind, cid = ctx.split(':', 1)
        lang = cur_lang()
        if kind == 'friend':
            item = next((c for c in state['friend_chats'] if c['id'] == cid), None)
            if not item:
                return None
            return {
                'ctx': ctx,
                'kind': 'friend',
                'id': cid,
                'item': item,
                'name': t_profile_name(item.get('profile_id'), item['name'], lang),
                'avatar': item['avatar'],
                'profile_id': item.get('profile_id'),
                'is_group': False,
            }
        if kind == 'group':
            item = next((g for g in state['groups'] if g['id'] == cid), None)
            if not item:
                return None
            return {
                'ctx': ctx,
                'kind': 'group',
                'id': cid,
                'item': item,
                'name': t_chat_text(item['name'], lang),
                'avatar': item['avatar'],
                'profile_id': None,
                'is_group': True,
            }
        if kind == 'stranger':
            item = next((s for s in state['stranger_chats'] if s['id'] == cid), None)
            if not item:
                return None
            return {
                'ctx': ctx,
                'kind': 'stranger',
                'id': cid,
                'item': item,
                'name': t_person_name(item['name'], lang),
                'avatar': item['avatar'],
                'profile_id': None,
                'is_group': False,
            }
        return None

    def toggle_mute_chat(ctx):
        info = resolve_chat_ctx(ctx)
        if not info:
            return
        if ctx in state['muted_chats']:
            state['muted_chats'].remove(ctx)
            notify(t(f"已取消靜音「{info['name']}」", f"Unmuted {info['name']}"), type='positive')
        else:
            state['muted_chats'].add(ctx)
            notify(t(f"已靜音「{info['name']}」的通知", f"Muted notifications for {info['name']}"), type='info')
        chat_context_dialog.close()
        render_content()

    def delete_chat_thread(ctx):
        info = resolve_chat_ctx(ctx)
        if not info:
            return
        kind, cid = info['kind'], info['id']
        if kind == 'friend':
            state['friend_chats'] = [c for c in state['friend_chats'] if c['id'] != cid]
            if state['active_friend'] == cid:
                state['active_friend'] = None
        elif kind == 'group':
            state['joined_groups'].discard(cid)
            if state['active_group'] == cid:
                state['active_group'] = None
        elif kind == 'stranger':
            state['stranger_chats'] = [s for s in state['stranger_chats'] if s['id'] != cid]
            if state['active_stranger'] == cid:
                state['active_stranger'] = None
        state['muted_chats'].discard(ctx)
        state['chat_reply_target'] = None
        chat_context_dialog.close()
        notify(t(f"已刪除與「{info['name']}」的對話", f"Deleted chat with {info['name']}"), type='info')
        update_unread_badge()
        render_content()

    def delete_single_chat_message(ctx, msg_idx):
        info = resolve_chat_ctx(ctx)
        if not info:
            return
        msgs = info['item'].get('messages') or []
        if 0 <= msg_idx < len(msgs):
            msgs.pop(msg_idx)
            info['item']['last_message'] = msgs[-1].get('text', '') if msgs else ''
            # 清除該聊天室的翻譯索引快取避免錯位
            for k in [k for k in state['chat_msg_translations'] if k[0] == ctx]:
                del state['chat_msg_translations'][k]
            notify(t('已刪除該則訊息', 'Message deleted'), type='info')
        chat_context_dialog.close()
        render_content()

    def block_chat_target(ctx):
        info = resolve_chat_ctx(ctx)
        if not info:
            return
        kind, cid = info['kind'], info['id']
        state['blocked_chats'].add(ctx)
        state['muted_chats'].discard(ctx)
        if kind == 'friend':
            state['friend_chats'] = [c for c in state['friend_chats'] if c['id'] != cid]
            if state['active_friend'] == cid:
                state['active_friend'] = None
        elif kind == 'stranger':
            state['stranger_chats'] = [s for s in state['stranger_chats'] if s['id'] != cid]
            if state['active_stranger'] == cid:
                state['active_stranger'] = None
        elif kind == 'group':
            state['joined_groups'].discard(cid)
            state['groups'] = [g for g in state['groups'] if g['id'] != cid]
            if state['active_group'] == cid:
                state['active_group'] = None
        state['chat_reply_target'] = None
        chat_context_dialog.close()
        notify(
            t(f"已封鎖「{info['name']}」，將不再收到對方訊息", f"Blocked {info['name']}—you won't receive messages from them"),
            type='warning',
        )
        update_unread_badge()
        render_content()

    def visit_chat_profile(ctx):
        info = resolve_chat_ctx(ctx)
        chat_context_dialog.close()
        if not info:
            return
        pid = info.get('profile_id')
        if pid and pid in HOST_PROFILES:
            switch_view('profile', pid)
        else:
            notify(
                t(f"「{info['name']}」尚未公開完整美食主頁", f"{info['name']} hasn't published a public profile yet"),
                type='info',
            )

    def open_chat_report_dialog(ctx):
        info = resolve_chat_ctx(ctx)
        chat_context_dialog.close()
        if not info:
            return
        lang = cur_lang()
        reasons = [
            ('harassment', t('騷擾、冒犯或不當言論', 'Harassment or abusive language')),
            ('spam', t('垃圾廣告、推銷或詐騙訊息', 'Spam, promotion, or scam')),
            ('impersonation', t('冒充他人或虛假帳號', 'Impersonation or fake account')),
            ('other', t('其他令人不適的互動', 'Other uncomfortable behavior')),
        ]
        chat_report_body.clear()
        with chat_report_body:
            ui.label(t(f"檢舉「{info['name']}」", f"Report {info['name']}")).classes('text-h6')
            ui.label(t('請選擇檢舉原因，我們將協助審核並保護你的聊天體驗：', 'Select a reason so we can review and keep Bite Club safe:')).style('font-size:12px;color:#75817c')
            reason_radio = ui.radio({k: v for k, v in reasons}, value='harassment').props('dense')
            with ui.row().classes('justify-end w-full q-mt-sm gap-2'):
                ui.button(t('取消', 'Cancel'), on_click=chat_report_dialog.close).props('flat no-caps')

                def confirm_chat_report():
                    chosen = dict(reasons).get(reason_radio.value, '')
                    state['muted_chats'].add(ctx)
                    chat_report_dialog.close()
                    notify(
                        t(f"已送出對「{info['name']}」的檢舉（{chosen}）並自動靜音", f"Reported {info['name']} ({chosen}) & muted chat"),
                        type='warning',
                    )
                    render_content()

                ui.button(t('送出檢舉', 'Submit Report'), on_click=confirm_chat_report).props('unelevated no-caps color=negative')
        chat_report_dialog.open()

    def open_chat_context_menu(ctx, msg_idx=-1):
        info = resolve_chat_ctx(ctx)
        if not info:
            return
        is_muted = ctx in state['muted_chats']
        msgs = info['item'].get('messages') or []
        has_msg = 0 <= msg_idx < len(msgs)
        # 若在群組中對特定發訊者長按，嘗試對應其主頁
        target_profile_id = info.get('profile_id')
        target_display_name = info['name']
        target_avatar = info['avatar']
        if info['is_group'] and has_msg and not msgs[msg_idx].get('is_me'):
            sender_raw = msgs[msg_idx].get('sender', '')
            matched_pid = next((pid for pid, p in HOST_PROFILES.items() if p['name'] == sender_raw), None)
            if matched_pid:
                target_profile_id = matched_pid
                target_display_name = t_profile_name(matched_pid, sender_raw, cur_lang())
                target_avatar = HOST_PROFILES[matched_pid]['avatar']

        chat_context_body.clear()
        with chat_context_body:
            with ui.row().classes('items-center gap-3 w-full q-pb-xs no-wrap'):
                ui.label(target_avatar).classes('bite-avatar')
                with ui.column().classes('gap-0 col'):
                    ui.label(target_display_name).style('font-size:15px;font-weight:700;color:#172e29')
                    sub_txt = (
                        t('已靜音通知', 'Notifications muted')
                        if is_muted
                        else (t('群組對話設定', 'Group chat options') if info['is_group'] else t('對話與用戶管理', 'Chat & user actions'))
                    )
                    ui.label(sub_txt).style('font-size:11px;color:#75817c')
            ui.separator().classes('q-my-xs')

            if not info['is_group'] or target_profile_id:
                def go_profile(pid=target_profile_id, c=ctx):
                    if pid and pid in HOST_PROFILES:
                        chat_context_dialog.close()
                        switch_view('profile', pid)
                    else:
                        visit_chat_profile(c)

                ui.button(t('前往主頁', 'View Profile'), icon='person', on_click=go_profile).props('flat no-caps align=left').classes('bite-ctx-item')

            ui.button(
                t('取消靜音', 'Unmute Notifications') if is_muted else t('靜音通知', 'Mute Notifications'),
                icon='notifications_active' if is_muted else 'notifications_off',
                on_click=lambda c=ctx: toggle_mute_chat(c),
            ).props('flat no-caps align=left').classes('bite-ctx-item')

            if has_msg:
                ui.button(
                    t('刪除此則訊息', 'Delete This Message'),
                    icon='delete_outline',
                    on_click=lambda c=ctx, i=msg_idx: delete_single_chat_message(c, i),
                ).props('flat no-caps align=left').classes('bite-ctx-item')

            ui.button(
                t('退出並刪除群組', 'Leave & Delete Group') if info['is_group'] else t('刪除對話', 'Delete Chat'),
                icon='delete_sweep',
                on_click=lambda c=ctx: delete_chat_thread(c),
            ).props('flat no-caps align=left').classes('bite-ctx-item')

            ui.separator().classes('q-my-xs')

            ui.button(
                t('檢舉', 'Report'),
                icon='flag',
                on_click=lambda c=ctx: open_chat_report_dialog(c),
            ).props('flat no-caps align=left').classes('bite-ctx-item is-warn')

            ui.button(
                t('封鎖此群組', 'Block Group') if info['is_group'] else t('封鎖對方', 'Block User'),
                icon='block',
                on_click=lambda c=ctx: block_chat_target(c),
            ).props('flat no-caps align=left').classes('bite-ctx-item is-danger')

            ui.separator().classes('q-my-xs')
            ui.button(t('取消', 'Cancel'), on_click=chat_context_dialog.close).props('flat no-caps').classes('w-full').style('color:#57665f;font-weight:700;border-radius:12px')
        chat_context_dialog.open()

    ui.on('food_chat_context', lambda e: open_chat_context_menu((e.args or {}).get('ctx', ''), int((e.args or {}).get('msg_idx', -1))))
    ui.on('bite_photo_close', lambda _: close_post_photo_page() if state.get('active_photo_post') else None)

    def copy_chat_text(text):
        if not text:
            return
        ui.run_javascript(f'window.foodCopyText && window.foodCopyText({json.dumps(text)})')
        notify(t('已複製訊息內容', 'Copied to clipboard'), type='positive')

    def toggle_chat_auto_translate():
        state['chat_auto_translate'] = not state['chat_auto_translate']
        if state['chat_auto_translate']:
            # 重新開啟自動翻譯時，清掉先前的隱藏旗標讓跨語系譯文恢復顯示
            for key, entry in list(state['chat_msg_translations'].items()):
                if entry.get('hidden'):
                    del state['chat_msg_translations'][key]
        notify(
            t('已開啟聊天室雙語自動翻譯（原文＋譯文同時顯示）', 'Auto-translate ON (shows original + translation)')
            if state['chat_auto_translate']
            else t('已關閉聊天室自動翻譯（仍可點選單則訊息手動翻譯）', 'Auto-translate OFF (tap any message to translate)'),
            type='positive' if state['chat_auto_translate'] else 'info',
        )
        render_content()

    async def toggle_msg_translation(room_key, msg_idx, text, target_lang, currently_shown=False):
        tkey = (room_key, int(msg_idx))
        if currently_shown:
            state['chat_msg_translations'][tkey] = {'target': target_lang, 'text': '', 'hidden': True}
            render_content()
            return
        translated = await run.io_bound(translate_chat_message, text, target_lang, True)
        state['chat_msg_translations'][tkey] = {'target': target_lang, 'text': translated, 'hidden': False}
        render_content()

    def resolve_msg_translation(room_key, msg_idx, msg, user_lang):
        """回傳 (should_show, target_lang, translated_text)。不同語系在開啟自動翻譯時會同時顯示原文與譯文。"""
        raw_text = (msg.get('text') or '').strip()
        if not raw_text:
            return False, user_lang, ''
        tkey = (room_key, int(msg_idx))
        manual = state['chat_msg_translations'].get(tkey)
        if manual is not None:
            if manual.get('hidden'):
                return False, manual.get('target', user_lang), ''
            return True, manual.get('target', user_lang), manual.get('text', '')
        # 自動雙語顯示：對方的訊息語言與使用者設定語言不同時，自動附帶譯文
        src_lang = detect_text_lang(raw_text)
        if state['chat_auto_translate'] and not msg.get('is_me') and src_lang in ('zh', 'en') and src_lang != user_lang:
            translated = translate_chat_message(raw_text, user_lang, allow_network=False)
            return True, user_lang, translated
        return False, user_lang, ''

    def render_chat_messages(messages, room_key='', is_group=False, allow_reply=True):
        lang = cur_lang()
        with ui.column().classes('bite-chat-thread gap-3'):
            if not messages:
                ui.label(t('還沒有訊息，先傳一句招呼或分享一家口袋愛店吧！', 'No messages yet—say hi or drop your favorite food spot!')).classes('bite-empty w-full')
                return
            for msg_idx, msg in enumerate(messages):
                is_me = bool(msg.get('is_me'))
                raw_text = (msg.get('text') or '').strip()
                show_trans, trans_target, trans_text = resolve_msg_translation(room_key, msg_idx, msg, lang)
                src_lang = detect_text_lang(raw_text)
                # 手動翻譯目標：若訊息語言與使用者語言不同，翻成使用者語言；若相同則提供翻成另一種語言
                manual_target = lang if (src_lang in ('zh', 'en') and src_lang != lang) else ('en' if src_lang == 'zh' else 'zh')
                row_cls = 'bite-msg-row is-me' if is_me else 'bite-msg-row'
                row_el = ui.element('div').classes(row_cls)
                if room_key:
                    row_props = f'data-chat-ctx="{room_key}" data-chat-msg-idx="{msg_idx}"'
                    if allow_reply:
                        row_props += f' data-reply-enabled="1" data-room-key="{room_key}" data-msg-idx="{msg_idx}"'
                    row_el.props(row_props)
                with row_el:
                    if allow_reply and room_key:
                        with ui.element('div').classes('bite-swipe-reply-badge'):
                            ui.icon('reply', size='16px')
                    with ui.element('div').classes('bite-msg-swipe-body'):
                        if not is_me:
                            ui.label(msg.get('avatar', '🍽️')).classes('bite-avatar').style('width:32px;height:32px;font-size:16px')
                        if is_me:
                            with ui.column().classes('items-end gap-0'):
                                if msg.get('read'):
                                    ui.label(t('已讀', 'Read')).classes('bite-msg-meta')
                                ui.label(t_term(msg.get('time', ''), lang)).classes('bite-msg-meta')
                        with ui.column().classes('gap-1' + (' items-end' if is_me else '')):
                            if is_group and not is_me:
                                ui.label(t_person_name(msg.get('sender', ''), lang)).style('font-size:11px;font-weight:700;color:#57665f;padding-left:4px')
                            with ui.element('div').classes('bite-bubble is-me' if is_me else 'bite-bubble is-other'):
                                if msg.get('reply_to'):
                                    rq = msg['reply_to']
                                    rq_sender = t_person_name(rq.get('sender', ''), lang)
                                    with ui.element('div').classes('bite-reply-quote'):
                                        ui.label(f"↩ {rq_sender}").style('font-weight:700;font-size:10px;opacity:.85')
                                        ui.label((rq.get('text') or '')[:60]).style('white-space:nowrap;overflow:hidden;text-overflow:ellipsis')
                                if raw_text:
                                    ui.label(raw_text)
                                if show_trans and trans_text and trans_text != raw_text:
                                    badge_lbl = '🌐 EN' if trans_target == 'en' else '🌐 繁中'
                                    with ui.element('div').classes('bite-msg-trans'):
                                        ui.label(badge_lbl).classes('bite-msg-trans-badge')
                                        ui.label(trans_text)
                                shared_place = msg.get('place_snapshot') or resolve_place_by_id(msg.get('place_id'))
                                if shared_place:
                                    with ui.row().classes('bite-chat-place-card no-wrap').on('click.stop', lambda _, place=shared_place: show_place(place)):
                                        ui.image(shared_place.get('thumb_url') or shared_place.get('photo_url', ''))
                                        with ui.column().classes('gap-0 col'):
                                            ui.label(t_place_name(shared_place, lang)).style('font-size:12px;font-weight:700;color:#172e29')
                                            ui.label(f"★ {shared_place['rating']} · {shared_place['price']}" if lang == 'en' else f"★ {shared_place['rating']}・{shared_place['price']}").style('font-size:10px;color:#57665f')
                                        ui.icon('near_me', size='18px').style('color:#1d6b52')
                                shared_post_id = msg.get('shared_post_id')
                                if shared_post_id:
                                    sp_obj = next((p for p in state['posts'] if p['id'] == shared_post_id), None)
                                    if sp_obj:
                                        with ui.element('div').classes('bite-chat-shared-card').on('click.stop', lambda: None):
                                            render_post(sp_obj)
                                shared_event_id = msg.get('shared_event_id')
                                if shared_event_id:
                                    se_obj = next((ev for ev in state['events'] if ev['id'] == shared_event_id), None)
                                    if se_obj:
                                        with ui.element('div').classes('bite-chat-shared-card').on('click.stop', lambda: None):
                                            render_single_event_card(se_obj)
                                # 點選訊息泡泡：回覆 / 複製 / 雙語翻譯
                                with ui.menu().props('anchor="bottom middle" self="top middle" :offset="[0, 4]"').classes('bite-layout-menu'):
                                    if allow_reply and room_key:
                                        with ui.menu_item(on_click=lambda rk=room_key, i=msg_idx: set_reply_to_message(rk, i)).style('border-radius:10px'):
                                            with ui.row().classes('items-center gap-2 no-wrap'):
                                                ui.icon('reply', size='16px').style('color:#14513f')
                                                ui.label(t('回覆訊息', 'Reply')).style('font-size:12px;font-weight:700;color:#172e29')
                                    if raw_text:
                                        copy_payload = f'{raw_text}\n{trans_text}' if (show_trans and trans_text) else raw_text
                                        with ui.menu_item(on_click=lambda txt=raw_text: copy_chat_text(txt)).style('border-radius:10px'):
                                            with ui.row().classes('items-center gap-2 no-wrap'):
                                                ui.icon('content_copy', size='16px').style('color:#57665f')
                                                ui.label(t('複製原文', 'Copy')).style('font-size:12px;font-weight:600;color:#172e29')
                                        if show_trans and trans_text:
                                            with ui.menu_item(on_click=lambda txt=copy_payload: copy_chat_text(txt)).style('border-radius:10px'):
                                                with ui.row().classes('items-center gap-2 no-wrap'):
                                                    ui.icon('library_books', size='16px').style('color:#57665f')
                                                    ui.label(t('複製雙語', 'Copy Both')).style('font-size:12px;font-weight:600;color:#172e29')
                                        trans_lbl = (
                                            t('隱藏翻譯', 'Hide Translation')
                                            if show_trans
                                            else (
                                                t('翻譯成英文', 'Translate to English')
                                                if manual_target == 'en'
                                                else t('翻譯成繁體中文', 'Translate to Chinese')
                                            )
                                        )
                                        with ui.menu_item(
                                            on_click=lambda rk=room_key, i=msg_idx, txt=raw_text, tgt=manual_target, shown=show_trans: toggle_msg_translation(rk, i, txt, tgt, shown)
                                        ).style('border-radius:10px'):
                                            with ui.row().classes('items-center gap-2 no-wrap'):
                                                ui.icon('translate', size='16px').style('color:#14513f')
                                                ui.label(trans_lbl).style('font-size:12px;font-weight:700;color:#14513f')
                        if not is_me:
                            ui.label(t_term(msg.get('time', ''), lang)).classes('bite-msg-meta')

    def render_chat_composer(placeholder, on_send_text, on_send_place, room_key=''):
        lang = cur_lang()
        reply_target = state.get('chat_reply_target')
        if reply_target and room_key and reply_target.get('room_key') == room_key:
            reply_who = t_person_name(reply_target.get('sender', ''), lang)
            with ui.element('div').classes('bite-reply-bar'):
                with ui.column().classes('gap-0 col').style('min-width:0'):
                    ui.label(t(f"↩ 回覆 {reply_who}", f"↩ Replying to {reply_who}")).style('font-size:11px;font-weight:700;color:#14513f')
                    ui.label(reply_target.get('text', '')).style('font-size:11px;color:#57665f;white-space:nowrap;overflow:hidden;text-overflow:ellipsis')
                ui.button(icon='close', on_click=clear_reply_target).props('flat round dense size=xs').style('color:#57665f')
        with ui.row().classes('bite-quick-replies'):
            for quick in ('📍 約這家！', '🕒 我快到了', '😋 看起來超好吃', '🍻 下班見！'):
                quick_txt = t_term(quick, lang)
                ui.button(quick_txt, on_click=lambda q=quick_txt: on_send_text(q)).props('flat dense no-caps').classes('bite-quick-chip')
        with ui.row().classes('bite-chat-composer no-wrap'):
            with ui.button(icon='restaurant').props('flat round dense').style('color:#1d6b52').tooltip(t('分享餐廳給對方', 'Share a Spot')):
                with ui.menu().props('anchor="top left" self="bottom left" :offset="[0, 8]"').classes('bite-nearby-menu'):
                    with ui.column().classes('bite-nearby-panel gap-0'):
                        ui.label(t('選擇要分享的餐廳', 'Pick a spot to share')).style('font-size:12px;font-weight:700;color:#172e29;padding:2px 4px 8px')
                        for place in shareable_places():
                            with ui.row().classes('bite-place w-full').on('click', lambda _, place=place: on_send_place(place)):
                                ui.image(place.get('thumb_url') or place.get('photo_url', ''))
                                with ui.column().classes('gap-0 col'):
                                    ui.label(t_place_name(place, lang)).style('font-size:12px;font-weight:700;color:#172e29')
                                    ui.label(f"★ {place['rating']} · {place['price']}" if lang == 'en' else f"★ {place['rating']}・{place['price']}").style('font-size:10px;color:#75817c')
            msg_input = ui.input(placeholder=placeholder).props('rounded outlined dense').classes('col')
            msg_input.on('keydown.enter', lambda: on_send_text(msg_input))
            ui.button(icon='send', on_click=lambda: on_send_text(msg_input)).props('unelevated round dense').style('background:#14513f;color:#fff')

    def render_content():
        content.clear()
        update_top_header()
        update_unread_badge()
        for key, _, _ in nav_items:
            classes = ['bite-nav']
            if key == state['view']:
                classes.append('active')
            nav_buttons[key].classes(replace=' '.join(classes))
        sync_discover_layout()
        if state['view'] == 'discover' and state['find_mode'] == 'map' and not state.get('active_thread_post') and not state.get('active_photo_post'):
            return
        with content:
            lang = cur_lang()
            photo_info = state.get('active_photo_post')
            if photo_info:
                post = next((p for p in state['posts'] if p['id'] == photo_info.get('post_id')), None)
                if post:
                    photos = post_photo_ids(post)
                    idx = max(0, min(len(photos) - 1, int(photo_info.get('idx', 0))))
                    with ui.element('div').classes('bite-photo-page') as photo_page_el:
                        ui.button(icon='arrow_back', on_click=close_post_photo_page).props('flat round dense').style('position:absolute;left:12px;top:46px;background:rgba(0,0,0,.42);color:#fff;z-index:5').tooltip(t('返回', 'Back'))
                        track_id = f"bite-photo-track-{post['id']}"
                        dots_id = f"bite-photo-dots-{post['id']}"
                        total_photos = len(photos)
                        with ui.element('div').props(f'id="{track_id}"').classes('bite-photo-track'):
                            for ph in photos:
                                with ui.element('div').classes('bite-photo-slide'):
                                    ui.element('img').props(f'src="https://images.unsplash.com/{ph}?auto=format&fit=max&w=1200&q=85" alt=""')
                        if total_photos > 1:
                            with ui.element('div').props(f'id="{dots_id}"').classes('bite-photo-dots').style('bottom:22px'):
                                for i in range(total_photos):
                                    ui.element('div').classes('bite-photo-dot active' if i == idx else 'bite-photo-dot').on(
                                        'click',
                                        lambda _, target_i=i, tid=track_id: body_layout.client.run_javascript(
                                            f'var el=document.getElementById("{tid}");if(el)el.scrollTo({{left:{target_i}*el.clientWidth,behavior:"smooth"}});'
                                        ),
                                    )
                        body_layout.client.run_javascript(f'''
                            (function(){{
                                var el = document.getElementById("{track_id}");
                                var dotsWrap = document.getElementById("{dots_id}");
                                if (!el) return;
                                var total = {total_photos};
                                var closed = false;
                                var dismiss = function(){{
                                    if (closed) return;
                                    closed = true;
                                    emitEvent("bite_photo_close");
                                }};
                                requestAnimationFrame(function(){{
                                    el.scrollLeft = {idx} * el.clientWidth;
                                }});
                                var getCur = function(){{
                                    return el.clientWidth ? Math.round(el.scrollLeft / el.clientWidth) : 0;
                                }};
                                var syncDots = function(){{
                                    if (!dotsWrap || !el.clientWidth) return;
                                    var cur = getCur();
                                    var dots = dotsWrap.querySelectorAll(".bite-photo-dot");
                                    dots.forEach(function(d, i){{ d.classList.toggle("active", i === cur); }});
                                }};
                                el.addEventListener("scroll", syncDots, {{passive: true}});

                                // 觸控：上下滑動、或在邊界朝無照片方向滑動 -> 離開照片視窗
                                var tStartX = 0, tStartY = 0, tStartIdx = 0;
                                el.addEventListener("touchstart", function(e){{
                                    if (!e.touches || !e.touches.length) return;
                                    tStartX = e.touches[0].clientX;
                                    tStartY = e.touches[0].clientY;
                                    tStartIdx = getCur();
                                }}, {{passive: true}});
                                el.addEventListener("touchend", function(e){{
                                    if (!e.changedTouches || !e.changedTouches.length) return;
                                    var dx = e.changedTouches[0].clientX - tStartX;
                                    var dy = e.changedTouches[0].clientY - tStartY;
                                    if (Math.abs(dy) > 55 && Math.abs(dy) > Math.abs(dx) * 1.25) {{
                                        dismiss(); return;
                                    }}
                                    if (Math.abs(dx) > 55 && Math.abs(dx) > Math.abs(dy) * 1.25) {{
                                        if ((dx > 0 && tStartIdx <= 0) || (dx < 0 && tStartIdx >= total - 1)) {{
                                            dismiss();
                                        }}
                                    }}
                                }}, {{passive: true}});

                                // 滑鼠拖曳：左右切換照片，上下或邊界無照片方向拖曳 -> 離開
                                var down = false, startX = 0, startY = 0, startLeft = 0, startIdx = 0;
                                el.addEventListener("pointerdown", function(e){{
                                    if (e.pointerType === "touch") return;
                                    down = true; startX = e.clientX; startY = e.clientY;
                                    startLeft = el.scrollLeft; startIdx = getCur();
                                    el.style.scrollSnapType = "none";
                                    el.setPointerCapture && el.setPointerCapture(e.pointerId);
                                }});
                                el.addEventListener("pointermove", function(e){{
                                    if (!down) return;
                                    var dx = e.clientX - startX;
                                    var dy = e.clientY - startY;
                                    if (Math.abs(dx) >= Math.abs(dy)) {{
                                        el.scrollLeft = startLeft - dx;
                                    }}
                                }});
                                var endDrag = function(e){{
                                    if (!down) return;
                                    down = false;
                                    var dx = (e && e.clientX != null) ? (e.clientX - startX) : 0;
                                    var dy = (e && e.clientY != null) ? (e.clientY - startY) : 0;
                                    if (Math.abs(dy) > 55 && Math.abs(dy) > Math.abs(dx) * 1.25) {{
                                        dismiss(); return;
                                    }}
                                    if (Math.abs(dx) > 55 && Math.abs(dx) > Math.abs(dy) * 1.25) {{
                                        if ((dx > 0 && startIdx <= 0) || (dx < 0 && startIdx >= total - 1)) {{
                                            dismiss(); return;
                                        }}
                                    }}
                                    var target = Math.round(el.scrollLeft / Math.max(1, el.clientWidth));
                                    el.style.scrollSnapType = "x mandatory";
                                    el.scrollTo({{left: target * el.clientWidth, behavior: "smooth"}});
                                }};
                                el.addEventListener("pointerup", endDrag);
                                el.addEventListener("pointercancel", endDrag);

                                // 觸控板雙指滑動：上下滑動、或在邊界朝無照片方向滑動 -> 離開
                                var wAccX = 0, wAccY = 0, wTimer = null;
                                el.addEventListener("wheel", function(e){{
                                    wAccX += e.deltaX;
                                    wAccY += e.deltaY;
                                    clearTimeout(wTimer);
                                    wTimer = setTimeout(function(){{ wAccX = 0; wAccY = 0; }}, 220);
                                    var cur = getCur();
                                    if (Math.abs(wAccY) > 65 && Math.abs(wAccY) > Math.abs(wAccX) * 1.4) {{
                                        dismiss();
                                    }} else if (Math.abs(wAccX) > 65 && Math.abs(wAccX) > Math.abs(wAccY) * 1.4) {{
                                        if ((wAccX < 0 && cur <= 0) || (wAccX > 0 && cur >= total - 1)) {{
                                            dismiss();
                                        }}
                                    }}
                                }}, {{passive: true}});
                            }})();
                        ''')
                    return
                state['active_photo_post'] = None

            thread_pid = state.get('active_thread_post')
            if thread_pid:
                post = next((p for p in state['posts'] if p['id'] == thread_pid and p['id'] not in state['hidden_posts']), None)
                if post:
                    creators = [creator_info(cid) for cid in post.get('creators', [])]
                    if not creators:
                        creators = [{'id': None, 'name': t_person_name(post.get('user', '飯友'), lang), 'avatar': post.get('avatar', '🍽️')}]
                    display_names = ' × '.join(c['name'] for c in creators)
                    with ui.element('div').classes('bite-slide-page'):
                        with ui.element('div').classes('bite-thread-detail-bar'):
                            ui.button(icon='arrow_back', on_click=close_thread_detail).props('flat round dense').style('color:#14513f').tooltip(t('返回', 'Back'))
                            ui.label(t('串文', 'Thread')).style('font-size:15px;font-weight:700;color:#172e29')
                            ui.button(icon='warning_amber', on_click=lambda pid=post['id']: open_report_dialog(pid)).props('flat round dense').style('color:#c0392b').tooltip(t('檢舉', 'Report'))

                        with ui.row().classes('items-center gap-2 w-full q-mb-sm no-wrap'):
                            with ui.element('div').classes('bite-float-avatars'):
                                if len(creators) > 3:
                                    first = creators[0]
                                    ui.label(first['avatar']).classes('bite-float-avatar').on('click', lambda _, cid=first['id']: switch_view('profile', None if cid == 'me' else cid) if cid else None)
                                    ui.label(f"+{len(creators) - 1}").classes('bite-float-more')
                                else:
                                    for c in creators:
                                        ui.label(c['avatar']).classes('bite-float-avatar').on('click', lambda _, cid=c['id']: switch_view('profile', None if cid == 'me' else cid) if cid else None)
                            with ui.column().classes('gap-0 col'):
                                ui.label(display_names).style('font-size:14px;font-weight:700;color:#172e29')
                                ui.label(f"📍 {t_post_place(post, lang)} · {post_distance_text(post, lang)} · {t_term(post['time'], lang)}").style('font-size:11px;color:#75817c')

                        ui.label(t_post_text(post, lang)).style('font-size:15px;line-height:1.7;color:#172e29;margin-bottom:8px')
                        ui.label(f"#{t_term(post['tag'], lang)}").classes('bite-tag').style('margin-bottom:10px')

                        with ui.element('div').classes('bite-post-media').style('border-radius:16px;overflow:hidden;height:255px;margin-bottom:4px'):
                            render_post_collage(post, is_wide=True)

                        render_post_action_bar(post, in_detail=True)

                        ui.separator().classes('q-my-sm')
                        clist = post.get('comment_list') or []
                        ui.label(t(f"回覆（{post['comments']}）", f"Replies ({post['comments']})")).style('font-size:13px;font-weight:700;color:#172e29;margin-bottom:4px')
                        if not clist:
                            ui.label(t('還沒有人回覆，搶先留言加入討論吧！', 'No replies yet—start the conversation!')).style('font-size:12px;color:#75817c;padding:10px 2px')
                        else:
                            for c_idx, c in enumerate(clist):
                                c_user = t_person_name(c.get('user', ''), lang)
                                with ui.element('div').classes('bite-thread-reply-row'):
                                    ui.label((c_user or 'F')[:1]).classes('bite-avatar').style('width:30px;height:30px;font-size:13px')
                                    with ui.column().classes('gap-0 col'):
                                        ui.label(c_user).style('font-size:12px;font-weight:700;color:#172e29')
                                        ui.label(t_post_comment(post, c_idx, c['text'], lang)).style('font-size:13px;color:#394842;line-height:1.5')

                        with ui.row().classes('items-center gap-2 w-full q-mt-md no-wrap'):
                            reply_input = ui.input(placeholder=t(f"回覆 {creators[0]['name']}…", f"Reply to {creators[0]['name']}…")).props('rounded outlined dense').classes('col')

                            def submit_thread_reply(p=post, inp=reply_input):
                                txt = (inp.value or '').strip()
                                if not txt:
                                    return
                                p.setdefault('comment_list', []).append({'user': state['profile']['name'], 'text': txt})
                                p['comments'] = p.get('comments', 0) + 1
                                inp.set_value('')
                                notify(t('已送出回覆', 'Reply posted'), type='positive')
                                render_content()

                            reply_input.on('keydown.enter', submit_thread_reply)
                            ui.button(t('回覆', 'Reply'), on_click=submit_thread_reply).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:999px;padding:0 14px')
                    return
                state['active_thread_post'] = None

            view = state['view']
            if view == 'discover':
                mode = state['find_mode']
                loc = state['user_loc']
                if mode == 'hub':
                    # 1) 最近查詢的美食
                    with ui.element('section').classes('bite-hub-sec'):
                        with ui.element('div').classes('bite-hub-sec-head'):
                            ui.label(t('🕒 最近查詢的美食', '🕒 Recently Viewed')).classes('bite-hub-sec-title')
                            if state['recent_food']:
                                ui.button(t('清空', 'Clear'), on_click=clear_recent_food).props('flat dense no-caps size=sm').style('color:#75817c')
                        if not state['recent_food']:
                            ui.label(t('還沒有查詢紀錄，點選下方任何餐廳或商圈即可記錄。', 'Nothing here yet—tap any spot or district below to start exploring.')).style('font-size:12px;color:#75817c;padding:6px 2px')
                        else:
                            with ui.element('div').classes('bite-hscroll'):
                                for item in state['recent_food']:
                                    dist_m = haversine_meters(loc['lat'], loc['lng'], float(item['lat']), float(item['lng'])) if item.get('lat') and item.get('lng') else None
                                    dist_lbl = format_distance_i18n(dist_m, lang) if dist_m is not None else t_place_category(item, lang)
                                    with ui.element('div').classes('bite-recent-card').on('click', lambda _, p=item: open_place_detail(p)):
                                        ui.image(item.get('thumb_url') or item.get('photo_url', '')).classes('bite-recent-thumb')
                                        with ui.element('div').classes('bite-recent-body'):
                                            ui.label(t_place_name(item, lang)).style('font-size:13px;font-weight:700;color:#172e29;white-space:nowrap;overflow:hidden;text-overflow:ellipsis')
                                            ui.label(f"★ {item.get('rating', '4.6')} · {dist_lbl}" if lang == 'en' else f"★ {item.get('rating', '4.6')}・{dist_lbl}").style('font-size:11px;color:#75817c;white-space:nowrap;overflow:hidden;text-overflow:ellipsis')

                    # 2) 附近 3 公里內熱門商圈與夜市
                    within_3km, other_districts = nearby_districts(loc['lat'], loc['lng'], max_meters=3000)
                    with ui.element('section').classes('bite-hub-sec'):
                        with ui.element('div').classes('bite-hub-sec-head'):
                            with ui.column().classes('gap-0'):
                                ui.label(t('🏮 附近 3 公里內商圈與夜市', '🏮 Hotspots Within 3 km')).classes('bite-hub-sec-title')
                                ui.label(t(f"目前定位：{loc['label']}", f"Near {t_term(loc['label'], lang)}")).classes('bite-hub-sec-sub')
                            with ui.row().classes('items-center gap-1 no-wrap').style(
                                'padding:4px 10px 4px 12px;border-radius:999px;background:#eef5f0;border:1px solid #cfe2d7;color:#14513f;font-size:11.5px;font-weight:700;cursor:pointer;flex:none'
                            ).on('click', lambda: set_find_mode('other_districts')):
                                ui.label(t('其他距離的餐廳', 'More Districts'))
                                ui.icon('arrow_forward', size='14px')
                        if within_3km:
                            with ui.element('div').classes('bite-district-grid'):
                                for d in within_3km:
                                    d_dist = format_distance_i18n(d['distance_m'], lang)
                                    d_photo = ((d.get('places') or [{}])[0].get('photo_url') or (d.get('places') or [{}])[0].get('thumb_url') or '')
                                    with ui.element('div').classes('bite-district-card').on('click', lambda _, did=d['id']: open_district(did)):
                                        if d_photo:
                                            ui.element('div').classes('bite-district-bg').style(f"background-image:url('{d_photo}')")
                                            ui.element('div').classes('bite-district-fade')
                                        with ui.element('div').classes('bite-district-body'):
                                            with ui.row().classes('items-center justify-between w-full no-wrap'):
                                                ui.label(t_district_field(d, 'name', lang)).style('font-size:15px;font-weight:800;color:#ffffff;text-shadow:0 1px 5px rgba(0,0,0,.55);white-space:nowrap;overflow:hidden;text-overflow:ellipsis')
                                                ui.label(d_dist if lang == 'en' else f"距離 {d_dist}").classes('bite-district-dist')
                                            with ui.row().classes('items-center justify-between w-full no-wrap'):
                                                with ui.row().classes('items-center gap-1 no-wrap'):
                                                    ui.label(f"★ {d.get('rating', '4.6')}").classes('bite-district-star')
                                                    if d.get('rank_label'):
                                                        ui.label(f"🏆 {t_district_field(d, 'rank_label', lang)}").classes('bite-district-rank')
                                                ui.label(t(f"共 {len(d['places'])} 家 ›", f"{len(d['places'])} spots ›")).style('font-size:12px;font-weight:700;color:#57665f;flex:none')
                        else:
                            ui.label(t(
                                '附近 3 公里內尚無標記的熱門商圈／夜市，可切換上方定位或逛逛下方台北熱門商圈：',
                                'No featured districts within 3 km—switch your location above or browse Taipei favorites below:',
                            )).style('font-size:12px;color:#75817c;margin-bottom:8px')

                        if not within_3km and other_districts:
                            ui.label(t('探索其他台北熱門商圈與夜市', 'More Taipei Food Districts')).style('font-size:12px;font-weight:700;color:#75817c;margin:10px 0 4px')
                            with ui.element('div').classes('bite-hscroll'):
                                for d in other_districts:
                                    with ui.element('div').classes('bite-district-chip').on('click', lambda _, did=d['id']: open_district(did)):
                                        ui.label(t_district_field(d, 'name', lang))
                                        ui.label(format_distance_i18n(d['distance_m'], lang)).style('font-size:11px;color:#1d6b52;font-weight:700')

                    # 3) 依使用者最喜歡標籤推薦（右側迷你光譜滑桿＋一鍵篩選小格）
                    REC_DISTANCE_LEVELS = (
                        (None, t('不限距離', 'Any Range'), t('距離', 'All')),
                        (1000, t('1 公里內', '≤ 1 km'), '1'),
                        (2000, t('2 公里內', '≤ 2 km'), '2'),
                        (3000, t('3 公里內', '≤ 3 km'), '3'),
                        (5000, t('5 公里內', '≤ 5 km'), '5'),
                        (10000, t('10 公里內', '≤ 10 km'), '10'),
                        (20000, t('20 公里內', '≤ 20 km'), '20'),
                    )
                    prefs = current_preferences()
                    cur_idx = max(0, min(len(REC_DISTANCE_LEVELS) - 1, int(state.get('rec_dist_idx', 0))))
                    rec_cards_box = None
                    rec_sub_label = None
                    rec_badge_label = None
                    rec_rand_btn = None
                    tick_labels = []
                    dist_slider = None

                    def toggle_rec_dist_random():
                        if not state.get('rec_dist_random'):
                            state['rec_dist_random'] = True
                            state['rec_dist_seed'] = int(state.get('rec_dist_seed', 0)) + 1
                        else:
                            state['rec_dist_random'] = False
                        render_rec_cards()

                    def _parse_place_price_num(price_str):
                        m = re.search(r'(\d+)', str(price_str or ''))
                        return int(m.group(1)) if m else None

                    def render_rec_cards():
                        idx = max(0, min(len(REC_DISTANCE_LEVELS) - 1, int(state.get('rec_dist_idx', 0))))
                        max_m, range_txt, _ = REC_DISTANCE_LEVELS[idx]
                        recs = list(recommend_places_by_tags(
                            state['places'],
                            loc['lat'],
                            loc['lng'],
                            prefs,
                            max_meters=max_m,
                            selected_tag=state['rec_tag_filter'],
                        ))
                        min_rat = float(state.get('rec_min_rating') or 0)
                        min_rev = int(state.get('rec_min_reviews') or 0)
                        price_band = state.get('rec_price_filter') or ''
                        if min_rat > 0:
                            recs = [p for p in recs if float(p.get('rating') or 0) >= min_rat]
                        if min_rev > 0:
                            recs = [p for p in recs if int(p.get('reviews') or 0) >= min_rev]
                        if price_band:
                            filtered_by_price = []
                            for p in recs:
                                pv = _parse_place_price_num(p.get('price'))
                                if pv is None:
                                    continue
                                if price_band == 'low' and pv <= 200:
                                    filtered_by_price.append(p)
                                elif price_band == 'mid' and 200 <= pv <= 500:
                                    filtered_by_price.append(p)
                                elif price_band == 'high' and pv >= 500:
                                    filtered_by_price.append(p)
                            recs = filtered_by_price
                        is_rand = bool(state.get('rec_dist_random'))
                        if is_rand:
                            rng = random.Random(int(state.get('rec_dist_seed', 1)))
                            rng.shuffle(recs)
                        else:
                            recs.sort(key=lambda item: float(item.get('distance_m', 0)))
                        if rec_rand_btn is not None:
                            rec_rand_btn.classes(replace='bite-rand-box is-on' if is_rand else 'bite-rand-box')
                        if rec_sub_label is not None:
                            rec_sub_label.set_text(t(f"共 {len(recs)} 家", f"{len(recs)} spots"))
                        for t_i, t_lbl in enumerate(tick_labels):
                            t_lbl.classes(replace='bite-dist-num active' if t_i == idx else 'bite-dist-num')
                        if rec_cards_box is None:
                            return
                        rec_cards_box.clear()
                        with rec_cards_box:
                            if not recs:
                                ui.label(t(
                                    f'目前「{range_txt}」內暫無符合此標籤的店家，試試向右滑動放寬距離或點選「篩選」。',
                                    f'No spots match within {range_txt}—slide right to widen your range or adjust Filter.',
                                )).classes('bite-empty w-full')
                                return
                            with ui.element('div').classes('bite-rec-grid'):
                                for p in (recs if max_m is None else recs[:12]):
                                    is_saved = p['id'] in state['saved_places']
                                    with ui.element('article').classes('bite-rec-card').on('click', lambda _, place=p: open_place_detail(place)):
                                        with ui.element('div').classes('bite-rec-media'):
                                            ui.image(p.get('photo_url') or p.get('thumb_url', ''))
                                            if p.get('hot'):
                                                ui.label(f"🔥 {t_term(p['hot'], lang)}").classes('bite-hot-pill')
                                            ui.label(f"📍 {format_distance_i18n(p['distance_m'], lang)}").classes('bite-rec-dist')
                                            ui.button(
                                                icon='star' if is_saved else 'star_border',
                                                on_click=lambda _, place=p: toggle_saved_place(place['id'], extra_place=place),
                                            ).props('flat round dense size=sm').classes('bite-rec-save').style('color:#d98a00' if is_saved else 'color:#6b7a73').on('click.stop', lambda: None)
                                        with ui.element('div').classes('bite-rec-body'):
                                            ui.label(t_place_name(p, lang)).style('font-size:14px;font-weight:700;color:#172e29;white-space:nowrap;overflow:hidden;text-overflow:ellipsis')
                                            rev_txt = f" ({p['reviews']})" if p.get('reviews') else ''
                                            ui.label(f"★ {p.get('rating', '4.6')}{rev_txt} · {p.get('price', '')}" if lang == 'en' else f"★ {p.get('rating', '4.6')}{rev_txt}・{p.get('price', '')}").style('font-size:11px;color:#57665f')
                                            if p.get('matched_tags'):
                                                with ui.row().classes('gap-1 flex-wrap'):
                                                    for mt in p['matched_tags'][:2]:
                                                        ui.label(t_term(mt, lang)).classes('bite-rec-tag')

                    def on_dist_slider_change(val):
                        new_idx = max(0, min(len(REC_DISTANCE_LEVELS) - 1, int(round(float(val)))))
                        if state.get('rec_dist_idx') == new_idx:
                            return
                        state['rec_dist_idx'] = new_idx
                        render_rec_cards()

                    def select_dist_tick(target_idx):
                        state['rec_dist_idx'] = target_idx
                        if dist_slider is not None:
                            dist_slider.set_value(target_idx)
                        render_rec_cards()

                    active_tag = state.get('rec_tag_filter') or ''
                    has_any_rec_flt = bool(
                        active_tag
                        or state.get('rec_min_rating')
                        or state.get('rec_min_reviews')
                        or state.get('rec_price_filter')
                    )
                    filter_label = (
                        (f"Filter · {t_term(active_tag, lang)}" if lang == 'en' else f"篩選・{active_tag}")
                        if active_tag
                        else (t('篩選（已套用）', 'Filter (On)') if has_any_rec_flt else t('篩選', 'Filter'))
                    )
                    flt_draft = {
                        'rating': float(state.get('rec_min_rating') or 0),
                        'reviews': int(state.get('rec_min_reviews') or 0),
                        'price': state.get('rec_price_filter') or '',
                        'tag': active_tag,
                    }
                    flt_refs: dict = {'rating': {}, 'reviews': {}, 'price': {}, 'tag': {}, 'menu': None}

                    def _flt_sync_ui():
                        for k_group in ('rating', 'reviews', 'price', 'tag'):
                            cur_v = flt_draft[k_group]
                            for opt_v, opt_el in flt_refs[k_group].items():
                                opt_el.classes(replace='bite-flt-opt is-active' if opt_v == cur_v else 'bite-flt-opt')

                    def _flt_pick(k_group, val):
                        flt_draft[k_group] = val
                        _flt_sync_ui()

                    def _flt_reset_draft():
                        flt_draft['rating'] = float(state.get('rec_min_rating') or 0)
                        flt_draft['reviews'] = int(state.get('rec_min_reviews') or 0)
                        flt_draft['price'] = state.get('rec_price_filter') or ''
                        flt_draft['tag'] = state.get('rec_tag_filter') or ''
                        _flt_sync_ui()

                    def _flt_save():
                        state['rec_min_rating'] = flt_draft['rating']
                        state['rec_min_reviews'] = flt_draft['reviews']
                        state['rec_price_filter'] = flt_draft['price']
                        state['rec_tag_filter'] = flt_draft['tag']
                        if flt_refs['menu'] is not None:
                            flt_refs['menu'].close()
                        render_content()

                    def _flt_cancel():
                        _flt_reset_draft()
                        if flt_refs['menu'] is not None:
                            flt_refs['menu'].close()

                    with ui.element('section').classes('bite-hub-sec'):
                        with ui.element('div').classes('bite-rec-head-wrap'):
                            with ui.column().classes('gap-1 col').style('min-width:0'):
                                ui.label(t('✨ 依喜好標籤推薦', '✨ Picked for Your Taste')).classes('bite-hub-sec-title').style('font-size:14px;white-space:nowrap')
                                with ui.row().classes('items-center gap-2 no-wrap'):
                                    with ui.button(filter_label, icon='tune', on_click=_flt_reset_draft).props('flat dense no-caps').classes('bite-rec-filter-btn is-filtered' if has_any_rec_flt else 'bite-rec-filter-btn'):
                                        with ui.menu().props('anchor="bottom left" self="top left" :offset="[0, 6]"').classes('bite-layout-menu') as flt_menu:
                                            flt_refs['menu'] = flt_menu
                                            with ui.element('div').classes('bite-flt-panel'):
                                                # 上半部：星星數、評論數、價格（無多餘外框）
                                                with ui.element('div').classes('bite-flt-row'):
                                                    ui.label(t('星星數', 'Stars')).classes('bite-flt-key')
                                                    with ui.element('div').classes('bite-flt-opts'):
                                                        for r_v, r_l in ((0.0, t('不限', 'Any')), (4.0, '4.0+'), (4.5, '4.5+'), (4.8, '4.8+')):
                                                            el = ui.label(r_l).classes('bite-flt-opt is-active' if flt_draft['rating'] == r_v else 'bite-flt-opt').on('click', lambda _, v=r_v: _flt_pick('rating', v))
                                                            flt_refs['rating'][r_v] = el
                                                with ui.element('div').classes('bite-flt-row'):
                                                    ui.label(t('評論數', 'Reviews')).classes('bite-flt-key')
                                                    with ui.element('div').classes('bite-flt-opts'):
                                                        for c_v, c_l in ((0, t('不限', 'Any')), (100, '100+'), (500, '500+'), (1000, '1000+')):
                                                            el = ui.label(c_l).classes('bite-flt-opt is-active' if flt_draft['reviews'] == c_v else 'bite-flt-opt').on('click', lambda _, v=c_v: _flt_pick('reviews', v))
                                                            flt_refs['reviews'][c_v] = el
                                                with ui.element('div').classes('bite-flt-row'):
                                                    ui.label(t('價格', 'Price')).classes('bite-flt-key')
                                                    with ui.element('div').classes('bite-flt-opts'):
                                                        for p_v, p_l in (('', t('不限', 'Any')), ('low', '$200↓'), ('mid', '$200–500'), ('high', '$500↑')):
                                                            el = ui.label(p_l).classes('bite-flt-opt is-active' if flt_draft['price'] == p_v else 'bite-flt-opt').on('click', lambda _, v=p_v: _flt_pick('price', v))
                                                            flt_refs['price'][p_v] = el

                                                ui.element('div').classes('bite-flt-div')

                                                # 下半部：喜好標籤（無外框）
                                                with ui.element('div').classes('bite-flt-opts').style('gap:6px 4px'):
                                                    all_el = ui.label(t('全部', 'All')).classes('bite-flt-opt is-active' if flt_draft['tag'] == '' else 'bite-flt-opt').on('click', lambda _: _flt_pick('tag', ''))
                                                    flt_refs['tag'][''] = all_el
                                                    for tag in prefs:
                                                        t_el = ui.label(t_term(tag, lang)).classes('bite-flt-opt is-active' if flt_draft['tag'] == tag else 'bite-flt-opt').on('click', lambda _, v=tag: _flt_pick('tag', v))
                                                        flt_refs['tag'][tag] = t_el

                                                # 底部：左下「編輯篩選標籤」、右下純文字「取消」＋深綠「儲存」按鈕
                                                with ui.element('div').classes('bite-flt-foot'):
                                                    ui.label(t('編輯篩選標籤', 'Edit Tags')).classes('bite-flt-link').on('click', lambda _: (flt_menu.close(), open_profile_editor()))
                                                    with ui.row().classes('items-center gap-2 no-wrap'):
                                                        ui.label(t('取消', 'Cancel')).classes('bite-flt-cancel').on('click', lambda _: _flt_cancel())
                                                        ui.button(t('儲存', 'Save'), color=None, on_click=_flt_save).props('unelevated dense no-caps size=sm').style('background:#14513f;color:#fff;border-radius:999px;padding:0 14px;font-weight:700')
                                    rec_sub_label = ui.label('').classes('bite-hub-sec-sub')
                        with ui.element('div').classes('bite-dist-row'):
                            with ui.element('div').classes('bite-dist-box'):
                                for t_idx, (_, _, short_lbl) in enumerate(REC_DISTANCE_LEVELS):
                                    lbl = ui.label(short_lbl).classes('bite-dist-num active' if t_idx == cur_idx else 'bite-dist-num').style('padding:3px 6px;flex:none' if t_idx == 0 else '').on('click', lambda _, idx=t_idx: select_dist_tick(idx))
                                    tick_labels.append(lbl)
                            rec_rand_btn = ui.label(t('隨機', 'Random')).classes(
                                'bite-rand-box is-on' if state.get('rec_dist_random') else 'bite-rand-box'
                            ).on('click', toggle_rec_dist_random).tooltip(
                                t('開啟：距離隨機／關閉：由近到遠', 'On: Random / Off: Nearest first')
                            )
                        rec_cards_box = ui.column().classes('w-full gap-0')
                        render_rec_cards()

                elif mode == 'other_districts':
                    _, other_dists = nearby_districts(loc['lat'], loc['lng'], max_meters=3000)
                    all_sorted_dists = sorted(other_dists, key=lambda item: float(item.get('distance_m', 0)))
                    with ui.element('div').classes('bite-slide-page'):
                        with ui.row().classes('items-center justify-between w-full q-mb-sm no-wrap'):
                            with ui.row().classes('items-center gap-1 no-wrap'):
                                ui.button(icon='arrow_back', on_click=lambda: set_find_mode('hub')).props('flat round dense').style('color:#14513f').tooltip(t('返回', 'Back'))
                                ui.label(t('其他距離的餐廳', 'Other Distances')).style('font-size:16px;font-weight:700;color:#172e29')
                            ui.label(t(f"共 {len(all_sorted_dists)} 區・由近到遠", f"{len(all_sorted_dists)} areas · Nearest")).style('font-size:11.5px;color:#75817c;font-weight:600')

                        if not all_sorted_dists:
                            ui.label(t('目前所有熱門商圈與夜市都在 3 公里內囉！', 'All featured districts are already within 3 km!')).classes('bite-empty w-full')
                        else:
                            with ui.element('div').classes('bite-district-grid'):
                                for d in all_sorted_dists:
                                    d_dist = format_distance_i18n(d['distance_m'], lang)
                                    d_photo = ((d.get('places') or [{}])[0].get('photo_url') or (d.get('places') or [{}])[0].get('thumb_url') or '')
                                    with ui.element('div').classes('bite-district-card').on('click', lambda _, did=d['id']: open_district(did)):
                                        if d_photo:
                                            ui.element('div').classes('bite-district-bg').style(f"background-image:url('{d_photo}')")
                                            ui.element('div').classes('bite-district-fade')
                                        with ui.element('div').classes('bite-district-body'):
                                            with ui.row().classes('items-center justify-between w-full no-wrap'):
                                                ui.label(t_district_field(d, 'name', lang)).style('font-size:15px;font-weight:800;color:#ffffff;text-shadow:0 1px 5px rgba(0,0,0,.55);white-space:nowrap;overflow:hidden;text-overflow:ellipsis')
                                                ui.label(d_dist if lang == 'en' else f"距離 {d_dist}").classes('bite-district-dist')
                                            with ui.row().classes('items-center justify-between w-full no-wrap'):
                                                with ui.row().classes('items-center gap-1 no-wrap'):
                                                    ui.label(f"★ {d.get('rating', '4.6')}").classes('bite-district-star')
                                                    if d.get('rank_label'):
                                                        ui.label(f"🏆 {t_district_field(d, 'rank_label', lang)}").classes('bite-district-rank')
                                                ui.label(t(f"共 {len(d['places'])} 家 ›", f"{len(d['places'])} spots ›")).style('font-size:12px;font-weight:700;color:#57665f;flex:none')

                elif mode == 'district':
                    district = next((d for d in FOOD_DISTRICTS if d['id'] == state['active_district']), FOOD_DISTRICTS[0])
                    dist_m = haversine_meters(loc['lat'], loc['lng'], district['lat'], district['lng'])
                    dist_text = format_distance_i18n(dist_m, lang)
                    with ui.row().classes('items-center justify-between w-full q-mb-sm no-wrap'):
                        ui.button(t('返回找吃的', 'Back to Explore'), icon='arrow_back', on_click=lambda: set_find_mode('hub')).props('flat dense no-caps').style('color:#14513f;font-weight:700')
                        ui.button(t('在地圖看此商圈', 'View on Map'), icon='map', on_click=lambda d=district: open_district_on_map(d)).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:999px;padding:0 14px')
                    with ui.element('div').classes('bite-district-banner'):
                        with ui.row().classes('items-center justify-between w-full no-wrap'):
                            ui.label(t_district_field(district, 'name', lang)).style('font-size:21px;font-weight:700')
                            ui.label(f"📍 {dist_text}" if lang == 'en' else f"📍 距離 {dist_text}").style('font-size:12px;font-weight:700;background:rgba(255,255,255,.2);padding:3px 10px;border-radius:999px')
                        with ui.row().classes('items-center gap-2 q-mt-xs'):
                            ui.label(f"★ {district.get('rating', '4.6')}").style('font-size:12px;font-weight:700;color:#d8f16a')
                            if district.get('rank_label'):
                                ui.label(f"🏆 {t_district_field(district, 'rank_label', lang)}").style('font-size:11px;font-weight:700;background:rgba(255,255,255,.18);padding:2px 8px;border-radius:999px')
                            ui.label(t(f"共 {len(district['places'])} 家精選美食", f"{len(district['places'])} curated spots")).style('font-size:11px;opacity:.88')
                        ui.label(t_district_field(district, 'summary', lang)).style('font-size:13px;opacity:.92;margin-top:8px;line-height:1.5')

                    with ui.element('div').classes('bite-hscroll').style('margin-bottom:10px'):
                        for k_key, k_label in (
                            ('all', t('全部熱門', 'All Picks')),
                            ('restaurant', t('🍜 正餐・小吃', '🍜 Eats & Snacks')),
                            ('drink', t('🧋 飲料・甜點', '🧋 Drinks & Sweets')),
                            ('cafe', t('☕ 咖啡館', '☕ Cafes')),
                            ('bar', t('🍸 酒吧', '🍸 Bars')),
                        ):
                            k_cls = 'bite-msg-chip active' if state['district_kind_filter'] == k_key else 'bite-msg-chip'
                            ui.button(k_label, on_click=lambda k=k_key: set_district_kind_filter(k)).props('flat dense no-caps').classes(k_cls)

                    filtered_spots = [
                        p for p in district['places']
                        if state['district_kind_filter'] == 'all' or p.get('kind') == state['district_kind_filter']
                    ]
                    if not filtered_spots:
                        ui.label(t('此分類目前沒有示範店家，試試點選「全部熱門」。', 'No demo spots in this category yet—try "All Picks".')).classes('bite-empty w-full')
                    else:
                        with ui.element('div').classes('bite-rec-grid'):
                            for p in filtered_spots:
                                is_saved = p['id'] in state['saved_places']
                                p_dist = format_distance_i18n(haversine_meters(loc['lat'], loc['lng'], float(p['lat']), float(p['lng'])), lang)
                                with ui.element('article').classes('bite-rec-card').on('click', lambda _, place=p: open_place_detail(place)):
                                    with ui.element('div').classes('bite-rec-media'):
                                        ui.image(p.get('photo_url') or p.get('thumb_url', ''))
                                        if p.get('hot'):
                                            ui.label(f"🔥 {t_term(p['hot'], lang)}").classes('bite-hot-pill')
                                        ui.label(f"📍 {p_dist}").classes('bite-rec-dist')
                                        ui.button(
                                            icon='star' if is_saved else 'star_border',
                                            on_click=lambda _, place=p: toggle_saved_place(place['id'], extra_place=place),
                                        ).props('flat round dense size=sm').classes('bite-rec-save').style('color:#d98a00' if is_saved else 'color:#6b7a73').on('click.stop', lambda: None)
                                    with ui.element('div').classes('bite-rec-body'):
                                        ui.label(t_place_name(p, lang)).style('font-size:14px;font-weight:700;color:#172e29;white-space:nowrap;overflow:hidden;text-overflow:ellipsis')
                                        rev_txt = f" ({p['reviews']})" if p.get('reviews') else ''
                                        ui.label(f"★ {p.get('rating', '4.6')}{rev_txt} · {p.get('price', '')}" if lang == 'en' else f"★ {p.get('rating', '4.6')}{rev_txt}・{p.get('price', '')}").style('font-size:11px;color:#57665f')
                                        ui.label(t_place_category(p, lang)).classes('bite-rec-tag')

                elif mode == 'itinerary':
                    with ui.row().classes('items-center justify-between w-full q-mb-sm'):
                        ui.button(t('返回找吃的', 'Back to Explore'), icon='arrow_back', on_click=lambda: set_find_mode('hub')).props('flat dense no-caps').style('color:#14513f;font-weight:700')
                        ui.button(t('展開地圖查詢', 'Open Map'), icon='map', on_click=lambda: set_find_mode('map')).props('outline dense no-caps').style('border-radius:999px;color:#14513f')
                    with ui.column().classes('gap-0'):
                        ui.label(t('把一餐，走成一段路。', 'Turn a meal into a food walk.')).classes('bite-section-title')
                        ui.label(t('不只找餐廳，也把時間、心情和移動距離一起放進來。', 'Match your craving with your schedule, mood, and walking distance.')).classes('bite-section-sub')
                    with ui.element('div').classes('bite-action'):
                        ui.label(t('快速描述你的今天', "Tell us today's vibe")).style('font-weight:700;font-size:15px')
                        ui.label(t(
                            '例：現在中午，我在公館，今晚想一個人去信義區的酒吧喝酒。',
                            "e.g., It's noon in Gongguan, and tonight I want a chill solo cocktail in Xinyi.",
                        )).style('font-size:12px;color:#75817c;line-height:1.7;margin:8px 0 12px')
                        ui.button(t('開始規劃', 'Plan My Route'),icon='auto_awesome',on_click=lambda: plan_dialog.open()).props('unelevated no-caps').style('background:#1d6b52;color:white')
                    for place in (state['places'] or PLACES):
                        with ui.row().classes('bite-event items-center w-full'):
                            ui.image(place.get('thumb_url') or place.get('photo_url', '')).style('width:74px;height:74px;object-fit:cover;border-radius:12px')
                            with ui.column().classes('gap-1 col'):
                                ui.label(t_place_name(place, lang)).style('font-weight:700')
                                ui.label(f"★ {place['rating']} · {t_place_category(place, lang)} · {place['price']}" if lang == 'en' else f"★ {place['rating']}・{place['category']}・{place['price']}").style('font-size:11px;color:#75817c')
                            ui.button(icon='near_me',on_click=lambda place=place: show_place(place)).props('flat round')
            elif view == 'events':
                filters = state['event_filters']
                events_list_box = None
                search_apply_btn_ref = {'btn': None}

                def _resolve_event_member(pid: str, fallback_name: str, cur_lang_code: str) -> tuple[str, str]:
                    if pid == 'me':
                        own_name = state['profile']['name']
                        return own_name[:1], t_profile_name('me', own_name, cur_lang_code)
                    prof = HOST_PROFILES.get(pid)
                    if prof:
                        return prof['avatar'], t_profile_name(pid, prof['name'], cur_lang_code)
                    clean = fallback_name or '飯友'
                    return clean[:1], t_profile_name(pid, clean, cur_lang_code)

                def compute_filtered_events():
                    sel_foods = set(filters.get('foods') or [])
                    sel_purposes = set(filters.get('purposes') or [])
                    sel_budget = filters.get('budget') or '不限'
                    q = (state.get('event_search') or '').lower()
                    matched = []
                    for ev in state['events']:
                        if ev['id'] in state['reported_events']:
                            continue
                        if state.get('event_show_starred') and ev['id'] not in state['starred_events']:
                            continue
                        ev_foods = ev.get('foods') or ([ev['food']] if ev.get('food') else [])
                        ev_purposes = ev.get('purposes') or ([ev['purpose']] if ev.get('purpose') else [])
                        if q:
                            hay_parts = [
                                ev.get('title', ''),
                                t_event_field(ev, 'title', 'en'),
                                ev.get('place', ''),
                                t_event_field(ev, 'place', 'en'),
                                *ev_foods,
                                *(t_term(f, 'en') for f in ev_foods),
                                *ev_purposes,
                                *(t_term(p, 'en') for p in ev_purposes),
                            ]
                            if ev.get('anonymous'):
                                hay_parts.append('匿名 匿名飯局 匿名局 anonymous')
                            else:
                                hay_parts.extend([
                                    '公開 公開飯局 公開名單 public',
                                    ev.get('host', ''),
                                    t_profile_name(ev.get('host_id'), ev.get('host', ''), 'en'),
                                ])
                                for pid in ev.get('participants') or []:
                                    _, zh_name = _resolve_event_member(pid, '', 'zh')
                                    _, en_name = _resolve_event_member(pid, '', 'en')
                                    hay_parts.extend([zh_name, en_name])
                            if q not in ' '.join(hay_parts).lower():
                                continue
                        if sel_foods and not (sel_foods & set(ev_foods)):
                            continue
                        if sel_purposes and not (sel_purposes & set(ev_purposes)):
                            continue
                        if sel_budget != '不限' and ev.get('budget') != sel_budget:
                            continue
                        matched.append(ev)
                    return matched

                def render_event_cards():
                    filtered_events = compute_filtered_events()
                    if search_apply_btn_ref['btn'] is not None:
                        search_apply_btn_ref['btn'].set_text(
                            t(f"查看符合的飯局（{len(filtered_events)}）", f"Show {len(filtered_events)} Meetups")
                        )
                    if events_list_box is None:
                        return
                    events_list_box.clear()
                    with events_list_box:
                        if not filtered_events:
                            if state.get('event_show_starred'):
                                ui.label(t('還沒有加入規劃的飯局，按卡片右上角的圖示先加入規劃吧！', 'No planned meetups yet—tap the icon at the top-right of a card to add it.')).classes('bite-empty w-full')
                                return
                            ui.label(t('沒有符合條件的飯局，試試其他篩選。', 'No meetups match your filters yet—try widening them.')).classes('bite-empty w-full')
                            return
                        for event in filtered_events:
                            ev_foods = event.get('foods') or ([event['food']] if event.get('food') else ['不限'])
                            ev_purposes = event.get('purposes') or ([event['purpose']] if event.get('purpose') else ['找飯友'])
                            host_id = event.get('host_id', 'me')
                            participants = list(event.get('participants') or [])
                            is_anon = bool(event.get('anonymous'))
                            total_people = 1 + len(participants)
                            event['people'] = total_people
                            limit_num = int(event.get('limit', 4))
                            remaining = max(0, limit_num - total_people)
                            is_joined = event['id'] in state['joined']
                            host_avatar, host_display = _resolve_event_member(host_id, event.get('host', ''), lang)
                            is_starred = event['id'] in state['starred_events']
                            with ui.element('article').classes('bite-event w-full'):
                                with ui.row().classes('items-start justify-between w-full gap-2 no-wrap'):
                                    with ui.column().classes('gap-1 col').style('min-width:0'):
                                        with ui.row().classes('items-center gap-2 flex-wrap'):
                                            ui.label(t_event_field(event, 'title', lang)).style('font-size:16px;font-weight:700;color:#172e29')
                                            if is_anon:
                                                ui.label(t('匿名飯局', 'Anonymous')).classes('bite-vis-badge is-anon')
                                            else:
                                                ui.label(t('公開飯局', 'Public')).classes('bite-vis-badge is-public')
                                        ui.label(f"📍 {t_event_field(event, 'place', lang)}").style('font-size:12px;color:#586b61')
                                        ui.label(
                                            f"🕒 {t_term(event['time'], lang)}  👥 {total_people}/{limit_num} going"
                                            if lang == 'en'
                                            else f"🕒 {event['time']}　👥 {total_people}/{limit_num} 人"
                                        ).style('font-size:12px;color:#75817c')
                                        ev_stops = event.get('stops') or []
                                        if len(ev_stops) >= 2:
                                            with ui.element('div').classes('bite-event-route'):
                                                ui.label(t('① 主餐', '① Main')).style('font-weight:700;color:#14513f')
                                                ui.label(ev_stops[0]['name'])
                                                ui.label('→').style('color:#8a9b94;font-weight:700')
                                                ui.label(t('② 續攤', '② After')).style('font-weight:700;color:#14513f')
                                                ui.label(ev_stops[1]['name'])
                                        elif len(ev_stops) == 1:
                                            ui.label(t('🍽️ 單站主局（1 個行程）', '🍽️ Single-Stop Meetup (1 spot)')).style('font-size:11px;color:#527063;font-weight:600')
                                    # 右上角：加入規劃（白紙＋左上鉛筆 icon）＋ ⋮ 更多（檢舉／私訊發起人）
                                    with ui.row().classes('items-center gap-0 no-wrap').style('flex:none;margin:-6px -8px 0 0'):
                                        with ui.element('div').classes(
                                            'bite-card-plan-btn is-added' if is_starred else 'bite-card-plan-btn'
                                        ).on('click', lambda _, event=event: toggle_event_star(event)).tooltip(
                                            t('移出規劃', 'Remove from plan') if is_starred else t('加入規劃', 'Add to plan')
                                        ):
                                            ui.html(PLAN_PAPER_SVG, sanitize=False)
                                        with ui.button(icon='more_vert').props('flat round dense').style('color:#5c6d66'):
                                            with ui.menu().props('anchor="bottom right" self="top right"'):
                                                if host_id != 'me':
                                                    ui.menu_item(t('私訊發起人', 'Message Host'), on_click=lambda event=event: dm_event_host(event))
                                                ui.menu_item(t('檢舉這場飯局', 'Report Meetup'), on_click=lambda event=event: open_event_report(event)).style('color:#c0392b')
                                # 標籤集中成一行：目的｜類型｜預算，避免散落各處
                                sep = '・'
                                budget_txt = t_term(event.get('budget', '未設定'), lang)
                                tag_parts = [
                                    sep.join(t_term(p, lang) for p in ev_purposes),
                                    sep.join(t_term(f, lang) for f in ev_foods),
                                    f"{budget_txt} / person" if lang == 'en' else f"每人 {budget_txt}",
                                ]
                                ui.label('　｜　'.join(p for p in tag_parts if p)).style(
                                    'font-size:11.5px;color:#4a5d55;background:#f3f7f4;border-radius:8px;padding:5px 9px;margin-top:8px;width:100%;line-height:1.5'
                                )
                                if event.get('note'):
                                    ui.label(
                                        t(f"備註：{event['note']}", f"Note: {event['note']}")
                                    ).style('font-size:12px;color:#4a5d55;background:#f6f9f7;border-radius:8px;padding:6px 9px;margin-top:8px;line-height:1.45;width:100%')

                                # 成員頭像：重疊排列露出半截；≤3 人全顯示，>3 人顯示 2 個頭像＋黑色「+N」，點擊向上展開完整名單
                                members = []  # (key, avatar, name, role, css)
                                if is_anon:
                                    members.append(('anon', '🎭', t('匿名局主', 'Anon Host'), t('局主', 'Host'), 'is-anon'))
                                    for idx_p, pid in enumerate(participants, start=1):
                                        if pid == 'me':
                                            members.append(('anon', '🎭', t('你（匿名中）', 'You (Anon)'), t('你', 'You'), 'is-me'))
                                        else:
                                            members.append(('anon', '👤', t(f'匿名飯友 #{idx_p}', f'Anon Guest #{idx_p}'), '', 'is-anon'))
                                else:
                                    members.append((host_id, host_avatar, host_display, t('局主', 'Host'), 'is-me' if host_id == 'me' else 'is-host'))
                                    for pid in participants:
                                        if pid == host_id:
                                            continue
                                        p_avatar, p_display = _resolve_event_member(pid, '', lang)
                                        members.append((pid, p_avatar, p_display, t('你', 'You') if pid == 'me' else '', 'is-me' if pid == 'me' else ''))

                                def _on_member_click(pid):
                                    if pid == 'anon':
                                        notify(t('此為匿名飯局，發起人設定隱藏成員真實身分', 'Anonymous meetup: host chose to hide guest identities.'))
                                    else:
                                        show_host_profile(pid)

                                shown = members if len(members) <= 3 else members[:2]
                                extra = len(members) - len(shown)
                                seat_txt = (
                                    t(f'還缺 {remaining} 位', f'{remaining} left') if remaining > 0 else t('已額滿', 'Full')
                                )

                                with ui.row().classes('items-center justify-between w-full q-mt-sm no-wrap gap-2'):
                                    with ui.row().classes('items-center gap-2 no-wrap').style('min-width:0'):
                                        with ui.element('div').classes('bite-ava-stack'):
                                            for _k, m_av, _n, _r, m_css in shown:
                                                ui.label(m_av).classes(f'bite-ava {m_css}')
                                            if extra > 0:
                                                ui.label(f'+{extra}').classes('bite-ava is-more')
                                            with ui.menu().props('anchor="top left" self="bottom left" :offset="[0, 6]"'):
                                                ui.label(
                                                    t(f'已報名成員（{len(members)}/{limit_num}）', f'Who’s Going ({len(members)}/{limit_num})')
                                                ).style('font-size:11px;font-weight:700;color:#75817c;padding:8px 12px 4px')
                                                for m_key, m_av, m_name, m_role, m_css in members:
                                                    with ui.element('div').classes('bite-member-row').on('click', lambda _, k=m_key: _on_member_click(k)):
                                                        ui.label(m_av).classes(f'bite-ava {m_css}')
                                                        ui.label(m_name).style('font-size:13px;font-weight:600;color:#1c2d27')
                                                        if m_role:
                                                            ui.label(m_role).classes('bite-role-pill' + (' is-me' if m_css == 'is-me' else ' is-anon' if m_css == 'is-anon' else ''))
                                        ui.label(
                                            t(f'{len(members)}/{limit_num} 人・{seat_txt}', f'{len(members)}/{limit_num} · {seat_txt}')
                                        ).style('font-size:11.5px;color:#75817c;white-space:nowrap')
                                    if host_id == 'me':
                                        ui.button(t('你是局主', 'Hosting'), on_click=lambda event=event: join_event(event)).props('flat dense no-caps').style('background:#eef4f0;color:#14513f;border-radius:10px;padding:0 12px;font-weight:700;flex:none')
                                    elif is_joined:
                                        ui.button(t('已報名・取消', 'Joined · Leave'), on_click=lambda event=event: join_event(event)).props('outline dense no-caps').style('border-radius:10px;padding:0 12px;color:#14513f;font-weight:700;flex:none')
                                    elif remaining == 0:
                                        ui.button(t('已額滿', 'Full')).props('unelevated dense no-caps disable').style('border-radius:10px;padding:0 12px;flex:none')
                                    else:
                                        ui.button(
                                            t('匿名報名', 'Join Anon') if is_anon else t('我也想去', 'Count Me In'),
                                            on_click=lambda event=event: join_event(event),
                                        ).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:10px;padding:0 14px;font-weight:700;flex:none')

                def on_event_filter_change(key, value):
                    filters[key] = list(value or []) if key in ('foods', 'purposes') else (value or '不限')
                    render_event_cards()

                if state.get('event_solo_open'):
                    SOLO_VIBES = (
                        ('afternoon', '☕', '午後放空', 'Quiet Afternoon'),
                        ('latenight', '🌙', '深夜一人食', 'Late-Night Solo'),
                        ('nightmarket', '🏮', '夜市散步', 'Night Market'),
                        ('weekend', '🌿', '週末小出走', 'Weekend Escape'),
                    )
                    solo_origin_opts = {'current': t(f"目前定位（{state['user_loc']['label']}）", f"Current ({t_term(state['user_loc']['label'], lang)})")}
                    for loc_opt in DEMO_LOCATIONS:
                        solo_origin_opts[loc_opt['id']] = t_term(loc_opt['label'], lang)

                    if state['solo_origin_id'] == 'current':
                        orig_lat = float(state['user_loc']['lat'])
                        orig_lng = float(state['user_loc']['lng'])
                        orig_lbl = (
                            describe_gps_area(orig_lat, orig_lng, lang)
                            if state['user_loc'].get('source') == 'gps'
                            else t_term(state['user_loc']['label'], lang)
                        )
                    else:
                        chosen_loc = next((x for x in DEMO_LOCATIONS if x['id'] == state['solo_origin_id']), DEMO_LOCATIONS[0])
                        orig_lat = float(chosen_loc['lat'])
                        orig_lng = float(chosen_loc['lng'])
                        orig_lbl = t_term(chosen_loc['label'], lang)

                    cur_vibe_meta = next((v for v in SOLO_VIBES if v[0] == state['solo_vibe']), SOLO_VIBES[0])
                    vibe_title = cur_vibe_meta[3] if lang == 'en' else cur_vibe_meta[2]
                    solo_route_box_ref = {'box': None}
                    solo_prio_refs = {}

                    def _compute_solo_route():
                        return plan_solo_route(
                            origin_lat=orig_lat,
                            origin_lng=orig_lng,
                            origin_label=orig_lbl,
                            profile=state['profile'],
                            vibe=state['solo_vibe'],
                            budget_key=state['solo_budget'],
                            duration_key=state['solo_duration'],
                            max_km=state['solo_max_km'],
                            sort_priority=state['solo_priority'],
                            priorities=state['solo_priorities'],
                            commute_modes=state['solo_commutes'],
                            start_time=state['solo_start_time'],
                            end_time=state['solo_end_time'],
                            include_features=state['solo_features'],
                            custom_prompt=state['solo_prompt'],
                            exclude_ids=state['solo_exclude_ids'],
                            extra_places=state['places'],
                            lang=lang,
                            seed=state['solo_seed'],
                        )

                    def _solo_set_time_window_local(win_key):
                        if not win_key or win_key == 'flexible':
                            state['solo_start_time'] = 'flexible'
                            state['solo_end_time'] = ''
                        elif '-' in win_key:
                            s_t, e_t = win_key.split('-', 1)
                            state['solo_start_time'] = s_t
                            state['solo_end_time'] = e_t
                        _render_solo_route_box()

                    def _solo_toggle_prio_local(prio_key):
                        cur = list(state.get('solo_priorities') or [])
                        if prio_key in cur:
                            if len(cur) > 1:
                                cur.remove(prio_key)
                        else:
                            cur.append(prio_key)
                        state['solo_priorities'] = cur or ['balanced']
                        active_set = set(state['solo_priorities'])
                        for pk_i, el_i in solo_prio_refs.items():
                            el_i.classes(replace='bite-prio-tile active' if pk_i in active_set else 'bite-prio-tile')
                        _render_solo_route_box()

                    start_opts = {
                        'flexible': t('隨性出發', 'Flexible'),
                        '12:00': '12:00',
                        '14:00': '14:00',
                        '16:00': '16:00',
                        '18:00': '18:00',
                        '20:00': '20:00',
                    }
                    end_opts = {
                        '': t('不限結束', 'Open end'),
                        '17:00': '17:00',
                        '19:00': '19:00',
                        '21:00': '21:00',
                        '22:00': '22:00',
                        '23:30': '23:30',
                    }

                    solo_wrap_cls = 'bite-slide-page' if state.pop('solo_just_opened', False) else 'w-full'
                    with ui.element('div').classes(solo_wrap_cls):
                        # 雙模式切換：自訂條件 vs AI 編排（深綠底強制白字）
                        with ui.row().classes('bite-find-tabs w-full'):
                            for mk, m_lbl in (('custom', t('自訂條件', 'Custom')), ('ai', t('AI 編排', 'AI Plan'))):
                                is_act = state['solo_mode'] == mk
                                ui.button(
                                    m_lbl,
                                    color=None,
                                    on_click=lambda mk=mk: set_solo_mode(mk),
                                ).props('flat dense no-caps').classes('is-active' if is_act else 'is-inactive').style(
                                    'width:100%;background:#14513f;color:#ffffff' if is_act else 'width:100%;background:transparent;color:#51615b'
                                )

                        if state['solo_mode'] == 'ai':
                            # AI 安排輸入欄置於最上方，下方緊接自動定位、空閒時段與順路特點
                            with ui.element('section').classes('bite-event w-full').style('padding:12px;margin-bottom:10px'):
                                with ui.row().classes('items-center gap-2 w-full q-mb-sm no-wrap'):
                                    ai_prompt_in = ui.input(
                                        value=state['solo_prompt'],
                                        placeholder=t('告訴 AI：例「今天兩點到十點有空，想逛商場吃麵」…', 'Ask AI: e.g. "Free 2–10 PM, want coffee & a mall walk"…'),
                                    ).props('rounded outlined dense clearable').classes('col')
                                    ai_prompt_in.on('keydown.enter', lambda inp=ai_prompt_in: run_solo_ai_input(inp.value))
                                    ui.button(t('AI 編排', 'AI Plan'), on_click=lambda inp=ai_prompt_in: run_solo_ai_input(inp.value)).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:999px;padding:0 14px;height:36px;flex:none;font-weight:700')

                                with ui.row().classes('items-center justify-between w-full q-mb-sm no-wrap').style('background:#eef5f0;padding:7px 10px;border-radius:11px'):
                                    with ui.row().classes('items-center gap-2 no-wrap').style('min-width:0'):
                                        ui.icon('my_location', size='16px').style('color:#14513f;flex:none')
                                        if state.get('solo_locating'):
                                            loc_status = t('正在自動定位你目前的位置…', 'Auto-locating your position…')
                                        elif state.get('solo_gps_ready') and state['solo_origin_id'] == 'current':
                                            loc_status = t(f"已自動定位：{orig_lbl}", f"Auto-located: {orig_lbl}")
                                        else:
                                            loc_status = t(f"目前位置：{orig_lbl}", f"Current area: {orig_lbl}")
                                        ui.label(loc_status).style('font-size:12px;font-weight:700;color:#14513f;white-space:nowrap;overflow:hidden;text-overflow:ellipsis')
                                    ui.button(
                                        t('重新定位', 'Locate'),
                                        icon='gps_fixed',
                                        on_click=lambda: auto_locate_for_solo(show_toast=True),
                                    ).props('flat dense no-caps size=xs').style('color:#14513f;font-weight:700;flex:none')

                                with ui.column().classes('w-full gap-2'):
                                    with ui.row().classes('w-full gap-2 items-center no-wrap'):
                                        ui.select(start_opts, value=state['solo_start_time'], label=t('開始時間', 'From'), on_change=lambda e: (state.__setitem__('solo_start_time', e.value), _render_solo_route_box())).props('outlined dense options-dense').classes('col')
                                        ui.label('→').style('color:#75817c;font-weight:700')
                                        ui.select(end_opts, value=state['solo_end_time'], label=t('結束時間', 'Until'), on_change=lambda e: (state.__setitem__('solo_end_time', e.value), _render_solo_route_box())).props('outlined dense options-dense').classes('col')

                        else:
                            # 詳細自訂模式：AI 搜尋安排置頂 → 自動定位 → 4 格條件（起訖時段／預算／距離／通勤複選）→ 4 格平均分散排序優先（可複選）
                            time_window_opts = {
                                '14:00-22:00': '14:00 – 22:00',
                                '12:00-18:00': '12:00 – 18:00',
                                '14:00-19:00': '14:00 – 19:00',
                                '16:00-21:00': '16:00 – 21:00',
                                '18:00-22:00': '18:00 – 22:00',
                                '20:00-23:30': '20:00 – 23:30',
                                'flexible': t('隨性不限', 'Flexible'),
                            }
                            cur_win = (
                                f"{state['solo_start_time']}-{state['solo_end_time']}"
                                if state['solo_start_time'] != 'flexible' and state.get('solo_end_time')
                                else 'flexible'
                            )
                            if cur_win not in time_window_opts:
                                time_window_opts[cur_win] = cur_win.replace('-', ' – ')

                            budget_opts = {
                                'under_350': t('$350 以下', 'Under NT$350'),
                                '350_650': t('$350–650', 'NT$350–650'),
                                '650_1100': t('$650–1,100', 'NT$650–1,100'),
                                'unlimited': t('不限預算', 'Flexible'),
                            }
                            dist_opts = {
                                2.0: t('2 公里內', '≤ 2 km'),
                                4.0: t('4 公里內', '≤ 4 km'),
                                7.0: t('7 公里內', '≤ 7 km'),
                                None: t('不限距離', 'Any'),
                            }
                            commute_opts = {
                                'walk': t('🚶 步行', '🚶 Walk'),
                                'mrt': t('🚇 捷運', '🚇 MRT'),
                                'bus': t('🚌 公車', '🚌 Bus'),
                                'bike': t('🚲 YouBike', '🚲 Bike'),
                                'scooter': t('🛵 機車', '🛵 Scooter'),
                                'car': t('🚗 開車／計程車', '🚗 Car / Taxi'),
                            }
                            prio_tiles = (
                                ('balanced', '✨', t('綜合平衡', 'Balanced')),
                                ('truth', '🛡️', t('真實評價', 'Verified')),
                                ('distance', '📍', t('距離順路', 'Nearest')),
                                ('habits', '💚', t('個人習慣', 'Habits')),
                            )

                            with ui.element('section').classes('bite-event w-full').style('padding:13px;margin-bottom:10px'):
                                with ui.row().classes('items-center gap-2 w-full q-mb-sm no-wrap'):
                                    custom_note_in = ui.input(
                                        value=state['solo_prompt'],
                                        placeholder=t('告訴 AI 你的想法（例：想安靜看書、不要排隊太久）…', 'Notes for AI (e.g. quiet seating, no long lines)…'),
                                    ).props('rounded outlined dense clearable').classes('col')
                                    custom_note_in.on('keydown.enter', lambda inp=custom_note_in: run_solo_ai_input(inp.value))
                                    ui.button(t('AI 編排', 'AI Plan'), on_click=lambda inp=custom_note_in: run_solo_ai_input(inp.value)).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:999px;padding:0 14px;height:36px;flex:none;font-weight:700')

                                with ui.row().classes('items-center justify-between w-full q-mb-sm no-wrap').style('background:#eef5f0;padding:7px 10px;border-radius:11px'):
                                    with ui.row().classes('items-center gap-2 no-wrap').style('min-width:0'):
                                        ui.icon('my_location', size='16px').style('color:#14513f;flex:none')
                                        ui.label(t(f"已自動定位：{orig_lbl}", f"Auto-located: {orig_lbl}") if state.get('solo_gps_ready') else t(f"目前位置：{orig_lbl}", f"Current area: {orig_lbl}")).style('font-size:12px;font-weight:700;color:#14513f;white-space:nowrap;overflow:hidden;text-overflow:ellipsis')
                                    ui.button(t('重新定位', 'Locate'), icon='gps_fixed', on_click=lambda: auto_locate_for_solo(show_toast=True)).props('flat dense no-caps size=xs').style('color:#14513f;font-weight:700;flex:none')

                                # 四格對稱條件：起訖時間（併成一格）／總預算／距離範圍／通勤方式（可複選）
                                with ui.column().classes('w-full gap-2'):
                                    with ui.row().classes('w-full gap-2 no-wrap'):
                                        ui.select(
                                            time_window_opts,
                                            value=cur_win,
                                            label=t('空閒時間', 'Time Window'),
                                            on_change=lambda e: _solo_set_time_window_local(e.value),
                                        ).props('outlined dense options-dense').classes('col')
                                        ui.select(
                                            budget_opts,
                                            value=state['solo_budget'],
                                            label=t('總預算', 'Budget'),
                                            on_change=lambda e: (state.__setitem__('solo_budget', e.value), state['solo_exclude_ids'].clear(), _render_solo_route_box()),
                                        ).props('outlined dense options-dense').classes('col')
                                    with ui.row().classes('w-full gap-2 no-wrap'):
                                        ui.select(
                                            dist_opts,
                                            value=state['solo_max_km'],
                                            label=t('距離範圍', 'Max Range'),
                                            on_change=lambda e: (state.__setitem__('solo_max_km', e.value), state['solo_exclude_ids'].clear(), _render_solo_route_box()),
                                        ).props('outlined dense options-dense').classes('col')
                                        ui.select(
                                            commute_opts,
                                            value=state['solo_commutes'],
                                            multiple=True,
                                            label=t('通勤方式（可複選）', 'Commute'),
                                            on_change=lambda e: (state.__setitem__('solo_commutes', list(e.value or ['walk'])), _render_solo_route_box()),
                                        ).props('outlined dense options-dense').classes('col')

                                # 四格平均分散的排序優先（可複選，原地切換不整頁刷新）
                                ui.label(t('排序優先（可複選）', 'Priority (Multi-select)')).style('font-size:11px;font-weight:700;color:#75817c;margin:10px 0 6px')
                                active_prios = set(state.get('solo_priorities') or ['balanced'])
                                with ui.element('div').classes('bite-prio-grid'):
                                    for pk, p_ico, p_lbl in prio_tiles:
                                        p_cls = 'bite-prio-tile active' if pk in active_prios else 'bite-prio-tile'
                                        tile_el = ui.element('div').classes(p_cls).on('click', lambda _, k=pk: _solo_toggle_prio_local(k))
                                        solo_prio_refs[pk] = tile_el
                                        with tile_el:
                                            ui.label(p_ico).style('font-size:14px;line-height:1.1')
                                            ui.label(p_lbl).style('font-size:11px;font-weight:700;line-height:1.2')

                            prof = state['profile']
                            habit_pills = [x for x in (prof.get('smoking'), prof.get('drinking'), *prof.get('foods', [])[:2], *prof.get('styles', [])[:2]) if x]
                            with ui.element('div').classes('bite-event w-full').style('padding:10px 12px;margin-bottom:10px'):
                                with ui.row().classes('items-center justify-between w-full no-wrap'):
                                    ui.label(t('🎯 已套用個人習慣', '🎯 Synced with Your Habits')).style('font-size:12px;font-weight:700;color:#172e29')
                                    ui.button(t('調整', 'Edit'), on_click=open_profile_editor).props('flat dense no-caps size=xs').style('color:#14513f;font-weight:700')
                                with ui.row().classes('flex-wrap gap-1 q-mt-xs'):
                                    for hp in habit_pills:
                                        ui.label(t_term(hp, lang)).classes('bite-tag')

                        solo_route_box = ui.column().classes('w-full gap-0')
                        solo_route_box_ref['box'] = solo_route_box

                        def _solo_regen_local(clear_excluded=False):
                            if clear_excluded:
                                state['solo_exclude_ids'] = set()
                            state['solo_removed_ids'] = set()
                            state['solo_expanded_stops'] = set()
                            state['solo_seed'] = int(state.get('solo_seed', 1)) + 1
                            notify(t('✨ AI 已依你的習慣與真實評價重新編排路線', '✨ AI refreshed your solo route with verified picks'), type='positive')
                            _render_solo_route_box()

                        def _solo_swap_local(place_id):
                            state['solo_exclude_ids'].add(place_id)
                            state['solo_removed_ids'].discard(place_id)
                            state['solo_expanded_stops'].discard(place_id)
                            notify(t('已更換為另一家高真實好評的順路地點', 'Swapped for another top verified spot nearby'), type='info')
                            _render_solo_route_box()

                        def _solo_remove_local(place_id):
                            state['solo_removed_ids'].add(place_id)
                            state['solo_expanded_stops'].discard(place_id)
                            notify(t('已從草稿移除此站點', 'Removed stop from your draft'), type='info')
                            _render_solo_route_box()

                        def _solo_restore_local():
                            state['solo_removed_ids'] = set()
                            notify(t('已復原草稿中的所有站點', 'Restored all removed stops'), type='positive')
                            _render_solo_route_box()

                        def _solo_detail_local(view_mode):
                            state['solo_detail_view'] = 'detailed' if view_mode == 'detailed' else 'compact'
                            state['solo_expanded_stops'] = set()
                            _render_solo_route_box()

                        def _solo_expand_local(place_id):
                            if place_id in state['solo_expanded_stops']:
                                state['solo_expanded_stops'].remove(place_id)
                            else:
                                state['solo_expanded_stops'].add(place_id)
                            _render_solo_route_box()

                        def _render_solo_route_box():
                            box = solo_route_box_ref['box']
                            if box is None:
                                return
                            route = _compute_solo_route()
                            stops = route['stops']
                            box.clear()
                            with box:
                                # 過濾掉使用者從草稿刪除的站點，並即時重算預算與地點數
                                visible_stops = [s for s in stops if s['place']['id'] not in state['solo_removed_ids']]
                                shown_cost = sum(s['review']['avg_cost'] for s in visible_stops)
                                shown_food = sum(1 for s in visible_stops if not s['is_feature'])
                                shown_highlights = []
                                for s in visible_stops:
                                    if s.get('feature_badge') and s['feature_badge'] not in shown_highlights:
                                        shown_highlights.append(s['feature_badge'])
                                shown_avg_truth = round(sum(s['review']['truth_score'] for s in visible_stops) / max(1, len(visible_stops))) if visible_stops else 0

                                # 精簡總覽卡片：清楚顯示「預估預算」＋「共幾個地點」＋途經特點標籤
                                with ui.element('div').classes('bite-district-banner').style('margin-bottom:10px;padding:13px 14px'):
                                    with ui.row().classes('items-center justify-between w-full no-wrap'):
                                        ui.label(f"📍 {orig_lbl} · {route['window_text']}").style('font-size:13px;font-weight:700;opacity:.92')
                                        ui.button(
                                            t('🔄 換一條', '🔄 Shuffle'),
                                            on_click=lambda: _solo_regen_local(False),
                                        ).props('flat dense no-caps size=xs').style('color:#d8f16a;font-weight:700')
                                    with ui.row().classes('items-baseline justify-between w-full q-mt-xs no-wrap'):
                                        with ui.column().classes('gap-0'):
                                            ui.label(t('預估預算', 'Est. Budget')).style('font-size:10px;opacity:.78')
                                            ui.label(f"~${shown_cost}").style('font-size:24px;font-weight:700;line-height:1.15')
                                        with ui.column().classes('gap-0 items-end'):
                                            ui.label(t('行程地點', 'Total Stops')).style('font-size:10px;opacity:.78')
                                            ui.label(
                                                t(f"共 {len(visible_stops)} 個地點", f"{len(visible_stops)} Stops")
                                            ).style('font-size:20px;font-weight:700;line-height:1.15')
                                    with ui.row().classes('items-center gap-1 flex-wrap q-mt-sm'):
                                        ui.label(t(f"🍽️ {shown_food} 個吃的", f"🍽️ {shown_food} Eats")).style('font-size:10px;font-weight:700;background:rgba(255,255,255,.18);padding:2px 8px;border-radius:999px')
                                        for hl in shown_highlights:
                                            ui.label(hl).style('font-size:10px;font-weight:700;background:rgba(216,241,106,.24);color:#efff9e;padding:2px 8px;border-radius:999px')
                                        if shown_avg_truth:
                                            ui.label(t(f"🛡️ {shown_avg_truth}% 真實好評", f"🛡️ {shown_avg_truth}% Verified")).style('font-size:10px;font-weight:700;background:rgba(255,255,255,.15);padding:2px 8px;border-radius:999px')

                                # 草稿檢視切換列（下拉選擇「簡略」或「詳細」＋復原已刪站點）
                                with ui.row().classes('items-center justify-between w-full q-mb-xs no-wrap'):
                                    with ui.row().classes('items-center gap-2 no-wrap'):
                                        ui.label(t('📋 行程草稿', '📋 Draft Route')).style('font-size:13px;font-weight:700;color:#172e29')
                                        if state['solo_removed_ids']:
                                            ui.button(t('↺ 復原已刪', '↺ Restore'), on_click=_solo_restore_local).props('flat dense no-caps size=xs').style('color:#14513f;font-weight:700')
                                    ui.select(
                                        {'compact': t('簡略', 'Compact'), 'detailed': t('詳細', 'Detailed')},
                                        value=state['solo_detail_view'],
                                        on_change=lambda e: _solo_detail_local(e.value),
                                    ).props('outlined dense options-dense').classes('bite-solo-view-select')

                                if not visible_stops:
                                    with ui.column().classes('bite-empty w-full items-center gap-2'):
                                        ui.label(t('草稿裡的地點都已清空囉！', 'All draft stops have been removed.'))
                                        ui.button(t('重新幫我排一條', 'Generate New Route'), on_click=lambda: _solo_regen_local(True)).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:999px;padding:0 14px')

                                # 逐站草稿清單（預設簡略一次看清 5 站：類型＋時間＋右側垃圾桶［刪除／更換］；可個別或下拉切換詳細）
                                for disp_idx, stop in enumerate(visible_stops, start=1):
                                    sp = stop['place']
                                    rev = stop['review']
                                    leg = stop['leg_from_prev']
                                    is_saved = sp['id'] in state['saved_places']
                                    is_expanded = (
                                        sp['id'] not in state['solo_expanded_stops']
                                        if state['solo_detail_view'] == 'detailed'
                                        else sp['id'] in state['solo_expanded_stops']
                                    )
                                    short_type = solo_stop_short_type(stop, lang)
                                    compact_time = stop['time_note'].split('（')[0].split(' (')[0]

                                    if is_expanded:
                                        ui.label(f"↓ {leg['label']}").classes('bite-leg-pill')

                                    with ui.element('article').classes('bite-solo-draft-card w-full'):
                                        # 簡略列（類型＋時間＋地點名＋展開箭頭＋垃圾桶刪除／更換）
                                        with ui.row().classes('items-center justify-between w-full gap-2 no-wrap'):
                                            with ui.row().classes('items-center gap-2 col no-wrap').style('min-width:0;cursor:pointer').on('click', lambda _, pid=sp['id']: _solo_expand_local(pid)):
                                                ui.label(f"0{disp_idx}").style('font-family:DM Serif Display,serif;font-size:16px;color:#14513f;font-weight:700;flex:none;width:22px')
                                                with ui.column().classes('gap-0 col').style('min-width:0'):
                                                    with ui.row().classes('items-center gap-2 no-wrap'):
                                                        ui.label(short_type).style('display:inline-flex;align-items:center;padding:2px 8px;border-radius:999px;background:#eef5f0;color:#14513f;font-size:11px;font-weight:700;flex:none')
                                                        ui.label(compact_time).style('font-size:11px;color:#57665f;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis')
                                                    ui.label(t_place_name(sp, lang)).style('font-size:13px;font-weight:700;color:#172e29;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px')
                                            with ui.row().classes('items-center gap-0 no-wrap').style('flex:none'):
                                                ui.button(
                                                    icon='expand_less' if is_expanded else 'expand_more',
                                                    on_click=lambda _, pid=sp['id']: _solo_expand_local(pid),
                                                ).props('flat round dense size=sm').style('color:#75817c').tooltip(t('收起詳情', 'Collapse') if is_expanded else t('展開詳情', 'Expand'))
                                                with ui.button(icon='delete_outline').props('flat round dense').classes('bite-solo-trash-btn').tooltip(t('刪除或更換此站', 'Remove or Swap')):
                                                    with ui.menu().props('anchor="bottom right" self="top right" :offset="[0, 4]"').classes('bite-layout-menu'):
                                                        with ui.menu_item(on_click=lambda pid=sp['id']: _solo_swap_local(pid)).style('border-radius:10px'):
                                                            with ui.row().classes('items-center gap-2 no-wrap'):
                                                                ui.icon('sync', size='16px').style('color:#14513f')
                                                                ui.label(t('更換其他地點', 'Swap for Another')).style('font-size:12px;font-weight:700;color:#172e29')
                                                        with ui.menu_item(on_click=lambda pid=sp['id']: _solo_remove_local(pid)).style('border-radius:10px'):
                                                            with ui.row().classes('items-center gap-2 no-wrap'):
                                                                ui.icon('delete_outline', size='16px').style('color:#c0392b')
                                                                ui.label(t('刪除此行程', 'Delete This Stop')).style('font-size:12px;font-weight:700;color:#c0392b')

                                        # 展開後的詳細內容（照片＋預算＋真實評價＋珍藏／地圖帶路）
                                        if is_expanded:
                                            ui.separator().classes('q-my-sm')
                                            with ui.row().classes('items-start gap-3 w-full no-wrap'):
                                                ui.image(sp.get('thumb_url') or sp.get('photo_url', '')).style('width:60px;height:60px;border-radius:11px;object-fit:cover;flex:none')
                                                with ui.column().classes('gap-1 col').style('min-width:0'):
                                                    with ui.row().classes('items-center justify-between w-full no-wrap'):
                                                        ui.label(stop['time_note']).style('font-size:11px;color:#57665f;font-weight:600')
                                                        cost_lbl = t('免費', 'Free') if rev['avg_cost'] == 0 else f"~${rev['avg_cost']}"
                                                        ui.label(cost_lbl).style('font-size:11px;font-weight:700;color:#14513f;flex:none')
                                                    ui.label(rev['solo_badge_en'] if lang == 'en' else rev['solo_badge_zh']).classes('bite-rec-tag')

                                            with ui.element('div').classes('bite-truth-box'):
                                                with ui.row().classes('items-center justify-between w-full no-wrap'):
                                                    ui.label(t(f"🛡️ 真實好評 {rev['truth_score']}%", f"🛡️ {rev['truth_score']}% Authentic")).classes('bite-truth-pill')
                                                    ui.label(
                                                        t(f"已過濾 {rev['filtered_ads']} 則業配／贈菜評", f"{rev['filtered_ads']} promo reviews filtered")
                                                    ).style('font-size:10px;color:#62756c;font-weight:600')
                                                ui.label(f"👍 {rev['pros_en'] if lang == 'en' else rev['pros_zh']}").style('font-size:11.5px;color:#172e29;line-height:1.45')
                                                ui.label(f"⚠️ {t('老實說：', 'Heads-up: ')}{rev['honest_en'] if lang == 'en' else rev['honest_zh']}").style('font-size:11px;color:#7d5a1c;line-height:1.45')

                                            with ui.row().classes('items-center justify-end gap-2 w-full q-mt-xs no-wrap'):
                                                ui.button(
                                                    t('★ 已珍藏', '★ Saved') if is_saved else t('☆ 珍藏', '☆ Save'),
                                                    on_click=lambda p=sp: toggle_saved_place(p['id'], extra_place=p),
                                                ).props('flat dense no-caps size=sm').style('color:#8a5600;font-weight:600' if is_saved else 'color:#57665f;font-weight:600')
                                                ui.button(
                                                    t('地圖帶路', 'Map'),
                                                    icon='near_me',
                                                    on_click=lambda p=sp: show_place(p),
                                                ).props('outline dense no-caps size=sm').style('border-radius:999px;color:#14513f;padding:0 10px')

                                # 獨旅延伸輕互動
                                first_spot_name = t_place_name(visible_stops[0]['place'], lang) if visible_stops else t('台北', 'Taipei')
                                with ui.row().classes('w-full gap-2 q-mt-sm no-wrap'):
                                    ui.button(
                                        t('✍️ 記錄這趟獨旅', '✍️ Log Solo Moment'),
                                        on_click=lambda vt=vibe_title, fn=first_spot_name: open_solo_moment_composer(vt, fn),
                                    ).props('unelevated dense no-caps').classes('col').style('background:#14513f;color:#fff;border-radius:12px;height:38px;font-weight:700')
                                    ui.button(
                                        t('🌿 開放 1 位安靜飯友', '🌿 +1 Quiet Buddy'),
                                        on_click=lambda vt=vibe_title: open_solo_buddy_meetup(vt),
                                    ).props('outline dense no-caps').classes('col').style('border-radius:12px;height:38px;color:#14513f;font-weight:700')

                        _render_solo_route_box()
                elif state.get('event_search_open'):
                    with ui.element('div').classes('bite-slide-page'):
                        with ui.element('div').classes('bite-thread-detail-bar'):
                            ui.button(t('返回', 'Back'), icon='arrow_back', on_click=close_event_search_page).props('flat dense no-caps').style('color:#14513f;font-weight:700')
                            ui.label(t('搜尋與篩選飯局', 'Search & Filter Meetups')).style('font-size:15px;font-weight:700;color:#172e29')
                            ui.button(t('重設', 'Reset'), on_click=reset_event_filters).props('flat dense no-caps size=sm').style('color:#75817c;font-weight:600')

                        # 最近搜尋紀錄
                        with ui.element('section').classes('bite-hub-sec'):
                            with ui.element('div').classes('bite-hub-sec-head'):
                                ui.label(t('🕒 最近搜尋', '🕒 Recent Searches')).classes('bite-hub-sec-title').style('font-size:14px')
                                if state['event_recent_searches']:
                                    ui.button(t('清空', 'Clear'), on_click=clear_event_recent_searches).props('flat dense no-caps size=sm').style('color:#75817c')
                            if not state['event_recent_searches']:
                                ui.label(t('還沒有搜尋紀錄，可在上方輸入關鍵字搜尋。', 'No recent searches yet—type above to search meetups.')).style('font-size:12px;color:#75817c')
                            else:
                                with ui.row().classes('flex-wrap gap-2 w-full'):
                                    for term in state['event_recent_searches']:
                                        ui.button(
                                            f"🕒 {t_term(term, lang)}",
                                            on_click=lambda kw=term: select_recent_event_search(kw),
                                        ).props('flat dense no-caps').classes('bite-msg-chip')

                        # 三個篩選條件集中於搜尋頁
                        with ui.element('section').classes('bite-event w-full').style('padding:14px'):
                            ui.label(t('🎛️ 篩選條件', '🎛️ Filter Meetups')).style('font-size:14px;font-weight:700;color:#172e29;margin-bottom:10px')
                            with ui.column().classes('w-full gap-3'):
                                ui.select({k: t_term(k, lang) for k in EVENT_FOODS}, value=filters['foods'], multiple=True, label=t('食物條件（可複選）', 'Cuisine'), on_change=lambda e: on_event_filter_change('foods', e.value)).props('outlined dense options-dense use-chips clearable').classes('w-full')
                                ui.select({k: t_term(k, lang) for k in EVENT_PURPOSES}, value=filters['purposes'], multiple=True, label=t('聚會目的（可複選）', 'Vibe / Purpose'), on_change=lambda e: on_event_filter_change('purposes', e.value)).props('outlined dense options-dense use-chips clearable').classes('w-full')
                                ui.select({k: t_term(k, lang) for k in EVENT_BUDGETS}, value=filters['budget'], label=t('每人預算', 'Budget / Person'), on_change=lambda e: on_event_filter_change('budget', e.value)).props('outlined dense options-dense').classes('w-full')
                            search_apply_btn_ref['btn'] = ui.button(
                                t('查看符合的飯局', 'Show Meetups'),
                                on_click=apply_event_search_and_close,
                            ).props('unelevated no-caps').classes('w-full q-mt-md').style('background:#14513f;color:#fff;border-radius:12px;height:40px;font-weight:700')

                        ui.label(t('即時預覽結果', 'Matching Meetups')).style('font-size:12px;font-weight:700;color:#75817c;margin:6px 0 8px')
                        events_list_box = ui.column().classes('w-full gap-0')
                        refresh_events_ref['fn'] = render_event_cards
                        render_event_cards()
                elif state.get('event_host_open'):
                    draft = state['host_draft']
                    loc = state.get('user_loc') or DEMO_LOCATIONS[0]
                    picker_slot = state.get('event_host_picker_slot')

                    def _dist_range_label(km_val):
                        if not km_val:
                            return t('不限距離', 'Any distance')
                        km_f = float(km_val)
                        km_txt = f'{km_f:g}'
                        return t(f'{km_txt} 公里內', f'≤ {km_txt} km')

                    if picker_slot in (1, 2):
                        # 獨立子頁面：搜尋聚餐地點＋依人數／預算／距離／個人標籤推薦
                        is_slot2 = picker_slot == 2
                        role_key = 'after' if is_slot2 else 'main'
                        picker_box_ref: dict = {'box': None}

                        def _pick_venue(venue_name: str):
                            clean_v = (venue_name or '').strip()
                            if not clean_v:
                                return
                            if is_slot2:
                                draft['custom_stop2'] = clean_v
                            else:
                                draft['custom_stop1'] = clean_v
                            state['event_host_picker_slot'] = None
                            notify(
                                t(f'已選擇「{clean_v}」', f'Selected "{clean_v}"'),
                                type='positive',
                            )
                            render_content()

                        def _render_picker_results():
                            box = picker_box_ref['box']
                            if box is None:
                                return
                            q_raw = (state.get('host_picker_query') or '').strip()
                            recs = recommend_meetup_venues(
                                people_limit=draft['limit'],
                                budget=draft['budget'],
                                max_km=draft.get('max_km', 3.0),
                                origin_lat=float(loc['lat']),
                                origin_lng=float(loc['lng']),
                                profile=state['profile'],
                                query=q_raw,
                                role=role_key,
                                seed=draft['seed'],
                                limit=10,
                                lang=lang,
                            )
                            box.clear()
                            with box:
                                if q_raw:
                                    with ui.element('div').classes('bite-venue-pick-card').style('background:#eff7f2;border-color:#b8d9c6').on('click', lambda _, name=q_raw: _pick_venue(name)):
                                        with ui.row().classes('items-center justify-between w-full no-wrap'):
                                            with ui.column().classes('gap-0 col'):
                                                ui.label(
                                                    t(f'直接採用「{q_raw}」', f'Use "{q_raw}" directly')
                                                ).style('font-size:13.5px;font-weight:700;color:#14513f')
                                                ui.label(
                                                    t('自訂輸入作為這次的聚餐地點', 'Use your custom spot name')
                                                ).style('font-size:11px;color:#526d61')
                                            ui.icon('check_circle', size='20px').style('color:#14513f')

                                if not recs:
                                    ui.label(
                                        t('找不到完全符合的推薦店家，你可以直接點上方採用自訂店名。', 'No matching spots found—tap above to use your custom name.')
                                    ).classes('bite-empty w-full')
                                    return

                                ui.label(
                                    t('系統為你推薦（依人數、預算、距離與你的標籤）', 'Recommended for You (Guests · Budget · Distance · Your Tags)')
                                    if not q_raw
                                    else t(f'符合「{q_raw}」的地點（{len(recs)}）', f'Matching spots ({len(recs)})')
                                ).style('font-size:11.5px;font-weight:700;color:#5a6e65;margin:2px 0 2px')

                                cur_selected = (draft['custom_stop2'] if is_slot2 else draft['custom_stop1']) or ''
                                for v in recs:
                                    is_sel = cur_selected == v['name']
                                    dist_txt = format_distance_i18n(v['distance_m'], lang)
                                    card_style = 'border-color:#14513f;background:#f3faf6' if is_sel else ''
                                    with ui.element('div').classes('bite-venue-pick-card').style(card_style).on('click', lambda _, name=v['name']: _pick_venue(name)):
                                        with ui.row().classes('items-start justify-between w-full gap-2 no-wrap'):
                                            with ui.column().classes('gap-0 col'):
                                                with ui.row().classes('items-center gap-2 flex-wrap'):
                                                    ui.label(v['name']).style('font-size:14px;font-weight:700;color:#172e29')
                                                    if is_sel:
                                                        ui.label(t('已選', 'Selected')).style('font-size:10px;font-weight:700;padding:1px 7px;border-radius:999px;background:#14513f;color:#fff')
                                                ui.label(
                                                    f"★ {v['rating']} · {v['budget']} · {v['area']}"
                                                ).style('font-size:11.5px;color:#62756d;margin-top:2px')
                                            ui.label(f"📍 {dist_txt}").style(
                                                'font-size:11.5px;font-weight:700;white-space:nowrap;flex:none;'
                                                + ('color:#14513f' if v['in_range'] else 'color:#8a9991')
                                            )
                                        ui.label(v['group_fit']).style('font-size:11.5px;color:#4a5d55;margin-top:5px;line-height:1.4')
                                        if v.get('matched_tags'):
                                            with ui.row().classes('flex-wrap gap-1 q-mt-xs'):
                                                for mtag in v['matched_tags']:
                                                    ui.label(t(f'符合標籤：{mtag}', f'Tag: {t_term(mtag, lang)}')).style(
                                                        'font-size:10.5px;font-weight:700;padding:2px 8px;border-radius:999px;background:#eaf4ee;color:#14513f'
                                                    )

                        def _reroll_picker():
                            draft['seed'] = int(draft.get('seed', 1)) + 1
                            _render_picker_results()

                        with ui.element('div').classes('bite-slide-page'):
                            with ui.element('section').classes('bite-event w-full').style('padding:14px;margin-bottom:10px'):
                                ui.label(
                                    t('選擇續攤地點', 'Pick After-Spot') if is_slot2 else t('選擇聚餐地點', 'Pick Dining Spot')
                                ).style('font-size:15px;font-weight:700;color:#172e29;margin-bottom:8px')

                                with ui.row().classes('items-center gap-2 w-full no-wrap'):
                                    search_inp = ui.input(
                                        value=state.get('host_picker_query', ''),
                                        placeholder=t('搜尋店名、地區或想吃的料理…', 'Search restaurant, area, or cuisine…'),
                                        on_change=lambda e: (state.__setitem__('host_picker_query', e.value or ''), _render_picker_results()),
                                    ).props('outlined dense clearable').classes('col')
                                    search_inp.on('keydown.enter', lambda: _render_picker_results())
                                    ui.button(
                                        t('刷新', 'Refresh'),
                                        on_click=_reroll_picker,
                                    ).props('outline dense no-caps').style('border-radius:999px;height:36px;padding:0 16px;color:#14513f;font-weight:700;border-color:#bdd6c8')

                                # 目前篩選依據（人數、預算、距離）＋ 個人標籤
                                user_tags = [*(state['profile'].get('foods') or []), *(state['profile'].get('styles') or [])]
                                with ui.row().classes('flex-wrap gap-1 w-full q-mt-sm'):
                                    ui.label(t(f"{draft['limit']} 人", f"{draft['limit']} guests")).classes('bite-tag')
                                    ui.label(draft['budget']).classes('bite-tag')
                                    ui.label(_dist_range_label(draft.get('max_km', 3.0))).classes('bite-tag')
                                    for utag in user_tags[:4]:
                                        ui.label(f"#{t_term(utag, lang)}").style(
                                            'display:inline-flex;align-items:center;border-radius:999px;background:#f4efe6;color:#5c4a32;padding:4px 9px;font-size:11px;font-weight:700'
                                        )

                            picker_box_ref['box'] = ui.column().classes('w-full gap-2')
                            _render_picker_results()
                    else:
                        # 發起飯局主頁（原地局部更新，點選項絕不整頁刷新）
                        host_refs: dict = {
                            'pub_lbl': None,
                            'anon_lbl': None,
                            'seg1': None,
                            'seg2': None,
                            'stop1_lbl': None,
                            'stop1_sub': None,
                            'stop2_wrap': None,
                            'stop2_lbl': None,
                            'stop2_sub': None,
                            'title_inp': None,
                            'submit_btn': None,
                        }

                        def _top_rec(role_key: str):
                            recs = recommend_meetup_venues(
                                people_limit=draft['limit'],
                                budget=draft['budget'],
                                max_km=draft.get('max_km', 3.0),
                                origin_lat=float(loc['lat']),
                                origin_lng=float(loc['lng']),
                                profile=state['profile'],
                                role=role_key,
                                seed=draft['seed'],
                                limit=1,
                                lang=lang,
                            )
                            return recs[0] if recs else None

                        def _sync_host_venue_previews():
                            r1 = _top_rec('main')
                            r2 = _top_rec('after')
                            chosen1 = (draft.get('custom_stop1') or '').strip()
                            chosen2 = (draft.get('custom_stop2') or '').strip()

                            if host_refs['stop1_lbl'] is not None:
                                if chosen1:
                                    host_refs['stop1_lbl'].set_text(chosen1)
                                    host_refs['stop1_lbl'].style('font-size:13.5px;font-weight:700;color:#172e29')
                                else:
                                    host_refs['stop1_lbl'].set_text(t('點擊搜尋或挑選推薦地點', 'Tap to search or pick a spot'))
                                    host_refs['stop1_lbl'].style('font-size:13px;font-weight:600;color:#6c7d75')
                            if host_refs['stop1_sub'] is not None:
                                if chosen1:
                                    host_refs['stop1_sub'].set_text(t('點擊可重新搜尋或更換地點', 'Tap to search or change spot'))
                                elif r1:
                                    dist_s = format_distance_i18n(r1['distance_m'], lang)
                                    host_refs['stop1_sub'].set_text(
                                        t(f"推薦：{r1['name']}（{dist_s}・★ {r1['rating']}）", f"Suggested: {r1['name']} ({dist_s} · ★ {r1['rating']})")
                                    )
                                else:
                                    host_refs['stop1_sub'].set_text(t('依人數、預算、距離與標籤推薦', 'Matched by guests, budget, distance & tags'))

                            if host_refs['stop2_lbl'] is not None:
                                if chosen2:
                                    host_refs['stop2_lbl'].set_text(chosen2)
                                    host_refs['stop2_lbl'].style('font-size:13.5px;font-weight:700;color:#172e29')
                                else:
                                    host_refs['stop2_lbl'].set_text(t('點擊搜尋或挑選續攤地點', 'Tap to pick an after-spot'))
                                    host_refs['stop2_lbl'].style('font-size:13px;font-weight:600;color:#6c7d75')
                            if host_refs['stop2_sub'] is not None:
                                if chosen2:
                                    host_refs['stop2_sub'].set_text(t('點擊可更換續攤地點', 'Tap to change after-spot'))
                                elif r2:
                                    dist_s2 = format_distance_i18n(r2['distance_m'], lang)
                                    host_refs['stop2_sub'].set_text(
                                        t(f"推薦：{r2['name']}（{dist_s2}・★ {r2['rating']}）", f"Suggested: {r2['name']} ({dist_s2} · ★ {r2['rating']})")
                                    )

                            s1_name = chosen1 or (r1['name'] if r1 else t('精選聚餐店', 'Featured Spot'))
                            short_s1 = s1_name.split('・')[0].split('·')[0].strip()
                            sug_title = (
                                t(f"{draft['limit']} 人｜{short_s1}＋續攤局", f"{draft['limit']}-Person {short_s1} + After")
                                if int(draft['stop_count']) >= 2
                                else t(f"{draft['limit']} 人｜{short_s1}飯局", f"{draft['limit']}-Person {short_s1} Table")
                            )
                            if host_refs['title_inp'] is not None:
                                host_refs['title_inp'].props(f'placeholder="{sug_title}"')

                            btn = host_refs['submit_btn']
                            if btn is not None:
                                stop_lbl = t('單站主局', '1 Stop') if int(draft['stop_count']) == 1 else t('主餐＋續攤', '2 Stops')
                                vis_lbl = t('匿名飯局', 'Anonymous') if draft['anonymous'] else t('公開飯局', 'Public')
                                btn.set_text(
                                    t(
                                        f"發起飯局（{draft['limit']} 人・{stop_lbl}・{vis_lbl}）",
                                        f"Post Meetup ({draft['limit']} ppl · {stop_lbl} · {vis_lbl})",
                                    )
                                )

                        def _set_host_anon(val: bool):
                            draft['anonymous'] = bool(val)
                            pub_lbl = host_refs['pub_lbl']
                            anon_lbl = host_refs['anon_lbl']
                            if pub_lbl is not None and anon_lbl is not None:
                                if draft['anonymous']:
                                    pub_lbl.classes(remove='is-active')
                                    anon_lbl.classes(add='is-active')
                                else:
                                    pub_lbl.classes(add='is-active')
                                    anon_lbl.classes(remove='is-active')
                            _sync_host_venue_previews()

                        def _set_host_stop_count(cnt: int):
                            draft['stop_count'] = 2 if int(cnt) >= 2 else 1
                            seg1, seg2 = host_refs['seg1'], host_refs['seg2']
                            if seg1 is not None and seg2 is not None:
                                if draft['stop_count'] == 1:
                                    seg1.classes(add='is-active')
                                    seg2.classes(remove='is-active')
                                else:
                                    seg1.classes(remove='is-active')
                                    seg2.classes(add='is-active')
                            if host_refs['stop2_wrap'] is not None:
                                host_refs['stop2_wrap'].set_visibility(draft['stop_count'] >= 2)
                            _sync_host_venue_previews()

                        with ui.element('div').classes('bite-slide-page'):
                            with ui.element('section').classes('bite-event w-full').style('padding:14px;margin-bottom:10px'):
                                with ui.row().classes('items-center justify-between w-full q-mb-sm no-wrap'):
                                    ui.label(t('發起飯局', 'Host Meetup')).style('font-size:15px;font-weight:700;color:#172e29')
                                    # 極簡左右切換：公開飯局｜匿名飯局（無 icon、原地切換不刷新）
                                    pub_active = not draft['anonymous']
                                    with ui.element('div').classes('bite-vis-switch'):
                                        host_refs['pub_lbl'] = ui.label(t('公開飯局', 'Public')).classes('bite-vis-opt is-active' if pub_active else 'bite-vis-opt').on('click', lambda: _set_host_anon(False))
                                        host_refs['anon_lbl'] = ui.label(t('匿名飯局', 'Anonymous')).classes('bite-vis-opt is-active' if draft['anonymous'] else 'bite-vis-opt').on('click', lambda: _set_host_anon(True))

                                def _on_host_limit_input(val):
                                    if val is None or str(val).strip() == '':
                                        return
                                    try:
                                        n = max(2, min(12, int(float(val))))
                                    except (TypeError, ValueError):
                                        return
                                    if n != draft['limit']:
                                        draft['limit'] = n
                                        _sync_host_venue_previews()

                                def _sync_host_budget():
                                    b_min = draft.get('budget_min')
                                    b_max = draft.get('budget_max')
                                    lo = int(float(b_min)) if b_min is not None and str(b_min).strip() != '' else None
                                    hi = int(float(b_max)) if b_max is not None and str(b_max).strip() != '' else None
                                    if lo is not None and hi is not None:
                                        if lo > hi:
                                            lo, hi = hi, lo
                                        draft['budget'] = f'${lo}–{hi}'
                                    elif lo is not None:
                                        draft['budget'] = f'${lo} 以上'
                                    elif hi is not None:
                                        draft['budget'] = f'${hi} 以下'
                                    else:
                                        draft['budget'] = '$300–600'
                                    _sync_host_venue_previews()

                                # 飯局名稱置於人數上限與每人預算上方
                                host_refs['title_inp'] = ui.input(
                                    label=t('飯局名稱（留白會自動套用建議名稱）', 'Meetup Title (Auto-filled if blank)'),
                                    value=draft['custom_title'],
                                    on_change=lambda e: draft.__setitem__('custom_title', e.value or ''),
                                ).props('outlined dense').classes('w-full q-mb-sm')

                                # 人數上限＋距離範圍
                                host_dist_opts = {
                                    1.5: t('1.5 公里內', '≤ 1.5 km'),
                                    3.0: t('3 公里內', '≤ 3 km'),
                                    5.0: t('5 公里內', '≤ 5 km'),
                                    0.0: t('不限距離', 'Any distance'),
                                }
                                with ui.element('div').style('display:grid;grid-template-columns:1fr 1fr;gap:8px;width:100%'):
                                    ui.number(
                                        label=t('人數上限（2–12 人）', 'Max Guests (2–12)'),
                                        value=draft['limit'],
                                        min=2,
                                        max=12,
                                        step=1,
                                        on_change=lambda e: _on_host_limit_input(e.value),
                                    ).props('outlined dense').classes('w-full')
                                    ui.select(
                                        host_dist_opts,
                                        value=draft.get('max_km', 3.0),
                                        label=t('距離範圍', 'Distance'),
                                        on_change=lambda e: (draft.__setitem__('max_km', e.value if e.value is not None else 3.0), _sync_host_venue_previews()),
                                    ).props('outlined dense options-dense').classes('w-full')

                                # 每人預算（最低 – 最高）
                                with ui.row().classes('items-center gap-2 w-full q-mt-sm no-wrap'):
                                    ui.number(
                                        label=t('每人預算（最低 $）', 'Min Budget ($)'),
                                        value=draft.get('budget_min', 300),
                                        min=0,
                                        step=50,
                                        on_change=lambda e: (draft.__setitem__('budget_min', e.value), _sync_host_budget()),
                                    ).props('outlined dense').classes('col')
                                    ui.label('–').style('color:#75817c;font-weight:700;flex:none')
                                    ui.number(
                                        label=t('每人預算（最高 $）', 'Max Budget ($)'),
                                        value=draft.get('budget_max', 600),
                                        min=0,
                                        step=50,
                                        on_change=lambda e: (draft.__setitem__('budget_max', e.value), _sync_host_budget()),
                                    ).props('outlined dense').classes('col')

                                # 聚餐時間（保留月曆＋滾動時間選擇器）
                                today_d = date.today()
                                init_d = today_d
                                if draft.get('date_iso'):
                                    try:
                                        parsed_d = date.fromisoformat(str(draft['date_iso']))
                                        if parsed_d >= today_d:
                                            init_d = parsed_d
                                    except ValueError:
                                        pass
                                dt_pick = {
                                    'sel': init_d,
                                    'view_y': init_d.year,
                                    'view_m': init_d.month,
                                    'step': 'date',  # 'date' | 'ym' | 'time'
                                    'ampm': draft.get('time_ampm') or 'PM',
                                    'hour': int(draft.get('time_hour') or 7),
                                    'minute': int(draft.get('time_minute') if draft.get('time_minute') is not None else 30),
                                }
                                dt_refs: dict = {'box': None, 'menu': None, 'ampm': {}, 'hour': {}, 'minute': {}, 'preview': None}

                                time_inp = ui.input(
                                    label=t('聚餐時間', 'Time'),
                                    value=draft['time'],
                                    on_change=lambda e: draft.__setitem__('time', e.value or ''),
                                ).props('outlined dense').classes('w-full q-mt-sm')

                                def _format_dt_str():
                                    d_obj = dt_pick['sel']
                                    d_txt = f"{d_obj.month:02d}/{d_obj.day:02d}"
                                    ap_txt = (
                                        ('AM' if dt_pick['ampm'] == 'AM' else 'PM')
                                        if lang == 'en'
                                        else ('上午' if dt_pick['ampm'] == 'AM' else '下午')
                                    )
                                    return f"{d_txt} {ap_txt} {dt_pick['hour']:02d}:{dt_pick['minute']:02d}"

                                def _apply_dt_pick():
                                    draft['date_iso'] = dt_pick['sel'].isoformat()
                                    draft['time_ampm'] = dt_pick['ampm']
                                    draft['time_hour'] = dt_pick['hour']
                                    draft['time_minute'] = dt_pick['minute']
                                    formatted = _format_dt_str()
                                    draft['time'] = formatted
                                    time_inp.set_value(formatted)
                                    if dt_refs['preview'] is not None:
                                        dt_refs['preview'].set_text(formatted)

                                def _select_wheel(kind, val):
                                    dt_pick[kind] = val
                                    for k_i, el_i in dt_refs[kind].items():
                                        el_i.classes(replace='bite-wheel-opt is-active' if k_i == val else 'bite-wheel-opt')
                                    _apply_dt_pick()

                                def _shift_month(delta):
                                    ny = dt_pick['view_y']
                                    nm = dt_pick['view_m'] + delta
                                    if nm < 1:
                                        ny -= 1
                                        nm = 12
                                    elif nm > 12:
                                        ny += 1
                                        nm = 1
                                    if (ny, nm) < (today_d.year, today_d.month):
                                        return
                                    dt_pick['view_y'] = ny
                                    dt_pick['view_m'] = nm
                                    _render_dt_menu()

                                def _pick_day(day_obj):
                                    if day_obj < today_d:
                                        return
                                    dt_pick['sel'] = day_obj
                                    _render_dt_menu()

                                def _confirm_dt_all():
                                    _apply_dt_pick()
                                    dt_pick['step'] = 'date'
                                    if dt_refs['menu'] is not None:
                                        dt_refs['menu'].close()

                                def _render_dt_menu():
                                    box = dt_refs['box']
                                    if box is None:
                                        return
                                    box.clear()
                                    sel = dt_pick['sel']
                                    vy, vm = dt_pick['view_y'], dt_pick['view_m']
                                    sel_lbl = (
                                        sel.strftime('%b %d') if lang == 'en' else f"{sel.month}月{sel.day}日"
                                    )
                                    with box:
                                        if dt_pick['step'] == 'date':
                                            with ui.row().classes('items-center justify-between w-full no-wrap'):
                                                ui.button(
                                                    icon='arrow_back',
                                                    on_click=lambda: (dt_pick.__setitem__('step', 'ym'), _render_dt_menu()),
                                                ).props('flat round dense size=sm').style('color:#14513f').tooltip(t('選擇年份與月份', 'Pick year / month'))
                                                ui.label(sel_lbl).style('font-size:15px;font-weight:800;color:#172e29')
                                                ui.element('div').style('width:28px')

                                            can_prev = (vy, vm) > (today_d.year, today_d.month)
                                            with ui.row().classes('items-center justify-between w-full no-wrap').style('margin:2px 0'):
                                                ui.button(
                                                    icon='chevron_left',
                                                    on_click=lambda: _shift_month(-1),
                                                ).props('flat round dense size=sm' + ('' if can_prev else ' disable')).style(
                                                    'color:#14513f' if can_prev else 'color:#cfd7d3'
                                                )
                                                ui.label(
                                                    f"{date(vy, vm, 1).strftime('%B %Y')}" if lang == 'en' else f"{vy}年 {vm}月"
                                                ).style('font-size:13px;font-weight:700;color:#172e29')
                                                ui.button(
                                                    icon='chevron_right',
                                                    on_click=lambda: _shift_month(1),
                                                ).props('flat round dense size=sm').style('color:#14513f')

                                            cal = calendar.Calendar(firstweekday=6)
                                            dows = ('S', 'M', 'T', 'W', 'T', 'F', 'S') if lang == 'en' else ('日', '一', '二', '三', '四', '五', '六')
                                            with ui.element('div').classes('bite-cal-grid'):
                                                for dw in dows:
                                                    ui.label(dw).classes('bite-cal-dow')
                                                for d_item in cal.itermonthdates(vy, vm):
                                                    if d_item.month != vm:
                                                        ui.element('div')
                                                        continue
                                                    is_past = d_item < today_d
                                                    is_sel = d_item == sel
                                                    cls = 'bite-cal-day is-disabled' if is_past else ('bite-cal-day is-selected' if is_sel else 'bite-cal-day')
                                                    el = ui.label(str(d_item.day)).classes(cls)
                                                    if not is_past:
                                                        el.on('click', lambda _, d_obj=d_item: _pick_day(d_obj))

                                            with ui.row().classes('justify-end w-full q-pt-xs'):
                                                ui.button(
                                                    t('確定', 'Next'),
                                                    on_click=lambda: (dt_pick.__setitem__('step', 'time'), _render_dt_menu()),
                                                ).props('unelevated dense no-caps size=sm').style('background:#14513f;color:#fff;border-radius:8px;padding:0 16px;font-weight:700')

                                        elif dt_pick['step'] == 'ym':
                                            with ui.row().classes('items-center justify-between w-full no-wrap'):
                                                ui.button(
                                                    icon='arrow_back',
                                                    on_click=lambda: (dt_pick.__setitem__('step', 'date'), _render_dt_menu()),
                                                ).props('flat round dense size=sm').style('color:#14513f')
                                                ui.label(t('選擇年份與月份', 'Year & Month')).style('font-size:13.5px;font-weight:700;color:#172e29')
                                                ui.element('div').style('width:28px')

                                            with ui.row().classes('items-center justify-center gap-2 w-full q-my-xs'):
                                                for y_opt in (today_d.year, today_d.year + 1, today_d.year + 2):
                                                    is_y = y_opt == vy
                                                    ui.button(
                                                        f"{y_opt}",
                                                        color=None,
                                                        on_click=lambda yv=y_opt: (
                                                            dt_pick.__setitem__('view_y', yv),
                                                            dt_pick.__setitem__('view_m', max(dt_pick['view_m'], today_d.month) if yv == today_d.year else dt_pick['view_m']),
                                                            _render_dt_menu(),
                                                        ),
                                                    ).props('unelevated dense no-caps' if is_y else 'outline dense no-caps').style(
                                                        'border-radius:999px;padding:0 12px;font-size:12px;font-weight:700;'
                                                        + ('background:#14513f;color:#fff' if is_y else 'color:#4a5d55;border-color:#d8e3dd')
                                                    )

                                            with ui.element('div').classes('bite-cal-ym-grid'):
                                                for m_opt in range(1, 13):
                                                    is_past_m = (vy, m_opt) < (today_d.year, today_d.month)
                                                    is_cur_m = m_opt == vm
                                                    m_cls = 'bite-cal-ym is-disabled' if is_past_m else ('bite-cal-ym is-selected' if is_cur_m else 'bite-cal-ym')
                                                    m_el = ui.label(f"{m_opt}月" if lang != 'en' else date(vy, m_opt, 1).strftime('%b')).classes(m_cls)
                                                    if not is_past_m:
                                                        m_el.on('click', lambda _, mv=m_opt: (dt_pick.__setitem__('view_m', mv), dt_pick.__setitem__('step', 'date'), _render_dt_menu()))

                                        else:
                                            dt_refs['ampm'] = {}
                                            dt_refs['hour'] = {}
                                            dt_refs['minute'] = {}
                                            with ui.row().classes('items-center justify-between w-full no-wrap'):
                                                ui.button(
                                                    icon='arrow_back',
                                                    on_click=lambda: (dt_pick.__setitem__('step', 'date'), _render_dt_menu()),
                                                ).props('flat round dense size=sm').style('color:#14513f').tooltip(t('回月曆重選日期', 'Back to calendar'))
                                                ui.label(t(f"{sel_lbl}・選擇時間", f"{sel_lbl} · Time")).style('font-size:14px;font-weight:800;color:#172e29')
                                                ui.element('div').style('width:28px')

                                            with ui.element('div').classes('bite-wheel-stage'):
                                                ui.element('div').classes('bite-wheel-band')
                                                with ui.element('div').classes('bite-wheel-grid'):
                                                    with ui.element('div').classes('bite-wheel-col'):
                                                        for ap_k, ap_l in (('AM', t('上午', 'AM')), ('PM', t('下午', 'PM'))):
                                                            el = ui.label(ap_l).classes('bite-wheel-opt is-active' if dt_pick['ampm'] == ap_k else 'bite-wheel-opt').on('click', lambda _, v=ap_k: _select_wheel('ampm', v))
                                                            dt_refs['ampm'][ap_k] = el
                                                    with ui.element('div').classes('bite-wheel-col'):
                                                        for hr in range(1, 13):
                                                            el = ui.label(f'{hr:02d}').classes('bite-wheel-opt is-active' if dt_pick['hour'] == hr else 'bite-wheel-opt').on('click', lambda _, v=hr: _select_wheel('hour', v))
                                                            dt_refs['hour'][hr] = el
                                                    with ui.element('div').classes('bite-wheel-col'):
                                                        for mn in range(0, 60, 5):
                                                            el = ui.label(f'{mn:02d}').classes('bite-wheel-opt is-active' if dt_pick['minute'] == mn else 'bite-wheel-opt').on('click', lambda _, v=mn: _select_wheel('minute', v))
                                                            dt_refs['minute'][mn] = el

                                            with ui.row().classes('items-center justify-between w-full q-pt-xs no-wrap'):
                                                dt_refs['preview'] = ui.label(_format_dt_str()).style('font-size:12.5px;font-weight:700;color:#14513f')
                                                ui.button(t('確定', 'Done'), on_click=_confirm_dt_all).props('unelevated dense no-caps size=sm').style('background:#14513f;color:#fff;border-radius:8px;padding:0 16px;font-weight:700')

                                with time_inp.add_slot('append'):
                                    with ui.element('div').classes('bite-cal-btn').on('click', lambda: (dt_pick.__setitem__('step', 'date'), _render_dt_menu())).tooltip(t('選擇日期與時間', 'Pick date & time')):
                                        ui.icon('calendar_month', size='17px')
                                        ui.icon('arrow_drop_down', size='16px').style('margin-left:-2px')
                                        with ui.menu().props('anchor="bottom right" self="top right" :offset="[0, 6]"') as dt_menu:
                                            dt_refs['menu'] = dt_menu
                                            dt_refs['box'] = ui.column().classes('gap-1').style('padding:10px 12px;width:270px')
                                            _render_dt_menu()

                                # 聚餐地點（緊接在聚餐時間下面，點開跳轉至搜尋＋系統推薦地點頁）
                                with ui.element('div').classes('bite-venue-field q-mt-sm').on('click', lambda: open_host_venue_picker(1)):
                                    with ui.column().classes('gap-0 col').style('min-width:0'):
                                        ui.label(t('聚餐地點', 'Dining Spot')).style('font-size:11px;font-weight:700;color:#14513f')
                                        host_refs['stop1_lbl'] = ui.label('')
                                        host_refs['stop1_sub'] = ui.label('').style('font-size:11px;color:#75817c;margin-top:2px')
                                    ui.icon('chevron_right', size='20px').style('color:#75817c;flex:none')

                                # 1 站主局 vs 2 站主餐＋續攤（原地切換，不刷新頁面）
                                with ui.element('div').style('display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;width:100%;margin-top:10px'):
                                    is_one = int(draft['stop_count']) == 1
                                    host_refs['seg1'] = ui.element('div').classes('bite-host-seg is-active' if is_one else 'bite-host-seg').style('text-align:center;padding:8px 10px').on('click', lambda: _set_host_stop_count(1))
                                    with host_refs['seg1']:
                                        ui.label(t('單站主局（1 站）', '1 Stop')).style('font-size:12.5px;font-weight:700')
                                    host_refs['seg2'] = ui.element('div').classes('bite-host-seg is-active' if not is_one else 'bite-host-seg').style('text-align:center;padding:8px 10px').on('click', lambda: _set_host_stop_count(2))
                                    with host_refs['seg2']:
                                        ui.label(t('主餐＋續攤（2 站）', '2 Stops')).style('font-size:12.5px;font-weight:700')

                                # 第 2 站續攤地點（僅 2 站時顯示，原地切換無刷新）
                                host_refs['stop2_wrap'] = ui.element('div').classes('bite-venue-field q-mt-sm').style('background:#f7fafc;border-color:#d4e4ec').on('click', lambda: open_host_venue_picker(2))
                                with host_refs['stop2_wrap']:
                                    with ui.column().classes('gap-0 col').style('min-width:0'):
                                        ui.label(t('續攤地點', 'After-Spot')).style('font-size:11px;font-weight:700;color:#1e5663')
                                        host_refs['stop2_lbl'] = ui.label('')
                                        host_refs['stop2_sub'] = ui.label('').style('font-size:11px;color:#5f7982;margin-top:2px')
                                    ui.icon('chevron_right', size='20px').style('color:#5f7982;flex:none')
                                host_refs['stop2_wrap'].set_visibility(int(draft['stop_count']) >= 2)

                                # 備註
                                ui.textarea(
                                    label=t('備註（集合點、飯局規矩或注意事項）', 'Notes (Meeting spot, rules, etc.)'),
                                    value=draft.get('note', ''),
                                    placeholder=t('例：捷運 2 號出口集合、先到先點、AA 制、不遲到…', 'e.g. Meet at MRT Exit 2, split bill evenly, no late arrivals…'),
                                    on_change=lambda e: draft.__setitem__('note', e.value or ''),
                                ).props('outlined dense autogrow').classes('w-full q-mt-sm')

                                # 一鍵發起飯局
                                host_refs['submit_btn'] = ui.button(
                                    t('發起飯局', 'Post Meetup'),
                                    on_click=publish_host_meetup,
                                ).props('unelevated no-caps').classes('w-full q-mt-md').style('background:#14513f;color:#fff;border-radius:12px;height:44px;font-weight:700;font-size:14px')

                            _sync_host_venue_previews()
                else:
                    # 頂部三欄功能列（1 : 4.5 : 4.5）：「加入規劃清單」｜「一人獨旅」｜「＋ 發起飯局」
                    star_on = bool(state.get('event_show_starred'))
                    plan_cnt = len(state['starred_events'])
                    with ui.element('div').style('display:grid;grid-template-columns:1fr 4.5fr 4.5fr;gap:8px;width:100%;margin-bottom:8px;align-items:center'):
                        with ui.element('div').classes(
                            'bite-plan-btn is-active' if star_on else 'bite-plan-btn'
                        ).on('click', toggle_starred_filter).tooltip(
                            t(f'我的規劃（{plan_cnt}）', f'My Plan ({plan_cnt})')
                        ):
                            ui.html(PLAN_PAPER_SVG, sanitize=False)
                            ui.label(str(plan_cnt)).classes(
                                'bite-plan-badge has-items' if plan_cnt > 0 else 'bite-plan-badge is-zero'
                            )
                        ui.button(
                            t('🧳 一人獨旅', '🧳 Solo Escape'),
                            on_click=open_solo_trip_page,
                        ).props('unelevated dense no-caps').style('width:100%;background:#e7f3ec;color:#14513f;border:1px solid #c6e0d2;font-weight:700;border-radius:12px;height:38px')
                        ui.button(
                            t('＋ 發起飯局', '+ Host Meetup'),
                            on_click=lambda: open_host_meetup_page(),
                        ).props('unelevated dense no-caps').style('width:100%;background:#d8f16a;color:#172e29;font-weight:700;border-radius:12px;height:38px')

                    active_filter_chips = []
                    if state.get('event_search'):
                        active_filter_chips.append(f"🔍 {state['event_search']}")
                    for f_item in filters.get('foods') or []:
                        active_filter_chips.append(t_term(f_item, lang))
                    for p_item in filters.get('purposes') or []:
                        active_filter_chips.append(t_term(p_item, lang))
                    if filters.get('budget') and filters.get('budget') != '不限':
                        active_filter_chips.append(t_term(filters['budget'], lang))

                    if active_filter_chips:
                        with ui.row().classes('items-center gap-1 flex-wrap w-full q-mb-sm'):
                            for chip in active_filter_chips:
                                ui.label(chip).classes('bite-tag')
                            ui.button(t('清除篩選', 'Clear'), on_click=reset_event_filters).props('flat dense no-caps size=xs').style('color:#75817c;font-weight:600')

                    if star_on:
                        with ui.row().classes('items-center justify-between w-full q-mb-sm').style('background:#fdf3f2;border:1px solid #f7d5d2;border-radius:10px;padding:5px 10px'):
                            ui.label(t(f'已加入規劃的飯局（{plan_cnt}）', f'Planned Meetups ({plan_cnt})')).style('font-size:12px;font-weight:700;color:#b84b44')
                            ui.button(t('看全部', 'Show all'), on_click=toggle_starred_filter).props('flat dense no-caps size=xs').style('color:#b84b44;font-weight:700')

                    events_list_box = ui.column().classes('w-full gap-0')
                    refresh_events_ref['fn'] = render_event_cards
                    render_event_cards()
            elif view == 'threads':
                with ui.row().classes('bite-thread-filter'):
                    with ui.row().classes('items-center gap-2'):
                        for filter_name, label in (('all', t('大家', 'For You')), ('friends', t('朋友', 'Friends'))):
                            active_style='background:#14513f;color:white' if state['thread_filter']==filter_name else 'background:white;color:#51615b;border-color:#e6ebe6'
                            ui.button(label,on_click=lambda filter_name=filter_name:set_thread_filter(filter_name)).props('outline dense no-caps').style(f'border-radius:999px;{active_style}')
                    render_layout_dropdown()
                thread_posts=[post for post in state['posts'] if post['id'] not in state['hidden_posts'] and (state['thread_filter']=='all' or post.get('from_friend'))]
                if not thread_posts:
                    ui.label(t('目前還沒有朋友的餐廳打卡。', 'No check-ins from friends yet.')).classes('bite-empty w-full')
                else:
                    render_posts_collection(thread_posts)
            elif view == 'messages':
                if state['active_friend']:
                    chat = next((c for c in state['friend_chats'] if c['id'] == state['active_friend']), None)
                    if chat:
                        chat_name = t_profile_name(chat.get('profile_id'), chat['name'], lang)
                        rk = f"friend:{chat['id']}"
                        with ui.column().classes('bite-chat-room gap-0'):
                            with ui.row().classes('bite-chat-header no-wrap'):
                                ui.button(icon='arrow_back', on_click=close_friend_chat).props('flat round dense')
                                with ui.element('div').classes('bite-avatar-wrap'):
                                    ui.label(chat['avatar']).classes('bite-avatar')
                                    if chat.get('online'):
                                        ui.element('span').classes('bite-online-dot')
                                with ui.column().classes('gap-0 col'):
                                    with ui.row().classes('items-center gap-1 no-wrap'):
                                        ui.label(chat_name).style('font-weight:700;font-size:15px')
                                        if rk in state['muted_chats']:
                                            ui.label('🔕').classes('bite-muted-badge')
                                    ui.label(t('線上', 'Online') if chat.get('online') else t('最近上線', 'Active recently')).style('font-size:11px;color:#1d6b52' if chat.get('online') else 'font-size:11px;color:#75817c')
                                ui.button(
                                    t('雙語翻譯', 'Translate'),
                                    icon='translate',
                                    on_click=toggle_chat_auto_translate,
                                ).props('flat dense no-caps').classes('bite-trans-toggle is-on' if state['chat_auto_translate'] else 'bite-trans-toggle is-off').tooltip(
                                    t('跨語系訊息自動同時顯示原文與譯文', 'Auto-show original + translation for other languages')
                                )
                                if chat.get('profile_id') in HOST_PROFILES:
                                    ui.button(icon='person', on_click=lambda pid=chat['profile_id']: switch_view('profile', pid)).props('flat round dense').tooltip(t('查看好友主頁', 'View Profile'))
                            render_chat_messages(chat['messages'], room_key=rk, is_group=False, allow_reply=True)
                            render_chat_composer(
                                t(f"傳送訊息給 {chat_name}…", f"Message {chat_name}…"),
                                lambda val, fid=chat['id']: send_friend_message(fid, val),
                                lambda place, fid=chat['id']: send_friend_message(fid, '', place=place),
                                room_key=rk,
                            )
                elif state['active_group']:
                    group = next((g for g in state['groups'] if g['id'] == state['active_group']), None)
                    if group:
                        g_name = t_chat_text(group['name'], lang)
                        g_topic = t_chat_text(group['topic'], lang)
                        rk = f"group:{group['id']}"
                        with ui.column().classes('bite-chat-room gap-0'):
                            with ui.row().classes('bite-chat-header no-wrap'):
                                ui.button(icon='arrow_back', on_click=close_group_chat).props('flat round dense')
                                ui.label(group['avatar']).classes('bite-avatar')
                                with ui.column().classes('gap-0 col'):
                                    with ui.row().classes('items-center gap-1 no-wrap'):
                                        ui.label(g_name).style('font-weight:700;font-size:15px')
                                        if rk in state['muted_chats']:
                                            ui.label('🔕').classes('bite-muted-badge')
                                    ui.label(t(f"{group['members']} 位飯友・{g_topic}", f"{group['members']} foodies · {g_topic}")).style('font-size:11px;color:#75817c')
                                ui.button(
                                    t('雙語翻譯', 'Translate'),
                                    icon='translate',
                                    on_click=toggle_chat_auto_translate,
                                ).props('flat dense no-caps').classes('bite-trans-toggle is-on' if state['chat_auto_translate'] else 'bite-trans-toggle is-off')
                                with ui.button(icon='more_vert').props('flat round dense'):
                                    with ui.menu():
                                        ui.menu_item(t('退出群組', 'Leave Group'), on_click=lambda gid=group['id']: leave_group(gid)).style('color:#c0392b')
                            render_chat_messages(group['messages'], room_key=rk, is_group=True, allow_reply=True)
                            render_chat_composer(
                                t(f"在 {g_name} 傳送訊息…", f"Message {g_name}…"),
                                lambda val, gid=group['id']: send_group_message(gid, val),
                                lambda place, gid=group['id']: send_group_message(gid, '', place=place),
                                room_key=rk,
                            )
                elif state['active_stranger']:
                    req = next((s for s in state['stranger_chats'] if s['id'] == state['active_stranger']), None)
                    if req:
                        req_name = t_person_name(req['name'], lang)
                        rk = f"stranger:{req['id']}"
                        with ui.column().classes('bite-chat-room gap-0'):
                            with ui.row().classes('bite-chat-header no-wrap'):
                                ui.button(icon='arrow_back', on_click=close_stranger_chat).props('flat round dense')
                                ui.label(req['avatar']).classes('bite-avatar')
                                with ui.column().classes('gap-0 col'):
                                    ui.label(req_name).style('font-weight:700;font-size:15px')
                                    ui.label(t('陌生訊息請求', 'Message Request')).style('font-size:11px;color:#8a9991')
                                ui.button(
                                    t('雙語翻譯', 'Translate'),
                                    icon='translate',
                                    on_click=toggle_chat_auto_translate,
                                ).props('flat dense no-caps').classes('bite-trans-toggle is-on' if state['chat_auto_translate'] else 'bite-trans-toggle is-off')
                            render_chat_messages(req['messages'], room_key=rk, is_group=False, allow_reply=False)
                            with ui.row().classes('bite-stranger-bar no-wrap'):
                                ui.label(t('接受後即可開始回覆並移至好友列表', 'Accept to reply & move to your Friends list')).style('font-size:12px;color:#75817c')
                                with ui.row().classes('gap-2 no-wrap'):
                                    ui.button(t('刪除', 'Decline'), on_click=lambda sid=req['id']: dismiss_stranger(sid)).props('flat dense no-caps').style('color:#8a9991')
                                    ui.button(t('接受並回覆', 'Accept & Reply'), on_click=lambda sid=req['id']: accept_stranger(sid)).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:10px;padding:0 12px')
                else:
                    total_unread = sum(int(c.get('unread', 0)) for c in state['friend_chats'])
                    stranger_count = len(state['stranger_chats'])
                    stranger_cls = 'bite-msg-stranger has-items' if stranger_count > 0 else 'bite-msg-stranger is-empty'
                    if state['chat_mode'] == 'strangers':
                        stranger_cls += ' active'
                    stranger_label = (
                        (f'Requests {stranger_count}' if lang == 'en' else f'陌生訊息 {stranger_count}')
                        if stranger_count > 0
                        else t('陌生訊息', 'Requests')
                    )
                    msg_list_box = None

                    def _chat_recency_key(item: dict) -> float:
                        if item.get('last_ts') is not None:
                            try:
                                return float(item['last_ts'])
                            except (TypeError, ValueError):
                                pass
                        raw_t = str(item.get('last_time') or '').strip()
                        if raw_t in ('剛剛', 'Just now'):
                            return 10000.0
                        if '分鐘' in raw_t:
                            digits = ''.join(ch for ch in raw_t if ch.isdigit())
                            return 9900.0 - float(digits or 10) * 10.0
                        if '小時' in raw_t:
                            digits = ''.join(ch for ch in raw_t if ch.isdigit())
                            return 7000.0 - float(digits or 1) * 500.0
                        if '昨天' in raw_t:
                            return 3000.0
                        if '週' in raw_t:
                            return 1000.0
                        return 5000.0

                    def render_message_rows():
                        if msg_list_box is None:
                            return
                        msg_list_box.clear()
                        q = state['chat_search'].lower()
                        mode = state['chat_mode']
                        with msg_list_box:
                            if mode == 'strangers':
                                filtered_strangers = sorted(
                                    [
                                        s for s in state['stranger_chats']
                                        if not q
                                        or q in s['name'].lower()
                                        or q in t_person_name(s['name'], 'en').lower()
                                        or q in s['last_message'].lower()
                                        or q in t_chat_text(s['last_message'], 'en').lower()
                                    ],
                                    key=_chat_recency_key,
                                    reverse=True,
                                )
                                if not filtered_strangers:
                                    ui.label(t('目前沒有陌生訊息請求。', 'No message requests right now.')).classes('bite-empty w-full')
                                    return
                                with ui.column().classes('bite-chat-list w-full gap-0'):
                                    for req in filtered_strangers:
                                        s_ctx = f"stranger:{req['id']}"
                                        with ui.row().classes('bite-chat-row items-center w-full no-wrap').props(f'data-chat-ctx="{s_ctx}"').on('click', lambda _, sid=req['id']: open_stranger_chat(sid)):
                                            ui.label(req['avatar']).classes('bite-avatar')
                                            with ui.column().classes('gap-0 col'):
                                                with ui.row().classes('items-center gap-1 no-wrap'):
                                                    ui.label(t_person_name(req['name'], lang)).style('font-weight:700;font-size:14px;color:#52615a')
                                                    if s_ctx in state['muted_chats']:
                                                        ui.label('🔕').classes('bite-muted-badge')
                                                ui.label(t_chat_text(req['last_message'], lang)).style('font-size:12px;color:#8a9991')
                                            ui.label(t_term(req['last_time'], lang)).style('font-size:10px;color:#8a9991')
                                return

                            rows = []
                            if mode in ('all', 'friends'):
                                for c in state['friend_chats']:
                                    c_en = t_profile_name(c.get('profile_id'), c['name'], 'en')
                                    m_en = t_chat_text(c['last_message'], 'en')
                                    if not q or q in c['name'].lower() or q in c_en.lower() or q in c['last_message'].lower() or q in m_en.lower():
                                        rows.append(('friend', c))
                            if mode in ('all', 'groups'):
                                for g in state['groups']:
                                    if g['id'] in state['joined_groups']:
                                        g_en = t_chat_text(g['name'], 'en')
                                        gm_en = t_chat_text(g['last_message'], 'en')
                                        gt_en = t_chat_text(g.get('topic', ''), 'en')
                                        if not q or q in g['name'].lower() or q in g_en.lower() or q in g['last_message'].lower() or q in gm_en.lower() or q in g.get('topic', '').lower() or q in gt_en.lower():
                                            rows.append(('group', g))

                            rows.sort(key=lambda pair: _chat_recency_key(pair[1]), reverse=True)

                            if not rows and mode != 'groups':
                                ui.label(t('找不到符合的對話。', 'No matching chats found.')).classes('bite-empty w-full')
                            elif rows:
                                with ui.column().classes('bite-chat-list w-full gap-0'):
                                    for kind, item in rows:
                                        if kind == 'friend':
                                            f_ctx = f"friend:{item['id']}"
                                            with ui.row().classes('bite-chat-row items-center w-full no-wrap').props(f'data-chat-ctx="{f_ctx}"').on('click', lambda _, fid=item['id']: open_friend_chat(fid)):
                                                with ui.element('div').classes('bite-avatar-wrap'):
                                                    ui.label(item['avatar']).classes('bite-avatar')
                                                    if item.get('online'):
                                                        ui.element('span').classes('bite-online-dot')
                                                with ui.column().classes('gap-0 col'):
                                                    with ui.row().classes('items-center gap-1 no-wrap'):
                                                        ui.label(t_profile_name(item.get('profile_id'), item['name'], lang)).style('font-weight:700;font-size:14px;color:#172e29')
                                                        if f_ctx in state['muted_chats']:
                                                            ui.label('🔕').classes('bite-muted-badge')
                                                    ui.label(t_chat_text(item['last_message'], lang)).style('font-size:12px;color:#75817c')
                                                with ui.column().classes('items-end gap-1'):
                                                    ui.label(t_term(item['last_time'], lang)).style('font-size:10px;color:#75817c')
                                                    if item.get('unread', 0) > 0:
                                                        ui.label(str(item['unread'])).classes('bite-unread-pill')
                                        else:
                                            g_ctx = f"group:{item['id']}"
                                            with ui.row().classes('bite-chat-row items-center w-full no-wrap').props(f'data-chat-ctx="{g_ctx}"').on('click', lambda _, gid=item['id']: open_group(gid)):
                                                ui.label(item['avatar']).classes('bite-avatar')
                                                with ui.column().classes('gap-0 col'):
                                                    with ui.row().classes('items-center gap-1 no-wrap'):
                                                        ui.label(t_chat_text(item['name'], lang)).style('font-weight:700;font-size:14px;color:#172e29')
                                                        ui.label(t('群組', 'Group')).classes('bite-group-pill')
                                                        if g_ctx in state['muted_chats']:
                                                            ui.label('🔕').classes('bite-muted-badge')
                                                    ui.label(t_chat_text(item['last_message'], lang)).style('font-size:12px;color:#75817c')
                                                ui.label(t_term(item.get('last_time', ''), lang)).style('font-size:10px;color:#75817c')

                            if mode == 'groups':
                                other_groups = [
                                    g for g in state['groups']
                                    if g['id'] not in state['joined_groups']
                                    and (
                                        not q
                                        or q in g['name'].lower()
                                        or q in t_chat_text(g['name'], 'en').lower()
                                        or q in g.get('topic', '').lower()
                                        or q in t_chat_text(g.get('topic', ''), 'en').lower()
                                    )
                                ]
                                if other_groups:
                                    ui.label(t('探索群組', 'Discover Groups')).style('font-size:12px;font-weight:700;color:#75817c;margin:14px 0 4px')
                                    with ui.column().classes('bite-chat-list w-full gap-0'):
                                        for group in other_groups:
                                            with ui.row().classes('bite-chat-row items-center w-full no-wrap'):
                                                ui.label(group['avatar']).classes('bite-avatar')
                                                with ui.column().classes('gap-0 col'):
                                                    ui.label(t_chat_text(group['name'], lang)).style('font-weight:700;font-size:14px;color:#172e29')
                                                    ui.label(
                                                        f"{group['members']} foodies · {t_chat_text(group['topic'], lang)}"
                                                        if lang == 'en'
                                                        else f"{group['members']} 位飯友・{group['topic']}"
                                                    ).style('font-size:12px;color:#75817c')
                                                ui.button(t('加入', 'Join'), on_click=lambda _, gid=group['id']: join_group(gid)).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:10px;padding:0 12px')

                    def on_msg_search(value):
                        state['chat_search'] = (value or '').strip()
                        render_message_rows()

                    with ui.row().classes('items-center gap-2 w-full q-mb-sm no-wrap'):
                        ui.input(value=state['chat_search'], placeholder=t('搜尋好友、群組或訊息…', 'Search friends, groups, messages…'), on_change=lambda e: on_msg_search(e.value)).props('rounded outlined dense clearable').classes('col')
                        if total_unread > 0:
                            ui.button(t('全部已讀', 'Read All'), on_click=mark_all_friends_read).props('flat dense no-caps size=sm').style('color:#1d6b52;font-weight:600;flex:none')

                    with ui.element('div').classes('bite-msg-subbar'):
                        with ui.element('div').classes('bite-msg-subbar-left'):
                            ui.button(t('好友', 'Friends'), on_click=lambda: set_chat_mode('friends')).props('flat dense no-caps').classes('bite-msg-chip active' if state['chat_mode'] == 'friends' else 'bite-msg-chip')
                            ui.button(t('群組', 'Groups'), on_click=lambda: set_chat_mode('groups')).props('flat dense no-caps').classes('bite-msg-chip active' if state['chat_mode'] == 'groups' else 'bite-msg-chip')
                        with ui.element('div').classes('bite-msg-subbar-right'):
                            group_add_svg = (
                                '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                                'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
                                '<path d="M5.2 7H12.3A2.2 2.2 0 0 1 14.5 9.2V13.3A2.2 2.2 0 0 1 12.3 15.5H6.4L3 18.2V9.2A2.2 2.2 0 0 1 5.2 7Z"/>'
                                '<path d="M14.5 11.2H18.3A2.2 2.2 0 0 1 20.5 13.4V21.2L17.3 18.8H11.7A2.2 2.2 0 0 1 9.5 16.6V15.5"/>'
                                '<path d="M18.8 2.8V8.2M16.1 5.5H21.5"/>'
                                '</svg>'
                            )
                            with ui.button(on_click=lambda: group_dialog.open()).props('flat dense').classes('bite-msg-icon-btn').tooltip(t('建立群組', 'New Group')):
                                ui.html(group_add_svg, sanitize=False, tag='span')
                            ui.button(stranger_label, on_click=lambda: set_chat_mode('strangers')).props('flat dense no-caps').classes(stranger_cls)

                    msg_list_box = ui.column().classes('w-full gap-0')
                    render_message_rows()
            elif view == 'saved':
                loc = state['user_loc']
                saved_all = list(state['saved_places'].values())
                cur_sk = state.get('saved_kind_filter') or 'all'
                with ui.row().classes('items-center justify-between w-full no-wrap').style('padding:2px 0 8px'):
                    with ui.row().classes('items-center gap-1 no-wrap'):
                        ui.button(
                            icon='arrow_back',
                            on_click=lambda: toggle_top_view('saved'),
                        ).props('flat round dense').style('color:#14513f').tooltip(t('返回', 'Back'))
                        ui.label(t('珍藏餐廳列表', 'Saved Spots')).style('font-size:16px;font-weight:800;color:#172e29')
                        ui.label(t(f"（{len(saved_all)}）", f"({len(saved_all)})")).style('font-size:12px;font-weight:700;color:#75817c')
                    ui.button(
                        t('匯入 Google', 'Import'),
                        icon='cloud_download',
                        on_click=open_google_sync_dialog,
                    ).props('flat dense no-caps size=xs').style('color:#14513f;font-weight:700')

                saved_kind_tabs = (
                    ('all', t('全部', 'All')),
                    ('restaurant', t('美食', 'Food')),
                    ('cafe', t('咖啡館', 'Cafe')),
                    ('drink', t('飲料甜點', 'Drinks')),
                    ('bar', t('酒吧', 'Bar')),
                )
                with ui.row().classes('items-center gap-1 w-full no-wrap q-mb-sm').style('overflow-x:auto;scrollbar-width:none'):
                    for sk_k, sk_l in saved_kind_tabs:
                        is_sk = cur_sk == sk_k
                        ui.button(
                            sk_l,
                            color=None,
                            on_click=lambda k=sk_k: (state.__setitem__('saved_kind_filter', k), render_content()),
                        ).props('unelevated dense no-caps' if is_sk else 'flat dense no-caps').style(
                            'border-radius:999px;padding:0 12px;font-size:12px;font-weight:700;flex:none;height:30px;'
                            + ('background:#14513f;color:#fff' if is_sk else 'background:#eef3f0;color:#51615b')
                        )

                filtered_saved = [
                    p for p in saved_all
                    if cur_sk == 'all' or p.get('kind', 'restaurant') == cur_sk
                ]
                def _saved_dist(p):
                    if p.get('lat') is not None and p.get('lng') is not None:
                        return haversine_meters(loc['lat'], loc['lng'], float(p['lat']), float(p['lng']))
                    return 999999.0
                filtered_saved.sort(key=_saved_dist)

                if not filtered_saved:
                    with ui.column().classes('bite-empty w-full items-center gap-2'):
                        ui.label(
                            t('還沒有珍藏餐廳，逛到喜歡的店家按 ☆ 就能收藏進來！', 'No saved spots yet—tap ☆ on any place to save it.')
                            if not saved_all
                            else t('這個分類目前沒有珍藏的店家。', 'No saved spots in this category.')
                        )
                        if not saved_all:
                            ui.button(t('去探索美食', 'Explore Spots'), color=None, on_click=lambda: switch_view('discover')).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:999px;padding:0 16px;font-weight:700')
                else:
                    with ui.column().classes('w-full gap-2'):
                        for sp in filtered_saved:
                            sp_dist_m = _saved_dist(sp)
                            sp_dist_txt = format_distance_i18n(sp_dist_m, lang) if sp_dist_m < 999999 else ''
                            sp_photo = sp.get('thumb_url') or sp.get('photo_url') or ''
                            with ui.row().classes('bite-event w-full items-center gap-3 no-wrap').style('padding:10px 12px;margin-bottom:0;cursor:pointer').on('click', lambda _, place=sp: open_place_detail(place)):
                                if sp_photo:
                                    ui.image(sp_photo).style('width:58px;height:58px;border-radius:11px;object-fit:cover;flex:none')
                                with ui.column().classes('gap-0 col').style('min-width:0'):
                                    ui.label(t_place_name(sp, lang)).style('font-size:14px;font-weight:700;color:#172e29;white-space:nowrap;overflow:hidden;text-overflow:ellipsis')
                                    meta_s = [f"★ {sp.get('rating', '4.6')}"]
                                    if sp.get('price'):
                                        meta_s.append(sp['price'])
                                    if sp_dist_txt:
                                        meta_s.append(sp_dist_txt if lang == 'en' else f"距離 {sp_dist_txt}")
                                    ui.label('・'.join(meta_s)).style('font-size:11.5px;color:#57665f;font-weight:600;margin-top:2px')
                                with ui.row().classes('items-center gap-0 no-wrap').style('flex:none'):
                                    ui.button(
                                        icon='near_me',
                                        on_click=lambda _, place=sp: show_place(place),
                                    ).props('flat round dense size=sm').style('color:#14513f').on('click.stop', lambda: None).tooltip(t('在地圖查看', 'Show on Map'))
                                    ui.button(
                                        icon='star',
                                        on_click=lambda _, place=sp: (toggle_saved_place(place['id'], extra_place=place), render_content()),
                                    ).props('flat round dense size=sm').style('color:#14513f').on('click.stop', lambda: None).tooltip(t('取消珍藏', 'Remove'))

            elif view == 'notifications':
                # 最上方純返回鍵橫欄（無標題文字）
                with ui.row().classes('items-center w-full no-wrap').style('padding:2px 0 6px'):
                    ui.button(
                        icon='arrow_back',
                        on_click=lambda: toggle_top_view('notifications'),
                    ).props('flat round dense').style('color:#14513f').tooltip(t('返回', 'Back'))

                # 通知分類篩選 Tag（由左到右：全部、留言、我追蹤的用戶、追蹤要求）
                cur_nf = state.get('notif_filter') or 'all'
                notif_tabs = (
                    ('all', t('全部', 'All')),
                    ('comments', t('留言', 'Comments')),
                    ('following', t('我追蹤的用戶', 'Following')),
                    ('requests', t('追蹤要求', 'Requests')),
                )
                with ui.row().classes('items-center gap-1 w-full no-wrap q-mb-sm').style('overflow-x:auto;scrollbar-width:none;padding-bottom:2px'):
                    for nf_k, nf_lbl in notif_tabs:
                        is_nf = cur_nf == nf_k
                        ui.button(
                            nf_lbl,
                            color=None,
                            on_click=lambda k=nf_k: set_notif_filter(k),
                        ).props('unelevated dense no-caps' if is_nf else 'flat dense no-caps').style(
                            'border-radius:999px;padding:0 12px;font-size:12px;font-weight:700;flex:none;height:30px;'
                            + ('background:#14513f;color:#fff' if is_nf else 'background:#eef3f0;color:#51615b')
                        )

                if not state['notifications_enabled']:
                    ui.label(t(
                        '🔕 目前通知提醒已關閉，可至「更多 → 設定」重新開啟。',
                        '🔕 Notifications are muted. Turn them back on in More → Settings.',
                    )).style('font-size:12px;color:#75817c;background:#eef2ee;padding:10px 12px;border-radius:12px;margin-bottom:10px;width:100%')

                shown_notifs = []
                for orig_i, n_item in enumerate(state['notifications']):
                    n_ico = n_item[0]
                    n_title = n_item[1]
                    n_detail = n_item[2]
                    n_cat = n_item[3] if len(n_item) >= 4 else 'following'
                    if cur_nf == 'all' or n_cat == cur_nf:
                        shown_notifs.append((orig_i, n_ico, n_title, n_detail, n_cat))

                if not shown_notifs:
                    ui.label(t('目前這個分類沒有通知。', 'No notifications in this category yet.')).classes('bite-empty w-full')
                else:
                    for orig_i, icon, title, detail, n_cat in shown_notifs:
                        with ui.row().classes('bite-notice w-full items-center justify-between no-wrap'):
                            with ui.row().classes('items-center gap-3 col no-wrap').style('min-width:0'):
                                ui.label(icon).classes('bite-notice-icon')
                                with ui.column().classes('gap-0 col').style('min-width:0'):
                                    ui.label(t_chat_text(title, lang)).style('font-weight:600;font-size:13px')
                                    ui.label(t_chat_text(detail, lang)).style('font-size:11px;color:#75817c')
                            if n_cat == 'requests':
                                with ui.row().classes('items-center gap-1 no-wrap').style('flex:none'):
                                    ui.button(
                                        t('確認', 'Accept'),
                                        color=None,
                                        on_click=lambda idx=orig_i: handle_follow_request(idx, True),
                                    ).props('unelevated dense no-caps size=xs').style('background:#14513f;color:#fff;border-radius:999px;padding:0 10px;font-weight:700')
                                    ui.button(
                                        t('刪除', 'Ignore'),
                                        color=None,
                                        on_click=lambda idx=orig_i: handle_follow_request(idx, False),
                                    ).props('flat dense no-caps size=xs').style('background:#eef2ef;color:#5c6d66;border-radius:999px;padding:0 8px;font-weight:600')
            elif view == 'profile':
                preview_id = state['profile_preview']
                if preview_id:
                    raw_p = HOST_PROFILES[preview_id]
                    p_name = t_profile_name(preview_id, raw_p['name'], lang)
                    p_age = t_profile_field(preview_id, 'age', raw_p['age'], lang)
                    p_area = t_profile_field(preview_id, 'area', raw_p['area'], lang)
                    p_bio = t_profile_field(preview_id, 'bio', raw_p['bio'], lang)
                    host_posts = posts_for_creator(preview_id)
                    with ui.element('div').classes('bite-profile-head'):
                        with ui.row().classes('items-center gap-3'):
                            ui.avatar(raw_p['avatar'],color='green-2',text_color='green-10').props('size=62px')
                            with ui.column().classes('gap-0'):
                                ui.label(p_name).style('font-weight:700;font-size:18px')
                                ui.label(f"{p_age} · {p_area}" if lang == 'en' else f"{p_age}・{p_area}").style('font-size:12px;color:#75817c')
                            ui.space()
                            ui.button(t('傳訊息', 'Message'),icon='forum',on_click=lambda pid=preview_id:start_dm_with_profile(pid)).props('outline dense no-caps')
                            ui.button(t('我的頁面', 'My Profile'),on_click=lambda:switch_view('profile')).props('flat dense no-caps')
                        ui.label(p_bio).style('font-size:13px;margin-top:12px')
                        with ui.row().classes('gap-7 q-mt-md'):
                            for label, number in raw_p['stats']:
                                shown_num = str(len(host_posts)) if label == '貼文' else number
                                with ui.column().classes('items-center gap-0'):
                                    ui.label(shown_num).style('font-weight:700')
                                    ui.label(t_term(label, lang)).style('font-size:11px;color:#75817c')
                        if raw_p['foods']:
                            with ui.row().classes('flex-wrap gap-2 q-mt-md'):
                                for food in raw_p['foods']:
                                    ui.label(t_term(food, lang)).classes('bite-tag')
                    with ui.row().classes('items-center justify-between w-full q-mb-sm'):
                        ui.label(t(f"{p_name}的日常", f"{p_name}'s Moments")).classes('bite-section-title')
                        render_layout_dropdown()
                    if host_posts:
                        render_posts_collection(host_posts)
                    else:
                        ui.label(t('這位飯友還沒有公開貼文。', 'No public posts yet.')).classes('bite-empty w-full')
                else:
                    profile = state['profile']
                    my_name = t_profile_name('me', profile['name'], lang)
                    my_bio = t_profile_field('me', 'bio', profile['bio'], lang)
                    my_posts = posts_for_creator('me')
                    with ui.element('div').classes('bite-profile-head'):
                        # 上方 IG 風格：左側頭像、右側三欄數據（數字在上、文字在下）
                        with ui.row().classes('items-center w-full gap-4 no-wrap'):
                            ui.avatar(profile['name'][:1] or '林', color='green-2', text_color='green-10').props('size=64px').style('flex:none')
                            with ui.row().classes('items-center justify-around col no-wrap'):
                                for s_num, s_lbl in (
                                    (str(len(my_posts)), t('貼文', 'Posts')),
                                    ('126', t('粉絲', 'Followers')),
                                    (str(len(state['saved_places'])), t('餐廳', 'Spots')),
                                ):
                                    with ui.column().classes('items-center gap-0'):
                                        ui.label(s_num).classes('bite-ig-stat-num')
                                        ui.label(s_lbl).classes('bite-ig-stat-lbl')

                        # 名稱＋編輯按鈕
                        with ui.row().classes('items-center justify-between w-full q-mt-sm no-wrap'):
                            ui.label(my_name).style('font-weight:800;font-size:17px;color:#172e29')
                            ui.button(t('編輯主頁', 'Edit'), icon='edit', on_click=open_profile_editor).props('outline dense no-caps size=sm').style('border-radius:999px;padding:0 10px;color:#14513f')

                        # 自介移到社交連結與 Tag 上方
                        ui.label(my_bio or t('尚未填寫個人簡介', 'Add a short foodie bio')).style('font-size:13px;color:#2b3e36;line-height:1.5;margin-top:6px')

                        # 社交軟體連結 Tag（只顯示各平台 Icon＋ID 超連結，不寫平台名稱文字）
                        ig_svg = '<svg viewBox="0 0 24 24" width="15" height="15" style="display:block;flex:none"><defs><linearGradient id="igG" x1="0" y1="1" x2="1" y2="0"><stop offset="0%" stop-color="#f58529"/><stop offset="50%" stop-color="#dd2a7b"/><stop offset="100%" stop-color="#8134af"/></linearGradient></defs><rect x="2" y="2" width="20" height="20" rx="5.5" fill="url(#igG)"/><circle cx="12" cy="12" r="4.2" fill="none" stroke="#fff" stroke-width="1.9"/><circle cx="17.3" cy="6.7" r="1.2" fill="#fff"/></svg>'
                        th_svg = '<svg viewBox="0 0 24 24" width="15" height="15" style="display:block;flex:none"><rect x="2" y="2" width="20" height="20" rx="5.5" fill="#111111"/><text x="12" y="16.5" text-anchor="middle" fill="#fff" font-size="13.5" font-weight="800" font-family="sans-serif">@</text></svg>'
                        tt_svg = '<svg viewBox="0 0 24 24" width="15" height="15" style="display:block;flex:none"><rect x="2" y="2" width="20" height="20" rx="5.5" fill="#111111"/><path d="M14.2 6.5c.6 1.2 1.6 2 3 2.2v2.1c-1.1 0-2.1-.3-3-.9v4.5a3.7 3.7 0 1 1-3.7-3.7c.3 0 .6 0 .9.1v2.2a1.6 1.6 0 1 0 1 1.5V6.5h1.8z" fill="#fff"/></svg>'
                        xhs_svg = '<svg viewBox="0 0 24 24" width="15" height="15" style="display:block;flex:none"><rect x="2" y="2" width="20" height="20" rx="5.5" fill="#ff2442"/><path d="M7.5 8h9v1.8h-9zm0 3.3h9v1.8h-9zm0 3.3h6v1.8h-6z" fill="#fff"/></svg>'
                        socials = profile.get('socials') or [
                            (ig_svg, '@lin.eats.tw', 'https://instagram.com/lin.eats.tw'),
                            (th_svg, '@lin.eats.tw', 'https://www.threads.net/@lin.eats.tw'),
                            (tt_svg, '@lin.bites', 'https://www.tiktok.com/@lin.bites'),
                            (xhs_svg, '@lin_taipei', 'https://www.xiaohongshu.com/'),
                        ]
                        with ui.row().classes('flex-wrap gap-2 q-mt-sm'):
                            for s_svg, s_handle, s_url in socials:
                                ui.html(
                                    f'<a href="{s_url}" target="_blank" rel="noopener noreferrer" class="bite-social-chip">{s_svg}<span>{s_handle}</span></a>',
                                    sanitize=False,
                                )

                        # 個人特徵與喜好 Tag
                        traits = [profile.get(k) for k in ('smoking', 'drinking', 'mbti', 'zodiac') if profile.get(k)]
                        preferences = [*profile['foods'], *profile['styles']]
                        if traits or preferences:
                            with ui.row().classes('flex-wrap gap-2 q-mt-sm'):
                                for trait in traits:
                                    ui.label(t_term(trait, lang)).classes('bite-tag-trait')
                                for preference in preferences:
                                    ui.label(t_term(preference, lang)).classes('bite-tag')

                    # Google 帳號登入與 Google Maps 珍藏一鍵轉移卡片
                    guser = state.get('google_user')
                    with ui.element('div').classes('bite-event w-full').style('padding:12px 14px;background:#ffffff'):
                        if not guser:
                            with ui.row().classes('items-center justify-between w-full gap-2 no-wrap'):
                                with ui.row().classes('items-center gap-2 no-wrap').style('min-width:0'):
                                    ui.html(GOOGLE_G_SVG, sanitize=False, tag='span')
                                    with ui.column().classes('gap-0').style('min-width:0'):
                                        ui.label(t('登入 Google・一鍵搬家地圖珍藏', 'Sign in with Google · Import Maps')).style('font-size:13px;font-weight:700;color:#172e29')
                                        ui.label(t('把 Google Maps 星號與想去清單直接帶過來', 'Bring your Google Maps saved spots in 1 click')).style('font-size:11px;color:#62756c')
                                ui.button(t('登入轉移', 'Import'), on_click=open_google_sync_dialog).props('unelevated dense no-caps').style('background:#14513f;color:#fff;border-radius:999px;padding:0 12px;height:30px;flex:none;font-weight:700')
                        else:
                            with ui.row().classes('items-center justify-between w-full gap-2 no-wrap'):
                                with ui.row().classes('items-center gap-2 no-wrap').style('min-width:0'):
                                    ui.html(GOOGLE_G_SVG, sanitize=False, tag='span')
                                    with ui.column().classes('gap-0').style('min-width:0'):
                                        ui.label(t(f"已連結 Google：{guser['email']}", f"Google: {guser['email']}")).style('font-size:12px;font-weight:700;color:#14513f;white-space:nowrap;overflow:hidden;text-overflow:ellipsis')
                                        ui.label(t(f"目前已同步 {len(state['saved_places'])} 間珍藏餐廳", f"{len(state['saved_places'])} saved spots synced")).style('font-size:11px;color:#62756c')
                                ui.button(t('轉移珍藏', 'Import'), on_click=open_google_sync_dialog).props('outline dense no-caps').style('border-radius:999px;color:#14513f;padding:0 10px;height:28px;flex:none;font-weight:700')
                    with ui.row().classes('items-center justify-between w-full q-mb-sm'):
                        ui.label(t('日常', 'Moments')).classes('bite-section-title')
                        with ui.row().classes('items-center gap-2'):
                            render_layout_dropdown()
                            with ui.button(icon='add').props('flat round dense').classes('bite-top-discover-search').tooltip(t('建立串文', 'New Post')):
                                with ui.menu().props('anchor="bottom right" self="top right" :offset="[0, 6]"').classes('bite-layout-menu'):
                                    with ui.menu_item(on_click=lambda: open_post_composer(collab=False)).style('border-radius:10px'):
                                        with ui.row().classes('items-center gap-2 no-wrap'):
                                            ui.icon('edit_note', size='18px').style('color:#14513f')
                                            ui.label(t('發布貼文', 'New Post')).style('font-size:13px;font-weight:700;color:#172e29')
                                    with ui.menu_item(on_click=lambda: open_post_composer(collab=True)).style('border-radius:10px'):
                                        with ui.row().classes('items-center gap-2 no-wrap'):
                                            ui.icon('group_add', size='18px').style('color:#14513f')
                                            ui.label(t('聯合打卡', 'Co-authored Check-in')).style('font-size:13px;font-weight:700;color:#172e29')
                    if my_posts:
                        render_posts_collection(my_posts)
                    else:
                        ui.label(t('還沒有屬於你的打卡日常，點右上角發布第一篇吧！', 'No moments yet—tap + to share your first food spot!')).classes('bite-empty w-full')
            elif view == 'more':
                is_en = lang == 'en'
                info_bang_svg = (
                    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
                    '<circle cx="12" cy="12" r="9.5"/>'
                    '<line x1="12" y1="8" x2="12" y2="12.6"/>'
                    '<circle cx="12" cy="16.2" r="0.85" fill="currentColor" stroke="none"/>'
                    '</svg>'
                )

                def render_setting_title(title_text, note_text):
                    with ui.row().classes('items-center gap-1 no-wrap'):
                        ui.label(title_text).style('font-size:14px;font-weight:700;color:#172e29')
                        with ui.button().props('flat round dense').classes('bite-info-icon-btn'):
                            ui.html(info_bang_svg, sanitize=False, tag='span')
                            with ui.menu().props('anchor="bottom left" self="top left" :offset="[0, 6]"').classes('bite-info-popover'):
                                ui.label(note_text).style('white-space:pre-line')

                with ui.element('section').classes('bite-event w-full'):
                    with ui.row().classes('items-center gap-2 q-mb-sm'):
                        ui.icon('settings', size='22px').style('color:#14513f')
                        ui.label('Settings' if is_en else '設定').style('font-size:17px;font-weight:700;color:#172e29')

                    with ui.column().classes('w-full gap-2'):
                        render_setting_title(
                            'Language' if is_en else '語言切換',
                            'Switch between pure Traditional Chinese (Chinese-only map labels) and natural English across the entire app.'
                            if is_en
                            else '繁體中文模式會讓地圖僅顯示純中文地名與路名（不含英文）；切至 English 則全面切換為自然英文介面與地圖。',
                        )
                        with ui.row().classes('bite-find-tabs w-full'):
                            for lang_key, lang_label in (('zh', '繁體中文'), ('en', 'English')):
                                active_style = 'background:#14513f;color:white' if state['lang'] == lang_key else 'background:transparent;color:#51615b'
                                ui.button(lang_label, on_click=lambda lang_key=lang_key: set_language(lang_key)).props('flat no-caps').style(f'width:100%;{active_style}')

                    ui.separator().classes('q-my-md')

                    with ui.column().classes('w-full gap-2'):
                        render_setting_title(
                            'Map Settings' if is_en else '地圖設定',
                            '• Minimal: main roads & districts only\n• Clean: adds side streets, road names & MRT stations\n• Full: adds rail lines, alleys, rivers & landmarks'
                            if is_en
                            else '• 極簡：純淨底圖、主要幹道與大區名\n• 簡潔：加小街道、主路名、捷運站與柔和建築\n• 完整：加鐵路線、巷弄名、河川名與周邊地標',
                        )
                        with ui.element('div').classes('bite-detail-tabs'):
                            t_detail = LANG_TEXT['en' if is_en else 'zh']['detail']
                            for style_key in ('minimal', 'balanced', 'detailed'):
                                cls = 'active' if style_key == state['map_style'] else ''
                                ui.button(t_detail[style_key], on_click=lambda style_key=style_key: (set_map_style(style_key), render_content())).props('flat dense no-caps').classes(cls)

                        with ui.row().classes('items-center justify-between w-full q-mt-sm'):
                            ui.switch('Show preferred tags only' if is_en else '僅顯示喜好標籤之餐廳', value=state['only_preferred'], on_change=lambda e: set_only_preferred(e.value)).props('dense color=primary')
                            ui.button('Edit tags' if is_en else '編輯標籤', on_click=open_profile_editor).props('flat dense no-caps size=sm').style('color:#1d6b52;font-weight:600')
                        prefs = current_preferences()
                        with ui.row().classes('flex-wrap gap-1 w-full'):
                            if prefs:
                                for pref in prefs:
                                    ui.label(t_term(pref, lang)).classes('bite-tag')
                            else:
                                ui.label('No taste tags yet—tap Edit tags to add some.' if is_en else '尚未設定喜好標籤，請點「編輯標籤」新增。').style('font-size:11px;color:#75817c')

                        ui.switch('Always pin saved spots' if is_en else '珍藏餐廳固定顯示在地圖上', value=state['pin_saved'], on_change=lambda e: set_pin_saved(e.value)).props('dense color=amber-8').classes('q-mt-xs')
                        saved_items = list(state['saved_places'].values())
                        ui.label(
                            (f"Saved spots ({len(saved_items)} · pinned)" if is_en else f"已珍藏餐廳（{len(saved_items)} 間・固定釘選於地圖）")
                            if state['pin_saved']
                            else (f"Saved spots ({len(saved_items)})" if is_en else f"已珍藏餐廳（{len(saved_items)} 間）")
                        ).style('font-size:11px;color:#75817c;font-weight:600')
                        with ui.column().classes('bite-saved-list gap-1'):
                            if not saved_items:
                                ui.label('Star any spot on the map to save it.' if is_en else '點擊地圖地標或附近店家的星號即可珍藏。').style('font-size:11px;color:#75817c')
                            else:
                                for place in saved_items:
                                    with ui.row().classes('bite-saved-row w-full').on('click', lambda _, place=place: show_place(place)):
                                        ui.label(f"★ {t_place_name(place, lang)}").style('font-size:12px;font-weight:700;color:#172e29')
                                        ui.button(icon='close', on_click=lambda _, pid=place['id']: toggle_saved_place(pid)).props('flat round dense size=xs').on('click.stop', lambda: None).tooltip(t('移除珍藏', 'Remove'))

                    ui.separator().classes('q-my-md')

                    with ui.column().classes('bite-chat-list w-full gap-0'):
                        guser = state.get('google_user')
                        with ui.row().classes('bite-chat-row items-center justify-between w-full no-wrap').on('click', open_google_sync_dialog):
                            with ui.row().classes('items-center gap-3'):
                                ui.html(GOOGLE_G_SVG, sanitize=False, tag='span')
                                with ui.column().classes('gap-0'):
                                    ui.label('Google Sign-In & Saved Places Import' if is_en else 'Google 帳號與珍藏一鍵轉移').style('font-size:13px;font-weight:700;color:#172e29')
                                    ui.label(
                                        (f"Signed in as {guser['email']}" if guser else 'Sign in & transfer your Google Maps saved spots')
                                        if is_en
                                        else (f"已登入：{guser['email']}（點此匯入更多珍藏）" if guser else '登入 Google 並把 Google Maps 珍藏一鍵搬過來')
                                    ).style('font-size:11px;color:#75817c')
                            ui.icon('chevron_right', size='20px').style('color:#75817c')
                        with ui.row().classes('bite-chat-row items-center justify-between w-full no-wrap').style('cursor:default'):
                            with ui.row().classes('items-center gap-3'):
                                ui.icon('notifications' if state['notifications_enabled'] else 'notifications_off', size='20px').style('color:#1d6b52' if state['notifications_enabled'] else 'color:#8a9991')
                                with ui.column().classes('gap-0'):
                                    ui.label('Notifications' if is_en else '通知提醒').style('font-size:13px;font-weight:700;color:#172e29')
                                    ui.label(
                                        ('On · Meetup invites & post activity' if state['notifications_enabled'] else 'Muted')
                                        if is_en
                                        else ('已啟動：接收飯局邀請與互動通知' if state['notifications_enabled'] else '已關閉：暫停通知提醒')
                                    ).style('font-size:11px;color:#75817c')
                            ui.switch(value=state['notifications_enabled'], on_change=lambda e: set_notifications_enabled(e.value)).props('dense color=primary')
                        with ui.row().classes('bite-chat-row items-center justify-between w-full no-wrap').on('click', lambda: gmap_dialog.open()):
                            with ui.row().classes('items-center gap-3'):
                                ui.icon('public', size='20px').style('color:#1d6b52')
                                with ui.column().classes('gap-0'):
                                    ui.label('Google Maps Connection' if is_en else 'Google Maps 連線設定').style('font-size:13px;font-weight:700;color:#172e29')
                                    ui.label(state['places_message']).style('font-size:11px;color:#75817c')
                            ui.icon('chevron_right', size='20px').style('color:#75817c')

    apply_language_ui()
    update_notification_bell()
    update_google_status_ui()
    refresh_map_display(push_to_js=False)
    render_content()
    await ui.context.client.connected()
    init_js_places = [localize_place(p, cur_lang()) for p in state['visible_places']]
    await ui.run_javascript('window.foodMap.init('+json.dumps(init_js_places,ensure_ascii=True)+','+json.dumps(state['map_style'])+','+json.dumps(state['lang'])+')',timeout=30)
    push_districts_to_map()
    await ui.run_javascript(f'window.foodGestures && (window.foodGestures.init(), window.foodGestures.setTabIndex({tab_order.index(state["view"]) if state["view"] in tab_order else 2}, true))', timeout=10)
    await load_places(state['user_loc']['lat'], state['user_loc']['lng'], 1200, 'all', '', quiet=True)