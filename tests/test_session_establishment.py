"""The per-launch local session must be established by any workspace page.

Workspace pages such as /ocr perform local API mutations on load (for example
creating the default dataset). Those POST requests are only accepted with the
HttpOnly session cookie, so every HTML document navigation must issue it — not
just the root dashboard — otherwise a direct or restored navigation to a
secondary page fails its mutations with a raw 403.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from planline import api

_TOKEN = "session-under-test"


def _scope(
    *,
    path: str,
    method: str = "GET",
    headers: list[tuple[bytes, bytes]] | None = None,
) -> dict:
    return {
        "type": "http",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": headers or [(b"host", b"localhost")],
        "client": ("127.0.0.1", 50000),
        "server": ("localhost", 80),
        "http_version": "1.1",
        "app": SimpleNamespace(state=SimpleNamespace(local_api_token=_TOKEN)),
    }


async def _collect(scope: dict) -> list[dict]:
    sent: list[dict] = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    async def downstream(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok", "more_body": False})

    await api.LocalApiRequestGuardMiddleware(downstream)(scope, receive, send)
    return sent


def _session_cookie(messages: list[dict]) -> str | None:
    for message in messages:
        if message["type"] != "http.response.start":
            continue
        for name, value in message["headers"]:
            if name == b"set-cookie" and value.startswith(b"planline_local_session="):
                return value.decode("ascii")
    return None


def test_root_dashboard_still_issues_the_session_cookie() -> None:
    import asyncio

    sent = asyncio.run(_collect(_scope(path="/")))
    cookie = _session_cookie(sent)
    assert cookie is not None
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie


def test_every_workspace_page_issues_the_session_cookie_on_html_navigation() -> None:
    import asyncio

    for path in ("/dashboard", "/drawing", "/ocr", "/settings", "/documentation"):
        sent = asyncio.run(
            _collect(
                _scope(
                    path=path,
                    headers=[(b"host", b"localhost"), (b"accept", b"text/html,*/*;q=0.8")],
                )
            )
        )
        cookie = _session_cookie(sent)
        assert cookie is not None, f"{path} did not establish the local session"
        assert "HttpOnly" in cookie and "SameSite=Strict" in cookie


def test_api_and_asset_requests_do_not_issue_the_session_cookie() -> None:
    import asyncio

    for path, accept in (("/api/health", "text/html,*/*"), ("/app.js", "*/*"), ("/planline-ui.css", "*/*")):
        sent = asyncio.run(
            _collect(_scope(path=path, headers=[(b"host", b"localhost"), (b"accept", accept.encode())]))
        )
        assert _session_cookie(sent) is None, f"{path} should not establish the local session"


def test_html_navigation_to_secondary_page_allows_mutation_without_403(monkeypatch) -> None:
    """Regression: entering through a secondary page must not break local mutations."""
    monkeypatch.setattr(api.app.state, "local_api_token", _TOKEN, raising=False)
    payload = {
        "segment_values": ["3000"],
        "segment_verified": [True],
        "overall_value": "3000",
        "overall_verified": True,
        "unit": "mm",
    }
    client = TestClient(api.app)

    # A browser navigation sends Accept: text/html; the TestClient default
    # does not, so simulate the real navigation explicitly.
    landing = client.get("/dashboard", headers={"accept": "text/html,*/*;q=0.8"})
    assert landing.status_code == 200
    assert any(
        "planline_local_session=" + _TOKEN in value
        for value in landing.headers.get_list("set-cookie")
    )

    mutation = client.post(
        "/api/validate-dimension-chain",
        json=payload,
        headers={"origin": "http://testserver"},
    )
    assert mutation.status_code == 200
    assert mutation.json()["status"] == "matches"
