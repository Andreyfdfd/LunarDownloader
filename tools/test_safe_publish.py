import tempfile
import unittest
from pathlib import Path
from backends.safe_publish import publish_audio

class SafePublishTests(unittest.TestCase):
    def test_success(self):
        with tempfile.TemporaryDirectory() as root:
            src, dst = Path(root)/"stage", Path(root)/"song.mp3"
            src.write_bytes(b"sample")
            self.assertEqual(publish_audio(src, dst, lambda p: True), dst)
            self.assertEqual(dst.read_bytes(), b"sample")
            self.assertFalse(src.exists())

    def test_existing_preserved(self):
        with tempfile.TemporaryDirectory() as root:
            src, dst = Path(root)/"stage", Path(root)/"song.mp3"
            src.write_bytes(b"new")
            dst.write_bytes(b"original")
            with self.assertRaises(FileExistsError):
                publish_audio(src, dst, lambda p: True)
            self.assertEqual(dst.read_bytes(), b"original")
            self.assertTrue(src.exists())

    def test_invalid_preserved(self):
        with tempfile.TemporaryDirectory() as root:
            src, dst = Path(root)/"stage", Path(root)/"song.mp3"
            src.write_bytes(b"invalid")
            with self.assertRaises(ValueError):
                publish_audio(src, dst, lambda p: False)
            self.assertFalse(dst.exists())
            self.assertTrue(src.exists())

if __name__ == "__main__":
    unittest.main()
