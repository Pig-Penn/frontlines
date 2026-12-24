"""A browser without a window, for the tools that photograph what the viewer draws.

    with Hidden() as browser:
        browser.open("http://127.0.0.1:1234/")

It finds Chrome, Chromium or Edge by itself; the environment variable
FRONTLINES_BROWSER names another one. It has a profile of its own, and closing it
stops it and deletes that profile. It never touches a browser the user has open.
"""

from __future__ import annotations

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


class Hidden:
    """The browser, from the first page opened until it is closed."""

    def __init__(self) -> None:
        self.program, self.process, self.profile = find(), None, None
        if not self.program:
            raise FileNotFoundError(NONE)

    def open(self, address: str) -> None:
        self.profile = tempfile.mkdtemp(prefix="frontlines-browser-")
        self.process = subprocess.Popen(
            [self.program, "--headless=new", f"--user-data-dir={self.profile}", "--no-first-run", "--no-default-browser-check",
             "--disable-extensions", "--enable-unsafe-swiftshader", "--window-size=1800,900", address],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=os.name != "nt")

    def gone(self) -> bool:
        """It was opened and has stopped by itself."""
        return self.process is not None and self.process.poll() is not None

    def close(self) -> None:
        if self.process and self.process.poll() is None:
            # Its helpers too: they hold the profile open.
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.process.pid)], capture_output=True)
            else:
                try:
                    os.killpg(self.process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            self.process.wait(timeout=20)
        for _ in range(20):
            if not self.profile or not Path(self.profile).exists():
                break
            shutil.rmtree(self.profile, ignore_errors=True)
            time.sleep(0.1)
        else:
            print(f"left behind: {self.profile}", file=sys.stderr)

    def __enter__(self) -> "Hidden":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
