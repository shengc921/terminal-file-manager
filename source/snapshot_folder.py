"""A tab with the folder of a snapshot, to walk through like the file list.

Green is new, yellow changed or renamed, red removed by the command. Drag a file
to the file list, or use Ctrl+C and Ctrl+V: that puts a copy there.

"Open terminal" makes a copy of the folder to work in, with a terminal that goes
with this tab like the others go with the file list. From then on the tab
shows that copy, compared with the old folder, also when you type  compare .
"Save as new snapshot" keeps it (old_folder.py)."""

import os
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import shell_icons
import theme
from old_folder import OldFolder, Workspace
from snapshot_tab import Compare
from snapshots import BIGGEST
from theme import px

COLOURS = {"added": "#1D3B29", "changed": "#4A421D", "moved": "#4A421D", "removed": "#4A1F24"}
WORDS = {"added": "New", "changed": "Changed", "moved": "Renamed", "removed": "Removed",
         "inside": "Changes inside"}
COLUMNS = (("#0", "Name", 220, "w"), ("state", "In this step", 120, "w"),
           ("modified", "Date modified", 140, "w"), ("type", "Type", 125, "w"),
           ("size", "Size", 75, "e"))
MOST_LINES = 100                  # that compare prints
LOOK_AGAIN = 1000                 # ms between two looks at the copy


