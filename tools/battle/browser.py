"""A browser without a window, for the tools that photograph what the viewer draws.

    with Hidden() as browser:
        browser.open("http://127.0.0.1:1234/")

It finds Chrome, Chromium or Edge by itself; the environment variable
FRONTLINES_BROWSER names another one. It has a profile of its own, and closing it
stops it and deletes that profile. It never touches a browser the user has open.
"""

from __future__ import annotations

import ctypes
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "microsoft-edge", "msedge")
WINDOWS = (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe", r"Chromium\Application\chrome.exe")
MAC = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium",
       "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")
PREFIX = "frontlines-browser-"             # of the folder for its profile
NONE = "no Chrome, Chromium or Edge found; install one, or name its program in FRONTLINES_BROWSER"


def find() -> str | None:
    """The program of a browser that can draw without a window, or None."""
    named = os.environ.get("FRONTLINES_BROWSER")
    if named:
        return named if Path(named).is_file() else shutil.which(named)
    places = [Path(os.environ[v]) / name for name in WINDOWS for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA") if os.environ.get(v)]
    for place in [*places, *map(Path, MAC)]:
        if place.is_file():
            return str(place)
    return next((found for found in map(shutil.which, NAMES) if found), None)


def _bound(process: subprocess.Popen) -> int | None:
    """A Windows job with this process and all it starts from now on: when the job is closed, or this program ends, they end."""
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION (9), of which only LimitFlags is set, to KILL_ON_JOB_CLOSE.
    limits = (ctypes.c_byte * (144 if ctypes.sizeof(ctypes.c_void_p) == 8 else 112))()
    ctypes.c_uint32.from_buffer(limits, 16).value = 0x2000
    if job and kernel.SetInformationJobObject(job, 9, limits, len(limits)) and kernel.AssignProcessToJobObject(job, int(process._handle)):
        return job
    if job:
        kernel.CloseHandle(job)
    return None


class Hidden:
    """The browser, from the first page opened until it is closed."""

    def __init__(self) -> None:
        self.program, self.process, self.profile, self.job = find(), None, None, None
        if not self.program:
            raise FileNotFoundError(NONE)

    def open(self, address: str) -> None:
        for old in Path(tempfile.gettempdir()).glob(f"{PREFIX}*"):
            if time.time() - old.stat().st_mtime > 3600:          # of a run that could not delete it
                shutil.rmtree(old, ignore_errors=True)
        self.profile = tempfile.mkdtemp(prefix=PREFIX)
        self.process = subprocess.Popen(
            [self.program, "--headless=new", f"--user-data-dir={self.profile}", "--no-first-run", "--no-default-browser-check",
             "--disable-extensions", "--enable-unsafe-swiftshader", "--window-size=1800,900", address],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=os.name != "nt")
        if os.name == "nt":
            self.job = _bound(self.process)

    def gone(self) -> bool:
        """It was opened and has stopped by itself."""
        return self.process is not None and self.process.poll() is not None

    def close(self) -> None:
        if self.process:
            # Its helpers too, even if it has stopped by itself: they hold the profile open.
            try:
                if self.job:
                    ctypes.WinDLL("kernel32").CloseHandle(ctypes.c_void_p(self.job))
                    self.job = None
                elif os.name != "nt":
                    os.killpg(self.process.pid, signal.SIGKILL)
                else:
                    self.process.kill()
                self.process.wait(timeout=20)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                self.process.kill()
        for _ in range(100):                 # Windows lets go of its files a little later
            if not self.profile or not Path(self.profile).exists():
                break
            shutil.rmtree(self.profile, ignore_errors=True)
            time.sleep(0.1)
        else:
            print(f"the browser's folder is still in use; a run after an hour deletes it: {self.profile}", file=sys.stderr)

    def __enter__(self) -> "Hidden":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
