"""自然情境化中英文雙語翻譯模組（繁體中文 ↔ 道地英文語氣）。"""
import json
import re
from urllib import parse, request

_CJK_RE = re.compile(r'[\u4e00-\u9fff]')
_LATIN_RE = re.compile(r'[A-Za-z]')
_TRANSLATE_CACHE: dict[tuple[str, str], str] = {}

# 英文示範訊息 → 自然繁體中文（供跨語系對話與雙語同時顯示）
CHAT_TEXT_ZH: dict[str, str] = {
    "Hey! Just landed in Taipei—any must-try beef noodle spots near NTU?": '嗨！剛到台北，台大附近有推薦必吃的牛肉麵嗎？',
    "Let's grab dinner tonight if you're free!": '你今晚有空的話一起吃晚餐吧！',
    "Sounds awesome! I'll check out Gongguan around 7 PM.": '聽起來超讚！我晚上七點左右去公館晃晃。',
    "📍 Let's hit this spot!": '📍 約這家！',
    '🕒 Almost there!': '🕒 我快到了',
    '😋 Looks so good!': '😋 看起來超好吃',
    '🍻 See you after work!': '🍻 下班見！',
}

# 標籤、分類、預算、習慣、星座與常用詞彙（依生活語境而非直譯）
TERM_EN: dict[str, str] = {
    # 吸菸／喝酒習慣
    '🚭 拒煙': '🚭 Smoke-free',
    '不介意二手菸': 'Fine with smoke',
    '偶爾抽菸': 'Social smoker',
    '🍷 愛喝酒': '🍷 Love drinks',
    '🥂 偶爾小酌': '🥂 Casual drinker',
    '🍵 滴酒不沾': '🍵 Alcohol-free',
    # 12 星座
    '♈ 牡羊': '♈ Aries',
    '♉ 金牛': '♉ Taurus',
    '♊ 雙子': '♊ Gemini',
    '♋ 巨蟹': '♋ Cancer',
    '♌ 獅子': '♌ Leo',
    '♍ 處女': '♍ Virgo',
    '♎ 天秤': '♎ Libra',
    '♏ 天蠍': '♏ Scorpio',
    '♐ 射手': '♐ Sagittarius',
    '♑ 摩羯': '♑ Capricorn',
    '♒ 水瓶': '♒ Aquarius',
    '♓ 雙魚': '♓ Pisces',
    # 食物與風格標籤
    '台式小吃': 'Taiwanese Eats',
    '牛肉麵': 'Beef Noodles',
    '火鍋': 'Hot Pot',
    '日式料理': 'Japanese',
    '韓式料理': 'Korean',
    '熱炒': 'Stir-Fry',
    '燒肉': 'BBQ & Grill',
    '海鮮': 'Seafood',
    '甜點': 'Desserts',
    '咖啡': 'Coffee',
    '素食': 'Vegetarian',
    '串燒': 'Yakitori',
    '酒吧小食': 'Bar Bites',
    '家常台菜': 'Home-style Taiwanese',
    '拉麵': 'Ramen',
    '巷弄小店': 'Hidden Gems',
    '一個人友善': 'Solo-Friendly',
    '深夜食堂': 'Late-Night Eats',
    '平價高 CP': 'Great Value',
    '在地老店': 'Local Classics',
    '約會餐廳': 'Date Night',
    '酒吧微醺': 'Cocktail Bars',
    '蔬食友善': 'Plant-Forward',
    '早午餐': 'Brunch',
    # 飯局目的與預算
    '不限': 'Any',
    '朋友聚餐': 'Hangout',
    '交友': 'Meet New People',
    '約會': 'Date Night',
    '下班小酌': 'After-Work Drinks',
    '純吃飯': 'Just Good Food',
    '找飯友': 'Food Buddy',
    '$300 以下': 'Under NT$300',
    '$300–600': 'NT$300–600',
    '$600 以上': 'NT$600+',
    # 熱門小標籤
    '排隊人氣': 'Worth the Line',
    '必吃熱湯': 'Must-Try Broth',
    '米其林必比登': 'Bib Gourmand',
    '在地人推薦': 'Local Favorite',
    '經典老店': 'Classic Spot',
    '高分靜謐': 'Quiet Gem',
    '人氣排隊王': 'Top Crowd Pick',
    '現桿必吃': 'Fresh Handmade',
    '夜市超人氣': 'Night Market Hit',
    '必吃米糕': 'Signature Rice',
    '酥脆現炸': 'Crispy & Fresh',
    '收尾必喝': 'Sweet Finale',
    '師大代表': 'Shida Staple',
    '剛出爐必搶': 'Fresh Off the Pan',
    '冰火必點': 'Hot-Cold Classic',
    '蒜香宵夜': 'Garlic Late-Night',
    '紅燒經典': 'Braised Classic',
    '超高人氣': 'Fan Favorite',
    '麥芽花生': 'Malt & Peanut',
    '世界名店': 'Iconic Spot',
    '人氣家常': 'Comfort Classic',
    '赤峰必排': 'Chifeng Hit',
    '布丁必點': 'Must-Try Pudding',
    '假日熱門': 'Weekend Hit',
    '微醺首選': 'Best for Drinks',
    '下班必約': 'After-Work Go-To',
    '濃郁熱湯': 'Rich Broth',
    '炭焙必喝': 'Roasted Tea Pick',
    '入口必買': 'Gate Must-Buy',
    '暖胃名攤': 'Hearty Herbal Soup',
    '百年老店': 'Century-Old Spot',
    '冰鎮入味': 'Chilled & Savory',
    # 商圈類型與定位點
    '商圈': 'District',
    '夜市': 'Night Market',
    '台灣大學（公館）': 'NTU (Gongguan)',
    '萬華・南機場附近': 'Wanhua · Nanjichang',
    '中山捷運站': 'Zhongshan Station',
    '信義威秀商圈': 'Xinyi District',
    '松山・饒河周邊': 'Songshan · Raohe',
    '新莊（宏匯／廟街）': 'Xinzhuang (Honhui / Temple St)',
    '目前 GPS 位置': 'Current GPS Location',
    # 常用時間詞
    '剛剛': 'Just now',
    '現在': 'Now',
    '昨天': 'Yesterday',
    '週一': 'Mon',
    '5 分鐘前': '5m ago',
    '8 分鐘前': '8m ago',
    '12 分鐘前': '12m ago',
    '18 分鐘': '18m ago',
    '38 分鐘前': '38m ago',
    '1 小時前': '1h ago',
    '2 小時前': '2h ago',
    '3 小時前': '3h ago',
    '今晚 19:30': 'Tonight 7:30 PM',
    '週六 12:00': 'Sat 12:00 PM',
    '週五 21:00': 'Fri 9:00 PM',
    '昨天 21:12': 'Yesterday 9:12 PM',
    '昨天 22:05': 'Yesterday 10:05 PM',
    '時間待確認': 'Time TBD',
    # 檢舉原因
    '垃圾廣告或推銷內容': 'Spam or promotion',
    '不實店家或價格資訊': 'Inaccurate spot or price info',
    '不當、冒犯或騷擾言論': 'Inappropriate or abusive content',
    '重複或洗版內容': 'Duplicate or repetitive post',
    # 快捷回覆
    '📍 約這家！': "📍 Let's hit this spot!",
    '🕒 我快到了': '🕒 Almost there!',
    '😋 看起來超好吃': '😋 Looks so good!',
    '🍻 下班見！': '🍻 See you after work!',
    # 預設標籤
    '一個人的咖啡時光': 'SoloCoffee',
    '雨天療癒': 'RainyDayComfort',
    '今晚有人嗎': 'AnyoneUpTonight',
    '聯合打卡': 'CoCheckIn',
    '拉麵控': 'RamenLover',
    '我的日常': 'DailyBites',
    # 統計與常用詞
    '貼文': 'Posts',
    '飯友': 'Buddies',
    '飯局': 'Meetups',
    '未設定': 'Flexible',
    '台北': 'Taipei',
    '公館': 'Gongguan',
    '信義區': 'Xinyi',
    '老張牛肉麵': 'Lao Zhang Beef Noodles',
    '公館拉麵': 'Gongguan Ramen',
    '目前位置': 'Current location',
    '目的地': 'Destination',
    '依照附近熱門店家安排': 'Curated from top spots nearby',
    '一起探索好吃的店': 'Exploring tasty spots together',
    '開始新的吃飯對話吧！': 'Start a foodie chat!',
    # 照片主題與拼貼選項
    '🍽️ 聚餐美食＋好友合照': '🍽️ Friends & Feast',
    '☕ 咖啡日常＋氛圍': '☕ Cafe & Cozy Vibes',
    '🍸 微醺舉杯＋酒場': '🍸 Drinks & Night Out',
    '🍜 熱湯拉麵＋小菜': '🍜 Ramen & Comfort Bowls',
    '🖼️ 三圖拼貼': '🖼️ 3-Photo Split',
    '⊞ 四圖網格': '⊞ 4-Photo Grid',
    '📷 單張照片': '📷 Single Photo',
}

