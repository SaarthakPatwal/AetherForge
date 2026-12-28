import unittest

from intervals import merge_intervals


class IntervalCases(unittest.TestCase):
    def test_contained_range_keeps_the_longer_end(self):
        self.assertEqual(merge_intervals([(1, 10), (2, 5)]), [(1, 10)])

    def test_chain_after_contained_range(self):
        self.assertEqual(merge_intervals([(1, 10), (2, 5), (8, 12), (20, 21)]), [(1, 12), (20, 21)])

    def test_separate_ranges_stay_separate(self):
        self.assertEqual(merge_intervals([(5, 6), (1, 2)]), [(1, 2), (5, 6)])

    def test_input_is_not_modified_and_may_be_empty(self):
        ranges = [(3, 4), (1, 2)]
        merge_intervals(ranges)
        self.assertEqual(ranges, [(3, 4), (1, 2)])
        self.assertEqual(merge_intervals([]), [])
