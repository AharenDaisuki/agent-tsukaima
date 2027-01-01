"""HTTP fetch with retries and an injectable transport."""

from __future__ import annotations

import http.client
import time
import urllib.error
import urllib.request
from collections.abc import Callable

from constants import (
    FETCH_ATTEMPTS,
    FETCH_RETRY_WAIT_SEC,
    FETCH_TIMEOUT_SEC,
    USER_AGENT,
)

from tsukaima.base import ContractError

Fetch = Callable[[str, str], tuple[int, bytes]]


def default_fetch(url: str, accept: str) -> tuple[int, bytes]:
    headers = {"User-Agent": USER_AGENT, "Accept": accept}
    request = urllib.request.Request(url, headers=headers)
    last_error: Exception | None = None
    for _ in range(FETCH_ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT_SEC) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()
        except (TimeoutError, urllib.error.URLError, http.client.IncompleteRead) as exc:
            last_error = exc
            time.sleep(FETCH_RETRY_WAIT_SEC)
    raise ContractError(f"cannot fetch {url}: {last_error}")
