"""Offline integration tests: no network, credentials or user media."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import sys
from backends import yandex_music as ym

class IntegrationTests(unittest.TestCase):
    def run_case(self, root, valid=True, collision=False):
        root = Path(root)
        dest = root / "song.mp3"
        if collision:
            dest.write_bytes(b"original")
        def fake_download(track, stage, *args):
            p = stage / "song.mp3"
            p.write_bytes(b"synthetic fixture")
            return p
        audio = Mock()
        audio.info.length = 10
        with patch.object(ym, "_download_one_staged", side_effect=fake_download), patch.object(ym, "_detect_container", return_value="mp3" if valid else None), patch.dict(sys.modules, {"mutagen": Mock(File=Mock(return_value=audio))}):
            return ym._download_one({}, root, "dummy", lambda x: None, lambda: False)

    def test_publish(self):
        with tempfile.TemporaryDirectory() as root:
            result = self.run_case(root)
            self.assertEqual(result.read_bytes(), b"synthetic fixture")
            self.assertEqual(list(Path(root).iterdir()), [result])

    def test_collision(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(FileExistsError):
                self.run_case(root, collision=True)
            self.assertEqual((Path(root)/"song.mp3").read_bytes(), b"original")
            self.assertEqual(len(list(Path(root).iterdir())), 1)

    def test_reject(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                self.run_case(root, valid=False)
            self.assertEqual(list(Path(root).iterdir()), [])

if __name__ == "__main__":
    unittest.main()
