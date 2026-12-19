"""Administrator rights, only when you ask for them.

project8 normally starts without them, because everything it opens (terminals,
programs, web pages) gets the same rights as project8 itself.
"""

import ctypes
import subprocess
import sys
from pathlib import Path

PROGRAM = Path(__file__).with_name("GUI-interface.py")
IN_EXE = Path(sys.executable).name.lower() == "project8.exe"     # made by build/build.py
REPLACE = "--replace"             # the new window waits until the old one has closed
STARTED = 32                      # ShellExecute answers more than this when it worked
SHOW = 1

shell32 = ctypes.WinDLL("shell32")
shell32.ShellExecuteW.restype = ctypes.c_ssize_t
shell32.ShellExecuteW.argtypes = [ctypes.c_void_p] + [ctypes.c_wchar_p] * 4 + [ctypes.c_int]


def is_admin():
    return bool(shell32.IsUserAnAdmin())


def start_as_admin(folder):
    """Open a second project8 as administrator. Windows asks the user first;
    False if they said no."""
    program = [] if IN_EXE else [str(PROGRAM)]
    arguments = subprocess.list2cmdline([*program, REPLACE, str(folder)])
    return shell32.ShellExecuteW(None, "runas", sys.executable, arguments,
                                 str(PROGRAM.parent), SHOW) > STARTED


def folder_from_start(arguments):
    """The folder start_as_admin passed on, or None after a normal start."""
    if len(arguments) == 2 and arguments[0] == REPLACE:
        return Path(arguments[1])
    return None
