from __future__ import annotations

import importlib
import socket
import sys
from types import SimpleNamespace
from urllib.parse import urlparse


def test_local_listener_is_bound_to_loopback_and_accepts_connections() -> None:
    desktop = importlib.import_module("planline.desktop")
    listener = desktop._create_local_listener()
    try:
        host, port = listener.getsockname()
        assert host == "127.0.0.1"
        assert isinstance(port, int) and port > 0
        with socket.create_connection((host, port), timeout=1) as client:
            connection, _address = listener.accept()
            connection.close()
            client.close()
    finally:
        listener.close()


def test_desktop_passes_the_same_reserved_socket_to_uvicorn(monkeypatch) -> None:
    desktop = importlib.import_module("planline.desktop")
    observed: dict[str, object] = {}

    class FakeConfig:
        def __init__(self, app, *, host: str, port: int, **kwargs) -> None:
            observed["config_app"] = app
            observed["config_host"] = host
            observed["config_port"] = port
            observed["config_kwargs"] = kwargs

    class FakeServer:
        def __init__(self, config) -> None:
            self.config = config
            self.started = False
            self.should_exit = False
            observed["server"] = self

        def run(self, *, sockets) -> None:
            assert len(sockets) == 1
            listener = sockets[0]
            observed["listener"] = listener
            observed["listener_address"] = listener.getsockname()
            observed["listener_fileno_at_start"] = listener.fileno()
            self.started = True

    class FakeWebview:
        windows: list[object] = []

        @staticmethod
        def create_window(title: str, url: str, **kwargs) -> None:
            observed["window_title"] = title
            observed["window_url"] = url
            observed["window_kwargs"] = kwargs

        @staticmethod
        def start(*, debug: bool = False) -> None:
            observed["webview_debug"] = debug

    fake_uvicorn = SimpleNamespace(Config=FakeConfig, Server=FakeServer)
    fake_webview = FakeWebview()
    fake_app = SimpleNamespace(state=SimpleNamespace())
    monkeypatch.setitem(sys.modules, "uvicorn", fake_uvicorn)
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    monkeypatch.setitem(sys.modules, "planline.api", SimpleNamespace(app=fake_app))

    assert desktop.main() == 0

    assert observed["config_app"] is fake_app
    assert observed["config_host"] == "127.0.0.1"
    assert observed["config_port"] == observed["listener_address"][1]
    assert observed["listener_address"][0] == "127.0.0.1"
    assert observed["listener_fileno_at_start"] >= 0
    assert observed["window_title"] == "Planline — Floor-plan and OCR Studio"
    parsed_url = urlparse(observed["window_url"])
    assert parsed_url.hostname == "127.0.0.1"
    assert parsed_url.port == observed["config_port"]
    assert observed["webview_debug"] is False
    assert observed["listener"].fileno() == -1
    assert observed["server"].should_exit is True
