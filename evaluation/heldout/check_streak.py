import unittest

from streak import longest_streak


class StreakCases(unittest.TestCase):
    def test_1(self):
        self.assertEqual(longest_streak([True, False, True, True]), 2)

    def test_2(self):
        self.assertEqual(longest_streak([True, True, True]), 3)

    def test_3(self):
        self.assertEqual(longest_streak([True, True, False, True]), 2)

    def test_4(self):
        self.assertEqual(longest_streak([]), 0)