NAME_ZH_TO_EN: dict[str, str] = {
    '林同學': 'Lin',
    '小安': 'Anna',
    '阿凱': 'Kai',
    '米米散步中': 'Mimi Walks',
    '阿哲的下班地圖': "Zhe's After-Work Map",
    '小魚今天吃什麼': 'Fish Eats',
    '甜點控小柔': 'Chloe (Dessert Lover)',
    '拉麵獵人小宇': 'Leo (Ramen Hunter)',
    'Alex': 'Alex',
}

# 店家名稱與類型情境英文
PLACE_EN: dict[str, tuple[str, str]] = {
    'noodle': ('Lao Zhang Beef Noodles · Gongguan', 'Beef Noodles · Late-Night Soup'),
    'bar': ('Island Cocktail Bar · Xinyi', 'Cocktail Bar · Cozy Vibes'),
    'rice': ("Grandma's Kitchen · Zhongshan", 'Home-style Taiwanese · Hidden Gem'),
    'tea-oolong': ('Mountain Mist Oolong Tea', 'Handcrafted Tea · Roasted Oolong'),
    'tea-milk': ('Alleyway Milk Tea Shop', 'Fresh Milk Tea · Local Drinks'),
    'cafe-roast': ('Muguang Pour-Over Coffee', 'Specialty Coffee · Solo-Friendly'),
    'cafe-window': ('Afternoon Window Cafe', 'Desserts & Pour-Over Coffee'),
    'ramen-night': ('Yuya Chicken Paitan Ramen', 'Japanese Ramen · Late-Night'),
    'gg-guabao': ('Lan Jia Gua Bao', 'Taiwanese Pork Buns · Must-Try'),
    'gg-scallion': ('Xiong Ji Scallion Pancake', 'Street Food · Bib Gourmand'),
    'gg-shuiyuan': ('Shuiyuan Market Xiangji', 'Wok Stir-Fry · Great Value'),
    'gg-tofu': ('Longtan Tofu Pudding', 'Classic Taiwanese Dessert'),
    'nj-chicken': ('Shannei Chicken Rice', 'Street Food · Bib Gourmand'),
    'nj-dumpling': ('Lai Lai Dumplings', 'Fresh Handmade Dumplings'),
    'nj-sesame': ('A-Nan Sesame Oil Chicken', 'Late-Night · Hearty Soup'),
    'nj-ricecake': ('Xiaodi Tube Rice Pudding', 'Taiwanese Street Food · Classic'),
    'nj-oyster': ('Haojia Oyster Fritters', 'Crispy Street Fritters · Seafood'),
    'nj-tangyuan': ('Badong Sweet Rice Balls', 'Traditional Warm Dessert'),
    'sd-luwei': ('Lantern Braised Dishes', 'Taiwanese Luwei · Late-Night'),
    'sd-bun': ('Xu Ji Pan-Fried Buns', 'Crispy Shengjianbao · Street Food'),
    'sd-bolo': ('Hao Hao Wei Pineapple Bun', 'HK-Style Pastry · Sweet Treat'),
    'sd-chicken': ('Shiyuan Popcorn Chicken', 'Garlic Fried Chicken · Late-Night'),
    'yk-beef': ('Yongkang Beef Noodles', 'Iconic Braised Beef Noodles'),
    'yk-tianjin': ('Tianjin Scallion Pancake', 'Flaky Street Pancake'),
    'yk-baishui': ('Baishui Tofu Pudding', 'Artisan Dessert · Hidden Gem'),
    'yk-dtf': ('Din Tai Fung · Yongkang', 'World-Famous Soup Dumplings'),
    'zs-ramen': ('Chifeng Rich Paitan Ramen', 'Japanese Ramen · Solo-Friendly'),
    'zs-brunch': ('Nanxi Alley Brunch', 'Cozy Brunch · Date Spot'),
    'xy-yakitori': ('Sumibi Komachi · Xinyi', 'Charcoal Yakitori · Izakaya'),
    'rh-pepper': ('Fuzhou Pepper Bun', 'Crispy Oven-Baked Pork Bun'),
    'rh-ribs': ('Chen Dong Herbal Pork Ribs', 'Late-Night · Bib Gourmand'),
    'rh-noodle': ('Dongfa Oyster Vermicelli', 'Century-Old Street Classic'),
    'rh-luwei': ('A-Guo Chilled Luwei', 'Savory Braised Bites · Bib Gourmand'),
    # 新莊與生活特點站點（公園、Shopping Mall、夜市、在地美食）
    'xz-cafe': ('Rifeng Pour-Over Coffee · Xinzhuang', 'Specialty Coffee · Retro Garage Cafe'),
    'xz-noodle': ('Xinzhuang Old Street Beef Noodles', 'Braised Beef Noodles · Local Classic'),
    'xz-ramen': ('Xinzhuang Counter Paitan Ramen', 'Late-Night Ramen · Solo Counter'),
    'xz-park': ('Xinzhuang Sports Park & Lake', 'Park · Shaded Lakeside Walk'),
    'xz-honhui': ('Honhui Plaza Shopping Mall', 'Shopping Mall · Shops & Cinema'),
    'xz-temple': ('Xinzhuang Temple Street Night Market', 'Night Market · Historic Alley Eats'),
    'tp-daan-park': ("Da'an Forest Park", 'Park · Urban Green Stroll'),
    'tp-huashan': ('Huashan 1914 Creative Park', 'Park & Indie Exhibits · Chill Walk'),
    'tp-nanxi': ('Eslite Nanxi & Chifeng Mall', 'Shopping Mall · Books & Select Shops'),
    'tp-xinyi-mall': ('Xinyi Plaza & Songshan Eslite', 'Shopping Mall · Shops & Night Walk'),
    'tp-nj-market': ('Nanjichang Night Market Stroll', 'Night Market · Bib Gourmand Stalls'),
    'tp-rh-market': ('Raohe Street Night Market', 'Night Market · Temple Gate Classics'),
}

