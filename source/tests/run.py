"""Runs the tests without disturbing you:  python tests/run.py

Their windows open on another desktop of Windows, which is not shown, and all
parts run at the same time. What needs the real mouse or clipboard is left out;
python tests/run.py --all  runs that too, one after the other on your screen,
so don't touch the mouse, the keyboard or the clipboard then."""

import ctypes
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

TESTS = Path(__file__).resolve().parent
QUIET = [["test_screen", "test_apps.Web", "test_apps.Names", "test_snapshots.Tab", "test_snapshots.OnTheDisk", "test_snapshots.InLinux"],
         ["test_snapshots.Keeping", "test_snapshots.Now"], ["test_snapshots.Folder"],
         ["test_snapshots.Copy"],
         ["test_terminal"], ["test_linux"]]
ON_SCREEN = ["test_clipboard", "test_drag", "test_apps"]
# helper comes first: it tells Python where the code of project8 is
RUN = [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(TESTS)!r});"
       " import helper, unittest; unittest.main(module=None)"]
LONGEST = 300                     # seconds
DESKTOP = f"project8-tests-{time.time_ns()}"
ALL_RIGHTS, NO_WINDOW, STILL_ACTIVE = 0x10000000, 0x08000000, 259

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.CreateDesktopW.restype = wintypes.HANDLE
user32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p,
                                  wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.c_void_p]


class StartupInfo(ctypes.Structure):
    """Python's own subprocess can't say on which desktop a program starts."""
    _fields_ = [("size", wintypes.DWORD), ("reserved", wintypes.LPWSTR),
                ("desktop", wintypes.LPWSTR), ("title", wintypes.LPWSTR),
                ("numbers", wintypes.DWORD * 8), ("words", wintypes.WORD * 2),
                ("pointers", ctypes.c_void_p * 4)]


class ProcessInfo(ctypes.Structure):
    _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE),
                ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]


def start_hidden(command, log):
    line = ctypes.create_unicode_buffer(
        f'cmd /d /s /c "{subprocess.list2cmdline(command)} > "{log}" 2>&1"')
    start, info = StartupInfo(), ProcessInfo()
    start.size, start.desktop = ctypes.sizeof(start), DESKTOP
    if not kernel32.CreateProcessW(None, line, None, None, False, NO_WINDOW, None, str(TESTS),
                                   ctypes.byref(start), ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    return info


def exit_code(info):
    code = wintypes.DWORD()
    kernel32.GetExitCodeProcess(info.process, ctypes.byref(code))
    return None if code.value == STILL_ACTIVE else code.value


def run_hidden():
    """All quiet parts at once. Returns how many failed."""
    # Its windows are gone with the last program on it, and so is the desktop
    if not user32.CreateDesktopW(DESKTOP, None, None, 0, ALL_RIGHTS, None):
        raise ctypes.WinError(ctypes.get_last_error())
    failed = 0
    with tempfile.TemporaryDirectory(prefix="p8log_") as folder:
        running = []
        for number, parts in enumerate(QUIET):
            log = Path(folder, f"{number}.txt")
            running.append((parts, log, start_hidden([*RUN, *parts], log)))
        end = time.monotonic() + LONGEST
        for parts, log, info in running:
            while exit_code(info) is None and time.monotonic() < end:
                time.sleep(0.1)
            code = exit_code(info)
            if code is None:
                subprocess.run(["taskkill", "/f", "/t", "/pid", str(info.pid)],
                               check=False, capture_output=True)
                time.sleep(1)
            text = log.read_text(encoding="utf-8", errors="replace")
            print(f"{'ok    ' if code == 0 else 'FAILED'} {', '.join(parts)}:",
                  next((line for line in text.splitlines() if line.startswith("Ran ")), "no end"))
            if code != 0:
                failed += 1
                print(text)
    return failed


if __name__ == "__main__":
    bad = run_hidden()
    if "--all" in sys.argv:
        for name in ON_SCREEN:
            bad += subprocess.run([*RUN, name], cwd=TESTS,
                                  check=False).returncode != 0
    else:
        print("Left out, as they need your mouse or clipboard:", ", ".join(ON_SCREEN))
    print("FAILED" if bad else "OK")
    sys.exit(bool(bad))
