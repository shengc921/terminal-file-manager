"""Explorer-style toolbar and sidebar for the project8 file list.

Every button works by typing a Linux-style command into the terminal and
running it there, so each click shows you the command that does the same:

    New > Folder        mkdir "New folder"
    New > Text file     touch "New Text Document.txt"
    Cut / Copy          remember the selection (nothing runs until Paste)
    Paste               mv <cut items> .     or     cp -r <copied items> .
    drop files here     cp -r <files> .      (dragged from another program)
    drag onto a folder  mv "file" "folder"
    Rename (F2)         mv "old name" "new name"
    Open                open "file"
    Delete (Del)        rm -r "a" "b"        (answer y/N in the terminal; in a Linux
                                              tab the command waits for your Enter)
    Sort                ls --sort=name   ls -t   ls -S   ls -X   (+ -r to reverse)
    View                ls --format=long   ls --format=list
    Details             stat "file"
    sidebar click       cd "folder"
    ... > Changes       changes              (only for reading; revert 5 takes back)
    Recycle Bin         trash                (Restore there:  restore "name")

FileExplorerApp inherits from ExplorerChrome, so self.tree, self.root,
self.current_path and the rest of the file list are available here.
"""

import ctypes
import json
import os
import tkinter as tk
import uuid
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

import admin
import shell_icons
import theme
import wsl_bridge
from address_bar import AddressBar, SearchBox
from theme import px

PINS_FILE = Path(os.environ["LOCALAPPDATA"], "project8", "pins.json")    # folders you pinned
BAD_NAME_CHARS = set('\\/:*?"<>|')                  # Windows forbids these
SIDE_FOLDER_LIMIT = 300                              # subfolders shown per folder

STANDARD_FOLDERS = {                  # Windows' own ID for each
    "Desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
    "Downloads": "374DE290-123F-4565-9164-39C4925E467B",
    "Documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "Pictures": "33E28130-4E1E-4676-835A-5A39835C3BC3",
    "Music": "4BD8D571-6D19-48D3-BE97-422220080E43",
}


def drive_label(drive):
    """'C:\\' -> 'Acer (C:)', using the name Windows shows for the drive."""
    name = ctypes.create_unicode_buffer(261)
    ok = ctypes.windll.kernel32.GetVolumeInformationW(
        ctypes.c_wchar_p(drive), name, 261, None, None, None, None, 0)
    label = name.value if ok and name.value else "Local Disk"
    return f"{label} ({drive.rstrip(chr(92))})"


def standard_folder(name):
    """Where this person's Desktop, Downloads... really is. Asks Windows,
    because OneDrive often moves them out of the user folder."""
    folder_id = uuid.UUID(STANDARD_FOLDERS[name]).bytes_le
    found = ctypes.c_wchar_p()
    result = ctypes.windll.shell32.SHGetKnownFolderPath(folder_id, 0, None, ctypes.byref(found))
    path = Path(found.value) if result == 0 else Path.home() / name
    ctypes.windll.ole32.CoTaskMemFree(found)
    return path


