"""The Snapshots tab: files as they were before a command, next to how they are now.

    top       the steps, newest first, with their files. Double-click one to
              walk through the whole folder (snapshot_folder.py)
    bottom    BEFORE and NOW of the selected file. Red lines are gone since then,
              green lines are new

Ctrl+C copies the selected old files, Ctrl+V in the file list puts them there.
What is kept, and where, is in snapshots.py."""

import difflib
import tkinter as tk
from datetime import datetime
from tkinter import ttk

import shell_icons
import theme
from snapshots import ALL, BIGGEST
from theme import px
from unix_commands import decode

KINDS = {"removed": "Removed", "changed": "Changed", "added": "New", "moved": "Moved"}
LINES = 3000                      # compared at most
WIDEST = 500                      # characters shown of a line
AT_ONCE = 200                     # files whose state now is looked up when a step opens
RED, GREEN, EMPTY = "#4A1F24", "#1D3B29", "#171717"
HINT = "Select a file to compare it. Ctrl+C copies the old version, Ctrl+V in the file list pastes it."


def as_lines(data):
    """Text as lines, or None if it isn't text."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):     # what > in PowerShell makes
        return data.decode("utf-16", "replace").splitlines()
    if b"\0" in data[:8192]:
        return None
    return decode(data).splitlines()


def side_by_side(before, now):
    """Two lists of (line, tag) of the same length: equal lines are next to
    each other, and a line without a partner has an empty one."""
    left, right = [], []
    for what, a, b, c, d in difflib.SequenceMatcher(None, before, now).get_opcodes():
        for i in range(max(b - a, d - c)):
            for side, lines, start, end, tag in ((left, before, a, b, "old"),
                                                 (right, now, c, d, "new")):
                if start + i < end:
                    side.append((lines[start + i], "" if what == "equal" else tag))
                else:
                    side.append(("", "empty"))
    return left, right


class Compare(tk.Frame):
    """Two versions of a file, side by side."""

    def __init__(self, parent):
        super().__init__(parent, bg=theme.LIST)
        self.rowconfigure(1, weight=1)
        self.columnconfigure((0, 1), weight=1, uniform="half")
        self.titles, self.texts = [], []
        for column, (title, colour) in enumerate((("BEFORE", RED), ("NOW", GREEN))):
            label = tk.Label(self, text=title, bg=theme.LIST, fg=theme.MUTED,
                             font=theme.UI_SMALL, anchor="w", padx=px(8))
            label.grid(row=0, column=column, sticky="ew")
            text = tk.Text(self, bg=theme.TERM, fg=theme.TERM_TEXT, font=theme.MONO, width=10,
                           height=4, wrap="none", bd=0, highlightthickness=0, padx=px(8),
                           selectbackground=theme.TERM_SELECT, state="disabled")
            text.grid(row=1, column=column, sticky="nsew", padx=(0, px(2)))
            text.tag_configure("old", background=colour)
            text.tag_configure("new", background=colour)
            text.tag_configure("empty", background=EMPTY)
            text.tag_configure("note", foreground=theme.TERM_MUTED, font=theme.UI)
            text.tag_raise("sel")
            text.configure(yscrollcommand=lambda *at, n=column: self.scrolled(n, "y", *at),
                           xscrollcommand=lambda *at, n=column: self.scrolled(n, "x", *at))
            self.titles.append(label)
            self.texts.append(text)
        self.scroll = theme.scrollbar(self, self.scroll_both)
        self.scroll.grid(row=1, column=2, sticky="ns")

    def scroll_both(self, *args):
        for text in self.texts:
            text.yview(*args)

    def scrolled(self, number, way, first, last):
        """Both sides always show the same lines."""
        other = self.texts[1 - number]
        view = other.yview if way == "y" else other.xview
        if abs(view()[0] - float(first)) > 0.0001:
            view("moveto", first)
        if way == "y":
            self.scroll.set(first, last)

    def show(self, before, why, now, why_now, *titles_and_size):
        """before and now: bytes, or None with the reason why."""
        *titles, size_text = titles_and_size
        sides = []
        for data, reason in ((before, why), (now, why_now)):
            lines = None if data is None else as_lines(data)
            if data is not None and lines is None:
                reason = f"Not text: {size_text(len(data))}"
            sides.append((lines, reason))
        (old, why), (new, why_now) = sides
        if old is not None and new is not None:
            if old == new and before != now:
                titles = (titles[0], titles[1] + " (only line ends or encoding)")
            left, right = side_by_side(old[:LINES], new[:LINES])
            if max(len(old), len(new)) > LINES:
                for side in (left, right):
                    side.append((f"Only the first {LINES} lines are compared.", "note"))
        else:
            left = [(line, "") for line in old[:LINES]] if old is not None else [(why, "note")]
            right = [(line, "") for line in new[:LINES]] if new is not None else [(why_now, "note")]
        self.fill(left, right, *titles)

    def fill(self, left, right, *titles):
        for text, label, lines, title in zip(self.texts, self.titles, (left, right), titles):
            label.configure(text=title)
            text.configure(state="normal")
            text.delete("1.0", "end")
            parts = []
            for line, tag in lines:
                shown = line if len(line) <= WIDEST else line[:WIDEST] + " ..."
                parts += [shown + "\n", tag]
            if parts:
                text.insert("end", *parts)
            text.configure(state="disabled")
        self.show_first_difference()

    def show_first_difference(self):
        places = [found[0] for text in self.texts for tag in ("old", "new", "empty")
                  if (found := text.tag_nextrange(tag, "1.0"))]
        if places:
            line = min(int(str(place).split(".", maxsplit=1)[0]) for place in places)
            for text in self.texts:
                text.yview(max(line - 3, 0))


class SnapshotView(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=theme.LIST)
        self.app = app
        self.snapshots = app.changes.snapshots
        self.rows = {}                # row -> (step, entry or None for the step itself)
        self.looked_up = set()        # rows of steps whose files say how they are now
        self.version = None
        self.only_bookmarks = False
        self.naming = None            # the step whose name is in the box

        self.build_bar()
        parts = tk.PanedWindow(self, orient="vertical", bg=theme.LINE, bd=0, sashwidth=px(4))
        parts.pack(fill="both", expand=True)
        self.tree = self.build_list(parts)
        self.compare_pane = Compare(parts)
        parts.add(self.compare_pane, stretch="always", minsize=px(80), height=px(200))
        self.titles, self.texts = self.compare_pane.titles, self.compare_pane.texts
        self.poll()

    # Parts --------------------------------------------------------------

    def build_bar(self):
        bar = tk.Frame(self, bg=theme.LIST, padx=px(8), pady=px(4))
        bar.pack(fill="x")

        def button(icon, tip, command, label):
            made = theme.IconButton(bar, icon, tip, command, label, look="List")
            made.pack(side="left", padx=(0, px(4)))
            return made
        self.open_button = button("open", "Walk through the folder as it was (double-click)",
                                  self.open_folder, "Open")
        self.copy_button = button("copy", "Copy the old version (Ctrl+C). Then paste it anywhere",
                                  self.copy, "Copy old")
        self.star = button("star", "Keep this step for good", self.toggle_bookmark, "Bookmark")
        self.name = tk.Entry(bar, bg=theme.FIELD, fg=theme.TEXT, insertbackground=theme.TEXT,
                             font=theme.UI_SMALL, relief="flat", width=18)
        self.name.bind("<Return>", self.name_entered)
        self.name.bind("<FocusOut>", self.name_entered)
        self.filter = button("view", "Show only steps with a bookmark", self.toggle_filter,
                             "Bookmarks only")
        self.note = tk.Label(self, bg=theme.LIST, fg=theme.MUTED, font=theme.UI_SMALL,
                             anchor="w", justify="left", padx=px(12))
        self.note.pack(fill="x")
        self.note.bind("<Configure>",
                       lambda e: self.note.configure(wraplength=e.width - px(24)))

    def build_list(self, parts):
        frame = tk.Frame(parts, bg=theme.LIST)
        parts.add(frame, stretch="always", minsize=px(80), height=px(170))
        tree = ttk.Treeview(frame, columns=("what", "now"), style="Bin.Treeview", height=4)
        for col, text, width in (("#0", "Step / file", 240), ("what", "What happened", 130),
                                 ("now", "Compared with now", 170)):
            tree.heading(col, text=text, anchor="w")
            tree.column(col, width=px(width), minwidth=px(60), anchor="w")
        tree.tag_configure("faint", foreground=theme.FAINT)
        scroll = theme.scrollbar(frame, tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        tree.bind("<<TreeviewSelect>>", self.on_select)
        tree.bind("<<TreeviewOpen>>", lambda e: self.look_up(tree.focus()))
        for key in ("<Control-c>", "<Control-C>"):       # C with Shift or Caps Lock
            tree.bind(key, self.copy)
        self.app.bind_drag(tree)
        tree.bind("<Double-1>", self.open_folder)
        return tree

    # The list -----------------------------------------------------------

    def poll(self):
        """Steps are saved in the background: show them once they are."""
        if self.version != self.snapshots.version:
            self.show()
        self.job = self.after(300, self.poll)

    def destroy(self):
        self.after_cancel(self.job)
        self.naming = None            # leaving the name box saves nothing now
        super().destroy()

    def show(self):
        """Fill the list again, newest step first."""
        self.version = self.snapshots.version
        was_open = {row for row in self.tree.get_children() if self.tree.item(row, "open")}
        selected = self.tree.selection()
        at = self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        self.rows.clear()
        self.looked_up.clear()
        shell_icons.new_folder_shown()
        with self.snapshots.lock:
            steps = [step for step in reversed(self.snapshots.steps)
                     if step.bookmark is not None or not self.only_bookmarks]
        for step in steps:
            self.add_step(step)
        for row in was_open:
            if self.tree.exists(row):
                self.tree.item(row, open=True)
                self.look_up(row)
        self.tree.selection_set([row for row in selected if self.tree.exists(row)])
        self.tree.yview_moveto(at)
        self.on_select()

    def add_step(self, step):
        row = str(step.number)
        day = datetime.fromtimestamp(step.when)
        time_text = day.strftime("%H:%M" if day.date() == datetime.now().date() else "%d %b %H:%M")
        text = f"{step.number}  {step.line}" if step.number > 0 else step.line
        if step.bookmark is not None:
            text = f"\u2605 {step.bookmark}  ({text})" if step.bookmark else f"\u2605 {text}"
        self.tree.insert("", "end", iid=row, text=text, values=(
            self.app.count_text(len(step.entries) + step.more), time_text))
        self.rows[row] = (step, None)
        for number, entry in enumerate(step.entries):
            what = KINDS[entry.kind]
            kept = entry.content is not None
            if not kept and entry.kind != "added" and not entry.is_dir:
                what += ", not kept"
            child = f"{row}/{number}"
            self.tree.insert(row, "end", iid=child, text=step.shown(entry.path),
                             image=shell_icons.look_up(entry.path, entry.is_dir)[0],
                             values=(what, ""), tags=() if kept else ("faint",))
            self.rows[child] = (step, entry)
        if step.more:
            child = f"{row}/more"
            self.tree.insert(row, "end", iid=child, tags=("faint",),
                             text=f"{step.more} more files, not kept")
            self.rows[child] = (step, None)

    def look_up(self, row):
        """Say how the files of this step are now."""
        if row not in self.rows or "/" in row or row in self.looked_up:
            return
        self.looked_up.add(row)
        for child in self.tree.get_children(row)[:AT_ONCE]:
            self.tell_now(child)

    def tell_now(self, row):
        step, entry = self.rows[row]
        if entry is None:
            return None
        status, place = self.snapshots.now(step, entry)
        self.tree.set(row, "now", status)
        return status, place

    def on_select(self, _event=None):
        rows = [row for row in self.tree.selection() if row in self.rows]
        chosen = self.chosen()
        self.copy_button.set_enabled(any(self.has_content(*pair) for pair in chosen))
        steps = {self.rows[row][0].number: self.rows[row][0] for row in rows}
        step = next(iter(steps.values())) if len(steps) == 1 else None
        self.open_button.set_enabled(step is not None and step.after is not None)
        self.show_star(step)
        self.tell(self.about(chosen))
        if rows:
            self.app.drop_selection()
        if len(rows) == 1 and self.rows[rows[0]][1] is not None:
            self.compare(rows[0])
        else:
            self.compare_pane.fill([], [], "BEFORE", "NOW")

    def about(self, chosen):
        if self.snapshots.problem:
            return self.snapshots.problem
        if not self.snapshots.steps:
            return "Nothing yet. Once a command changes a file, its old version is here."
        if self.only_bookmarks and not self.rows:
            return "No bookmarks yet. Select a step and click Bookmark."
        if len(chosen) == 1 and chosen[0][1] is None:
            if chosen[0][0].after is None:
                return ("This step is from before project8 kept whole folders, so it can't be"
                        " opened. Ctrl+C copies its old files.")
            return ("Double-click to open the folder as it was. Ctrl+C copies only the old files"
                    " of this step, in a folder.")
        return f"{HINT} Using {self.app.size_text(self.snapshots.space())}."

    def tell(self, text):
        self.note.configure(text=text)

    def chosen(self):
        """[(step, entry or None)]; a selected step stands for all its files."""
        rows = [row for row in self.tree.selection() if row in self.rows]
        return [self.rows[row] for row in rows
                if "/" not in row or (row.split("/")[0] not in rows and self.rows[row][1])]

    @staticmethod
    def has_content(step, entry):
        return any(one.content for one in (step.entries if entry is None else [entry]))

    def open_folder(self, event=None):
        """Double-click or Open: the whole folder, in a tab of its own."""
        if event is not None and "indicator" in self.tree.identify_element(event.x, event.y):
            return None               # the small arrow
        step = self.selected_step()
        if step is not None and step.after is not None:
            rows = [row for row in self.tree.selection() if "/" in row]
            self.app.open_snapshot(step, self.rows[rows[0]][1] if len(rows) == 1 else None)
        return "break"

    # Copying ------------------------------------------------------------

    def copy(self, _event=None):
        chosen = [pair for pair in self.chosen() if self.has_content(*pair)]
        if not chosen:
            self.tell("Nothing to copy: the old content of that wasn't kept.")
            return "break"
        try:
            paths = self.snapshots.copies(chosen)
        except OSError as err:
            self.tell(f"Could not make the copy: {err.strerror or err}")
            return "break"
        if not paths:
            self.tell("The kept content is damaged or gone.")
        elif self.app.file_clipboard.put(paths, False):
            self.tell(f"Copied {self.app.count_text(len(paths))}."
                      " Ctrl+V in the file list pastes; nothing there is replaced.")
            self.app.update_toolbar()
        else:
            self.tell("Another program is using the clipboard. Try again.")
        return "break"

    # Bookmarks ----------------------------------------------------------

    def show_star(self, step):
        """The star and the name box, for the selected step."""
        self.star.set_enabled(step is not None)
        marked = step is not None and step.bookmark is not None
        self.star.set_icon("star_full" if marked else "star",
                           "Take the bookmark away" if marked else "Keep this step for good")
        if marked:
            if self.naming is not step:
                self.name.delete(0, "end")
                self.name.insert(0, step.bookmark)
            self.name.pack(side="left", padx=(0, px(4)), after=self.star)
        else:
            self.name.pack_forget()
        self.naming = step if marked else None

    def selected_step(self):
        steps = {self.rows[row][0].number: self.rows[row][0]
                 for row in self.tree.selection() if row in self.rows}
        return next(iter(steps.values())) if len(steps) == 1 else None

    def mark(self, step, name):
        try:
            self.snapshots.set_bookmark(step, name)
        except OSError as err:
            self.tell(f"Could not save the bookmark: {err.strerror or err}")
            return
        self.show()
        if self.snapshots.space(bookmarks_only=True) > 0.8 * ALL:
            self.tell("Bookmarks fill most of the 500 MB. Take some away to keep more steps.")

    def toggle_bookmark(self):
        step = self.selected_step()
        if step is None:
            return
        self.mark(step, "" if step.bookmark is None else None)
        if step.bookmark is not None:
            self.name.focus_set()     # a name is optional

    def name_entered(self, event):
        step = self.naming
        name = self.name.get().strip() if step else ""
        if step is not None and step.bookmark is not None and name != step.bookmark:
            self.mark(step, name)
        if event.keysym == "Return":
            self.tree.focus_set()
        return "break"

    def toggle_filter(self):
        self.only_bookmarks = not self.only_bookmarks
        self.filter.face.configure(text="Show all" if self.only_bookmarks else "Bookmarks only")
        self.show()

    # BEFORE and NOW -----------------------------------------------------

    def compare(self, row):
        step, entry = self.rows[row]
        status, place = self.tell_now(row)
        titles = (step.label().upper() if step.number > 0 else "BEFORE",
                  f"NOW: {status}" if place else "NOW: gone")
        if entry.is_dir or entry.kind == "added":
            before = None
            why = "A folder" if entry.is_dir else "This file did not exist before this step."
        else:
            before = self.snapshots.read(entry)
            why = "Not kept: over 5 MB, or it could not be read in time."
        now, why_now = None, "It is not there any more."
        if place is not None:
            why_now = "A folder"
            if place.is_file():
                try:
                    now = place.read_bytes() if place.stat().st_size <= BIGGEST else None
                    why_now = "Too big to show (over 5 MB)."
                except OSError as err:
                    why_now = str(err.strerror or err)
        self.compare_pane.show(before, why, now, why_now, *titles, self.app.size_text)
