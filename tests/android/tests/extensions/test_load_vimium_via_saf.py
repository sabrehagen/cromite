"""Regression test for loading an unpacked extension via Android's SAF picker.

Verifies that enabling Developer mode on chrome://extensions and picking an
unpacked extension folder via SAF does not crash Cromite (previously triggered
an NPE in ExtensionsMenuBridge.onActionAdded, fixed upstream in Cromite v148).
"""

from __future__ import annotations

import os
import shlex
import time
from pathlib import Path

import pytest

from lib.adb import Adb
from lib.cromite import Cromite
from lib.first_run import dismiss_first_run
from lib.logcat import Logcat

pytest.importorskip("uiautomator2")

EXTENSION_FOLDER_NAME = os.environ.get("EXTENSION_FOLDER_NAME", "vimium-dist")
EXTENSIONS_URL = "chrome://extensions"


def _try_click(
    ui, candidates: list[tuple[str, str]], timeout: float = 5.0
) -> str | None:
    """Try each (kind, value) locator until one succeeds."""
    for kind, value in candidates:
        try:
            if kind == "text":
                ui.click_text(value, timeout=timeout)
            elif kind == "textContains":
                ui.click_textcontains(value, timeout=timeout)
            elif kind == "desc":
                ui.click_desc(value, timeout=timeout)
            else:  # pragma: no cover
                raise ValueError(f"unknown kind: {kind}")
            return f"{kind}={value}"
        except TimeoutError:
            continue
    return None


@pytest.mark.extensions
@pytest.mark.saf
@pytest.mark.slow
def test_load_unpacked_vimium_via_saf(
    adb: Adb,
    cromite: Cromite,
    logcat: Logcat,
    ui,
    test_logdir: Path,
) -> None:
    remote_manifest = f"/sdcard/Download/{EXTENSION_FOLDER_NAME}/manifest.json"
    if not adb.shell(f"test -f {shlex.quote(remote_manifest)}").ok:
        pytest.skip(
            f"Unpacked extension not staged on device at {remote_manifest}; "
            "push vimium-c dist to /sdcard/Download/vimium-dist to run SAF test."
        )

    snapshots_dir = test_logdir / "snapshots"
    snapshots_dir.mkdir(exist_ok=True)
    snap_idx = 0

    def snap(label: str) -> None:
        nonlocal snap_idx
        snap_idx += 1
        prefix = f"{snap_idx:02d}-{label}"
        try:
            ui.screenshot(str(snapshots_dir / f"{prefix}.png"))
        except Exception as exc:  # noqa: BLE001
            (snapshots_dir / f"{prefix}-screenshot-error.txt").write_text(
                repr(exc), encoding="utf-8"
            )
        try:
            ui.dump_hierarchy(str(snapshots_dir / f"{prefix}.xml"))
        except Exception as exc:  # noqa: BLE001
            (snapshots_dir / f"{prefix}-hierarchy-error.txt").write_text(
                repr(exc), encoding="utf-8"
            )

    cromite.write_cmdline(
        "--enable-features=EnableExtensionsAndroid",
        "--no-first-run",
    )

    cromite.launch()
    pid = cromite.wait_alive()
    snap("after-launch")

    actions = dismiss_first_run(ui)
    for i, action in enumerate(actions, start=1):
        snap(f"first-run-{i:02d}-{action.replace(':', '-').replace(' ', '_')}")
    snap("after-first-run")

    try:
        ui.navigate_via_url_bar(EXTENSIONS_URL, timeout=5.0)
    except TimeoutError:
        snap("url-bar-not-found")
        pytest.fail(
            "Couldn't locate the URL bar to type chrome://extensions. "
            f"Inspect {snapshots_dir} for the current UI hierarchy."
        )
    time.sleep(2.0)
    snap("after-url-nav")

    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        if any(
            ui.wait_for_text(s, timeout=1.0)
            for s in ("Developer mode", "Load unpacked", "No extensions installed")
        ):
            break

    # Toggle Developer mode via ToggleButton resource-id="devMode" rather than
    # clicking the non-clickable TextView label sharing the same text.
    try:
        ui.click_resource_id("devMode", timeout=5.0)
        time.sleep(1.5)
        snap("after-developer-mode")
    except TimeoutError:
        snap("dev-mode-toggle-not-found")
        try:
            ui.click_class_with_text(
                "android.widget.ToggleButton", "Developer mode", timeout=3.0
            )
            time.sleep(1.5)
            snap("after-developer-mode-fallback")
        except TimeoutError:
            pass

    clicked = _try_click(
        ui,
        [
            ("text", "Load unpacked"),
            ("text", "LOAD UNPACKED"),
            ("text", "Load Unpacked"),
            ("textContains", "Load unpacked"),
            ("textContains", "Load extension"),
            ("desc", "Load unpacked"),
        ],
        timeout=4.0,
    )
    if not clicked:
        snap("load-unpacked-not-found")
        pytest.fail(
            f"'Load unpacked' button not located on chrome://extensions. "
            f"Inspect snapshots in {snapshots_dir}."
        )
    snap("after-load-unpacked-click")

    snap("picker-open")
    if not _try_click(
        ui,
        [
            ("text", "Download"),
            ("text", "Downloads"),
            ("textContains", "Download"),
        ],
        timeout=5.0,
    ):
        snap("download-folder-not-found")
        pytest.fail("Download folder not visible in SAF picker root.")
    snap("inside-download-folder")
    time.sleep(1.5)

    if not _try_click(
        ui,
        [
            ("text", EXTENSION_FOLDER_NAME),
            ("textContains", EXTENSION_FOLDER_NAME),
        ],
        timeout=10.0,
    ):
        snap("extension-folder-not-found")
        pytest.fail(f"Folder {EXTENSION_FOLDER_NAME!r} not visible under Download/.")
    snap("inside-extension-folder")
    time.sleep(1.0)

    if not _try_click(
        ui,
        [
            ("text", "USE THIS FOLDER"),
            ("text", "Use this folder"),
            ("desc", "Use this folder"),
            ("text", "Select"),
            ("text", "OK"),
        ],
        timeout=5.0,
    ):
        snap("use-folder-button-not-found")
        pytest.fail("'USE THIS FOLDER' button not found in SAF picker.")
    snap("after-use-folder")

    _try_click(
        ui,
        [
            ("text", "Allow"),
            ("text", "ALLOW"),
            ("text", "Use this folder"),
        ],
        timeout=3.0,
    )
    snap("after-allow")

    deadline = time.monotonic() + 12.0
    saw_crash = False
    process_alive = True
    last_pid = pid
    while time.monotonic() < deadline:
        if logcat.has_crash():
            saw_crash = True
            break
        cur = cromite.pid()
        if cur is None:
            process_alive = False
            time.sleep(1.0)
            break
        last_pid = cur
        time.sleep(0.5)
    snap("after-crash-window")

    if saw_crash:
        pytest.fail(
            "Cromite crashed while reading the extension via SAF.\n"
            "Crash excerpt:\n" + logcat.crash_excerpt(context=10)
        )

    if not process_alive:
        if logcat.has_crash():
            pytest.fail(
                "Cromite process died with crash signature in logcat:\n"
                + logcat.crash_excerpt(context=10)
            )
        pytest.fail(
            "Cromite process disappeared after SAF folder pick without a "
            "recognised crash signature. Logcat tail:\n"
            + "\n".join(logcat.text().splitlines()[-100:])
        )

    if last_pid != pid:
        pytest.fail(
            f"Cromite main process restarted (old pid={pid}, new pid={last_pid}) — "
            "likely crashed and relaunched."
        )
