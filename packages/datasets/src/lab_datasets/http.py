"""Shared HTTP handling for API sources.

One retry policy for every source client: rate limits (429), server errors (5xx)
and transport failures (DNS, timeouts, dropped connections) are retried with
capped exponential backoff, honouring a numeric Retry-After header. Anything
else fails immediately as a SourceError, with an optional hint per status code.

Clients receive an injected ``httpx.Client`` and ``sleep``, so tests use
``httpx.MockTransport`` and never wait out real delays.
"""

import logging
import time
from collections.abc import Callable, Mapping
from typing import Any

import httpx

log = logging.getLogger(__name__)

RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
USER_AGENT = "ai-scientist-lab (+https://github.com/asaha-dev/ai-scientist-lab)"
MAX_DELAY_S = 60.0

Sleep = Callable[[float], None]


class SourceError(Exception):
    """A source request failed in a way that retrying will not fix."""


class TransientSourceError(SourceError):
    """A source request kept failing for reasons that may clear up later."""


def default_client(timeout_s: float = 90.0) -> httpx.Client:
    """An httpx client with bounded timeouts; the caller owns and closes it."""
    return httpx.Client(
        timeout=timeout_s, headers={"User-Agent": USER_AGENT}, follow_redirects=True
    )


class RateLimiter:
    """Keeps at least ``min_interval_s`` between consecutive requests."""

    def __init__(
        self,
        min_interval_s: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Sleep = time.sleep,
    ) -> None:
        if min_interval_s < 0:
            raise ValueError("min_interval_s must not be negative")
        self._interval = min_interval_s
        self._clock = clock
        self._sleep = sleep
        self._last: float | None = None

    def wait(self) -> None:
        now = self._clock()
        if self._last is not None:
            remaining = self._interval - (now - self._last)
            if remaining > 0:
                self._sleep(remaining)
                now += remaining
        self._last = now


def _retry_after(resp: httpx.Response) -> float | None:
    value = resp.headers.get("Retry-After", "")
    try:
        return min(float(value), MAX_DELAY_S)
    except ValueError:
        return None


def get(
    http: httpx.Client,
    url: str,
    params: Mapping[str, Any] | None = None,
    *,
    name: str,
    max_attempts: int = 6,
    sleep: Sleep = time.sleep,
    hints: Mapping[int, str] | None = None,
    headers: Mapping[str, str] | None = None,
    limiter: RateLimiter | None = None,
) -> httpx.Response:
    """GET ``url`` and return the 200 response, retrying transient failures."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1")
    reason = "no attempt made"
    for attempt in range(1, max_attempts + 1):
        delay: float | None = None
        if limiter is not None:
            limiter.wait()
        try:
            resp = http.get(url, params=params, headers=headers)
        except httpx.TransportError as e:  # connection, timeout: worth retrying
            reason = f"{type(e).__name__}: {e}"
        except httpx.HTTPError as e:  # redirect loops, undecodable bodies
            raise SourceError(f"{name} request failed: {type(e).__name__}: {e}") from e
        else:
            if resp.status_code == 200:
                return resp
            if resp.status_code not in RETRY_STATUS:
                hint = (hints or {}).get(resp.status_code, "")
                raise SourceError(
                    f"{name} returned HTTP {resp.status_code}"
                    + (f": {hint}" if hint else f": {resp.text[:200]}")
                )
            reason = f"HTTP {resp.status_code}"
            delay = _retry_after(resp)
        if attempt == max_attempts:
            break
        wait = delay if delay is not None else min(2.0**attempt, MAX_DELAY_S)
        log.info("%s %s; retry %d in %ss", name, reason, attempt, wait)
        sleep(wait)
    raise TransientSourceError(
        f"{name} still failing after {max_attempts} attempts ({reason})"
    )


def get_json(
    http: httpx.Client,
    url: str,
    params: Mapping[str, Any] | None = None,
    *,
    name: str,
    **options: Any,
) -> Any:
    """GET ``url`` and decode the JSON body (object or array)."""
    resp = get(http, url, params, name=name, **options)
    try:
        return resp.json()
    except ValueError as e:
        raise SourceError(f"{name} returned invalid JSON: {e}") from e


def get_object(
    http: httpx.Client,
    url: str,
    params: Mapping[str, Any] | None = None,
    *,
    name: str,
    **options: Any,
) -> dict[str, Any]:
    """GET ``url`` and require a JSON object."""
    payload = get_json(http, url, params, name=name, **options)
    if not isinstance(payload, dict):
        raise SourceError(f"{name} returned {type(payload).__name__}, not an object")
    return payload


def get_text(
    http: httpx.Client,
    url: str,
    params: Mapping[str, Any] | None = None,
    *,
    name: str,
    **options: Any,
) -> str:
    """GET ``url`` and return the decoded body, for XML and feed sources."""
    return get(http, url, params, name=name, **options).text
