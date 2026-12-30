"""Cromite app controller and extension staging helpers.

Encapsulates everything we want to do to a running Cromite process:
launch with command-line flags, force-stop, clear data, navigate to a
URL, check liveness, and stage unpacked extensions into app data.
"""

from __future__ import annotations

import os
import shlex
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .adb import Adb, AdbError

# CommandLineInitUtil hardcodes this filename — independent of package id.
CHROME_CMDLINE_PATH = "/data/local/tmp/chrome-command-line"

DEFAULT_PKG = "io.github.sabrehagen.cromite"
DEFAULT_LAUNCH_ACTIVITY = "com.google.android.apps.chrome.Main"


@dataclass
class LaunchResult:
    """What we observed after launching Cromite."""

    pid: Optional[int]
    crashed_immediately: bool


class Cromite:
    def __init__(self, adb: Adb, pkg: Optional[str] = None):
        self.adb = adb
        self.pkg = pkg or os.environ.get("CROMITE_PKG", DEFAULT_PKG)

    def force_stop(self) -> None:
        self.adb.shell(f"am force-stop {shlex.quote(self.pkg)}")

    def clear_data(self) -> None:
        self.adb.shell(f"pm clear {shlex.quote(self.pkg)}")

    def reset(self) -> None:
        """Force-stop + clear data. Use between tests for a clean slate."""
        self.force_stop()
        self.clear_data()

    def write_cmdline(self, *flags: str) -> None:
        """Write /data/local/tmp/chrome-command-line and SELinux-relabel.

        First token is argv[0] (program name, ignored by Chromium).
        """
        payload = " ".join(["chrome", *flags])
        self.adb.shell(
            f"printf '%s\\n' {shlex.quote(payload)} > {CHROME_CMDLINE_PATH}",
            check=True,
        )
        self.adb.shell(f"chmod 644 {CHROME_CMDLINE_PATH}", check=True)
        # SELinux: app processes can't read shell_data_file by default.
        self.adb.shell(f"chcon u:object_r:app_data_file:s0 {CHROME_CMDLINE_PATH}")
        self.adb.shell("setprop debug.chrome.command-line 1")

    def clear_cmdline(self) -> None:
        self.adb.shell(f"rm -f {CHROME_CMDLINE_PATH}")

    def launch(self) -> LaunchResult:
        """Launch via monkey (most reliable across API levels)."""
        self.adb.shell(
            f"monkey -p {shlex.quote(self.pkg)} -c android.intent.category.LAUNCHER 1"
        )
        time.sleep(2.0)
        pid = self.pid()
        return LaunchResult(pid=pid, crashed_immediately=(pid is None))

    def launch_url(self, url: str) -> None:
        """Open a URL in Cromite via VIEW intent."""
        component = f"{self.pkg}/{DEFAULT_LAUNCH_ACTIVITY}"
        self.adb.shell(
            "am start -a android.intent.action.VIEW "
            f"-n {shlex.quote(component)} -d {shlex.quote(url)}"
        )

    def pid(self) -> Optional[int]:
        """Return the main process pid (lowest pid among matching processes)."""
        out = self.adb.shell(f"pidof {shlex.quote(self.pkg)}").out()
        if not out:
            return None
        try:
            return min(int(p) for p in out.split())
        except ValueError:
            return None

    def is_running(self) -> bool:
        return self.pid() is not None

    def wait_alive(self, timeout: float = 15.0) -> int:
        """Wait until the process is up; return its pid."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            p = self.pid()
            if p is not None:
                return p
            time.sleep(0.5)
        raise AdbError(f"{self.pkg} did not start within {timeout}s")

    def wait_dead(self, pid: int, timeout: float = 5.0) -> bool:
        """Wait up to timeout for `pid` to disappear. Returns True if dead."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.pid() != pid:
                return True
            time.sleep(0.25)
        return False

    def app_uid(self) -> str:
        """Return numeric UID owning /data/data/<pkg> (requires root adbd)."""
        pkg_data = f"/data/data/{self.pkg}"
        uid = self.adb.shell(f"stat -c %u {shlex.quote(pkg_data)}").out()
        if not uid.isdigit():
            raise AdbError(
                f"Could not read numeric uid for {pkg_data}: {uid!r}. "
                "Ensure `adb root` has been run."
            )
        return uid

    def stage_extension(self, local_dir: Path, remote_name: str) -> str:
        """Stage an unpacked extension dir into /data/data/<pkg>/files/<name>.

        Two-step staging: push to /data/local/tmp/<name>, then copy into app
        data with matching UID ownership and SELinux context so Chromium can
        read it without SELinux traversal denials.
        """
        if not local_dir.is_dir():
            raise FileNotFoundError(f"Extension directory does not exist: {local_dir}")

        pkg_uid = self.app_uid()
        tmp_remote = f"/data/local/tmp/{remote_name}"
        files_dir = f"/data/data/{self.pkg}/files"
        app_data_path = f"{files_dir}/{remote_name}"

        q_tmp = shlex.quote(tmp_remote)
        q_files = shlex.quote(files_dir)
        q_dest = shlex.quote(app_data_path)

        self.adb.shell(f"rm -rf {q_tmp}")
        self.adb.push(str(local_dir), tmp_remote, check=True)
        self.adb.shell(f"mkdir -p {q_files}", check=True)
        self.adb.shell(f"rm -rf {q_dest}", check=True)
        self.adb.shell(f"cp -R {q_tmp} {q_dest}", check=True)
        self.adb.shell(f"chown -R {pkg_uid}:{pkg_uid} {q_dest}", check=True)
        self.adb.shell(f"chmod -R a+rX {q_dest}", check=True)
        self.adb.shell(f"restorecon -R {q_dest}")

        manifest_remote = f"{app_data_path}/manifest.json"
        check_res = self.adb.shell(f"test -r {shlex.quote(manifest_remote)}")
        if not check_res.ok:
            listing = self.adb.shell(f"ls -la {q_dest} 2>&1 | head -20").stdout
            raise AdbError(
                f"manifest.json missing or unreadable at {manifest_remote}.\n"
                f"Directory listing:\n{listing}"
            )
        return app_data_path
