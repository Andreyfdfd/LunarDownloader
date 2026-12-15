import unittest
from unittest.mock import Mock
from urllib.error import HTTPError
from backends.retry_policy import retry_request, classify_error, RetryDecision

class RetryTests(unittest.TestCase):
    def test_transient(self):
        op = Mock(side_effect=[TimeoutError(), "ok"])
        self.assertEqual(retry_request(op, lambda: False, sleep=lambda _: None), "ok")
        self.assertEqual(op.call_count, 2)

    def test_terminal(self):
        for code in (401, 403, 404, 429):
            with self.subTest(code=code):
                error = HTTPError("https://example.invalid", code, "", {}, None)
                self.addCleanup(error.close)
                op = Mock(side_effect=error)
                with self.assertRaises(HTTPError):
                    retry_request(op, lambda: False, sleep=lambda _: None)
                self.assertEqual(op.call_count, 1)

    def test_bounded(self):
        op = Mock(side_effect=TimeoutError())
        with self.assertRaises(TimeoutError):
            retry_request(op, lambda: False, sleep=lambda _: None)
        self.assertEqual(op.call_count, 3)

    def test_cancel(self):
        op = Mock()
        with self.assertRaises(InterruptedError):
            retry_request(op, lambda: True)
        op.assert_not_called()

    def test_rate_limit(self):
        with HTTPError("https://example.invalid", 429, "", {}, None) as error:
            self.assertEqual(classify_error(error), RetryDecision.DEFER)

if __name__ == "__main__":
    unittest.main()
