"""The icons and type names Windows itself uses: yellow folders, the Word and
Chrome icons, "Text Document", "Shortcut" ... Asked from Windows once per kind
of file, then remembered."""

import ctypes
import time

from PIL import Image, ImageTk

from theme import px

ICON, SMALL, TYPE_NAME, BY_NAME_ONLY, OVERLAY = 0x100, 0x1, 0x400, 0x10, 0x20
FOLDER, FILE = 0x10, 0x80
RECYCLE_BIN = 31                  # its number among Windows' standard icons
OWN_ICON = {".exe", ".lnk", ".ico", ".url", ".scr", ".cur"}   # a different one for each file
BUDGET = 0.3                      # seconds per folder for those; the rest come next time

_found = {}                       # kind of file -> (icon, type name)
_budget = {"until": 0.0}


class FileInfo(ctypes.Structure):
    _fields_ = [("icon", ctypes.c_void_p), ("index", ctypes.c_int), ("attributes", ctypes.c_uint),
                ("name", ctypes.c_wchar * 260), ("type", ctypes.c_wchar * 80)]


class StockIcon(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_uint), ("icon", ctypes.c_void_p), ("image", ctypes.c_int),
                ("index", ctypes.c_int), ("path", ctypes.c_wchar * 260)]


class BitmapHeader(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint), ("width", ctypes.c_int), ("height", ctypes.c_int),
                ("planes", ctypes.c_ushort), ("bits", ctypes.c_ushort),
                ("rest", ctypes.c_uint * 6)]


# Private copies, so these settings don't affect other users of the same DLLs
user32, gdi32, shell32 = (ctypes.WinDLL(name) for name in ("user32", "gdi32", "shell32"))
gdi32.CreateCompatibleDC.restype = gdi32.CreateDIBSection.restype = ctypes.c_void_p
gdi32.SelectObject.restype = ctypes.c_void_p
gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
gdi32.DeleteObject.argtypes = gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
gdi32.CreateDIBSection.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint,
                                   ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
user32.DrawIconEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p,
                              ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p,
                              ctypes.c_uint]
user32.DestroyIcon.argtypes = [ctypes.c_void_p]


def _draw(icon, size, part):
    """Let Windows draw an icon (part 3) or only its mask (part 1)."""
    header = BitmapHeader(40, size, -size, 1, 32)
    pixels = ctypes.c_void_p()
    dc = gdi32.CreateCompatibleDC(None)
    bitmap = gdi32.CreateDIBSection(dc, ctypes.byref(header), 0, ctypes.byref(pixels), None, 0)
    before = gdi32.SelectObject(dc, bitmap)
    user32.DrawIconEx(dc, 0, 0, icon, size, size, 0, None, part)
    gdi32.GdiFlush()
    data = ctypes.string_at(pixels, size * size * 4)
    gdi32.SelectObject(dc, before)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(dc)
    return Image.frombuffer("RGBA", (size, size), data, "raw", "BGRA", 0, 1).copy()


def _picture(icon):
    """Windows' icon as one tkinter can show."""
    size = px(16)
    padded = Image.new("RGBA", (size + px(7), size + px(2)), (0, 0, 0, 0))
    if icon:
        image = _draw(icon, size, 3)
        if image.getchannel("A").getextrema()[1] == 0:       # an old icon: it has a mask
            mask = _draw(icon, size, 1).convert("L")
            image.putalpha(mask.point(lambda value: 0 if value else 255))
        user32.DestroyIcon(icon)
        padded.paste(image, (0, px(1)))
    return ImageTk.PhotoImage(padded)


def _ask(path, flags, attributes=0):
    info = FileInfo()
    shell32.SHGetFileInfoW(str(path), attributes, ctypes.byref(info), ctypes.sizeof(info),
                           flags | ICON | SMALL | TYPE_NAME)
    return _picture(info.icon), info.type


def new_folder_shown():
    """Call before filling a list: allows a little time for files' own icons."""
    _budget["until"] = time.monotonic() + BUDGET


def look_up(path, is_dir):
    """(icon, type name) for a file or folder in a list."""
    suffix = path.suffix.lower()
    if not is_dir and suffix in OWN_ICON and not str(path).startswith("\\\\"):
        if path in _found:
            return _found[path]
        if time.monotonic() < _budget["until"]:
            _found[path] = _ask(path, OVERLAY)
            return _found[path]
    key = "folder" if is_dir else suffix
    if key not in _found:
        _found[key] = _ask("folder" if is_dir else "file" + suffix, BY_NAME_ONLY,
                           FOLDER if is_dir else FILE)
    return _found[key]


def bin_icon():
    if "bin" not in _found:
        info = StockIcon(bytes=ctypes.sizeof(StockIcon))
        shell32.SHGetStockIconInfo(RECYCLE_BIN, ICON | SMALL, ctypes.byref(info))
        _found["bin"] = _picture(info.icon)
    return _found["bin"]


def place_icon(path):
    """The icon of one particular place: Downloads, a drive, OneDrive ..."""
    key = ("place", path)
    if key not in _found:
        _found[key] = _ask(path, 0)
    return _found[key][0]
