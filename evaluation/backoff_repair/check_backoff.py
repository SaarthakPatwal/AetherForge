import unittest

from backoff import retry_delay


class BackoffCases(unittest.TestCase):
    def test_first_attempt_waits_exactly_base(self):
        self.assertEqual(retry_delay(1, 0.5, 60), 0.5)

    def test_delay_doubles_each_attempt(self):
        self.assertEqual([retry_delay(n, 1, 100) for n in (2, 3, 4)], [2, 4, 8])

    def test_delay_never_exceeds_cap(self):
        self.assertEqual(retry_delay(10, 1, 30), 30)
        self.assertEqual(retry_delay(1, 50, 30), 30)

    def test_invalid_attempt_is_still_rejected(self):
        with self.assertRaises(ValueError):
            retry_delay(0, 1, 30)
