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


def retry_request(operation, cancelled, *, attempts=3, sleep=None):
    """Retry only transient failures, with bounded cancellation-aware delays."""
    import time
    if sleep is None:
        sleep = time.sleep
    if not 1 <= attempts <= 5:
        raise ValueError("attempts must be between 1 and 5")
    for attempt in range(attempts):
        if cancelled():
            raise InterruptedError("Request cancelled")
        try:
            return operation()
        except Exception as error:
            if attempt + 1 == attempts or classify_error(error) != RetryDecision.RETRY:
                raise
            for _ in range(10 * (2 ** attempt)):
                if cancelled():
                    raise InterruptedError("Request cancelled") from error
                sleep(0.1)
