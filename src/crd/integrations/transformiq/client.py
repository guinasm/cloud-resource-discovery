"""Thin HTTP client for TransformIQ's Cloud Collector API.

Three endpoints, all POST, all JSON, all under one `base_url`:

    /api/discovery/cloud/collector/runs
    /api/discovery/cloud/collector/runs/{run_id}/resources
    /api/discovery/cloud/collector/runs/{run_id}/finalize

Built on the standard library (`urllib.request`) rather than a third-party
HTTP client so this integration adds no new dependency to vendor in
`deployment/aws/build.sh` - see docs/ADR-004-transformiq-http-exporter.md.

Transient failures (connection errors, timeouts, HTTP 429/5xx) are retried
with exponential backoff. Non-retryable 4xx responses (bad or revoked auth,
a payload scope TransformIQ rejects) raise immediately - retrying those
cannot succeed.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from crd.core.errors import CrdError

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

Transport = Callable[[urllib.request.Request, float], bytes]
"""A `(request, timeout_seconds) -> response_body_bytes` function. Swappable
so tests never open a real socket; defaults to `_urllib_transport`."""


class TransformIQError(CrdError):
    """Base class for TransformIQ integration errors."""


class TransformIQApiError(TransformIQError):
    """TransformIQ returned a non-retryable error response."""

    def __init__(self, status_code: int, body: str) -> None:
        self.status_code = status_code
        self.body = body
        super().__init__(f"TransformIQ API returned HTTP {status_code}: {body}")


class TransformIQConnectionError(TransformIQError):
    """The TransformIQ API was unreachable after exhausting retries."""

    def __init__(self, message: str) -> None:
        super().__init__(f"TransformIQ API unreachable: {message}")


def _urllib_transport(request: urllib.request.Request, timeout_seconds: float) -> bytes:
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:  # noqa: S310
        return response.read()  # type: ignore[no-any-return]


class TransformIQClient:
    """Drives the begin/append/finalize Cloud Collector endpoints.

    `api_key` is only ever placed in the `Authorization` header of an
    outgoing request - it is never logged (CODING-STANDARDS.md: "Never log
    credentials, secrets, raw authorization headers, or full sensitive
    payloads").
    """

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout_seconds: float = 10.0,
        max_retries: int = 3,
        backoff_base_seconds: float = 0.5,
        transport: Transport = _urllib_transport,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._backoff_base_seconds = backoff_base_seconds
        self._transport = transport
        self._sleep = sleep

    def begin_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._post("/api/discovery/cloud/collector/runs", payload)

    def append_resources(self, run_id: str, resources: list[dict[str, Any]]) -> dict[str, Any]:
        return self._post(
            f"/api/discovery/cloud/collector/runs/{run_id}/resources",
            {"resources": resources},
        )

    def finalize_run(self, run_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._post(f"/api/discovery/cloud/collector/runs/{run_id}/finalize", payload)

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        data = json.dumps(body).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }

        attempt = 0
        while True:
            request = urllib.request.Request(url, data=data, method="POST", headers=headers)
            try:
                raw = self._transport(request, self._timeout_seconds)
            except urllib.error.HTTPError as exc:
                response_body = exc.read().decode("utf-8", errors="replace")
                if exc.code not in _RETRYABLE_STATUS_CODES or attempt >= self._max_retries:
                    raise TransformIQApiError(exc.code, response_body) from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt >= self._max_retries:
                    raise TransformIQConnectionError(str(exc)) from exc
            else:
                return json.loads(raw) if raw else {}

            self._sleep(self._backoff_base_seconds * (2**attempt))
            attempt += 1
