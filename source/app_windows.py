"""The windows of other programs: which are open, and moving one around.

The window is never made a part of project8. It stays a window of its own that
is kept above the right place, so a program that hangs can't stop project8, and
nothing in it is lost if project8 ends. All moving is asked for without waiting
(ASYNC), for the same reason."""

import ctypes
import os
import subprocess
import threading
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
version = ctypes.WinDLL("version")
dwmapi = ctypes.WinDLL("dwmapi")

STYLE, EXTRA_STYLE = -16, -20                # GetWindowLong
CAN_RESIZE = 0x40000
NOT_FOR_USERS = 0x80 | 0x20 | 0x08000000     # tool window, clicks go through, never active
BELOW, ABOVE, OWNER = 2, 3, 4                # GetWindow
ROOT_OWNER = 3                               # GetAncestor
VISIBLE_FRAME, CLOAKED = 9, 14               # DwmGetWindowAttribute
NO_SIZE, NO_MOVE, NO_ORDER, NO_ACTIVATE, ASYNC = 0x1, 0x2, 0x4, 0x10, 0x4000
SHOW_MAXIMISED, SHOW_QUIETLY, MINIMISE_QUIETLY = 3, 4, 7
ASYNC_PLACEMENT = 4
SHELL_WINDOWS = {"Progman", "WorkerW", "Shell_TrayWnd"}
ACCESS_DENIED = 5

ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


class Placement(ctypes.Structure):
    _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("show", wintypes.UINT),
                ("minimised", wintypes.POINT), ("maximised", wintypes.POINT),
                ("normal", wintypes.RECT)]


for function, result, *arguments in (
        (user32.EnumWindows, wintypes.BOOL, ENUM, wintypes.LPARAM),
        (user32.GetWindow, wintypes.HWND, wintypes.HWND, wintypes.UINT),
        (user32.GetAncestor, wintypes.HWND, wintypes.HWND, wintypes.UINT),
        (user32.GetForegroundWindow, wintypes.HWND),
        (user32.IsWindowVisible, wintypes.BOOL, wintypes.HWND),
        (user32.IsIconic, wintypes.BOOL, wintypes.HWND),
        (user32.IsZoomed, wintypes.BOOL, wintypes.HWND),
        (user32.GetWindowLongW, wintypes.LONG, wintypes.HWND, ctypes.c_int),
        (user32.GetWindowTextW, ctypes.c_int, wintypes.HWND, wintypes.LPWSTR, ctypes.c_int),
        (user32.GetClassNameW, ctypes.c_int, wintypes.HWND, wintypes.LPWSTR, ctypes.c_int),
        (user32.GetWindowThreadProcessId, wintypes.DWORD, wintypes.HWND,
         ctypes.POINTER(wintypes.DWORD)),
        (user32.GetWindowRect, wintypes.BOOL, wintypes.HWND, ctypes.POINTER(wintypes.RECT)),
        (user32.GetWindowPlacement, wintypes.BOOL, wintypes.HWND, ctypes.POINTER(Placement)),
        (user32.SetWindowPlacement, wintypes.BOOL, wintypes.HWND, ctypes.POINTER(Placement)),
        (user32.ShowWindowAsync, wintypes.BOOL, wintypes.HWND, ctypes.c_int),
        (user32.SetWindowPos, wintypes.BOOL, wintypes.HWND, wintypes.HWND, ctypes.c_int,
         ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT),
        (user32.GetCursorPos, wintypes.BOOL, ctypes.POINTER(wintypes.POINT)),
        (user32.GetAsyncKeyState, ctypes.c_short, ctypes.c_int),
        (dwmapi.DwmGetWindowAttribute, ctypes.c_long, wintypes.HWND, wintypes.DWORD,
         ctypes.c_void_p, wintypes.DWORD),
        (kernel32.OpenProcess, wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD),
        (kernel32.CloseHandle, wintypes.BOOL, wintypes.HANDLE),
        (kernel32.QueryFullProcessImageNameW, wintypes.BOOL, wintypes.HANDLE, wintypes.DWORD,
         wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))):
    function.restype, function.argtypes = result, arguments


