"""The Windows Recycle Bin, with one folder per day.

What project8 deletes first moves into a folder named after today, and that
folder goes to the bin. Later the same day, things are added to it there.
Windows only remembers where the day's folder was, so a list inside the folder
(LIST) keeps where each file came from; that is how one file can be restored.

Windows keeps two files for everything in the bin, in  C:\\$Recycle.Bin\\<you> :
    $RABC123.txt   the file or folder itself
    $IABC123.txt   its size, when it was deleted and where it was
Things deleted elsewhere (File Explorer) lie there loose. They are not touched,
only shown under their day.
"""

import ctypes
import json
import os
import struct
import tkinter as tk
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import ttk

import shell_icons
import theme
from theme import px

LIST = ".project8-deleted.jsonl"  # one line for each file put in or taken out
WAITING_ROOM = "Deleted files"    # where a day's folder is made, just before it goes
HIDDEN = 0x2
SAME_TIME = 60                    # seconds between a deletion and our note of it
TOKEN_QUERY, TOKEN_USER = 0x8, 1

advapi32 = ctypes.WinDLL("advapi32")
kernel32 = ctypes.WinDLL("kernel32")
kernel32.GetCurrentProcess.restype = ctypes.c_void_p
kernel32.CloseHandle.argtypes = kernel32.LocalFree.argtypes = [ctypes.c_void_p]
advapi32.OpenProcessToken.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p]
advapi32.GetTokenInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p,
                                         ctypes.c_uint, ctypes.c_void_p]
advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]


def _my_folder_name():
    """Your account's ID: each account has its own folder in the bin."""
    token, size = ctypes.c_void_p(), ctypes.c_uint()
    advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(token))
    info = (ctypes.c_void_p * 32)()           # starts with a pointer to the ID
    advapi32.GetTokenInformation(token, TOKEN_USER, info, ctypes.sizeof(info), ctypes.byref(size))
    kernel32.CloseHandle(token)
    text = ctypes.c_wchar_p()
    advapi32.ConvertSidToStringSidW(info[0], ctypes.byref(text))
    name = text.value
    kernel32.LocalFree(text)
    return name


