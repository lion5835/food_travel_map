import io
import json
import unittest
from unittest.mock import MagicMock, patch
from urllib import error

import food_places


class FoodPlacesTests(unittest.TestCase):
    def tearDown(self):
        food_places.set_runtime_key('')

    def test_search_places_nearby_google_success(self):
        sample = {
            'places': [
                {
                    'id': 'ChIJ_cafe_1',
                    'displayName': {'text': '光景咖啡館'},
                    'location': {'latitude': 25.041, 'longitude': 121.552},
                    'rating': 4.8,
                    'userRatingCount': 320,
                    'priceLevel': 'PRICE_LEVEL_MODERATE',
                    'primaryType': 'coffee_shop',
                    'primaryTypeDisplayName': {'text': '咖啡店'},
                    'googleMapsUri': 'https://maps.google.com/?cid=123',
                    'photos': [{'name': 'places/ChIJ_cafe_1/photos/abc123'}],
                    'currentOpeningHours': {'openNow': True},
                },
                {
                    'id': 'ChIJ_drink_1',
                    'displayName': {'text': '清原手搖茶飲'},
                    'location': {'latitude': 25.039, 'longitude': 121.548},
                    'rating': 4.5,
                    'userRatingCount': 98,
                    'primaryType': 'tea_house',
                    'primaryTypeDisplayName': {'text': '茶飲店'},
                },
            ]
        }
        resp = MagicMock()
        resp.__enter__.return_value.read.return_value = json.dumps(sample).encode('utf-8')
        with patch.object(food_places.request, 'urlopen', return_value=resp) as call:
            result = food_places.search_places(25.04, 121.55, 1000, 'all', '', api_key='fake-key')
        self.assertEqual(result['source'], 'google')
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(len(result['places']), 2)
        cafe, drink = result['places']
        self.assertEqual(cafe['kind'], 'cafe')
        self.assertEqual(cafe['rating'], '4.8')
        self.assertEqual(cafe['reviews'], 320)
        self.assertEqual(cafe['price'], '$250–500')
        self.assertTrue(cafe['open_now'])
        self.assertIn('/api/food/photo?name=', cafe['photo_url'])
        self.assertEqual(cafe['maps_url'], 'https://maps.google.com/?cid=123')
        self.assertEqual(drink['kind'], 'drink')
        self.assertEqual(call.call_args.args[0].full_url, food_places.PLACES_NEARBY_URL)

    def test_search_places_drink_uses_text_search(self):
        resp = MagicMock()
        resp.__enter__.return_value.read.return_value = json.dumps({'places': []}).encode('utf-8')
        with patch.object(food_places.request, 'urlopen', return_value=resp) as call:
            result = food_places.search_places(25.04, 121.55, 1000, 'drink', '', api_key='fake-key')
        self.assertEqual(result['source'], 'google')
        self.assertEqual(call.call_args.args[0].full_url, food_places.PLACES_TEXT_URL)

    def test_search_places_403_falls_back_gracefully(self):
        err = error.HTTPError(
            food_places.PLACES_NEARBY_URL,
            403,
            'Forbidden',
            {},
            io.BytesIO(b'{"error":{"status":"PERMISSION_DENIED"}}'),
        )
        with patch.object(food_places.request, 'urlopen', side_effect=err):
            result = food_places.search_places(25.04, 121.55, 1000, 'drink', '', api_key='fake-key')
        self.assertEqual(result['source'], 'demo')
        self.assertEqual(result['status'], 'places_api_denied')
        self.assertGreaterEqual(len(result['places']), 2)
        self.assertTrue(all(p['kind'] == 'drink' for p in result['places']))
        self.assertTrue(all('google.com/maps' in p['maps_url'] for p in result['places']))

    def test_fetch_google_photo_validates_name(self):
        with self.assertRaises(ValueError):
            food_places.fetch_google_photo('../etc/passwd', api_key='fake-key')
        resp = MagicMock()
        resp.__enter__.return_value.read.return_value = b'jpeg-bytes'
        resp.__enter__.return_value.headers = {'Content-Type': 'image/jpeg'}
        with patch.object(food_places.request, 'urlopen', return_value=resp):
            data, ctype = food_places.fetch_google_photo('places/abc_123/photos/ref_999', 440, api_key='fake-key')
        self.assertEqual(data, b'jpeg-bytes')
        self.assertEqual(ctype, 'image/jpeg')

    def test_filter_map_places_preferences_and_pinned_saved(self):
        all_places = food_places.fallback_places('all')
        cafe_only = food_places.fallback_places('cafe')
        saved_bar = {p['id']: dict(p) for p in all_places if p['id'] == 'bar'}

        # Only preferred = 咖啡 should keep cafes, while pin_saved=True keeps saved bar pinned!
        visible = food_places.filter_map_places(
            all_places,
            saved_bar,
            only_preferred=True,
            preferences=['咖啡'],
            pin_saved=True,
        )
        ids = {p['id'] for p in visible}
        self.assertIn('cafe-roast', ids)
        self.assertIn('bar', ids)
        self.assertNotIn('noodle', ids)
        self.assertTrue(next(p for p in visible if p['id'] == 'bar')['saved'])

        # Even when category filter returns only cafes, saved bar stays pinned when pin_saved=True
        visible_cat = food_places.filter_map_places(
            cafe_only,
            saved_bar,
            only_preferred=False,
            preferences=[],
            pin_saved=True,
        )
        self.assertIn('bar', {p['id'] for p in visible_cat})

        # When pin_saved=False, saved bar is not forced into cafes-only list
        visible_unpinned = food_places.filter_map_places(
            cafe_only,
            saved_bar,
            only_preferred=False,
            preferences=[],
            pin_saved=False,
        )
        self.assertNotIn('bar', {p['id'] for p in visible_unpinned})

    def test_nearby_districts_within_3km_ntu_and_nanjichang(self):
        # At NTU (25.0173, 121.5397), 公館商圈, 師大夜市商圈, 永康商圈 are all within 3 km
        within_ntu, others_ntu = food_places.nearby_districts(25.0173, 121.5397, max_meters=3000)
        within_ids = {d['id'] for d in within_ntu}
        self.assertIn('gongguan', within_ids)
        self.assertIn('shida', within_ids)
        self.assertIn('yongkang', within_ids)
        gongguan = next(d for d in within_ntu if d['id'] == 'gongguan')
        self.assertIn('公尺', gongguan['distance_text'])
        self.assertTrue(any(d['id'] == 'nanjichang' for d in others_ntu))

        # Near 南機場夜市 (25.0294, 121.5072), 南機場夜市 is detected within 3 km
        within_nj, _ = food_places.nearby_districts(25.0294, 121.5072, max_meters=3000)
        self.assertTrue(any(d['id'] == 'nanjichang' for d in within_nj))

    def test_recommend_places_by_tags_respects_radius_and_unlimited(self):
        far_place = {
            'id': 'far-taichung',
            'name': '台中牛肉麵',
            'kind': 'restaurant',
            'category': '牛肉麵',
            'rating': '4.9',
            'lat': 24.1477,
            'lng': 120.6736,
        }
        recs = food_places.recommend_places_by_tags(
            [far_place],
            25.0173,
            121.5397,
            ['牛肉麵'],
            max_meters=10000,
        )
        ids = {p['id'] for p in recs}
        self.assertNotIn('far-taichung', ids)
        self.assertIn('noodle', ids)
        self.assertTrue(all(p['distance_m'] <= 10000 for p in recs))
        self.assertTrue(all('牛肉麵' in p['matched_tags'] for p in recs))

        # max_meters=None means 不限距離, so far_place is included
        unlimited_recs = food_places.recommend_places_by_tags(
            [far_place],
            25.0173,
            121.5397,
            ['牛肉麵'],
            max_meters=None,
        )
        self.assertIn('far-taichung', {p['id'] for p in unlimited_recs})


if __name__ == '__main__':
    unittest.main()
