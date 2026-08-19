from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from typing import Any

import pytest

from crd.integrations.transformiq.client import (
    TransformIQApiError,
    TransformIQClient,
    TransformIQConnectionError,
)


def _client(transport: Any, **overrides: Any) -> TransformIQClient:
    defaults: dict[str, Any] = {
        "base_url": "https://transformiq.example",
        "api_key": "secret-key",
        "max_retries": 2,
        "backoff_base_seconds": 0.0,
        "sleep": lambda _seconds: None,
        "transport": transport,
    }
    defaults.update(overrides)
    return TransformIQClient(**defaults)


def _http_error(code: int, body: bytes = b"") -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "https://transformiq.example", code, "error", {}, io.BytesIO(body)
    )  # type: ignore[arg-type]


def test_begin_run_posts_to_the_runs_endpoint_with_bearer_auth() -> None:
    calls: list[urllib.request.Request] = []

    def transport(request: urllib.request.Request, timeout: float) -> bytes:
        calls.append(request)
        return json.dumps({"accepted": True}).encode("utf-8")

    client = _client(transport)

    result = client.begin_run({"run_id": "run-1"})

    assert result == {"accepted": True}
    assert calls[0].full_url == "https://transformiq.example/api/discovery/cloud/collector/runs"
    assert calls[0].get_header("Authorization") == "Bearer secret-key"
    assert json.loads(calls[0].data) == {"run_id": "run-1"}


def test_append_resources_posts_to_the_run_scoped_resources_endpoint() -> None:
    calls: list[urllib.request.Request] = []

    def transport(request: urllib.request.Request, timeout: float) -> bytes:
        calls.append(request)
        return json.dumps({"accepted": 2, "resource_linked": 2}).encode("utf-8")

    client = _client(transport)

    result = client.append_resources("run-1", [{"resource_id": "r-1"}, {"resource_id": "r-2"}])

    assert result == {"accepted": 2, "resource_linked": 2}
    assert (
        calls[0].full_url
        == "https://transformiq.example/api/discovery/cloud/collector/runs/run-1/resources"
    )
    assert json.loads(calls[0].data) == {
        "resources": [{"resource_id": "r-1"}, {"resource_id": "r-2"}]
    }


def test_finalize_run_posts_to_the_run_scoped_finalize_endpoint() -> None:
    calls: list[urllib.request.Request] = []

    def transport(request: urllib.request.Request, timeout: float) -> bytes:
        calls.append(request)
        return json.dumps({"status": "completed"}).encode("utf-8")

    client = _client(transport)

    result = client.finalize_run("run-1", {"completed_at": "2026-08-12T00:00:00Z"})

    assert result == {"status": "completed"}
    assert (
        calls[0].full_url
        == "https://transformiq.example/api/discovery/cloud/collector/runs/run-1/finalize"
    )


def test_retries_a_retryable_http_error_then_succeeds() -> None:
    attempts = {"n": 0}

    def transport(request: urllib.request.Request, timeout: float) -> bytes:
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise _http_error(503)
        return json.dumps({"ok": True}).encode("utf-8")

    client = _client(transport, max_retries=3)

    result = client.begin_run({})

    assert result == {"ok": True}
    assert attempts["n"] == 3


def test_retries_a_connection_error_then_succeeds() -> None:
    attempts = {"n": 0}

    def transport(request: urllib.request.Request, timeout: float) -> bytes:
        attempts["n"] += 1
        if attempts["n"] < 2:
            raise urllib.error.URLError("connection refused")
        return json.dumps({"ok": True}).encode("utf-8")

    client = _client(transport, max_retries=3)

    result = client.begin_run({})

    assert result == {"ok": True}


def test_raises_immediately_on_a_non_retryable_http_error() -> None:
    def transport(request: urllib.request.Request, timeout: float) -> bytes:
        raise _http_error(401, b'{"error":"invalid api key"}')

    client = _client(transport)

    with pytest.raises(TransformIQApiError) as exc_info:
        client.begin_run({})
    assert exc_info.value.status_code == 401
    assert "invalid api key" in exc_info.value.body


def test_raises_after_exhausting_retries_on_a_persistent_server_error() -> None:
    def transport(request: urllib.request.Request, timeout: float) -> bytes:
        raise _http_error(503)

    client = _client(transport, max_retries=2)

    with pytest.raises(TransformIQApiError) as exc_info:
        client.begin_run({})
    assert exc_info.value.status_code == 503


def test_raises_after_exhausting_retries_on_a_persistent_connection_error() -> None:
    def transport(request: urllib.request.Request, timeout: float) -> bytes:
        raise urllib.error.URLError("connection refused")

    client = _client(transport, max_retries=2)

    with pytest.raises(TransformIQConnectionError):
        client.begin_run({})


def test_empty_response_body_is_treated_as_an_empty_dict() -> None:
    def transport(request: urllib.request.Request, timeout: float) -> bytes:
        return b""

    client = _client(transport)

    assert client.begin_run({}) == {}