# 商圈／夜市自然英文
DISTRICT_EN: dict[str, dict[str, str]] = {
    'gongguan': {
        'name': 'Gongguan District',
        'rank_label': '#2 Taipei District',
        'summary': 'Lively campus food hub right by NTU—packed with gua bao, beef noodles, boba, and cozy cafes.',
    },
    'nanjichang': {
        'name': 'Nanjichang Night Market',
        'rank_label': '#1 Taipei Night Market',
        'summary': "Taipei locals' favorite budget night market, loaded with Bib Gourmand stalls and late-night comfort food.",
    },
    'shida': {
        'name': 'Shida Night Market',
        'rank_label': '#3 Taipei Night Market',
        'summary': 'Indie alleys meet night market bites—braised snacks, pan-fried buns, fried chicken, and late cafes.',
    },
    'yongkang': {
        'name': 'Yongkang Street',
        'rank_label': '#1 Taipei District',
        'summary': 'Iconic Taipei dining street famed for beef noodles, soup dumplings, scallion pancakes, and artisan sweets.',
    },
    'zhongshan': {
        'name': 'Zhongshan Nanxi',
        'rank_label': '#3 Taipei District',
        'summary': 'Walkable neighborhood full of indie ramen shops, home-style eateries, stylish brunch, and pour-over cafes.',
    },
    'xinyi': {
        'name': 'Xinyi District',
        'rank_label': '#4 Taipei District',
        'summary': 'Go-to spot for after-work cocktails, charcoal yakitori, late-night ramen, and upscale group dinners.',
    },
    'raohe': {
        'name': 'Raohe Night Market',
        'rank_label': '#2 Taipei Night Market',
        'summary': 'Classic temple-side night market famous for sizzling pepper buns, herbal pork ribs, and century-old vermicelli.',
    },
}

