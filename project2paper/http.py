"""Small JSON-over-HTTPS client (standard library only) with retries.

Used for model providers and login flows. Honors HTTPS_PROXY / SSL_CERT_FILE
through urllib's defaults.
"""
from __future__ import annotations

import json
import random
import time
import urllib.error
import urllib.request
from typing import Any

RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529}
USER_AGENT = "project2paper/0.3"


class HttpError(Exception):
    def __init__(self, status: int, body: str, url: str):
        self.status, self.body, self.url = status, body, url
        super().__init__(f"HTTP {status} from {url}: {self.message()}")

    def message(self) -> str:
        """Best-effort human-readable error from a provider's JSON error body."""
        try:
            data = json.loads(self.body)
            err = data.get("error", data) if isinstance(data, dict) else data
            if isinstance(err, dict):
                return str(err.get("message") or err.get("type") or err)[:500]
            return str(err)[:500]
        except (ValueError, AttributeError):
            return self.body.strip()[:500]


def request(method: str, url: str, headers: dict[str, str] | None = None, body: Any = None,
            timeout: float = 600, retries: int = 5, sleep=time.sleep) -> tuple[int, dict[str, str], bytes]:
    """Return (status, headers, raw body). Raises HttpError for non-2xx after retries."""
    data = None
    hdrs = {"User-Agent": USER_AGENT, **(headers or {})}
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        hdrs.setdefault("Content-Type", "application/json")
    last: Exception | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, dict(resp.headers.items()), resp.read()
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")
            last = HttpError(e.code, text, url)
            if e.code not in RETRY_STATUS or attempt == retries:
                raise last from None
            retry_after = e.headers.get("retry-after") if e.headers else None
            delay = _delay(attempt, retry_after)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
            if attempt == retries:
                raise ConnectionError(f"could not reach {url}: {getattr(e, 'reason', e)}") from None
            delay = _delay(attempt, None)
        sleep(delay)
    raise last  # pragma: no cover


def _delay(attempt: int, retry_after: str | None) -> float:
    if retry_after:
        try:
            return min(120.0, max(0.5, float(retry_after)))
        except ValueError:
            pass
    return min(60.0, 2.0 ** attempt) + random.uniform(0, 0.5)


def request_json(method: str, url: str, headers: dict[str, str] | None = None, body: Any = None,
                 timeout: float = 600, retries: int = 5) -> Any:
    status, _, raw = request(method, url, headers, body, timeout, retries)
    try:
        return json.loads(raw.decode("utf-8", "replace")) if raw else {}
    except ValueError:
        raise HttpError(status, raw.decode("utf-8", "replace")[:500], url) from None
