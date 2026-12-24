import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from media_probe import MediaProbe
from media_capabilities import parse_capabilities
from media_acquisition import MediaAcquisition, AcquisitionError, EXTENSIONS
from media_provider import ProviderMedia, ProviderStream, ProviderError, ProviderRegistry, ProviderPipeline, ProviderJob
from media_engine import MediaEngine

class GoogleMediaAcquisition(MediaAcquisition):
    def __init__(self):
        super().__init__(["googlevideo.com"])
    def _validate_url(self, url):
        try:
            host = urlsplit(url).hostname or ""
        except (ValueError, TypeError):
            raise AcquisitionError("Invalid media URL") from None
        if not re.fullmatch(r"[a-z0-9-]+(?:[.][a-z0-9-]+)*[.]googlevideo[.]com", host):
            raise AcquisitionError("Unexpected media host")
        MediaAcquisition([host])._validate_url(url)

class YouTubeAdapter:
    provider_id = "youtube"
    def resolve(self, media_id, *, cancel=None, timeout=60):
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", media_id):
            raise ProviderError("Invalid YouTube ID")
        payload = MediaProbe().probe("https://www.youtube.com/watch?v="+media_id, cancel, timeout, raw=True)
        return self.parse(payload, media_id)
    @staticmethod
    def parse(payload, media_id):
        caps = parse_capabilities(payload, media_id)
        if payload.get("availability") not in (None, "public", "unlisted") or payload.get("has_drm") or payload.get("is_live"):
            raise ProviderError("Restricted source")
        streams=[]
        policy=GoogleMediaAcquisition()
        for f in payload.get("formats", []):
            if not isinstance(f,dict) or f.get("has_drm") or f.get("protocol") != "https" or f.get("ext") not in EXTENSIONS:
                continue
            url=f.get("url")
            try: policy._validate_url(url)
            except AcquisitionError: continue
            match=next((s for s in caps.streams if s.format_id==f.get("format_id")),None)
            if match is None or (match.has_video and not match.height): continue
            size=f.get("filesize")
            streams.append(ProviderStream(match.format_id,url,f["ext"],match.has_audio,match.has_video,match.height or 0,match.audio_bitrate or 0,size if type(size) is int and size>0 else None))
        if not streams: raise ProviderError("No supported direct HTTPS streams")
        return ProviderMedia("youtube",media_id,caps.title,tuple(streams),authorized=True)

class YouTubePipeline:
    def execute(self, job, *, cancel=None, on_event=None):
        if job.provider_id != "youtube": raise ProviderError("Unknown provider")
        ffmpeg,ffprobe=shutil.which("ffmpeg"),shutil.which("ffprobe")
        if not ffmpeg or not ffprobe: raise ProviderError("FFmpeg/FFprobe unavailable")
        registry=ProviderRegistry()
        registry.register(YouTubeAdapter(),GoogleMediaAcquisition())
        with tempfile.TemporaryDirectory(prefix="lunar-youtube-") as stage:
            return ProviderPipeline(registry,MediaEngine(Path(ffmpeg),Path(ffprobe)),Path(stage)).execute(job,cancel=cancel,on_event=on_event)

def make_job(request):
    media_id=parse_qs(urlsplit(request.url).query).get("v",[""])[0]
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}",media_id): raise ValueError("Invalid ID")
    fmt=request.format.lower()
    title=re.sub(r'[<>:"/\\|?*\x00-\x1f]',"_",request.title).strip(" .")[:90].rstrip(" .")
    filename=(title or "YouTube")+" ["+media_id+"]."+fmt
    q=request.quality
    return ProviderJob("youtube",media_id,Path(request.destination),filename,fmt,
        maximum_height=int(q.split()[-1][:-1]) if q.endswith("p") else None,
        audio_bitrate=int(q.split()[0]) if q.endswith("kbps") else None,
        sample_rate=int(request.sample_rate.split()[0]) if request.sample_rate.endswith("Hz") else None,
        metadata=request.metadata)
