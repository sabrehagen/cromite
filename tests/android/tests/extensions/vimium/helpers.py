"""Shared logcat parsers and tab-group helpers for Vimium C Android tests."""

from __future__ import annotations

import re
import time

import pytest

from lib.logcat import Logcat

_TAB_RE = re.compile(
    r"EXTPROBE_TAB (?P<label>\S+) id=(?P<id>-?\d+) groupId=(?P<gid>-?\d+) url=(?P<url>[^\s\",]*)"
)

_HINT_TARGET_RE = re.compile(
    r'VIMIUM_HINT_TARGET chars=(?P<chars>\S+) id=(?P<id>[^\s]*) '
    r'tag=(?P<tag>\S+) text="(?P<text>[^"]*)" href=(?P<href>[^\s",]*)'
)


def tab_events(text: str, since_index: int = 0) -> list[dict[str, object]]:
    """Parse all EXTPROBE_TAB lines in `text` starting at `since_index`."""
    return [
        {
            "label": m.group("label"),
            "id": int(m.group("id")),
            "gid": int(m.group("gid")),
            "url": m.group("url"),
        }
        for m in _TAB_RE.finditer(text, since_index)
    ]


def find_link_hint(
    logcat: Logcat,
    since_index: int,
    link_id: str,
    timeout: float = 8.0,
) -> str:
    """Poll logcat for a VIMIUM_HINT_TARGET line matching `link_id`."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        text = logcat.text()[since_index:]
        for m in _HINT_TARGET_RE.finditer(text):
            if m.group("id") == link_id:
                return m.group("chars")
        time.sleep(0.3)
    return ""


def group_active_tab(ui, logcat: Logcat, timeout: float = 6.0) -> int:
    """Click SETUP_GROUP_ACTIVE on key-dispatch.html and return the new groupId."""
    setup_start = len(logcat.text())
    ui.click_text("SETUP_GROUP_ACTIVE", timeout=5.0)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for line in logcat.text()[setup_start:].splitlines():
            if "EXTPROBE_GROUP_CREATED" in line:
                match = re.search(r"groupId=(-?\d+)", line)
                if match:
                    gid = int(match.group(1))
                    if gid != -1:
                        return gid
        time.sleep(0.3)
    pytest.fail(
        "Probe did not create a tab group for the active tab — "
        "chrome.tabs.group may not work on this Cromite build."
    )
