"""Drag files between project8 and other programs.

Out: drag_out() lets Windows do everything. It makes the list of files, draws
the mouse and talks to the other program, so none of our code runs meanwhile.

In: Windows calls the four functions of DropTarget while something is dragged over
our list. They only note what was dropped; check() hands it over at a safe
moment (com.py says why).
"""

import ctypes
import uuid
from ctypes import wintypes

from com import (POINTER, RELEASE, ComError, ComObject, call, check_result, count,
                 get_pointer)
from file_clipboard import CF_HDROP, read_names

NOTHING, COPY = 0, 1                  # what may happen to the files
DROP_TARGET = "00000122-0000-0000-c000-000000000046"
DATA_GET, DATA_HAS = 3, 5             # function numbers of the dragged data

# Function 3 of a file gives other ways to use it; here: as data to drag
FILE_AS = 3
SHELL_ITEM = uuid.UUID("43826d1e-e718-42ee-bc55-a1e261c37bfe").bytes_le
DRAG_DATA = uuid.UUID("b8c0bd9f-ed24-455c-83e6-d5390c4fe8c4").bytes_le
DATA_OBJECT = uuid.UUID("0000010e-0000-0000-c000-000000000046").bytes_le

ole32 = ctypes.WinDLL("ole32")
ole32.RegisterDragDrop.argtypes = [wintypes.HWND, POINTER]
ole32.RevokeDragDrop.argtypes = [wintypes.HWND]
shell32 = ctypes.WinDLL("shell32")
shell32.SHCreateItemFromParsingName.argtypes = [wintypes.LPCWSTR, POINTER, ctypes.c_char_p,
                                                POINTER]
shell32.SHDoDragDrop.argtypes = [wintypes.HWND, POINTER, POINTER, wintypes.DWORD, POINTER]


class Format(ctypes.Structure):
    """Which kind of data we want: a list of files, in memory."""
    _fields_ = [("kind", wintypes.WORD), ("device", POINTER), ("aspect", wintypes.DWORD),
                ("index", wintypes.LONG), ("medium", wintypes.DWORD)]


class Medium(ctypes.Structure):
    """The data we got."""
    _fields_ = [("medium", wintypes.DWORD), ("memory", POINTER), ("owner", POINTER)]


FILES = Format(kind=CF_HDROP, aspect=1, index=-1, medium=1)


def has_files(data):
    """False for text or a picture from a web page, for example."""
    try:
        call(POINTER(data), DATA_HAS, ctypes.pointer(FILES))
    except ComError:
        return False
    return True


def dragged_files(data):
    medium = Medium()
    call(POINTER(data), DATA_GET, ctypes.pointer(FILES), ctypes.pointer(medium))
    try:
        return read_names(medium.memory)
    finally:
        ole32.ReleaseStgMedium(ctypes.byref(medium))


def drag_out(window, path):
    """Drag one file or folder, from now until the mouse button is let go.
    True if another program took a copy. Raises ComError if the file is gone."""
    item, effect = POINTER(), wintypes.DWORD()
    check_result(shell32.SHCreateItemFromParsingName(
        str(path), None, SHELL_ITEM, ctypes.byref(item)))
    try:
        data = get_pointer(item, FILE_AS, POINTER(None), ctypes.c_char_p(DRAG_DATA),
                           ctypes.c_char_p(DATA_OBJECT))
    finally:
        count(item, RELEASE)
    try:
        # Only COPY is offered, so the other program can't move our file away
        check_result(shell32.SHDoDragDrop(window, data, None, COPY, ctypes.byref(effect)))
    finally:
        count(data, RELEASE)
    return bool(effect.value & COPY)


class DropTarget:
    """Lets files be dropped on a window. They are only ever copied, so the
    other program keeps its files."""

    def __init__(self, window):
        self.window = window
        self.closed_for_now = False   # True while dragging our own file out
        self.dropped = []             # files not yet handed over by check()
        self.answer = NOTHING         # shown by Windows at the mouse: copy, or not allowed
        number, spot = wintypes.DWORD, ctypes.c_int64      # keys held, position
        effect = ctypes.POINTER(wintypes.DWORD)
        self.target = ComObject(DROP_TARGET, [
            ((POINTER, number, spot, effect), self._enter),
            ((number, spot, effect), self._over),
            ((), self._leave),
            ((POINTER, number, spot, effect), self._drop)])
        ole32.OleInitialize(None)
        # If Windows says no, project8 works as before, only without dragging
        self.works = ole32.RegisterDragDrop(window, self.target.pointer) >= 0

    def _enter(self, _this, data, _keys, _spot, effect):
        allowed = effect[0] & COPY and not self.closed_for_now and has_files(data)
        self.answer = effect[0] = COPY if allowed else NOTHING
        return 0

    def _over(self, _this, _keys, _spot, effect):
        effect[0] = self.answer
        return 0

    def _leave(self, _this):
        self.answer = NOTHING
        return 0

    def _drop(self, _this, data, _keys, _spot, effect):
        effect[0] = NOTHING
        if self.answer == COPY:
            try:
                self.dropped += dragged_files(data)
                effect[0] = COPY
            except ComError:
                pass
        self.answer = NOTHING
        return 0

    def check(self):
        """The files dropped since the last check."""
        files, self.dropped = self.dropped, []
        return files

    def close(self):
        ole32.RevokeDragDrop(self.window)