# 飯友角色自然英文
PROFILE_EN: dict[str, dict[str, str]] = {
    'me': {'name': 'Lin', 'bio': 'Taipei · Taking solo meals seriously', 'area': 'Taipei', 'age': '24'},
    'anna': {'name': 'Anna', 'bio': 'Always down to meet new foodies after work—yakitori & izakaya lover.', 'area': 'Taipei · Xinyi', 'age': '27'},
    'kai': {'name': 'Kai', 'bio': 'Ramen hunter who loves weekend strolls in search of hidden alley gems.', 'area': 'Taipei · Gongguan', 'age': '29'},
    'mimi': {'name': 'Mimi Walks', 'bio': 'Big fan of home-style Taiwanese dishes and quiet afternoon pour-overs.', 'area': 'Taipei · Zhongshan', 'age': '25'},
    'zhe': {'name': "Zhe's After-Work Map", 'bio': 'Collecting solo-friendly cocktail bars and late-night bites across Taipei.', 'area': 'Taipei · Xinyi', 'age': '30'},
    'fish': {'name': 'Fish Eats', 'bio': 'Hot noodle soups & old-school neighborhood gems. Rainy days = beef noodles.', 'area': 'Taipei · Gongguan', 'age': '26'},
    'alex': {'name': 'Alex', 'bio': 'NYC foodie visiting Taipei—hunting down beef noodles, night markets, and pour-over coffee.', 'area': 'Taipei · Da’an', 'age': '28'},
}

