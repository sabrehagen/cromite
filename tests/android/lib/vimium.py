"""Vimium C extension ID derivation and controller."""

from __future__ import annotations

import hashlib
import re
import time
from typing import Optional

from .adb import Adb
from .logcat import Logcat

_SOURCE_URL_RE = re.compile(r"chrome-extension://([a-p]{32})/")


def compute_extension_id_from_path(path: str) -> str:
    """Compute Chromium's deterministic unpacked extension ID for `path`.

    Mirrors Chromium's ``extensions/common/extension_id.cc``
    (``GenerateIdForPath``): take SHA-256 of the UTF-8 path bytes, take the
    first 32 hex nibbles (16 bytes), and map 0-f -> a-p.
    """
    digest_hex = hashlib.sha256(path.encode("utf-8")).hexdigest()[:32]
    return "".join(chr(int(c, 16) + ord("a")) for c in digest_hex)


def discover_vimium_id(
    logcat: Logcat,
    expected_path: Optional[str] = None,
    timeout: float = 15.0,
) -> Optional[str]:
    """Return Vimium C's extension ID from its install path or logcat."""
    if expected_path:
        return compute_extension_id_from_path(expected_path)

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        match = _SOURCE_URL_RE.search(logcat.text())
        if match:
            return match.group(1)
        time.sleep(0.5)
    return None


class VimiumController:
    """Holds runtime metadata for a loaded Vimium C extension instance."""

    def __init__(self, adb: Adb, ui, ext_id: str):
        self.adb = adb
        self.ui = ui
        self.ext_id = ext_id
        self.options_url = f"chrome-extension://{ext_id}/pages/options.html"
