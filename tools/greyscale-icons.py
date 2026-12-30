#!/usr/bin/env python3
"""Convert Cromite launcher icon PNGs to high-contrast greyscale in place.

Applies a gamma=1.8 tone curve to luminance while preserving RGBA alpha so the
custom fork's launcher icon is visually distinct from stock Cromite.
"""

from __future__ import annotations

import glob
import sys
from pathlib import Path

from PIL import Image

ICON_GLOBS = (
    "chrome/android/java/res_chromium/mipmap-*/app_icon*.png",
    "chrome/android/java/res_chromium_base/mipmap-*/app_icon*.png",
    "chrome/android/java/res_chromium/drawable*/app_icon*.png",
    "chrome/android/java/res_chromium/mipmap-*/launcher_icon*.png",
    "chrome/android/java/res_chromium_base/mipmap-*/launcher_icon*.png",
    "chrome/android/java/res_chromium/mipmap-*/layered_app_icon*.png",
    "chrome/android/java/res_chromium_base/mipmap-*/layered_app_icon*.png",
    "chrome/android/java/res_chromium/drawable*/fre_product_logo*.png",
    "chrome/android/java/res_chromium_base/drawable*/fre_product_logo*.png",
)

GAMMA = 1.8


def greyscale_png(path: Path, gamma: float = GAMMA) -> None:
    lut = [int((i / 255.0) ** gamma * 255) for i in range(256)]
    with Image.open(path) as src:
        im = src.convert("RGBA")
        r, g, b, a = im.split()
        gray = Image.merge("RGB", (r, g, b)).convert("L").point(lut).convert("RGB")
        Image.merge("RGBA", (*gray.split(), a)).save(path, format="PNG")


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path.cwd()
    icons = sorted({
        Path(p)
        for pattern in ICON_GLOBS
        for p in glob.glob(str(root / pattern))
    })
    print(f"Found {len(icons)} icon file(s) under {root}")
    for icon in icons:
        greyscale_png(icon)
        print(f"  greyscaled: {icon.relative_to(root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
