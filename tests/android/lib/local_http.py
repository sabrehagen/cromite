"""Local static-file HTTP server for tests, exposed via `adb reverse`."""

from __future__ import annotations

import functools
import http.server
import socket
import socketserver
import threading
from pathlib import Path
from typing import Callable, Tuple

from .adb import Adb


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    """SimpleHTTPRequestHandler that suppresses per-request access logs."""

    def log_message(self, *_args, **_kwargs) -> None:
        return


class _ReusableThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_local_pages(
    adb: Adb,
    page_dir: Path,
) -> Tuple[str, Callable[[], None]]:
    """Serve `page_dir` over HTTP on a free localhost port and forward it to
    the device via `adb reverse`. Returns ``(base_url, teardown)``.
    """
    if not page_dir.is_dir():
        raise RuntimeError(f"page directory does not exist: {page_dir}")

    port = _find_free_port()
    handler_factory = functools.partial(_QuietHandler, directory=str(page_dir))
    httpd = _ReusableThreadingTCPServer(("127.0.0.1", port), handler_factory)

    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    try:
        adb.run("reverse", f"tcp:{port}", f"tcp:{port}", check=True)
    except Exception:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)
        raise

    base_url = f"http://localhost:{port}/"

    def teardown() -> None:
        try:
            adb.run("reverse", "--remove", f"tcp:{port}", check=False)
        except Exception:
            pass
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)

    return base_url, teardown