class AppWindow:
    """One window of another program."""

    def __init__(self, handle):
        self.handle = handle
        self.before = None               # its place before project8 moved it

    def __eq__(self, other):
        return isinstance(other, AppWindow) and other.handle == self.handle

    def __hash__(self):
        return hash(self.handle)

    # Looking ------------------------------------------------------------

    @property
    def title(self):
        text = ctypes.create_unicode_buffer(300)
        user32.GetWindowTextW(self.handle, text, 300)
        return text.value

    @property
    def process(self):
        number = wintypes.DWORD()
        user32.GetWindowThreadProcessId(self.handle, ctypes.byref(number))
        return number.value

    @property
    def program(self):
        """The name of its program, such as Google Chrome."""
        path = _program_path(self.process)
        return description(path) if path else self.title

    def exists(self):
        return bool(user32.IsWindowVisible(self.handle))

    def is_minimised(self):
        return bool(user32.IsIconic(self.handle))

    def is_maximised(self):
        return bool(user32.IsZoomed(self.handle))

    def is_for_users(self):
        """A normal window you can resize, not a menu, an overlay or the desktop."""
        if not self.exists() or user32.GetWindow(self.handle, OWNER) or not self.title:
            return False
        if not user32.GetWindowLongW(self.handle, STYLE) & CAN_RESIZE:
            return False
        if user32.GetWindowLongW(self.handle, EXTRA_STYLE) & NOT_FOR_USERS:
            return False
        name = ctypes.create_unicode_buffer(100)
        user32.GetClassNameW(self.handle, name, 100)
        return name.value not in SHELL_WINDOWS and not _is_cloaked(self.handle)

    def place(self):
        """(x, y, width, height) of what you can see of it."""
        _, seen = self._frames()
        return seen.left, seen.top, seen.right - seen.left, seen.bottom - seen.top

    def _frames(self):
        """With and without the invisible edges that Windows uses for resizing."""
        whole, seen = wintypes.RECT(), wintypes.RECT()
        user32.GetWindowRect(self.handle, ctypes.byref(whole))
        if dwmapi.DwmGetWindowAttribute(self.handle, VISIBLE_FRAME, ctypes.byref(seen),
                                        ctypes.sizeof(seen)):
            seen = whole
        return whole, seen

    def is_above(self, other):
        handle = user32.GetWindow(other, ABOVE)
        while handle and handle != self.handle:
            handle = user32.GetWindow(handle, ABOVE)
        return bool(handle)

    # Moving -------------------------------------------------------------

    def take(self):
        """Remember where it is. Raises PermissionError for a program that has
        more rights than project8: Windows doesn't let us move that one."""
        self.before = Placement(length=ctypes.sizeof(Placement))
        user32.GetWindowPlacement(self.handle, ctypes.byref(self.before))
        ctypes.set_last_error(0)
        if (not self._set(None, 0, 0, 0, 0, NO_MOVE | NO_SIZE | NO_ORDER)
                and ctypes.get_last_error() == ACCESS_DENIED):
            raise PermissionError(f"{self.title} runs as administrator, project8 doesn't")

    def move(self, x, y, width, height):
        if self.is_minimised() or self.is_maximised():
            self.restore()
        whole, seen = self._frames()
        left, top = seen.left - whole.left, seen.top - whole.top
        right, bottom = whole.right - seen.right, whole.bottom - seen.bottom
        self._set(None, x - left, y - top, width + left + right, height + top + bottom, NO_ORDER)

    def put_above(self, other):
        """Windows ignores "to the front" for a program that isn't being used,
        but not "behind the one that is in front of other"."""
        in_front = user32.GetWindow(other, ABOVE)
        if in_front != self.handle:
            self._set(in_front, 0, 0, 0, 0, NO_MOVE | NO_SIZE)

    def put_below(self, other):
        self._set(other, 0, 0, 0, 0, NO_MOVE | NO_SIZE)

    def restore(self):
        user32.ShowWindowAsync(self.handle, SHOW_QUIETLY)

    def minimise(self):
        user32.ShowWindowAsync(self.handle, MINIMISE_QUIETLY)

    def put_back(self):
        """To where it was before take()."""
        self.before.flags = ASYNC_PLACEMENT
        if self.before.show != SHOW_MAXIMISED:
            self.before.show = SHOW_QUIETLY          # also if it was minimised
        user32.SetWindowPlacement(self.handle, ctypes.byref(self.before))

    def _set(self, after, x, y, width, height, flags):
        return user32.SetWindowPos(self.handle, after, x, y, width, height,
                                   flags | NO_ACTIVATE | ASYNC)


