"""Conservative retry classification for provider requests."""
from urllib.error import HTTPError, URLError
from enum import Enum

class RetryDecision(str, Enum):
    STOP = "stop"
    RETRY = "retry"
    DEFER = "defer"

def classify_error(error: Exception) -> RetryDecision:
    if isinstance(error, HTTPError):
        if error.code == 429:
            return RetryDecision.DEFER
        if error.code in (408, 500, 502, 503, 504):
            return RetryDecision.RETRY
        return RetryDecision.STOP
    if isinstance(error, (TimeoutError, ConnectionResetError, ConnectionAbortedError)):
        return RetryDecision.RETRY
    if isinstance(error, URLError):
        if isinstance(error.reason, (TimeoutError, ConnectionResetError, ConnectionAbortedError)):
            return RetryDecision.RETRY
    return RetryDecision.STOP
