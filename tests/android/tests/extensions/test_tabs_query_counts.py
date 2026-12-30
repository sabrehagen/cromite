"""Verify chrome.tabs.* and chrome.tabGroups.* APIs from an Android extension SW.

Exercises:
  - chrome.tabs.create() from an MV3 service worker (verifies
    Fix-chrome.tabs.create-No-current-window-on-Android.patch)
  - chrome.tabs.query({}) before and after chrome.tabs.discard()
  - chrome.tabs.move() + chrome.tabs.get()
  - chrome.tabs.group() + chrome.tabGroups.get() + chrome.tabs.ungroup()
"""

from __future__ import annotations

import re
import time
from pathlib import Path

import pytest

from lib.cromite import Cromite
from lib.first_run import dismiss_first_run
from lib.logcat import Logcat

pytest.importorskip("uiautomator2")

SUITE_ROOT = Path(__file__).resolve().parents[2]
TABS_COUNTER_LOCAL = SUITE_ROOT / "fixtures" / "test-extensions" / "tabs-counter"

_COUNT_RE = re.compile(r"TABS_COUNTER count=(\d+)")


def _last_logged_count(logcat: Logcat) -> int | None:
    counts = [int(m.group(1)) for m in _COUNT_RE.finditer(logcat.text())]
    return counts[-1] if counts else None


def _tabs_counter_tail(logcat: Logcat, limit: int = 2500) -> str:
    lines = [ln for ln in logcat.text().splitlines() if "TABS_COUNTER" in ln]
    return "\n".join(lines)[-limit:]


@pytest.mark.extensions
def test_tabs_query_returns_all_open_tabs(
    cromite: Cromite,
    logcat: Logcat,
    ui,
) -> None:
    target = cromite.stage_extension(TABS_COUNTER_LOCAL, "tabs-counter")

    cromite.write_cmdline(
        "--enable-features=EnableExtensionsAndroid,LogJsConsoleMessages",
        f"--load-extension={target}",
        "--no-first-run",
    )
    cromite.launch()
    cromite.wait_alive()
    dismiss_first_run(ui)

    # ------- create + query phase -------
    deadline = time.monotonic() + 14.0
    final = None
    while time.monotonic() < deadline:
        time.sleep(1.5)
        final = _last_logged_count(logcat)
        if final is not None and final >= 4:
            break

    if final is None:
        pytest.fail(
            "tabs-counter never logged a TABS_COUNTER count line.\n"
            "Logcat tail:\n" + "\n".join(logcat.text().splitlines()[-50:])
        )

    create_errors = re.findall(
        r"TABS_COUNTER create-error url=(\S+) err=(.+)", logcat.text()
    )
    if create_errors:
        details = "\n".join(f"  {url}: {err}" for url, err in create_errors[:5])
        pytest.fail(
            "chrome.tabs.create() failed inside the extension service worker.\n"
            f"Errors:\n{details}"
        )

    created = len(re.findall(r"TABS_COUNTER created id=", logcat.text()))
    expected = 1 + 3
    if final < expected:
        pytest.fail(
            f"chrome.tabs.query() reported {final} tabs, expected >= {expected} "
            f"(NTP + {created} created).\n"
            f"TABS_COUNTER lines:\n{_tabs_counter_tail(logcat)}"
        )

    # ------- post-discard phase -------
    deadline = time.monotonic() + 12.0
    post_discard = None
    while time.monotonic() < deadline:
        time.sleep(1.5)
        matches = list(
            re.finditer(r"TABS_COUNTER post-discard count=(\d+)", logcat.text())
        )
        if matches:
            post_discard = int(matches[-1].group(1))
            break

    if post_discard is None:
        discard_errors = re.findall(
            r"TABS_COUNTER (?:discard-error|discard-phase-error|post-discard-error) (.+)",
            logcat.text(),
        )
        if discard_errors:
            pytest.fail(
                "tabs-counter failed during discard phase:\n"
                + "\n".join(f"  {e}" for e in discard_errors[:10])
            )
        pytest.fail(
            "post-discard probe did not fire within 12s.\n"
            f"TABS_COUNTER lines:\n{_tabs_counter_tail(logcat)}"
        )

    if post_discard < expected:
        pytest.fail(
            f"chrome.tabs.query() reported {post_discard} tabs after discard, "
            f"expected >= {expected}.\n"
            f"TABS_COUNTER lines:\n{_tabs_counter_tail(logcat)}"
        )

    # ------- chrome.tabs.move phase -------
    deadline = time.monotonic() + 10.0
    move_ok: bool | None = None
    while time.monotonic() < deadline:
        text = logcat.text()
        if re.search(r"TABS_COUNTER moved id=\d+ from=\d+ to=\d+", text):
            move_ok = True
            break
        if re.search(r"TABS_COUNTER move-error", text):
            move_ok = False
            break
        time.sleep(0.5)

    if move_ok is False:
        err = re.search(r"TABS_COUNTER move-error err=(.+)", logcat.text())
        pytest.fail(
            f"chrome.tabs.move() failed on Android: "
            f"{err.group(1) if err else '(no detail)'}"
        )
    if move_ok is None:
        pytest.fail(
            "chrome.tabs.move() neither succeeded nor errored within 10s.\n"
            f"TABS_COUNTER lines:\n{_tabs_counter_tail(logcat)}"
        )

    # ------- chrome.tabs.group / chrome.tabGroups.* phase -------
    deadline = time.monotonic() + 10.0
    group_ok: bool | None = None
    while time.monotonic() < deadline:
        text = logcat.text()
        if re.search(r"TABS_COUNTER ungrouped tabIds=", text):
            group_ok = True
            break
        if re.search(r"TABS_COUNTER (group-error|group-missing|ungroup-missing)", text):
            group_ok = False
            break
        time.sleep(0.5)

    if group_ok is False:
        err_match = re.search(
            r"TABS_COUNTER (group-error|group-missing|ungroup-missing).*",
            logcat.text(),
        )
        pytest.fail(
            "chrome.tabs.group/ungroup failed on Android: "
            f"{err_match.group(0) if err_match else '(no detail)'}"
        )
    if group_ok is None:
        pytest.fail(
            "chrome.tabs.group/ungroup phase did not complete within 10s.\n"
            f"TABS_COUNTER lines:\n{_tabs_counter_tail(logcat)}"
        )

    if re.search(r"TABS_COUNTER tabGroups-missing", logcat.text()):
        pytest.fail("chrome.tabGroups namespace is missing on Cromite-Android.")
