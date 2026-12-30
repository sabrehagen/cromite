"""Per-test logcat capture and crash triage."""

from __future__ import annotations

import re
import subprocess
import threading
from pathlib import Path
from typing import Optional

CRASH_PATTERNS = [
    r"FATAL EXCEPTION",
    r"Fatal signal \d+",
    r"tombstoned: Tombstone written",
    r"chromium: \[FATAL",
    r"\*\*\* \*\*\* \*\*\*",  # tombstone separator
    r"backtrace:",  # Android crash stack
    r"signal \d+ \(SIG[A-Z]+\)",
    # Deliberately NOT matching 'ActivityManager: Killing N:' or 'Process .*
    # died', which fire during normal sandboxed_process recycling / teardown.
]
_CRASH_RE = re.compile("|".join(CRASH_PATTERNS))


class Logcat:
    """Background logcat reader. Call start() then stop()/save() at the end."""

    def __init__(self, serial: Optional[str] = None):
        self.serial = serial
        self.proc: Optional[subprocess.Popen[str]] = None
        self._buf: list[str] = []
        self._reader: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def _argv(self, *args: str) -> list[str]:
        argv = ["adb"]
        if self.serial:
            argv += ["-s", self.serial]
        argv += list(args)
        return argv

    def clear(self) -> None:
        subprocess.run(self._argv("logcat", "-c"), check=False, timeout=15)

    def _drain(self) -> None:
        assert self.proc and self.proc.stdout
        for line in iter(self.proc.stdout.readline, ""):
            with self._lock:
                self._buf.append(line)

    def start(self) -> None:
        self.clear()
        self.proc = subprocess.Popen(
            self._argv("logcat", "-v", "threadtime"),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            bufsize=1,
        )
        self._reader = threading.Thread(target=self._drain, daemon=True)
        self._reader.start()

    def stop(self) -> None:
        if self.proc is not None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.proc = None
        if self._reader is not None:
            self._reader.join(timeout=2)
            self._reader = None

        # Belt-and-braces ring buffer dump in case streaming missed lines.
        try:
            r = subprocess.run(
                self._argv("logcat", "-d", "-v", "threadtime"),
                capture_output=True,
                text=True,
                errors="replace",
                timeout=30,
            )
            if r.stdout:
                with self._lock:
                    self._buf.append("\n--- ring buffer dump (logcat -d) ---\n")
                    self._buf.append(r.stdout)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass

    def text(self) -> str:
        with self._lock:
            return "".join(self._buf)

    def save(self, full_path: Path, triage_path: Optional[Path] = None) -> None:
        content = self.text()
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding="utf-8", errors="replace")

        if triage_path is not None:
            triage_path.parent.mkdir(parents=True, exist_ok=True)
            crash_lines = [ln for ln in content.splitlines() if _CRASH_RE.search(ln)]
            triage_path.write_text(
                "\n".join(crash_lines) if crash_lines else "(no crash signatures found)",
                encoding="utf-8",
            )

    def has_crash(self) -> bool:
        return bool(_CRASH_RE.search(self.text()))

    def crash_excerpt(self, context: int = 5) -> str:
        lines = self.text().splitlines()
        out: list[str] = []
        for idx, ln in enumerate(lines):
            if _CRASH_RE.search(ln):
                lo = max(0, idx - context)
                hi = min(len(lines), idx + context + 1)
                out.extend(lines[lo:hi])
                out.append("---")
        return "\n".join(out) if out else ""
