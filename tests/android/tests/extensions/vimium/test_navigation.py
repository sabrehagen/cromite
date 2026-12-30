"""Vimium C config persistence and `h`/`l` history navigation tests."""

from __future__ import annotations

import re
import time

import pytest

pytest.importorskip("uiautomator2")

from lib.cromite import Cromite  # noqa: E402
from lib.keys import Keys  # noqa: E402
from lib.logcat import Logcat  # noqa: E402
from lib.vimium import VimiumController  # noqa: E402

from .conftest import USER_KEY_MAPPINGS, USER_LINK_HINT_CHARS  # noqa: E402


@pytest.mark.extensions
@pytest.mark.vimium
def test_user_config_applied_to_vimium_storage(
    logcat: Logcat,
    vimium: VimiumController,
) -> None:
    deadline = time.monotonic() + 15.0
    marker_line = ""
    while time.monotonic() < deadline:
        for line in logcat.text().splitlines():
            if "VIMIUM_CONFIG_VERIFIED" in line:
                marker_line = line
                break
        if marker_line:
            break
        time.sleep(0.5)

    if not marker_line:
        pytest.fail(
            "Vimium worker.js never logged VIMIUM_CONFIG_VERIFIED within 15s."
        )

    # Vimium C's upgradeKeyMappings prepends a short metadata flag, so the
    # persisted length is >= len(USER_KEY_MAPPINGS).
    expected_len = len(USER_KEY_MAPPINGS)
    match = re.search(r"keyMappings_len=(\d+)", marker_line)
    if not match or int(match.group(1)) < expected_len:
        pytest.fail(
            f"keyMappings length too short: expected >= {expected_len}, "
            f"marker: {marker_line!r}"
        )
    if f"linkHintCharacters={USER_LINK_HINT_CHARS}" not in marker_line:
        pytest.fail(
            f"linkHintCharacters mismatch: expected {USER_LINK_HINT_CHARS!r}, "
            f"marker: {marker_line!r}"
        )


@pytest.mark.extensions
@pytest.mark.vimium
def test_h_goes_back_and_l_goes_forward(
    cromite: Cromite,
    ui,
    vimium: VimiumController,
    local_pages: str,
) -> None:
    cromite.launch_url(f"{local_pages}history-stepper.html")

    if not ui.d(text="PAGE_B_MARKER").wait(timeout=10.0):
        pytest.fail("history-stepper never reached PAGE_B_MARKER state.")

    time.sleep(1.0)
    keys = Keys(ui)

    keys.send("h")
    if not ui.d(text="PAGE_A_MARKER").wait(timeout=5.0):
        pytest.fail("After hardware 'h' keypress, marker did not return to PAGE_A_MARKER.")

    keys.send("l")
    if not ui.d(text="PAGE_B_MARKER").wait(timeout=5.0):
        pytest.fail("After hardware 'l' keypress, marker did not return to PAGE_B_MARKER.")