# 貼文自然道地英文（社群口吻，非生硬直譯）
POST_EN: dict[str, dict] = {
    'p0': {
        'place': 'Muguang Pour-Over Coffee',
        'text': 'Grabbed a quiet window seat for an afternoon Yirgacheffe pour-over. Super peaceful—just me, a book, and a great cup.',
        'comments': ['That window spot is the absolute best!'],
    },
    'p1': {
        'place': 'Lao Zhang Beef Noodles · Gongguan',
        'text': 'Rainy days practically call for a steaming bowl of braised beef noodles. Went with thick chewy noodles and finished every drop of broth. Any other Gongguan picks?',
        'comments': ['Their thick noodles have the best chew!'],
    },
    'p2': {
        'place': 'Island Cocktail Bar · Xinyi',
        'text': 'Looking for chill company for a drink tonight—zero awkward small talk. Their fruity house cocktails at the bar are super smooth, even solo.',
        'comments': ["Bookmarked! I'm going after work next time."],
    },
    'p3': {
        'place': "Grandma's Kitchen · Zhongshan",
        'text': 'Dropped by this hidden alley spot with Lin for home-style Taiwanese dishes. Four plates hit the spot—that crispy-edged omelet tasted just like home.',
        'comments': ['That omelet looks dangerously good with rice!'],
    },
    'p4': {
        'place': 'Mountain Mist Oolong Tea',
        'text': 'Grabbed an unsweetened charcoal-roasted oolong on our walk after work—super clean tea aroma, plus we caught fresh-baked treats right out of the oven!',
        'comments': [],
    },
    'p5': {
        'place': 'Yuya Chicken Paitan Ramen',
        'text': 'Rich, velvety chicken paitan broth without feeling heavy. Torched chashu and a jammy soft-boiled egg sealed the deal.',
        'comments': [],
    },
}

