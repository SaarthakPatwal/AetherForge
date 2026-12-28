import unittest

from slug import slugify


class SlugCases(unittest.TestCase):
    def test_1(self):
        self.assertEqual(slugify("Hello World"), "hello-world")

    def test_2(self):
        self.assertEqual(slugify("Hello,  World!"), "hello-world")

    def test_3(self):
        self.assertEqual(slugify("--A & B--"), "a-b")

    def test_4(self):
        self.assertEqual(slugify("!!!"), "")
