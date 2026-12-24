import json
import os
import tempfile
from pathlib import Path

LIMITS = (20, 50, 100, 500, 1000)


class SearchPreferences:
    def __init__(self):
        root = os.environ.get("LUNAR_DOWNLOADER_PROFILE_DIR")
        if root:
            directory = Path(root)
        else:
            directory = Path(
                os.environ.get("LOCALAPPDATA", str(Path.home()))
            ) / "LunarDownloader"

        self.path = directory / "search-settings.json"

    def load(self):
        try:
            if self.path.stat().st_size > 16384:
                return 20
            data = json.loads(self.path.read_text(encoding="utf-8"))
            value = data.get("search_limit")
            if type(value) is int and value in LIMITS:
                return value
        except (OSError, ValueError, AttributeError):
            pass
        return 20

    def save(self, value):
        if type(value) is not int or value not in LIMITS:
            raise ValueError("Unsupported search limit")

        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=".search-",
                suffix=".tmp",
                delete=False
            ) as handle:
                temporary = Path(handle.name)
                json.dump(
                    {"schema_version": 1, "search_limit": value},
                    handle
                )
                handle.flush()
                os.fsync(handle.fileno())

            os.replace(temporary, self.path)
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()