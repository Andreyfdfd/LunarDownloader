from urllib.parse import urlsplit, parse_qs
from media_capabilities import parse_capabilities

def synthetic_probe(url, cancel=None, timeout=60):
    media_id = parse_qs(urlsplit(url).query)["v"][0]

    return parse_capabilities({
        "id": media_id,
        "title": "Synthetic media",
        "duration": 120,
        "formats": [
            {
                "format_id": "video1080",
                "ext": "mp4",
                "vcodec": "avc1",
                "acodec": "none",
                "width": 1920,
                "height": 1080,
                "fps": 30
            },
            {
                "format_id": "video720",
                "ext": "mp4",
                "vcodec": "avc1",
                "acodec": "none",
                "width": 1280,
                "height": 720,
                "fps": 30
            },
            {
                "format_id": "audio",
                "ext": "m4a",
                "vcodec": "none",
                "acodec": "mp4a",
                "abr": 128
            }
        ]
    }, media_id)


# MediaAnalysis requires a provider object exposing probe().
# Retain direct callability for standalone fixture diagnostics.
class SyntheticProbe:
    def probe(self, url, cancel=None, timeout=60):
        return _synthetic_probe_impl(
            url, cancel=cancel, timeout=timeout
        )

    def __call__(self, url, cancel=None, timeout=60):
        return self.probe(
            url, cancel=cancel, timeout=timeout
        )

_synthetic_probe_impl = synthetic_probe
synthetic_probe = SyntheticProbe()
