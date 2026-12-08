import unittest

import food_meetup_planner as mp


class FoodMeetupPlannerTests(unittest.TestCase):
    def test_tier_for_people(self):
        self.assertEqual(mp.tier_for_people(2)['key'], 'small')
        self.assertEqual(mp.tier_for_people(3)['key'], 'small')
        self.assertEqual(mp.tier_for_people(5)['key'], 'medium')
        self.assertEqual(mp.tier_for_people(8)['key'], 'large')

    def test_single_stop_default_and_two_stop_afterspot(self):
        plan1 = mp.suggest_meetup_itinerary(people_limit=5, stop_count=1, foods=['串燒'], budget='$300–600')
        self.assertEqual(len(plan1['stops']), 1)
        self.assertEqual(plan1['stops'][0]['role'], 'main')
        self.assertEqual(plan1['tier']['key'], 'medium')

        plan2 = mp.suggest_meetup_itinerary(people_limit=5, stop_count=2, foods=['串燒'], budget='$300–600')
        self.assertEqual(len(plan2['stops']), 2)
        self.assertEqual(plan2['stops'][0]['role'], 'main')
        self.assertEqual(plan2['stops'][1]['role'], 'after')
        self.assertIsNotNone(plan2['stops'][1]['walk_min'])
        self.assertGreaterEqual(plan2['stops'][1]['walk_min'], 3)

    def test_people_first_large_group_picks_large_venue(self):
        plan = mp.suggest_meetup_itinerary(people_limit=9, stop_count=1, foods=['熱炒'], budget='$300–600')
        self.assertEqual(plan['tier']['key'], 'large')
        main_id = plan['stops'][0]['id']
        venue = next(v for v in mp.MEETUP_VENUES if v['id'] == main_id)
        self.assertIn('large', venue['tiers'])

    def test_area_hint_xinzhuang_pairs_nearby_afterspot(self):
        plan = mp.suggest_meetup_itinerary(
            people_limit=6,
            stop_count=2,
            budget='$300–600',
            area_hint='新莊 火鍋',
        )
        self.assertEqual(plan['stops'][0]['area'], '新莊')
        self.assertEqual(plan['stops'][1]['area'], '新莊')

    def test_seed_rotation_changes_suggestion(self):
        p1 = mp.suggest_meetup_itinerary(people_limit=5, stop_count=1, seed=1)
        p2 = mp.suggest_meetup_itinerary(people_limit=5, stop_count=1, seed=2)
        self.assertNotEqual(p1['stops'][0]['id'], p2['stops'][0]['id'])

    def test_recommend_meetup_venues_uses_tags_distance_and_query(self):
        profile = {'foods': ['日式料理', '串燒'], 'styles': ['深夜食堂']}
        recs = mp.recommend_meetup_venues(
            people_limit=5,
            budget='$300–600',
            max_km=5.0,
            origin_lat=25.036,
            origin_lng=121.564,
            profile=profile,
        )
        self.assertGreaterEqual(len(recs), 3)
        # Top pick should be within 5km and match user's personal tags
        self.assertTrue(recs[0]['in_range'])
        self.assertTrue(len(recs[0]['matched_tags']) > 0)

        # Live query filters accurately
        q_res = mp.recommend_meetup_venues(
            people_limit=5,
            budget='$300–600',
            max_km=5.0,
            origin_lat=25.036,
            origin_lng=121.564,
            profile=profile,
            query='新莊',
        )
        self.assertTrue(len(q_res) >= 1)
        self.assertTrue(all('新莊' in r['name'] or r['area'] == '新莊' for r in q_res))


if __name__ == '__main__':
    unittest.main()
