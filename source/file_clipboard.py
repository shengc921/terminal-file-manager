"""Files on the Windows clipboard, shared with File Explorer and other programs.

Windows has one clipboard for all programs. Files are on it as two things:
    CF_HDROP                  the list of paths
    Preferred DropEffect      1 = copy, 2 = move (that is what Cut means)
"""

import ctypes
import time
from ctypes import wintypes
from pathlib import Path

CF_TEXT, CF_HDROP = 13, 15             # text is in Unicode (UTF-16)
COPY, MOVE = 1, 2
MOVEABLE = 0x0002                     # the kind of memory the clipboard wants
ALL_FILES = 0xFFFFFFFF                # asks DragQueryFile for the number of files

user32 = ctypes.WinDLL("user32")
kernel32 = ctypes.WinDLL("kernel32")
shell32 = ctypes.WinDLL("shell32")
HANDLE = ctypes.c_void_p
user32.OpenClipboard.argtypes = [HANDLE]
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, HANDLE]
user32.SetClipboardData.restype = HANDLE
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = HANDLE
kernel32.GlobalLock.argtypes = kernel32.GlobalUnlock.argtypes = [HANDLE]
kernel32.GlobalLock.restype = HANDLE
kernel32.GlobalFree.argtypes = [HANDLE]
shell32.DragQueryFileW.argtypes = [HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
DROP_EFFECT = user32.RegisterClipboardFormatW("Preferred DropEffect")


class DropFiles(ctypes.Structure):
    """The start of CF_HDROP. The paths follow it, each ending with a zero."""
    _fields_ = [("names_at", wintypes.DWORD), ("x", wintypes.LONG), ("y", wintypes.LONG),
                ("in_window", wintypes.BOOL), ("wide", wintypes.BOOL)]


def read_names(drop):
    """The paths in a CF_HDROP."""
    paths = []
    for i in range(shell32.DragQueryFileW(drop, ALL_FILES, None, 0)):
        size = shell32.DragQueryFileW(drop, i, None, 0) + 1
        name = ctypes.create_unicode_buffer(size)
        shell32.DragQueryFileW(drop, i, name, size)
        paths.append(Path(name.value))
    return paths


class FileClipboard:
    def __init__(self, window):
        self.window = window          # a window of ours: it becomes the owner
        self.seen = None              # Windows' change counter when we last looked
        self.paths = []
        self.is_cut = False

    def _open(self):
        for _ in range(25):           # another program may be using it just now
            if user32.OpenClipboard(self.window):
                return True
            time.sleep(0.02)
        return False

    @staticmethod
    def has_files():
        """This works even while another program is using the clipboard."""
        return bool(user32.IsClipboardFormatAvailable(CF_HDROP))

    def look(self):
        """Read the clipboard again, but only if it has changed."""
        number = user32.GetClipboardSequenceNumber()
        if number == self.seen:
            return
        if not self.has_files():
            self.paths, self.is_cut, self.seen = [], False, number
            return
        if not self._open():
            return
        try:
            self.paths, self.is_cut = [], False
            drop = user32.GetClipboardData(CF_HDROP)
            if drop:
                self.paths = read_names(drop)
                self.is_cut = self._effect() & (COPY | MOVE) == MOVE
        finally:
            user32.CloseClipboard()
        self.seen = number

    @staticmethod
    def _effect():
        memory = user32.GetClipboardData(DROP_EFFECT)
        place = memory and kernel32.GlobalLock(memory)
        if not place:
            return COPY
        effect = ctypes.cast(place, ctypes.POINTER(wintypes.DWORD))[0]
        kernel32.GlobalUnlock(memory)
        return effect

    def put(self, paths, cut):
        """Copy (or cut) these files. False if another program is in the way."""
        names = "".join(f"{path}\0" for path in paths) + "\0"
        head = DropFiles(names_at=ctypes.sizeof(DropFiles), wide=True)
        files = bytes(head) + names.encode("utf-16-le")
        effect = (MOVE if cut else COPY).to_bytes(4, "little")
        if not self._open():
            return False
        try:
            user32.EmptyClipboard()
            return self._set(CF_HDROP, files) and self._set(DROP_EFFECT, effect)
        finally:
            user32.CloseClipboard()

    def put_text(self, text):
        """Copy text. Tk could do it too, but it doesn't say when it failed."""
        data = text.replace("\n", "\r\n").encode("utf-16-le", "surrogatepass") + b"\0\0"
        if not self._open():
            return False
        try:
            user32.EmptyClipboard()
            return self._set(CF_TEXT, data)
        finally:
            user32.CloseClipboard()

    @staticmethod
    def _set(kind, data):
        memory = kernel32.GlobalAlloc(MOVEABLE, len(data))
        if not memory:
            return False
        ctypes.memmove(kernel32.GlobalLock(memory), data, len(data))
        kernel32.GlobalUnlock(memory)
        if not user32.SetClipboardData(kind, memory):
            kernel32.GlobalFree(memory)          # otherwise it belongs to Windows now
            return False
        return True

    def clear(self):
        if self._open():
            user32.EmptyClipboard()
            user32.CloseClipboard()
