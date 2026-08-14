r"""Rebuild the credential-free console evidence in ``docs/assets``.

Run ``pip install -e \".[docs]\" && playwright install chromium`` once, then
``python scripts/capture_ui.py``.

The script starts the gateway itself on an ephemeral loopback port with every upstream URL
empty, so the default capture is the honest $0 free path: four ``unconfigured`` services and a
gateway that is up. The optional second capture starts a tiny in-process stub that answers
``GET /health`` on loopback and points one upstream at it, which renders the ``up`` badge
without any network access or any P1-P4 code.

Request IDs are supplied through the ``X-Request-ID`` header the gateway already honours, so
the footer shows a real correlation id and the page contains no per-run text.

Byte-stability is scoped to one pin. ``[docs]`` pins ``playwright==1.62.0``, and the captures
committed under ``docs/assets`` reproduce byte-for-byte only with that release and the Chromium
build ``playwright install chromium`` downloads for it. Any other Playwright or Chromium version
may rasterise the identical DOM differently, so a hash mismatch after an upgrade is expected and
means "re-run this script and commit the new PNGs", not "the console changed".
"""

from __future__ import annotations

import argparse
import hashlib
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Page

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "assets"
API_KEY = "dev-local"
REQUEST_ID = "capture-fixed"
VIEWPORT = {"width": 1100, "height": 900}
UNCONFIGURED_CAPTURE = ASSETS / "ui-status-unconfigured.png"
PARTIAL_CAPTURE = ASSETS / "ui-status-partial.png"
EMPTY_UPSTREAMS = {
    "PRODUCTION_RAG_URL": "",
    "AGENTIC_RAG_URL": "",
    "MAO_URL": "",
    "REPOMIND_URL": "",
}


class _HealthOnlyHandler(BaseHTTPRequestHandler):
    """Answer ``GET /health`` and nothing else, on loopback only."""

    def do_GET(self) -> None:
        if self.path != "/health":
            self.send_error(404)
            return
        body = b'{"status":"ok"}'
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        del format, args


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _wait_for_health(base_url: str, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(0.25)
    raise RuntimeError(f"gateway at {base_url} did not become healthy in {timeout:.0f}s")


@contextmanager
def _stub_upstream() -> Iterator[str]:
    """Serve a loopback-only ``/health`` so one service can render as ``up``."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), _HealthOnlyHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


@contextmanager
def _gateway(upstreams: dict[str, str]) -> Iterator[str]:
    """Start the gateway with an explicit, credential-free environment."""

    port = _free_port()
    environment = os.environ.copy()
    environment.update(EMPTY_UPSTREAMS)
    environment.update(upstreams)
    environment["GATEWAY_API_KEYS"] = API_KEY
    environment["PYTHONPATH"] = str(ROOT / "src")
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "gateway.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=ROOT,
        env=environment,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        _wait_for_health(base_url)
        yield base_url
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()


def _capture(page: Page, base_url: str, destination: str | Path) -> None:
    page.goto(f"{base_url}/", wait_until="networkidle")
    page.locator("#service-status-heading").wait_for(state="visible")
    page.screenshot(path=destination, full_page=True, animations="disabled", caret="hide")


def _print_hash(path: Path) -> None:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    print(f"{digest}  {path.relative_to(ROOT).as_posix()}")


def capture(*, with_partial: bool) -> None:
    """Write the console captures documented in the README and case study."""

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            'Playwright is documentation-only; install it with pip install -e ".[docs]"'
        ) from exc

    ASSETS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport=VIEWPORT, device_scale_factor=2)
        page.set_extra_http_headers({"X-Request-ID": REQUEST_ID})

        with _gateway({}) as base_url:
            _capture(page, base_url, UNCONFIGURED_CAPTURE)
        _print_hash(UNCONFIGURED_CAPTURE)

        if with_partial:
            with _stub_upstream() as stub_url, _gateway({"PRODUCTION_RAG_URL": stub_url}) as gw:
                _capture(page, gw, PARTIAL_CAPTURE)
            _print_hash(PARTIAL_CAPTURE)

        browser.close()


def main() -> int:
    """Parse CLI arguments and return a process exit code."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-partial",
        action="store_true",
        help="capture only the four-unconfigured free path",
    )
    args = parser.parse_args()
    try:
        capture(with_partial=not args.no_partial)
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(f"capture failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
