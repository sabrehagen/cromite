"""Hardware key helpers using Android's UiAutomation path.

Dispatches via `UiDevice.pressKeyCode(int keyCode, int metaState)` (exposed by
uiautomator-server over JSON-RPC), which calls `UiAutomation.injectInputEvent`
and delivers real `isTrusted=true` keyboard events with modifier state intact.
"""

from __future__ import annotations

from typing import Union

# android.view.KeyEvent keycode constants.
KEYCODE: dict[str, int] = {
    "a": 29, "b": 30, "c": 31, "d": 32, "e": 33, "f": 34, "g": 35,
    "h": 36, "i": 37, "j": 38, "k": 39, "l": 40, "m": 41, "n": 42,
    "o": 43, "p": 44, "q": 45, "r": 46, "s": 47, "t": 48, "u": 49,
    "v": 50, "w": 51, "x": 52, "y": 53, "z": 54,
    "0": 7, "1": 8, "2": 9, "3": 10, "4": 11, "5": 12, "6": 13,
    "7": 14, "8": 15, "9": 16,
    "shift_left": 59, "ctrl_left": 113, "alt_left": 57, "meta_left": 117,
    "enter": 66, "tab": 61, "space": 62, "escape": 111,
}

META_SHIFT_ON = 1
META_SHIFT_LEFT_ON = 64
META_CTRL_ON = 4096
META_CTRL_LEFT_ON = 8192
META_ALT_ON = 2
META_ALT_LEFT_ON = 16
META_META_LEFT_ON = 131072

# Set both side-specific and generic bits so Chromium checks for either match.
META_SHIFT_LEFT = META_SHIFT_LEFT_ON | META_SHIFT_ON
META_CTRL_LEFT = META_CTRL_LEFT_ON | META_CTRL_ON
META_ALT_LEFT = META_ALT_LEFT_ON | META_ALT_ON


def resolve_keycode(key: Union[str, int]) -> int:
    """Resolve a named key ('h', 'enter') or numeric Android keycode."""
    if isinstance(key, int) and not isinstance(key, bool):
        return key
    if isinstance(key, str):
        kc = KEYCODE.get(key.lower())
        if kc is not None:
            return kc
    raise ValueError(f"unknown key: {key!r}")


class Keys:
    """Dispatches hardware keys via uiautomator2's pressKeyCode RPC."""

    def __init__(self, ui):
        self.ui = ui

    def send(self, key: Union[str, int], meta_state: int = 0) -> None:
        """Press + release a single key (with optional modifier mask)."""
        kc = resolve_keycode(key)
        ok = self.ui.d.jsonrpc.pressKeyCode(kc, meta_state)
        if not ok:
            raise RuntimeError(
                f"pressKeyCode({kc}, {meta_state}) returned False — "
                "UiAutomation.injectInputEvent failed."
            )

    def send_shift(self, key: Union[str, int]) -> None:
        """Send Shift+<key> as a single keyevent with Shift held."""
        self.send(key, meta_state=META_SHIFT_LEFT)

    def send_ctrl(self, key: Union[str, int]) -> None:
        """Send Ctrl+<key> as a single keyevent with Ctrl held."""
        self.send(key, meta_state=META_CTRL_LEFT)
