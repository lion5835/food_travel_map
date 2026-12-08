import unittest

import food_solo_planner


class FoodSoloPlannerTests(unittest.TestCase):
    def test_alcohol_free_habit_excludes_bars(self):
        route = food_solo_planner.plan_solo_route(
            origin_lat=25.0338,
            origin_lng=121.5645,
            origin_label='信義威秀商圈',
            profile={'drinking': '🍵 滴酒不沾', 'smoking': '🚭 拒煙', 'foods': ['拉麵'], 'styles': ['深夜食堂']},
            vibe='latenight',
            budget_key='unlimited',
            duration_key='3h',
            max_km=6.0,
            lang='zh',
        )
        self.assertEqual(len(route['stops']), 3)
        for stop in route['stops']:
            self.assertNotEqual(stop['place'].get('kind'), 'bar')
            self.assertFalse(stop['review'].get('alcohol'))

    def test_duration_budget_and_swap_exclusions(self):
        route_short = food_solo_planner.plan_solo_route(
            origin_lat=25.0173,
            origin_lng=121.5397,
            profile={'foods': ['台式小吃', '牛肉麵'], 'styles': ['一個人友善']},
            budget_key='under_350',
            duration_key='1.5h',
            max_km=3.0,
            start_time='14:00',
            lang='zh',
        )
        self.assertEqual(len(route_short['stops']), 2)
        self.assertLessEqual(route_short['total_cost'], 420)
        self.assertIn('14:00', route_short['stops'][0]['time_note'])
        first_id = route_short['stops'][0]['place']['id']

        swapped = food_solo_planner.plan_solo_route(
            origin_lat=25.0173,
            origin_lng=121.5397,
            profile={'foods': ['台式小吃', '牛肉麵'], 'styles': ['一個人友善']},
            budget_key='under_350',
            duration_key='1.5h',
            max_km=3.0,
            exclude_ids={first_id},
            lang='zh',
        )
        self.assertNotIn(first_id, {s['place']['id'] for s in swapped['stops']})

    def test_authentic_reviews_and_bilingual_english_output(self):
        route_en = food_solo_planner.plan_solo_route(
            origin_lat=25.0527,
            origin_lng=121.5204,
            origin_label='Zhongshan Station',
            profile={'drinking': '🥂 偶爾小酌', 'foods': ['咖啡', '甜點'], 'styles': ['巷弄小店']},
            vibe='afternoon',
            budget_key='350_650',
            duration_key='3h',
            max_km=3.0,
            start_time='flexible',
            custom_prompt='quiet coffee and pudding',
            lang='en',
        )
        self.assertEqual(len(route_en['stops']), 3)
        self.assertGreaterEqual(route_en['avg_truth_score'], 90)
        self.assertGreater(route_en['total_filtered_ads'], 0)
        self.assertIn('From Zhongshan Station', route_en['ai_summary'])
        for stop in route_en['stops']:
            self.assertIn('Flexible pace', stop['time_note'])
            self.assertTrue(stop['review']['pros_en'])
            self.assertTrue(stop['review']['honest_en'])
            self.assertIn(stop['leg_from_prev']['mode'], ('walk', 'transit'))

    def test_xinzhuang_14_to_22_includes_food_park_mall_nightmarket(self):
        parsed = food_solo_planner.parse_free_time_prompt('我現在在新莊，今天兩點到晚上十點有空')
        self.assertEqual(parsed['origin_id'], 'xinzhuang')
        self.assertEqual(parsed['start_time'], '14:00')
        self.assertEqual(parsed['end_time'], '22:00')

        route = food_solo_planner.plan_solo_route(
            origin_lat=25.0598,
            origin_lng=121.4496,
            origin_label='新莊（宏匯／廟街）',
            profile={'smoking': '🚭 拒煙', 'drinking': '🥂 偶爾小酌', 'foods': ['牛肉麵', '台式小吃'], 'styles': ['一個人友善']},
            budget_key='650_1100',
            start_time='14:00',
            end_time='22:00',
            include_features=['park', 'mall', 'nightmarket'],
            max_km=4.0,
            lang='zh',
        )
        self.assertEqual(route['stop_count'], 5)
        self.assertGreaterEqual(route['food_count'], 2)
        self.assertEqual(route['feature_count'], 3)
        self.assertIn('🌳 公園', route['highlights'])
        self.assertIn('🛍️ Shopping Mall', route['highlights'])
        self.assertIn('🏮 夜市', route['highlights'])
        self.assertGreater(route['total_cost'], 0)

    def test_describe_gps_area(self):
        self.assertEqual(food_solo_planner.describe_gps_area(25.0598, 121.4496, 'zh'), '新莊附近')
        self.assertEqual(food_solo_planner.describe_gps_area(25.0598, 121.4496, 'en'), 'Near Xinzhuang')
        self.assertEqual(food_solo_planner.describe_gps_area(25.0173, 121.5397, 'zh'), '公館・台大附近')

    def test_multi_priorities_and_commute_modes(self):
        route = food_solo_planner.plan_solo_route(
            origin_lat=25.0598,
            origin_lng=121.4496,
            origin_label='新莊附近',
            start_time='14:00',
            end_time='22:00',
            priorities=['truth', 'distance'],
            commute_modes=['scooter'],
            max_km=4.0,
            lang='zh',
        )
        self.assertEqual(route['stop_count'], 5)
        self.assertTrue(any('騎車' in s['leg_from_prev']['label'] or '步行' in s['leg_from_prev']['label'] for s in route['stops']))


if __name__ == '__main__':
    unittest.main()
