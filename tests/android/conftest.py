"""Shared pytest fixtures for the Cromite Android suite.

Output layout (per test):
  $TEST_LOGDIR/<nodeid_safe>/
    logcat.txt
    triage.txt
    failure.png            (only on failure)
    hierarchy.xml          (only on failure)
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Iterator, Optional

import pytest

# Make `lib` importable whether pytest runs from tests/android or repo root.
_SUITE_ROOT = str(Path(__file__).parent)
if _SUITE_ROOT not in sys.path:
    sys.path.insert(0, _SUITE_ROOT)

from lib.adb import Adb  # noqa: E402
from lib.cromite import Cromite  # noqa: E402
from lib.local_http import start_local_pages  # noqa: E402
from lib.logcat import Logcat  # noqa: E402


def _safe_nodeid(nodeid: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", nodeid).strip("_")


@pytest.fixture(scope="session")
def logdir() -> Path:
    """Where to write per-test artifacts. Defaults to ./_test-logs."""
    base = Path(os.environ.get("TEST_LOGDIR", Path.cwd() / "_test-logs")).resolve()
    base.mkdir(parents=True, exist_ok=True)
    return base


@pytest.fixture(scope="session")
def serial() -> Optional[str]:
    return os.environ.get("ANDROID_SERIAL")


@pytest.fixture(scope="session")
def adb(serial: Optional[str]) -> Adb:
    return Adb(serial=serial)


@pytest.fixture
def test_logdir(request: pytest.FixtureRequest, logdir: Path) -> Path:
    d = logdir / _safe_nodeid(request.node.nodeid)
    d.mkdir(parents=True, exist_ok=True)
    return d


@pytest.fixture
def logcat(serial: Optional[str], test_logdir: Path) -> Iterator[Logcat]:
    """Stream logcat for the duration of a single test."""
    lc = Logcat(serial=serial)
    lc.start()
    try:
        yield lc
    finally:
        lc.stop()
        lc.save(test_logdir / "logcat.txt", test_logdir / "triage.txt")


@pytest.fixture(scope="session")
def page_dir() -> Path:
    """Where the static test pages live."""
    return Path(__file__).parent / "fixtures" / "pages"


@pytest.fixture
def local_pages(adb: Adb, page_dir: Path) -> Iterator[str]:
    """Serve static pages over HTTP and expose via `adb reverse`."""
    base_url, teardown = start_local_pages(adb, page_dir)
    try:
        yield base_url
    finally:
        teardown()


@pytest.fixture
def cromite(adb: Adb, logcat: Logcat) -> Iterator[Cromite]:
    """A clean Cromite instance for each test."""
    app = Cromite(adb)
    app.reset()
    app.clear_cmdline()
    yield app
    app.force_stop()
    app.clear_cmdline()


@pytest.fixture
def ui(serial: Optional[str]):
    """Lazy uiautomator2 fixture so adb-only and unit tests don't need it."""
    from lib.ui import UI

    return UI.connect(serial=serial)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]):
    """On failure, dump a screenshot + UI hierarchy alongside logcat."""
    outcome = yield
    rep: pytest.TestReport = outcome.get_result()
    if rep.when != "call" or not rep.failed:
        return

    if item.get_closest_marker("unit") is not None:
        return

    serial = os.environ.get("ANDROID_SERIAL")
    test_dir = item.funcargs.get("test_logdir")
    if test_dir is None:
        return

    try:
        import uiautomator2 as u2  # noqa: WPS433

        d = u2.connect(serial) if serial else u2.connect()
        d.screenshot(str(test_dir / "failure.png"))
        (test_dir / "hierarchy.xml").write_text(d.dump_hierarchy(), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        (test_dir / "screenshot-error.txt").write_text(repr(exc), encoding="utf-8")
