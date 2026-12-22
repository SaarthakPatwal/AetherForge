import unittest

from pages import page_count


class PageCases(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(page_count(0, 5), 0)

    def test_exact(self):
        self.assertEqual(page_count(10, 5), 2)

    def test_partial_page(self):
        for items, size in [(1, 10), (11, 5), (2**60 + 1, 2**60)]:
            self.assertEqual(page_count(items, size), 1 + (items - 1) // size)
