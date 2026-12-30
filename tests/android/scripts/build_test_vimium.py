#!/usr/bin/env python3
"""Build a test-instrumented copy of Vimium C from vimium-c-src.

Adds two test-only instrumentation hooks without modifying vimium-c-src/dist:
  1. Exposes `settings.set_` and `settings.ready_` on `globalThis` so the
     pytest fixture can apply user config through Vimium's normal Save path
     (service workers disallow dynamic import()).
  2. Logs assigned link-hint targets (`VIMIUM_HINTS_ASSIGNED` and
     `VIMIUM_HINT_TARGET`) in `content/hint_filters.ts` so hint tests do
     not have to guess hint labels across page layouts.

Hardware keys sent via `UiDevice.pressKeyCode` arrive with `isTrusted=true`,
so no keydown trust-gate bypass is needed.

Location of `vimium-c-src`:
  - `VIMIUM_C_SRC` environment variable if set
  - `<repo_root>/vimium-c-src`
  - `<repo_root>/../vimium-c-src`

Build output is cached at `<repo_root>/.ci-cache/vimium-test-build/` and
rebuilt only when source files or this script are newer than the cached dist.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

# scripts/ -> tests/android/ -> tests/ -> repo root
REPO_ROOT = Path(__file__).resolve().parents[3]
BUILD_DIR = REPO_ROOT / ".ci-cache" / "vimium-test-build"

PATCHES: dict[str, list[tuple[str, str]]] = {
    # Expose Vimium's settings.set_ + ready_ on globalThis via bracket-string
    # access so terser does not mangle the property names.
    "background/settings.ts": [
        (
            "omniPayload_ as Writable<typeof omniPayload_>).b = OnOther_\n"
            "  }\n"
            "})()",
            "omniPayload_ as Writable<typeof omniPayload_>).b = OnOther_\n"
            "  }\n"
            "})();\n"
            ';(globalThis as any)["__vc_test_set"] = set_;\n'
            ';(globalThis as any)["__vc_test_ready"] = ready_;\n',
        ),
    ],
    # Log assigned hint chars so test_open_link_in_group can dispatch exact
    # hardware keys for the target link.
    "content/hint_filters.ts": [
        (
            "export const renderMarkers = (hintItemArray: readonly HintItem[]): void => {",
            "export const renderMarkers = (hintItemArray: readonly HintItem[]): void => {\n"
            "  try {\n"
            "    console.log('VIMIUM_HINTS_ASSIGNED chars=' + "
            "hintItemArray.map((h: HintItem) => h.a).join(','));\n"
            "    for (const h of hintItemArray) {\n"
            "      const el: any = h.d;\n"
            "      const id = (el && el.id) || '';\n"
            "      const tag = (el && el.tagName) || '';\n"
            "      const tx = ((el && (el.textContent || el.innerText)) || '').trim().slice(0, 40);\n"
            "      const hr = (el && el.href) || '';\n"
            "      console.log('VIMIUM_HINT_TARGET chars=' + h.a + ' id=' + id +\n"
            "        ' tag=' + tag + ' text=\"' + tx + '\" href=' + hr);\n"
            "    }\n"
            "  } catch (_) {}",
        ),
    ],
}


def resolve_vimium_src() -> Optional[Path]:
    """Locate vimium-c-src via VIMIUM_C_SRC env var or standard locations."""
    env_path = os.environ.get("VIMIUM_C_SRC")
    candidates = [
        Path(env_path) if env_path else None,
        REPO_ROOT / "vimium-c-src",
        REPO_ROOT.parent / "vimium-c-src",
    ]
    for cand in candidates:
        if cand is not None and (cand / "package.json").is_file():
            return cand.resolve()
    return None


def _copy_src_to_build(vc_src: Path) -> None:
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True)
    for item in vc_src.iterdir():
        dest = BUILD_DIR / item.name
        if item.name == "node_modules":
            dest.symlink_to(item.resolve(), target_is_directory=True)
        elif item.name == "dist":
            continue
        elif item.is_dir():
            shutil.copytree(item, dest, symlinks=True)
        else:
            shutil.copy2(item, dest)


def _apply_patches() -> None:
    for relpath, replacements in PATCHES.items():
        target = BUILD_DIR / relpath
        if not target.exists():
            raise RuntimeError(f"build_test_vimium: source not found at {target}")
        text = target.read_text(encoding="utf-8")
        for old, new in replacements:
            if old not in text:
                raise RuntimeError(
                    f"build_test_vimium: sentinel not found in {target}\n"
                    f"  expected: {old!r}\n"
                    "vimium-c-src may have changed; refresh PATCHES."
                )
            text = text.replace(old, new, 1)
        target.write_text(text, encoding="utf-8")


def _run_gulp_dist(vc_src: Path) -> None:
    gulp = BUILD_DIR / "node_modules" / ".bin" / "gulp"
    if not gulp.exists():
        raise RuntimeError(
            f"build_test_vimium: gulp not found at {gulp}. "
            f"Run `npm install` in {vc_src} first."
        )
    proc = subprocess.run(
        [str(gulp), "dist"], cwd=BUILD_DIR, capture_output=True, text=True
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"build_test_vimium: gulp dist failed (rc={proc.returncode})\n"
            f"--- stdout ---\n{proc.stdout[-2000:]}\n"
            f"--- stderr ---\n{proc.stderr[-2000:]}"
        )


def build(vc_src: Optional[Path] = None) -> Path:
    """Build (or reuse cached) test-instrumented Vimium C dist directory."""
    src = vc_src or resolve_vimium_src()
    if src is None:
        raise FileNotFoundError(
            "vimium-c-src not found. Set VIMIUM_C_SRC=/path/to/vimium-c-src "
            "or place vimium-c-src alongside the repository."
        )

    dist = BUILD_DIR / "dist"
    manifest = dist / "manifest.json"
    if manifest.exists():
        manifest_mtime = manifest.stat().st_mtime
        newest_src = Path(__file__).stat().st_mtime
        for sub in ("background", "content", "front", "lib", "pages"):
            d = src / sub
            if not d.exists():
                continue
            for p in d.rglob("*"):
                if p.is_file():
                    newest_src = max(newest_src, p.stat().st_mtime)
        if manifest_mtime > newest_src:
            return dist.resolve()

    _copy_src_to_build(src)
    _apply_patches()
    _run_gulp_dist(src)
    return dist.resolve()


if __name__ == "__main__":
    print(build())