class ExplorerChrome:
    """Mixed into FileExplorerApp (GUI-interface.py), which provides these.
    Declared here so tools like pylint know where they come from."""

    root: tk.Tk
    tree: ttk.Treeview                    # the main file list
    current_path: Path
    status_var: tk.StringVar
    terminal: object                      # the TerminalPane being shown
    terminals: object                     # all of them (TerminalTabs)
    address: AddressBar
    search: SearchBox
    drop_target: object                   # files dragged here (file_drag.py)
    file_clipboard: object                # the Windows clipboard (file_clipboard.py)
    cut_shown: bool                       # are cut files gray in the list?
    sort_by: str
    sort_reverse: bool
    tool_buttons: dict
    sort_var: tk.StringVar
    sort_reverse_var: tk.BooleanVar
    view_var: tk.StringVar
    side: ttk.Treeview
    side_paths: dict

    def selected_paths(self):
        raise NotImplementedError         # FileExplorerApp's own version is used

    def put_on_clipboard(self, mode):
        raise NotImplementedError

    def select_all(self, event=None):
        raise NotImplementedError

    @staticmethod
    def free_name(folder, name):
        raise NotImplementedError

    # ------------------------------------------------------------------
    # Talking to the terminal
    # ------------------------------------------------------------------

    def run_in_terminal(self, line):
        """Type a command into the terminal and run it (queued if busy)."""
        if self.terminal is None:
            messagebox.showerror("No terminal", "The terminal isn't ready yet.")
            return
        self.terminals.for_commands().run_command(line)

    def visit(self, folder):
        """Go to a folder with a cd in the terminal, so it is shown there and
        in history. While a command is running, just go there."""
        target = self.current_path / folder
        if not self.terminal.is_free():
            self.load_directory(Path(folder))
        elif self.terminal.real:
            if target.is_dir():
                self.terminal.go(target)
            else:
                self.status_var.set(f"No such folder: {folder}")
        elif folder == self.current_path.parent:
            self.run_in_terminal("cd ..")
        elif isinstance(folder, Path):
            self.run_in_terminal(f"cd {self.quoted([folder])}")
        else:                                  # typed in the address bar
            self.run_in_terminal(f"cd {self.terminal.quote(folder)}")

    def quoted(self, paths):
        """Paths as the terminal would want them typed: a.txt "my notes.txt"."""
        return self.terminals.for_commands().names_for(paths)

    # ------------------------------------------------------------------
    # Toolbar
    # ------------------------------------------------------------------

    def build_toolbar(self, parent):
        """Two rows, like File Explorer: where you are, then what you can do."""
        self.tool_buttons = {}

        def button(parent, key, tip, command, label="", side="left"):
            b = theme.IconButton(parent, key, tip, command, label)
            b.pack(side=side, padx=px(1))
            self.tool_buttons[key] = b

        def gap():
            tk.Frame(bar, bg=theme.LINE, width=1).pack(side="left", padx=px(6), fill="y",
                                                       pady=px(4))

        # Row 1: back, forward, up, refresh, address, search
        row = tk.Frame(parent, bg=theme.BAR, padx=px(8), pady=px(6))
        row.pack(fill="x")
        button(row, "back", "Back", self.go_back)
        button(row, "forward", "Forward", self.go_forward)
        button(row, "up", "Up one folder  (cd ..)", self.go_up)
        button(row, "reload", "Refresh  (ls)", lambda: self.run_in_terminal("ls"))
        self.search = SearchBox(row, lambda text: self.run_in_terminal(f"find {text}"))
        self.search.box.pack(side="right", padx=(px(4), 0))
        self.address = AddressBar(row, self.path_var, self.on_address_enter, self.visit)
        self.address.box.pack(side="left", fill="both", expand=True, padx=px(6))
        for entry in (self.address.entry, self.search.entry):
            self.bind_copy_keys(entry, stop_key=False)   # Ctrl+C still copies here too

        # Row 2: the commands, with their names
        theme.line(parent).pack(fill="x")
        bar = tk.Frame(parent, bg=theme.BAR, padx=px(8), pady=px(4))
        bar.pack(fill="x")
        new_menu = tk.Menu(bar, tearoff=0)
        new_menu.add_command(label="Folder", accelerator="mkdir", command=self.new_folder)
        new_menu.add_command(label="Text file", accelerator="touch", command=self.new_text_file)
        new_menu.add_separator()
        new_menu.add_command(label="Terminal", command=lambda: self.terminals.new())
        new_menu.add_command(label="Browser", command=self.open_browser)
        button(bar, "new", "New folder, file, terminal or browser window",
               lambda: self.drop_down(new_menu, "new"), "New")
        gap()
        button(bar, "cut", "Cut  (Ctrl+X)", lambda: self.put_on_clipboard("cut"), "Cut")
        button(bar, "copy", "Copy files or text  (Ctrl+Shift+C)", self.copy_button, "Copy")
        button(bar, "paste", "Paste  (Ctrl+Shift+V)", self.paste_button, "Paste")
        button(bar, "rename", "Rename  (F2)", self.rename_selected, "Rename")
        button(bar, "open", "Open in its Windows app", self.open_selected, "Open")
        button(bar, "delete", "Delete  (Del)", self.delete_selected, "Delete")
        gap()

        self.sort_var = tk.StringVar(value="name")
        self.sort_reverse_var = tk.BooleanVar(value=False)
        sort_menu = tk.Menu(bar, tearoff=0)
        for label, key in (("Name", "name"), ("Date modified", "time"),
                           ("Size", "size"), ("Type", "extension")):
            sort_menu.add_radiobutton(label=label, value=key, variable=self.sort_var,
                                      command=self.sort_via_terminal)
        sort_menu.add_separator()
        sort_menu.add_checkbutton(label="Reverse order", variable=self.sort_reverse_var,
                                  command=self.sort_via_terminal)
        button(bar, "sort", "Sort the files", lambda: self.drop_down(sort_menu, "sort"), "Sort")

        self.view_var = tk.StringVar(value="long")
        view_menu = tk.Menu(bar, tearoff=0)
        view_menu.add_radiobutton(label="Details", value="long", variable=self.view_var,
                                  command=lambda: self.run_in_terminal("ls --format=long"))
        view_menu.add_radiobutton(label="List", value="list", variable=self.view_var,
                                  command=lambda: self.run_in_terminal("ls --format=list"))
        button(bar, "view", "Show or hide the date, type and size",
               lambda: self.drop_down(view_menu, "view"), "View")
        gap()
        button(bar, "process", "No process running", self.process_menu, "Running")

        more_menu = tk.Menu(bar, tearoff=0)
        more_menu.add_command(label="Select all", accelerator="Ctrl+A", command=self.select_all)
        more_menu.add_command(label="Open in Explorer", accelerator="open .",
                              command=lambda: self.run_in_terminal("open ."))
        more_menu.add_separator()
        more_menu.add_command(label="Changes (what each command did)", accelerator="changes",
                              command=lambda: self.run_in_terminal("changes"))
        more_menu.add_command(label="Snapshots (old versions of files)", accelerator="snapshots",
                              command=lambda: self.run_in_terminal("snapshots"))
        more_menu.add_command(label="Pin this folder to the sidebar", command=self.pin_current)
        if not admin.is_admin():
            more_menu.add_separator()
            more_menu.add_command(label="Restart as administrator",
                                  command=lambda: self.terminals.restart_as_admin())
        button(bar, "more", "More", lambda: self.drop_down(more_menu, "more"))
        button(bar, "details", "Size, type and dates  (stat)", self.details_selected, "Details",
               side="right")
        if admin.is_admin():         # always visible: mistakes cost more here
            tk.Label(bar, text="Administrator", bg=theme.RED, fg="#FFFFFF", font=theme.UI_SMALL,
                     padx=px(8)).pack(side="right", padx=px(8))

        bar.update_idletasks()
        full_width = bar.winfo_reqwidth()

        def fit(event):
            for b in self.tool_buttons.values():
                b.show_label(event.width >= full_width)

        bar.bind("<Configure>", fit)

    def drop_down(self, menu, key):
        b = self.tool_buttons[key]
        menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def update_toolbar(self):
        """Grey out buttons that have nothing to act on."""
        if not hasattr(self, "tool_buttons") or not hasattr(self, "sel_source"):
            return
        count = len(self.selected_paths())
        states = {
            "cut": count > 0, "copy": count > 0 or self.text_is_selected(self.focused()),
            "open": count > 0,
            "delete": count > 0, "rename": count == 1,
            "back": self.terminal is not None and bool(self.terminal.visited),
            "forward": self.terminal is not None and bool(self.terminal.undone),
            "up": self.current_path.parent != self.current_path,
            "paste": bool(self.clipboard) or self.can_type_in(self.focused()),
        }
        for key, on in states.items():
            self.tool_buttons[key].set_enabled(on)
        if self.cut_shown and self.clipboard_mode != "cut":
            # Pasted in another program, or something else was copied
            self.load_directory(self.current_path)

    # Copy and paste ---------------------------------------------------
    #   Ctrl+Shift+C / V   files in a list, or text in the terminal and tabs
    #   Ctrl+C             only ever stops the running command

    def bind_copy_keys(self, widget, stop_key=True):
        keys = [("<Control-Shift-{}>", "c", self.on_copy_key),
                ("<Control-Shift-{}>", "v", self.on_paste_key)]
        if stop_key:
            keys.append(("<Control-{}>", "c", lambda e: self.terminals.active.on_ctrl_c(e)))
        for pattern, key, handler in keys:
            widget.bind(pattern.format(key), handler)
            widget.bind(pattern.format(key.upper()), handler)   # Caps Lock on / off
        for event in ("<<Selection>>", "<FocusIn>"):
            widget.bind(event, lambda e: self.update_toolbar(), add="+")

    @property
    def clipboard(self):
        """Files that were copied or cut, here or in another program."""
        self.file_clipboard.look()
        return self.file_clipboard.paths

    @property
    def clipboard_mode(self):
        """"cut", "copy", or None without files."""
        if not self.clipboard:
            return None
        return "cut" if self.file_clipboard.is_cut else "copy"

    def focused(self):
        try:
            return self.root.focus_get()
        except KeyError:              # a menu or message box, which tkinter can't name
            return None

    @staticmethod
    def text_is_selected(widget):
        if isinstance(widget, tk.Text):
            return bool(widget.tag_ranges("sel"))
        return isinstance(widget, tk.Entry) and widget.selection_present()

    @staticmethod
    def can_type_in(widget):
        return isinstance(widget, (tk.Text, tk.Entry)) and widget["state"] == "normal"

    def copy_text(self, widget):
        text = (widget.get("sel.first", "sel.last") if isinstance(widget, tk.Text)
                else widget.selection_get())
        if not self.file_clipboard.put_text(text):
            self.status_var.set("Another program is using the clipboard. Try again.")
            return
        self.status_var.set("Copied text")
        self.update_toolbar()

    def on_copy_key(self, event):
        if self.text_is_selected(event.widget):
            self.copy_text(event.widget)
        elif isinstance(event.widget, ttk.Treeview):
            self.put_on_clipboard("copy")
        return "break"

    def on_paste_key(self, event):
        if self.can_type_in(event.widget):
            event.widget.event_generate("<<Paste>>")
        elif isinstance(event.widget, ttk.Treeview):
            self.paste_via_terminal()
        return "break"

    def copy_button(self):
        """Copies the selected text if you were in a text area, else files."""
        widget = self.focused()
        if self.text_is_selected(widget):
            self.copy_text(widget)
        else:
            self.put_on_clipboard("copy")

    def paste_button(self):
        """Pastes copied files here, or text where you were typing."""
        if self.clipboard:
            self.paste_via_terminal()
        elif self.can_type_in(self.focused()):
            self.focused().event_generate("<<Paste>>")

    # The process button: red while a command is running ---------------

    def show_process(self, runs):
        """Called by the terminals. runs = the commands running now."""
        tip = "\n".join(f"Running: {run.line[:60]}" for run in runs) or "No process running"
        self.tool_buttons["process"].set_red(bool(runs), tip)

    def process_menu(self):
        menu = tk.Menu(self.root, tearoff=0)
        runs = self.terminals.all_running()
        if not runs:
            menu.add_command(label="No process running", state="disabled")
        for run in runs:
            if menu.index("end") is not None:
                menu.add_separator()
            menu.add_command(label=run.line[:60], state="disabled")
            port = f", port {run.port}" if run.port else ""
            menu.add_command(label=f"Running for {run.seconds()}s{port}", state="disabled")
            menu.add_command(label="Stop", command=lambda run=run: self.terminals.stop(run))
        self.drop_down(menu, "process")

    # The buttons ------------------------------------------------------

    def ask_name(self, title, initial):
        name = simpledialog.askstring(title, "Name:", initialvalue=initial, parent=self.root)
        if name is None:
            return None
        name = name.strip()
        if not name:
            return None
        if BAD_NAME_CHARS & set(name):
            messagebox.showerror(title, 'A name can\'t contain any of  \\ / : * ? " < > |',
                                 parent=self.root)
            return None
        return name

    def new_folder(self):
        name = self.ask_name("New folder", self.free_name(self.current_path, "New folder").name)
        if name:
            self.run_in_terminal(f"mkdir {self.quoted([self.current_path / name])}")

    def new_text_file(self):
        initial = self.free_name(self.current_path, "New Text Document.txt").name
        name = self.ask_name("New text file", initial)
        if name:
            self.run_in_terminal(f"touch {self.quoted([self.current_path / name])}")

    def rename_selected(self, _event=None):
        paths = self.selected_paths()
        if len(paths) != 1:
            return "break"
        old = paths[0]
        name = self.ask_name("Rename", old.name)
        if name and name != old.name:
            self.run_in_terminal(f"mv {self.quoted([old])} {self.quoted([old.parent / name])}")
        return "break"

    def open_selected(self):
        paths = self.selected_paths()
        if paths:
            self.run_in_terminal(f"open {self.quoted(paths)}")

    def delete_selected(self, _event=None):
        paths = self.selected_paths()
        if paths:
            # -r so folders work too; rm uses the Recycle Bin
            if self.terminal.real and self.terminal.can_use(paths):
                self.terminals.select(self.terminal)
                self.terminal.fill_in(f"rm -r {self.terminal.names_for(paths)}")
            else:                            # asks y/N, see finish_command
                self.run_in_terminal(f"rm -r {self.quoted(paths)}")
        return "break"

    def details_selected(self):
        paths = self.selected_paths() or [self.current_path]
        if self.terminal.real and self.terminal.can_use(paths):
            self.terminals.select(self.terminal)
            self.terminal.run(f"stat {self.terminal.names_for(paths)}")
            return
        if self.terminals.active is not self.terminals.for_commands():   # to see its output
            self.terminals.select(self.terminals.for_commands())
        self.run_in_terminal(f"stat {self.quoted(paths)}")

    def sort_via_terminal(self):
        flag = {"name": "--sort=name", "time": "-t", "size": "-S",
                "extension": "-X"}[self.sort_var.get()]
        reverse = " -r" if self.sort_reverse_var.get() else ""
        self.run_in_terminal(f"ls {flag}{reverse}")

    def paste_via_terminal(self, _event=None):
        """Paste = mv (after Cut) or cp -r (after Copy) into this folder."""
        sources = [p for p in self.clipboard if p.exists()]
        if not sources:
            return "break"
        cut = self.clipboard_mode == "cut"
        self.bring_here(sources, cut)
        if cut:                       # a cut can only be pasted once
            self.file_clipboard.clear()
        self.update_toolbar()
        return "break"

    def check_drops(self):
        """Files dragged here from another program are copied with cp -r."""
        dropped = self.drop_target.check()
        sources = [path for path in dropped if path.exists()]
        if sources:
            self.bring_here(sources, cut=False)
        elif dropped:
            # Some programs delete their temporary file right after the drag
            self.status_var.set("The other program took the file back. Save it there first.")
        self.root.after(100, self.check_drops)

    def bring_here(self, sources, cut, folder=None):
        """Run mv or cp -r, to this folder or another one. A name that is
        already taken there gets " - Copy" added, so nothing is replaced."""
        folder = folder or self.current_path
        there = "." if folder == self.current_path else self.quoted([folder])
        verb = "mv" if cut else "cp -r"

        plain = []                    # can keep their name: one command for all
        for src in sources:
            if cut and src.parent == folder:
                continue              # cut and pasted back where it was
            if src.is_dir() and folder.is_relative_to(src):
                self.status_var.set(f"Can't put '{src.name}' inside itself")
                continue
            target = self.free_name(folder, src.name)
            if target.name != src.name:          # an old version says which one it is
                target = self.free_name(folder, self.changes.snapshots.paste_name(src))
            if target.name == src.name:
                plain.append(src)
            else:
                self.run_in_terminal(f"{verb} {self.quoted([src])} {self.quoted([target])}")
        if plain:
            self.run_in_terminal(f"{verb} {self.quoted(plain)} {there}")

    # Used by the terminal when ls is given -t / -S / --format=... ------

    def set_sort(self, key, reverse):
        self.sort_by = key
        self.sort_reverse = reverse
        self.sort_var.set(key)
        self.sort_reverse_var.set(reverse)
        self.update_sort_arrows()

    # Clickable column headings ----------------------------------------

    # column (#0 is the name) -> the sort it means (the same keys as the Sort menu)
    HEADING_SORT = {"#0": "name", "modified": "time", "type": "extension", "size": "size"}
    HEADING_TEXT = {"#0": "Name", "modified": "Date modified", "type": "Type", "size": "Size"}

    def bind_sort_headings(self):
        """Click a column heading to sort by it; click again to reverse.
        Like the Sort menu, it runs  ls -t / -S / -X  in the terminal."""
        for col in self.HEADING_SORT:
            self.tree.heading(col, command=lambda c=col: self.sort_by_heading(c))
        self.update_sort_arrows()

    def sort_by_heading(self, col):
        key = self.HEADING_SORT[col]
        if self.sort_by == key:
            self.sort_reverse_var.set(not self.sort_reverse)
        else:
            self.sort_reverse_var.set(False)
        self.sort_var.set(key)
        self.sort_via_terminal()

    def update_sort_arrows(self):
        """Put ▲ / ▼ on the heading the list is sorted by."""
        for col, key in self.HEADING_SORT.items():
            text = self.HEADING_TEXT[col]
            if key == self.sort_by:
                # Date and size start newest / biggest first, like ls -t / -S
                descending = (key in ("time", "size")) != self.sort_reverse
                text += "  ▼" if descending else "  ▲"
            self.tree.heading(col, text=text)

    # Right-click in a result tab --------------------------------------

    def on_result_right_click(self, event, tree):
        """Right-click a row in a result tab (ls *.pdf, find ...)."""
        row = tree.identify_row(event.y)
        if not row:
            return
        if row not in tree.selection():
            tree.selection_set(row)
            self.set_sel_source(tree)
        path = Path(row)

        menu = tk.Menu(tree, tearoff=0)
        menu.add_command(label="Reveal in folder", command=lambda: self.reveal(path))
        menu.add_command(label="Open", command=lambda: self.run_in_terminal(f"open {self.quoted([path])}"))
        menu.add_separator()
        menu.add_command(label="Copy", command=lambda: self.put_on_clipboard("copy"))
        menu.add_command(label="Cut", command=lambda: self.put_on_clipboard("cut"))
        menu.add_command(label="Delete", command=self.delete_selected)
        if path.is_dir():
            menu.add_separator()
            menu.add_command(label="Pin to sidebar", command=lambda: self.pin_folder(path))
        menu.tk_popup(event.x_root, event.y_root)

    def reveal(self, path):
        """Go to the folder that holds path (cd in the terminal), then
        select path in the top list."""
        self.pending_reveal = path
        if path.parent == self.current_path:
            self.finish_reveal()
        else:
            self.visit(path.parent)

    def finish_reveal(self):
        """Called after every folder load: selects the revealed file."""
        path = getattr(self, "pending_reveal", None)
        if path is None or path.parent != self.current_path:
            return
        self.pending_reveal = None
        iid = str(path)
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.see(iid)
            self.tree.focus(iid)
            self.set_sel_source(self.tree)

    def set_view(self, view):
        self.view_var.set(view)
        self.tree["displaycolumns"] = () if view == "list" else "#all"

    def sort_items(self, items, by=None, reverse=None):
        """Folders first, then files, each in the chosen order."""
        by = by or self.sort_by
        reverse = self.sort_reverse if reverse is None else reverse

        def stat_of(p):
            try:
                return p.stat()
            except OSError:
                return None

        def key(p):
            st = stat_of(p)
            if by == "time":
                return -(st.st_mtime if st else 0)          # newest first, like ls -t
            if by == "size":
                return -(st.st_size if st and not p.is_dir() else 0)   # biggest first
            if by == "extension":
                return (p.suffix.lower(), p.name.lower())
            return p.name.lower()

        dirs = sorted((p for p in items if p.is_dir()), key=key, reverse=reverse)
        files = sorted((p for p in items if not p.is_dir()), key=key, reverse=reverse)
        return dirs + files

    # ------------------------------------------------------------------
    # Sidebar
    # ------------------------------------------------------------------

    def build_sidebar(self, parent):
        self.side = ttk.Treeview(parent, show="tree", style="Side.Treeview",
                                 selectmode="browse")
        self.side.column("#0", width=px(150))
        self.side.tag_configure("heading", foreground=theme.MUTED)
        self.side.tag_configure("dummy", foreground=theme.MUTED)
        bar = theme.scrollbar(parent, self.side.yview, look="Side")
        self.side.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.side.pack(side="left", fill="both", expand=True, pady=(px(8), 0))

        self.side_paths = {}          # sidebar row -> folder
        self.side.bind("<<TreeviewOpen>>", self.on_side_open)
        self.side.bind("<ButtonRelease-1>", self.on_side_click)
        self.side.bind("<Button-3>", self.on_side_right_click)
        self.fill_sidebar()

    def fill_sidebar(self):
        self.side.delete(*self.side.get_children())
        self.side_paths.clear()
        onedrive = os.environ.get("OneDrive")
        if onedrive and Path(onedrive).is_dir():
            self.add_side_folder("", Path(onedrive), Path(onedrive).name)
        for name in STANDARD_FOLDERS:
            folder = standard_folder(name)
            if folder.is_dir():
                self.add_side_folder("", folder, name)
        for path in self.load_pins():
            self.add_side_folder("", path, path.name, pinned=True)
        self.bin_row = self.side.insert("", "end", text="Recycle Bin", image=shell_icons.bin_icon())

        pc = self.side.insert("", "end", text="This PC", open=True, tags=("heading",))
        for drive in os.listdrives():
            self.add_side_folder(pc, Path(drive), drive_label(drive))

        if wsl_bridge.wsl_available():       # its files live here
            self.add_side_folder("", Path(r"\\wsl.localhost"), "Linux",
                                 icon=theme.row_icon("linux", theme.ACCENT))

    def add_side_folder(self, parent, path, text, icon=None, pinned=False):
        iid = self.side.insert(parent, "end", text=text,
                               image=icon or shell_icons.place_icon(path),
                               tags=("pinned",) if pinned else ())
        self.side_paths[iid] = path
        self.side.insert(iid, "end", text="…", tags=("dummy",))   # shows the ▸ arrow
        return iid

    def on_side_open(self, _event):
        """Expanding a folder: list its subfolders (only the first time)."""
        iid = self.side.focus()
        path = self.side_paths.get(iid)
        children = self.side.get_children(iid)
        if path is None or not (len(children) == 1 and "dummy" in self.side.item(children[0], "tags")):
            return
        self.side.delete(children[0])
        try:
            subfolders = sorted((p for p in path.iterdir()
                                 if p.is_dir() and not p.name.startswith((".", "$"))),
                                key=lambda p: p.name.lower())
        except OSError as err:
            message = "(Linux isn't running)" if "wsl" in str(path).lower() else f"({err.strerror})"
            self.side.insert(iid, "end", text=message)
            return
        for sub in subfolders[:SIDE_FOLDER_LIMIT]:
            self.add_side_folder(iid, sub, sub.name, icon=shell_icons.look_up(sub, True)[0])
        if not subfolders:
            self.side.insert(iid, "end", text="(no folders)")

    def on_side_click(self, event):
        """Clicking a folder in the sidebar runs  cd "folder"  in the terminal."""
        if "indicator" in self.side.identify_element(event.x, event.y):
            return                    # the ▸ arrow just opens / closes
        iid = self.side.identify_row(event.y)
        path = self.side_paths.get(iid)
        if iid == self.bin_row:
            self.run_in_terminal("trash")
            return
        if path is None:
            if iid:                   # a heading like "This PC": open / close it
                self.side.item(iid, open=not self.side.item(iid, "open"))
            return
        if path != self.current_path:
            self.visit(path)

    def on_side_right_click(self, event):
        iid = self.side.identify_row(event.y)
        if not iid or "pinned" not in self.side.item(iid, "tags"):
            return
        menu = tk.Menu(self.side, tearoff=0)
        menu.add_command(label="Unpin from sidebar",
                         command=lambda: self.unpin(self.side_paths[iid]))
        menu.tk_popup(event.x_root, event.y_root)

    # Pins -------------------------------------------------------------

    def load_pins(self):
        try:
            return [Path(p) for p in json.loads(PINS_FILE.read_text(encoding="utf-8"))
                    if Path(p).is_dir()]
        except (OSError, ValueError):
            return []

    def save_pins(self, pins):
        PINS_FILE.parent.mkdir(parents=True, exist_ok=True)
        PINS_FILE.write_text(json.dumps([str(p) for p in pins], indent=2), encoding="utf-8")

    def pin_folder(self, path):
        pins = self.load_pins()
        if path not in pins:
            self.save_pins(pins + [path])
            self.fill_sidebar()
        self.status_var.set(f"Pinned {path.name} to the sidebar")

    def pin_current(self):
        self.pin_folder(self.current_path)

    def unpin(self, path):
        self.save_pins([p for p in self.load_pins() if p != path])
        self.fill_sidebar()

    def on_tree_right_click(self, event):
        """Right-click a folder in the file list: pin it to the sidebar."""
        row = self.tree.identify_row(event.y)
        if not row or not Path(row).is_dir():
            return
        menu = tk.Menu(self.tree, tearoff=0)
        menu.add_command(label="Pin to sidebar", command=lambda: self.pin_folder(Path(row)))
        menu.tk_popup(event.x_root, event.y_root)
