"""Drag a file or folder onto another folder inside project8: it is moved
there, with mv in the terminal. Out of a snapshot it is copied, with cp.

A folder can be a row in a file list, a folder in the sidebar, or a part of the
address bar (that is how something goes up: C: > Users > ...). While the mouse
is over project8 this is all done with Tk. When it reaches another program, or
a web page, Windows takes over (file_drag.py) and the file is copied there.
"""

import ctypes
import tkinter as tk
from ctypes import wintypes
from pathlib import Path

import theme
from theme import px

TICK = 30                             # ms between two looks at the mouse
TARGET = "#1E6B45"                    # behind the folder that will get it
TOP_WINDOW = 2
LINUX = Path(r"\\wsl.localhost")      # only a list of Linux systems, not a folder

user32 = ctypes.WinDLL("user32")
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND


class MoveDrag:
    """One drag, from the first movement until drop() or cancel()."""

    def __init__(self, app, path, on_leave, copy=False):
        """on_leave() is called when the mouse reaches another program.
        copy: it comes out of a snapshot, so it is copied, and can also go
        into the folder of the file list itself."""
        self.app = app
        self.root = app.root
        self.path = path
        self.on_leave = on_leave
        self.copy = copy
        self.spot = None              # (widget, row) under the mouse
        self.folder = None            # the folder there, if it can go in
        self.unmark = None            # puts the colour of the marked folder back
        self.ticks = 0
        self.job = None

        self.tip = tk.Toplevel(self.root)
        self.tip.overrideredirect(True)
        self.tip.attributes("-topmost", True)
        self.label = tk.Label(self.tip, bg="#3A3A3A", fg="#FFFFFF", font=theme.UI_SMALL,
                              padx=px(8), pady=px(4))
        self.label.pack()
        self.tick()

    def tick(self):
        x, y = self.root.winfo_pointerxy()
        if self.outside(x, y):
            self.cancel()
            self.on_leave()
            return
        self.look(x, y)
        self.scroll(y)
        self.show_tip(x, y)
        self.job = self.root.after(TICK, self.tick)

    def widget_at(self, x, y):
        try:
            return self.root.winfo_containing(x, y)
        except KeyError:              # a part of Tk's own that tkinter doesn't know
            return self.root

    def outside(self, x, y):
        """Over another program or a web page? The title bar is still ours."""
        if self.widget_at(x, y) is not None:
            return False
        ours = user32.GetAncestor(self.root.winfo_id(), TOP_WINDOW)
        return user32.WindowFromPoint(wintypes.POINT(x, y)) != ours

    # Which folder is under the mouse ----------------------------------

    def look(self, x, y):
        widget = self.widget_at(x, y)
        row = ""
        if self.is_list(widget):
            row = widget.identify_row(y - widget.winfo_rooty())
        if (widget, row) == self.spot:
            return
        self.forget_mark()
        self.spot = (widget, row)
        folder = self.folder_of(widget, row)
        if folder is not None and self.can_go_in(folder):
            self.folder = folder
            self.mark(widget, row)

    def is_list(self, widget):
        """The sidebar or a list of files (not the Recycle Bin or Changes)."""
        return widget is self.app.side or (
            widget is not None and widget.winfo_class() == "Treeview"
            and str(widget.cget("style")) == "Files.Treeview")

    def folder_of(self, widget, row):
        if widget is self.app.side:
            return self.app.side_paths.get(row)
        if self.copy and widget is self.app.tree and not (row and Path(row).is_dir()):
            return self.app.current_path
        if row:
            return Path(row)
        return getattr(widget, "folder", None)       # a part of the address bar

    def can_go_in(self, folder):
        return (folder not in (self.path.parent, LINUX)
                and not folder.is_relative_to(self.path) and folder.is_dir())

    def mark(self, widget, row):
        if widget is self.app.tree and self.folder == self.app.current_path:
            return                    # the whole list: the text at the mouse says it
        if row:
            tags = widget.item(row, "tags")
            widget.tag_configure("target", background=TARGET, foreground="#FFFFFF")
            widget.item(row, tags=("target",))

            def unmark():
                if widget.exists(row):               # the list may have been reloaded
                    widget.item(row, tags=tags)
        else:
            colour = theme.FIELD
            widget.configure(bg=TARGET)

            def unmark():
                widget.configure(bg=colour)
        self.unmark = unmark

    def forget_mark(self):
        self.folder = self.spot = None
        if self.unmark is not None:
            try:
                self.unmark()
            except tk.TclError:       # the tab or address bar was drawn again
                pass
            self.unmark = None

    # What you see -----------------------------------------------------

    def scroll(self, y):
        """Near the top or bottom of a list: scroll it."""
        self.ticks += 1
        widget = self.spot[0] if self.spot else None
        if self.ticks % 3 or not self.is_list(widget):
            return
        y -= widget.winfo_rooty()
        heading = 0 if widget is self.app.side else px(28)
        if y < heading + px(12):
            widget.yview_scroll(-1, "units")
        elif y > widget.winfo_height() - px(20):
            widget.yview_scroll(1, "units")

    def show_tip(self, x, y):
        name = self.path.name
        if self.folder is not None:
            name = f"{'Copy' if self.copy else 'Move'} {name} to {self.folder.name or self.folder}"
        self.label.configure(text=name)
        # Beside the mouse, never under it
        width, height = self.label.winfo_reqwidth(), self.label.winfo_reqheight()
        left, top = x + px(14), y + px(18)
        if left + width > self.root.winfo_rootx() + self.root.winfo_width():
            left = x - px(8) - width
        if top + height > self.root.winfo_rooty() + self.root.winfo_height():
            top = y - px(8) - height
        self.tip.geometry(f"+{left}+{top}")

    # The end ----------------------------------------------------------

    def drop(self, x, y):
        """The button was let go: returns the folder, or None."""
        self.look(x, y)
        folder = self.folder
        self.cancel()
        return folder

    def cancel(self):
        if self.job is not None:
            self.root.after_cancel(self.job)
            self.job = None
        self.forget_mark()
        self.tip.destroy()
