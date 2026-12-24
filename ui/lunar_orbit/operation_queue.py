import json
import shutil
import subprocess
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer, QLockFile, QSaveFile, QIODevice, pyqtProperty, pyqtSignal, pyqtSlot
from media_engine import ConversionRequest, MediaEngine

ACTIVE = {"Queued", "Resolving", "Processing", "Validating", "Downloading", "Cancelling"}


def analyze_log(job, stop, progress):
    source = Path(job["source"])
    if source.suffix.lower() != ".log" or not source.is_file():
        raise ValueError("Выберите журнал Яндекс Музыки (.log)")
    with source.open("rb") as stream:
        data = stream.read(8388609)
    if len(data) > 8388608:
        raise ValueError("Журнал больше 8 МБ")
    text = data.decode("utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    if not text.strip():
        raise ValueError("Пустой журнал")
    script = Path(__file__).resolve().parents[2] / "YandexMusicDownloader.ps1"
    progress["value"] = ("Processing", "Анализ журнала")
    with subprocess.Popen(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(script),
                           "OrbitLogSummary"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW) as child:
        deadline = time.monotonic() + 30
        payload = text.encode("utf8")
        try:
            while not stop.is_set():
                try:
                    output, _ = child.communicate(payload, timeout=.2)
                    break
                except subprocess.TimeoutExpired:
                    payload = None
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Истекло время анализа журнала")
            else:
                raise RuntimeError("Отменено")
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
    if child.returncode:
        raise RuntimeError("Ошибка анализа журнала PowerShell")
    tracks, attempts, errors = map(int, output.decode("ascii").strip().split(","))
    return f"Недоступных треков: {tracks} · Отказов: {attempts} · Других ошибок: {errors}"


def convert(job, stop, progress, *, pipeline=None):
    if job.get("kind") == "yandex_download":
        from yandex_acquisition import download
        return download(job, stop, progress)
    if job.get("kind") == "provider":
        if pipeline is None:
            raise RuntimeError("Provider adapter unavailable")
        from media_provider import ProviderJob
        request = ProviderJob(
            provider_id=job["provider_id"], media_id=job["media_id"],
            destination=Path(job["destination"]), filename=job["filename"],
            format=job["format"], maximum_height=job["height"],
            audio_bitrate=job["bitrate"], sample_rate=job["rate"],
            metadata=job["metadata"], maximum_bytes=job["maximum_bytes"])
        def update(event):
            phase = {"downloading": "Downloading", "processing": "Processing",
                     "validating": "Validating"}.get(event.phase, "Resolving")
            detail = ""
            if event.transfer is not None:
                t = event.transfer
                detail = f"{event.stream_index}/{event.stream_count} · {t.received_bytes / 1048576:.1f} MiB · {t.bytes_per_second / 1048576:.2f} MiB/s"
                if t.fraction is not None:
                    detail += f" · {t.fraction:.1%}"
                if t.eta_seconds is not None:
                    detail += f" · {int(t.eta_seconds)} s"
            elif event.conversion is not None:
                p = event.conversion.progress
                if p and p.fraction is not None:
                    detail = f"{p.fraction:.1%}"
            if event.phase != "completed":
                progress["value"] = (phase, detail)
        return pipeline.execute(request, cancel=stop, on_event=update).conversion.media.path
    if job.get("kind") == "yandex_log":
        return analyze_log(job, stop, progress)
    engine = MediaEngine(Path(shutil.which("ffmpeg")), Path(shutil.which("ffprobe")))
    request = ConversionRequest(
        source=Path(job["source"]), destination=Path(job["destination"]),
        filename=job["filename"], format=job["format"],
        audio_bitrate=job["bitrate"], maximum_height=job["height"],
        sample_rate=job["rate"], metadata=job["metadata"]
    )

    def update(event):
        phase = {"processing": "Processing", "validating": "Validating"}.get(event.phase, "Resolving")
        p = event.progress
        detail = ""
        if p and p.fraction is not None:
            detail = f"{p.fraction:.1%}"
            if p.speed:
                detail += f"  {p.speed:.2f}Г—"
            if p.eta_seconds is not None:
                detail += f"  Осталось {int(p.eta_seconds)} с"
        progress["value"] = (phase, detail)

    return engine.convert(request, cancel=stop, on_event=update).media.path


class OperationQueue(QObject):
    changed = pyqtSignal()

    def __init__(self, path, worker=convert, *, pipeline=None):
        super().__init__()
        self.path = path
        from functools import partial
        if pipeline is not None and worker is not convert:
            raise ValueError("Choose pipeline or custom worker")
        self.pipeline = pipeline
        self.worker = partial(convert, pipeline=pipeline) if pipeline is not None else worker
        self.pool = ThreadPoolExecutor(4)
        self.running = {}
        self.jobs = []
        self.limit = 2
        self.hold = False
        self.message = ""
        self.lock = QLockFile(str(path) + ".lock")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not self.lock.tryLock(0):
                raise OSError("Очередь уже открыта")
            if path.exists():
                data = json.loads(path.read_text(encoding="utf8"))
                self.jobs = data["jobs"]
                self.limit = max(1, min(4, int(data["limit"])))
                for job in self.jobs:
                    if job["state"] in ACTIVE:
                        job.update(state="Interrupted", detail="")
                self.save()
            self.timer.start(150)
        except Exception:
            self.jobs = []
            if self.lock.isLocked():
                self.lock.unlock()
            self.message = "Очередь занята или файл состояния недоступен. Закройте второй экземпляр и перезапустите Orbit."

    def save(self):
        data = json.dumps(dict(limit=self.limit, jobs=self.jobs), ensure_ascii=False).encode()
        target = QSaveFile(str(self.path))
        if (not target.open(QIODevice.OpenModeFlag.WriteOnly)
                or target.write(data) != len(data) or not target.commit()):
            self.hold = True
            self.message = "Ошибка записи очереди. Проверьте место и права доступа."
            self.changed.emit()
            return False
        self.changed.emit()
        return True

    @pyqtProperty("QVariantList", notify=changed)
    def rows(self):
        return [dict(index=i, name=("Studio · " if j.get("kind") == "studio" else "") + j["filename"], state=j["state"], detail=j["detail"])
                for i, j in enumerate(self.jobs)]

    @pyqtProperty(int, notify=changed)
    def parallel(self):
        return self.limit

    @pyqtProperty(bool, notify=changed)
    def paused(self):
        return self.hold

    @pyqtProperty(str, notify=changed)
    def notice(self):
        return self.message

    @pyqtSlot(int)
    def configure(self, count):
        if self.timer.isActive() and 1 <= count <= 4:
            self.limit = count
            self.save()

    @pyqtSlot()
    def toggle(self):
        self.hold = not self.hold
        self.changed.emit()

    @pyqtSlot(QObject, 'QVariantMap', bool)
    def downloadYouTube(self, config, selected, authorized):
        from youtube_acquisition import make_job
        from youtube_provider import SearchError
        try:
            if not authorized:
                raise ValueError("Authorization required")
            self.enqueue_provider(make_job(config.build_request(selected)))
        except (ValueError, OSError, SearchError):
            self.message = "Проверьте разрешение на загрузку, анализ и папку"
            self.changed.emit()

    @pyqtSlot(str, str, str, bool)
    def downloadYandex(self, url, destination, quality, authorized):
        from yandex_acquisition import make_job
        try:
            if not authorized: raise ValueError("Требуется разрешение на загрузку")
            self.submit(make_job(url, destination, quality))
        except (ValueError, OSError) as error:
            self.message = str(error)
            self.changed.emit()

    def enqueue_provider(self, request):
        from media_provider import ProviderJob
        if self.pipeline is None or not isinstance(request, ProviderJob):
            raise ValueError("Configured provider pipeline and ProviderJob required")
        if not request.require_audio or not request.preserve_compatible:
            raise ValueError("Unsupported queue options")
        self.submit(dict(kind="provider", provider_id=request.provider_id,
                         media_id=request.media_id, destination=str(request.destination),
                         filename=request.filename, format=request.format,
                         height=request.maximum_height, bitrate=request.audio_bitrate,
                         rate=request.sample_rate, metadata=request.metadata,
                         maximum_bytes=request.maximum_bytes))

    def submit(self, job):
        if not self.timer.isActive():
            return
        if sum(j["state"] == "Queued" for j in self.jobs) >= 1000:
            self.message = "В очереди уже 1000 ожидающих задач"
        elif any(j["state"] in ACTIVE and j["destination"] == job["destination"]
                 and j["filename"].casefold() == job["filename"].casefold() for j in self.jobs):
            self.message = "Этот файл уже в очереди"
        else:
            self.jobs.append(dict(job, state="Queued", detail=""))
            self.message = "Задание добавлено. Загрузки — Ctrl+J, результат — в истории."
            if not self.save():
                self.jobs.pop()
                self.changed.emit()
        self.changed.emit()

    @pyqtSlot('QUrl')
    def analyzeYandex(self, url):
        path = Path(url.toLocalFile())
        if url.isLocalFile() and path.suffix.lower() == ".log":
            self.submit(dict(kind="yandex_log", source=str(path), destination=str(path.parent),
                             filename="Яндекс · " + path.name))
        else:
            self.message = "Нужен локальный файл .log"
            self.changed.emit()

    @pyqtSlot('QUrl', QObject, 'QVariantMap')
    def importStudio(self, url, config, selected):
        from youtube_provider import SearchError
        try:
            request = config.build_request(selected)
        except (SearchError, ValueError, OSError):
            self.message = "Проверьте анализ ролика, формат и папку"
            self.changed.emit()
            return
        self.enqueue_file(url, config, request.quality, "studio")

    @pyqtSlot('QUrl', QObject)
    def add(self, url, config):
        self.enqueue_file(url, config, config.quality, "local")

    def enqueue_file(self, url, config, quality, kind):
        source = Path(url.toLocalFile())
        if not url.isLocalFile() or not config.destination:
            self.message = "Выберите локальный файл и папку назначения"
            self.changed.emit()
            return
        fmt = config.format.lower()
        self.submit(dict(kind=kind, source=str(source), destination=config.destination,
                         filename=source.stem + "." + fmt, format=fmt,
                         bitrate=int(quality.split()[0]) if quality.endswith("kbps") else None,
                         height=int(quality.split()[-1][:-1]) if quality.endswith("p") else None,
                         rate=int(config.sampleRate.split()[0]) if config.mode == "audio"
                         and config.sampleRate.endswith(" Hz") else None, metadata=config.metadata))

    @pyqtSlot(int)
    def retry(self, index):
        if 0 <= index < len(self.jobs):
            job = self.jobs[index]
            if job["state"] in {"Cancelled", "Failed", "Interrupted"}:
                self.submit(job)

    @pyqtSlot(int)
    def cancel(self, index):
        for i, job in enumerate(self.jobs):
            if index not in (-1, i):
                continue
            if i in self.running:
                self.running[i][1].set()
                job.update(state="Cancelling", detail="")
            elif job["state"] == "Queued":
                job["state"] = "Cancelled"
        if self.timer.isActive():
            self.save()

    def finish(self, i):
        future, stop, _ = self.running.pop(i)
        job = self.jobs[i]
        try:
            job.update(state="Completed", detail=str(future.result()))
        except Exception as error:
            if stop.is_set():
                job.update(state="Cancelled", detail="")
            else:
                job.update(state="Failed", detail=str(error)[:200])

    def tick(self):
        dirty = False
        refresh = False
        for i, (future, stop, report) in list(self.running.items()):
            if future.done():
                self.finish(i)
                dirty = True
            elif not stop.is_set():
                phase, detail = report["value"]
                job = self.jobs[i]
                dirty |= phase != job["state"]
                refresh |= detail != job["detail"]
                job.update(state=phase, detail=detail)
        if dirty:
            self.save()
        elif refresh:
            self.changed.emit()
        if self.hold or len(self.running) >= self.limit:
            return
        for i, job in enumerate(self.jobs):
            if job["state"] == "Queued":
                job["state"] = "Resolving"
                if not self.save():
                    job["state"] = "Queued"
                    self.changed.emit()
                    return
                stop = threading.Event()
                report = {"value": ("Resolving", "")}
                future = self.pool.submit(self.worker, job.copy(), stop, report)
                self.running[i] = future, stop, report
                if len(self.running) >= self.limit:
                    break

    def shutdown(self):
        self.timer.stop()
        for _, stop, _ in self.running.values():
            stop.set()
        self.pool.shutdown(wait=True)
        for i in list(self.running):
            self.finish(i)
            if self.jobs[i]["state"] == "Cancelled":
                self.jobs[i]["state"] = "Interrupted"
        for job in self.jobs:
            if job["state"] == "Queued":
                job["state"] = "Interrupted"
        if self.lock.isLocked():
            self.save()
            self.lock.unlock()
