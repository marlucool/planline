from __future__ import annotations

import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from scripts.build_ui_preview import build_preview


def test_every_generated_page_loads_all_stylesheets_and_renders_styled_content() -> None:
    """Catch missing CSS, broken relative asset paths, and browser errors on any page."""
    with TemporaryDirectory(prefix="planline-all-pages-") as temporary:
        site = build_preview(Path(temporary) / "site")
        # This preserved HTML file is an archived prototype source, not a
        # generated Planline page. Its old API calls and stylesheet are not part
        # of the supported preview; all current workspace and docs pages remain in scope.
        archived_prototype = Path("docs/archive/planline-webui-prototype/web/index.html")
        pages = sorted(
            page for page in site.rglob("*.html")
            if page.relative_to(site) != archived_prototype
        )
        assert pages, "The static preview did not generate any HTML pages."

        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = int(probe.getsockname()[1])

        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "http.server",
                str(port),
                "--bind",
                "127.0.0.1",
                "--directory",
                str(site),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            base_url = f"http://127.0.0.1:{port}/"
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError("Static preview server exited before becoming ready.")
                try:
                    with urllib.request.urlopen(base_url, timeout=1) as response:
                        if response.status == 200:
                            break
                except (OSError, urllib.error.URLError):
                    time.sleep(0.1)
            else:
                raise RuntimeError("Static preview server did not become ready.")

            failures: list[str] = []
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                try:
                    for html_file in pages:
                        relative_path = html_file.relative_to(site).as_posix()
                        page_failures: list[str] = []
                        page = browser.new_page(viewport={"width": 1440, "height": 1000})
                        page.on(
                            "pageerror",
                            lambda error, errors=page_failures: errors.append(
                                f"JavaScript error: {error}"
                            ),
                        )
                        def record_request_failure(request, errors=page_failures, page_path=relative_path):
                            # The legacy Architecture URL intentionally redirects to the
                            # generated article; Chromium reports the replaced document as aborted.
                            expected_legacy_redirect = (
                                page_path in {"architecture.html", "architecture.md/index.html"}
                                and request.url == base_url + page_path
                                and request.failure == "net::ERR_ABORTED"
                            )
                            if not expected_legacy_redirect:
                                errors.append(f"request failed: {request.url} ({request.failure})")

                        page.on("requestfailed", record_request_failure)
                        page.on(
                            "response",
                            lambda response, errors=page_failures: errors.append(
                                f"HTTP {response.status}: {response.url}"
                            )
                            if response.status >= 400 and response.url.startswith(base_url)
                            else None,
                        )

                        # Static pages may keep harmless asynchronous requests alive; the explicit
                        # stylesheet wait below is the readiness condition we actually need.
                        response = page.goto(base_url + relative_path, wait_until="domcontentloaded")
                        if response is None or not response.ok:
                            page_failures.append(f"page did not return HTTP 2xx: {relative_path}")
                        if relative_path in {"architecture.html", "architecture.md/index.html"} and not page.url.endswith(
                            "/documentation/ARCHITECTURE.md.html"
                        ):
                            page_failures.append(
                                f"legacy Architecture alias {relative_path} did not redirect to its documentation article"
                            )

                        # The static preview banner is the only runtime notice;
                        # local-app status dots and labels must not imply a connected backend.
                        expect(page.locator(".top-meta")).to_be_hidden()

                        if relative_path.startswith("documentation/"):
                            nav_labels = page.locator(".top-links a").all_text_contents()
                            if any(label.strip().casefold() == "architecture" for label in nav_labels):
                                page_failures.append("Documentation page still shows Architecture in the workspace navbar")

                        # Wait for stylesheets to finish loading before checking computed styles.
                        page.wait_for_function(
                            """() => [...document.querySelectorAll('link[rel="stylesheet"]')]
                              .every(link => link.sheet && link.sheet.cssRules.length > 0)""",
                            timeout=10000,
                        )

                        stylesheet_state = page.locator('link[rel="stylesheet"]').evaluate_all(
                            """links => links.map(link => ({
                              href: link.href,
                              loaded: Boolean(link.sheet),
                              rules: link.sheet ? link.sheet.cssRules.length : 0
                            }))"""
                        )
                        if not stylesheet_state:
                            page_failures.append("page has no stylesheets")
                        for stylesheet in stylesheet_state:
                            if not stylesheet["loaded"] or stylesheet["rules"] < 1:
                                page_failures.append(f"stylesheet failed to load: {stylesheet['href']}")
                        if not page.locator("body").evaluate(
                            "element => getComputedStyle(element).fontFamily !== ''"
                        ):
                            page_failures.append("body has no computed font family")

                        if page.locator(".topbar").count():
                            if page.locator(".topbar").evaluate("element => getComputedStyle(element).position") != "sticky":
                                page_failures.append(f"top navigation is not sticky on {relative_path}")
                        if page.locator("main").count() != 1:
                            page_failures.append(f"expected one main landmark on {relative_path}")

                        failures.extend(f"{relative_path}: {message}" for message in page_failures)
                        page.close()
                finally:
                    browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

        assert not failures, "\n".join(failures)
