import unittest

from rotate import rotate_left


class RotateCases(unittest.TestCase):
    def test_1(self):
        self.assertEqual(rotate_left([1, 2, 3], 1), [2, 3, 1])

    def test_2(self):
        self.assertEqual(rotate_left([1, 2, 3], 4), [2, 3, 1])

    def test_3(self):
        self.assertEqual(rotate_left([1, 2, 3], 3), [1, 2, 3])

    def test_4(self):
        self.assertEqual(rotate_left([], 5), [])
