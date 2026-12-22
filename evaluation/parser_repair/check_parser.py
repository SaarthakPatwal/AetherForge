import unittest

from parser import parse_count


class ParserCases(unittest.TestCase):
    def test_empty_input(self):
        self.assertEqual(parse_count(""), 0)

    def test_whitespace_only_input(self):
        self.assertEqual(parse_count("   "), 0)

    def test_signed_count(self):
        self.assertEqual(parse_count(" -12 "), -12)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            parse_count("one")