# 飯局自然英文
EVENT_EN: dict[str, dict[str, str]] = {
    'e1': {'title': 'After-Work Yakitori Night', 'place': 'Sumibi Komachi · Xinyi'},
    'e2': {'title': 'Gongguan Ramen Walk', 'place': 'Gongguan MRT Exit 1'},
    'e3': {'title': 'Late-Night Mystery Izakaya', 'place': "Da'an · Izakaya (Revealed once full)"},
}

# 訊息、群組、陌生訊息與通知自然英文
CHAT_TEXT_EN: dict[str, str] = {
    '那家串燒我訂 19:30，捷運站見！': 'Booked yakitori for 7:30 PM—see you at the MRT!',
    '哈囉！今晚下班有空一起吃串燒嗎？': 'Hey! Free for yakitori after work tonight?',
    '好呀！大概幾點方便？': 'Sounds great! What time works for you?',
    '傳了一份中山區吃喝地圖給你': 'Sent you a Zhongshan food walk map',
    '這家阿嬤的飯桌煎蛋真的超好吃，推薦你去！': "The omelet at Grandma's Kitchen is unreal—you gotta try it!",
    '你也喜歡吧台位嗎？': 'Are you a bar-seat person too?',
    '你上次分享的小島酒場看起來超放鬆！': 'Island Bar from your post looked so chill!',
    '已成為好友，打聲招呼吧！': "You're now friends—say hi!",
    '台北夜市散步團': 'Taipei Night Market Crew',
    '夜市吃喝與週末覓食': 'Night markets & weekend food hunts',
    '阿凱：我晚點到，先幫我留一份。': 'Kai: Running a bit late—save me a bite!',
    '今天饒河見！我想吃胡椒餅。': 'See you at Raohe tonight! Craving pepper buns.',
    '我晚點到，先幫我留一份。': 'Running a bit late—save me a bite!',
    '一個人也要吃好': 'Solo Foodies Club',
    '分享一個人用餐友善的店': 'Best spots for dining solo in Taipei',
    '米米：中山站附近新開了一家。': 'Mimi: A new hidden spot just opened near Zhongshan.',
    '中山站附近新開了一家小店，下次來試試。': 'A cozy new eatery opened near Zhongshan—let’s check it out!',
    '甜點週末巡禮': 'Weekend Dessert Hoppers',
    '甜點、咖啡與週末約吃': 'Cakes, pour-over coffee & weekend hangouts',
    '本週想去大安區吃巴斯克。': "Thinking of Basque cheesecake in Da'an this weekend.",
    '本週想去大安區吃巴斯克，有人一起嗎？': "Anyone down for Basque cheesecake in Da'an this weekend?",
    '甜點控小柔': 'Chloe (Dessert Lover)',
    '嗨！看到你打卡木光咖啡，那家巴斯克好吃嗎？': 'Hi! Saw your Muguang Coffee post—is their Basque cheesecake worth it?',
    '拉麵獵人小宇': 'Leo (Ramen Hunter)',
    '請問週六公館拉麵散步團還可以加一嗎？': 'Hey, any room left for Saturday’s Gongguan ramen walk?',
    '小安邀請你參加「下班後的串燒局」': 'Anna invited you to "After-Work Yakitori Night"',
    '信義區・今晚 19:30': 'Xinyi · Tonight 7:30 PM',
    '阿哲和另外 27 人喜歡你的貼文': 'Zhe and 27 others liked your post',
    '關於公館那碗牛肉麵': 'About that Gongguan beef noodle bowl',
    '米米傳了一份中山區散步吃喝路線給你': 'Mimi shared a Zhongshan food walk with you',
    '3 間店・約 2.5 小時': '3 spots · ~2.5 hrs',
}


