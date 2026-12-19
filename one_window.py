"""Only one project8 window: opening it again brings the open one to the front."""

import ctypes
import time

NAME = "project8-window"
ALREADY_EXISTS = 183
ACCESS_DENIED = 5                 # it exists, and belongs to an administrator window
RESTORE = 9
WAIT = 3                          # seconds for a window that is still opening
CLOSING = 15                      # seconds for the old window to close

user32 = ctypes.WinDLL("user32")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateMutexW.restype = ctypes.c_void_p
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
user32.SetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p]
user32.GetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
user32.GetPropW.restype = ctypes.c_void_p
for function in (user32.ShowWindow, user32.SetForegroundWindow, user32.IsIconic):
    function.argtypes = [ctypes.c_void_p] + [ctypes.c_int] * (function is user32.ShowWindow)
CALLBACK = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)


def mark(root):
    """Put our name on the window, so the next start can find it."""
    user32.SetPropW(user32.GetParent(root.winfo_id()), NAME, 1)


def _find():
    found = []

    @CALLBACK
    def look(window, _extra):
        if user32.GetPropW(window, NAME):
            found.append(window)
        return not found              # stop at the first

    user32.EnumWindows(look, None)
    return found[0] if found else None


def _take_name():
    """True if no other project8 is open. Windows keeps the name until we end,
    so the next start sees it."""
    handle = kernel32.CreateMutexW(None, False, NAME)
    if ctypes.get_last_error() not in (ALREADY_EXISTS, ACCESS_DENIED):
        return True
    if handle:
        kernel32.CloseHandle(handle)
    return False


def wait_until_closed():
    """Take over from the window that started us (Restart as administrator)."""
    until = time.monotonic() + CLOSING
    while not _take_name() and time.monotonic() < until:
        time.sleep(0.1)


def show_open_window():
    """True if project8 was open already; its window is now in front."""
    if _take_name():
        return False
    until = time.monotonic() + WAIT
    while (window := _find()) is None:
        if time.monotonic() > until:
            return False              # the other one is closing: open normally
        time.sleep(0.1)
    if user32.IsIconic(window):
        user32.ShowWindow(window, RESTORE)
    user32.SetForegroundWindow(window)
    return True
