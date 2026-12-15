"""Provider-neutral contracts. No network access or credentials in this module."""
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol, Callable

class Capability(str, Enum):
    SEARCH = "search"
    INVENTORY = "inventory"
    AUDIO = "authorized_audio"

class Failure(str, Enum):
    AUTH = "auth"
    ACCESS = "access"
    RATE_LIMIT = "rate_limit"
    NETWORK = "network"
    UNSUPPORTED = "unsupported"
    INTEGRITY = "integrity"
    CANCELLED = "cancelled"

@dataclass(frozen=True)
class Track:
    provider: str
    source_id: str
    title: str
    artist: str
    duration_ms: int | None = None

class Provider(Protocol):
    name: str
    capabilities: frozenset[Capability]
    def inventory(self, source: str) -> list[Track]: ...
    def download(self, track: Track, staging: Path,
                 cancelled: Callable[[], bool]) -> Path: ...
