"""Verify `t` (`map t createTabInGroup`) creates a new tab in the originator's group.

Test flow:
  1. Open key-dispatch.html and group the active tab via SETUP_GROUP_ACTIVE.
  2. Send hardware key 't' via UiAutomation pressKeyCode.
  3. Assert via EXTPROBE_TAB events that a new tab is created and joins the
     originator's tab group.
"""

from __future__ import annotations

import time

import pytest

pytest.importorskip("uiautomator2")

from lib.cromite import Cromite  # noqa: E402
from lib.keys import Keys  # noqa: E402
from lib.logcat import Logcat  # noqa: E402
from lib.vimium import VimiumController  # noqa: E402

from .helpers import group_active_tab, tab_events  # noqa: E402


@pytest.mark.extensions
@pytest.mark.vimium
def test_t_binding_creates_tab_in_group(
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

    pre_key_len = len(logcat.text())
    Keys(ui).send("t")

    deadline = time.monotonic() + 8.0
    new_tab_seen = False
    grouped_seen = False
    while time.monotonic() < deadline:
        events = tab_events(logcat.text(), since_index=pre_key_len)
        if any(e["label"] == "onCreated" for e in events):
            new_tab_seen = True
        if any(
            str(e["label"]).startswith("onUpdated") and e["gid"] != -1
            for e in events
        ):
            grouped_seen = True
        if new_tab_seen and grouped_seen:
            break
        time.sleep(0.4)

    events = tab_events(logcat.text(), since_index=pre_key_len)
    if not new_tab_seen:
        pytest.fail(f"Hardware key 't' did not create a new tab. Events: {events!r}")
    if not grouped_seen:
        pytest.fail(
            f"New tab created after 't' but no tab joined a group. Events: {events!r}"
        )

    created_ids = {int(e["id"]) for e in events if e["label"] == "onCreated"}
    new_tab_final_gid: dict[int, int] = {}
    for e in events:
        tid = int(e["id"])
        if tid in created_ids:
            new_tab_final_gid[tid] = int(e["gid"])

    grouped_new_tabs = {
        tid: gid for tid, gid in new_tab_final_gid.items() if gid != -1
    }
    if not grouped_new_tabs:
        pytest.fail(
            "New tab(s) created but none joined a group. "
            f"Final state: {new_tab_final_gid!r}"
        )
    for tid, gid in grouped_new_tabs.items():
        if gid != originator_gid:
            pytest.fail(
                f"New tab {tid} joined group {gid} instead of inheriting "
                f"originator group {originator_gid}."
            )
