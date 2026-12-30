"""Cromite launch and navigation smoke tests."""

from __future__ import annotations

import time

from lib.cromite import Cromite
from lib.logcat import Logcat


def test_cromite_launches(cromite: Cromite, logcat: Logcat) -> None:
    pid = cromite.launch().pid
    assert pid is not None, "Cromite did not appear in pidof after launch"

    time.sleep(5.0)
    assert cromite.is_running(), (
        "Cromite died within 5s of launch.\n"
        "Crash excerpt:\n" + (logcat.crash_excerpt() or "(none)")
    )
    assert not logcat.has_crash(), (
        "Crash signature in logcat during launch:\n" + logcat.crash_excerpt()
    )


def test_cromite_navigates_to_about_blank(cromite: Cromite, logcat: Logcat) -> None:
    cromite.launch()
    cromite.wait_alive()
    cromite.launch_url("about:blank")
    time.sleep(3.0)

    assert cromite.is_running(), (
        "Cromite died after navigating to about:blank.\n" + logcat.crash_excerpt()
    )
