"""Cromite first-run dismissal helper.

Cromite ships a multi-step first-run experience (Welcome consent +
search-engine picker) that is NOT suppressed by Chromium's
--no-first-run flag. Until it's dismissed, the renderer never fully
initialises and extensions don't load.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .ui import UI


def dismiss_first_run(ui: "UI", max_steps: int = 8) -> list[str]:
    """Walk through Cromite's first-run screens by signature label.

    Returns a list of ``screen:action`` labels taken, in order.
    """
    actions: list[str] = []
    for _ in range(max_steps):
        if ui.wait_for_text("Welcome to Cromite", timeout=1.0):
            try:
                ui.click_text("Continue", timeout=2.0)
                actions.append("welcome:Continue")
                time.sleep(1.5)
                continue
            except TimeoutError:
                break

        if ui.wait_for_text("Choose your search engine", timeout=1.0):
            try:
                ui.click_text("Google", timeout=2.0)
                time.sleep(0.5)
                ui.click_text("Set as default", timeout=2.0)
                actions.append("search-engine:Google+SetDefault")
                time.sleep(1.5)
                continue
            except TimeoutError:
                break

        if ui.wait_for_text("Use without an account", timeout=1.0):
            try:
                ui.click_text("Use without an account", timeout=2.0)
                actions.append("sync:Use without an account")
                time.sleep(1.5)
                continue
            except TimeoutError:
                pass
            try:
                ui.click_text("No thanks", timeout=1.0)
                actions.append("sync:No thanks")
                time.sleep(1.5)
                continue
            except TimeoutError:
                break

        break
    return actions
