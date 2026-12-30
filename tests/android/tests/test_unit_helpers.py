"""Host-side unit tests for tests/android helpers (no device required)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from lib.adb import AdbResult
from lib.cromite import CHROME_CMDLINE_PATH, Cromite
from lib.keys import META_CTRL_LEFT, META_SHIFT_LEFT, Keys, resolve_keycode
from lib.logcat import Logcat
from lib.vimium import compute_extension_id_from_path
from tests.extensions.vimium.helpers import find_link_hint, tab_events


@pytest.mark.unit
def test_compute_extension_id_from_path_matches_chromium_algorithm() -> None:
    ext_id = compute_extension_id_from_path(
        "/data/data/io.github.sabrehagen.cromite/files/vimium-dist"
    )
    assert len(ext_id) == 32
    assert set(ext_id) <= set("abcdefghijklmnop")
    # Deterministic across repeated invocations.
    assert ext_id == compute_extension_id_from_path(
        "/data/data/io.github.sabrehagen.cromite/files/vimium-dist"
    )


@pytest.mark.unit
def test_resolve_keycode_and_keys_modifiers() -> None:
    assert resolve_keycode("h") == 36
    assert resolve_keycode("H") == 36
    assert resolve_keycode(66) == 66
    with pytest.raises(ValueError):
        resolve_keycode("not_a_real_key")
    with pytest.raises(ValueError):
        resolve_keycode(True)  # type: ignore[arg-type]

    ui = MagicMock()
    ui.d.jsonrpc.pressKeyCode.return_value = True
    keys = Keys(ui)
    keys.send_shift("f")
    keys.send_ctrl("l")
    ui.d.jsonrpc.pressKeyCode.assert_any_call(34, META_SHIFT_LEFT)
    ui.d.jsonrpc.pressKeyCode.assert_any_call(40, META_CTRL_LEFT)


@pytest.mark.unit
def test_logcat_crash_detection_and_save(tmp_path: Path) -> None:
    lc = Logcat()
    lc._buf = [
        "04-29 12:00:00.000  100  100 I ActivityManager: Killing 999:sandboxed\n",
        "04-29 12:00:01.000  100  100 E AndroidRuntime: FATAL EXCEPTION: main\n",
        "04-29 12:00:01.001  100  100 E AndroidRuntime: NullPointerException\n",
    ]
    assert lc.has_crash()
    assert "FATAL EXCEPTION" in lc.crash_excerpt(context=1)

    full = tmp_path / "logcat.txt"
    triage = tmp_path / "triage.txt"
    lc.save(full, triage)
    assert "NullPointerException" in full.read_text(encoding="utf-8")
    assert triage.read_text(encoding="utf-8").strip().endswith("FATAL EXCEPTION: main")


@pytest.mark.unit
def test_cromite_quotes_shell_arguments() -> None:
    adb = MagicMock()
    adb.shell.return_value = AdbResult(0, "", "")
    app = Cromite(adb, pkg="io.github.sabrehagen.cromite")

    app.launch_url("http://localhost:8080/page?a=1&b='2'")
    cmd = adb.shell.call_args[0][0]
    assert "am start -a android.intent.action.VIEW" in cmd
    assert "'http://localhost:8080/page?a=1&b='\"'\"'2'\"'\"''" in cmd

    adb.shell.reset_mock()
    app.write_cmdline("--enable-features=EnableExtensionsAndroid", "--no-first-run")
    first_cmd = adb.shell.call_args_list[0][0][0]
    assert CHROME_CMDLINE_PATH in first_cmd
    assert "chrome --enable-features=EnableExtensionsAndroid --no-first-run" in first_cmd


@pytest.mark.unit
def test_vimium_log_parsers() -> None:
    sample = (
        'I chromium: "EXTPROBE_TAB onCreated id=42 groupId=-1 url=about:blank"\n'
        'I chromium: "EXTPROBE_TAB onUpdated/group id=42 groupId=7 url=http://localhost/page-a.html"\n'
        'I chromium: "VIMIUM_HINT_TARGET chars=r id=link-to-a tag=A text="LINK" href=page-a.html"\n'
    )
    events = tab_events(sample)
    assert len(events) == 2
    assert events[0] == {"label": "onCreated", "id": 42, "gid": -1, "url": "about:blank"}
    assert events[1]["gid"] == 7

    lc = Logcat()
    lc._buf = [sample]
    assert find_link_hint(lc, since_index=0, link_id="link-to-a", timeout=0.1) == "r"
    assert find_link_hint(lc, since_index=0, link_id="missing", timeout=0.05) == ""
