import unittest

from app.modules.field_collection.position import geopoint


class GeopointJourney(unittest.TestCase):
    def test_latitude_longitude_order_is_converted(self):
        self.assertEqual(geopoint('6.44 3.42 0 5', 10), {'type': 'Point', 'coordinates': [3.42, 6.44]})

    def test_invalid_or_uncertain_positions_fail_closed(self):
        for value in ('6 3', '91 3 0 5', '6 181 0 5', 'NaN 3 0 5', '6 3 inf 5',
                      '6 3 0 -1', '6 3 0 11', '6 3 0 nan', '', None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                geopoint(value, 10)
        for limit in (0, -1, True, float('nan'), float('inf')):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                geopoint('6 3 0 1', limit)
