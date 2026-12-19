"""The address bar:  C: › Users › Desktop.  Click a part to go there, or the
empty space to type a path."""

import tkinter as tk
from pathlib import Path
from tkinter import font, ttk

import theme
from theme import px


def text_field(parent, **options):
    """A rounded box with a text entry in it. Returns (box, entry)."""
    box = ttk.Frame(parent, style="Field.TFrame", padding=(px(8), px(5)))
    entry = tk.Entry(box, bg=theme.FIELD, fg=theme.TEXT, insertbackground=theme.TEXT,
                     font=theme.UI, relief="flat", bd=0, highlightthickness=0, **options)
    entry.bind("<FocusIn>", lambda e: box.state(["focus"]))
    entry.bind("<FocusOut>", lambda e: box.state(["!focus"]))
    return box, entry


class AddressBar:

    def __init__(self, parent, path_var, on_enter, on_click):
        """on_enter(event) after typing a path, on_click(folder) for a part."""
        self.on_click = on_click
        self.path_var = path_var
        self.path = None
        self.font = font.Font(font=theme.UI)
        self.box, self.entry = text_field(parent, textvariable=path_var)
        self.parts = tk.Frame(self.box, bg=theme.FIELD, cursor="xterm")
        self.parts.pack(fill="both", expand=True)

        def entered(event):
            self.show_parts()
            on_enter(event)

        self.entry.bind("<Return>", entered)
        self.entry.bind("<Escape>", lambda e: self.show_parts())
        self.entry.bind("<FocusOut>", lambda e: self.show_parts(), add="+")
        self.parts.bind("<Button-1>", lambda e: self.edit())
        self.parts.bind("<Configure>", lambda e: self.draw())

    def show(self, path):
        self.path_var.set(str(path))
        if path != self.path:
            self.path = path
            self.draw()

    def edit(self):
        self.path_var.set(str(self.path))
        self.parts.pack_forget()
        self.entry.pack(fill="both", expand=True)
        self.entry.focus_set()
        self.entry.selection_range(0, "end")
        self.entry.icursor("end")

    def show_parts(self):
        self.entry.pack_forget()
        self.parts.pack(fill="both", expand=True)

    def draw(self):
        for old in self.parts.winfo_children():
            old.destroy()
        if self.path is None:
            return
        folders = [*reversed(self.path.parents), self.path]
        names = [folder.name or str(folder).rstrip("\\") for folder in folders]
        # A long path loses its first parts; the last one is always shown
        room = self.parts.winfo_width() - px(50)
        first = len(names) - 1
        used = self.font.measure(names[first]) + px(24)
        while first > 0 and used + self.font.measure(names[first - 1]) + px(24) <= room:
            first -= 1
            used += self.font.measure(names[first]) + px(24)

        self.label(image=theme.row_icon("pc", theme.ACCENT))
        if first > 0:
            self.label(text="…")
        for name, folder in zip(names[first:], folders[first:]):
            self.label(text="›", fg=theme.MUTED)
            part = self.label(text=name, cursor="hand2")
            part.folder = folder      # files can be dropped on it (move_drag.py)
            part.bind("<Enter>", lambda e: e.widget.configure(bg=theme.HOVER))
            part.bind("<Leave>", lambda e: e.widget.configure(bg=theme.FIELD))
            part.bind("<Button-1>", lambda e, folder=folder: self.clicked(folder))

    def label(self, **options):
        look = {"bg": theme.FIELD, "fg": theme.TEXT, "font": theme.UI, "bd": 0,
                "padx": px(4), "pady": 0} | options
        label = tk.Label(self.parts, **look)
        label.pack(side="left")
        if "cursor" not in options:
            label.bind("<Button-1>", lambda e: self.edit())
        return label

    def clicked(self, folder: Path):
        if folder != self.path:
            self.on_click(folder)


class SearchBox:
    """Search box with a grey hint. on_search(text) when Enter is pressed."""

    def __init__(self, parent, on_search):
        self.box, self.entry = text_field(parent, width=24)
        tk.Label(self.box, image=theme.row_icon("search", theme.MUTED), bg=theme.FIELD,
                 bd=0).pack(side="right")
        self.entry.pack(side="left", fill="x", expand=True)
        self.hint = tk.Label(self.box, bg=theme.FIELD, fg=theme.MUTED, font=theme.UI, bd=0,
                             padx=0, pady=0, anchor="w", cursor="xterm")
        self.hint.bind("<Button-1>", lambda e: self.entry.focus_set())

        def search(_event):
            text = self.entry.get().strip()
            if text:
                on_search(text)

        self.entry.bind("<Return>", search)
        self.entry.bind("<FocusIn>", lambda e: self.hint.place_forget(), add="+")
        self.entry.bind("<FocusOut>", lambda e: self.show_hint(), add="+")
        self.show_hint()

    def show_hint(self, folder=None):
        if folder is not None:
            self.hint.configure(text=f"Search {folder}")
        if not self.entry.get() and self.entry.focus_displayof() is not self.entry:
            self.hint.place(in_=self.entry, x=0, y=0, relwidth=1, relheight=1)