class Deleted:
    """One loose thing in the bin."""

    def __init__(self, record):
        data = record.read_bytes()
        version, self.size, ticks = struct.unpack("<qqq", data[:24])
        path = data[28 if version == 2 else 24:].decode("utf-16-le").split("\0")[0]
        self.record = record
        self.content = record.with_name("$R" + record.name[2:])
        self.was = Path(path)
        utc = datetime(1601, 1, 1) + timedelta(microseconds=ticks // 10)
        self.when = datetime.fromtimestamp((utc - datetime(1970, 1, 1)).total_seconds())
        self.day = self.when.date().isoformat()
        self.is_dir = self.content.is_dir()
        self.id = self.content.name

    def restore(self, free_name):
        """Put it back. If that name is taken by now, it gets a new one."""
        self.was.parent.mkdir(parents=True, exist_ok=True)
        target = free_name(self.was.parent, self.was.name)
        os.rename(self.content, target)
        self.record.unlink(missing_ok=True)
        return target


class InDay:
    """One thing in a day's folder."""

    def __init__(self, folder, content, was, when):
        self.folder = folder          # the day's folder, a Deleted
        self.content = content
        self.was = was
        self.when = when
        self.day = folder.was.name
        self.is_dir = content.is_dir()
        self.size = None if self.is_dir else content.stat().st_size
        self.id = f"{self.day}\\{content.name}"

    def restore(self, free_name):
        self.was.parent.mkdir(parents=True, exist_ok=True)
        target = free_name(self.was.parent, self.was.name)
        os.rename(self.content, target)
        _note(self.folder.content, {"out": self.content.name})
        if _remove_if_empty(self.folder.content):
            self.folder.record.unlink(missing_ok=True)
        return target


def _note(folder, line):
    with open(folder / LIST, "a", encoding="utf-8") as file:
        file.write(json.dumps(line, ensure_ascii=False) + "\n")


def _noted(folder):
    """name in the folder -> (where it was, when it was deleted)"""
    known = {}
    for line in (folder / LIST).read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
            if "out" in entry:
                known.pop(entry["out"], None)
            else:
                known[entry["in"]] = (Path(entry["was"]), datetime.fromisoformat(entry["when"]))
        except (ValueError, KeyError, TypeError):
            continue                 # a damaged line: the others still count
    return known


def _remove_if_empty(folder):
    """Remove a day's folder once only our list is left in it. If another program
    is using it this moment, it stays: the next deletion that day uses it again."""
    try:
        if any(name != LIST for name in os.listdir(folder)):
            return False
        (folder / LIST).unlink(missing_ok=True)
        folder.rmdir()
    except OSError:
        return False
    return True


def _things_in(folder):
    """What is in a day's folder."""
    known = _noted(folder.content)
    for name in os.listdir(folder.content):
        if name != LIST:
            was, when = known.get(name, (folder.was / name, folder.when))
            yield InDay(folder, folder.content / name, was, when)


def _is_day_folder(item):
    return item.is_dir and is_day(item.was.name) and (item.content / LIST).is_file()


def _loose(drive):
    """What lies directly in the bin of one drive, day folders included."""
    folder = Path(drive) / "$Recycle.Bin" / _my_folder_name()
    try:
        records = [entry.path for entry in os.scandir(folder) if entry.name.startswith("$I")]
    except OSError:                  # no bin on this drive, or an empty card reader
        return
    for record in records:
        try:
            item = Deleted(Path(record))
        except (OSError, ValueError, OverflowError, struct.error):
            continue                 # damaged, or emptied this moment
        if os.path.lexists(item.content):
            yield item


def contents():
    """Everything you deleted, newest first."""
    found = []
    for drive in os.listdrives():
        for item in _loose(drive):
            try:
                found += _things_in(item) if _is_day_folder(item) else [item]
            except OSError:
                found.append(item)
    return sorted(found, key=lambda item: item.when, reverse=True)


# Deleting -------------------------------------------------------------

class SHFILEOPSTRUCTW(ctypes.Structure):
    """The settings Windows' SHFileOperationW expects (see recycle below)."""
    _fields_ = [
        ("hwnd", ctypes.c_void_p),
        ("wFunc", ctypes.c_uint),
        ("pFrom", ctypes.c_wchar_p),
        ("pTo", ctypes.c_wchar_p),
        ("fFlags", ctypes.c_ushort),
        ("fAnyOperationsAborted", ctypes.c_int),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", ctypes.c_wchar_p),
    ]


def recycle(paths):
    """Move files/folders to the Recycle Bin (like deleting in Explorer).

    Python's own os.remove / shutil.rmtree delete permanently, so this asks
    Windows to do it instead. Returns 0 on success, an error code otherwise.
    """
    FO_DELETE = 0x0003
    FOF_SILENT = 0x0004           # no progress window
    FOF_NOCONFIRMATION = 0x0010   # we already asked y/N ourselves
    FOF_ALLOWUNDO = 0x0040        # = Recycle Bin, not permanent
    FOF_NOERRORUI = 0x0400

    op = SHFILEOPSTRUCTW()
    op.wFunc = FO_DELETE
    # The list of paths is separated by \0 and ends with an extra \0
    op.pFrom = "\0".join(str(p) for p in paths) + "\0"
    op.fFlags = FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if result == 0 and op.fAnyOperationsAborted:
        result = -1
    return result


def delete(paths, free_name, recycle):
    """Move things to today's folder in the bin. recycle(paths) is Windows' own
    way; it answers 0 or an error code, and so does this."""
    result = 0
    by_drive = {}
    for path in paths:
        by_drive.setdefault(path.drive, []).append(path)
    for drive, group in by_drive.items():
        result = _delete_on(drive, group, free_name, recycle) or result
    return result


def _delete_on(drive, paths, free_name, recycle):
    folder = None
    if len(drive) == 2:              # C: and so on; a network place has no bin
        today = date.today().isoformat()
        folder = _find_day(drive, today) or _start_day(drive, today, recycle)
    if folder is None:
        return recycle(paths)

    left = [path for path in paths if not _move_in(path, folder.content, free_name)]
    if _remove_if_empty(folder.content):
        folder.record.unlink(missing_ok=True)
    # In use, protected ...: let Windows try, or say why not
    return recycle(left) if left else 0


def _find_day(drive, day):
    return next((item for item in _loose(drive + "\\")
                 if item.was.name == day and _is_day_folder(item)), None)


def _start_day(drive, day, recycle):
    """Put a new folder for today in the bin. It goes there empty: Windows
    deletes for good what is too big for the bin, or on a drive without one."""
    home = Path.home()
    room = (home if home.drive.lower() == drive.lower() else Path(drive + "\\")) / WAITING_ROOM
    folder = room / day
    try:
        room.mkdir(exist_ok=True)
        folder.mkdir()               # fails if you put that day's folder back there yourself
        (folder / LIST).touch()
        ctypes.windll.kernel32.SetFileAttributesW(str(folder / LIST), HIDDEN)
        recycle([folder])
        if folder.exists():
            _remove_if_empty(folder)
    except OSError:
        return None
    finally:
        try:
            room.rmdir()             # unless something else is in it
        except OSError:
            pass
    return _find_day(drive, day)


def _move_in(path, folder, free_name):
    target = free_name(folder, path.name)
    try:
        # Noted first: if we are stopped in between, nothing is lost
        _note(folder, {"in": target.name, "was": str(path),
                       "when": datetime.now().isoformat(timespec="seconds")})
        os.rename(path, target)
    except OSError:
        return False
    return True


def find(items, path, when):
    """What was deleted from path at that time, or None."""
    same = [item for item in items if str(item.was).lower() == str(path).lower()
            and abs(item.when.timestamp() - when) < SAME_TIME]
    return min(same, key=lambda item: abs(item.when.timestamp() - when), default=None)


def is_day(text):
    try:
        return date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def pick(items, word):
    """What  restore <word>  means: a whole day, one exact item (its id), or the
    newest thing with that name."""
    if is_day(word):
        return [item for item in items if item.day == word]
    word = word.lower()
    return next(([item] for item in items
                 if word in (item.was.name.lower(), item.id.lower())), [])


def day_text(day):
    """2026-12-19  Yesterday"""
    then = date.fromisoformat(day)
    ago = (date.today() - then).days
    return f"{day}  {'Today' if ago == 0 else 'Yesterday' if ago == 1 else then.strftime('%A')}"


class BinView(tk.Frame):
    """The Recycle Bin tab: a folder for each day, with what you deleted in it."""

    def __init__(self, parent, app):
        super().__init__(parent, bg=theme.LIST)
        self.app = app
        self.word = ""
        self.items = []
        self.rows = {}                # row -> Deleted

        bar = tk.Frame(self, bg=theme.LIST, padx=px(8))
        bar.pack(fill="x")
        self.button = theme.IconButton(bar, "back", "Put the selected files back where they were",
                                       self.restore_selected, "Restore", look="List")
        self.button.pack(side="left")
        self.note = tk.Label(bar, bg=theme.LIST, fg=theme.MUTED, font=theme.UI_SMALL)
        self.note.pack(side="left", padx=px(8))

        self.tree = ttk.Treeview(self, columns=("time", "was", "size"), style="Bin.Treeview")
        for col, text, width, anchor in (("#0", "Name", 220, "w"), ("time", "Deleted", 80, "w"),
                                         ("was", "Was in", 190, "w"), ("size", "Size", 75, "e")):
            self.tree.heading(col, text=text, anchor=anchor)
            self.tree.column(col, width=px(width), minwidth=px(60), anchor=anchor,
                             stretch=col in ("#0", "was"))
        scroll = theme.scrollbar(self, self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        app.bind_drag(self.tree)
        self.tree.bind("<Button-3>", self.on_right_click)

    def show(self, word=None):
        """Fill the list again; with a word, only names that contain it."""
        if word is not None:
            self.word = word
        was_open = {row for row in self.tree.get_children() if self.tree.item(row, "open")}
        self.tree.delete(*self.tree.get_children())
        self.rows.clear()
        self.items = contents()
        shell_icons.new_folder_shown()
        days = {}
        for item in self.items:
            if self.word.lower() in item.was.name.lower():
                days.setdefault(item.day, []).append(item)
        for day, items in days.items():
            self.tree.insert("", "end", iid=day, text=day_text(day),
                             image=shell_icons.look_up(Path("folder"), True)[0],
                             open=bool(self.word) or day in was_open,
                             values=("", self.app.count_text(len(items)),
                                     self.app.size_text(sum(item.size or 0 for item in items))))
            for item in items:
                row = self.tree.insert(
                    day, "end", text=item.was.name,
                    image=shell_icons.look_up(Path(item.was.name), item.is_dir)[0],
                    values=(item.when.strftime("%#I:%M %p"), item.was.parent,
                            "" if item.is_dir else self.app.size_text(item.size)))
                self.rows[row] = item
        count = self.app.count_text(len(self.rows))
        self.note.configure(text=f"{count} with '{self.word}' in the name" if self.word
                            else f"{count}, by the day you deleted them")
        self.on_select()

    def on_select(self, _event=None):
        self.button.set_enabled(bool(self.tree.selection()))
        if self.tree.selection():
            self.app.drop_selection()

    def on_right_click(self, event):
        row = self.tree.identify_row(event.y)
        if not row:
            return
        if row not in self.tree.selection():
            self.tree.selection_set(row)
        menu = tk.Menu(self.tree, tearoff=0)
        menu.add_command(label="Restore", command=self.restore_selected)
        menu.tk_popup(event.x_root, event.y_root)

    def restore_selected(self):
        """Like every button: types the command that does it."""
        words = []
        for row in self.tree.selection():
            item = self.rows.get(row)
            if item is None and not self.word:           # a whole day
                words.append(row)
            elif item is None:                           # only what is shown of it
                words += [self.word_for(self.rows[child]) for child in self.tree.get_children(row)
                          if child not in self.tree.selection()]
            elif self.word or self.tree.parent(row) not in self.tree.selection():
                words.append(self.word_for(item))
        if words:
            self.app.run_in_terminal("restore " + " ".join(f'"{w}"' if " " in w else w
                                                           for w in words))

    def word_for(self, item):
        """Its name, or its id when the name could mean another one."""
        name = item.was.name
        same = [other for other in self.items if other.was.name.lower() == name.lower()]
        plain = len(same) == 1 and not is_day(name) and name != "@" and "$sel" not in name.lower()
        return name if plain else item.id
