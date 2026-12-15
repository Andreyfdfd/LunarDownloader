import io
import unittest
from unittest.mock import patch, Mock
from urllib.error import HTTPError
from backends import yandex_music as ym

class MetadataRetryTests(unittest.TestCase):
    def test_timeout_then_success(self):
        response = io.BytesIO(b'{"result":{"title":"fixture"}}')
        with patch.object(ym.urllib.request, "urlopen", side_effect=[TimeoutError(), response]) as request, patch("time.sleep"):
            self.assertEqual(ym._api_get("/fixture", None), {"title":"fixture"})
            self.assertEqual(request.call_count, 2)

    def test_access_denied(self):
        with HTTPError("https://example.invalid", 403, "", {}, None) as error:
            with patch.object(ym.urllib.request, "urlopen", side_effect=error) as request:
                with self.assertRaises(HTTPError):
                    ym._api_get("/fixture", None)
                self.assertEqual(request.call_count, 1)

if __name__ == "__main__":
    unittest.main()
