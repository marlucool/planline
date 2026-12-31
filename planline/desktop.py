"""Launch Planline in a native desktop window backed by its local API."""
from __future__ import annotations

import secrets

import socket
import sys
import threading
import time


def _create_local_listener() -> socket.socket:
    """Bind the desktop API's loopback socket once and keep it reserved.

    Passing this socket to Uvicorn avoids a close-and-rebind race in which
    another local process could claim the probed port before the API starts.
    """
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        listener.bind(("127.0.0.1", 0))
        listener.listen(128)
    except OSError:
        listener.close()
        raise
    return listener


class DesktopBridge:
    """Small pywebview bridge for desktop-only actions."""

    def close_window(self) -> None:
        import webview
        if webview.windows:
            webview.windows[0].destroy()


def main() -> int:
    try:
        import webview
    except ImportError:
        print(
            "The desktop window dependency is missing. Install it with:\n"
            "  python -m pip install -r requirements-desktop.txt",
            file=sys.stderr,
        )
        return 2

    import uvicorn

    from .api import app

    # A per-launch secret authorizes browser mutations from this desktop session.
    app.state.local_api_token = secrets.token_urlsafe(32)

    listener = _create_local_listener()
    port = int(listener.getsockname()[1])
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_level="warning",
            access_log=False,
            lifespan="on",
        )
    )
    thread = threading.Thread(
        target=server.run,
        kwargs={"sockets": [listener]},
        daemon=True,
        name="planline-local-api",
    )
    try:
        thread.start()
        deadline = time.monotonic() + 20
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.1)
        if not server.started:
            server.should_exit = True
            thread.join(timeout=3)
            print("Planline's local API did not start. Check the Python installation.", file=sys.stderr)
            return 1

        webview.create_window(
            "Planline — Floor-plan and OCR Studio",
            f"http://127.0.0.1:{port}/",
            width=1500,
            height=980,
            min_size=(1024, 700),
            background_color="#171b18",
            js_api=DesktopBridge(),
        )
        webview.start(debug=False)
        return 0
    finally:
        server.should_exit = True
        if thread.is_alive():
            thread.join(timeout=5)
        listener.close()


if __name__ == "__main__":
    raise SystemExit(main())
