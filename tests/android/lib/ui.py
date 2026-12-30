"""UI driving via uiautomator2.

uiautomator2 is isolated here so adb-only and host unit tests do not require it.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

import uiautomator2 as u2  # type: ignore[import-untyped]


class UI:
    """Wraps a uiautomator2 device with retry and dump helpers."""

    def __init__(self, device: u2.Device):
        self.d = device

    @classmethod
    def connect(cls, serial: Optional[str] = None) -> "UI":
        device = u2.connect(serial) if serial else u2.connect()
        return cls(device)

    def screenshot(self, path: str) -> None:
        self.d.screenshot(path)

    def dump_hierarchy(self, path: str) -> None:
        Path(path).write_text(self.d.dump_hierarchy(), encoding="utf-8")

    def wait_for_text(self, text: str, timeout: float = 10.0) -> bool:
        return self.d(text=text).wait(timeout=timeout)

    def click_text(self, text: str, timeout: float = 10.0) -> None:
        if not self.d(text=text).wait(timeout=timeout):
            raise TimeoutError(f"text not found: {text!r}")
        self.d(text=text).click()

    def click_textcontains(self, text: str, timeout: float = 10.0) -> None:
        if not self.d(textContains=text).wait(timeout=timeout):
            raise TimeoutError(f"textContains not found: {text!r}")
        self.d(textContains=text).click()

    def click_desc(self, desc: str, timeout: float = 10.0) -> None:
        if not self.d(description=desc).wait(timeout=timeout):
            raise TimeoutError(f"description not found: {desc!r}")
        self.d(description=desc).click()

    def click_resource_id(self, rid: str, timeout: float = 10.0) -> None:
        if not self.d(resourceId=rid).wait(timeout=timeout):
            raise TimeoutError(f"resource-id not found: {rid!r}")
        self.d(resourceId=rid).click()

    def click_class_with_text(
        self, class_name: str, text: str, timeout: float = 10.0
    ) -> None:
        sel = self.d(className=class_name, text=text)
        if not sel.wait(timeout=timeout):
            raise TimeoutError(f"{class_name} with text {text!r} not found")
        sel.click()

    def long_click_text(
        self, text: str, timeout: float = 10.0, duration: float = 0.8
    ) -> None:
        if not self.d(text=text).wait(timeout=timeout):
            raise TimeoutError(f"text not found for long-click: {text!r}")
        self.d(text=text).long_click(duration=duration)

    def press_back(self) -> None:
        self.d.press("back")

    def press_home(self) -> None:
        self.d.press("home")

    def navigate_via_url_bar(self, url: str, timeout: float = 5.0) -> None:
        """Type a URL into Cromite's address bar and submit."""
        candidates = [
            ("text", "Search Google or type URL"),
            ("text", "Search or type URL"),
            ("desc", "Search or type web address"),
            ("textContains", "Search"),
        ]
        last_err: Exception | None = None
        for kind, value in candidates:
            try:
                if kind == "text":
                    self.click_text(value, timeout=timeout)
                elif kind == "desc":
                    self.click_desc(value, timeout=timeout)
                elif kind == "textContains":
                    self.click_textcontains(value, timeout=timeout)
                else:
                    raise ValueError(f"unknown locator kind: {kind!r}")
                break
            except TimeoutError as exc:
                last_err = exc
        else:
            raise last_err or TimeoutError("URL bar not found")

        time.sleep(0.4)
        self.d.send_keys(url, clear=True)
        time.sleep(0.3)
        self.d.press("enter")

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)