def tr(zh: str, en: str, lang: str = 'zh') -> str:
    """依目前語系回傳繁體中文或自然英文。"""
    return en if lang == 'en' else zh


def t_term(text: str, lang: str = 'zh') -> str:
    """翻譯常用標籤、時間、習慣或詞彙；英文模式下若無對應則保留原文。"""
    if lang != 'en' or not text:
        return text
    return TERM_EN.get(text, text)


def t_chat_text(text: str, lang: str = 'zh') -> str:
    """翻譯示範訊息、群組名與通知文字，保留使用者新輸入的原文。"""
    if lang != 'en' or not text:
        return text
    return CHAT_TEXT_EN.get(text, TERM_EN.get(text, text))


def t_profile_name(profile_id: str | None, fallback_name: str, lang: str = 'zh') -> str:
    """依語系回傳飯友顯示名稱；若使用者自訂了新名稱則保留原文。"""
    if lang != 'en':
        return fallback_name
    if profile_id == 'me' and fallback_name != '林同學':
        return fallback_name
    if profile_id and profile_id in PROFILE_EN:
        return PROFILE_EN[profile_id]['name']
    return NAME_ZH_TO_EN.get(fallback_name, CHAT_TEXT_EN.get(fallback_name, fallback_name))


def t_person_name(name: str, lang: str = 'zh') -> str:
    if lang != 'en' or not name:
        return name
    return NAME_ZH_TO_EN.get(name, name)


def t_profile_field(profile_id: str | None, field: str, fallback: str, lang: str = 'zh') -> str:
    if lang != 'en':
        return fallback
    if profile_id == 'me' and field == 'bio' and fallback != '台北｜一個人吃飯也很認真':
        return fallback
    if profile_id and profile_id in PROFILE_EN and field in PROFILE_EN[profile_id]:
        return PROFILE_EN[profile_id][field]
    return fallback


def t_place_name(place: dict, lang: str = 'zh') -> str:
    if lang != 'en':
        return place.get('name', '')
    pid = place.get('id', '')
    if pid in PLACE_EN:
        return PLACE_EN[pid][0]
    return place.get('name', '')


def t_place_category(place: dict, lang: str = 'zh') -> str:
    if lang != 'en':
        return place.get('category', '')
    pid = place.get('id', '')
    if pid in PLACE_EN:
        return PLACE_EN[pid][1]
    return t_term(place.get('category', ''), lang)


def localize_place(place: dict, lang: str = 'zh') -> dict:
    """回傳含在地化名稱與類型的店家淺拷貝（不改動原始資料）。"""
    if lang != 'en':
        return dict(place)
    copy = dict(place)
    copy['name'] = t_place_name(place, lang)
    copy['category'] = t_place_category(place, lang)
    if copy.get('hot'):
        copy['hot'] = t_term(copy['hot'], lang)
    return copy


def t_district_field(district: dict, field: str, lang: str = 'zh') -> str:
    if lang != 'en':
        return district.get(field, '')
    did = district.get('id', '')
    if did in DISTRICT_EN and field in DISTRICT_EN[did]:
        return DISTRICT_EN[did][field]
    return t_term(district.get(field, ''), lang)


def t_post_place(post: dict, lang: str = 'zh') -> str:
    if lang != 'en' or post.get('edited'):
        return post.get('place', '')
    pid = post.get('id', '')
    if pid in POST_EN:
        return POST_EN[pid]['place']
    return t_term(post.get('place', ''), lang)


