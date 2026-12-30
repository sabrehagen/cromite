"""Vimium C test fixtures.

Loads a test-instrumented Vimium C build + extension-id-probe via
`--load-extension`, derives Vimium's runtime extension ID deterministically
from its install path, and injects the user's standard keyMappings and
linkHintCharacters via Vimium's `settings.set_` Save path in `worker.js`
(bypassing Cromite's ERR_BLOCKED_BY_CLIENT restriction on navigating to
`chrome-extension://` pages for cmdline-loaded extensions).
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Iterator

import pytest

from lib.adb import Adb
from lib.cromite import Cromite
from lib.first_run import dismiss_first_run
from lib.logcat import Logcat
from lib.vimium import VimiumController, discover_vimium_id

# tests/android/tests/extensions/vimium/conftest.py -> parents[3] = tests/android
SUITE_ROOT = Path(__file__).resolve().parents[3]
PROBE_LOCAL = SUITE_ROOT / "fixtures" / "test-extensions" / "extension-id-probe"


def _vimium_dist() -> Path:
    """Return path to the test-instrumented Vimium C dist, or skip if absent."""
    scripts_dir = str(SUITE_ROOT / "scripts")
    sys.path.insert(0, scripts_dir)
    try:
        import build_test_vimium  # noqa: E402
    finally:
        sys.path.pop(0)
    try:
        return build_test_vimium.build()
    except FileNotFoundError as exc:
        pytest.skip(str(exc))


USER_KEY_MAPPINGS = """\
unmap -
unmap >>
unmap <<
unmap m
unmap i
map t createTabInGroup
map n createTab
map q removeTab
map Q restoreTab
map h goBack
map l goForward
map d scrollPageDown
map D scrollPageUp
map u scrollPageUp
map U scrollPageDown
map j scrollFullPageDown
map k scrollFullPageUp
map w scrollToTop
map e scrollToBottom
map <a-c-h> previousTab
map H previousTab
map L nextTab
map <a-c-l> nextTab
map - visitPreviousTab
map J scrollDown
map K scrollUp
map <a-s-h> moveTabLeft
map <a-s-l> moveTabRight
map W moveTabToNewWindow
map <a-s-w> moveTabToNextWindow
map ] goNext
map [ goPrevious
"""

USER_LINK_HINT_CHARS = "rewqfdsavcx"


def _build_vimium_with_injected_config(
    src_dir: Path,
    key_mappings: str,
    link_hint_chars: str,
) -> Path:
    """Copy Vimium C dist to a temp dir and prepend settings.set_ injection to
    background/worker.js. Caller is responsible for deleting returned_path.parent.
    """
    tmp = Path(tempfile.mkdtemp(prefix="vimium-test-"))
    dest = tmp / "dist"
    shutil.copytree(src_dir, dest)

    worker = dest / "background" / "worker.js"
    if not worker.exists():
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(f"vimium worker.js not found at {worker}")

    original = worker.read_text(encoding="utf-8")
    # Call settings.set_ (exposed on globalThis by build_test_vimium.py) rather
    # than raw chrome.storage.local.set: Vimium C has no storage.onChanged
    # listener, whereas settings.set_ updates settingsCache_, persists to
    # storage, and broadcasts the rebuilt keyFSM to all content scripts.
    prefix = (
        "// Test harness config injection (tests/android/tests/extensions/vimium/conftest.py)\n"
        "console.log('VIMIUM_INJECTION_ENTERED');\n"
        "(async () => {\n"
        "  try {\n"
        f"    const __INJECT_KEY_MAPPINGS = {json.dumps(key_mappings)};\n"
        f"    const __INJECT_HINT_CHARS = {json.dumps(link_hint_chars)};\n"
        "    let waits = 0;\n"
        "    while (!globalThis.__vc_test_ready && waits++ < 200) {\n"
        "      await new Promise(r => setTimeout(r, 50));\n"
        "    }\n"
        "    if (!globalThis.__vc_test_ready) {\n"
        "      console.log('VIMIUM_INJECTION_ERR=__vc_test_ready never appeared');\n"
        "      return;\n"
        "    }\n"
        "    await globalThis.__vc_test_ready;\n"
        "    // Disable cloud sync first so empty sync storage doesn't clobber keyMappings.\n"
        "    globalThis.__vc_test_set('vimSync', false);\n"
        "    globalThis.__vc_test_set('keyMappings', __INJECT_KEY_MAPPINGS);\n"
        "    globalThis.__vc_test_set('linkHintCharacters', __INJECT_HINT_CHARS);\n"
        "    console.log('VIMIUM_CONFIG_INJECTED');\n"
        "    setTimeout(() => {\n"
        "      chrome.storage.local.get(['keyMappings', 'linkHintCharacters'])\n"
        "        .then((v) => {\n"
        "          console.log('VIMIUM_CONFIG_VERIFIED keyMappings_len=' +\n"
        "            ((v && v.keyMappings) || '').length +\n"
        "            ' linkHintCharacters=' + ((v && v.linkHintCharacters) || ''));\n"
        "        });\n"
        "    }, 2000);\n"
        "  } catch (e) {\n"
        "    console.log('VIMIUM_INJECTION_ERR=' + ((e && e.message) || e));\n"
        "  }\n"
        "})();\n"
        "\n"
    )
    worker.write_text(prefix + original, encoding="utf-8")
    return dest


@pytest.fixture
def vimium(
    adb: Adb,
    cromite: Cromite,
    logcat: Logcat,
    ui,
) -> Iterator[VimiumController]:
    """Fresh Cromite session with Vimium C loaded and configured."""
    vimium_local = _vimium_dist()
    assert vimium_local.is_dir(), f"vimium dist missing at {vimium_local}"
    assert PROBE_LOCAL.is_dir(), f"extension-id-probe missing at {PROBE_LOCAL}"

    patched_vimium = _build_vimium_with_injected_config(
        vimium_local, USER_KEY_MAPPINGS, USER_LINK_HINT_CHARS
    )
    try:
        vimium_path = cromite.stage_extension(patched_vimium, "vimium-dist")
        probe_path = cromite.stage_extension(PROBE_LOCAL, "extension-id-probe")
    finally:
        shutil.rmtree(patched_vimium.parent, ignore_errors=True)

    cromite.write_cmdline(
        "--enable-features=EnableExtensionsAndroid,LogJsConsoleMessages",
        f"--load-extension={vimium_path},{probe_path}",
        "--no-first-run",
    )
    cromite.launch()
    cromite.wait_alive()
    dismiss_first_run(ui)

    ext_id = discover_vimium_id(logcat, expected_path=vimium_path)
    if not ext_id:
        pytest.fail(
            f"Could not derive Vimium C extension ID from path {vimium_path!r}."
        )

    controller = VimiumController(adb, ui, ext_id)

    deadline = time.monotonic() + 12.0
    while time.monotonic() < deadline:
        if "VIMIUM_CONFIG_INJECTED" in logcat.text():
            break
        time.sleep(0.5)
    else:
        text = logcat.text()
        markers = [
            m
            for m in (
                "VIMIUM_INJECTION_ENTERED",
                "VIMIUM_INJECTION_ERR",
                "VIMIUM_CONFIG_INJECTED",
            )
            if m in text
        ]
        pytest.fail(
            "Vimium worker.js never logged VIMIUM_CONFIG_INJECTED.\n"
            f"Markers seen: {markers or '(none)'}."
        )

    yield controller
