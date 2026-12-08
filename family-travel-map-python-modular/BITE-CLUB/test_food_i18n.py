import re
import unittest
from unittest import mock

import food_app
import food_i18n
import food_places

CJK_RE = re.compile(r'[\u4e00-\u9fff]')


class FoodI18nTests(unittest.TestCase):
    def test_all_fallback_and_district_places_translated(self):
        all_places = list(food_places.FALLBACK_PLACES)
        for district in food_places.FOOD_DISTRICTS:
            all_places.extend(district['places'])
        for place in all_places:
            en_name = food_i18n.t_place_name(place, 'en')
            en_cat = food_i18n.t_place_category(place, 'en')
            self.assertFalse(CJK_RE.search(en_name), f"Untranslated place name: {place['id']} -> {en_name}")
            self.assertFalse(CJK_RE.search(en_cat), f"Untranslated place category: {place['id']} -> {en_cat}")
            if place.get('hot'):
                en_hot = food_i18n.t_term(place['hot'], 'en')
                self.assertFalse(CJK_RE.search(en_hot), f"Untranslated hot tag: {place['hot']} -> {en_hot}")

    def test_all_districts_and_demo_locations_translated(self):
        for district in food_places.FOOD_DISTRICTS:
            for field in ('name', 'rank_label', 'summary'):
                en_val = food_i18n.t_district_field(district, field, 'en')
                self.assertTrue(en_val)
                self.assertFalse(CJK_RE.search(en_val), f"Untranslated district {district['id']}.{field}: {en_val}")
        for loc in food_places.DEMO_LOCATIONS:
            en_lbl = food_i18n.t_term(loc['label'], 'en')
            self.assertFalse(CJK_RE.search(en_lbl), f"Untranslated demo location: {loc['label']} -> {en_lbl}")

    def test_all_posts_and_comments_translated_and_respects_user_edits(self):
        for post in food_app.POSTS:
            self.assertFalse(CJK_RE.search(food_i18n.t_post_place(post, 'en')))
            self.assertFalse(CJK_RE.search(food_i18n.t_post_text(post, 'en')))
            self.assertFalse(CJK_RE.search(food_i18n.t_term(post['tag'], 'en')))
            self.assertFalse(CJK_RE.search(food_i18n.t_term(post['time'], 'en')))
            for idx, comment in enumerate(post.get('comment_list', [])):
                en_user = food_i18n.t_person_name(comment['user'], 'en')
                en_txt = food_i18n.t_post_comment(post, idx, comment['text'], 'en')
                self.assertFalse(CJK_RE.search(en_user), f"Untranslated commenter: {en_user}")
                self.assertFalse(CJK_RE.search(en_txt), f"Untranslated comment: {en_txt}")

        edited_post = dict(food_app.POSTS[0], text='My custom note', place='My Spot', edited=True)
        self.assertEqual(food_i18n.t_post_text(edited_post, 'en'), 'My custom note')
        self.assertEqual(food_i18n.t_post_place(edited_post, 'en'), 'My Spot')

    def test_profiles_chats_groups_and_events_translated(self):
        for pid, prof in food_app.HOST_PROFILES.items():
            for field in ('name', 'age', 'area', 'bio'):
                val = food_i18n.t_profile_field(pid, field, prof[field], 'en')
                self.assertFalse(CJK_RE.search(val), f"Untranslated profile {pid}.{field}: {val}")
            for food in prof['foods']:
                self.assertFalse(CJK_RE.search(food_i18n.t_term(food, 'en')))

        for term in (*food_app.EVENT_FOODS, *food_app.EVENT_BUDGETS, *food_app.EVENT_PURPOSES):
            self.assertFalse(CJK_RE.search(food_i18n.t_term(term, 'en')), f"Untranslated event term: {term}")

        for chat in food_app.FRIEND_CHATS:
            self.assertFalse(CJK_RE.search(food_i18n.t_chat_text(chat['last_message'], 'en')))
            self.assertFalse(CJK_RE.search(food_i18n.t_term(chat['last_time'], 'en')))
            for msg in chat['messages']:
                self.assertFalse(CJK_RE.search(food_i18n.t_chat_text(msg['text'], 'en')))

        for group in food_app.CHAT_GROUPS:
            self.assertFalse(CJK_RE.search(food_i18n.t_chat_text(group['name'], 'en')))
            self.assertFalse(CJK_RE.search(food_i18n.t_chat_text(group['topic'], 'en')))
            self.assertFalse(CJK_RE.search(food_i18n.t_chat_text(group['last_message'], 'en')))

        for req in food_app.STRANGER_CHATS:
            self.assertFalse(CJK_RE.search(food_i18n.t_person_name(req['name'], 'en')))
            self.assertFalse(CJK_RE.search(food_i18n.t_chat_text(req['last_message'], 'en')))

    def test_distance_and_localize_place_non_mutating(self):
        self.assertEqual(food_i18n.format_distance_i18n(615, 'zh'), '615 公尺')
        self.assertEqual(food_i18n.format_distance_i18n(615, 'en'), '615 m')
        self.assertEqual(food_i18n.format_distance_i18n(1350, 'zh'), '1.4 公里')
        self.assertEqual(food_i18n.format_distance_i18n(1350, 'en'), '1.4 km')

        orig = dict(food_places.FALLBACK_PLACES[0])
        orig_name = orig['name']
        loc_en = food_i18n.localize_place(orig, 'en')
        self.assertEqual(orig['name'], orig_name)
        self.assertEqual(loc_en['name'], 'Lao Zhang Beef Noodles · Gongguan')

    def test_search_places_english_fallback_message(self):
        with mock.patch.object(food_places, 'resolve_api_key', return_value=''):
            res = food_places.search_places(language='en')
        self.assertFalse(CJK_RE.search(res['message']))
        self.assertIn('curated Taipei picks', res['message'])

    def test_detect_text_lang_and_bidirectional_chat_translation(self):
        self.assertEqual(food_i18n.detect_text_lang('那家串燒我訂 19:30，捷運站見！'), 'zh')
        self.assertEqual(food_i18n.detect_text_lang("Let's grab dinner tonight if you're free!"), 'en')
        self.assertEqual(food_i18n.detect_text_lang('19:30 🍜'), 'other')

        en_out = food_i18n.translate_chat_message('那家串燒我訂 19:30，捷運站見！', 'en', allow_network=False)
        self.assertFalse(CJK_RE.search(en_out))
        self.assertIn('7:30', en_out)

        zh_out = food_i18n.translate_chat_message("Let's grab dinner tonight if you're free!", 'zh', allow_network=False)
        self.assertTrue(CJK_RE.search(zh_out))
        self.assertIn('晚餐', zh_out)

        # Mocked live translation for custom user-typed sentences
        fake_resp = mock.MagicMock()
        fake_resp.__enter__.return_value.read.return_value = b'[[["Want some bubble tea?","\\u8981\\u559d\\u73cd\\u5976\\u55ce\\uff1f"]]]'
        with mock.patch.object(food_i18n.request, 'urlopen', return_value=fake_resp):
            live_en = food_i18n.translate_chat_message('要喝珍奶嗎？', 'en', allow_network=True)
        self.assertEqual(live_en, 'Want some bubble tea?')


if __name__ == '__main__':
    unittest.main()
