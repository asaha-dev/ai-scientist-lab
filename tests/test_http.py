import httpx
import pytest
from lab_datasets.http import (
    RateLimiter,
    SourceError,
    TransientSourceError,
    get_object,
    get_text,
)


def call(
    responses: list[httpx.Response], attempts: int = 4
) -> tuple[object, list[float]]:
    queue = list(responses)
    sleeps: list[float] = []
    http = httpx.Client(transport=httpx.MockTransport(lambda _: queue.pop(0)))
    result = get_object(
        http,
        "https://api.example/x",
        {},
        name="Example",
        max_attempts=attempts,
        sleep=sleeps.append,
    )
    return result, sleeps


def test_honours_numeric_retry_after() -> None:
    result, sleeps = call(
        [
            httpx.Response(429, headers={"Retry-After": "7"}),
            httpx.Response(200, json={"ok": 1}),
        ]
    )
    assert result == {"ok": 1}
    assert sleeps == [7.0]


def test_retry_after_is_capped() -> None:
    _, sleeps = call(
        [
            httpx.Response(503, headers={"Retry-After": "3600"}),
            httpx.Response(200, json={}),
        ]
    )
    assert sleeps == [60.0]


def test_non_object_json_is_a_source_error() -> None:
    with pytest.raises(SourceError, match="list, not an object"):
        call([httpx.Response(200, json=[1, 2])])


def test_invalid_json_is_a_source_error() -> None:
    with pytest.raises(SourceError, match="invalid JSON"):
        call([httpx.Response(200, text="<html>maintenance</html>")])


def test_exhausted_retries_are_transient() -> None:
    with pytest.raises(TransientSourceError, match="after 2 attempts"):
        call([httpx.Response(502), httpx.Response(502)], attempts=2)


def test_get_text_returns_body_for_feed_sources() -> None:
    http = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text="<feed/>"))
    )
    assert get_text(http, "https://feeds.example/x", name="Feed") == "<feed/>"


def test_rate_limiter_spaces_requests() -> None:
    now = [100.0]
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        now[0] += seconds

    limiter = RateLimiter(0.4, clock=lambda: now[0], sleep=sleep)
    limiter.wait()
    limiter.wait()
    now[0] += 1.0
    limiter.wait()
    assert sleeps == [pytest.approx(0.4)]


def test_non_transport_request_errors_are_permanent_source_errors():
    import httpx as _httpx
    from lab_datasets.http import SourceError, TransientSourceError, get

    calls = []

    def handler(request):
        calls.append(request)
        return _httpx.Response(302, headers={"Location": str(request.url)})

    http = _httpx.Client(transport=_httpx.MockTransport(handler), follow_redirects=True)
    with pytest.raises(SourceError, match="TooManyRedirects") as e:
        get(http, "https://x.example/", name="X", sleep=lambda _: None)
    assert not isinstance(e.value, TransientSourceError)
