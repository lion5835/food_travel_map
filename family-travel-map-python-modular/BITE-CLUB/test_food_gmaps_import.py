import json
import unittest

import food_gmaps_import


class FoodGMapsImportTests(unittest.TestCase):
    def test_parse_google_takeout_geojson(self):
        sample_geojson = {
            'type': 'FeatureCollection',
            'features': [
                {
                    'type': 'Feature',
                    'geometry': {'type': 'Point', 'coordinates': [121.5312, 25.0339]},
                    'properties': {
                        'Title': '巷弄秘境咖啡',
                        'Google Maps URL': 'https://www.google.com/maps/place/Test/@25.0339,121.5312,17z',
                        'Location': {'Business Name': '巷弄秘境咖啡', 'Address': '台北市大安區'},
                        'Comment': '手沖很順口',
                    },
                },
                {
                    'type': 'Feature',
                    'geometry': {'type': 'Point', 'coordinates': [121.5289, 25.0328]},
                    'properties': {'Title': '永康牛肉麵'},
                },
            ],
        }
        places = food_gmaps_import.parse_uploaded_gmaps_file(
            'Saved Places.json',
            json.dumps(sample_geojson, ensure_ascii=False).encode('utf-8'),
        )
        self.assertEqual(len(places), 2)
        self.assertEqual(places[0]['name'], '巷弄秘境咖啡')
        self.assertAlmostEqual(places[0]['lat'], 25.0339, places=4)
        self.assertAlmostEqual(places[0]['lng'], 121.5312, places=4)
        self.assertEqual(places[0]['kind'], 'cafe')
        self.assertTrue(places[0]['saved'])
        # Known spot matches rich curated entry
        self.assertEqual(places[1]['id'], 'yk-beef')

    def test_parse_google_takeout_csv(self):
        csv_data = (
            '\ufeffTitle,Note,URL,Tags,Comment\n'
            '台北深夜居酒屋,串燒好吃,"https://www.google.com/maps/place/Izakaya/@25.0411,121.5522,17z",,\n'
            '大安手工拉麵,豚骨湯頭,https://www.google.com/maps/place/Ramen/@25.0305,121.5432,17z,,\n'
            '白水豆花・永康,甜點,"https://maps.google.com/?q=25.0322,121.5301",,\n'
        )
        places = food_gmaps_import.parse_uploaded_gmaps_file('想去的地點.csv', csv_data.encode('utf-8'))
        self.assertEqual(len(places), 3)
        self.assertEqual(places[0]['name'], '台北深夜居酒屋')
        self.assertAlmostEqual(places[0]['lat'], 25.0411, places=4)
        self.assertEqual(places[0]['kind'], 'bar')
        self.assertEqual(places[1]['name'], '大安手工拉麵')
        self.assertAlmostEqual(places[1]['lat'], 25.0305, places=4)
        self.assertEqual(places[2]['id'], 'yk-baishui')

    def test_parse_pasted_links_and_names(self):
        raw = (
            '1. 永康牛肉麵\n'
            'https://www.google.com/maps/place/Blue+Bottle+Cafe/@25.0355,121.5670,17z\n'
            '• 木光手沖咖啡館\n'
        )
        places = food_gmaps_import.parse_pasted_gmaps_text(raw)
        self.assertEqual(len(places), 3)
        self.assertEqual(places[0]['id'], 'yk-beef')
        self.assertEqual(places[1]['name'], 'Blue Bottle Cafe')
        self.assertAlmostEqual(places[1]['lat'], 25.0355, places=4)
        self.assertEqual(places[2]['id'], 'cafe-roast')

    def test_demo_gmaps_places(self):
        places = food_gmaps_import.get_demo_gmaps_places(['starred', 'want_to_go'])
        self.assertEqual(len(places), 6)
        self.assertTrue(all(p['saved'] for p in places))


if __name__ == '__main__':
    unittest.main()
