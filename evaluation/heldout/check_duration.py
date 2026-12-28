import unittest

from duration import parse_duration


class DurationCases(unittest.TestCase):
    def test_1(self):
        self.assertEqual(parse_duration("1h30m"), 5400)

    def test_2(self):
        self.assertEqual(parse_duration("1h1m1s"), 3661)

    def test_3(self):
        self.assertEqual(parse_duration("45s"), 45)

    def test_4(self):
        self.assertRaises(ValueError, parse_duration, "10")
