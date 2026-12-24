import ast
import hashlib
import sys
import threading

from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from media_provider import (
    ProviderStream,
    ProviderMedia,
    ProviderJob,
    ProviderRegistry,
    ProviderPipeline,
    ProviderError,
    select_streams
)

from media_acquisition import (
    MediaAcquisition,
    AcquisitionError
)

from media_engine import MediaEngine, MediaConversionError
from media_process import MediaProcess, MediaProcessCancelled

root = Path(__file__).resolve().parent
fixtures = Path(sys.argv[1]).resolve(strict=True)
ffmpeg = Path(sys.argv[2])
ffprobe = Path(sys.argv[3])

downloads = root / "provider-downloads"
library = root / "provider-library"

downloads.mkdir()
library.mkdir()

video_only = root / "provider-video.mp4"

MediaProcess(ffmpeg).run([
    "-hide_banner",
    "-nostdin",
    "-loglevel", "error",
    "-n",
    "-i", str(fixtures / "video.mp4"),
    "-map", "0:V:0",
    "-c:v", "copy",
    "-an",
    str(video_only)
])

payloads = {
    "/audio": (fixtures / "audio.m4a").read_bytes(),
    "/video": video_only.read_bytes(),
    "/combined": (fixtures / "video.mp4").read_bytes()
}