class FolderView(tk.Frame):
    def __init__(self, parent, app, step):
        super().__init__(parent, bg=theme.LIST)
        self.app = app
        self.step = step
        self.snapshots = app.changes.snapshots
        # A command that only made files has nothing to show before it
        only_new = all(entry.kind in ("added", "moved") for entry in step.entries)
        self.old = OldFolder(self.snapshots, step, step.number < 0 or only_new)
        self.at = ""                  # the folder being shown, inside the snapshot
        self.rows = {}                # row (the path in the snapshot) -> File
        self.work = None              # the Workspace, once a terminal was opened
        self.pane = None              # that terminal
        self.files = {}               # work: what is in it, when last looked
        self.followed = None          # work: the folder its terminal was in
        self.waiting = False          # work: it is still being filled
        self.job = None

        self.build_bar()
        self.parts = tk.PanedWindow(self, orient="vertical", bg=theme.LINE, bd=0,
                                    sashwidth=px(4))
        self.parts.pack(fill="both", expand=True)
        self.tree = self.build_list()
        self.compare = Compare(self.parts)
        self.parts.add(self.compare, stretch="always", minsize=px(80), height=px(170), hide=True)
        self.show()

    def build_bar(self):
        bar = tk.Frame(self, bg=theme.LIST, padx=px(8), pady=px(4))
        bar.pack(fill="x")

        def button(icon, tip, command, label=""):
            made = theme.IconButton(bar, icon, tip, command, label, look="List")
            made.pack(side="left", padx=(0, px(4)))
            return made
        self.up = button("up", "Up one folder (Backspace)", self.go_up)
        self.sides = [theme.TabButton(bar, text, lambda after=after: self.set_side(after))
                      for after, text in ((False, "Before"), (True, "After"))]
        if self.step.number > 0:
            for side in self.sides:
                side.pack(side="left", padx=(0, px(4)))
        self.copy_button = button("copy", "Copy (Ctrl+C). Then paste it in the file list",
                                  self.copy, "Copy")
        self.terminal_button = button("process", "Work in a copy of this folder",
                                      self.open_terminal, "Open terminal")
        self.name = tk.Entry(bar, bg=theme.FIELD, fg=theme.TEXT, insertbackground=theme.TEXT,
                             font=theme.UI_SMALL, relief="flat", width=18)
        self.name.bind("<Return>", lambda e: self.save())
        self.save_button = theme.IconButton(bar, "star", "Keep this copy as a snapshot of its own."
                                            " The old one stays as it is", self.save,
                                            "Save as new snapshot", look="List")
        self.note = tk.Label(self, bg=theme.LIST, fg=theme.MUTED, font=theme.UI_SMALL,
                             anchor="w", justify="left", padx=px(12))
        self.note.pack(fill="x")
        self.note.bind("<Configure>",
                       lambda e: self.note.configure(wraplength=e.width - px(24)))

    def build_list(self):
        frame = tk.Frame(self.parts, bg=theme.LIST)
        self.parts.add(frame, stretch="always", minsize=px(80))
        tree = ttk.Treeview(frame, columns=[col for col, *_ in COLUMNS[1:]],
                            style="Bin.Treeview", height=4)
        for col, text, width, anchor in COLUMNS:
            tree.heading(col, text=text, anchor=anchor)
            tree.column(col, width=px(width), minwidth=px(60), anchor=anchor, stretch=col == "#0")
        for what, colour in COLOURS.items():
            tree.tag_configure(what, background=colour)
        tree.tag_configure("inside", foreground="#E8D48A")
        tree.tag_configure("faint", foreground=theme.FAINT)
        tree.tag_configure("match", background="#5A4A00")
        tree.tag_configure("doomed", background="#5A1D1D", foreground="#FFB3AD")
        scroll = theme.scrollbar(frame, tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        self.app.bind_drag(tree, files=True)
        tree.dragged = self.dragged              # GUI-interface asks this for the files
        tree.bind("<<TreeviewSelect>>", self.on_select)
        tree.bind("<Double-1>", self.on_double_click)
        tree.bind("<Return>", self.on_double_click)
        tree.bind("<BackSpace>", lambda e: self.go_up())
        for key in ("<Control-c>", "<Control-C>"):
            tree.bind(key, self.copy)
        return tree

    def tell(self, text):
        self.note.configure(text=text)

    # The list -----------------------------------------------------------

    def title(self):
        return self.step.bookmark or "Snapshot" if self.step.number < 0 else f"Step {self.step.number}"

    def set_side(self, after):
        if self.work is None and after != self.old.after:
            self.old = OldFolder(self.snapshots, self.step, after)
            if self.at and self.at not in self.old.files:
                self.at = ""
            self.show()

    def content_of_folder(self):
        """[(name, path, File, what happened to it, can it be read?)]"""
        if self.work is None:
            return [(name, path, file, self.old.change_in(path),
                     file.kind != "file" or self.old.source(path) is not None)
                    for name, path, file in self.old.inside(self.at)]
        changed = self.work.compared(self.files)
        # What you removed is listed too, in red
        gone = {path: self.old.files[path] for path, what in changed.items()
                if what == "removed" and path not in self.files}
        found = [(os.path.basename(path), path, file, self.state_of(path, changed), True)
                 for path, file in {**self.files, **gone}.items()
                 if os.path.dirname(path) == self.at]
        return sorted(found, key=lambda one: (one[2].kind == "file", one[0].lower()))

    @staticmethod
    def state_of(path, changed):
        what = changed.get(path)
        if what is None and any(one.startswith(path + "\\") for one in changed):
            return "inside"
        return what

    def show_changes(self, place=None):
        """The command  compare : show this tab, and return what to print. place:
        only this file, next to how it was."""
        self.files = self.work.now()
        self.app.show_view(self)
        changed = self.work.compared(self.files)
        if place is not None:
            path = (str(place.relative_to(self.work.folder))
                    if place.is_relative_to(self.work.folder) else "")
            if path not in self.files and path not in changed:
                raise ValueError(f"there is no {place.name} here or in the snapshot")
            self.go_to(os.path.dirname(path), path)
            return [f"{WORDS.get(changed.get(path), 'Not changed')}: {path}"]
        self.leave_removed()
        self.show()
        # Of a removed or new folder one line is enough
        tops = [path for path, what in changed.items()
                if changed.get(os.path.dirname(path)) != what or what not in ("added", "removed")]
        lines = [f"  {WORDS[changed[path]]:<9}" + (f"{self.work.renamed[path]} -> " if
                 path in self.work.renamed else "") + path
                 for path in sorted(tops, key=lambda one: (changed[one], one.lower()))]
        if len(lines) > MOST_LINES:
            lines[MOST_LINES:] = [f"  ... and {len(lines) - MOST_LINES} more"]
        if self.work.missing:
            left = ", ".join(sorted(self.work.missing)[:10])
            more = ", ..." if len(self.work.missing) > 10 else ""
            lines.append(f"Not in this copy (over 5 MB, or not kept): {left}{more}")
        if not changed:
            return [f"Nothing changed since you opened {self.title()}.", *lines]
        return [f"Changed since you opened {self.title()}:", *lines]

    def show(self):
        """Fill the list with the folder self.at."""
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        self.rows.clear()
        shell_icons.new_folder_shown()
        unreadable = 0
        for name, path, file, what, readable in self.content_of_folder():
            is_dir = file.kind != "file"
            icon, kind = shell_icons.look_up(self.step.folder / path, is_dir)
            state = WORDS.get(what, "")
            if not readable:
                state = f"{state}, not kept" if state else "Not kept"
                unreadable += 1
            elif file.kind == "closed":
                state = "Not looked into"
            when = (time.strftime("%#m/%#d/%Y %#I:%M %p", time.localtime(file.time / 1e9))
                    if file.time else "")
            tags = [what] if what else []
            if not readable or file.kind == "closed":
                tags.append("faint")
            self.tree.insert("", "end", iid=path, text=name, image=icon, tags=tags,
                             values=(state, when, kind, "" if is_dir else self.app.size_text(file.size)))
            self.rows[path] = file
        self.tree.selection_set([row for row in selected if row in self.rows])
        for side, after in zip(self.sides, (False, True)):
            side.set_active(self.old.after == after)
        self.up.set_enabled(bool(self.at))
        self.explain(unreadable)

    def explain(self, unreadable=0):
        place = str(self.step.folder / self.at) if self.at else str(self.step.folder)
        if self.work is not None:
            state = ("●  Not saved.  " if self.unsaved() else "") + "A copy to work in, from "
            text = f"{state}{place}. Your real files stay as they are. Type compare to list changes."
            if self.work.missing:
                text += (f" {self.app.count_text(len(self.work.missing))} left out:"
                         " over 5 MB, or not kept.")
        else:
            when = "Saved by you" if self.step.number < 0 else (
                f"{'After' if self.old.after else 'Before'}  {self.step.line}")
            text = f"{place}   {when}"
            if unreadable:
                text += (f"   Grey: {unreadable} not kept (changed outside project8 since,"
                         " or over 5 MB).")
        self.tell(text)

    def go_to(self, folder, select=None):
        self.at = folder
        self.show()
        if select in self.rows:
            self.tree.selection_set(select)
            self.tree.see(select)

    def go_up(self):
        if self.at:
            self.visit(os.path.dirname(self.at))

    def on_double_click(self, _event=None):
        chosen = self.tree.selection()
        if (len(chosen) == 1 and self.rows[chosen[0]].kind == "folder"
                and (self.work is None or chosen[0] in self.files)):
            self.visit(chosen[0])
        return "break"

    def visit(self, folder):
        """Go to a folder, with a cd in its terminal if there is one."""
        pane = self.pane
        if pane not in self.app.terminals.items or not pane.is_free():
            self.go_to(folder, self.at)
            return
        place = self.work.folder / folder
        if pane.real:
            pane.go(place)
        elif place == pane.cwd.parent:
            pane.run_command("cd ..")
        else:
            pane.run_command(f"cd {pane.names_for([place])}")

    # What its terminal asks, as others ask the file list -------------------

    def follow(self, folder):
        """After each command: show the terminal's folder and what changed."""
        if self.work is None or not self.winfo_exists():
            return
        self.files = self.work.now()
        folder = folder.resolve()
        if folder != self.followed and folder.is_relative_to(self.work.folder):
            self.followed = folder
            name = str(folder.relative_to(self.work.folder))
            self.go_to("" if name == "." else name, self.at)
        else:
            self.leave_removed()
            self.show()

    def leave_removed(self):
        while self.at and self.at not in self.files:
            self.at = os.path.dirname(self.at)

    def selected_paths(self):
        return [self.work.folder / path for path in self.tree.get_children()
                if path in self.tree.selection() and path in self.files]

    def highlight(self, paths, tag="match"):
        """Colour these rows until the list is filled again. Returns how many."""
        rows = [str(path.relative_to(self.work.folder)) for path in paths
                if path.is_relative_to(self.work.folder)]
        rows = [row for row in rows if row in self.rows]
        for row in rows:
            self.tree.item(row, tags=(tag,))
        if rows:
            self.tree.see(rows[0])
        return len(rows)

    # One file, then and now ---------------------------------------------

    def on_select(self, _event=None):
        chosen = self.tree.selection()
        self.copy_button.set_enabled(bool(chosen))
        if chosen:
            self.app.drop_selection()
        is_file = len(chosen) == 1 and self.rows[chosen[0]].kind == "file"
        self.parts.paneconfigure(self.compare, hide=not is_file)
        if is_file:
            self.compare_file(chosen[0])

    def compare_file(self, path):
        if self.work is not None:
            self.compare_copy(path)
            return
        then, why = None, "Not kept."
        if self.rows[path].size <= BIGGEST:
            then = self.old.read(path)
        else:
            why = "Too big to show (over 5 MB)."
        place = self.step.folder / path
        now, why_now = None, "There is no file with this name now."
        if place.is_file():
            why_now = "Too big to show (over 5 MB)."
            if place.stat().st_size <= BIGGEST:
                now = self.read(place)
        state = ""
        if then is not None and now is not None:
            state = ": same" if then == now else ": different"
        self.compare.show(then, why, now, why_now, self.old.label().upper(), f"NOW{state}",
                          self.app.size_text)

    def compare_copy(self, path):
        """In a copy: how the file was when you opened it, and how it is there now."""
        was = self.work.renamed.get(path, path)
        old = new = None
        if was in self.old.files and self.old.files[was].size <= BIGGEST:
            old = self.old.read(was)
        place = self.work.folder / path
        if place.is_file() and place.stat().st_size <= BIGGEST:
            new = self.read(place)
        state = "" if old is None or new is None else ": same" if old == new else ": different"
        self.compare.show(
            old, "Not kept." if was in self.old.files else "This file is new.",
            new, "Too big to show (over 5 MB)." if place.exists() else "You removed it.",
            f"{self.title().upper()}" + (f": {was}" if was != path else ""),
            f"YOUR COPY{state}", self.app.size_text)

    @staticmethod
    def read(path):
        try:
            return path.read_bytes()
        except OSError:
            return None

    # Out of the snapshot --------------------------------------------------

    def files_for(self, paths):
        """Real files with the content of these rows."""
        if self.work is not None:
            there = [path for path in paths if path in self.files]
            gone = [path for path in paths if path not in self.files]
            return ([self.work.folder / path for path in there]
                    + (self.old.copies(gone)[0] if gone else []))
        try:
            made, missing = self.old.copies(paths)
        except OSError as err:
            self.tell(f"Could not make the copy: {err.strerror or err}")
            return []
        if missing:
            self.tell(f"Left out: {self.app.count_text(len(missing))} not kept or over 5 MB.")
        return made

    def dragged(self, row):
        """GUI-interface.on_drag_motion: this row is being dragged."""
        made = self.files_for([row])
        return made[0] if made else None

    def copy(self, _event=None):
        chosen = self.tree.selection()
        made = self.files_for(chosen) if chosen else []
        if made and self.app.file_clipboard.put(made, False):
            self.tell(f"Copied {self.app.count_text(len(made))}."
                      " Ctrl+V in the file list pastes; nothing there is replaced.")
            self.app.update_toolbar()
        elif made:
            self.tell("Another program is using the clipboard. Try again.")
        return "break"

    # A copy to work in ----------------------------------------------------

    def open_terminal(self):
        if self.work is not None:
            if not self.waiting:
                self.show_terminal()
            return
        self.waiting = True
        self.terminal_button.set_enabled(False)
        self.tell("Making a copy to work in ...")
        self.work = Workspace(self.old)
        self.poll()

    def show_terminal(self):
        terminals = self.app.terminals
        if self.pane not in terminals.items:
            start = self.work.folder / self.at
            self.pane = terminals.open(terminals.active.real, view=self,
                                       folder=start if start.is_dir() else self.work.folder)
        else:
            terminals.select(self.pane)

    def poll(self):
        """Wait for the copy; then look now and then what changed in it."""
        self.job = self.after(100 if self.waiting else LOOK_AGAIN, self.poll)
        if self.waiting:
            if not self.work.ready:
                return
            self.waiting = False
            self.terminal_button.set_enabled(True)
            if self.work.problem:
                self.tell(self.work.problem)
                self.work.remove()
                self.work = None
                self.after_cancel(self.job)
                return
            for side in self.sides:
                side.pack_forget()
            self.name.pack(side="left", padx=(0, px(4)))
            self.save_button.pack(side="left")
            self.show_terminal()
            self.look()
        elif self.winfo_ismapped():
            self.look()

    def look(self):
        files = self.work.now()
        if files != self.files:
            self.files = files
            self.leave_removed()
            self.show()

    def unsaved(self):
        return self.work is not None and not self.waiting and self.work.is_changed(self.files)

    def save(self):
        if self.work is None or self.waiting:
            return
        name = self.name.get().strip()
        if not name:
            self.name.focus_set()
            self.tell("Type a name for the new snapshot, then press Enter.")
            return
        self.files = self.work.now()
        self.work.save(name)
        self.name.delete(0, "end")
        self.show()
        self.tell(f"Saved as '{name}'. It is in the Snapshots tab.")

    # Closing --------------------------------------------------------------

    def may_close(self):
        """Asked before the tab closes."""
        if self.work is not None and not self.waiting:
            self.files = self.work.now()
        if self.unsaved() and not messagebox.askyesno(
                "Not saved", f"The changes in the copy of {self.title()} are not saved as a"
                " snapshot.\nClose it anyway?", parent=self.app.root):
            return False
        self.leave()
        return True

    def leave(self):
        """Close its terminal, and take others out of the copy."""
        if self.work is None:
            return
        terminals, work = self.app.terminals, self.work.folder
        if self.pane in terminals.items:
            terminals.close(self.pane)
        for pane in terminals.items:
            if pane.cwd.is_relative_to(work):
                home = self.step.folder if self.step.folder.is_dir() else Path.home()
                if pane.real:
                    pane.go(home)
                else:
                    pane.go_to(home)

    def destroy(self):
        if self.job is not None:
            self.after_cancel(self.job)
        super().destroy()
        if self.work is not None:
            work = self.work
            # After it was saved, and its terminal has let go of the folder
            self.snapshots.do("", lambda: (time.sleep(0.3), work.remove()))
