import unittest

from average import moving_average


class AverageCases(unittest.TestCase):
    def test_1(self):
        self.assertEqual(moving_average([1, 2, 3, 4], 2), [1.5, 2.5, 3.5])

    def test_2(self):
        self.assertEqual(moving_average([5, 7], 2), [6])

    def test_3(self):
        self.assertEqual(moving_average([1], 3), [])

    def test_4(self):
        self.assertRaises(ValueError, moving_average, [1], 0)