def t_post_text(post: dict, lang: str = 'zh') -> str:
    if lang != 'en' or post.get('edited'):
        return post.get('text', '')
    pid = post.get('id', '')
    if pid in POST_EN:
        return POST_EN[pid]['text']
    return post.get('text', '')


def t_post_comment(post: dict, comment_idx: int, fallback: str, lang: str = 'zh') -> str:
    if lang != 'en':
        return fallback
    pid = post.get('id', '')
    en_list = POST_EN.get(pid, {}).get('comments') or []
    if 0 <= comment_idx < len(en_list):
        return en_list[comment_idx]
    return fallback


def t_event_field(event: dict, field: str, lang: str = 'zh') -> str:
    if lang != 'en':
        return event.get(field, '')
    eid = event.get('id', '')
    if eid in EVENT_EN and field in EVENT_EN[eid]:
        return EVENT_EN[eid][field]
    return t_term(event.get(field, ''), lang)


def format_distance_i18n(meters: int, lang: str = 'zh') -> str:
    """依語系將距離格式化為自然單位（615 公尺 / 615 m、1.3 公里 / 1.3 km）。"""
    m = max(0, int(meters))
    if lang == 'en':
        return f'{m} m' if m < 1000 else f'{m / 1000:.1f} km'
    return f'{m} 公尺' if m < 1000 else f'{m / 1000:.1f} 公里'


def detect_text_lang(text: str) -> str:
    """偵測訊息主要語系：'zh'（含中文）、'en'（英文）、或 'other'（純符號／數字）。"""
    s = (text or '').strip()
    if not s:
        return 'other'
    cjk_count = len(_CJK_RE.findall(s))
    latin_count = len(_LATIN_RE.findall(s))
    if cjk_count > 0 and cjk_count >= latin_count * 0.25:
        return 'zh'
    if latin_count > 0:
        return 'en'
    return 'other'


def _lookup_curated_translation(text: str, target_lang: str) -> str | None:
    s = (text or '').strip()
    if not s:
        return None
    if target_lang == 'en':
        if s in CHAT_TEXT_EN:
            return CHAT_TEXT_EN[s]
        if s in TERM_EN:
            return TERM_EN[s]
        for en_k, zh_v in CHAT_TEXT_ZH.items():
            if zh_v == s:
                return en_k
        return None
    # target_lang == 'zh'
    if s in CHAT_TEXT_ZH:
        return CHAT_TEXT_ZH[s]
    for zh_k, en_v in CHAT_TEXT_EN.items():
        if en_v.lower() == s.lower():
            return zh_k
    for zh_k, en_v in TERM_EN.items():
        if en_v.lower() == s.lower():
            return zh_k
    return None


def translate_chat_message(text: str, target_lang: str = 'en', allow_network: bool = True) -> str:
    """將聊天室訊息翻譯為目標語系（優先使用自然語氣辭典，其次即時翻譯並快取）。"""
    s = (text or '').strip()
    target = 'en' if target_lang == 'en' else 'zh'
    if not s:
        return ''
    curated = _lookup_curated_translation(s, target)
    if curated:
        return curated
    cache_key = (s, target)
    if cache_key in _TRANSLATE_CACHE:
        return _TRANSLATE_CACHE[cache_key]
    if allow_network:
        try:
            tl = 'en' if target == 'en' else 'zh-TW'
            url = (
                'https://translate.googleapis.com/translate_a/single'
                f'?client=gtx&sl=auto&tl={tl}&dt=t&q={parse.quote(s)}'
            )
            req = request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with request.urlopen(req, timeout=2.5) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            if isinstance(data, list) and data and isinstance(data[0], list):
                translated = ''.join(seg[0] for seg in data[0] if isinstance(seg, list) and seg and seg[0])
                if translated and translated.strip():
                    _TRANSLATE_CACHE[cache_key] = translated.strip()
                    return translated.strip()
        except Exception:
            pass
    # 離線或無網路時仍保留可讀結果而不中斷介面
    return f'[EN] {s}' if target == 'en' else f'[繁中] {s}'
