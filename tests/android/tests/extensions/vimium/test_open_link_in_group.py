"""Verify Shift+F opens a hinted link in a new tab inside the originator's group.

Test flow:
  1. Open key-dispatch.html and group the active tab via SETUP_GROUP_ACTIVE.
  2. Send hardware Shift+F via UiAutomation pressKeyCode to activate link hints.
  3. Read the assigned hint chars for `id=link-to-a` from VIMIUM_HINT_TARGET
     and type them as hardware keys.
  4. Assert via EXTPROBE_TAB events that the newly opened tab inherits the
     originator's groupId.
"""

from __future__ import annotations

import time

import pytest

pytest.importorskip("uiautomator2")

from lib.cromite import Cromite  # noqa: E402
from lib.keys import Keys  # noqa: E402
from lib.logcat import Logcat  # noqa: E402
from lib.vimium import VimiumController  # noqa: E402

from .helpers import find_link_hint, group_active_tab, tab_events  # noqa: E402


@pytest.mark.extensions
@pytest.mark.vimium
def test_shift_f_link_opens_in_same_group(
    cromite: Cromite,
    logcat: Logcat,
    ui,
    vimium: VimiumController,
    local_pages: str,
) -> None:
    cromite.launch_url(f"{local_pages}key-dispatch.html")
    if not ui.d(text="KEY_DISPATCH_PAGE").wait(timeout=10.0):
        pytest.fail("key-dispatch page did not load.")
    time.sleep(1.0)

    originator_gid = group_active_tab(ui, logcat)

    keys = Keys(ui)
    hints_start = len(logcat.text())
    keys.send_shift("f")
    link_hint = find_link_hint(logcat, since_index=hints_start, link_id="link-to-a")
    if not link_hint:
        pytest.fail(
            "Vimium did not log VIMIUM_HINT_TARGET id=link-to-a after Shift+F. "
            "Check logcat for VIMIUM_HINTS_ASSIGNED."
        )

    open_start = len(logcat.text())
    for ch in link_hint:
        keys.send(ch.lower())
        time.sleep(0.2)

    deadline = time.monotonic() + 8.0
    new_tab_gid = -1
    while time.monotonic() < deadline:
        events = tab_events(logcat.text(), since_index=open_start)
        new_ids = {int(e["id"]) for e in events if e["label"] == "onCreated"}
        for e in events:
            if int(e["id"]) in new_ids and int(e["gid"]) != -1:
                new_tab_gid = int(e["gid"])
                break
        if new_tab_gid != -1:
            break
        time.sleep(0.3)

    events = tab_events(logcat.text(), since_index=open_start)
    if new_tab_gid == -1:
        pytest.fail(
            f"After Shift+F + hint {link_hint!r}, no new tab landed in a group. "
            f"Tab events: {events!r}"
        )
    if new_tab_gid != originator_gid:
        pytest.fail(
            f"New tab group {new_tab_gid} != originator group {originator_gid}. "
            "Tab-group inheritance failed for Shift+F-opened tabs."
        )