def open_windows():
    """The windows of other programs, the one used last first."""
    found = []

    @ENUM
    def each(handle, _):
        window = AppWindow(handle)
        if window.is_for_users() and window.process != os.getpid():
            found.append(window)
        return True

    user32.EnumWindows(each, 0)
    return found


def active_window():
    """The window being used; for a dialog, the window it belongs to."""
    return user32.GetAncestor(user32.GetForegroundWindow(), ROOT_OWNER)


def mouse_place():
    point = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    return point.x, point.y


def first_behind(window, x, y, skip):
    """The window you see at this point if window and those in skip weren't there."""
    handle = user32.GetWindow(window.handle, BELOW)
    while handle:
        behind = AppWindow(handle)
        if behind.exists() and not _is_cloaked(handle) and behind not in skip:
            left, top, width, height = behind.place()
            if left <= x < left + width and top <= y < top + height:
                return handle
        handle = user32.GetWindow(handle, BELOW)
    return None


def mouse_is_down():
    return user32.GetAsyncKeyState(1) < 0 or user32.GetAsyncKeyState(2) < 0


def _is_cloaked(handle):
    """Windows keeps some apps ready that aren't really open."""
    hidden = wintypes.DWORD()
    dwmapi.DwmGetWindowAttribute(handle, CLOAKED, ctypes.byref(hidden), 4)
    return bool(hidden.value)


def _program_path(process):
    handle = kernel32.OpenProcess(0x1000, False, process)      # only to ask its name
    if not handle:
        return ""
    path, size = ctypes.create_unicode_buffer(1000), wintypes.DWORD(1000)
    done = kernel32.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
    kernel32.CloseHandle(handle)
    return path.value if done else ""


DESCRIPTIONS = {}                    # path of a program -> what it calls itself


def description(path):
    """Code.exe -> Visual Studio Code"""
    if path not in DESCRIPTIONS:
        DESCRIPTIONS[path] = _read_description(path) or Path(path).stem
    return DESCRIPTIONS[path]


def _read_description(path):
    data = ctypes.create_string_buffer(version.GetFileVersionInfoSizeW(path, None) or 1)
    found, size = ctypes.c_void_p(), wintypes.UINT()

    def look(key):
        return (version.VerQueryValueW(data, key, ctypes.byref(found), ctypes.byref(size))
                and size.value > 1)

    if not (version.GetFileVersionInfoW(path, 0, len(data), data)
            and look("\\VarFileInfo\\Translation")):
        return ""
    language = ctypes.cast(found, ctypes.POINTER(wintypes.WORD))
    if not look(f"\\StringFileInfo\\{language[0]:04x}{language[1]:04x}\\FileDescription"):
        return ""
    return ctypes.wstring_at(found.value).strip().removesuffix(".exe")


class StartMenu:
    """The programs in the Start menu, looked up once in the background."""

    def __init__(self):
        self.programs = {}                           # name -> what Windows starts it by
        self.thread = threading.Thread(target=self._look, daemon=True)

    def load(self):
        if self.thread.ident is None:
            self.thread.start()

    def is_ready(self):
        self.load()
        return not self.thread.is_alive()

    def _look(self):
        command = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
                   "Get-StartApps | ForEach-Object { $_.Name + \"`t\" + $_.AppID }")
        try:
            answer = subprocess.run(
                ["powershell", "-NoProfile", "-Command", command], capture_output=True,
                timeout=60, check=False, creationflags=subprocess.CREATE_NO_WINDOW).stdout
        except (OSError, subprocess.TimeoutExpired):
            return
        lines = [line.split("\t") for line in answer.decode("utf-8", "replace").splitlines()]
        self.programs = {line[0]: line[1] for line in lines if len(line) == 2}

    def find(self, words):
        """The program meant by words: that name, else the shortest with them in it."""
        words = words.lower()
        names = [name for name in self.programs if words in name.lower()]
        return min(names, key=lambda name: (name.lower() != words, len(name)), default=None)

    def start(self, name):
        # Without this VS Code would show the window it already has
        extra = "--new-window" if name.startswith("Visual Studio Code") else ""
        os.startfile(f"shell:AppsFolder\\{self.programs[name]}", "open", extra)


START_MENU = StartMenu()