counts = {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        counts[self.path] = counts.get(self.path, 0) + 1

        if self.path not in payloads:
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        data = payloads[self.path]

        self.send_response(200)
        self.send_header(
            "Content-Type", "application/octet-stream"
        )
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()

        try:
            self.wfile.write(data)
        except (
            BrokenPipeError,
            ConnectionResetError,
            ConnectionAbortedError
        ):
            pass


def expect(error, action):
    try:
        action()
    except error:
        return

    raise AssertionError(f"Expected {error.__name__}")


server = ThreadingHTTPServer(
    ("127.0.0.1", 0), Handler
)

server.daemon_threads = True

thread = threading.Thread(
    target=server.serve_forever,
    daemon=True
)

thread.start()

try:
    base = f"http://127.0.0.1:{server.server_port}"

    def stream(
        stream_id, endpoint, extension,
        audio, video, height=0, bitrate=0
    ):
        data = payloads[endpoint]

        return ProviderStream(
            stream_id=stream_id,
            url=base + endpoint,
            extension=extension,
            audio=audio,
            video=video,
            height=height,
            audio_bitrate=bitrate,
            expected_bytes=len(data),
            expected_sha256=hashlib.sha256(data).hexdigest()
        )

    audio = stream(
        "audio", "/audio", "m4a",
        True, False, bitrate=256
    )

    video = stream(
        "video", "/video", "mp4",
        False, True, height=720
    )

    combined = stream(
        "combined", "/combined", "mp4",
        True, True, height=720, bitrate=192
    )

    class FixtureProvider:
        provider_id = "fixture"

        def __init__(self):
            self.calls = 0
            self.media = ProviderMedia(
                provider_id="fixture",
                media_id="test-media",
                title="Synthetic media",
                streams=(audio, video),
                authorized=True
            )

        def resolve(self, media_id, *, cancel=None, timeout=60):
            self.calls += 1
            return self.media

    provider = FixtureProvider()
    registry = ProviderRegistry()

    acquisition = MediaAcquisition(
        {"127.0.0.1"},
        test_loopback=True
    )

    registry.register(provider, acquisition)

    expect(
        ProviderError,
        lambda: registry.register(provider, acquisition)
    )

    expect(
        ProviderError,
        lambda: registry.get("unknown")
    )

    print("[PASS] Provider registration and isolation")

    engine = MediaEngine(ffmpeg, ffprobe)

    pipeline = ProviderPipeline(
        registry, engine, downloads
    )

    job = ProviderJob(
        provider_id="fixture",
        media_id="test-media",
        destination=library,
        filename="provider-audio.mp3",
        format="mp3",
        audio_bitrate=320
    )

    selection = select_streams(
        provider.media, job
    )

    assert selection.primary == audio
    assert selection.secondary is None

    print("[PASS] Dedicated audio selection")

    video_job = replace(
        job,
        filename="provider-video.mp4",
        format="mp4",
        audio_bitrate=None,
        maximum_height=720
    )

    selection = select_streams(
        provider.media, video_job
    )

    assert selection.primary == video
    assert selection.secondary == audio

    print("[PASS] Separate audio and video selection")

    combined_media = replace(
        provider.media,
        streams=(audio, video, combined)
    )

    selection = select_streams(
        combined_media, video_job
    )

    assert selection.primary == combined
    assert selection.secondary is None

    print("[PASS] Combined stream preference")

    # Metadata-only selection tests.
    high = replace(
        video, stream_id="high", height=2160
    )

    low = replace(
        video, stream_id="low", height=360
    )

    quality_media = replace(
        provider.media,
        streams=(audio, high, video, low)
    )

    assert select_streams(
        quality_media, video_job
    ).primary == video

    assert select_streams(
        quality_media,
        replace(video_job, maximum_height=480)
    ).primary == low

    assert select_streams(
        quality_media,
        replace(video_job, maximum_height=None)
    ).primary == high

    assert select_streams(
        replace(provider.media, streams=(audio, high)),
        video_job
    ).primary == high

    print("[PASS] Resolution preference and fallback")

    events = []

    result = pipeline.execute(
        job, on_event=events.append
    )

    assert result.conversion.media.fully_decoded
    assert result.conversion.media.path.exists()
    assert len(result.acquired_paths) == 1
    assert result.received_bytes == len(payloads["/audio"])
    assert events[0].phase == "resolving"
    assert events[-1].phase == "completed"

    phases = {event.phase for event in events}

    assert {
        "resolving", "downloading",
        "processing", "validating", "completed"
    } <= phases

    assert counts.get("/video", 0) == 0

    print("[PASS] End-to-end audio provider pipeline")

    events = []

    result = pipeline.execute(
        video_job, on_event=events.append
    )

    assert result.conversion.media.fully_decoded
    assert len(result.acquired_paths) == 2
    assert result.conversion.video_strategy == "copy"
    assert result.conversion.audio_strategy == "copy"

    transfers = [
        event for event in events
        if event.transfer is not None
    ]

    assert {event.stream_index for event in transfers} == {1, 2}
    assert all(event.stream_count == 2 for event in transfers)

    print("[PASS] End-to-end separate stream merge")

    original = provider.media

    provider.media = combined_media

    result = pipeline.execute(
        replace(video_job, filename="combined.mp4")
    )

    assert len(result.acquired_paths) == 1
    assert result.conversion.media.fully_decoded

    print("[PASS] End-to-end combined stream pipeline")

    provider.media = replace(
        original, streams=(video,)
    )

    expect(
        ProviderError,
        lambda: pipeline.execute(
            replace(video_job, filename="missing-audio.mp4")
        )
    )

    result = pipeline.execute(
        replace(
            video_job,
            filename="video-only.mp4",
            require_audio=False
        )
    )

    assert result.conversion.media.fully_decoded

    print("[PASS] Explicit video-only operation")

    provider.media = replace(
        original, authorized=False
    )

    before = dict(counts)

    expect(
        ProviderError,
        lambda: pipeline.execute(job)
    )

    assert counts == before

    print("[PASS] Unauthorized provider media rejected")

    provider.media = replace(
        original, media_id="different-media"
    )

    expect(
        ProviderError,
        lambda: pipeline.execute(job)
    )

    assert counts == before

    print("[PASS] Provider identity mismatch rejected")

    provider.media = replace(
        original, streams=(audio, audio)
    )

    expect(
        ProviderError,
        lambda: pipeline.execute(job)
    )

    assert counts == before

    print("[PASS] Duplicate stream identifiers rejected")

    provider.media = original

    expect(
        ProviderError,
        lambda: pipeline.execute(
            replace(video_job, maximum_bytes=1024)
        )
    )

    assert counts == before

    print("[PASS] Combined transfer budget enforced")

    provider.media = replace(
        original,
        streams=(
            replace(
                audio,
                url="https://example.com/media"
            ),
            video
        )
    )

    expect(
        AcquisitionError,
        lambda: pipeline.execute(video_job)
    )

    assert counts == before

    print("[PASS] All selected URLs checked before transfer")

    provider.media = original
    calls = provider.calls

    expect(
        MediaConversionError,
        lambda: pipeline.execute(
            replace(job, audio_bitrate=999)
        )
    )

    assert provider.calls == calls

    print("[PASS] Invalid output settings rejected before resolution")

    cancel = threading.Event()
    cancel.set()

    expect(
        MediaProcessCancelled,
        lambda: pipeline.execute(job, cancel=cancel)
    )

    assert provider.calls == calls

    print("[PASS] Pre-cancelled provider operation")

    cancel = threading.Event()

    def cancel_transfer(event):
        if event.phase == "downloading":
            cancel.set()

    expect(
        MediaProcessCancelled,
        lambda: pipeline.execute(
            replace(job, filename="cancel-transfer.mp3"),
            cancel=cancel,
            on_event=cancel_transfer
        )
    )

    assert not (library / "cancel-transfer.mp3").exists()

    print("[PASS] Cancellation during transfer")

    cancel = threading.Event()

    def cancel_processing(event):
        if (
            event.conversion is not None
            and event.conversion.progress is not None
        ):
            cancel.set()

    expect(
        MediaProcessCancelled,
        lambda: pipeline.execute(
            replace(job, filename="cancel-processing.mp3"),
            cancel=cancel,
            on_event=cancel_processing
        )
    )

    assert not (library / "cancel-processing.mp3").exists()

    print("[PASS] Cancellation during conversion")

    cancel = threading.Event()

    def cancel_validation(event):
        if event.phase == "validating":
            cancel.set()

    expect(
        MediaProcessCancelled,
        lambda: pipeline.execute(
            replace(job, filename="cancel-validation.mp3"),
            cancel=cancel,
            on_event=cancel_validation
        )
    )

    assert not (library / "cancel-validation.mp3").exists()

    print("[PASS] Cancellation before publication")

    def notification_failure(event):
        if event.phase == "completed":
            raise RuntimeError("Simulated notification failure")

    result = pipeline.execute(
        replace(job, filename="committed.mp3"),
        on_event=notification_failure
    )

    assert result.conversion.media.path.exists()

    print("[PASS] Commit survives notification failure")

finally:
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)

assert not thread.is_alive()

for path in root.glob("*.py"):
    ast.parse(
        path.read_text(encoding="utf-8-sig"),
        filename=str(path)
    )

print("[PASS] Server lifecycle and Python syntax")
print("[PASS] MEDIA PROVIDER INTEGRATION")