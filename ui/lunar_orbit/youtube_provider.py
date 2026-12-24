from dataclasses import dataclass, asdict
from urllib.parse import urlsplit, parse_qs, urlencode
from pathlib import Path
import json
import math
import re
import shutil
import subprocess
import threading
import time


VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
MAX_OUTPUT = 4 * 1024 * 1024
MAX_LINE = 512 * 1024


class SearchError(Exception):
    pass


class SearchCancelled(SearchError):
    pass


@dataclass(frozen=True)
class SearchResult:
    id: str
    title: str
    author: str
    duration: float | None
    thumbnail: str
    url: str

    def to_dict(self):
        return asdict(self)


def classify(value):
    value = value.strip()

    if not value:
        raise SearchError("Введите запрос или ссылку.")

    if len(value) > 2048:
        raise SearchError("Слишком длинный запрос.")

    if any(ord(c) < 32 for c in value):
        raise SearchError("Недопустимые символы.")

    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", value):
        if value.lower().startswith(
            ("youtube.com/", "www.youtube.com/", "youtu.be/")
        ):
            value = "https://" + value
        else:
            return "query", value

    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or "").lower()

        if parsed.scheme not in ("http", "https"):
            raise SearchError("Неподдерживаемый протокол.")

        if parsed.username or parsed.password:
            raise SearchError("Недопустимая ссылка.")

        if parsed.port not in (None, 80, 443):
            raise SearchError("Недопустимый порт.")

        if host == "youtu.be":
            video_id = parsed.path.strip("/")

        elif host in (
            "youtube.com", "www.youtube.com",
            "m.youtube.com", "music.youtube.com"
        ):
            if parsed.path == "/watch":
                video_id = parse_qs(parsed.query).get("v", [""])[0]

            elif parsed.path.startswith(("/shorts/", "/live/")):
                video_id = parsed.path.split("/")[2]

            else:
                raise SearchError(
                    "Поддерживаются ссылки на отдельные видео."
                )

        else:
            raise SearchError("Источник пока не поддерживается.")

    except ValueError as exc:
        raise SearchError("Некорректная ссылка.") from exc

    if not VIDEO_ID.fullmatch(video_id):
        raise SearchError("Некорректный идентификатор видео.")

    return (
        "url",
        "https://www.youtube.com/watch?" +
        urlencode({"v": video_id})
    )


def parse_result(raw):
    if not isinstance(raw, dict):
        return None

    video_id = str(raw.get("id") or "")

    if not VIDEO_ID.fullmatch(video_id):
        return None

    title = str(raw.get("title") or "").strip()[:500]

    if not title:
        return None

    author = str(
        raw.get("channel")
        or raw.get("uploader")
        or "Неизвестный автор"
    )[:300]

    duration = raw.get("duration")

    if (
        isinstance(duration, bool)
        or not isinstance(duration, (int, float))
        or not math.isfinite(duration)
        or duration < 0
    ):
        duration = None

    thumbnail = ""

    candidates = [raw.get("thumbnail")]

    for item in raw.get("thumbnails") or []:
        if isinstance(item, dict):
            candidates.append(item.get("url"))

    for candidate in reversed(candidates):
        if not isinstance(candidate, str):
            continue

        try:
            url = urlsplit(candidate)

            if (
                url.scheme == "https"
                and url.hostname in (
                    "i.ytimg.com",
                    "img.youtube.com",
                    "i9.ytimg.com"
                )
                and not url.username
                and not url.password
                and url.port in (None, 443)
            ):
                thumbnail = candidate
                break

        except ValueError:
            continue

    return SearchResult(
        id=video_id,
        title=title,
        author=author,
        duration=duration,
        thumbnail=thumbnail,
        url="https://www.youtube.com/watch?v=" + video_id
    )


class YouTubeProvider:
    def __init__(self, executable=None):
        executable = executable or shutil.which("yt-dlp")

        if not executable:
            raise SearchError("yt-dlp не найден.")

        self.executable = str(Path(executable).resolve())

        if not Path(self.executable).is_file():
            raise SearchError("Исполняемый файл yt-dlp отсутствует.")

    def search(self, query, cancel=None, limit=20, timeout=40):
        cancel = cancel or threading.Event()

        if cancel.is_set():
            raise SearchCancelled("Поиск отменён.")

        kind, value = classify(query)
        limit = max(1, min(int(limit), 30))

        target = (
            f"ytsearch{limit}:{value}"
            if kind == "query"
            else value
        )

        args = [
            self.executable,
            "--ignore-config",
            "--no-cache-dir",
            "--skip-download",
            "--no-playlist",
            "--dump-json",
            "--no-progress",
            "--socket-timeout", "10",
            "--retries", "0",
            "--extractor-retries", "0",
        ]

        if kind == "query":
            args.append("--flat-playlist")

        args.extend(["--", target])

        flags = (
            subprocess.CREATE_NO_WINDOW
            if hasattr(subprocess, "CREATE_NO_WINDOW")
            else 0
        )

        process = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=flags,
            shell=False
        )

        buffers = {"stdout": bytearray(), "stderr": bytearray()}
        overflow = threading.Event()

        def reader(name, pipe):
            try:
                while True:
                    chunk = pipe.read(8192)

                    if not chunk:
                        break

                    if len(buffers[name]) + len(chunk) > MAX_OUTPUT:
                        overflow.set()
                        break

                    buffers[name].extend(chunk)
            finally:
                pipe.close()

        readers = [
            threading.Thread(
                target=reader,
                args=("stdout", process.stdout),
                daemon=True
            ),
            threading.Thread(
                target=reader,
                args=("stderr", process.stderr),
                daemon=True
            )
        ]

        for thread in readers:
            thread.start()

        deadline = time.monotonic() + timeout

        try:
            while process.poll() is None:
                if cancel.is_set():
                    raise SearchCancelled("Поиск отменён.")

                if overflow.is_set():
                    raise SearchError("Ответ источника слишком большой.")

                if time.monotonic() >= deadline:
                    raise SearchError("Превышено время ожидания.")

                cancel.wait(0.05)

            for thread in readers:
                thread.join(2)

            if any(thread.is_alive() for thread in readers):
                raise SearchError("Потоки провайдера не завершились.")

            if cancel.is_set():
                raise SearchCancelled("Поиск отменён.")

            if overflow.is_set():
                raise SearchError("Ответ источника слишком большой.")

            if process.returncode != 0:
                raise SearchError(
                    "Источник не смог выполнить запрос. "
                    "Проверьте соединение и доступность видео."
                )

            results = []
            seen = set()

            for line in buffers["stdout"].splitlines():
                if len(line) > MAX_LINE:
                    raise SearchError("Некорректный ответ источника.")

                if not line.strip():
                    continue

                try:
                    raw = json.loads(line.decode("utf-8"))
                except (UnicodeError, json.JSONDecodeError):
                    raise SearchError(
                        "Не удалось разобрать ответ источника."
                    )

                item = parse_result(raw)

                if item and item.id not in seen:
                    seen.add(item.id)
                    results.append(item)

                if len(results) >= limit:
                    break

            return results

        finally:
            if process.poll() is None:
                process.kill()

            process.wait(timeout=5)

            for thread in readers:
                thread.join(2)