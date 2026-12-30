"""Thin wrapper around the `adb` CLI.

Tests should prefer the higher-level Cromite / UI helpers; this exists so
those helpers don't grow inline subprocess.run() calls everywhere.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import time
from dataclasses import dataclass
from typing import Optional


class AdbError(RuntimeError):
    """Raised when an adb command exits non-zero in a context that cares."""


@dataclass
class AdbResult:
    rc: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.rc == 0

    def out(self) -> str:
        return self.stdout.strip()


class Adb:
    def __init__(self, serial: Optional[str] = None, timeout: float = 60.0):
        self.serial = serial or os.environ.get("ANDROID_SERIAL")
        self.timeout = timeout

    def _argv(self, *args: str) -> list[str]:
        argv = ["adb"]
        if self.serial:
            argv += ["-s", self.serial]
        argv += list(args)
        return argv

    def run(
        self, *args: str, check: bool = False, timeout: Optional[float] = None
    ) -> AdbResult:
        argv = self._argv(*args)
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout or self.timeout,
        )
        result = AdbResult(proc.returncode, proc.stdout, proc.stderr)
        if check and not result.ok:
            raise AdbError(
                f"adb {' '.join(shlex.quote(a) for a in args)} -> rc={result.rc}\n"
                f"stdout: {result.stdout}\nstderr: {result.stderr}"
            )
        return result

    def shell(
        self, command: str, check: bool = False, timeout: Optional[float] = None
    ) -> AdbResult:
        return self.run("shell", command, check=check, timeout=timeout)

    def push(self, local: str, remote: str, check: bool = True) -> AdbResult:
        return self.run("push", local, remote, check=check)

    def pull(self, remote: str, local: str, check: bool = False) -> AdbResult:
        return self.run("pull", remote, local, check=check)

    def install(self, apk: str, replace: bool = True, check: bool = True) -> AdbResult:
        args = ["install"]
        if replace:
            args.append("-r")
        args.append(apk)
        return self.run(*args, check=check, timeout=300.0)

    def get_prop(self, name: str) -> str:
        return self.shell(f"getprop {shlex.quote(name)}", check=True).out()

    def boot_completed(self) -> bool:
        return self.get_prop("sys.boot_completed") == "1"

    def device_state(self) -> str:
        return self.run("get-state").out() or "missing"

    def wait_for_boot(self, timeout: float = 600.0) -> None:
        """Block until sys.boot_completed=1 or `timeout` seconds elapse."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if self.boot_completed():
                    return
            except (AdbError, subprocess.TimeoutExpired):
                pass
            time.sleep(2.0)
        raise AdbError(f"boot did not complete within {timeout}s")
