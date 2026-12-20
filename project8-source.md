# project8: all source code

A file manager and terminal for Windows that share one folder. 45 files, 10,926 lines.

This file is for reading. The separate files are in the folder `source`.

## Contents

**Start here**

- `GUI-interface.py` (762 lines): The program itself: the window, the file list, and what connects the parts
- `cli_interface.py` (1800 lines): A cmd-style terminal that shares its current folder with the GUI
- `unix_commands.py` (692 lines): Linux-style commands for the project8 terminal, like the ones in WSL

**Real terminal**

- `real_terminal.py` (571 lines): A real terminal in a tab
- `screen.py` (412 lines): The screen of a real terminal, without any window
- `console.py` (182 lines): Runs a program in a real Windows console (ConPTY, which Windows Terminal uses too)
- `terminal_tabs.py` (203 lines): The terminals, one tab each
- `linux_start.sh` (150 lines): Runs when a Linux tab starts: prompt, folder sharing and Tab
- `wsl_bridge.py` (183 lines): Run Linux commands in WSL (your kali-linux) from the project8 terminal
- `running.py` (161 lines): One command that is running outside the terminal (cmd.exe, or Linux via WSL)
- `ports.py` (63 lines): Finds out whether a running command is a server
- `completion.py` (101 lines): What Tab can fill in in a project8 terminal

**Undo and Recycle Bin**

- `changes.py` (377 lines): Which files each command added, removed or moved, so that it can be undone
- `revert.py` (324 lines): The commands changes and revert , and their tabs under the file list
- `recycle_bin.py` (413 lines): The Windows Recycle Bin, with one folder per day

**Clipboard and dragging**

- `file_clipboard.py` (142 lines): Files on the Windows clipboard, shared with File Explorer and other programs
- `file_drag.py` (139 lines): Drag files between project8 and other programs
- `move_drag.py` (179 lines): Drag a file or folder onto another folder inside project8
- `com.py` (71 lines): Talking to Windows' COM objects, used for web pages and for dragging files

**Programs and web pages in tabs**

- `app_tab.py` (260 lines): A tab that holds the window of another program
- `app_windows.py` (299 lines): The windows of other programs
- `web_tab.py` (97 lines): A web tab for the results area
- `web_page.py` (188 lines): A web page inside a Tk frame, using WebView2 (the Edge engine that is part of Windows 11)

**Window and look**

- `gui_chrome.py` (730 lines): Explorer-style toolbar and sidebar for the project8 file list
- `address_bar.py` (128 lines): The address bar
- `theme.py` (366 lines): The look of project8
- `shell_icons.py` (123 lines): The icons and type names Windows itself uses

**Small helpers**

- `zip_tool.py` (162 lines): zip and unzip for the terminal
- `one_window.py` (73 lines): Only one project8 window
- `admin.py` (40 lines): Administrator rights, only when you ask for them

**Making project8.exe**

- `build/launcher.c` (53 lines): The program project8.exe: loads Python and starts project8
- `build/build.py` (144 lines): Makes project8.exe
- `build/one_file.py` (80 lines): Puts all source code into one file to read or share
- `build/project8.rc` (25 lines): Icon and version of project8.exe
- `build/project8.manifest` (18 lines): Windows settings of project8.exe
- `install.ps1` (74 lines): Adds project8 to the Start menu and the desktop

**Tests**

- `tests/helper.py` (195 lines): What the tests share
- `tests/test_screen.py` (52 lines): screen.py
- `tests/test_terminal.py` (169 lines): The project8 terminal
- `tests/test_linux.py` (72 lines): The Linux tab
- `tests/test_clipboard.py` (160 lines): Copy and paste files between project8 and Windows
- `tests/test_drag.py` (244 lines): Dragging files onto folders, and between project8 and another program
- `tests/test_web.py` (65 lines): Web tabs, with a small web server on this computer instead of the internet
- `tests/test_apps.py` (160 lines): Windows of other programs in a tab
- `tests/other_program.ps1` (24 lines): A second program for the clipboard and drag tests

## Start here

### GUI-interface.py

`````python
import ctypes
import tkinter as tk
from tkinter import ttk
from pathlib import Path
import os
import sys
import time

import admin
import one_window
import recycle_bin
import revert
import shell_icons
import theme
import wsl_bridge
from app_tab import AppTabs
from app_windows import START_MENU
from changes import Changes
from com import ComError
from file_clipboard import FileClipboard
from file_drag import DropTarget, drag_out
from gui_chrome import ExplorerChrome, standard_folder
from move_drag import MoveDrag
from theme import px
from web_tab import SITES, WebTab


class FileExplorerApp(ExplorerChrome, AppTabs):

    def __init__(self, root):
        self.root = root
        root.configure(bg=theme.BAR)

        # Start in the Desktop (or the user folder, if there is none)
        desktop = standard_folder("Desktop")
        self.current_path = desktop if desktop.is_dir() else Path.home()

        self.terminal = None         # the TerminalPane being shown, once it is built
        self.changes = Changes()     # what each command did, for revert
        self.reverting = None        # the Revert being chosen or answered (revert.py)
        self.terminals = None        # all of them (TerminalTabs)
        self.going_back = False      # True while Back / Forward changes the folder
        self.sort_by = "name"        # changed by ls -t / -S / -X (the Sort button)
        self.sort_reverse = False
        self.path_var = tk.StringVar()
        self.status_var = tk.StringVar()

        # One window, five areas. Every divider can be dragged.
        #
        #   +----------- address, toolbar ------------+
        #   | sidebar | file list   | terminal tabs   |
        #   |         |-------------|-----------------|
        #   |         | results,    | output, cat, vi |
        #   |         | websites    |                 |
        #   +-----------------------------------------+
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{screen_w * 4 // 5}x{screen_h * 4 // 5}+{screen_w // 10}+{screen_h // 12}")
        root.minsize(px(900), px(500))
        root.state("zoomed")         # start maximised

        self.build_toolbar(root)
        theme.line(root).pack(fill="x")

        columns = self.split(root, "horizontal", theme.LINE)
        side_frame = tk.Frame(columns, bg=theme.SIDE)
        right = tk.Frame(columns, bg=theme.TERM)
        columns.add(side_frame, width=px(155), minsize=px(90), stretch="never")
        columns.add(right, minsize=px(600), stretch="always")
        self.build_sidebar(side_frame)

        halves = self.split(right, "horizontal", theme.TERM, share=0.5)
        files_half = tk.Frame(halves, bg=theme.LIST)
        self.terminal_frame = tk.Frame(halves, bg=theme.TERM)     # filled by TerminalPane
        halves.add(files_half, minsize=px(300))
        halves.add(self.terminal_frame, minsize=px(260))

        # File list on top, result tabs (ls <pattern> / find) underneath
        self.lists = lists = self.split(files_half, "vertical", theme.LIST, share=theme.TOP_SHARE)
        self.top_frame = top_frame = tk.Frame(lists, bg=theme.LIST)
        results_frame = tk.Frame(lists, bg=theme.LIST)
        lists.add(top_frame, minsize=px(120))
        lists.add(results_frame, minsize=px(90))

        self.tree = self.make_list(top_frame)
        self.bind_sort_headings()    # click a heading to sort by that column

        # Items matched by the terminal's ls <pattern> / find
        self.tree.tag_configure("match", background="#5A4A00")

        self.tree.bind("<Double-1>", lambda e: self.open_path(self.tree))

        # Drag-to-select state
        self.drag_tree = self.tree   # the list being dragged in (top or a result tab)
        self.drag_anchor = None      # index of the row where the drag started
        self.drag_base = ()          # selection kept when Ctrl is held
        self.drag_last_y = 0
        self.autoscroll_job = None
        self.drag_name = None        # (row, x, y) when the drag started on a file's name
        self.moving = None           # the MoveDrag while that file follows the mouse

        # Clipboard: list of Paths, and whether they were copied or cut
        self.file_clipboard = FileClipboard(root.winfo_id())     # shared with Windows
        self.cut_shown = False       # are cut files gray in the list?

        # $sel uses whichever list you selected in last (top or a result tab)
        self.sel_source = self.tree
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.update_toolbar())
        self.tree.bind("<Button-3>", self.on_tree_right_click) # pin to sidebar

        self.build_results(results_frame)
        for widget_class in ("Text", "Entry", "Treeview", "Label", "Button", "Frame"):
            root.bind_class(widget_class, "<ButtonRelease-1>", self.take_keyboard, add="+")

        self.tree.focus_set()

        # Load initial folder
        self.load_directory(self.current_path)

        # Files can be dropped on the list from other programs
        self.drop_target = DropTarget(top_frame.winfo_id())
        self.check_drops()

    def take_keyboard(self, _event):
        """After typing in a web page, a click elsewhere must bring the keys
        back: Windows gave them to Edge, and Tk doesn't ask for them itself."""
        if self.result_tabs and self.focused() is None:
            self.root.focus_lastfor().focus_force()

    @staticmethod
    def split(parent, orient, colour, share=None):
        """A container whose parts are separated by a draggable divider.
        share=0.6 gives the first part 60%, kept when the window is resized
        (dragging the divider changes it)."""
        panes = tk.PanedWindow(parent, orient=orient, bg=colour, sashwidth=px(4),
                               borderwidth=0, opaqueresize=True)
        panes.pack(fill="both", expand=True)
        if share is None:
            return panes

        across = orient == "horizontal"

        def keep_share(_event=None):
            for part in panes.panes():     # a new tab must not push the divider
                panes.nametowidget(part).pack_propagate(False)
            size = panes.winfo_width() if across else panes.winfo_height()
            panes.paneconfigure(panes.panes()[0],
                                **{"width" if across else "height": round(size * share)})

        def remember_share(_event):
            nonlocal share
            size = panes.winfo_width() if across else panes.winfo_height()
            if size > 0 and not any(int(panes.panecget(part, "hide")) for part in panes.panes()):
                share = panes.sash_coord(0)[0 if across else 1] / size
                keep_share()

        panes.bind("<Configure>", keep_share)
        panes.bind("<ButtonRelease-1>", remember_share)
        return panes

    def make_list(self, parent):
        """A file list. The main list and every result tab are made here, so
        they look the same and select the same way: click, Ctrl/Shift+click,
        drag, Ctrl+A. Dragging a name takes that file to a folder
        or another program. The keys work on the files selected in it."""
        tree = ttk.Treeview(parent, columns=("modified", "type", "size"),
                            style="Files.Treeview")
        for col, width, anchor in (("#0", 220, "w"), ("modified", 140, "w"),
                                   ("type", 125, "w"), ("size", 75, "e")):
            tree.heading(col, text=self.HEADING_TEXT[col], anchor=anchor)
            tree.column(col, width=px(width), anchor=anchor,
                        minwidth=px(170 if col == "#0" else 60),
                        stretch=col == "#0")     # extra space goes to the name

        tree.tag_configure("cut", foreground="#6E6E6E")      # Ctrl+X, until pasted
        # About to be deleted by the terminal's rm (waiting for y/N)
        tree.tag_configure("doomed", background="#5A1D1D", foreground="#FFB3AD")

        bar = theme.scrollbar(parent, tree.yview)
        tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)

        self.bind_drag(tree, files=True)
        # $sel follows clicks and keys only: a reload re-selecting rows
        # doesn't count
        tree.bind("<ButtonRelease-1>", lambda e: self.set_sel_source(tree), add="+")
        tree.bind("<KeyRelease>", lambda e: self.set_sel_source(tree))
        def select_everything(_event):
            tree.selection_set(tree.get_children())
            return "break"

        for key, handler in (("a", select_everything), ("x", self.cut_selected),
                             ("v", self.paste_via_terminal)):   # cp / mv in the terminal
            tree.bind(f"<Control-{key}>", handler)
            tree.bind(f"<Control-{key.upper()}>", handler)      # Caps Lock on
        self.bind_copy_keys(tree)
        tree.bind("<Delete>", self.delete_selected)          # rm -r ...
        tree.bind("<F2>", self.rename_selected)              # mv old new
        return tree

    def load_directory(self, path: Path):
        """Clear table and populate with items from the given folder."""
        if not path.exists() or not path.is_dir():
            return

        # Reloading the same folder (the terminal does this after every
        # command) keeps the selection, so $sel still works afterwards
        same_folder = path.resolve() == self.current_path
        keep = self.tree.selection() if same_folder else ()

        before, self.current_path = self.current_path, path.resolve()
        self.address.show(self.current_path)
        self.search.show_hint(self.current_path.name or str(self.current_path))
        title = self.current_path.name or str(self.current_path)
        self.root.title(f"Administrator: {title}" if admin.is_admin() else title)

        if self.terminal is not None:
            if not same_folder and not self.going_back:
                self.terminal.visited.append(before)     # for Back
                self.terminal.undone.clear()
            self.terminal.on_path_change()

        for row in self.tree.get_children():
            self.tree.delete(row)

        try:
            items = self.sort_items(list(self.current_path.iterdir()))
            cut = set(self.clipboard) if self.clipboard_mode == "cut" else ()
            self.cut_shown = bool(cut)

            shell_icons.new_folder_shown()
            for item in items:
                tags = ()
                if item in cut:
                    tags = ("cut",)

                self.tree.insert(
                    "",
                    "end",
                    iid=str(item),
                    **self.row_options(item, item.name),
                    tags=tags,
                )
        except PermissionError:
            pass

        self.tree.selection_set([iid for iid in keep if self.tree.exists(iid)])
        self.finish_reveal()     # "Reveal in folder" from a result tab
        self.update_toolbar()

        # Drop result rows for files that were deleted or moved since
        for tab in getattr(self, "result_tabs", []):
            tree = tab["tree"]
            if tree is None or hasattr(tab["frame"], "rows"):    # a web page, the bin, Changes
                continue
            tree.delete(*[iid for iid in tree.get_children() if not Path(iid).exists()])
            # and undo any red "about to delete" marks (rm answered N)
            for iid in tree.get_children():
                tree.item(iid, tags=())

    @staticmethod
    def row_options(item, label):
        """Icon, name and columns for one file/folder. label is the name shown."""
        try:
            stats = item.stat()
        except OSError:              # a broken link, or a file Windows has locked
            return {"text": label, "image": shell_icons.look_up(item, False)[0],
                    "values": ("", "Can't be read", "")}
        modified = time.strftime("%#m/%#d/%Y %#I:%M %p", time.localtime(stats.st_mtime))
        is_dir = item.is_dir()
        icon, kind = shell_icons.look_up(item, is_dir)
        size = "" if is_dir else FileExplorerApp.size_text(stats.st_size)
        return {"text": label, "image": icon, "values": (modified, kind, size)}

    @staticmethod
    def size_text(size):
        """660 bytes, 2.34 KB, 326 MB ... as File Explorer shows it."""
        if size < 1024:
            return f"{size} bytes"
        for unit in ("KB", "MB", "GB", "TB"):
            size /= 1024
            if size < 1000 or unit == "TB":
                break
        return f"{size:.{2 if size < 10 else 1 if size < 100 else 0}f} {unit}"

    # ------------------------------------------------------------------
    # Result tabs (bottom half): one tab per  ls <pattern>  or  find
    # ------------------------------------------------------------------

    def build_results(self, frame):
        # list of dicts: title, frame, button, tree (None for a web page or a program)
        self.result_tabs = []
        self.active_result = None

        theme.line(frame).pack(fill="x")
        self.result_bar = tk.Frame(frame, bg=theme.LIST, padx=px(8), pady=px(5))
        self.result_bar.pack(side="top", fill="x")
        # Status on the right (shows "Copied 3 items" etc.)
        tk.Label(self.result_bar, textvariable=self.status_var, bg=theme.LIST, fg=theme.MUTED,
                 font=theme.UI_SMALL, padx=px(6), pady=px(4)).pack(side="right")

        START_MENU.load()
        menu = tk.Menu(self.result_bar, tearoff=0)
        menu.configure(postcommand=lambda: self.app_menu(menu))
        plus = theme.IconButton(
            self.result_bar, "new", "Put a program or a web page here",
            lambda: menu.tk_popup(plus.winfo_rootx(), plus.winfo_rooty() + plus.winfo_height()),
            look="List")
        plus.pack(side="left", padx=(0, px(4)))

        self.result_body = tk.Frame(frame, bg=theme.LIST)
        self.result_body.pack(fill="both", expand=True)
        self.result_placeholder = tk.Label(
            self.result_body,
            text="Put a program here with the + button:  Chrome, VS Code, Notepad ...\n"
                 "or type  app notepad     (websites:  web cyberchef)",
            bg=theme.LIST, fg=theme.FAINT, font=theme.UI,
        )
        self.result_placeholder.pack(expand=True)

    def show_results(self, title, paths, base):
        """Open (or refresh) the result tab called title, listing paths.

        Names are shown relative to base, e.g. "sub\\notes.pdf" for find.
        """
        tab = next((t for t in self.result_tabs if t["title"] == title), None)
        if tab is None:
            tab = self.new_result_tab(title)
        tree = tab["tree"]
        tree.delete(*tree.get_children())
        shell_icons.new_folder_shown()
        for path in paths:
            try:
                label = str(path.relative_to(base))
                options = self.row_options(path, label)
            except (OSError, ValueError):
                continue
            tree.insert("", "end", iid=str(path), **options)
        self.select_result_tab(tab)

    def new_result_tab(self, title):
        frame = tk.Frame(self.result_body, bg=theme.LIST)
        tree = self.make_list(frame)
        tree.bind("<Double-1>", lambda e: self.open_path(tree))
        tree.bind("<Button-3>", lambda e: self.on_result_right_click(e, tree))  # Reveal in folder...

        return self.add_result_tab(title, frame, tree)

    def open_bin(self, word):
        """The Recycle Bin tab; with a word, only names that contain it."""
        tab = self.tab_of(recycle_bin.BinView)
        if tab is None:
            view = recycle_bin.BinView(self.result_body, self)
            tab = self.add_result_tab("Recycle Bin", view, view.tree)
        tab["frame"].show(word)
        self.select_result_tab(tab)

    def tab_of(self, view):
        return next((t for t in self.result_tabs if isinstance(t["frame"], view)), None)

    def refresh_bin(self):
        """After rm or restore, if the bin is open."""
        tab = self.tab_of(recycle_bin.BinView)
        if tab is not None:
            tab["frame"].show()

    def open_changes(self):
        """The Changes tab."""
        tab = self.tab_of(revert.ChangesView)
        if tab is None:
            view = revert.ChangesView(self.result_body, self)
            tab = self.add_result_tab("Changes", view, view.tree)
        tab["frame"].show()
        self.select_result_tab(tab)

    def refresh_changes(self):
        """After a command that did something, if the tab is open."""
        tab = self.tab_of(revert.ChangesView)
        if tab is not None:
            tab["frame"].show()

    def drop_selection(self):
        """So that Delete, Cut ... can't act on files picked earlier in the
        file list while you select something in the bin or in Changes."""
        self.tree.selection_set(())
        self.set_sel_source(self.tree)

    def open_web(self, url):
        """Open a website in a tab here. Returns an error message or None."""
        def on_title(text):
            tab["button"].set_text(text if len(text) <= 24 else text[:23] + "…")

        try:
            page = WebTab(self.result_body, url, on_title, self.open_web,
                          self.toggle_web_size)
        except ComError as err:
            self.status_var.set(str(err))
            return str(err)
        tab = self.add_result_tab("Web page", page)
        self.select_result_tab(tab)
        return None

    def open_start_page(self):
        self.open_web(SITES["google"])

    def toggle_web_size(self):
        """Web pages and programs can cover the file list too, each tab by itself."""
        self.active_result["tall"] = not self.active_result["tall"]
        self.fit_results()

    def fit_results(self):
        """Hide the file list while an expanded web page or program is being shown."""
        tab = self.active_result
        is_web = tab is not None and tab["tree"] is None
        self.lists.paneconfigure(self.top_frame, hide=is_web and tab["tall"])
        if is_web:
            tab["frame"].expand_button.set_icon(
                *(("shrink", "Show the file list again") if tab["tall"]
                  else ("expand", "Full height")))

    def add_result_tab(self, title, frame, tree=None):
        tab = {"title": title, "frame": frame, "tree": tree, "tall": False}
        tab["button"] = theme.TabButton(
            self.result_bar, title, on_click=lambda: self.select_result_tab(tab),
            on_close=lambda: self.close_result_tab(tab))
        tab["button"].pack(side="left", padx=(0, px(4)))
        self.result_tabs.append(tab)
        return tab

    def select_result_tab(self, tab):
        self.result_placeholder.pack_forget()
        if self.active_result is not None and self.active_result is not tab:
            self.active_result["frame"].pack_forget()
        self.active_result = tab
        tab["frame"].pack(fill="both", expand=True)
        for t in self.result_tabs:
            t["button"].set_active(t is tab)
        self.fit_results()

    def close_result_tab(self, tab):
        if self.sel_source is tab["tree"]:
            self.sel_source = self.tree
        tab["frame"].destroy()
        tab["button"].destroy()
        self.result_tabs.remove(tab)
        if self.active_result is tab:
            self.active_result = None
            if self.result_tabs:
                self.select_result_tab(self.result_tabs[-1])
            else:
                self.result_placeholder.pack(expand=True)
                self.fit_results()

    def open_path(self, tree):
        """Double-click in a list: go into a folder, open a file."""
        selected = tree.selection()
        if not selected:
            return
        target = Path(selected[0])
        if target.is_dir():
            self.visit(target)
        elif target.exists():
            if self.terminal.is_free():
                self.run_in_terminal(f"open {self.quoted([target])}")
            else:
                os.startfile(target)

    # ------------------------------------------------------------------
    # $sel
    # ------------------------------------------------------------------

    def set_sel_source(self, tree):
        self.sel_source = tree
        if tree is not self.tree:
            # Show the same picks in the top list, so you can see them there
            self.tree.selection_set(
                [iid for iid in tree.selection() if self.tree.exists(iid)])
        self.update_toolbar()

    def selected_paths(self):
        """The files selected in the list you clicked last, in list order."""
        tree = self.sel_source
        if not tree.winfo_exists():
            tree = self.sel_source = self.tree
        rows = tree.get_children()
        return [Path(iid) for iid in sorted(tree.selection(), key=rows.index)]

    def highlight(self, paths):
        """Paint rows yellow (terminal's ls <pattern> / find). Returns how
        many rows were painted. The next reload clears it."""
        first = None
        count = 0
        for path in paths:
            iid = str(path)
            if self.tree.exists(iid):
                self.tree.item(iid, tags=("match",))   # until the next reload
                first = first or iid
                count += 1
        if first:
            self.tree.see(first)
        return count

    def go_up(self):
        parent = self.current_path.parent
        if parent != self.current_path:
            self.visit(parent)

    def go_back(self):
        self.step(self.terminal.visited, self.terminal.undone)

    def go_forward(self):
        self.step(self.terminal.undone, self.terminal.visited)

    def step(self, take_from, add_to):
        """Back / Forward. Each terminal remembers its own folders."""
        while take_from and not take_from[-1].is_dir():
            take_from.pop()                  # deleted since
        if not take_from:
            self.update_toolbar()
            return
        add_to.append(self.current_path)
        self.going_back = True
        self.visit(take_from.pop())
        self.going_back = False

    def on_address_enter(self, _event):
        typed = self.path_var.get().replace('"', "").strip()
        if typed:
            self.visit(typed)
        else:
            self.address.show(self.current_path)

    # ------------------------------------------------------------------
    # Drag to select, or to take a file somewhere else
    # ------------------------------------------------------------------

    def bind_drag(self, tree, files=False):
        """Select rows by dragging. Also used by the Revert and Recycle Bin tabs.
        files=True: dragging a file by its icon or name takes it out instead."""
        tree.bind("<ButtonPress-1>", lambda e: self.on_drag_start(e, files))
        tree.bind("<B1-Motion>", self.on_drag_motion)
        tree.bind("<ButtonRelease-1>", self.on_drag_end)
        if files:
            tree.bind("<Escape>", lambda e: self.stop_moving())

    @staticmethod
    def rows_shown(tree):
        """All rows from top to bottom, with those inside open ones."""
        rows = []
        for row in tree.get_children():
            rows.append(row)
            if tree.item(row, "open"):
                rows += tree.get_children(row)
        return rows

    @staticmethod
    def name_at(tree, x, y):
        """The row whose icon or name is at this place, or None."""
        row = tree.identify_row(y)
        if not row or tree.identify_column(x) != "#0":
            return None
        _, top, _, height = tree.bbox(row, "#0")
        part = tree.identify_element(x, top + height // 2)     # no gaps between the names
        return row if "text" in part or "image" in part else None

    def on_drag_start(self, event, files=False):
        self.drag_tree = event.widget
        self.drag_name = None
        # Clicks on the column headings are for resizing/sorting, not selecting,
        # and the small arrow opens a row
        if (self.drag_tree.identify_region(event.x, event.y) in ("heading", "separator")
                or "indicator" in self.drag_tree.identify_element(event.x, event.y)):
            self.drag_anchor = None
            return

        name = self.name_at(self.drag_tree, event.x, event.y) if files else None
        if name and not event.state & 0x0005:         # Shift and Ctrl are for selecting
            self.drag_name = (name, event.x, event.y)
            self.drag_anchor = None
            return

        rows = self.rows_shown(self.drag_tree)
        row = self.drag_tree.identify_row(event.y)
        if row:
            self.drag_anchor = rows.index(row)
        else:
            # Clicked the empty space below the last row
            self.drag_anchor = len(rows) - 1 if rows else None
            self.drag_tree.selection_set(())

        # With Ctrl held, dragging adds to what was already selected
        ctrl_held = event.state & 0x0004
        self.drag_base = self.drag_tree.selection() if ctrl_held else ()
        self.drag_last_y = event.y

    def stop_moving(self):
        if self.moving is not None:
            self.moving.cancel()
            self.moving = None

    def take_out(self, tree, path):
        """To another program. The file follows the mouse until the button is let go. The window
        waits meanwhile; programs in the terminals go on."""
        self.moving = None
        self.set_sel_source(tree)     # Windows keeps the click, so do its work here
        self.drop_target.closed_for_now = True
        try:
            copied = drag_out(self.root.winfo_id(), path)
        except ComError:
            self.status_var.set(f"Can't drag '{path.name}'. Is it still there?")
            return
        finally:
            self.drop_target.closed_for_now = False
        if copied:
            self.status_var.set(f"Gave a copy of '{path.name}' to another program")

    def on_drag_motion(self, event):
        if self.drag_name:
            name, x, y = self.drag_name
            if max(abs(event.x - x), abs(event.y - y)) > px(5):      # not just a shaky click
                self.drag_name = None
                tree, path = event.widget, Path(name)
                self.moving = MoveDrag(self, path, lambda: self.take_out(tree, path))
            return "break"
        if self.moving is not None:
            return "break"
        if self.drag_anchor is None:
            return
        self.drag_last_y = event.y
        self.select_range_to(event.y)

        # Start auto-scrolling if the mouse left the top or bottom edge
        outside = event.y < 0 or event.y > self.drag_tree.winfo_height()
        if outside and self.autoscroll_job is None:
            self.autoscroll()

    def on_drag_end(self, event):
        self.drag_anchor = self.drag_name = None
        if self.moving is not None:
            moving, self.moving = self.moving, None
            folder = moving.drop(event.x_root, event.y_root)
            if folder is not None:
                self.bring_here([moving.path], cut=True, folder=folder)
        if self.autoscroll_job is not None:
            self.root.after_cancel(self.autoscroll_job)
            self.autoscroll_job = None

    def select_range_to(self, y):
        """Select every row between the drag anchor and the row at height y."""
        rows = self.rows_shown(self.drag_tree)
        if not rows:
            return

        # Clamp y inside the widget, so dragging past an edge
        # picks the first or last visible row
        height = self.drag_tree.winfo_height()
        row = self.drag_tree.identify_row(min(max(y, 1), height - 1))
        current = rows.index(row) if row else len(rows) - 1

        low, high = sorted((self.drag_anchor, current))
        # Only rows of the same kind: a drag over files that touches the step (or
        # day) above them must not select everything in it
        parent = self.drag_tree.parent
        inside = bool(parent(rows[min(self.drag_anchor, len(rows) - 1)]))
        selected = set(self.drag_base) | {row for row in rows[low:high + 1]
                                          if bool(parent(row)) == inside}
        self.drag_tree.selection_set(list(selected))

    def autoscroll(self):
        """Keep scrolling while the mouse is held above or below the list."""
        y = self.drag_last_y
        if y < 0:
            self.drag_tree.yview_scroll(-1, "units")
        elif y > self.drag_tree.winfo_height():
            self.drag_tree.yview_scroll(1, "units")
        else:
            self.autoscroll_job = None
            return
        self.select_range_to(y)
        self.autoscroll_job = self.root.after(50, self.autoscroll)

    # ------------------------------------------------------------------
    # Select all, Cut, Copy
    # ------------------------------------------------------------------

    def select_all(self, event=None):
        self.tree.selection_set(self.tree.get_children())
        return "break"

    def cut_selected(self, _event=None):
        self.put_on_clipboard("cut")
        return "break"

    def put_on_clipboard(self, mode):
        selected = self.selected_paths()      # top list or a result tab
        if not selected:
            return
        if not self.file_clipboard.put(selected, mode == "cut"):
            self.status_var.set("Another program is using the clipboard. Try again.")
            return

        # Refresh so cut items turn gray (and old cut marks disappear)
        keep = self.tree.selection()
        self.load_directory(self.current_path)
        self.tree.selection_set([iid for iid in keep if self.tree.exists(iid)])

        verb = "Copied" if mode == "copy" else "Cut"
        self.status_var.set(f"{verb} {self.count_text(len(selected))} - "
                            "Paste runs cp / mv in the terminal")
        self.update_toolbar()

    @staticmethod
    def free_name(folder: Path, name: str) -> Path:
        """Return folder/name, or 'name - Copy', 'name - Copy (2)'... if taken."""
        target = folder / name
        if not target.exists():
            return target

        stem, suffix = Path(name).stem, Path(name).suffix
        if (folder / name).is_dir():
            stem, suffix = name, ""   # folders like "v1.2" have no extension

        n = 1
        while True:
            label = " - Copy" if n == 1 else f" - Copy ({n})"
            target = folder / f"{stem}{label}{suffix}"
            if not target.exists():
                return target
            n += 1

    @staticmethod
    def count_text(n):
        return f"{n} item" if n == 1 else f"{n} items"


def main():
    from terminal_tabs import TerminalTabs   # pylint: disable=import-outside-toplevel

    # Both must come before the window exists. The name makes Windows show our
    # icon in the taskbar instead of Python's; install.ps1 uses the same one.
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("project8")
    folder = admin.folder_from_start(sys.argv[1:])
    if folder is not None:
        one_window.wait_until_closed()
    elif one_window.show_open_window():
        return                       # project8 is already open: use that window
    theme.sharp_text()
    root = tk.Tk()
    theme.setup(root)
    theme.style_window(root)
    one_window.mark(root)
    app = FileExplorerApp(root)
    if folder is not None:
        app.load_directory(folder)   # where the old window was
    # The right half of the same window. It starts with a real Linux terminal,
    # or project8's own one if WSL isn't installed.
    TerminalTabs(root, app, "linux" if wsl_bridge.wsl_available() else None)
    root.mainloop()


if __name__ == "__main__":
    main()
`````

### cli_interface.py

`````python
"""A cmd-style terminal that shares its current folder with the GUI.

Built-in commands (handled here, so they can talk to the GUI):
    cd / chdir   change folder -> the GUI follows
                 cd alone goes to C:\\, cd ~ to your user folder, cd d: to D:\\
    ls [pattern] list the folder. With a pattern (ls *.txt) the matches open
                 in a tab in the file list and turn yellow in its list
    find <name>  search this folder and the ones inside it, e.g.  find *.pdf
                 (results open in a tab in the file list)
    web <site>   open a website in a tab under the file list, e.g.
                 web cyberchef   web example.com   web what is rot13
    app <name>   put the window of a program in a tab under the file list, e.g.
                 app chrome   app vscode   app notepad   (again: another window)
    pwd          print the current folder
    cls / clear  clear the screen
    rm [-r] [-f] <files>
                 move files to the Recycle Bin, e.g.  rm *.tmp
                 -r  also folders    -f  don't ask y/N
                 rm on its own deletes what is selected in the file list
    trash [word] the Recycle Bin, one folder per day (word: only those names)
    restore <name>       put a deleted file back where it was (the newest one)
    restore 2026-12-19   ... or everything deleted that day
    changes      what each command added, removed or moved, in numbered steps
    revert 5             take back step 5     (revert 5-10: steps 5 to 10)
                 then select the files in the Revert tab and answer y
    cat <file>   show a file in its own tab below (read-only)
    vi <file>    edit a file in its own tab below (Ctrl+S save+close, Esc back)
    vi / cat     on their own: open each file selected in the file list
    :w :wq :q!   save / save+close / discard+close the vi tab being shown
    close        close the tab being shown
    help         list these commands
    exit         close this terminal (the last one closes the program)

Linux-style, like WSL (see unix_commands.py):
    mv [-f -n] <from>... <to>        move / rename   (replacing asks first)
    cp [-r -f -n] <from>... <to>     copy, -r for folders
    mkdir [-p] / rmdir / touch       make folders / remove empty ones / make files
    head / tail [-n N] <file>        first / last lines
    grep [-i -n -v -l -c -r] <pattern> [files]   search inside files
    wc [-l -w -c] <file>             count lines, words, bytes
    which / open / history           find a command / open in Windows / past commands
    zip <name.zip> <files>           pack files and folders, e.g.  zip notes.zip @
    unzip <file.zip> [<folder>]      unpack here, or into the folder
                                     -l list only   -o replace   -P <password>
    stat [file]                      size, type and dates of a file or folder
    ls -l                            long listing with sizes and dates

Anything else is run by cmd.exe in the current folder (dir, echo,
python script.py ...), and its output is printed here. Commands Windows
doesn't have (file, strings, exiftool ...) run in Linux via WSL instead,
and apt / sudo open their own Kali window, since they ask for a password.
    linux <command>   always run in Linux, e.g.  linux echo hi | tr a-z A-Z

Whatever a command prints shows in the Output tab below. Older output stays
above it: scroll up, or use Past commands.

+ next to the terminal's tab opens another terminal. Each has its own folder,
output and history. Linux, PowerShell and Command Prompt there are real
terminals, for programs you type into: nc, gdb, ssh, vim, python ...

A command that runs longer than a second (a server, a long script, zip ...)
moves to its own tab, so you can keep typing here. To stop it, click in its
tab and press Ctrl+C. Once it has ended, Ctrl+C or x closes the tab.

Ctrl+C       stop the running command (nothing running: clears the line)
Ctrl+Shift+C / Ctrl+Shift+V   copy / paste, for text and for files

@  or $sel   the files selected in the GUI, e.g.  vi @   rm @   python x.py @
Tab          complete a command, file or folder name (again: list the choices)
"""

import codecs
import fnmatch
import glob
import os
import shlex
import re
import time
import tkinter as tk
from tkinter import messagebox
from datetime import datetime
from pathlib import Path

import admin
import recycle_bin
import theme
import wsl_bridge
from changes import Change
from completion import ONLY_FOLDERS, PROGRAMS, words_for
from recycle_bin import recycle
from revert import RevertCommands
from running import Running
from theme import px
from unix_commands import UNIX_COMMANDS, UnixCommands
from web_tab import SITES, to_url

MAX_PROMPT = 40                   # longer folder paths are shortened in the prompt
MAX_WRAP = 20_000                 # files with a longer line than this don't wrap
MAX_VIEW_SIZE = 5 * 1024 * 1024   # don't load files bigger than 5 MB

TAG_COLOURS = {
    "dir": "#64A8FF",
    "error": "#FF6961",
    "dim": theme.TERM_MUTED,
    "placeholder": "#6E6E73",
}

PLACEHOLDER = (
    "\n  Output of your commands shows up here (ls, python3 x.py, ...)\n"
    "  Scroll up, or use Past commands, to see older output\n\n"
    "  cat <file>   open a file in a read-only tab\n"
    "  vi <file>    open a file in an editor tab\n"
    "               Ctrl+S save+close, or Esc back, then :wq or :q!\n"
    "  vi @         one tab per file selected in the file list\n"
    "  close        close the tab being shown\n"
)

# $sel, or a lone @ (not part of a name like me@x.com), means "the selection"
SEL_PATTERN = re.compile(r"\$sel\b|(?<!\S)@(?!\S)", re.IGNORECASE)

PAST_COMMANDS = 20         # shown in the Past commands menu
MAX_OUTPUT_LINES = 20_000  # the Output tab keeps the latest ones
OWN_TAB_SECONDS = 1       # a command still running after this gets its own tab
STOP_SECONDS = 4          # after Ctrl+C: how long to wait for it to end

FIND_LIMIT = 500          # find stops after this many results...
FIND_SECONDS = 5          # ...or after this long
FIND_SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv"}   # huge, rarely wanted


MAX_BINARY_VIEW = 256 * 1024   # binary files: show only the start (long
                                # lines with no newlines make Tk very slow)
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")   # all but \t and \n


def _hex_bytes(err):
    """Decode error handler: show a byte that isn't valid UTF-8 as <8f>."""
    bad = err.object[err.start:err.end]
    return "".join(f"<{b:02x}>" for b in bad), err.end


codecs.register_error("vim_hex", _hex_bytes)


def binary_to_text(data):
    """Turn raw bytes into text you can look at, like vim does.

    Readable UTF-8 stays as it is, control bytes become ^@ ^A ... ^? and
    bytes that aren't UTF-8 become <8f>.
    """
    text = data.decode("utf-8", errors="vim_hex").replace("\r\n", "\n")
    return CONTROL_CHARS.sub(
        lambda m: "^?" if m.group() == "\x7f" else "^" + chr(ord(m.group()) + 64),
        text,
    )


def quote_if_needed(name):
    """Put "quotes" around a name cmd would otherwise split or misread."""
    return f'"{name}"' if any(c in name for c in " &()^,;=!%+'") else name


CD_PATTERN = re.compile(r"^\s*(cd|chdir)(?=$|[\s\\./])\s*(.*)$", re.IGNORECASE)


NOT_ALLOWED = (5, 120)            # what recycle answers when Windows refuses


def to_bin(paths, free_name):
    """Delete: into today's folder in the Recycle Bin. 0, or an error code."""
    return recycle_bin.delete(paths, free_name, recycle)


class Tab:
    """One tab of the bottom half: Output, a cat / vi file, or a command."""

    def __init__(self, kind, path=None):
        self.kind = kind             # "output", "cat", "vi" or "process"
        self.path = path             # the file (cat and vi)
        self.run = None              # the command (process)
        self.shows_port = False      # its button says  server :8000
        self.encoding = "utf-8"      # how to write it back (vi)
        self.newline = "\n"
        self.frame = None            # the page shown when the tab is active
        self.text = None
        self.gutter = None           # line numbers (files only)
        self.button = None           # the tab's button in the bar
        self.binary = False          # shown with ^@ / <8f>, read-only
        self.reading = False         # shown in the reading view


class TerminalPane(UnixCommands, RevertCommands):
    real = False                     # True for a RealTerminal

    def __init__(self, root, app, top, bottom):
        """top and bottom: where its console and its output tabs go. They are
        shown by TerminalTabs."""
        self.root = root
        self.app = app               # the FileExplorerApp (shares current_path)
        self.folder = app.current_path   # where this terminal is while not shown
        self.visited = []            # folders for the Back button
        self.undone = []             # and for Forward
        self.closed = False
        self.number = 0              # its tab, filled in by TerminalTabs
        self.button = None

        self.history = []
        self.history_pos = 0
        self.busy = False            # True while a command is running
        self.reverting = None        # the Revert this terminal waits for (revert.py)
        self.came_from = None        # the terminal to go back to after a y/N answer
        self.last_line = ""          # printed last, for the status text then
        self.notes = []              # what the command did to files (Change)
        self.step_line = ""          # the command, as the Changes tab shows it
        self.unseen_error = None     # printed while another terminal was shown
        self.pending_answer = None   # function waiting for a y/N answer (rm)
        self.running = None          # the cmd.exe / Linux command running now
        # While a command runs, what it prints is copied to the Output tab.
        # capture_header is the "C:\...>command" line shown at its top.
        self.capture_header = None
        self.capture_started = False
        # Paths to paint yellow in the GUI once the command finishes
        self.pending_highlight = None
        self.output_start = "1.0"     # where the running command's output began
        self.typed_line = ""           # the last command as typed (before @)

        # 1. Console on top, output underneath
        self.console = console_frame = tk.Frame(top, bg=theme.TERM)
        self.viewer = viewer_frame = tk.Frame(bottom, bg=theme.TERM)

        # 2. The text area that acts as the console
        self.text = self.dark_text(console_frame, wrap="char")
        bar = theme.scrollbar(console_frame, self.text.yview, look="Dark")
        self.text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)

        # 3. The tabbed display (Output, cat, vi)
        self.build_viewer(viewer_frame)

        # 4. Keys
        self.text.bind("<Configure>", lambda e: self.text.see("end"))   # resized
        self.text.bind("<Key>", self.on_key)
        app.bind_copy_keys(self.text)    # Ctrl+Shift+C / V, and Ctrl+C = stop
        self.text.bind("<Return>", self.on_enter)
        self.text.bind("<BackSpace>", self.on_backspace)
        self.text.bind("<Left>", self.on_left)
        self.text.bind("<Home>", self.on_home)
        self.text.bind("<Up>", lambda e: self.history_step(-1))
        self.text.bind("<Down>", lambda e: self.history_step(1))
        self.text.bind("<Tab>", self.on_tab)
        PROGRAMS.load()
        self.text.bind("<<Cut>>", self.on_cut)
        self.text.bind("<<Paste>>", self.on_paste)

        # 5. Commands from the GUI's buttons
        self.command_queue = []          # commands from the GUI, waiting their turn
        self.saved_input = None          # what you were typing when they came

        self.write("project8 terminal - type 'help' for built-in commands\n\n")
        self.show_prompt()

    @property
    def cwd(self):
        """This terminal's folder: the file list's, while it is shown."""
        return self.app.current_path if self.app.terminal is self else self.folder

    def go_to(self, folder):
        if self.app.terminal is self:
            self.app.load_directory(folder)
        else:
            self.folder = folder.resolve()
            self.on_path_change()

    @staticmethod
    def dark_text(parent, **options):
        """A text area in the terminal's colours, with the output colours."""
        text = tk.Text(parent, bg=theme.TERM, fg=theme.TERM_TEXT,
                       insertbackground=theme.TERM_TEXT, insertwidth=px(2),
                       selectbackground=theme.TERM_SELECT, font=theme.MONO,
                       borderwidth=0, highlightthickness=0,
                       padx=px(12), pady=px(10), **options)
        for name, colour in TAG_COLOURS.items():
            text.tag_configure(name, foreground=colour)
        text.tag_configure("header", foreground=theme.ACCENT, background=theme.TERM_HEADER,
                           spacing1=px(4), spacing3=px(4))
        text.tag_configure("huge", wrap="none")
        text.tag_raise("sel")
        return text

    # ------------------------------------------------------------------
    # Display area (bottom half): one tab per thing being shown
    # ------------------------------------------------------------------
    #   Output       always there, reused: what the last command printed
    #   cat: <file>  read-only view, one tab per file
    #   python x.py  a command that is taking a while; Ctrl+C in it stops it
    #   server :8000 the same, once it has opened a port
    #   vi: <file>   editor, one tab per file; stays open until :wq / :q!

    def build_viewer(self, frame):
        self.tabs = []
        self.active = None           # the tab being shown

        # Bar: tab buttons on the left, key hints on the right
        bar = tk.Frame(frame, bg=theme.TERM, padx=px(8), pady=px(4))
        bar.pack(side="top", fill="x")

        def button(icon, tip, command, label=""):
            b = theme.IconButton(bar, icon, tip, command, label, look="Term")
            b.pack(side="right")
            return b

        self.expand_button = button("expand", "Full height", lambda:
                                    self.app.terminals.set_full_height(
                                        not self.app.terminals.full_height))
        if self.app.terminals.full_height:
            self.app.terminals.set_full_height(False)
        button("read", "Reading view: easier for long text",
               lambda: self.set_reading(self.active, not self.active.reading))
        self.next_button = button("next", "Next command's output", lambda: self.step_block(1))
        self.previous_button = button("previous", "Previous command's output",
                                      lambda: self.step_block(-1))
        self.past_button = button("history", "Output of past commands", self.past_menu,
                                  "Past commands")
        self.view_hint = tk.Label(bar, bg=theme.TERM, fg=theme.TERM_MUTED, font=theme.UI_SMALL,
                                  anchor="e", padx=px(6))
        self.view_hint.pack(side="right")
        self.view_hint.bind("<Button-1>", lambda e: self.stop(self.shown_run()))
        self.tab_bar = tk.Frame(bar, bg=theme.TERM)
        self.tab_bar.pack(side="left")

        def fit(event):                      # leave room for the tabs
            wide = event.width > px(560)
            self.past_button.show_label(wide)
            if wide:
                self.view_hint.pack(side="right")
            else:
                self.view_hint.pack_forget()

        bar.bind("<Configure>", fit)

        # Only the active tab's page is packed in here at a time
        self.tab_body = tk.Frame(frame, bg=theme.TERM)
        self.tab_body.pack(fill="both", expand=True)

        self.blocks = []             # the commands in the Output tab: (mark, command)
        self.block_shown = 0         # which one is at the top
        self.blocks_made = 0
        self.output_tab = self.new_tab("output")
        self.spacer = None           # made by new_block
        self.output_tab.text.bind("<Configure>", lambda e: self.fit_spacer(), add="+")
        self.clear_output()
        self.select_tab(self.output_tab)

    def new_tab(self, kind, path=None, run=None):
        """Make a tab's page and its button in the bar."""
        tab = Tab(kind, path)
        tab.run = run
        is_file = kind in ("cat", "vi")
        tab.frame = tk.Frame(self.tab_body, bg=theme.TERM)
        tab.text = self.dark_text(tab.frame, wrap="word",
                                  undo=kind == "vi", spacing2=px(2), spacing3=px(2))
        tab.text.bind("<Configure>", lambda e: self.fit_margins(tab))
        yscroll = theme.scrollbar(tab.frame, tab.text.yview, look="Dark")
        yscroll.pack(side="right", fill="y")
        if not is_file:
            tab.text.configure(yscrollcommand=yscroll.set)
        else:
            # Files get line numbers, drawn beside the first row of each line
            # (a long line wraps over several rows, so it can be selected whole)
            tab.gutter = tk.Canvas(tab.frame, width=px(52), bg=theme.TERM,
                                   highlightthickness=0, bd=0)
            tab.gutter.pack(side="left", fill="y")

            def redraw(_event=None):
                tab.text.after_idle(self.update_gutter, tab)

            def on_scrolled(first, last):
                yscroll.set(first, last)
                redraw()

            tab.text.configure(yscrollcommand=on_scrolled)
            for event in ("<Configure>", "<KeyRelease>"):
                tab.text.bind(event, redraw, add="+")
        tab.text.pack(side="left", fill="both", expand=True)
        tab.text.bind("<Escape>", lambda e: self.back_to_console())
        self.app.bind_copy_keys(tab.text)

        if kind == "vi":
            def on_save(_event):
                # Ctrl+S = save and close (like :wq); :w saves and keeps it
                if self.save_tab(tab):
                    self.close_tab(tab, force=True)
                    # Carry on with the next vi tab (vi @), else the terminal
                    if self.active.kind == "vi":
                        self.active.text.focus_set()
                    else:
                        self.text.focus_set()
                return "break"
            tab.text.bind("<Control-s>", on_save)
            tab.text.bind("<Control-S>", on_save)
            tab.text.bind("<<Modified>>", lambda e: self.update_tab_title(tab))

        # The button in the bar: click the name to show it, x to close it
        tab.button = theme.TabButton(
            self.tab_bar, "", on_click=lambda: self.on_tab_click(tab),
            on_close=None if kind == "output" else lambda: self.close_tab(tab), look="Term")
        tab.button.pack(side="left", padx=(0, px(4)))

        self.tabs.append(tab)
        self.update_tab_title(tab)
        return tab

    def on_tab_click(self, tab):
        self.select_tab(tab)
        if tab.kind == "process":
            tab.text.focus_set()             # ready for Ctrl+C

    def select_tab(self, tab):
        if self.active is not None and self.active is not tab:
            self.active.frame.pack_forget()
        self.active = tab
        tab.frame.pack(fill="both", expand=True)
        for t in self.tabs:
            t.button.set_active(t is tab)
        self.update_hint()

    def close_tab(self, tab, force=False):
        """Close a file tab (asks first if it has unsaved edits), or a command's
        tab, which stops the command.

        The Output tab can't be closed; closing it just empties it.
        Returns True if the tab went away.
        """
        if tab.kind == "output":
            self.clear_output()
            return True
        if not force and self.has_unsaved(tab):
            if not messagebox.askyesno(
                "Unsaved changes",
                f"{tab.path.name} has unsaved changes.\nDiscard them?",
                parent=self.root,
            ):
                return False
        if tab.run is not None:
            tab.run.stop()
            if tab.run.before is not None:   # once it has really stopped
                self.root.after(1500, self.record, tab.run)
        tab.frame.destroy()
        tab.button.destroy()
        self.tabs.remove(tab)
        if self.active is tab:
            self.active = None
            self.select_tab(self.tabs[-1])
        self.update_hint()                   # the process button may go grey
        return True

    def find_tab(self, path):
        return next((t for t in self.tabs if t.path == path), None)

    def has_unsaved(self, tab):
        return tab.kind == "vi" and tab.text.edit_modified()

    def update_tab_title(self, tab):
        if tab.kind == "output":
            name = "Output"
        elif tab.kind == "process":
            line = tab.run.line
            name = line if len(line) <= 22 else line[:21] + "…"
            if tab.run.port:
                name = f"server :{tab.run.port}"
            if tab.run.ended:
                name += "  ✓" if tab.run.code == 0 and tab.run.stop_time is None else "  ✗"
        else:
            name = f"{tab.kind}: {tab.path.name}"
            if self.has_unsaved(tab):
                name += " *"
            if tab.kind == "vi" and not tab.path.exists():
                name += " [New]"
            if tab.binary:
                name += " [binary]"
        tab.button.set_text(name)
        if tab is self.active:
            self.update_hint()

    def update_hint(self):
        self.app.terminals.refresh()
        on_output = self.active.kind == "output"
        self.previous_button.set_enabled(bool(self.blocks) and not (on_output and self.block_shown == 0))
        self.next_button.set_enabled(on_output and self.block_shown < len(self.blocks) - 1)
        self.past_button.set_enabled(bool(self.blocks))
        run = self.shown_run()
        if run is not None:
            if run.stop_time is not None:
                text = "Stopping..."
            else:
                text = f"●  {run.seconds()}s   Stop (Ctrl+C)"
            self.view_hint.configure(text=text, fg="#FF9F0A", cursor="hand2")
            return
        hints = {
            "output": "",
            "cat": "read-only",
            "process": "ended",
            "vi": "Ctrl+S save+close",
        }
        self.view_hint.configure(text=hints[self.active.kind], fg=theme.TERM_MUTED,
                                 cursor="")

    def update_gutter(self, tab):
        """Draw the numbers of the lines being shown."""
        if tab.gutter is None or not tab.gutter.winfo_exists():
            return
        tab.gutter.delete("all")
        right = tab.gutter.winfo_width() - px(8)
        line = int(tab.text.index("@0,0").split(".")[0])
        last = int(tab.text.index(f"@0,{tab.text.winfo_height()}").split(".")[0])
        for number in range(line, last + 1):
            box = tab.text.dlineinfo(f"{number}.0")     # None: starts above the top
            if box:
                tab.gutter.create_text(right, box[1], text=str(number), anchor="ne",
                                       font=theme.MONO, fill="#6E6E73")

    def set_tab_text(self, tab, content, tag=None):
        if tab.gutter is not None:
            # Tk gets very slow wrapping a huge line (a big base64 blob)
            longest = max(map(len, content.split("\n")))
            tab.text.configure(wrap="none" if longest > MAX_WRAP else "word")
        tab.text.configure(state="normal")
        tab.text.delete("1.0", "end")
        tab.text.insert("1.0", content, tag)
        tab.text.edit_reset()            # clear undo history
        tab.text.edit_modified(False)
        tab.text.mark_set("insert", "1.0")
        tab.text.see("1.0")
        if tab.kind != "vi":
            tab.text.configure(state="disabled")
        self.update_gutter(tab)
        self.update_tab_title(tab)

    # The Output tab: one block per command, the newest at the bottom -------

    def mirror_to_output(self, s, tag=None):
        """Copy what a command prints into its block in the Output tab."""
        out = self.output_tab
        if not self.capture_started:
            self.capture_started = True
            self.new_block(self.capture_header)
            self.select_tab(out)
        self.append(out.text, s, tag, "tail")

    def new_block(self, header):
        """Start the output of one command: a coloured line, then what it
        prints. The earlier ones stay above it."""
        text = self.output_tab.text
        text.configure(state="normal")
        if not self.blocks:
            text.delete("1.0", "end")
            text.insert("1.0", "\n")
            # Empty space under the last output, so it can start at the top of
            # the page even when it is short. Older output is above it.
            self.spacer = tk.Frame(text, bg=theme.TERM, width=1, height=1)
            text.window_create("2.0", window=self.spacer)
            text.mark_set("tail", "1.0")     # output goes in here, before the spacer
        elif text.compare("tail", ">", "1.0"):
            if text.get("tail -1c") != "\n":
                text.insert("tail", "\n")
            text.insert("tail", "\n")
        self.blocks_made += 1
        mark = f"block{self.blocks_made}"
        text.mark_set(mark, "tail")
        text.mark_gravity(mark, "left")
        text.insert("tail", header, "header")
        text.configure(state="disabled")
        self.blocks.append((mark, header.strip()))
        self.show_block(len(self.blocks) - 1)

    def show_block(self, number):
        """Scroll so that this command's output starts at the top."""
        if self.blocks:
            self.block_shown = max(0, min(number, len(self.blocks) - 1))
            self.fit_spacer()
            self.output_tab.text.yview(self.blocks[self.block_shown][0])

    def fit_spacer(self):
        text = self.output_tab.text
        if self.blocks and text.winfo_height() > 1:
            used = text.count(self.blocks[-1][0], "tail", "update", "ypixels") or 0
            used = used[0] if isinstance(used, tuple) else used
            self.spacer.configure(height=max(1, text.winfo_height() - used))

    def step_block(self, step):
        if self.active is self.output_tab:
            self.show_block(self.block_shown + step)
        else:
            self.show_block(len(self.blocks) - 1)
        self.select_tab(self.output_tab)

    def past_menu(self):
        menu = tk.Menu(self.root, tearoff=0)

        def go(number):
            self.select_tab(self.output_tab)
            self.show_block(number)
            self.update_hint()

        for number in reversed(range(max(0, len(self.blocks) - PAST_COMMANDS), len(self.blocks))):
            command = self.blocks[number][1].split(">", 1)[-1]
            menu.add_command(label=command[:70], command=lambda number=number: go(number))
        menu.add_separator()
        menu.add_command(label="Clear the output", command=self.clear_output)
        button = self.past_button
        menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def clear_output(self):
        self.blocks.clear()
        self.block_shown = 0
        self.set_tab_text(self.output_tab, PLACEHOLDER, tag="placeholder")
        if self.active is not None:
            self.update_hint()

    def take_block(self):
        """Remove the newest block from the Output tab and return its text."""
        text = self.output_tab.text
        mark, _header = self.blocks.pop()
        shown = text.get(mark, "tail")
        if self.blocks:
            text.configure(state="normal")
            text.delete(mark, "tail")
            text.configure(state="disabled")
            self.show_block(len(self.blocks) - 1)
        else:
            self.clear_output()
        return shown

    # Reading view: for pages of sentences instead of code -------------------

    @staticmethod
    def is_wordy(content):
        """Mostly long lines of words, like notes or an article."""
        lines = [line for line in content.split("\n") if line.strip()]
        long = [line for line in lines if len(line) > 110 and line.count(" ") > len(line) / 12]
        return len(long) >= 2 and sum(map(len, long)) > sum(map(len, lines)) / 2

    def set_reading(self, tab, on):
        """A normal font with more room between lines and paragraphs."""
        tab.reading = on
        tab.text.configure(font=theme.READING if on else theme.MONO,
                           spacing2=px(5 if on else 2), spacing3=px(9 if on else 2))
        self.fit_margins(tab)
        if tab is self.output_tab:
            self.fit_spacer()
        tab.text.after_idle(self.update_gutter, tab)

    @staticmethod
    def fit_margins(tab):
        """Lines of about 80 letters are easiest to follow, so a wide page
        gets wide margins in the reading view."""
        space = (tab.text.winfo_width() - px(620)) // 2
        wanted = max(px(20), space) if tab.reading else px(12)
        if int(str(tab.text.cget("padx"))) != wanted:
            tab.text.configure(padx=wanted)

    def back_to_console(self):
        if self.app.terminals.full_height:
            self.app.terminals.set_full_height(False)
        self.text.focus_set()

    @staticmethod
    def append(text, s, tag=None, where="end-1c"):
        """Add output to the Output tab (at its "tail") or a command's tab."""
        follow = text.yview()[1] > 0.999         # not if you scrolled up to read
        text.configure(state="normal")
        text.insert(where, s, tag)
        if len(text.get(f"{where} linestart", where)) > MAX_WRAP or len(s) > MAX_WRAP:
            # Tk gets very slow wrapping a huge line, so that one stays unwrapped
            text.tag_add("huge", f"{where} -{len(s)}c linestart", where)
        extra = int(text.index("end").split(".")[0]) - MAX_OUTPUT_LINES
        if extra > 1000:
            text.delete("1.0", f"{extra}.0")
            text.insert("1.0", f"(only the last {MAX_OUTPUT_LINES:,} lines are kept)\n", "dim")
        text.configure(state="disabled")
        if follow and where != "tail":
            text.see("end")

    def open_file_tab(self, arg, editable):
        """Open a file in its own tab. Used by cat and vi."""
        name = arg.replace('"', "").strip()
        if not name:
            self.write(f"usage: {'vi' if editable else 'cat'} <file>\n", "error")
            return
        path = (self.cwd / name).resolve()

        if path.is_dir():
            self.write(f"{name}: is a folder\n", "error")
            return
        if not path.exists() and not editable:
            self.write(f"{name}: no such file\n", "error")
            return

        # Already open in vi: just show it (don't throw away the edits)
        existing = self.find_tab(path)
        if existing is not None and existing.kind == "vi":
            self.select_tab(existing)
            existing.text.focus_set()
            return

        for pane in self.app.terminals.items:
            other = pane.find_tab(path)
            if editable and pane is not self and other is not None and other.kind == "vi":
                self.write(f"{name}: already being edited in terminal {pane.number}\n", "error")
                return

        content, encoding, newline = "", "utf-8", "\r\n"   # defaults for a new file
        binary = False
        if path.exists():
            try:
                if path.stat().st_size > MAX_VIEW_SIZE:
                    self.write(f"{name}: file is larger than 5 MB\n", "error")
                    return
                data = path.read_bytes()
            except OSError as err:
                self.write(f"{name}: {err.strerror}\n", "error")
                return
            binary = b"\x00" in data[:8192]
        if binary:
            # Show the bytes the way vim does, but read-only: saving the
            # ^@ / <8f> stand-ins would write those characters, not the
            # original bytes, and break the file.
            content = binary_to_text(data[:MAX_BINARY_VIEW])
            editable = False
            note = "first 256 KB, " if len(data) > MAX_BINARY_VIEW else ""
            self.write(f"{name}: binary file, opened read-only ({note}"
                       "^@ = byte 0, <8f> = byte 0x8f)\n", "dim")
        elif path.exists():
            # Try UTF-8 first, then GBK (common for Chinese Windows files).
            # latin-1 accepts any bytes, so it is the last resort.
            # Keep a BOM only if the file had one: "utf-8-sig" also reads
            # BOM-less files, but would then add a BOM when saving.
            utf8 = "utf-8-sig" if data.startswith(codecs.BOM_UTF8) else "utf-8"
            for encoding in (utf8, "gbk", "latin-1"):
                try:
                    content = data.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
            newline = "\r\n" if b"\r\n" in data else "\n"
            content = content.replace("\r\n", "\n")

        if existing is not None:             # a cat tab
            if not editable:
                existing.binary = binary
                self.set_tab_text(existing, content)    # cat again = reload
                self.select_tab(existing)
                return
            self.close_tab(existing, force=True)        # becomes a vi tab

        tab = self.new_tab("vi" if editable else "cat", path)
        tab.binary = binary
        tab.encoding = encoding
        tab.newline = newline
        self.set_tab_text(tab, content)
        self.set_reading(tab, not binary and self.is_wordy(content))
        self.select_tab(tab)
        if editable:
            tab.text.focus_set()

    def save_tab(self, tab):
        """Write a vi tab to disk. Returns True if it worked."""
        content = tab.text.get("1.0", "end-1c").replace("\n", tab.newline)
        try:
            data = content.encode(tab.encoding)
        except UnicodeEncodeError:
            # e.g. a GBK file where you typed an emoji: switch to UTF-8
            tab.encoding = "utf-8"
            data = content.encode("utf-8")
        is_new = not tab.path.exists()
        try:
            tab.path.write_bytes(data)
        except OSError as err:
            messagebox.showerror("Save failed", str(err), parent=self.root)
            return False

        if is_new:
            self.app.changes.add(f"vi {quote_if_needed(tab.path.name)}", tab.path.parent,
                                 [Change("added", tab.path)])
            self.app.refresh_changes()
        tab.text.edit_modified(False)
        self.update_tab_title(tab)
        # A new file should appear in the GUI
        if tab.path.parent == self.app.current_path and not self.busy:
            self.app.load_directory(self.app.current_path)
        return True

    def cmd_colon(self, line):
        """vi's :w  :wq  :x  :q  :q!  for the vi tab being shown."""
        tab = self.active
        cmd = line[1:].strip()
        if tab is not None and tab.kind == "cat":
            # Read-only tabs (cat, binary files): :q closes, nothing saves
            if cmd in ("q", "q!", "wq", "x"):
                if cmd in ("wq", "x"):
                    self.write("E45: read-only file, closed without saving\n", "error")
                self.close_tab(tab, force=True)
            elif cmd == "w":
                self.write("E45: read-only file, can't save it\n", "error")
            else:
                self.write(f"E492: Not an editor command: {cmd}\n", "error")
            return
        if tab is None or tab.kind != "vi":
            self.write(f"{line}: no vi file is showing (click its tab first)\n", "error")
            return
        if cmd == "w":
            if self.save_tab(tab):
                self.write(f'"{tab.path.name}" written\n')
        elif cmd in ("wq", "x"):
            if self.save_tab(tab):
                self.close_tab(tab, force=True)
        elif cmd == "q":
            if self.has_unsaved(tab):
                self.write("E37: No write since last change (add ! to override)\n", "error")
            else:
                self.close_tab(tab, force=True)
        elif cmd == "q!":
            self.close_tab(tab, force=True)
        else:
            self.write(f"E492: Not an editor command: {cmd}\n", "error")

    def shut_down(self):
        """The terminal is being closed (TerminalTabs asked about unsaved edits)."""
        self.closed = True
        for run in self.all_running():
            run.stop()
        self.command_queue.clear()
        self.tabs.clear()
        self.console.destroy()
        self.viewer.destroy()

    # ------------------------------------------------------------------
    # Prompt and output
    # ------------------------------------------------------------------

    def write(self, s, tag=None, both=False):
        """Print to the console.

        While a command runs, its output goes to the Output tab instead, so
        it isn't shown twice. both=True puts it in both places (used for
        rm's y/N question, which is answered up here).
        """
        if tag == "error" and self.app.terminal not in (self, None):
            self.unseen_error = s.strip()    # shown by finish_command instead
        self.last_line = s.strip() or self.last_line
        if self.capture_header is not None:
            self.mirror_to_output(s, tag)
            if not both:
                return
        self.text.insert("end", s, tag)
        self.text.see("end")

    def prompt_text(self):
        """The folder, shortened to its last two names if it is long. The
        full path is in the address bar, and pwd prints it."""
        path = self.cwd
        if len(str(path)) <= MAX_PROMPT:
            return f"{path}>"
        for names in (path.parts[-2:], path.parts[-1:]):
            short = "…\\" + "\\".join(names)
            if len(short) <= MAX_PROMPT:
                return f"{short}>"
        return f"{short[:MAX_PROMPT - 1]}…>"

    def show_prompt(self):
        # "prompt_start" = where the prompt begins, "input_start" = where
        # the user's typing begins. Text before input_start is read-only.
        self.text.mark_set("prompt_start", "end-1c")
        self.text.mark_gravity("prompt_start", "left")
        self.write(self.prompt_text())
        self.text.mark_set("input_start", "end-1c")
        self.text.mark_gravity("input_start", "left")
        self.text.mark_set("insert", "end")

    def current_input(self):
        return self.text.get("input_start", "end-1c")

    def replace_input(self, new):
        self.text.delete("input_start", "end-1c")
        self.write(new, both=True)       # typed input always stays up here

    def on_path_change(self):
        """Called by the GUI when its folder changes."""
        self.app.terminals.refresh()
        if self.busy or self.pending_answer is not None:
            return   # the prompt will be drawn when the command finishes
        # Redraw the prompt line, keeping whatever the user had typed
        typed = self.current_input()
        self.text.delete("prompt_start", "end-1c")
        self.show_prompt()
        self.write(typed)

    # ------------------------------------------------------------------
    # Keeping the old output read-only
    # ------------------------------------------------------------------

    def before_input(self, index):
        return self.text.compare(index, "<", "input_start")

    def selection_touches_old_text(self):
        ranges = self.text.tag_ranges("sel")
        return bool(ranges) and self.before_input(ranges[0])

    def on_key(self, event):
        ctrl = event.state & 0x0004
        if ctrl:
            # Allow paste/cut/select-all and word movement (Ctrl+C has its
            # own handler, on_ctrl_c). Block the rest:
            # Tk's text box has Emacs-style keys (Ctrl+K deletes a line,
            # Ctrl+O inserts one...) that could damage the old output.
            allowed = {"v", "x", "a", "slash", "left", "right", "home", "end",
                       "control_l", "control_r"}
            return None if event.keysym.lower() in allowed else "break"
        if self.busy:
            return "break"       # no typing while a command runs
        if event.char and event.char.isprintable() or event.keysym == "Delete":
            if self.selection_touches_old_text():
                self.text.tag_remove("sel", "1.0", "end")
            if self.before_input("insert"):
                self.text.mark_set("insert", "end")
        return None

    def on_ctrl_c(self, event):
        """In a command's own tab: stops that command. Anywhere else: stops the
        running command. Never copies."""
        tab = next((t for t in self.tabs if t.text is event.widget), None)
        if tab is not None and tab.kind == "process":
            if tab.run.ended:
                self.close_tab(tab)
            else:
                self.stop(tab.run)
        elif self.running is not None:
            self.stop(self.running)
        elif self.pending_answer is not None:
            self.replace_input("^C")         # not "y", so the answer is no
            self.on_enter(None)
        elif self.reverting is not None:     # waiting for the Revert tab
            self.reverting.close()
            self.revert_closed()
        elif not self.busy and event.widget is self.text:
            self.write("^C\n")               # forget the typed line
            self.history_pos = len(self.history)
            self.show_prompt()
        return "break"

    def all_running(self):
        """The command in the terminal and those in their own tabs."""
        runs = [self.running] + [tab.run for tab in self.tabs]
        return [run for run in runs if run is not None and not run.ended]

    def shown_run(self):
        """What the Running / Stop text at the top right is about."""
        if self.active is not None and self.active.kind == "process":
            return None if self.active.run.ended else self.active.run
        return self.running

    def stop(self, run):
        if run is not None and run.stop_time is None:
            if run is self.running:
                self.command_queue.clear()   # e.g. the rest of a long Paste
            run.stop()
            self.update_hint()

    def on_backspace(self, _event):
        if self.busy:
            return "break"
        if self.text.tag_ranges("sel"):
            if self.selection_touches_old_text():
                return "break"
            return None
        if self.before_input("insert") or self.text.compare("insert", "==", "input_start"):
            return "break"
        return None

    def on_left(self, _event):
        if self.text.compare("insert", "<=", "input_start"):
            return "break"
        return None

    def on_home(self, _event):
        self.text.mark_set("insert", "input_start")
        return "break"

    def on_cut(self, _event):
        if self.busy or self.selection_touches_old_text():
            return "break"
        return None

    def on_paste(self, _event):
        if self.busy:
            return "break"
        if self.selection_touches_old_text():
            self.text.tag_remove("sel", "1.0", "end")
        if self.before_input("insert"):
            self.text.mark_set("insert", "end")
        return None

    def history_step(self, step):
        if self.busy or not self.history:
            return "break"
        self.history_pos = max(0, min(len(self.history), self.history_pos + step))
        entry = self.history[self.history_pos] if self.history_pos < len(self.history) else ""
        self.replace_input(entry)
        return "break"

    # ------------------------------------------------------------------
    # Running commands
    # ------------------------------------------------------------------

    def on_enter(self, _event):
        if self.busy:
            return "break"
        line = self.current_input().replace("\n", " ").strip()
        if self.pending_answer is not None and self.capture_header is not None:
            self.mirror_to_output(line)      # the typed y/N answer
        self.write("\n", both=True)          # end the line the user typed on
        self.output_start = self.text.index("end-1c")
        if self.pending_answer is None:
            # A new command: copy what it prints to the Output tab. Not for
            # :wq and friends, which would hide the vi tab they act on.
            if line and not line.startswith(":"):
                self.capture_header = f"{self.prompt_text()}{line}\n"
            self.capture_started = False

        # Answering a question (rm's y/N) instead of typing a new command
        if self.pending_answer is not None:
            answer_func, self.pending_answer = self.pending_answer, None
            self.busy = True
            answer_func(line.lower() in ("y", "yes"))     # False for Ctrl+C
            if self.running is None:
                self.finish_command()
            return "break"

        if line:
            self.history.append(line)        # kept with $sel, not expanded
        self.history_pos = len(self.history)

        self.busy = True
        self.typed_line = line               # before @ is expanded
        try:
            line = self.expand_sel(line)
        except ValueError as err:
            self.write(f"{err}\n", "error")
            self.finish_command()
            return "break"
        if self.capture_header is not None:
            # Show the expanded command, so you can see what $sel became
            self.capture_header = f"{self.prompt_text()}{line}\n"

        self.step_line = line
        if self.run_builtin(line):
            # zip carries on in the background, revert waits for the Revert tab
            if self.running is None and self.reverting is None:
                self.finish_command()
        else:
            self.run_external(line)
        return "break"

    def finish_command(self):
        said = self.last_line                # before the prompt is printed
        if self.capture_started:             # start reading at its first line
            self.show_block(len(self.blocks) - 1)
        if self.pending_answer is None:
            if self.notes:
                self.app.changes.add(self.step_line, self.cwd, self.notes)
                self.notes = []
                self.app.refresh_changes()
            self.capture_header = None
            # Refresh the GUI after every command (it may have made or
            # deleted files). Done while still busy, so on_path_change
            # doesn't redraw the prompt in the middle of the output.
            self.app.load_directory(self.app.current_path)
            # ls <pattern> / find: paint the matches yellow in the GUI
            if self.pending_highlight is not None:
                count = self.app.highlight(self.pending_highlight)
                self.app.status_var.set(f"{self.app.count_text(count)} highlighted")
                self.pending_highlight = None
        if self.unseen_error is not None:
            self.app.status_var.set(" ".join(self.unseen_error.split("\n")[0].split()))
            self.unseen_error = None
        self.busy = False

        # A question was asked: let the user type the answer right after it
        # instead of showing a new prompt
        if self.pending_answer is not None:
            self.text.mark_set("input_start", "end-1c")
            self.text.mark_set("insert", "end")
            if self.app.terminal is not self:
                self.came_from = self.app.terminal
                self.app.terminals.select(self)
            self.back_to_console()           # e.g. Delete in the GUI: answer here
            self.text.focus_force()
            return

        # Like cmd: a blank line after a command that printed something
        printed = self.text.compare("end-1c", ">", self.output_start)
        if printed:
            if self.text.get("end-2c", "end-1c") != "\n":
                self.write("\n")
            self.write("\n")
        self.show_prompt()

        # Commands sent by the GUI's buttons wait their turn here
        if self.command_queue:
            self.root.after(10, self.run_next_queued)
        elif self.saved_input:
            self.write(self.saved_input)     # give back what you were typing
            self.saved_input = None
        if self.came_from is not None and not self.command_queue:
            back, self.came_from = self.came_from, None      # answered: go back there
            if back in self.app.terminals.items and self.app.terminal is self:
                self.app.terminals.select(back)
                self.app.status_var.set(said)

    # ------------------------------------------------------------------
    # Commands sent by the file list (toolbar, sidebar)
    # ------------------------------------------------------------------

    def run_command(self, line):
        """Type line at the prompt and run it, as if you had. If a command
        is still running (or waiting for y/N), it runs after that."""
        self.command_queue.append(line)
        self.run_next_queued()

    def is_free(self):
        """False while a command runs, waits for y/N, or others are queued."""
        return not (self.busy or self.pending_answer is not None or self.command_queue)

    def run_next_queued(self):
        if self.busy or self.pending_answer is not None or not self.command_queue:
            return
        typed = self.current_input()
        if typed and self.saved_input is None:
            self.saved_input = typed         # put back after the queue is done
        self.replace_input(self.command_queue.pop(0))
        self.on_enter(None)

    def quote(self, name):
        return quote_if_needed(name)

    def names_for(self, paths):
        """Paths as you would type them here: relative to this folder if
        inside it, quoted if they have spaces."""
        cwd = self.cwd
        names = []
        for path in paths:
            name = str(path.relative_to(cwd)) if path.is_relative_to(cwd) else str(path)
            names.append(quote_if_needed(name))
        return " ".join(names)

    def run_builtin(self, line):
        """Handle our own commands. Returns False if it isn't one of them."""
        if not line:
            return True

        if line.startswith(":"):
            self.cmd_colon(line)
            return True

        cd = CD_PATTERN.match(line)
        if cd:
            self.cmd_cd(cd.group(2))
            return True

        word, _, rest = line.partition(" ")
        word = word.lower()
        rest = rest.strip()

        if word == "ls":
            self.cmd_ls(rest)
        elif word == "pwd":
            self.write(f"{self.cwd}\n")
        elif word in ("cls", "clear"):
            self.text.delete("1.0", "end")
        elif word == "help":
            self.write(__doc__.split("\n\n", 1)[1])
        elif word == "rm":
            self.cmd_rm(rest)
        elif word == "trash":
            self.app.open_bin(rest.strip('"'))
        elif word == "restore":
            self.cmd_restore(rest)
        elif word == "changes":
            self.cmd_changes()
        elif word == "revert":
            self.cmd_revert(rest)
        elif word == "web":
            self.cmd_web(rest)
        elif word == "app":
            if rest:
                self.app.open_app(rest.strip('"'))
            else:
                self.write("usage: app <name of a program, e.g. chrome or notepad>\n", "error")
        elif word == "find":
            self.cmd_find(rest)
        elif word in ("cat", "vi", "vim", "nano"):
            # Several files (vi @, vi a.txt b.txt) each get their own tab.
            # On its own (just  vi ) it opens the files selected in the GUI.
            names = self.split_names(rest)
            if not names:
                names = self.selected_names()
                if not names:
                    self.write(f"usage: {word} <file>   (or select files in the "
                               f"file list, then just {word})\n", "error")
                    return True
            for name in names:
                self.open_file_tab(name, editable=(word != "cat"))
            # Show the first one, so you work through them in order
            first = self.find_tab((self.cwd / names[0]).resolve())
            if len(names) > 1 and first is not None:
                self.select_tab(first)
                if first.kind == "vi":
                    first.text.focus_set()
        elif word == "close":
            self.close_tab(self.active)
        elif word == "exit":
            self.root.after_idle(self.app.terminals.close, self)
        elif word in UNIX_COMMANDS:
            getattr(self, f"cmd_{word}")(rest)     # mv, cp, grep... (unix_commands.py)
        else:
            return False
        return True

    # ------------------------------------------------------------------
    # $sel, find and Tab completion
    # ------------------------------------------------------------------

    def expand_sel(self, line, linux=False):
        """Replace $sel / @ with the files selected in the GUI.

        e.g. selecting a.txt and "my notes.txt" turns  rm @  into
        rm a.txt "my notes.txt". For a command going to Linux (linux=True)
        it is  rm a.txt 'my notes.txt'  with / instead of \\, since bash
        reads \\ as an escape. Raises ValueError if nothing is selected.
        """
        match = SEL_PATTERN.search(line)
        if not match:
            return line
        names = self.selected_names()
        if not names:
            raise ValueError(f"{match.group()}: nothing is selected in the file list")
        if linux:
            quoted = " ".join(shlex.quote(wsl_bridge.linux_path(n)) for n in names)
        else:
            quoted = " ".join(quote_if_needed(n) for n in names)
        return SEL_PATTERN.sub(lambda m: quoted, line)

    def selected_names(self):
        """Names of the files selected in the GUI (the list clicked last:
        the top file list or a result tab). sub\\notes.pdf for things under
        this folder, the full path otherwise."""
        cwd = self.cwd
        return [str(p.relative_to(cwd)) if p.is_relative_to(cwd) else str(p)
                for p in self.app.selected_paths()]

    def split_names(self, rest):
        """Split 'a.txt "my notes.txt"' into names, quotes removed.

        A whole unquoted line that is an existing file (vi my notes.txt)
        stays one name, as before.
        """
        if '"' not in rest and (self.cwd / rest).is_file():
            return [rest]
        try:
            words = shlex.split(rest, posix=False)
        except ValueError:
            words = [rest]
        return [w.replace('"', "") for w in words]

    def cmd_find(self, rest):
        """find <pattern>: search this folder and every folder inside it by
        name. Without * or ? it matches any name containing the text."""
        pattern = rest.replace('"', "").strip().lower()
        if not pattern:
            self.write("usage: find <name or pattern>   e.g.  find *.pdf\n", "error")
            return
        if not glob.has_magic(pattern):
            pattern = f"*{pattern}*"

        cwd = self.cwd
        found = []
        stopped = None
        deadline = time.monotonic() + FIND_SECONDS
        for folder, dirs, files in os.walk(cwd):      # unreadable folders are skipped
            dirs[:] = sorted((d for d in dirs if d.lower() not in FIND_SKIP), key=str.lower)
            for name in sorted(dirs + files, key=str.lower):
                if fnmatch.fnmatch(name.lower(), pattern):
                    found.append(Path(folder) / name)
            if len(found) >= FIND_LIMIT:
                stopped = f"stopped after {FIND_LIMIT} results"
                break
            if time.monotonic() > deadline:
                stopped = f"stopped after {FIND_SECONDS} seconds"
                break

        if not found:
            self.write("File Not Found\n", "error")
            return
        found = found[:FIND_LIMIT]
        # The list goes in a tab in the file list (bottom left)
        self.app.show_results(f"find {rest.strip()}", found, cwd)
        self.write(f"{len(found)} found: see the tab in the file list (bottom left)", "dim")
        self.write(f" ({stopped})\n" if stopped else "\n", "dim")

        # In the GUI, light up the rows here that are (or contain) a match
        tops = {cwd / path.relative_to(cwd).parts[0] for path in found}
        self.pending_highlight = sorted(tops)

    def on_tab(self, _event):
        """Complete the command, file or folder name being typed."""
        if self.busy:
            return "break"
        if self.before_input("insert"):
            self.text.mark_set("insert", "end-1c")

        # The word being typed: after the last space that isn't in quotes
        before = self.text.get("input_start", "insert")
        start, in_quote = 0, False
        for i, ch in enumerate(before):
            if ch == '"':
                in_quote = not in_quote
            elif ch == " " and not in_quote:
                start = i + 1
        typed = before[start:].replace('"', "")

        words = words_for(before[:start], typed, self.cwd) if '"' not in before[start:] else []
        if words:
            common = words[0] if len(words) == 1 else self.common_start(words)
            if len(words) > 1 and len(common) == len(typed):
                self.show_choices([(word, False) for word in words])
                return "break"
            self.complete(start, common + (" " if len(words) == 1 else ""))
            return "break"

        cut = max(typed.rfind("\\"), typed.rfind("/")) + 1
        folder_part, prefix = typed[:cut], typed[cut:]
        base = self.cwd / folder_part     # absolute C:\... works too
        try:
            entries = sorted(base.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            self.text.bell()
            return "break"
        only_folders = before[:start].strip().lower() in ONLY_FOLDERS
        matches = [p for p in entries if p.name.lower().startswith(prefix.lower())
                   and (p.is_dir() or not only_folders)]
        if not matches:
            self.text.bell()
            return "break"

        if len(matches) == 1:
            match = matches[0]
            completed = folder_part + match.name
            if match.is_dir() and quote_if_needed(completed) == completed:
                completed += "\\"            # ready to type the next part
        else:
            common = self.common_start([p.name for p in matches])
            if len(common) == len(prefix):       # can't go further: list them
                self.show_choices([(p.name, p.is_dir()) for p in matches])
                return "break"
            completed = folder_part + common

        self.complete(start, quote_if_needed(completed))
        return "break"

    @staticmethod
    def common_start(names):
        """What all these names begin with; capitals don't matter."""
        return names[0][:len(os.path.commonprefix([name.lower() for name in names]))]

    def complete(self, start, text):
        """Put text in place of the word being typed, which begins at start."""
        self.text.delete(f"input_start + {start} chars", "insert")
        self.text.insert("insert", text)
        self.text.see("insert")

    def show_choices(self, matches):
        """Tab with several matches, (name, is it a folder): list them in the Output tab."""
        out = self.output_tab
        if self.blocks and self.blocks[-1][1].startswith("Tab: "):
            self.take_block()                # only keep the latest choices
        self.new_block(f"Tab: {len(matches)} matches\n")
        for name, is_dir in matches[:500]:
            self.append(out.text, name + ("\\\n" if is_dir else "\n"),
                        "dir" if is_dir else None, "tail")
        self.show_block(len(self.blocks) - 1)
        self.select_tab(out)

    def cmd_cd(self, arg):
        arg = arg.replace('"', "").strip()   # Windows names can't contain "
        if arg.lower().startswith("/d"):          # cmd's "cd /d D:\..."
            arg = arg[2:].strip()
        if not arg:
            # Plain cd: go to the top of the drive (C:\). pwd still prints
            # the folder, and cd ~ goes to your user folder.
            arg = self.cwd.anchor
        elif re.fullmatch(r"[A-Za-z]:", arg):
            arg += "\\"                            # cd d:  ->  D:\

        target = Path.home() if arg == "~" else self.cwd / arg
        if target.is_dir():
            self.go_to(target)                    # the GUI follows from here
        else:
            self.write("The system cannot find the path specified.\n", "error")

    def cmd_ls(self, pattern):
        """ls [-l] [-t | -S | -X | --sort=name] [-r] [--format=long|list] [pattern or folder]

        -l prints sizes and dates. -a is accepted and ignored (hidden files
        are always shown). The sort options (-t newest first, -S biggest
        first, -X by extension, -r reversed) and --format also change how
        the file list sorts and shows its list; that is what the GUI's
        Sort and View buttons run.
        """
        words = pattern.split()
        letters = "".join(w[1:] for w in words if w.startswith("-") and not w.startswith("--"))
        options = dict(w[2:].partition("=")[::2] for w in words if w.startswith("--"))
        pattern = " ".join(w for w in words if not w.startswith("-")).replace('"', "")
        long = "l" in letters

        sort_key = options.get("sort")
        for letter, key in (("t", "time"), ("S", "size"), ("X", "extension")):
            if letter in letters:
                sort_key = key
        if sort_key is not None or "r" in letters:
            if sort_key not in ("name", "time", "size", "extension"):
                sort_key = "name"
            self.app.set_sort(sort_key, "r" in letters)
        view = options.get("format")
        if view is not None:
            self.app.set_view("long" if view in ("long", "verbose") else "list")

        folder = self.cwd
        if pattern and not glob.has_magic(pattern) and (folder / pattern).is_dir():
            folder = (folder / pattern).resolve()      # ls sub  lists sub's contents
            pattern = ""
        try:
            items = self.app.sort_items(list(folder.iterdir()))   # same order as the GUI
        except PermissionError:
            self.write("Access is denied.\n", "error")
            return

        if pattern:
            items = [p for p in items if fnmatch.fnmatch(p.name.lower(), pattern.lower())]
            if not items:
                self.write("File Not Found\n", "error")
                return
            # A pattern: list the matches in a tab in the file list
            # (bottom left) and light them up in its file list
            self.pending_highlight = items
            self.app.show_results(f"ls {pattern}", items, self.cwd)
            self.write(f"{self.app.count_text(len(items))} matched: "
                       "see the tab in the file list (bottom left)\n", "dim")
            return

        for p in items:
            if long:
                try:
                    st = p.stat()
                except OSError:
                    continue
                when = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
                size = "<DIR>" if p.is_dir() else f"{st.st_size:,}"
                self.write(f"{when}  {size:>14}  ")
            if p.is_dir():
                self.write(p.name + "\\\n", "dir")
            else:
                self.write(p.name + "\n")

    def cmd_rm(self, rest):
        # 1. Split into flags and names. posix=False keeps Windows
        #    backslashes; quotes ("my file.txt") are stripped below.
        try:
            words = shlex.split(rest, posix=False)
        except ValueError:
            self.write("rm: missing closing quote\n", "error")
            return
        flags = {c for w in words if w.startswith("-") for c in w[1:].lower()}
        names = [w.strip('"') for w in words if not w.startswith("-")]
        recursive, force = "r" in flags, "f" in flags
        cwd = self.cwd
        chosen = {}                  # name -> path, for a bare rm (the selection)
        if not names:
            # A bare rm deletes what is selected in the file list
            # (top list or a result tab), e.g. after  ls *.txt
            selected = self.app.selected_paths()
            if not selected:
                self.write("usage: rm [-r] [-f] <files>   "
                           "(or select files in the file list, then just rm)\n", "error")
                return
            for path in selected:
                shown = path.relative_to(cwd) if path.is_relative_to(cwd) else path
                chosen[str(shown)] = path
            names = list(chosen)

        # 2. Turn names (which may contain * or ?) into real paths
        targets = []
        for name in names:
            if name in chosen:       # selected: already a real path
                matches = [chosen[name]] if chosen[name].exists() else []
            elif glob.has_magic(name):
                matches = [cwd / m for m in glob.glob(name, root_dir=cwd)]
            else:
                matches = [cwd / name] if (cwd / name).exists() else []
            if not matches:
                if not force:
                    self.write(f"rm: cannot remove '{name}': No such file or folder\n", "error")
                continue
            for path in matches:
                path = path.resolve()
                if path == cwd or cwd.is_relative_to(path):
                    self.write(f"rm: refusing to remove '{name}': "
                               "it contains the current folder\n", "error")
                elif path.is_dir() and not recursive:
                    self.write(f"rm: cannot remove '{name}': is a folder (use rm -r)\n", "error")
                elif path not in targets:
                    targets.append(path)

        if not targets:
            return

        # 3. -f deletes straight away; otherwise show what will go and ask
        if force:
            self.delete_paths(targets)
            return

        self.mark_doomed(targets)
        for path in targets[:10]:
            shown = path.relative_to(cwd) if path.is_relative_to(cwd) else path
            self.write(f"  {shown}{chr(92) if path.is_dir() else ''}\n",
                       "dir" if path.is_dir() else None, both=True)
        if len(targets) > 10:
            self.write(f"  ... and {len(targets) - 10} more\n", both=True)
        # The question is answered up here, so it is shown up here too
        self.write(f"Move {len(targets)} item(s) to the Recycle Bin? [y/N] ", both=True)

        def on_answer(yes):
            if yes:
                self.delete_paths(targets)
            else:
                self.write("Cancelled.\n")
                self.app.load_directory(self.app.current_path)  # remove the red
        self.pending_answer = on_answer

    def cmd_web(self, rest):
        if not rest:
            self.write(f"usage: web <address, words to search, or {' / '.join(SITES)}>\n", "error")
            return
        problem = self.app.open_web(to_url(rest))
        if problem:
            self.write(f"web: {problem}\n", "error")

    def mark_doomed(self, paths):
        """Paint the rows about to be deleted red in the GUI: in the top
        list and in every result tab."""
        trees = [self.app.tree] + [t["tree"] for t in self.app.result_tabs if t["tree"]]
        for tree in trees:
            first = None
            for path in paths:
                iid = str(path)
                if tree.exists(iid):
                    tree.item(iid, tags=("doomed",))   # replaces the zebra colour
                    first = first or iid
            if first:
                tree.see(first)

    @staticmethod
    def why_kept(result):
        if result not in NOT_ALLOWED:
            return f"error {result}"
        if admin.is_admin():
            return "Windows protects it, even from an administrator"
        return "needs administrator rights: click ... in the toolbar, then Restart as administrator"

    def delete_paths(self, paths):
        result = to_bin(paths, self.app.free_name)
        gone = [p for p in paths if not p.exists()]
        left = [p for p in paths if p.exists()]

        if gone:
            self.write(f"Moved {len(gone)} item(s) to the Recycle Bin.\n")
        for p in left:
            self.write(f"rm: could not remove '{p.name}' ({self.why_kept(result)})\n", "error")

        self.notes += [Change("removed", path) for path in gone]
        self.close_tabs_in(gone)
        self.app.load_directory(self.app.current_path)
        self.app.refresh_bin()

    @staticmethod
    def to_bin(paths, free_name):
        return to_bin(paths, free_name)

    def close_tabs_in(self, gone):
        """Close tabs of deleted files (unless they have unsaved edits)."""
        for tab in list(self.tabs):
            if tab.path is not None and not self.has_unsaved(tab) and any(
                    tab.path.is_relative_to(path) for path in gone):
                self.close_tab(tab, force=True)

    def cmd_restore(self, rest):
        words = self.split_names(rest)
        if not words:
            self.write("usage: restore <name or date>...   (trash shows what is there)\n", "error")
            return
        items = recycle_bin.contents()
        chosen = []
        for word in words:
            found = recycle_bin.pick(items, word)
            if not found:
                self.write(f"restore: '{word}' is not in the Recycle Bin\n", "error")
            chosen += [item for item in found if item not in chosen]
        if len(chosen) <= 1 or not any(recycle_bin.is_day(word) for word in words):
            self.restore(chosen)
            return

        # A whole day can be hundreds of files: ask first
        self.write(f"Put {len(chosen)} items back where they were? [y/N] ", both=True)

        def on_answer(yes):
            if yes:
                self.restore(chosen)
            else:
                self.write("Cancelled.\n")
        self.pending_answer = on_answer

    def restore(self, items):
        done = 0
        for item in items:
            try:
                target = item.restore(self.app.free_name)
            except OSError as err:
                self.write(f"restore: '{item.was.name}': {err.strerror}\n", "error")
                continue
            done += 1
            self.notes.append(Change("added", target))
            if done <= 10:
                self.write(f"  {target}\n", "dir" if item.is_dir else None)
        if done > 10:
            self.write(f"  ... and {done - 10} more\n")
        if done:
            self.write(f"Restored {self.app.count_text(done)}.\n")
        self.app.load_directory(self.app.current_path)
        self.app.refresh_bin()

    def run_external(self, line):
        """Run a command in a background thread: with cmd.exe, or in Linux
        (WSL) if Windows doesn't know the command (see wsl_bridge.py)."""
        cwd = self.cwd
        where = wsl_bridge.where_to_run(line, cwd)
        if where != "windows":
            line = self.expand_sel(self.typed_line, linux=True)   # @ the bash way
            if self.capture_header is not None and not self.capture_started:
                self.capture_header = f"{self.prompt_text()}{line}\n"   # show what runs

        if where == "linux-window":
            # apt / sudo want a password: they get their own Kali window
            try:
                shown = wsl_bridge.open_window(line, cwd)
            except OSError as err:
                self.write(f"{err}\n", "error")
            else:
                self.write(f"Opened a Kali window running:  {shown}\n"
                           "Type your password there (it won't show as you type).\n", "dim")
            self.finish_command()
            return

        if where == "linux":
            self.write("(not a Windows command: running it in Linux via WSL)\n", "dim")

        before = self.app.changes.begin(line, cwd)
        self.start(Running(line, cwd, linux=where == "linux"), before)

    def start(self, run, before=None):
        """Show a command that now runs in the background, until it ends.
        before: the folder it works in, from Changes.begin."""
        run.before = before
        if before is not None:
            run.notes, self.notes = self.notes, []
        self.mirror_to_output("")        # show the command now, output or not
        self.running = run
        self.update_hint()
        self.root.after(10, self.poll_output)

    def poll_output(self):
        """Show what the running command printed, 20 times a second.

        Tkinter may only be touched from the main thread, so the command's
        own thread (running.py) collects the output and this picks it up.
        """
        if self.closed:
            return
        run = self.running
        finished = run.finished.is_set()     # before reading, to miss nothing
        text = run.read()
        if run.stop_time is not None:
            # Linux still starting up: the command was never sent to it
            if run.linux and run.linux_pid is None:
                finished = True
            if finished or self.gave_up(run):
                self.running = None
                self.record(run)
                self.text.insert("end-1c", "^C\n")
                self.write(*self.ending(run, finished))
                self.finish_command()
                self.update_hint()
                return
        elif text:
            self.write(text)
        elif finished:
            self.running = None
            self.record(run)
            if run.linux and run.code == 127:
                self.write(*self.ending(run))
            self.finish_command()            # also refreshes the GUI
            self.update_hint()
            return
        if run.stop_time is None and not finished and (run.port or run.takes_long(OWN_TAB_SECONDS)):
            self.move_to_own_tab(run)
            return
        self.update_hint()
        self.root.after(50, self.poll_output)

    def record(self, run):
        """The command has ended: see what it did to the files."""
        if run.before is not None:
            before, run.before = run.before, None
            self.app.changes.end(before, run.notes)
            self.app.refresh_changes()

    @staticmethod
    def gave_up(run):
        return time.monotonic() - run.stop_time > STOP_SECONDS

    @staticmethod
    def ending(run, finished=True):
        """How a command ended: (text, colour) for write or append."""
        if run.stop_time is not None:
            text = f"\nStopped after {run.seconds()}s (Ctrl+C)\n"
            if not finished:
                text += "It did not end in time and may still be running.\n"
            return text, "error"
        if run.linux and run.code == 127:        # bash's "command not found"
            return ("Not installed in Linux either. To install it:  "
                    f"apt install {wsl_bridge.first_word(wsl_bridge.without_linux(run.line))}\n"), "dim"
        if run.code:
            return f"\nEnded after {run.seconds()}s with exit code {run.code}\n", "error"
        return f"\nFinished after {run.seconds()}s\n", "dim"

    def move_to_own_tab(self, run):
        """The running command isn't done in a moment: give it its own tab, so
        the terminal and the Output tab are free again."""
        shown = self.take_block()
        for old in list(self.tabs):              # the same command, run before
            if old.run is not None and old.run.ended and old.run.line == run.line:
                self.close_tab(old)
        tab = self.new_tab("process", run=run)
        self.set_tab_text(tab, shown)
        tab.text.tag_add("header", "1.0", "2.0")     # the command itself
        self.capture_started = False
        self.select_tab(tab)
        self.running = None
        self.finish_command()
        self.poll_tab(tab)

    def poll_tab(self, tab):
        """Like poll_output, for a command in its own tab."""
        if self.closed or tab not in self.tabs:
            return                           # closed with x, which stopped it
        run = tab.run
        finished = run.finished.is_set()     # before reading, to miss nothing
        text = run.read()
        stopped = run.stop_time is not None
        if text and not stopped:
            self.append(tab.text, text)
        elif finished or stopped and self.gave_up(run):
            run.ended = True
            self.record(run)
            if stopped and finished and run.port:
                had_focus = self.app.focused() is tab.text
                self.close_tab(tab)          # a stopped server has nothing more to say
                if had_focus:
                    self.text.focus_set()
            else:
                self.append(tab.text, *self.ending(run, finished))
                self.update_tab_title(tab)
            self.update_hint()
            if self.is_free():               # it may have made files
                self.app.load_directory(self.app.current_path)
            return
        elif run.port and not tab.shows_port:
            tab.shows_port = True
            self.update_tab_title(tab)
        self.update_hint()
        self.root.after(50, self.poll_tab, tab)
`````

### unix_commands.py

`````python
"""Linux-style commands for the project8 terminal, like the ones in WSL.

    mv [-f] [-n] <from>... <to>     move or rename
    cp [-r] [-f] [-n] <from>... <to> copy (-r for folders)
    mkdir [-p] <folder>...          make folders (-p: with parents, no error if there)
    rmdir <folder>...               remove empty folders
    touch <file>...                 make an empty file, or update its time
    head / tail [-n N] <file>...    first / last N lines (default 10)
    grep [-i -n -v -l -c -r] <pattern> [files]
                                    lines matching a regex (-r: every file in
                                    the folders, results also open in a tab)

head, tail, wc and grep with no files use what is selected in the file
window, the same as giving them @.
    wc [-l -w -c] <file>...         count lines, words, bytes
    stat [file]...                  size, type and times of a file or folder
    which <command>                 where a command comes from
    open [file or folder]           open with its Windows app (. = Explorer)
    history                         the commands you typed
    zip <name.zip> <files>...       pack files and folders
    unzip [-l] [-o] [-P <password>] <file.zip>... [<folder>]
                                    unpack, here or into the folder
                                    (-l: only list, -o: replace files)

They are built in rather than run by cmd.exe, so they understand * ? ~ and @
the same way everywhere, and the file list updates when they finish.
Replacing a file with mv / cp asks first, and the old file goes to the
Recycle Bin instead of being lost.

TerminalPane inherits from UnixCommands, so self.write, self.app and the
rest of the terminal are available here.
"""

import glob
import os
import re
import shlex
import shutil
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

from changes import Change
from running import Running

UNIX_COMMANDS = {"mv", "cp", "mkdir", "rmdir", "touch", "head", "tail",
                 "grep", "wc", "which", "open", "history", "stat", "zip", "unzip"}
CORE_COMMANDS = {"cd", "chdir", "web", "ls", "pwd", "cls", "clear", "rm", "cat", "vi",
                 "vim", "nano", "find", "close", "help", "exit", "trash", "restore",
                 "changes", "revert", "app"}

PYTHON = str(Path(sys.base_prefix, "python.exe"))    # sys.executable may be project8.exe
MAX_TEXT_SIZE = 20 * 1024 * 1024       # head/tail/grep skip files bigger than this
GREP_FILE_LIMIT = 2000                 # grep -r looks at this many files at most...
GREP_SECONDS = 5                       # ...or for this long
GREP_LINE_LIMIT = 2000                 # and prints at most this many lines
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


def parse(rest, value_flags=""):
    """Split '-rf -n 5 "my file" b' into ({'r', 'f', 'n': '5'}, ['my file', 'b']).

    value_flags lists the letters that take a value (-n 5, -n5). -5 means
    -n 5 (head -5). Everything after -- is a name, even if it starts with -.
    Raises ValueError for a missing quote or value.
    """
    try:
        words = shlex.split(rest, posix=False)
    except ValueError as err:
        raise ValueError("missing closing quote") from err
    flags, args = {}, []
    only_names = False
    i = 0
    while i < len(words):
        word = words[i]
        if only_names or not word.startswith("-") or word == "-":
            args.append(word.replace('"', ""))
        elif word == "--":
            only_names = True
        elif word[1:].isdigit():
            flags["n"] = word[1:]
        else:
            letters = word.lstrip("-")
            for j, letter in enumerate(letters):
                if letter in value_flags:
                    value = letters[j + 1:]
                    if not value:
                        i += 1
                        if i >= len(words):
                            raise ValueError(f"option -{letter} needs a value")
                        value = words[i].replace('"', "")
                    flags[letter] = value
                    break
                flags[letter] = True
        i += 1
    return flags, args


def decode(data):
    """Bytes -> text: UTF-8, then GBK (Chinese Windows), then latin-1."""
    for encoding in ("utf-8-sig", "gbk", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue


class UnixCommands:
    """Mixed into TerminalPane (cli_interface.py), which provides these.
    Declared here so tools like pylint know where they come from."""

    app: "FileExplorerApp"                # the file list (GUI-interface.py)
    history: list                         # commands typed so far
    tabs: list                            # the bottom-right tabs
    pending_answer: object                # function waiting for a y/N answer
    notes: list                           # what the command did to files (Change)
    step_line: str                        # the command, for the Changes tab
    pending_highlight: object             # paths to light up when a command ends

    def write(self, s, tag=None, both=False):
        raise NotImplementedError         # TerminalPane's own version is used

    def update_tab_title(self, tab):
        raise NotImplementedError

    def start(self, run, before=None):
        raise NotImplementedError

    def selected_names(self):
        raise NotImplementedError

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def fail(self, message):
        self.write(message + "\n", "error")

    def to_path(self, name):
        """A name typed by the user -> a full path (handles ~)."""
        if name == "~" or name.startswith(("~\\", "~/")):
            name = str(Path.home()) + name[1:]
        return (self.cwd / name).resolve()

    def expand(self, cmd, names):
        """Names, which may hold * and ?, -> existing paths.

        Prints an error for each name that matches nothing.
        """
        cwd = self.cwd
        paths = []
        for name in names:
            path = self.to_path(name)
            if path.exists():
                matches = [path]                   # a real name, even "a[1].txt"
            elif glob.has_magic(name):
                matches = [(cwd / m).resolve() for m in sorted(glob.glob(name, root_dir=cwd))]
            else:
                matches = []
            if not matches:
                self.fail(f"{cmd}: cannot access '{name}': No such file or folder")
            paths.extend(p for p in matches if p not in paths)
        return paths

    def shown(self, path):
        """How to print a path: relative to the current folder if inside it."""
        cwd = self.cwd
        return str(path.relative_to(cwd)) if path.is_relative_to(cwd) else str(path)

    def read_text(self, cmd, path, quiet=False):
        """A file's text, or None (after saying why, unless quiet)."""
        def why(reason):
            if not quiet:
                self.fail(f"{cmd}: {self.shown(path)}: {reason}")
        if path.is_dir():
            return why("Is a folder")
        try:
            if path.stat().st_size > MAX_TEXT_SIZE:
                return why("file is larger than 20 MB")
            data = path.read_bytes()
        except OSError as err:
            return why(err.strerror or str(err))
        if b"\x00" in data[:8192]:
            return why("binary file")
        return decode(data)

    # ------------------------------------------------------------------
    # zip and unzip (the work is done by zip_tool.py, in the background)
    # ------------------------------------------------------------------

    def run_zip_tool(self, action, name, part, *args):
        """part: the unfinished file's path, or None if it writes nothing."""
        tool = Path(__file__).with_name("zip_tool.py")
        words = [tool, action, *([part] if part else []), *args]
        before = None
        if part is not None:                   # compare the folder it makes files in
            folder = part.parent if part.parent.is_dir() else part.parent.parent
            before = self.app.changes.begin(self.step_line, folder)
        run = Running(f"{action} {name}", self.cwd,
                      program=[PYTHON, "-I", "-u", *map(str, words)])
        run.part = part
        self.start(run, before)

    @staticmethod
    def part_in(folder):
        """An unused name for an unfinished file, also if several zips are being made."""
        return folder / f"unfinished-{os.getpid()}-{time.monotonic_ns()}.p8part"

    def cmd_zip(self, rest):
        from cli_interface import to_bin      # here, to avoid a circular import

        try:
            flags, args = parse(rest, "P")
        except ValueError as err:
            return self.fail(f"zip: {err}")
        if "P" in flags or "e" in flags:
            return self.fail("zip: can't make password zips here. Use:  "
                             "linux zip -r -P <password> <name.zip> <files>")
        names = args[1:] or (self.selected_names() if args else [])
        if not names:
            return self.fail("usage: zip <name.zip> <files or folders>   e.g.  zip notes.zip @")
        archive = self.to_path(args[0])
        if not archive.suffix:
            archive = archive.with_name(archive.name + ".zip")
        if archive.is_dir() or (archive.exists() and not zipfile.is_zipfile(archive)):
            return self.fail(f"zip: '{args[0]}' is not a zip. The new zip's name comes first:  "
                             "zip <name.zip> <files>")
        if not archive.parent.is_dir():
            return self.fail(f"zip: no such folder: {archive.parent}")
        files = [p for p in self.expand("zip", names) if p != archive]
        if not files:
            return

        def pack():
            self.run_zip_tool("zip", archive.name, self.part_in(archive.parent),
                              self.cwd, archive, *files)

        if not archive.exists():
            return pack()
        self.write(f"Replace {self.shown(archive)}? The old one goes to the "
                   "Recycle Bin. [y/N] ", both=True)

        def on_answer(yes):
            if not yes:
                self.write("Cancelled.\n")
            elif to_bin([archive], self.app.free_name) != 0:
                self.fail("zip: could not move the old one to the Recycle Bin")
            else:
                self.notes.append(Change("removed", archive))
                pack()
        self.pending_answer = on_answer

    def means_folder(self, name):
        """An existing folder, or a new name that doesn't look like a file."""
        path = self.to_path(name)
        return path.is_dir() or not (path.exists() or path.suffix or glob.has_magic(name))

    def cmd_unzip(self, rest):
        try:
            flags, args = parse(rest, "dP")
        except ValueError as err:
            return self.fail(f"unzip: {err}")
        names = args or self.selected_names()
        if not names:
            return self.fail("usage: unzip [-l] [-o] [-P <password>] <file.zip> [<folder>]")

        # A folder can't be a zip, so it must be where to unpack to:
        # unzip hello a.zip, unzip a.zip hello. Linux's -d hello works too.
        folders = [flags["d"]] if "d" in flags else []
        if len(names) > 1:
            folders += [name for name in names if self.means_folder(name)]
            names = [name for name in names if not self.means_folder(name)]
        if len(folders) > 1:
            return self.fail("unzip: more than one folder to unpack into: " + ", ".join(folders))
        found = [self.expand("unzip", [name]) for name in names]
        if not names or not all(found):
            return self.fail("unzip: nothing was unpacked")
        archives = [path for paths in found for path in paths]
        if any(path.is_dir() for path in archives):
            return self.fail("unzip: that is a folder. Which zip?  unzip <file.zip> [<folder>]")
        if "l" in flags:
            return self.run_zip_tool("list", archives[0].name, None, *archives)
        into = self.to_path(folders[0] if folders else ".")
        self.run_zip_tool("unzip", archives[0].name, self.part_in(into), into, flags.get("P", ""),
                          "yes" if "o" in flags else "no", *archives)

    # ------------------------------------------------------------------
    # mv and cp
    # ------------------------------------------------------------------

    def cmd_mv(self, rest):
        self.move_or_copy("mv", rest)

    def cmd_cp(self, rest):
        self.move_or_copy("cp", rest)

    def move_or_copy(self, cmd, rest):
        try:
            flags, args = parse(rest)
        except ValueError as err:
            return self.fail(f"{cmd}: {err}")
        if len(args) < 2:
            extra = "[-r] " if cmd == "cp" else ""
            return self.fail(f"usage: {cmd} {extra}[-f] [-n] <from>... <to>   "
                             f"e.g.  {cmd} @ backup\\")

        sources = self.expand(cmd, args[:-1])
        if not sources:
            return
        dest = self.to_path(args[-1])
        into = dest.is_dir()             # mv a.txt folder  ->  folder\a.txt
        if len(sources) > 1 and not into:
            return self.fail(f"{cmd}: target '{args[-1]}' is not a folder")

        cwd = self.cwd
        plan = []                        # (from, to) pairs
        for src in sources:
            target = dest / src.name if into else dest
            name = self.shown(src)
            if src == target:
                self.fail(f"{cmd}: '{name}' and '{self.shown(target)}' are the same file")
            elif src.is_dir() and cmd == "cp" and "r" not in flags:
                self.fail(f"cp: -r not given; skipping folder '{name}'")
            elif src.is_dir() and target.is_relative_to(src):
                self.fail(f"{cmd}: cannot put folder '{name}' inside itself")
            elif cmd == "mv" and cwd.is_relative_to(src):
                self.fail(f"mv: cannot move '{name}': it contains the current folder")
            elif not target.parent.is_dir():
                self.fail(f"{cmd}: cannot create '{self.shown(target)}': No such folder")
            else:
                plan.append((src, target))
        if not plan:
            return

        clashes = [t for _, t in plan if t.exists()]
        if clashes and "n" in flags:                 # -n: never replace
            plan = [(s, t) for s, t in plan if not t.exists()]
            clashes = []
        if clashes and "f" not in flags:             # ask first
            for target in clashes[:10]:
                self.write(f"  {self.shown(target)}\n", both=True)
            if len(clashes) > 10:
                self.write(f"  ... and {len(clashes) - 10} more\n", both=True)
            self.write(f"Replace {len(clashes)} existing item(s)? "
                       "The old ones go to the Recycle Bin. [y/N] ", both=True)

            def on_answer(yes):
                if yes:
                    self.do_move_or_copy(cmd, plan)
                else:
                    self.write("Cancelled.\n")
            self.pending_answer = on_answer
            return
        self.do_move_or_copy(cmd, plan)

    def do_move_or_copy(self, cmd, plan):
        from cli_interface import to_bin      # here, to avoid a circular import

        done = []
        for src, target in plan:
            new = [] if target.exists() else [target]
            try:
                if target.exists():
                    if src.is_dir() and target.is_dir() and cmd == "cp":
                        # cp -r merges into it: only what isn't there yet is new
                        new = [target / part.relative_to(src) for part in src.rglob("*")]
                        new = [part for part in new if not part.exists() and part.parent.exists()]
                    elif src.is_dir() or target.is_dir():
                        raise OSError(f"'{self.shown(target)}' already exists "
                                      "(a folder can't replace or be replaced by something else)")
                    elif to_bin([target], self.app.free_name) != 0:
                        raise OSError(f"could not move the old '{target.name}' "
                                      "to the Recycle Bin")
                    else:
                        self.notes.append(Change("removed", target))
                        new = [target]
                if cmd == "mv":
                    shutil.move(str(src), str(target))
                    self.notes.append(Change("moved", src, to=target))
                    self.retarget_tabs(src, target)
                elif src.is_dir():
                    shutil.copytree(src, target, dirs_exist_ok=True)
                else:
                    shutil.copy2(src, target)
                done.append(target)
            except OSError as err:
                self.fail(f"{cmd}: '{self.shown(src)}': {err.strerror or err}")
            if cmd == "cp":                             # also what was copied before an error
                self.notes += [Change("added", path) for path in new if path.exists()]

        if done:
            verb = "Moved" if cmd == "mv" else "Copied"
            self.write(f"{verb} {self.app.count_text(len(done))}.\n")
            self.pending_highlight = done          # light them up in the GUI

    def retarget_tabs(self, src, target):
        """A moved file that is open in a tab keeps its tab, with the new name."""
        for tab in self.tabs:
            if tab.path is not None and tab.path.is_relative_to(src):
                tab.path = target / tab.path.relative_to(src)
                self.update_tab_title(tab)

    # ------------------------------------------------------------------
    # mkdir, rmdir, touch
    # ------------------------------------------------------------------

    def cmd_mkdir(self, rest):
        try:
            flags, args = parse(rest)
        except ValueError as err:
            return self.fail(f"mkdir: {err}")
        if not args:
            return self.fail("usage: mkdir [-p] <folder>...")
        made = []
        for name in args:
            path = self.to_path(name)
            new = None if path.exists() else path
            while new is not None and not new.parent.exists():
                new = new.parent             # -p: the first one that is new
            try:
                path.mkdir(parents="p" in flags, exist_ok="p" in flags)
                made.append(path)
                if new is not None:
                    self.notes.append(Change("added", new))
            except FileExistsError:
                self.fail(f"mkdir: cannot create folder '{name}': it already exists")
            except FileNotFoundError:
                self.fail(f"mkdir: cannot create folder '{name}': "
                          "its parent doesn't exist (use mkdir -p)")
            except OSError as err:
                self.fail(f"mkdir: cannot create folder '{name}': {err.strerror}")
        self.pending_highlight = made

    def cmd_rmdir(self, rest):
        try:
            _, args = parse(rest)
        except ValueError as err:
            return self.fail(f"rmdir: {err}")
        if not args:
            return self.fail("usage: rmdir <empty folder>...")
        for path in self.expand("rmdir", args):
            if not path.is_dir():
                self.fail(f"rmdir: '{self.shown(path)}': Not a folder")
            elif self.cwd.is_relative_to(path):
                self.fail(f"rmdir: '{self.shown(path)}': it contains the current folder")
            elif any(path.iterdir()):
                self.fail(f"rmdir: '{self.shown(path)}': folder not empty (use rm -r)")
            else:
                try:
                    path.rmdir()
                    self.notes.append(Change("removed", path, kept=[(path, True, None)]))
                except OSError as err:
                    self.fail(f"rmdir: '{self.shown(path)}': {err.strerror}")

    def cmd_touch(self, rest):
        try:
            _, args = parse(rest)
        except ValueError as err:
            return self.fail(f"touch: {err}")
        if not args:
            return self.fail("usage: touch <file>...")
        touched = []
        for name in args:
            path = self.to_path(name)
            is_new = not path.exists()
            try:
                path.touch(exist_ok=True)       # new and empty, or just a new time
                touched.append(path)
                if is_new:
                    self.notes.append(Change("added", path))
            except OSError as err:
                self.fail(f"touch: cannot touch '{name}': {err.strerror}")
        self.pending_highlight = touched

    # ------------------------------------------------------------------
    # head, tail, wc
    # ------------------------------------------------------------------

    def cmd_head(self, rest):
        self.head_or_tail("head", rest)

    def cmd_tail(self, rest):
        self.head_or_tail("tail", rest)

    def head_or_tail(self, cmd, rest):
        try:
            flags, args = parse(rest, value_flags="n")
            count = int(flags.get("n", 10))
        except ValueError as err:
            return self.fail(f"{cmd}: {err}")
        args = args or self.selected_names()       # no files: the selection
        if not args:
            return self.fail(f"usage: {cmd} [-n N] <file>...   "
                             "(or select files in the file list)")
        paths = self.expand(cmd, args)
        for i, path in enumerate(paths):
            text = self.read_text(cmd, path)
            if text is None:
                continue
            if len(paths) > 1:
                self.write(("\n" if i else "") + f"==> {self.shown(path)} <==\n", "dim")
            lines = text.splitlines()
            part = lines[:count] if cmd == "head" else lines[max(0, len(lines) - count):]
            if count and part:
                self.write("\n".join(part) + "\n")

    def cmd_wc(self, rest):
        try:
            flags, args = parse(rest)
        except ValueError as err:
            return self.fail(f"wc: {err}")
        args = args or self.selected_names()       # no files: the selection
        if not args:
            return self.fail("usage: wc [-l] [-w] [-c] <file>...   "
                             "(or select files in the file list)")
        show = [k for k in "lwc" if k in flags] or ["l", "w", "c"]
        totals = {"l": 0, "w": 0, "c": 0}
        rows = 0
        for path in self.expand("wc", args):
            if path.is_dir():
                self.fail(f"wc: {self.shown(path)}: Is a folder")
                continue
            try:
                data = path.read_bytes()
            except OSError as err:
                self.fail(f"wc: {self.shown(path)}: {err.strerror}")
                continue
            counts = {"l": data.count(b"\n"), "w": len(data.split()), "c": len(data)}
            for k in totals:
                totals[k] += counts[k]
            self.write("".join(f"{counts[k]:>8}" for k in show) + f"  {self.shown(path)}\n")
            rows += 1
        if rows > 1:
            self.write("".join(f"{totals[k]:>8}" for k in show) + "  total\n")

    # ------------------------------------------------------------------
    # grep
    # ------------------------------------------------------------------

    def cmd_grep(self, rest):
        try:
            flags, args = parse(rest)
        except ValueError as err:
            return self.fail(f"grep: {err}")
        if not args:
            return self.fail("usage: grep [-i -n -v -l -c -r] <pattern> [files or folders]")
        recursive = "r" in flags or "R" in flags
        pattern, names = args[0], args[1:]
        if not names and not recursive:
            # No files: search what is selected in the file list. A
            # selected folder is searched all the way down.
            names = self.selected_names()
            if any(self.to_path(n).is_dir() for n in names):
                recursive = True
        try:
            regex = re.compile(pattern, re.IGNORECASE if "i" in flags else 0)
        except re.error as err:
            return self.fail(f"grep: bad pattern: {err}")

        if recursive:
            files, stopped = self.grep_walk(self.expand("grep", names or ["."]))
        else:
            if not names:
                return self.fail("grep: which files? e.g.  grep hello *.txt   "
                                 "or  grep -r hello   or select files first "
                                 "(there are no pipes here)")
            files, stopped = [], None
            for path in self.expand("grep", names):
                if path.is_dir():
                    self.fail(f"grep: {self.shown(path)}: Is a folder (use grep -r)")
                else:
                    files.append(path)

        with_names = recursive or len(files) > 1
        invert = "v" in flags
        matched_files = []
        printed = 0
        for path in files:
            text = self.read_text("grep", path, quiet=recursive)
            if text is None:
                continue
            hits = 0
            for number, line in enumerate(text.splitlines(), 1):
                if bool(regex.search(line)) == invert:
                    continue
                hits += 1
                if "l" in flags or "c" in flags:
                    if "l" in flags:
                        break
                    continue
                if printed >= GREP_LINE_LIMIT:
                    continue
                if with_names:
                    self.write(self.shown(path) + ":", "dir")
                if "n" in flags:
                    self.write(f"{number}:", "dim")
                self.write(line[:500] + "\n")
                printed += 1
            if "c" in flags:
                self.write((self.shown(path) + ":" if with_names else "") + f"{hits}\n")
            elif hits and "l" in flags:
                self.write(self.shown(path) + "\n", "dir")
            if hits:
                matched_files.append(path)

        if printed >= GREP_LINE_LIMIT:
            self.write(f"(stopped printing after {GREP_LINE_LIMIT} lines)\n", "dim")
        if stopped:
            self.write(f"({stopped})\n", "dim")
        if not matched_files:
            if "c" not in flags:                   # -c already printed 0
                self.write("no matches\n", "dim")
        elif with_names:
            # Like find: the matching files open in a tab in the file list
            cwd = self.cwd
            self.app.show_results(f"grep {pattern}", matched_files, cwd)
            inside = [p for p in matched_files if p.is_relative_to(cwd)]
            self.pending_highlight = sorted({cwd / p.relative_to(cwd).parts[0] for p in inside})

    def grep_walk(self, roots):
        """Every file under roots (folders searched all the way down)."""
        files, stopped = [], None
        deadline = time.monotonic() + GREP_SECONDS
        for root in roots:
            if root.is_file():
                files.append(root)
                continue
            for folder, dirs, names in os.walk(root):
                dirs[:] = sorted((d for d in dirs if d.lower() not in SKIP_DIRS), key=str.lower)
                files.extend(Path(folder) / n for n in sorted(names, key=str.lower))
                if len(files) >= GREP_FILE_LIMIT:
                    return files[:GREP_FILE_LIMIT], f"looked at the first {GREP_FILE_LIMIT} files only"
                if time.monotonic() > deadline:
                    return files, f"stopped listing files after {GREP_SECONDS} seconds"
        return files, stopped

    # ------------------------------------------------------------------
    # which, open, history
    # ------------------------------------------------------------------

    def cmd_which(self, rest):
        _, args = parse(rest)
        if not args:
            return self.fail("usage: which <command>...")
        for name in args:
            if name.lower() in UNIX_COMMANDS | CORE_COMMANDS:
                self.write(f"{name}: built into this terminal\n")
            elif shutil.which(name):
                self.write(shutil.which(name) + "\n")
            else:
                self.fail(f"which: no {name} (not built in, not on PATH)")

    def cmd_open(self, rest):
        _, args = parse(rest)
        for path in self.expand("open", args or ["."]):
            try:
                os.startfile(path)              # its Windows app; folders -> Explorer
            except OSError as err:
                self.fail(f"open: {self.shown(path)}: {err.strerror or err}")

    def cmd_stat(self, rest):
        _, args = parse(rest)
        args = args or self.selected_names() or ["."]
        for i, path in enumerate(self.expand("stat", args)):
            try:
                st = path.stat()
            except OSError as err:
                self.fail(f"stat: {self.shown(path)}: {err.strerror}")
                continue
            def when(t):
                return datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S")
            if path.is_dir():
                try:
                    inside = sum(1 for _ in path.iterdir())
                    kind = f"folder ({inside} items inside)"
                except OSError:
                    kind = "folder"
            else:
                kind = f"{path.suffix.upper().lstrip('.') or 'plain'} file"
            self.write(("\n" if i else "") + f"  File: {path.name or path}\n", "dir")
            self.write(f"  Path: {path}\n"
                       f"  Type: {kind}\n"
                       f"  Size: {st.st_size:,} bytes\n"
                       f"Modify: {when(st.st_mtime)}\n"
                       f"Access: {when(st.st_atime)}\n"
                       f"Create: {when(st.st_birthtime if hasattr(st, 'st_birthtime') else st.st_ctime)}\n")

    def cmd_history(self, _rest):
        for number, line in enumerate(self.history, 1):
            self.write(f"{number:>5}  {line}\n")
`````

## Real terminal

### real_terminal.py

`````python
"""A real terminal in a tab: Linux, PowerShell or Command Prompt. Everything
works in it that works in Windows Terminal: vim, nano, gdb, nc, ssh, sudo,
interactive Python.

    console.py   runs the shell
    screen.py    works out what its screen looks like
    this file    shows that screen, and sends it what you type

It shares the current folder with the file list: each prompt tells us where
the shell is, and clicking a folder types a cd into it."""

import os
import re
import shlex
import shutil
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import font

import recycle_bin
import revert
import screen
import theme
import wsl_bridge
from changes import Change
from console import Console, environment
from theme import px

HISTORY_LINES = 10_000            # kept above the screen
FRAME = 15                        # milliseconds between looking for new output
WORK = 0.03                       # seconds of output handled at a time
FOR_US = {"app", "changes", "trash", "restore", "web"}     # linux_start.sh sends these on
# An @ on its own, not in quotes: the selected files. me@host is left alone.
AT = re.compile(r"""'[^']*'|"(?:\\.|[^"\\])*"|\\.|(?P<at>(?<!\S)@(?![^\s;|&)]))""", re.DOTALL)
OWN_FOLDERS = re.compile(r"[A-Za-z]:\\|\\\\wsl(\.localhost|\$)\\", re.IGNORECASE)

POWERSHELL_PROMPT = (
    "$p8 = $function:prompt; function global:prompt { [char]27 + ']9;9;' + $PWD.ProviderPath"
    " + [char]27 + '\\' + (& $p8) }")
SHELLS = {"linux": "Linux", "powershell": "PowerShell", "cmd": "Command Prompt"}

# The Escape key, sent so that the next letter isn't taken for Alt+letter
ESCAPE = "\x1b[27;1;27;1;0;1_\x1b[27;1;27;0;0;1_"
KEYS = {"Return": "\r", "KP_Enter": "\r", "BackSpace": "\x7f", "Tab": "\t", "Escape": ESCAPE,
        "ISO_Left_Tab": "\x1b[Z"}
ARROWS = {"Up": "A", "Down": "B", "Right": "C", "Left": "D", "Home": "H", "End": "F",
          "F1": "P", "F2": "Q", "F3": "R", "F4": "S"}
NUMBERED = {"Insert": 2, "Delete": 3, "Prior": 5, "Next": 6, "F5": 15, "F6": 17, "F7": 18,
            "F8": 19, "F9": 20, "F10": 21, "F11": 23, "F12": 24}
SHIFT, CTRL, ALT = 0x1, 0x4, 0x20000


def key_codes(key, letter, state, app_arrows):
    """What a terminal sends for a key; "" for none."""
    shift, ctrl, alt = (bool(state & bit) for bit in (SHIFT, CTRL, ALT))
    held = 1 + shift + 2 * alt + 4 * ctrl
    if key in ARROWS:
        if held > 1:
            return f"\x1b[1;{held}{ARROWS[key]}"
        return ("\x1bO" if app_arrows or key in ("F1", "F2", "F3", "F4") else "\x1b[") + ARROWS[key]
    if key in NUMBERED:
        return f"\x1b[{NUMBERED[key]}{f';{held}' if held > 1 else ''}~"
    if key == "Tab" and shift:
        return "\x1b[Z"
    if key == "BackSpace" and ctrl:
        return "\x17"                     # delete the word before
    if key in KEYS:
        return ("\x1b" if alt and key != "Escape" else "") + KEYS[key]
    if ctrl and key == "space":
        return "\x00"
    if not letter:
        return ""
    # Some keyboards type @ or { with AltGr, which arrives as Ctrl+Alt
    return "\x1b" + letter if alt and not ctrl else letter


class RealTerminal:
    real = True                       # not a TerminalPane

    def __init__(self, root, app, top, shell):
        self.root = root
        self.app = app
        self.shell = shell
        self.folder = app.current_path    # where it is while not shown
        self.visited = []                 # for the Back and Forward buttons
        self.undone = []
        self.number = 0                   # its tab, filled in by TerminalTabs
        self.button = None
        self.tabs = []                    # it has no tabs of files below it
        self.closed = False
        self.console_link = None          # the Console, once the size is known
        self.screen = None
        self.at_prompt = False            # False while a program runs in it
        self.started = 0.0
        self.resize_job = None
        self.styles = {}                  # (colours, flags) -> tag name
        self.talk = None                  # folder for linux_start.sh's questions
        self.shell_folder = None          # where the shell was at its last prompt
        self.before = None                # the folder before the running command (changes.py)
        self.waiting = ""                 # the question a revert waits with (linux_start.sh)
        self.notes = []                   # what rm did meanwhile
        self.first = 1                    # the text line where the screen begins

        self.console = tk.Frame(top, bg=theme.TERM)
        self.text = tk.Text(
            self.console, bg=theme.TERM, fg=theme.TERM_TEXT, font=theme.MONO, wrap="none",
            insertbackground=theme.TERM_TEXT, blockcursor=True, bd=0, highlightthickness=0,
            selectbackground=theme.TERM_SELECT, inactiveselectbackground=theme.TERM_SELECT,
            padx=px(12), pady=px(8), width=1, height=1)
        bar = theme.scrollbar(self.console, self.text.yview, look="Dark")
        self.text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.font = font.Font(font=theme.MONO)

        self.text.bind("<Key>", self.on_key)
        app.bind_copy_keys(self.text)     # Ctrl+Shift+C / V; Ctrl+C goes to on_ctrl_c
        self.text.bind("<<Paste>>", self.on_paste)
        self.text.bind("<<PasteSelection>>", lambda e: "break")
        self.text.bind("<<Cut>>", lambda e: "break")
        self.text.bind("<MouseWheel>", self.on_wheel)
        self.text.bind("<ButtonRelease-1>", lambda e: self.place_cursor(), add="+")
        self.text.bind("<Configure>", self.on_resize)

    # Starting and ending --------------------------------------------------

    def command(self):
        """(command line, folder to start in, extra environment)"""
        folder = str(self.folder)
        if self.shell == "linux":
            script = wsl_bridge.linux_path(str(Path(__file__).with_name("linux_start.sh")))
            place = wsl_bridge.linux_path(folder)
            self.talk = Path(tempfile.mkdtemp(prefix="project8-"))
            # WSLENV: which variables Linux gets (/p: as a Linux path)
            return (f'wsl.exe --cd "{place}" -e bash --rcfile "{script}"', Path.home(),
                    {"P8_DIR": str(self.talk), "WSLENV": "P8_DIR/p"})
        if self.shell == "powershell":
            return f'powershell.exe -NoLogo -NoExit -Command "{POWERSHELL_PROMPT}"', folder, {}
        return "cmd.exe", folder, {"PROMPT": "$e]9;9;$P$e\\$P$G"}

    def start(self, cols, rows):
        self.screen = screen.Screen(cols, rows, self.send, self.on_code)
        self.text.insert("1.0", "\n" * (rows - 1))
        command, folder, extra = self.command()
        self.started = time.monotonic()
        try:
            self.console_link = Console(command, folder, cols, rows, environment(**extra))
        except OSError as err:
            self.screen.feed(f"Could not start {SHELLS[self.shell]}: {err}")
            self.draw()
            return
        self.poll()

    def poll(self):
        if self.closed:
            return
        ended = self.console_link.exit_code()     # before reading, to miss nothing
        until = time.monotonic() + WORK
        got = False
        while time.monotonic() < until and (data := self.console_link.read()):
            self.screen.feed(data)
            got = True
        if got:
            self.draw()
        elif ended is not None:
            self.ended(ended)
            return
        self.root.after(1 if got else FRAME, self.poll)

    def ended(self, code):
        """After exit: close the tab. If it never really started, show why."""
        if code != 0 and time.monotonic() - self.started < 5:
            self.screen.feed(f"\r\n{SHELLS[self.shell]} ended with code {code}.\r\n")
            self.at_prompt = False
            self.draw()
        else:
            self.app.terminals.close(self)

    def shut_down(self):
        self.closed = True
        if self.console_link is not None:
            self.console_link.close()
        self.record()
        if self.talk is not None:
            shutil.rmtree(self.talk, ignore_errors=True)
        self.console.destroy()

    # Size -----------------------------------------------------------------

    def on_resize(self, _event):
        if self.resize_job is not None:
            self.root.after_cancel(self.resize_job)
        self.resize_job = self.root.after(80, self.resize)

    def resize(self):
        self.resize_job = None
        if self.closed or not self.text.winfo_ismapped():
            return
        cols = (self.text.winfo_width() - 2 * px(12)) // self.font.measure("0")
        rows = (self.text.winfo_height() - 2 * px(8)) // self.font.metrics("linespace")
        cols, rows = max(20, min(cols, 500)), max(4, min(rows, 200))
        if self.screen is None:
            self.start(cols, rows)
        elif (cols, rows) != (self.screen.cols, self.screen.rows):
            self.screen.resize(cols, rows)
            if self.console_link is not None:
                self.console_link.resize(cols, rows)
            self.draw()

    # Showing the screen -----------------------------------------------------

    def tag_for(self, style):
        if style not in self.styles:
            colour, back, flags = style
            colour, back = colour or theme.TERM_TEXT, back or theme.TERM
            if flags & screen.REVERSE:
                colour, back = back, colour
            if flags & screen.DIM:
                colour = theme.TERM_MUTED
            if flags & screen.HIDDEN:
                colour = back
            look = [word for bit, word in ((screen.BOLD, "bold"), (screen.ITALIC, "italic"))
                    if flags & bit]
            name = f"style{len(self.styles)}"
            self.text.tag_configure(
                name, foreground=colour, underline=bool(flags & screen.UNDERLINE),
                overstrike=bool(flags & screen.STRIKE), font=(*theme.MONO, *look),
                # Only if it has one, or it would cover the selection's colour
                background=back if back != theme.TERM else "")
            self.text.tag_raise("sel")
            self.styles[style] = name
        return self.styles[style]

    def pieces(self, row, keep=0):
        """A row as text, tag, text, tag ... without the empty end (but at
        least keep places)."""
        end = len(row)
        while end > keep and row[end - 1] == screen.BLANK:
            end -= 1
        parts = []
        start = 0
        while start < end:
            style = row[start][1]
            stop = start + 1
            while stop < end and row[stop][1] == style:
                stop += 1
            parts += ["".join(cell[0] for cell in row[start:stop]),
                      "" if style == screen.PLAIN else self.tag_for(style)]
            start = stop
        return parts

    def draw(self):
        view = self.screen
        text = self.text
        at_end = text.yview()[1] > 0.999          # not if you scrolled up to read

        # Rows that left the screen are now history, above it
        for row in view.history[-HISTORY_LINES:]:
            text.insert(f"{self.first}.0", "\n")
            parts = self.pieces(row)
            if parts:
                text.insert(f"{self.first}.0", *parts)
            self.first += 1
        view.history.clear()
        extra = self.first - 1 - HISTORY_LINES
        if extra > 500:
            text.delete("1.0", f"{extra + 1}.0")
            self.first -= extra

        # As many lines as the screen has rows
        wanted = self.first + view.rows - 1
        have = int(text.index("end-1c").split(".")[0])
        if have < wanted:
            text.insert("end-1c", "\n" * (wanted - have))
        elif have > wanted:
            text.delete(f"{wanted}.end", "end-1c")

        view.changed.add(view.y)
        for number in view.changed:
            if number < view.rows:
                line = self.first + number
                parts = self.pieces(view.lines[number], view.x if number == view.y else 0)
                text.delete(f"{line}.0", f"{line}.end")
                if parts:
                    text.insert(f"{line}.0", *parts)
        view.changed = {view.y}                   # its padding for the cursor goes next time

        self.place_cursor()
        if at_end:
            text.yview_moveto(1.0)
            text.xview_moveto(0)
        if view.bells:
            view.bells = 0
            text.bell()

    def place_cursor(self):
        """The program decides where the cursor is, not a mouse click."""
        if self.screen is None:
            return
        view = self.screen
        before = "".join(cell[0] for cell in view.lines[view.y][:view.x])
        self.text.mark_set("insert", f"{self.first + view.y}.{len(before)}")
        shown = px(2) if view.mode(25) else 0
        if self.text.cget("insertwidth") != shown:
            self.text.configure(insertwidth=shown, blockcursor=bool(shown))

    # Keys, mouse, paste -----------------------------------------------------

    def send(self, text):
        if self.console_link is not None and text:
            self.console_link.write(text)

    def type(self, text):
        """Send what the user typed."""
        if "\r" in text:
            self.at_prompt = False            # until the next prompt
        self.send(text)
        self.text.yview_moveto(1.0)

    def on_key(self, event):
        if event.keysym == "F4" and event.state & ALT:
            return None                       # Windows: close the window
        if event.state & SHIFT and event.keysym in ("Prior", "Next"):
            self.text.yview_scroll(-1 if event.keysym == "Prior" else 1, "pages")
            return "break"
        if self.screen is not None:
            codes = key_codes(event.keysym, event.char, event.state, self.screen.mode(1))
            if codes:
                self.text.tag_remove("sel", "1.0", "end")
                if codes == "\r" and self.at_prompt and self.shell == "linux" and self.has_at():
                    codes = "\x18@\r"         # linux_start.sh fills in the names first
                self.type(codes)
        return "break"

    def has_at(self):
        """Is there an @ in the command? It may be a few lines long; looking a
        line too far up does no harm, as bash checks the command itself."""
        rows = self.screen.lines[max(0, self.screen.y - 8):self.screen.y + 1]
        return any(cell[0] == "@" for row in rows for cell in row)

    def on_ctrl_c(self, _event):
        self.type("\x03")
        return "break"

    def on_paste(self, _event):
        """Paste text, or the names of the files that were copied."""
        if self.app.clipboard:
            self.type(self.names_for(self.app.clipboard) + " ")
            return "break"
        try:
            text = self.text.clipboard_get()
        except tk.TclError:                   # empty, or a picture
            return "break"
        # A pasted ESC could end the paste early and run what follows
        text = text.replace("\r\n", "\r").replace("\n", "\r").replace("\x1b", "")
        if self.screen is not None and self.screen.mode(2004):
            self.send(f"\x1b[200~{text}\x1b[201~")
        else:
            self.type(text)
        return "break"

    def on_wheel(self, event):
        if self.screen is not None and self.screen.main is not None:
            key = "Up" if event.delta > 0 else "Down"      # vim and less have no history
            self.send(key_codes(key, "", 0, self.screen.mode(1)) * 3)
            return "break"
        return None

    # The current folder -------------------------------------------------------

    def on_code(self, number, text):
        """OSC 9;9 comes with every prompt and names the shell's folder.
        OSC 777;p8 says that linux_start.sh has a question for us."""
        if number == "777" and text.startswith("p8;"):
            self.answer(text[3:])
            return
        if number != "9" or not text.startswith("9;"):
            return
        self.at_prompt = True
        self.record()
        if self.reverting is not None:        # Ctrl+C: bash is back at its prompt
            self.reverting.close()
        name = text[2:].strip('"')
        # Any program can print this code, even a file shown with cat. Only
        # local folders count, so it can't make us connect to another computer.
        if not OWN_FOLDERS.match(name):
            return
        self.shell_folder = Path(name)
        self.root.after_idle(self.follow, self.shell_folder)

    # Questions from linux_start.sh ----------------------------------------

    def answer(self, name):
        """A file shown with cat can print this code too, but it can't put a
        question in our folder, so nothing happens then."""
        if self.talk is None or not re.fullmatch(r"\d+-\d+", name):
            return
        question = self.talk / f"{name}.ask"
        try:
            what, *words = question.read_bytes().decode("utf-8", "replace").split("\0")[:-1]
            question.unlink()
        except (OSError, ValueError):
            return
        reply = ""
        if what == "before":
            folder = wsl_bridge.windows_path(words[0])
            if folder is not None and self.before is None:
                self.before = self.app.changes.begin(words[1], folder)
        elif what == "at":
            reply = self.fill_at(*words)
        elif what == "rm":
            reply = self.to_bin(words)
        elif what == "revert":
            reply = self.start_revert(words[0], words[1:])
        elif what == "chosen":                # answered later, by ask_revert
            self.waiting = name
            return
        elif what == "answer" and self.reverting is not None:
            reply = self.reverting.answer(words[0].strip().lower() in ("y", "yes"))
        elif what == "run" and words[0] in FOR_US:
            line = " ".join(f'"{word}"' if " " in word else word for word in words)
            self.root.after_idle(lambda: self.app.terminals.for_commands().run_command(line))
        self.reply(name, reply)

    def reply(self, name, reply):
        try:
            for old in self.talk.glob("*.done"):
                old.unlink()
            part = self.talk / f"{name}.part"
            part.write_text(reply, encoding="utf-8", newline="\n")
            part.rename(self.talk / f"{name}.done")
        except OSError:
            pass                              # bash gives up waiting by itself

    @property
    def reverting(self):
        job = self.app.reverting
        return job if job is not None and job.terminal is self else None

    def start_revert(self, place, words):
        """revert 5, typed in bash. Returns what is wrong, or "" """
        try:
            revert.start(self.app, self, words, wsl_bridge.windows_path(place) or self.cwd)
        except ValueError as err:
            return f"revert: {err}"
        self.waiting = ""
        return ""

    def ask_revert(self, text):
        """Files were chosen: bash is waiting to show this question."""
        if not self.waiting:                  # not yet, the button was very quick
            if self.reverting is not None:
                self.root.after(50, self.ask_revert, text)
            return
        if self.app.terminal is not self:
            self.app.terminals.select(self)
        self.text.focus_force()
        self.reply(self.waiting, text)

    def revert_closed(self):
        """The Revert tab was closed."""
        self.send("\x03")

    def fill_at(self, place, line):
        """The command with the selected files in place of @, or "" if it has
        no @ or nothing is selected."""
        if not any(found["at"] for found in AT.finditer(line)):
            return ""
        paths = self.app.selected_paths()
        if not paths:
            self.app.status_var.set("@: select files in the file list first")
            return ""
        if place == wsl_bridge.linux_path(str(self.cwd)):
            names = self.names_for(paths)
        else:                                 # the file list shows another folder
            names = shlex.join(wsl_bridge.linux_path(str(path)) for path in paths)
        return AT.sub(lambda found: names if found["at"] else found[0], line)

    def to_bin(self, names):
        """rm on a Windows drive. Returns what went wrong."""
        paths = [wsl_bridge.windows_path(name) for name in names]
        paths = [path for path in paths if path is not None]
        recycle_bin.delete(paths, self.app.free_name, recycle_bin.recycle)
        left = [path for path in paths if os.path.lexists(path)]
        self.notes += [Change("removed", path) for path in paths if path not in left]
        self.root.after_idle(self.app.refresh_bin)
        return "\n".join(f"rm: cannot remove '{wsl_bridge.linux_path(str(path))}': "
                         "in use, or needs administrator rights" for path in left)

    def record(self):
        """The command has ended: see what it did to the files."""
        before, self.before = self.before, None
        notes, self.notes = self.notes, []
        if before is not None:
            self.app.changes.end(before, notes)
            self.app.refresh_changes()

    def follow(self, folder):
        if self.closed or not folder.is_dir():
            return
        if self.app.terminal is self:
            self.app.load_directory(folder)   # also shows what the command changed
        else:
            self.folder = folder
            self.app.terminals.refresh()

    @property
    def cwd(self):
        return self.app.current_path if self.app.terminal is self else self.folder

    def go(self, folder):
        """Type a cd into the shell (the file list follows its next prompt)."""
        if folder == self.app.current_path.parent:
            line = "cd .."
        elif self.shell == "linux":
            line = f"cd {shlex.quote(wsl_bridge.linux_path(str(folder)))}"
        elif self.shell == "powershell":
            line = "cd -LiteralPath '" + str(folder).replace("'", "''") + "'"
        else:
            line = f'cd /d "{folder}"'
        self.run(line)

    def run(self, line):
        # First remove what was typed: Ctrl+E Ctrl+U in bash, Escape in the others
        self.type(("\x05\x15" if self.shell == "linux" else ESCAPE) + line + "\r")

    def can_use(self, paths):
        """Can Delete and Details use this shell's own rm and stat? Only in Linux
        at its prompt, for files on Windows drives (rm uses the Recycle Bin there)."""
        return (self.shell == "linux" and self.at_prompt and self.shell_folder == self.cwd
                and all(re.match(r"[A-Za-z]:\\", str(path)) for path in paths))

    def fill_in(self, line):
        """Put a command at the prompt. It runs when you press Enter."""
        self.type("\x05\x15" + line)        # first remove what was typed
        self.text.focus_set()
        self.app.status_var.set("Press Enter in the terminal to delete, Ctrl+C to cancel")

    # What TerminalTabs and the window ask of every terminal ----------------------

    def is_free(self):
        return self.at_prompt

    def names_for(self, paths):
        """File names as you would type them in this shell."""
        names = []
        for path in paths:
            name = str(path.relative_to(self.cwd)) if path.is_relative_to(self.cwd) else str(path)
            if self.shell == "linux":
                name = wsl_bridge.linux_path(name)
                names.append(shlex.quote(f"./{name}" if name.startswith("-") else name))
            elif self.shell == "powershell":
                safe = re.fullmatch(r"[\w.\\:-]+", name) and not name.startswith("-")
                names.append(name if safe else "'" + name.replace("'", "''") + "'")
            else:
                names.append(name if re.fullmatch(r"[\w.\\:-]+", name) else f'"{name}"')
        return " ".join(names)

    def on_path_change(self):
        self.app.terminals.refresh()

    def update_hint(self):
        self.app.terminals.refresh()

    def all_running(self):
        return []

    def find_tab(self, _path):
        return None
`````

### screen.py

`````python
"""The screen of a real terminal, without any window: feed() takes what a
program prints and keeps track of which letter, in which colour, is where.

Programs move the cursor, change colours and so on with codes such as
ESC[2J (clear) or ESC[31m (red). The names used here: CSI = ESC[ ...,
OSC = ESC] ..., SGR = the colour codes."""

import re
import unicodedata

TOKENS = re.compile(
    r"\x1b\[(?P<params>[0-?]*)(?P<between>[ -/]*)(?P<csi>[@-~])"
    r"|\x1b\](?P<osc>[^\x07\x1b]*)(?:\x07|\x1b\\)"
    r"|\x1b[PX^_][^\x1b]*\x1b\\"                        # other long codes: skipped
    r"|\x1b(?P<set>[()*+])(?P<charset>.)"
    r"|\x1b(?P<esc>[ -'\-./]*[0-OQ-WYZ\\`a-~])"
    r"|(?P<control>[\x00-\x1a\x1c-\x1f\x7f])"
    r"|(?P<text>[^\x00-\x1f\x7f]+)", re.DOTALL)
MAX_CODE = 100_000                # an unfinished code longer than this is garbage

PLAIN = (None, None, 0)           # text colour, background, and these:
BOLD, DIM, ITALIC, UNDERLINE, REVERSE, STRIKE, HIDDEN = 1, 2, 4, 8, 16, 32, 64
SGR_ON = {1: BOLD, 2: DIM, 3: ITALIC, 4: UNDERLINE, 7: REVERSE, 8: HIDDEN, 9: STRIKE}
SGR_OFF = {22: BOLD | DIM, 23: ITALIC, 24: UNDERLINE, 27: REVERSE, 28: HIDDEN, 29: STRIKE}
BLANK = (" ", PLAIN)

COLOURS = ("#3B3B3B #E74856 #16C60C #F9F1A5 #5A9BFF #C678DD #61D6D6 #CCCCCC "
           "#767676 #FF6B76 #4BE04B #FFFF9E #82B4FF #E39BF0 #8BF0F0 #F2F2F2").split()
LINE_DRAWING = str.maketrans("`afgjklmnopqrstuvwxyz{|}~", "◆▒°±┘┐┌└┼⎺⎻─⎼⎽├┤┴┬│≤≥π≠£·")


def colour(number):
    """One of the 256 numbered colours as #rrggbb."""
    if number < 16:
        return COLOURS[number]
    if number < 232:
        number -= 16
        levels = (0, 95, 135, 175, 215, 255)
        return "#%02x%02x%02x" % (levels[number // 36], levels[number // 6 % 6],
                                  levels[number % 6])
    return "#%02x%02x%02x" % ((8 + (number - 232) * 10,) * 3)


def width_of(letter):
    """2 for Chinese and emoji, 0 for accents that join the letter before."""
    if letter < "\u0300":
        return 1
    if unicodedata.category(letter) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(letter) in "WF" else 1


class Screen:

    def __init__(self, cols, rows, reply, on_code):
        """reply(text) answers a question from the program; on_code(number,
        text) is called for OSC codes (the title, the current folder)."""
        self.cols, self.rows = cols, rows
        self.reply = reply
        self.on_code = on_code
        self.unfinished = ""              # a code whose end is still to come
        self.history = []                 # rows that left at the top, until taken
        self.bells = 0
        self.reset()

    def reset(self):
        self.lines = [self.blank_row() for _ in range(self.rows)]
        self.changed = set(range(self.rows))
        self.x = self.y = 0
        self.wrap_next = False            # the last column is full
        self.style = PLAIN
        self.top, self.bottom = 0, self.rows - 1       # the part that scrolls
        self.saved = (0, 0, PLAIN)
        self.main = None                  # the normal screen, while vim has its own
        self.modes = {7: True, 25: True}  # 7 wrap, 25 cursor shown, 1 arrows, 2004 paste
        self.line_drawing = False
        self.last = " "

    def blank_row(self):
        # Erasing uses the current background colour
        style = getattr(self, "style", PLAIN)
        cell = BLANK if style[1] is None else (" ", (None, style[1], 0))
        return [cell] * self.cols

    def mode(self, number):
        return self.modes.get(number, False)

    def resize(self, cols, rows):
        for lines in filter(None, (self.lines, self.main and self.main[0])):
            for row in lines:
                row[cols:] = [BLANK] * (cols - len(row))
        while len(self.lines) > rows:     # drop empty rows below, else the top ones
            if self.y < len(self.lines) - 1:
                self.lines.pop()
            else:
                self.push(self.lines.pop(0))
                self.y -= 1
        self.cols, self.rows = cols, rows
        for lines in filter(None, (self.lines, self.main and self.main[0])):
            del lines[rows:]
            lines.extend([BLANK] * cols for _ in range(rows - len(lines)))
        self.x, self.y = min(self.x, cols - 1), min(self.y, rows - 1)
        self.top, self.bottom = 0, rows - 1
        self.wrap_next = False
        self.changed = set(range(rows))

    def push(self, row):
        if self.main is None:             # vim's own screen has no history
            self.history.append(row)

    # ------------------------------------------------------------------

    def feed(self, data):
        data = self.unfinished + data
        self.unfinished = ""
        position = 0
        while position < len(data):
            token = TOKENS.match(data, position)
            if token is None:             # starts with an ESC that isn't complete
                if len(data) - position < MAX_CODE and not self.is_broken(data, position):
                    self.unfinished = data[position:]
                    return
                position += 1
                continue
            position = token.end()
            kind = token.lastgroup
            if kind == "text":
                self.write(token["text"])
            elif kind == "control":
                self.control(token["control"])
            elif kind == "csi":
                self.csi(token["params"], token["between"], token["csi"])
            elif kind == "osc":
                number, _, text = token["osc"].partition(";")
                self.on_code(number, text)
            elif kind == "charset":
                if token["set"] == "(":
                    self.line_drawing = token["charset"] == "0"
            elif kind == "esc":
                self.escape(token["esc"])

    @staticmethod
    def is_broken(data, position):
        """True if more text can't complete this code: another one has begun."""
        following = data.find("\x1b", position + 1)
        return following != -1 and following + 1 < len(data) and data[following + 1] != "\\"

    def write(self, text):
        if self.line_drawing:
            text = text.translate(LINE_DRAWING)
        self.last = text[-1]
        if text.isascii():                # the usual case: a piece of a row at a time
            while text:
                self.wrap_if_full()
                piece = text[:self.cols - self.x]
                text = text[len(piece):]
                self.put([(letter, self.style) for letter in piece])
            return
        for letter in text:
            width = width_of(letter)
            if width == 0:
                before = self.x - (0 if self.wrap_next else 1)
                if before >= 0 and self.lines[self.y][before][0] == "" and before > 0:
                    before -= 1
                if before >= 0:
                    old, style = self.lines[self.y][before]
                    if len(old) < 8:
                        self.lines[self.y][before] = (old + letter, style)
                        self.changed.add(self.y)
                continue
            self.wrap_if_full()
            if width == 2 and self.x == self.cols - 1 and self.mode(7):
                self.x = 0
                self.line_feed()
            # A wide letter takes two places; the second one is empty
            self.put([(letter, self.style), ("", self.style)][:width])

    def wrap_if_full(self):
        if self.wrap_next:
            self.wrap_next = False
            if self.mode(7):
                self.x = 0
                self.line_feed()

    def put(self, cells):
        row = self.lines[self.y]
        cells = cells[:self.cols - self.x]
        end = self.x + len(cells)
        if row[self.x][0] == "" and self.x > 0:         # half of a wide letter is left
            row[self.x - 1] = (" ", row[self.x - 1][1])
        if end < self.cols and row[end][0] == "":
            row[end] = (" ", row[end][1])
        row[self.x:end] = cells
        self.changed.add(self.y)
        self.x = end
        if self.x >= self.cols:
            self.x = self.cols - 1
            self.wrap_next = True

    def control(self, letter):
        if letter == "\r":
            self.x = 0
        elif letter in "\n\x0b\x0c":
            self.line_feed()
        elif letter == "\b":
            self.x = max(0, self.x - 1)
        elif letter == "\t":
            self.x = min(self.cols - 1, (self.x // 8 + 1) * 8)
        elif letter == "\x07":
            self.bells += 1
            return
        self.wrap_next = False

    def line_feed(self):
        if self.y == self.bottom:
            self.scroll(1)
        elif self.y < self.rows - 1:
            self.y += 1

    def scroll(self, count, top=None):
        """Move the rows from top to the end of the scrolling part up (or down
        if count is negative)."""
        region = top is None
        top = self.top if region else top
        for _ in range(min(abs(count), self.bottom - top + 1)):
            if count > 0:
                row = self.lines.pop(top)
                if region and top == 0:
                    self.push(row)
                self.lines.insert(self.bottom, self.blank_row())
            else:
                self.lines.pop(self.bottom)
                self.lines.insert(top, self.blank_row())
        self.changed.update(range(top, self.bottom + 1))

    def escape(self, code):
        if code == "7":
            self.saved = (self.x, self.y, self.style)
        elif code == "8":
            self.x, self.y, self.style = self.saved
            self.x, self.y = min(self.x, self.cols - 1), min(self.y, self.rows - 1)
        elif code in "DE":
            self.x = 0 if code == "E" else self.x
            self.line_feed()
        elif code == "M":
            if self.y == self.top:
                self.scroll(-1)
            else:
                self.y = max(0, self.y - 1)
        elif code == "c":
            self.reset()
        self.wrap_next = False

    # CSI codes ------------------------------------------------------------

    def csi(self, params, between, code):
        if code == "m":
            if not between and params[:1] not in ("<", "=", ">", "?"):
                self.sgr(params)
            return
        private = params[:1] if params[:1] in ("<", "=", ">", "?") else ""
        numbers = [int(n) if n.isdecimal() else 0
                   for n in re.split("[;:]", params[len(private):])]
        numbers = [min(n, 99_999) for n in numbers]
        if code in "hl":
            if private == "?":
                for number in numbers:
                    self.set_mode(number, code == "h")
            return
        if code == "c" and not private:           # "what are you?"
            self.reply("\x1b[?61;6;22c")
            return
        if code == "n" and numbers[0] == 6:       # "where is the cursor?"
            self.reply(f"\x1b[{self.y + 1};{self.x + 1}R")
            return
        if code == "n" and numbers[0] == 5:
            self.reply("\x1b[0n")
            return
        if private or between:
            return
        first = max(1, numbers[0])
        second = max(1, numbers[1]) if len(numbers) > 1 else 1
        row = self.lines[self.y]
        blank = self.blank_row()[:1]
        if code != "b":
            self.wrap_next = False

        if code in "AF":
            self.y = max(self.top if self.y >= self.top else 0, self.y - first)
        elif code in "BEe":
            self.y = min(self.bottom if self.y <= self.bottom else self.rows - 1, self.y + first)
        elif code in "Ca":
            self.x = min(self.cols - 1, self.x + first)
        elif code == "D":
            self.x = max(0, self.x - first)
        elif code in "G`":
            self.x = min(self.cols, first) - 1
        elif code == "d":
            self.y = min(self.rows, first) - 1
        elif code in "Hf":
            self.y, self.x = min(self.rows, first) - 1, min(self.cols, second) - 1
        elif code == "I":
            self.x = min(self.cols - 1, (self.x // 8 + first) * 8)
        elif code == "Z":
            self.x = max(0, ((self.x + 7) // 8 - first) * 8)
        elif code == "J":
            self.erase_screen(numbers[0])
        elif code == "K":
            start, end = ((self.x, self.cols), (0, self.x + 1), (0, self.cols))[min(numbers[0], 2)]
            row[start:end] = blank * (end - start)
            self.changed.add(self.y)
        elif code == "X":
            end = min(self.cols, self.x + first)
            row[self.x:end] = blank * (end - self.x)
            self.changed.add(self.y)
        elif code == "P":
            del row[self.x:self.x + first]
            row.extend(blank * (self.cols - len(row)))
            self.changed.add(self.y)
        elif code == "@":
            row[self.x:self.x] = blank * min(first, self.cols)
            del row[self.cols:]
            self.changed.add(self.y)
        elif code in "LM" and self.top <= self.y <= self.bottom:
            self.scroll(first if code == "M" else -first, top=self.y)
            self.x = 0
        elif code == "S":
            self.scroll(first)
        elif code == "T":
            self.scroll(-first)
        elif code == "b":                         # the last letter again
            self.write(self.last * min(first, self.cols * self.rows))
        elif code == "r":
            bottom = min(self.rows, numbers[1]) if len(numbers) > 1 and numbers[1] else self.rows
            if first < bottom:
                self.top, self.bottom = first - 1, bottom - 1
                self.x = self.y = 0
        elif code == "s":
            self.escape("7")
        elif code == "u":
            self.escape("8")
        if code in "EF":
            self.x = 0

    def erase_screen(self, what):
        if what == 3:
            return                                # the history: keep it
        rows = {0: range(self.y + 1, self.rows), 1: range(self.y)}.get(what, range(self.rows))
        for number in rows:
            self.lines[number] = self.blank_row()
        row, blank = self.lines[self.y], self.blank_row()
        if what == 0:
            row[self.x:] = blank[self.x:]
        elif what == 1:
            row[:self.x + 1] = blank[:self.x + 1]
        self.changed.update(range(self.rows))

    def set_mode(self, number, on):
        self.modes[number] = on
        if number in (47, 1047, 1049) and on != (self.main is not None):
            if on:                                # vim, less, top: a screen of their own
                self.main = (self.lines, self.x, self.y, self.style)
                self.lines = [[BLANK] * self.cols for _ in range(self.rows)]
            else:
                self.lines, self.x, self.y, self.style = self.main
                self.main = None
                self.x, self.y = min(self.x, self.cols - 1), min(self.y, self.rows - 1)
            self.top, self.bottom = 0, self.rows - 1
            self.wrap_next = False
            self.changed = set(range(self.rows))

    def sgr(self, params):
        text, back, flags = self.style
        codes = []
        for part in (params or "0").split(";"):
            pieces = part.split(":")              # 38:2::r:g:b, or 4:3 (wavy underline)
            if pieces[0] in ("38", "48") and len(pieces) > 2:
                wanted = pieces[:2] + (pieces[-3:] if pieces[1] == "2" else pieces[2:3])
                codes += wanted
            else:
                codes.append("24" if part == "4:0" else pieces[0])
        codes = [int(code) if code.isdecimal() else 0 for code in codes]
        position = 0
        while position < len(codes):
            code = codes[position]
            position += 1
            if code == 0:
                text, back, flags = PLAIN
            elif code in SGR_ON:
                flags |= SGR_ON[code]
            elif code in SGR_OFF:
                flags &= ~SGR_OFF[code]
            elif code in (38, 48):
                kind = codes[position] if position < len(codes) else 0
                values = [min(v, 255) for v in codes[position + 1:position + (4 if kind == 2 else 2)]]
                position += 1 + len(values)
                if kind == 2 and len(values) == 3:
                    chosen = "#%02x%02x%02x" % tuple(values)
                elif kind == 5 and values:
                    chosen = colour(values[0])
                else:
                    continue
                text, back = (chosen, back) if code == 38 else (text, chosen)
            elif 30 <= code <= 37 or 90 <= code <= 97:
                text = COLOURS[code - 30 if code < 40 else code - 82]
            elif 40 <= code <= 47 or 100 <= code <= 107:
                back = COLOURS[code - 40 if code < 50 else code - 92]
            elif code == 39:
                text = None
            elif code == 49:
                back = None
        self.style = (text, back, flags)
`````

### console.py

`````python
"""Runs a program in a real Windows console (ConPTY, which Windows Terminal
uses too). The program sees a keyboard and a screen, so vim, gdb, nc and
password prompts work. What it draws arrives as text with codes in it, which
screen.py understands."""

import codecs
import ctypes
import os
import queue
import threading
from ctypes import wintypes

PSEUDOCONSOLE = 0x00020016        # "attach the program to this console"
EXTENDED_STARTUP, UNICODE_ENVIRONMENT, USE_HANDLES = 0x00080000, 0x400, 0x100
STILL_ACTIVE = 259

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class Size(ctypes.Structure):
    _fields_ = [("cols", ctypes.c_short), ("rows", ctypes.c_short)]


class StartupInfo(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("reserved", wintypes.LPWSTR),
                ("desktop", wintypes.LPWSTR), ("title", wintypes.LPWSTR),
                ("numbers", wintypes.DWORD * 7), ("flags", wintypes.DWORD),
                ("show", wintypes.WORD), ("reserved2", wintypes.WORD),
                ("reserved3", ctypes.c_void_p), ("stdin", wintypes.HANDLE),
                ("stdout", wintypes.HANDLE), ("stderr", wintypes.HANDLE),
                ("attributes", ctypes.c_void_p)]


class ProcessInfo(ctypes.Structure):
    _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE),
                ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]


kernel32.CreatePseudoConsole.argtypes = [Size, wintypes.HANDLE, wintypes.HANDLE, wintypes.DWORD,
                                         ctypes.POINTER(ctypes.c_void_p)]
kernel32.ResizePseudoConsole.argtypes = [ctypes.c_void_p, Size]
kernel32.ClosePseudoConsole.argtypes = [ctypes.c_void_p]
kernel32.ClosePseudoConsole.restype = None
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
kernel32.UpdateProcThreadAttribute.argtypes = [
    ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t,
    ctypes.c_void_p, ctypes.c_void_p]
kernel32.CreateProcessW.argtypes = [
    wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL,
    wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p]
for _name in ("ReadFile", "WriteFile"):
    getattr(kernel32, _name).argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                         ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]


def _check(worked):
    if not worked:
        raise ctypes.WinError(ctypes.get_last_error())


def _pipe():
    reader, writer = wintypes.HANDLE(), wintypes.HANDLE()
    _check(kernel32.CreatePipe(ctypes.byref(reader), ctypes.byref(writer), None, 0))
    return reader, writer


class Console:

    def __init__(self, command, cwd, cols, rows, env):
        """Start command (one string). Raises OSError if it can't."""
        self.closing = False
        self.handle = ctypes.c_void_p()
        self.lock = threading.Lock()      # resizing while closing would crash
        # Limited, so a program that prints endlessly waits for the window
        self.output = queue.Queue(maxsize=12)
        self.input = queue.Queue()
        self.decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")

        their_input, self.writer = _pipe()
        self.reader, their_output = _pipe()
        result = kernel32.CreatePseudoConsole(Size(cols, rows), their_input, their_output, 0,
                                              ctypes.byref(self.handle))
        kernel32.CloseHandle(their_input)
        kernel32.CloseHandle(their_output)
        if result != 0:
            raise ctypes.WinError(result)
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._write, daemon=True).start()
        try:
            self.process = self._start(command, cwd, env)
        except OSError:
            self.process = None
            self.close()
            raise

    def _start(self, command, cwd, env):
        size = ctypes.c_size_t()
        kernel32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))
        attributes = ctypes.create_string_buffer(size.value)
        _check(kernel32.InitializeProcThreadAttributeList(attributes, 1, 0, ctypes.byref(size)))
        _check(kernel32.UpdateProcThreadAttribute(attributes, 0, PSEUDOCONSOLE, self.handle,
                                                  ctypes.sizeof(self.handle), None, None))
        startup = StartupInfo()
        startup.cb = ctypes.sizeof(startup)
        startup.flags = USE_HANDLES       # with none given: don't use ours, use the console
        startup.attributes = ctypes.addressof(attributes)
        info = ProcessInfo()
        block = ctypes.create_unicode_buffer(
            "\0".join(f"{name}={value}" for name, value in sorted(env.items())) + "\0")
        _check(kernel32.CreateProcessW(
            None, ctypes.create_unicode_buffer(command), None, None, False,
            EXTENDED_STARTUP | UNICODE_ENVIRONMENT, block, str(cwd),
            ctypes.byref(startup), ctypes.byref(info)))
        kernel32.CloseHandle(info.thread)
        kernel32.DeleteProcThreadAttributeList(attributes)
        return info.process

    # Used by the window -------------------------------------------------

    def read(self):
        """What arrived since the last time, at most one piece; "" if nothing."""
        try:
            return self.decoder.decode(self.output.get_nowait())
        except queue.Empty:
            return ""

    def write(self, text):
        self.input.put(text.encode("utf-8", errors="replace"))

    def resize(self, cols, rows):
        with self.lock:
            if not self.closing:
                kernel32.ResizePseudoConsole(self.handle, Size(cols, rows))

    def exit_code(self):
        """None while the program is running."""
        code = wintypes.DWORD()
        kernel32.GetExitCodeProcess(self.process, ctypes.byref(code))
        return None if code.value == STILL_ACTIVE else code.value

    def close(self):
        """End the program and everything in this console."""
        with self.lock:
            if self.closing:
                return
            self.closing = True
        self.input.put(None)
        # Waits for the last output to be read, so not in the window's thread.
        # Not a daemon thread: it must finish even if project8 is closing.
        threading.Thread(target=self._close).start()

    # In the background ----------------------------------------------------

    def _close(self):
        kernel32.ClosePseudoConsole(self.handle)
        if self.process:
            kernel32.CloseHandle(self.process)

    def _read(self):
        buffer = ctypes.create_string_buffer(16384)
        count = wintypes.DWORD()
        while kernel32.ReadFile(self.reader, buffer, len(buffer), ctypes.byref(count), None):
            data = buffer.raw[:count.value]
            while not self.closing:       # once closing, throw the rest away
                try:
                    self.output.put(data, timeout=0.1)
                    break
                except queue.Full:
                    pass
        kernel32.CloseHandle(self.reader)

    def _write(self):
        count = wintypes.DWORD()
        while (data := self.input.get()) is not None:
            if not kernel32.WriteFile(self.writer, data, len(data), ctypes.byref(count), None):
                break
        kernel32.CloseHandle(self.writer)


def environment(**extra):
    return dict(os.environ) | extra
`````

### terminal_tabs.py

`````python
"""The terminals, one tab each. Every terminal has its own folder, its own
output and files below it, and its own history; switching changes all of them,
and the file list goes to that terminal's folder.

There are two kinds: project8's own terminal (TerminalPane), and real ones
(RealTerminal: Linux, PowerShell, Command Prompt)."""

import tkinter as tk
from tkinter import messagebox

import admin
import theme
import wsl_bridge
from cli_interface import TerminalPane
from real_terminal import SHELLS, RealTerminal
from theme import px


class TerminalTabs:

    def __init__(self, root, app, first=None):
        """first: the kind of the first tab, as for open."""
        self.root = root
        self.app = app
        self.items = []
        self.active = None
        self.opened = 0               # for the number on the next tab
        self.full_height = False      # the output covers the terminal too
        app.terminals = self
        root.protocol("WM_DELETE_WINDOW", self.close_window)

        # Terminal on top, its output underneath. The divider is shared, so it
        # stays where it is when you switch.
        self.halves = app.split(app.terminal_frame, "vertical", theme.LINE,
                                share=theme.TOP_SHARE)
        self.top = tk.Frame(self.halves, bg=theme.TERM)
        self.bottom = tk.Frame(self.halves, bg=theme.TERM)
        self.halves.add(self.top, minsize=px(120))
        self.halves.add(self.bottom, minsize=px(90))

        bar = tk.Frame(self.top, bg=theme.BAR, padx=px(8), pady=px(4))
        bar.pack(fill="x")
        self.plus = theme.IconButton(bar, "new", "New terminal in this folder: project8, "
                                     "Linux, PowerShell ...", self.new_menu)
        self.plus.pack(side="left")
        self.bar = tk.Frame(bar, bg=theme.BAR)
        self.bar.pack(side="left", padx=(px(4), 0))

        self.open(first)

    def new_menu(self):
        menu = tk.Menu(self.root, tearoff=0)
        self.fill_menu(menu)
        menu.tk_popup(self.plus.winfo_rootx(), self.plus.winfo_rooty() + self.plus.winfo_height())

    def fill_menu(self, menu):
        for shell, name in SHELLS.items():
            if shell != "linux" or wsl_bridge.wsl_available():
                menu.add_command(label=name, command=lambda shell=shell: self.open(shell))
        menu.add_separator()
        menu.add_command(label="project8 terminal", command=self.open)

    def open(self, shell=None, show=True):
        """A new tab: project8's own terminal, or a real one (see SHELLS)."""
        self.opened += 1
        if shell is None:
            pane = TerminalPane(self.root, self.app, self.top, self.bottom)
        else:
            pane = RealTerminal(self.root, self.app, self.top, shell)
        pane.number = self.opened
        pane.button = theme.TabButton(self.bar, "", on_click=lambda: self.select(pane),
                                      on_close=lambda: self.close(pane), look="Bar")
        pane.button.pack(side="left", padx=(0, px(4)))
        self.items.append(pane)
        self.select(pane if show else self.active)
        return pane

    def for_commands(self):
        """The terminal that runs what the toolbar does (mkdir, mv, rm ...).
        While a real one is shown, that is a project8 terminal behind it,
        brought to the same folder."""
        if not self.active.real:
            return self.active
        pane = next((item for item in self.items if not item.real), None)
        if pane is None:
            pane = self.open(show=False)
        if pane.folder != self.app.current_path and pane.is_free():
            pane.go_to(self.app.current_path)
        return pane

    def select(self, pane):
        if self.active is not None and self.active is not pane:
            self.active.folder = self.app.current_path      # where to come back to
            self.active.console.pack_forget()
            if not self.active.real:
                self.active.viewer.pack_forget()
        changed = self.active is not pane
        self.active = self.app.terminal = pane
        if changed:
            pane.console.pack(fill="both", expand=True)
            if not pane.real:
                pane.viewer.pack(fill="both", expand=True)
            # A real terminal shows everything in one place: it gets all the room
            self.halves.paneconfigure(self.bottom, hide=pane.real)
            self.halves.paneconfigure(self.top, hide=self.full_height and not pane.real)
            folder = pane.folder
            while not folder.is_dir() and folder != folder.parent:
                folder = folder.parent                      # deleted meanwhile
            self.app.going_back = True                      # not a step for Back
            self.app.load_directory(folder)
            self.app.going_back = False
        for item in self.items:
            item.button.set_active(item is pane)
            item.button.can_close(len(self.items) > 1)
        pane.update_hint()
        pane.text.focus_set()

    def close(self, pane):
        """Close one terminal and stop what runs in it. The last one closes
        the window."""
        if pane not in self.items:
            return
        if len(self.items) == 1:
            self.close_window()
            return
        if not self.may_discard([pane]):
            return
        position = self.items.index(pane)
        self.items.remove(pane)
        self.end_revert(pane)
        pane.shut_down()
        pane.button.destroy()
        if self.active is pane:
            self.active = None
            self.select(self.items[max(0, position - 1)])
        else:
            self.select(self.active)

    def end_revert(self, pane):
        if self.app.reverting is not None and self.app.reverting.terminal is pane:
            self.app.reverting.close()

    def restart_as_admin(self):
        """Open project8 again in this folder with administrator rights. This
        window only closes once the user has agreed in Windows' own question."""
        running = len(self.all_running())
        if running and not messagebox.askyesno(
                "Restart as administrator",
                f"This stops what is still running ({running}). Continue?", parent=self.root):
            return
        if not self.may_discard(self.items):
            return
        if admin.start_as_admin(self.app.current_path):
            self.end()
        else:
            self.app.status_var.set("Still running without administrator rights.")

    def close_window(self):
        if self.may_discard(self.items):
            self.end()

    def end(self):
        for pane in self.items:
            self.end_revert(pane)
            pane.shut_down()                 # don't leave anything running unseen
        self.app.changes.keeper.close()
        self.root.destroy()

    def may_discard(self, panes):
        unsaved = [tab.path.name for pane in panes for tab in pane.tabs if pane.has_unsaved(tab)]
        return not unsaved or messagebox.askyesno(
            "Unsaved changes",
            "These files have unsaved changes:\n  " + "\n  ".join(unsaved)
            + "\n\nClose anyway?", parent=self.root)

    # What runs, in all of them -----------------------------------------

    def all_running(self):
        return [run for pane in self.items for run in pane.all_running()]

    def stop(self, run):
        for pane in self.items:
            if run in pane.all_running():
                pane.stop(run)

    def refresh(self):
        """Tab names (number, folder, a dot while something runs) and the
        Running button."""
        for pane in self.items:
            folder = pane.cwd.name or str(pane.cwd)
            folder = folder if len(folder) <= 18 else folder[:17] + "…"
            kind = f"{SHELLS[pane.shell]}: " if pane.real else "project8: "
            pane.button.set_text(f"{pane.number}  {kind}{folder}" + ("  ●" if pane.all_running() else ""))
        self.app.show_process(self.all_running())

    def set_full_height(self, full):
        self.full_height = full
        self.halves.paneconfigure(self.top, hide=full and not self.active.real)
        for pane in self.items:
            if pane.real:
                continue
            pane.expand_button.set_icon(*(("shrink", "Show the terminal again") if full
                                          else ("expand", "Full height")))
`````

### linux_start.sh

`````bash
# Start of every Linux terminal in project8: the same bash as in WSL, plus
#   - a prompt that tells project8 the current folder, so the file list follows
#   - a word to project8 before each command, so  revert  can take it back
#   - rm for files on Windows drives goes to the Recycle Bin
#   - @ stands for the files selected in the file list
#   - changes, revert, trash, restore, web and app, which project8 itself runs
#   - a quick Tab for commands
. /etc/profile
for file in ~/.bash_profile ~/.bash_login ~/.profile; do
    if [ -f "$file" ]; then . "$file"; break; fi
done
unset file
PS1='\[\e]9;9;$(wslpath -w "$PWD" 2>/dev/null)\e\\\]'"$PS1"

# Ask project8 something and wait until it is done. The question is a file in a
# folder only we two know (P8_DIR); the code on the screen just says "look".
# $1 = seconds to wait (0: as long as it takes), the rest = the question
_p8_ask() {
    local wait=$1 id="$BASHPID-$RANDOM$RANDOM" tries=0
    shift
    printf '%s\0' "$@" 2>/dev/null > "$P8_DIR/$id.new" || return 1
    command mv "$P8_DIR/$id.new" "$P8_DIR/$id.ask" || return 1
    printf '\e]777;p8;%s\e\\' "$id" > /dev/tty
    until [ -e "$P8_DIR/$id.done" ]; do
        tries=$((tries + 1))
        if [ "$wait" = 0 ]; then
            sleep 0.1
        elif [ $tries -gt $((wait * 50)) ]; then
            return 1
        else
            sleep 0.02
        fi
    done
    P8_ANSWER=$(< "$P8_DIR/$id.done")
}

_p8_before() {
    local line
    case $PWD in /mnt/[a-z]|/mnt/[a-z]/*) ;; *) return ;; esac
    line=$(HISTTIMEFORMAT='' history 1)
    line=${line#"${line%%[![:space:]]*}"}        # "  12  ls -l" -> "ls -l"
    line=${line#* }
    line=${line#"${line%%[![:space:]]*}"}
    # These can't change a file, unless something is added to them
    case $line in
        *[\>\|\&\;\`\$]*) ;;
        ls|ls\ *|ll|cd|cd\ *|pwd|clear|history|exit|cat\ *|less\ *|head\ *|tail\ *|grep\ *|\
        changes|revert*|trash*|restore*|web\ *|app\ *) return ;;
    esac
    _p8_ask 5 before "$PWD" "$line"
}

rm() {
    local arg path recursive='' force='' options=1 result=0
    local -a names=() bin=() flags=()
    for arg in "$@"; do
        if [ -n "$options" ] && [[ $arg == -?* ]]; then
            case $arg in
                --) options='' ;;
                --recursive) recursive=1 ;;
                --force) force=1 ;;
                --*|*[!-rRfv]*) command rm "$@"; return ;;     # -i, --help ...
                *)  [[ $arg == *[rR]* ]] && recursive=1
                    [[ $arg == *f* ]] && force=1 ;;
            esac
        else
            names+=("$arg")
        fi
    done
    [ -n "$recursive" ] && flags+=(-r)
    [ -n "$force" ] && flags+=(-f)
    if [ ${#names[@]} -eq 0 ]; then command rm "$@"; return; fi
    for arg in "${names[@]}"; do
        path=$(realpath -s -- "$arg" 2>/dev/null)
        if [[ $path == /mnt/[a-z]/?* ]] && [[ ! $arg =~ (^|/)\.\.?/*$ ]] &&
           { [ -L "$arg" ] || [ -f "$arg" ] || { [ -d "$arg" ] && [ -n "$recursive" ]; }; }; then
            bin+=("$path")
        else                                     # inside Linux, or an error rm should explain
            command rm "${flags[@]}" -- "$arg" || result=1
        fi
    done
    if [ ${#bin[@]} -gt 0 ]; then
        if ! _p8_ask 120 rm "${bin[@]}"; then
            echo "rm: project8 did not answer. Nothing was deleted for good." >&2
            result=1
        elif [ -n "$P8_ANSWER" ]; then
            printf '%s\n' "$P8_ANSWER" >&2
            result=1
        fi
    fi
    return $result
}

# project8 sends Ctrl+X @ before the Enter if there is an @ on the screen. This
# puts the selected files in its place, so you (and history) see the real command.
_p8_at() {
    if [[ $READLINE_LINE != *@* ]]; then return; fi
    if _p8_ask 5 at "$PWD" "$READLINE_LINE" && [ -n "$P8_ANSWER" ]; then
        READLINE_LINE=$P8_ANSWER
        READLINE_POINT=${#READLINE_LINE}
    fi
}

changes() { _p8_ask 5 run changes; }

# Waits until files are chosen in the Revert tab, then asks. Ctrl+C ends it at
# any point: project8 notices that the prompt is back.
revert() {
    local answer
    _p8_ask 5 revert "$PWD" "$@" || return
    if [ -n "$P8_ANSWER" ]; then
        printf '%s\n' "$P8_ANSWER" >&2
        return 1
    fi
    echo "Waiting: select files in the Revert tab. Ctrl+C cancels."
    _p8_ask 0 chosen || return
    read -r -p "$P8_ANSWER " answer
    _p8_ask 600 answer "$answer" && printf '%s\n' "$P8_ANSWER"
}
for name in trash restore web app; do
    # Unless Linux has one by that name. Programs of Windows (/mnt/...) don't
    # count: Git brings a restore of its own.
    case $(type -t "$name"):$(type -P "$name") in
        :|file:/mnt/*) eval "$name() { _p8_ask 5 run $name \"\$@\"; }" ;;
    esac
done
unset name

if [ -n "$P8_DIR" ]; then
    export -n P8_DIR                             # programs don't need it
    PS0='$(_p8_before)'"$PS0"
    bind -x '"\C-x@": _p8_at'
else
    unset -f rm changes revert trash restore web app
fi

# Tab on a command. bash would look through all Windows folders each time, which
# can take many seconds, so the Linux commands come first and those of Windows
# (notepad.exe) only if there is none.
_p8_commands() {
    local word=$2 linux
    case $word in */*|\~*|\$*) return ;; esac      # a path: bash does that itself
    linux=$(printf %s "$PATH" | tr : '\n' | grep -v '^/mnt/' | paste -sd:)
    mapfile -t COMPREPLY < <(PATH=$linux; compgen -c -- "$word" | command -p grep -v '^_p8_')
    if [ ${#COMPREPLY[@]} -eq 0 ] && [ ${#word} -ge 3 ]; then
        mapfile -t COMPREPLY < <(compgen -c -- "$word")
    fi
}
complete -o default -I -F _p8_commands
complete -E -F _p8_commands
`````

### wsl_bridge.py

`````python
"""Run Linux commands in WSL (your kali-linux) from the project8 terminal.

A command that isn't built in goes to cmd.exe as before, unless Windows
doesn't know it. Then, if WSL is installed, it runs in Linux instead:

    file xxx.pdf           ->  Kali's file, in this same folder (/mnt/c/...)
    md5sum @               ->  @ becomes 'sub dir/a.txt' (Linux-style paths)
    linux echo hi | tr a-z A-Z
                           ->  linux <command> always runs in Linux, so the
                               whole line (pipes too) goes to bash, even if
                               it starts with a word Windows knows (echo)

apt / sudo need your password, and this terminal can't take typed input
while a command runs, so they open in their own Kali window instead:

    apt install exiftool   ->  new window running  sudo apt install exiftool

The first Linux command after a while takes a few seconds (WSL starting up).
"""

import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

# Commands cmd.exe has built in (they are not .exe files, so shutil.which
# can't find them)
CMD_INTERNAL = {
    "assoc", "break", "call", "cd", "chdir", "cls", "color", "copy", "date",
    "del", "dir", "echo", "endlocal", "erase", "exit", "for", "ftype", "goto",
    "if", "md", "mkdir", "mklink", "move", "path", "pause", "popd", "prompt",
    "pushd", "rd", "rem", "ren", "rename", "rmdir", "set", "setlocal", "shift",
    "start", "time", "title", "type", "ver", "verify", "vol",
}

# apt subcommands that change the system, so need sudo (and a password)
APT_NEEDS_ROOT = {"install", "remove", "purge", "update", "upgrade",
                  "full-upgrade", "dist-upgrade", "autoremove", "reinstall"}


@lru_cache(maxsize=1)
def wsl_available():
    """True if WSL is installed with at least one Linux distro. Checked once."""
    if not shutil.which("wsl"):
        return False
    try:
        result = subprocess.run(["wsl", "-l", "-q"], capture_output=True, timeout=10, check=False,
                                creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return False
    names = result.stdout.decode("utf-16-le", errors="ignore").replace("\x00", "").split()
    return result.returncode == 0 and bool(names)


def windows_path(name):
    """/mnt/c/Users/x -> C:\\Users\\x, or None for a place inside Linux."""
    parts = name.split("/")
    if len(parts) < 3 or parts[:2] != ["", "mnt"] or len(parts[2]) != 1:
        return None
    return Path(f"{parts[2].upper()}:\\", *parts[3:])


def linux_path(name):
    """A Windows name as Linux sees it:
        sub\\a.txt                               -> sub/a.txt
        C:\\Users\\x                              -> /mnt/c/Users/x  (WSL's C: drive)
        \\\\wsl.localhost\\kali-linux\\home\\x  -> /home/x         (a file inside Linux)
    \\\\wsl$\\... is the older name for \\\\wsl.localhost\\... and works the same.
    """
    name = name.replace("\\", "/")
    if len(name) >= 2 and name[1] == ":" and name[0].isalpha():
        return f"/mnt/{name[0].lower()}{name[2:]}"

    # //wsl.localhost/<distro>/rest  ->  /rest
    parts = name.split("/")
    if (name.startswith("//") and len(parts) > 3
            and parts[2].lower() in ("wsl.localhost", "wsl$")):
        return "/" + "/".join(parts[4:])     # parts: '', '', host, distro, rest...
    return name


def first_word(line):
    word = line.strip().split(maxsplit=1)[0] if line.strip() else ""
    return word.strip('"')


def is_windows_command(word, cwd):
    """Would cmd.exe know what to run for this word?"""
    if not word:
        return True
    lower = word.lower()
    if lower in CMD_INTERNAL or shutil.which(word):
        return True
    # a script or program typed by its path:  hello.py  .\run.bat  C:\x\y.exe
    return (Path(cwd) / word).exists()


def where_to_run(line, cwd):
    """'windows' (cmd.exe), 'linux' (WSL, output shown here) or
    'linux-window' (WSL in its own window, for apt / sudo)."""
    words = line.split()
    word = first_word(line).lower()
    if not wsl_available():
        return "windows"
    if word == "linux":               # linux <anything>: always Linux
        return "linux"
    if word == "sudo" or (word in ("apt", "apt-get") and len(words) > 1
                          and words[1] in APT_NEEDS_ROOT):
        return "linux-window"
    if is_windows_command(first_word(line), cwd):
        return "windows"
    return "linux"


def window_command(line):
    """The bash script for an apt / sudo command in its own window: adds
    sudo if missing, then waits for Enter so you can read the result."""
    if first_word(line).lower() != "sudo":
        line = "sudo " + line
    script = (f"echo '$ {line}'; {line}; status=$?; echo; "
              "read -rp \"Finished (exit code $status). Press Enter to close. \" _")
    return line, ["wsl", "-e", "bash", "-c", script]


def open_window(line, cwd):
    """Start an apt / sudo command in a new console window. Returns the
    command as it will run (with sudo added if it was missing)."""
    shown, args = window_command(line)
    subprocess.Popen(args, cwd=cwd, creationflags=subprocess.CREATE_NEW_CONSOLE)  # pylint: disable=consider-using-with
    return shown


def start_bash(cwd):
    """Start bash in WSL, reading its commands from stdin, so their quotes and
    pipes need no escaping. setsid puts everything it starts in one group,
    which kill_linux can end together."""
    return subprocess.Popen(
        ["wsl", "-e", "setsid", "-w", "bash", "-s"],
        cwd=cwd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def without_linux(line):
    if first_word(line).lower() == "linux":
        line = line.strip()[len("linux"):].strip()
    return line


def bash_script(line):
    """A typed command as bytes for bash, without the word linux."""
    line = without_linux(line)
    # bytes with a plain \n: text mode on Windows would send \r\n, and bash
    # would see the \r as part of the last word
    return line.encode("utf-8") + b"\n"


def wait_for_port(pid):
    """Wait until bash (pid), or a program it started, opens a port others can
    connect to. Returns the port, or None once the command has ended."""
    script = f"""
        while kill -0 {pid} 2>/dev/null; do
            open=$(ss -ltnpH 2>/dev/null)
            for p in $(ps -o pid= -s {pid}); do
                port=$(grep "pid=$p," <<< "$open" | awk '{{print $4}}' | grep -oE '[0-9]+$' | head -1)
                [ -n "$port" ] && echo "$port" && exit
            done
            sleep 0.5
        done"""
    answer = subprocess.run(["wsl", "-e", "bash", "-c", script], capture_output=True,
                            check=False, creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
    return int(answer) if answer.isdigit() else None


def kill_linux(pid):
    """End bash and everything it started: first politely, like Ctrl+C (INT),
    then by force for anything that ignored it."""
    script = f"kill -INT -- -{pid}; sleep 0.5; kill -KILL -- -{pid}"
    subprocess.run(["wsl", "-e", "bash", "-c", script], capture_output=True,
                   check=False, creationflags=subprocess.CREATE_NO_WINDOW)
`````

### running.py

`````python
"""One command that is running outside the terminal (cmd.exe, or Linux via WSL).

A background thread reads what the command prints, so the window keeps
working. The terminal picks the output up with read(), and stop() is Ctrl+C.
"""

import codecs
import os
import queue
import subprocess
import threading
import time

import ports
import wsl_bridge

HIDDEN = subprocess.CREATE_NO_WINDOW


class Running:

    def __init__(self, line, cwd, linux=False, program=None):
        """program = a list to start directly, without cmd.exe (zip); line is
        then only what to call it. It must print UTF-8."""
        self.line = line
        self.program = program
        self.part = None                  # unfinished file to delete after Ctrl+C
        self.cwd = cwd
        self.before = None                # the folder before it started (changes.py)
        self.notes = []                   # changes the terminal itself made for it
        self.linux = linux
        self.proc = None
        self.linux_pid = None             # bash's process number inside Linux
        self.code = None                  # exit code, once finished
        self.started = time.monotonic()
        self.sent_time = None             # when the command itself began (Linux may start first)
        self.port = None                  # set once it turns out to be a server
        self.stop_time = None             # when Ctrl+C was pressed
        self.finished = threading.Event()
        self.ended = False                # set by the terminal once it has shown the end
        # Limited, so a command that prints endlessly waits for the window
        # instead of filling up the memory
        self.output = queue.Queue(maxsize=50)
        threading.Thread(target=self._work, daemon=True).start()

    # Used by the terminal ---------------------------------------------

    def seconds(self):
        return int(time.monotonic() - self.started)

    def takes_long(self, seconds):
        return self.sent_time is not None and time.monotonic() - self.sent_time > seconds

    def read(self, limit=32_000):
        """What was printed since the last read, at most about limit letters."""
        parts = []
        size = 0
        while size < limit:
            try:
                parts.append(self.output.get_nowait())
            except queue.Empty:
                break
            size += len(parts[-1])
        return "".join(parts)

    def stop(self):
        """Ctrl+C: end the command and everything it started."""
        if self.stop_time is None:
            self.stop_time = time.monotonic()
            threading.Thread(target=self._kill).start()   # takes a moment

    # In the background ------------------------------------------------

    def _work(self):
        try:
            if self.linux:
                self._start_linux()
                encoding = "utf-8"                        # Linux prints UTF-8
            else:
                self._start_windows()
                # cmd prints in the console code page, wsl.exe in UTF-8
                first = wsl_bridge.first_word(self.line).lower()
                encoding = "utf-8" if self.program or first in ("wsl", "wsl.exe") else "oem"
            self.sent_time = time.monotonic()
            if self.stop_time is not None:                # stopped while starting
                self._kill()
            threading.Thread(target=self._watch_port, daemon=True).start()
            self._read_output(encoding)
            self.code = self.proc.wait()
        except OSError as err:
            self._print(f"{err}\n")
        self.finished.set()

    def _start_windows(self):
        # Python holds its output back when it isn't printing to a real
        # console; this makes print() show up straight away
        env = os.environ | {"PYTHONUNBUFFERED": "1"}
        self.proc = subprocess.Popen(  # pylint: disable=consider-using-with
            self.program or self.line, shell=self.program is None, cwd=self.cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=HIDDEN)

    def _start_linux(self):
        self.proc = wsl_bridge.start_bash(self.cwd)
        # bash says its process number first; stop() needs it, because
        # ending wsl.exe doesn't end the programs inside Linux
        self.proc.stdin.write(b"echo $$\n")
        self.proc.stdin.flush()
        answer = self.proc.stdout.readline().strip()
        if answer.isdigit():
            self.linux_pid = int(answer)
            if self.stop_time is None:
                self.proc.stdin.write(wsl_bridge.bash_script(self.line))
        else:
            self._print(answer.decode("utf-8", errors="replace").replace("\0", "") + "\n")
        self.proc.stdin.close()

    def _watch_port(self):
        """Notice when the command starts serving (http.server, flask, ...)."""
        while not self.finished.wait(0.5) and self.port is None:
            if not self.linux:
                self.port = ports.port_of(self.proc.pid)
            elif self.linux_pid is not None:
                self.port = wsl_bridge.wait_for_port(self.linux_pid)
                return

    def _read_output(self, encoding):
        """Read whatever is there, without waiting for the end of a line."""
        decoder = codecs.getincrementaldecoder(encoding)(errors="replace")
        held = ""                         # a \r whose \n may still be coming
        while chunk := self.proc.stdout.read1(8192):
            text = held + decoder.decode(chunk)
            held = "\r" if text.endswith("\r") else ""
            self._print(text.removesuffix("\r").replace("\r\n", "\n"))
        self._print(held + decoder.decode(b"", final=True))

    def _print(self, text):
        while text and self.stop_time is None:            # after Ctrl+C: drop it
            try:
                self.output.put(text, timeout=0.1)
                return
            except queue.Full:
                pass                      # the window is still catching up

    def _kill(self):
        if self.linux_pid is not None:
            wsl_bridge.kill_linux(self.linux_pid)
        if self.proc is not None and not (self.linux and self.linux_pid is None):
            # /T = also the programs it started: cmd.exe -> python -> ...
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)],
                           capture_output=True, check=False, creationflags=HIDDEN)
            if self.part is not None:
                self.proc.wait(5)
                self._delete_part()

    def _delete_part(self):
        for _ in range(50):               # a virus scanner may still be reading it
            try:
                self.part.unlink(missing_ok=True)
                return
            except PermissionError:
                time.sleep(0.2)
`````

### ports.py

`````python
"""Finds out whether a running command is a server: has it, or a program it
started, opened a port that others can connect to? (Windows' own tables)"""

import ctypes
import struct
from ctypes import wintypes

LISTENERS_WITH_PID = 3
# Address family -> (size of a row, where the port is, where the pid is)
TABLES = {2: (24, 8, 20), 23: (56, 20, 52)}          # IPv4, IPv6


class ProcessEntry(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("heap", ctypes.c_size_t), ("module", wintypes.DWORD),
                ("threads", wintypes.DWORD), ("parent", wintypes.DWORD),
                ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                ("name", ctypes.c_wchar * 260)]


def family(pid):
    """pid and every process started by it, directly or not."""
    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = wintypes.HANDLE(kernel.CreateToolhelp32Snapshot(2, 0))    # 2 = processes
    entry = ProcessEntry(size=ctypes.sizeof(ProcessEntry))
    children = {}
    more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        children.setdefault(entry.parent, []).append(entry.pid)
        more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    kernel.CloseHandle(snapshot)

    found = {pid}
    waiting = [pid]
    while waiting:
        for child in children.get(waiting.pop(), []):
            if child not in found:
                found.add(child)
                waiting.append(child)
    return found


def open_ports():
    """(port, pid) of everything on this computer that accepts connections."""
    get_table = ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
    for address_family, (row_size, port_at, pid_at) in TABLES.items():
        size = wintypes.DWORD(0)
        get_table(None, ctypes.byref(size), False, address_family, LISTENERS_WITH_PID, 0)
        size.value += 20 * row_size                  # in case more appear meanwhile
        table = ctypes.create_string_buffer(size.value)
        if get_table(table, ctypes.byref(size), False, address_family, LISTENERS_WITH_PID, 0):
            continue
        for row in range(struct.unpack_from("<I", table)[0]):
            start = 4 + row * row_size
            yield (struct.unpack_from(">H", table, start + port_at)[0],
                   struct.unpack_from("<I", table, start + pid_at)[0])


def port_of(pid):
    """The lowest port opened by this process or its children, or None."""
    pids = family(pid)
    return min((port for port, owner in open_ports() if owner in pids), default=None)
`````

### completion.py

`````python
"""What Tab can fill in in a project8 terminal: commands, and the words that
come after some of them. File names are done in cli_interface.py.

The commands of Windows and Linux are looked up once, in the background, so
that Tab never has to wait for them. (bash tabs have their own completion; see
the end of linux_start.sh.)
"""

import os
import subprocess
import threading
from pathlib import Path

import wsl_bridge
from unix_commands import CORE_COMMANDS, UNIX_COMMANDS
from web_tab import SITES

OURS = CORE_COMMANDS | UNIX_COMMANDS | {"linux"}
BEFORE_A_COMMAND = {"linux", "sudo", "which"}        # a command comes after these too
NEXT_WORD = {
    "app": ["chrome", "claude", "notepad", "vscode"],
    "web": sorted(SITES),
    "git": ["add", "branch", "checkout", "clone", "commit", "diff", "fetch", "init", "log",
            "merge", "pull", "push", "rebase", "remote", "reset", "restore", "revert",
            "show", "stash", "status", "switch", "tag"],
}
ONLY_FOLDERS = {"cd", "chdir", "rmdir"}

# Without the Windows programs, which Linux can also see: that takes a minute
LIST_LINUX = "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin compgen -c"


class Programs:
    """Names of the programs installed in Windows and in Linux."""

    def __init__(self):
        self.windows = set()
        self.linux = set()
        self.thread = None

    def load(self):
        """Start looking them up. Only the first call does something."""
        if self.thread is None:
            self.thread = threading.Thread(target=self._look, daemon=True)
            self.thread.start()

    def _look(self):
        endings = tuple(os.environ.get("PATHEXT", ".EXE;.BAT;.CMD").lower().split(";"))
        found = set(wsl_bridge.CMD_INTERNAL)
        for folder in os.environ["PATH"].split(os.pathsep):
            try:
                names = os.listdir(folder) if folder else []
            except OSError:
                continue
            found.update(Path(name).stem for name in names if name.lower().endswith(endings))
        self.windows = found
        if wsl_bridge.wsl_available():
            try:
                answer = subprocess.run(
                    ["wsl", "-e", "bash", "-c", LIST_LINUX], capture_output=True, timeout=60,
                    check=False, creationflags=subprocess.CREATE_NO_WINDOW).stdout
            except (OSError, subprocess.TimeoutExpired):
                return
            self.linux = {name for name in answer.decode("utf-8", "replace").split()
                          if name[0].isalnum()}


PROGRAMS = Programs()


def words_for(before, typed, cwd):
    """Commands (or words like the status in  git status ) that start with
    typed. before is the line up to it. Empty: it must be a file name."""
    before = before.strip().lower()
    if not typed or "\\" in typed or "/" in typed:
        return NEXT_WORD.get(before, []) if not typed else []
    if before in NEXT_WORD:
        names = NEXT_WORD[before]
    elif not before or before in BEFORE_A_COMMAND or before.endswith(("|", "&&")):
        if before in ("linux", "sudo") or before.startswith("linux "):
            names = PROGRAMS.linux
        else:
            names = OURS | PROGRAMS.windows | PROGRAMS.linux | scripts(cwd)
    else:
        return []
    typed = typed.lower()
    # Our own first. Windows doesn't mind capitals: Fc and fc are one command
    found = {}
    for name in sorted(names, key=lambda name: (name not in OURS, name.lower(), name.isupper())):
        if name.lower().startswith(typed):
            found.setdefault(name.lower(), name)
    return list(found.values())


def scripts(folder):
    """Files in this folder that can be run by typing their name."""
    try:
        return {name for name in os.listdir(folder)
                if name.lower().endswith((".exe", ".bat", ".cmd", ".py")) and " " not in name}
    except OSError:
        return set()
`````

## Undo and Recycle Bin

### changes.py

`````python
"""Which files each command added, removed or moved, so that it can be undone.

project8's own commands (rm, mv, mkdir ...) say what they did. For every other
command the folder is compared before and after, so it doesn't matter what the
command was. What is inside a file is not kept: a changed file is listed, but
not put back (that is what Git is for).

A file a command deletes is gone before we can look. So each file gets a second
name (a "hard link") in our own folder first. That takes no extra space, and
the content stays until its last name is deleted.
"""

import os
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path

import recycle_bin

KEEP_IN = Path(os.environ["LOCALAPPDATA"]) / "project8" / "undo"
LIMIT = 2000                      # files in a folder; with more, only its top level is compared
LIMIT_AFTER = 50_000              # a command may add many
LINK_SECONDS = 1.5                # at most this long before a command starts
NOT_INSIDE = {".git", "node_modules", "__pycache__", ".venv", "venv"}   # huge, not looked into
READ_ONLY, IN_THE_CLOUD = 0x1, 0x1000 | 0x400000      # files that don't get a second name


class Seen:
    """A file or folder at one moment."""

    def __init__(self, entry):
        info = entry.stat(follow_symlinks=False)
        is_link = entry.is_symlink() or entry.is_junction()
        self.is_dir = entry.is_dir(follow_symlinks=False) or entry.is_junction()
        self.closed = is_link or (self.is_dir and entry.name in NOT_INSIDE)
        self.look = None if self.is_dir else (info.st_size, info.st_mtime_ns)
        self.linkable = not (self.is_dir or is_link
                             or info.st_file_attributes & (READ_ONLY | IN_THE_CLOUD))


def scan(folder, deep, limit):
    """{path: Seen} for what is in folder, or None if that is too much."""
    found, todo = {}, [str(folder)]
    while todo:
        try:
            with os.scandir(todo.pop()) as entries:
                for entry in entries:
                    try:
                        seen = found[entry.path] = Seen(entry)
                    except OSError:
                        continue                 # gone this moment
                    if deep and seen.is_dir and not seen.closed:
                        todo.append(entry.path)
                    if len(found) > limit:
                        return None
        except OSError:
            continue                             # no right to look in there
    return found


class Keeper:
    """The second names. They are deleted when project8 closes."""

    def __init__(self):
        self.folder = None
        self.lock = None
        self.links = {}               # path -> (look, second name)
        self.number = 0

    def open(self):
        KEEP_IN.mkdir(parents=True, exist_ok=True)
        for old in KEEP_IN.iterdir():            # left behind by a crash
            try:
                (old / "open").unlink(missing_ok=True)     # fails while its project8 is open
                shutil.rmtree(old)
            except OSError:
                continue
        self.folder = Path(tempfile.mkdtemp(dir=KEEP_IN))
        # pylint: disable-next=consider-using-with
        self.lock = open(self.folder / "open", "w", encoding="utf-8")

    def keep(self, seen_files, in_use):
        """Second names for these files: {path: second name}. Those nobody
        needs any more (in_use: still needed) are deleted."""
        if self.folder is None:
            self.open()
        until = time.monotonic() + LINK_SECONDS
        links = {}
        for path, seen in seen_files.items():
            if not seen.linkable:
                continue
            look, link = self.links.get(path, (None, None))
            if look != seen.look and time.monotonic() < until:
                self.number += 1
                link = str(self.folder / str(self.number))
                try:
                    os.link(path, link)
                except OSError:                  # another drive, or not allowed
                    continue
                look = seen.look
            if look == seen.look:
                links[path] = (look, link)
        wanted = {link for _, link in links.values()} | in_use
        unused = [link for _, link in self.links.values() if link not in wanted]
        self.links = links
        if unused:
            threading.Thread(target=self.forget, args=(unused,), daemon=True).start()
        return {path: link for path, (_, link) in links.items()}

    @staticmethod
    def forget(links):
        for link in links:
            try:
                os.unlink(link)
            except OSError:
                pass

    def close(self):
        if self.folder is not None:
            self.lock.close()
            shutil.rmtree(self.folder, ignore_errors=True)
            self.folder = None


class Change:
    """One thing that happened to one file or folder."""

    def __init__(self, kind, path, to=None, kept=None, undoes=None):
        self.kind = kind              # "added", "removed", "moved" or "changed"
        self.path = Path(path)
        self.to = to                  # moved: the new place
        self.kept = kept              # removed: [(path, is_dir, second name or None)],
        #                               or None when it is in the Recycle Bin
        self.undoes = undoes          # the Change this one took back
        self.when = time.time()
        self.reverted = False

    def places(self):
        return [self.path] + ([self.to] if self.to else [])

    def lost(self):
        """Files in it that can't be brought back."""
        return [path for path, is_dir, link in self.kept or () if not is_dir and link is None]

    def possible(self):
        if self.kind == "changed":
            return False
        return not self.kept or len(self.lost()) < len(self.kept)

    def what(self, shown):
        return f"moved to {shown(self.to)}" if self.kind == "moved" else self.kind

    def will(self):
        """What reverting does with it."""
        if self.reverted:
            return "reverted"
        if self.kind == "added":
            return "move it to the Recycle Bin"
        if self.kind == "moved":
            return "move it back"
        if self.kind == "changed":
            return "nothing: old content isn't kept"
        if not self.possible():
            return "can't: it wasn't kept"
        lost = len(self.lost())
        return "bring it back" + (f", except {lost} in it" if lost else "")


class Step:
    """One command and what it did."""

    def __init__(self, number, line, folder, changes, note=""):
        self.number = number
        self.line = line
        self.folder = Path(folder)
        self.changes = changes
        self.note = note

    def shown(self, path):
        return str(path.relative_to(self.folder)) if path.is_relative_to(self.folder) else str(path)

    def reverted(self):
        possible = [change for change in self.changes if change.possible()]
        return bool(possible) and all(change.reverted for change in possible)


class Before:
    """A folder just before a command starts."""

    def __init__(self, line, folder, deep, files, links, step_count):
        self.line = line
        self.folder = folder
        self.deep = deep
        self.files = files
        self.links = links
        self.step_count = step_count


def _inside(one, other):
    """Is one the same place as other, or in it?"""
    return Path(str(one).lower()).is_relative_to(str(other).lower())


class Changes:
    """The steps of all project8 terminals, until the window closes."""

    def __init__(self):
        self.steps = []
        self.keeper = Keeper()
        self.open = []                # Before, for commands still running
        self.missed = set()           # folders where commands could not be recorded

    # Recording --------------------------------------------------------

    def begin(self, line, folder):
        """Call just before a command starts. None: it can't be recorded."""
        folder = Path(folder)
        files, deep = None, True
        if not str(folder).startswith("\\\\"):   # Linux and network folders are too slow
            files = scan(folder, True, LIMIT)
            if files is None:
                files, deep = scan(folder, False, LIMIT), False
        if files is None:
            self.missed.add(folder)
            return None
        try:
            links = self.keeper.keep(files, self._in_use())
        except OSError:                          # no room for our folder: go without
            links = {}
        before = Before(line, folder, deep, files, links, len(self.steps))
        self.open.append(before)
        return before

    def _in_use(self):
        links = {link for before in self.open for link in before.links.values()}
        for step in self.steps:
            for change in step.changes:
                links.update(link for _, _, link in change.kept or () if link)
        return links

    def end(self, before, told=()):
        """Call when the command has ended. told: changes it reported itself."""
        self.open.remove(before)
        after = scan(before.folder, before.deep, LIMIT_AFTER)
        if after is None:
            self.missed.add(before.folder)
            found = []
        else:
            # Not what other commands did meanwhile: they have their own step
            others = [place for step in self.steps[before.step_count:]
                      for change in step.changes for place in change.places()]
            found = [change for change in self._compare(before, after)
                     if not any(_inside(change.path, place) for place in others)
                     and not any(change.kind == known.kind and _inside(change.path, known.path)
                                 for known in told)]
        note = "" if before.deep else "big folder: top level only"
        return self.add(before.line, before.folder, [*told, *found], note)

    @staticmethod
    def _compare(before, after):
        removed = [path for path in before.files if path not in after]
        added = [path for path in after if path not in before.files
                 and os.path.basename(path) != "__pycache__"]
        gone, new = set(removed), set(added)
        inside = {}                   # removed folder at the top -> everything in it
        for path in sorted(removed, key=len):
            top = path
            while os.path.dirname(top) in gone:
                top = os.path.dirname(top)
            seen = before.files[path]
            # A folder we didn't look into can't be brought back
            is_dir = seen.is_dir and not seen.closed and before.deep
            inside.setdefault(top, []).append((Path(path), is_dir, before.links.get(path)))
        found = [Change("removed", top, kept=kept) for top, kept in inside.items()]
        found += [Change("added", path) for path in sorted(added)
                  if os.path.dirname(path) not in new]
        found += [Change("changed", path) for path, seen in before.files.items()
                  if path in after and seen.look != after[path].look]
        return found

    def add(self, line, folder, changes, note=""):
        if not changes:
            return None
        for change in changes:
            # Reverting a revert puts the first one in effect again, and so on
            undone, reverted = change.undoes, True
            while undone is not None:
                undone.reverted = reverted
                undone, reverted = undone.undoes, not reverted
        step = Step(len(self.steps) + 1, line, folder, changes, note)
        self.steps.append(step)
        return step

    # Reverting --------------------------------------------------------

    def numbers(self, text):
        """'5', '5-7' or '5,7' -> [5], [5, 6, 7], [5, 7]"""
        chosen = set()
        for part in text.split(","):
            match = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
            if not match:
                raise ValueError(f"'{text}' is not a step, like 5 or 5-7")
            first, last = sorted((int(match[1]), int(match[2] or match[1])))
            if first < 1 or last > len(self.steps):
                raise ValueError(f"there is no step {first if first < 1 else last}"
                                 " (type changes to see them)")
            chosen.update(range(first, last + 1))
        return sorted(chosen)

    def can_revert(self, numbers):
        """What can be taken back in these steps, newest first: [(step, change)]."""
        steps = [self.steps[number - 1] for number in numbers]
        in_steps = {id(change) for step in steps for change in step.changes}
        return [(step, change) for step in reversed(steps) for change in reversed(step.changes)
                if change.possible() and not change.reverted
                # 5-8, where 8 took back 5: nothing is left to do for either
                and not (change.undoes is not None and id(change.undoes) in in_steps)]

    def with_later(self, pairs):
        """These changes and every later one, still in effect, that used the
        same files: after  touch a  and  mv a b , a can't go before b is a
        again. And what used b after that, and so on. Newest first."""
        taken = {id(change) for _, change in pairs}
        found, todo = list(pairs), list(pairs)
        while todo:
            step, change = todo.pop()
            for later in self.steps[step.number:]:
                for other in later.changes:
                    if id(other) not in taken and self._same_file(change, other):
                        taken.add(id(other))
                        found.append((later, other))
                        todo.append((later, other))
        return [(step, change) for step in reversed(self.steps)
                for change in reversed(step.changes) if id(change) in taken]

    @staticmethod
    def _same_file(change, later):
        """Did a later command, still in effect, use the same file?"""
        if later.reverted or later.undoes is not None or later.kind == "changed":
            return False
        return any(_inside(a, b) or _inside(b, a)
                   for a in change.places() for b in later.places())

    @staticmethod
    def take_back(change, to_bin, free_name, bin_items):
        """Undo one change. Returns the opposite Change; OSError says why not."""
        path = change.path
        if change.kind == "added":
            if not os.path.lexists(path):
                raise OSError("it is already gone")
            to_bin([path], free_name)
            if os.path.lexists(path):
                raise OSError("could not move it to the Recycle Bin (is it open somewhere?)")
            return Change("removed", path, undoes=change)
        if os.path.lexists(path):
            raise OSError("there is something with that name already")
        if change.kind == "moved":
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(change.to), str(path))
            return Change("moved", change.to, to=path, undoes=change)
        if change.kept is None:
            item = recycle_bin.find(bin_items, path, change.when)
            if item is None:
                raise OSError("it is no longer in the Recycle Bin")
            item.restore(free_name)
            bin_items.remove(item)
        else:
            for place, is_dir, link in change.kept:    # a folder comes before what is in it
                if is_dir:
                    place.mkdir(parents=True, exist_ok=True)
                elif link is not None:
                    place.parent.mkdir(parents=True, exist_ok=True)
                    os.link(link, place)
        return Change("added", path, undoes=change)
`````

### revert.py

`````python
"""The commands  changes  and  revert , and their tabs under the file list.

    changes      only shows what each command did
    revert 5     1. the terminal waits (Ctrl+C cancels)
                 2. the Revert tab lists what can be taken back; you select
                    some of it and click the button. Later steps that used the
                    same files are in the list too, and go back with them
                 3. the same terminal asks y/N, and only y does it

What happened is recorded in changes.py."""

import tkinter as tk
from tkinter import ttk

import recycle_bin
import shell_icons
import theme
from theme import px

WAITING = "Waiting: select files in the Revert tab. Ctrl+C cancels.\n"


def steps_text(numbers):
    """[3] -> 'Step 3', [3, 6] -> 'Steps 3, 6'"""
    return f"Step{'s' if len(numbers) > 1 else ''} {', '.join(map(str, numbers))}"


class Revert:
    """One revert command, from the waiting to the answer. Made by start()."""

    def __init__(self, app, terminal, line, folder):
        self.app = app
        self.terminal = terminal      # asks with ask_revert(text); revert_closed() ends it
        self.line = line
        self.folder = folder          # where the terminal is
        self.offered = []             # what the tab lists: [(step, change)]
        self.added = []               # numbers of the steps in it that were not typed
        self.chosen = []

    def choose(self, pairs):
        """The button. Returns why it can't be done, or "" when the terminal asks."""
        wanted = {step.number for step, _ in pairs}
        pairs = self.app.changes.with_later(pairs)
        for step, change in pairs:
            if not change.possible():
                return (f"Can't: step {step.number} removed {step.shown(change.path)} later,"
                        " and it wasn't kept.")
            if (step, change) not in self.offered:
                return (f"Step {step.number} just used {step.shown(change.path)} too."
                        " Press Ctrl+C and type the command again.")
            if any(self.folder.is_relative_to(place) for place in change.places()):
                return f"The terminal is inside {step.shown(change.path)}. Cancel and go out of it first."
        self.chosen = pairs
        lines = [f"  {step.number}  {step.shown(change.path)}: {change.will()}\n"
                 for step, change in pairs[:10]]
        if len(pairs) > 10:
            lines.append(f"  ... and {len(pairs) - 10} more\n")
        extra = sorted({step.number for step, _ in pairs} - wanted)
        if extra:
            lines.append(f"({steps_text(extra)} used the same files later,"
                         " so that goes back too)\n")
        self.terminal.ask_revert(
            "".join(lines) + f"Revert {self.app.count_text(len(pairs))}? [y/N] ")
        return ""

    def answer(self, yes):
        """Do it, or not. Returns what to print."""
        self.close()
        if not yes:
            return "Cancelled.\n"
        said, notes = "", []
        in_bin = recycle_bin.contents() if any(
            change.kind == "removed" and change.kept is None for _, change in self.chosen) else []
        panes = [pane for pane in self.app.terminals.items if not pane.real]
        for step, change in self.chosen:
            try:
                notes.append(self.app.changes.take_back(
                    change, self.to_bin, self.app.free_name, in_bin))
            except OSError as err:
                said += f"revert: {step.shown(change.path)}: {err.strerror or err}\n"
                continue
            for pane in panes:                       # files open in cat and vi tabs
                if change.kind == "moved":
                    pane.retarget_tabs(change.to, change.path)
                elif change.kind == "added":
                    pane.close_tabs_in([change.path])
        self.app.changes.add(self.line, self.folder, notes)
        self.app.refresh_bin()
        self.app.refresh_changes()
        return f"{said}Reverted {len(notes)} of {len(self.chosen)}.\n"

    @staticmethod
    def to_bin(paths, free_name):
        return recycle_bin.delete(paths, free_name, recycle_bin.recycle)

    def close(self):
        """Ended, for whatever reason: the tab goes away."""
        if self.app.reverting is self:
            self.app.reverting = None
            tab = self.app.tab_of(RevertView)
            if tab is not None:
                self.app.close_result_tab(tab)

    def tab_closed(self):
        """The user closed the tab: the terminal needn't wait any longer."""
        if self.app.reverting is self:
            self.app.reverting = None
            self.terminal.revert_closed()


def start(app, terminal, words, folder):
    """Show the Revert tab. ValueError says why it can't. No words: every step."""
    if app.reverting is not None:
        raise ValueError("another terminal is busy with a revert. Finish that one first")
    if len(words) > 1:
        raise ValueError("type only the step, like  revert 5  or  revert 5-10 ."
                         " You choose the files in the Revert tab")
    changes = app.changes
    numbers = changes.numbers(words[0]) if words else range(1, len(changes.steps) + 1)
    job = Revert(app, terminal, " ".join(["revert", *words]), folder)
    job.offered = changes.can_revert(numbers)
    if not job.offered:
        raise ValueError("nothing to take back there (type changes to see why)")
    job.offered = changes.with_later(job.offered)
    job.added = sorted({step.number for step, _ in job.offered} - set(numbers))
    app.reverting = job
    view = RevertView(app.result_body, app, job)
    app.select_result_tab(app.add_result_tab("Revert", view, view.tree))


class RevertCommands:
    """Mixed into TerminalPane (cli_interface.py). RealTerminal has its own."""

    def cmd_changes(self):
        self.app.open_changes()
        if not self.app.changes.steps:
            self.write("No command has added, removed or moved a file yet.\n")

    def cmd_revert(self, rest):
        try:
            start(self.app, self, self.split_names(rest), self.cwd)
        except ValueError as err:
            self.write(f"revert: {err}\n", "error")
            return
        self.write(WAITING, both=True)
        self.reverting = self.app.reverting          # finish_command comes later

    def ask_revert(self, text):
        job = self.reverting

        def on_answer(yes):
            self.reverting = None
            self.write(job.answer(yes))
        self.write(text, both=True)
        self.pending_answer = on_answer
        self.finish_command()

    def revert_closed(self):
        """The tab was closed, or Ctrl+C was pressed. The window may be closing too."""
        def stop():
            if self.closed or self.reverting is None:
                return
            if self.pending_answer is not None:
                self.replace_input("^C")             # not "y", so the answer is no
                self.on_enter(None)
                return
            self.reverting = None
            self.write("Cancelled.\n")
            self.finish_command()
        self.root.after_idle(stop)


class StepsView(tk.Frame):
    """A list of steps, with what each did to files inside it."""

    COLUMNS = (("#0", "Step / file", 230), ("what", "What happened", 130),
               ("will", "Revert will", 200))

    def __init__(self, parent, app):
        super().__init__(parent, bg=theme.LIST)
        self.app = app
        self.rows = {}                # row -> (step, change or None for the step itself)
        self.bar = tk.Frame(self, bg=theme.LIST, padx=px(8), pady=px(4))
        self.bar.pack(fill="x")
        self.note = tk.Label(self.bar, bg=theme.LIST, fg=theme.MUTED, font=theme.UI_SMALL,
                             anchor="w", justify="left")

        self.tree = ttk.Treeview(self, columns=("what", "will"), style="Bin.Treeview")
        for col, text, width in self.COLUMNS:
            self.tree.heading(col, text=text, anchor="w")
            self.tree.column(col, width=px(width), minwidth=px(60), anchor="w")
        self.tree.tag_configure("done", foreground=theme.FAINT)
        scroll = theme.scrollbar(self, self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)

    def add_step(self, step, changes, is_open):
        count = len(changes)
        done = step.reverted()
        row = self.tree.insert(
            "", "end", iid=str(step.number), text=f"{step.number}  {step.line}", open=is_open,
            values=(f"{count} change" + ("" if count == 1 else "s"),
                    "reverted" if done else step.note), tags=("done",) if done else ())
        self.rows[row] = (step, None)
        for change in changes:
            child = self.tree.insert(
                row, "end", text=step.shown(change.path),
                image=shell_icons.look_up(change.path, self.is_folder(change))[0],
                values=(change.what(step.shown), change.will()),
                tags=() if change.possible() and not change.reverted else ("done",))
            self.rows[child] = (step, change)

    @staticmethod
    def is_folder(change):
        if change.kept:
            return change.kept[0][1]
        if change.path.exists() or change.to:
            return any(place.is_dir() for place in change.places())
        return not change.path.suffix            # gone: a guess, only for the icon


class ChangesView(StepsView):
    """The Changes tab. Only for reading: nothing in it can be selected."""

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.tree.configure(selectmode="none")
        self.note.pack(side="left")

    def show(self):
        """Fill the list again, newest step first."""
        was_known = set(self.tree.get_children())
        was_open = {row for row in was_known if self.tree.item(row, "open")}
        self.tree.delete(*was_known)
        self.rows.clear()
        shell_icons.new_folder_shown()
        steps = self.app.changes.steps
        for step in reversed(steps):
            row = str(step.number)
            self.add_step(step, step.changes,
                          row in was_open or (step is steps[-1] and row not in was_known))
        missed = ", ".join(sorted(str(folder) for folder in self.app.changes.missed))
        self.note.configure(text=f"Not recorded: commands in {missed}" if missed
                            else "To take back a step, type its number:  revert 5")


class RevertView(StepsView):
    """The Revert tab: select what to take back, then click the button."""

    HINT = "Select what to take back. Nothing happens before you answer y."

    def __init__(self, parent, app, job):
        super().__init__(parent, app)
        self.job = job
        self.button = theme.IconButton(self.bar, "back", "Then answer y in the terminal",
                                       self.go, "Revert selected", look="List")
        self.button.pack(side="left")
        self.all = theme.IconButton(self.bar, "select_all", "Select everything (Ctrl+A)",
                                    self.select_all, "Select all", look="List")
        self.all.pack(side="left", padx=(px(4), 0))
        self.note.pack(side="left", padx=px(8), fill="x", expand=True)
        self.note.bind("<Configure>", lambda e: self.note.configure(wraplength=e.width))
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.tree.bind("<Control-a>", self.select_all)
        self.tree.bind("<Control-A>", self.select_all)
        app.bind_drag(self.tree)
        self.hint = self.HINT
        if job.added:
            self.hint = (f"{steps_text(job.added)} used the same files later,"
                         f" so also listed. {self.HINT}")
        shell_icons.new_folder_shown()
        steps = {}
        for step, change in job.offered:
            steps.setdefault(step.number, (step, []))[1].append(change)
        for step, changes in steps.values():
            self.add_step(step, changes[::-1], True)      # as in the Changes tab
        self.on_select()

    def chosen(self):
        """The selected files; a selected step means everything in it."""
        rows = set(self.tree.selection())
        return [self.rows[child] for row in self.tree.get_children()
                for child in self.tree.get_children(row) if row in rows or child in rows]

    def on_select(self, _event=None):
        if self.job.chosen:
            return                    # the terminal is asking now
        chosen = self.chosen()
        count = len(chosen)
        more = len(self.app.changes.with_later(chosen)) - count
        self.button.set_enabled(bool(count))
        self.note.configure(fg=theme.MUTED, text=f"{self.app.count_text(count)} selected" + (
            f", and {more} later on the same files" if more else "") if count else self.hint)
        if count:
            self.app.drop_selection()

    def select_all(self, _event=None):
        if str(self.tree.cget("selectmode")) != "none":
            self.tree.selection_set([row for row, (_, change) in self.rows.items() if change])
        return "break"

    def go(self):
        pairs = self.chosen()
        if not pairs:
            return
        problem = self.job.choose(pairs)
        if problem:
            self.note.configure(text=problem, fg="#FF99A4")
            return
        # Show what goes back with it as selected too
        self.tree.selection_set([row for row, pair in self.rows.items()
                                 if pair in self.job.chosen])
        # The terminal asks now. What it asks about must not change meanwhile.
        self.button.set_enabled(False)
        self.all.set_enabled(False)
        self.tree.configure(selectmode="none")
        for event in ("<ButtonPress-1>", "<B1-Motion>"):
            self.tree.unbind(event)
        self.note.configure(text="Answer y or n in the terminal", fg=theme.TEXT)

    def destroy(self):
        super().destroy()
        self.job.tab_closed()
`````

### recycle_bin.py

`````python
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
    """Remove a day's folder once only our list is left in it."""
    if any(name != LIST for name in os.listdir(folder)):
        return False
    (folder / LIST).unlink(missing_ok=True)
    folder.rmdir()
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
`````

## Clipboard and dragging

### file_clipboard.py

`````python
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
`````

### file_drag.py

`````python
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
`````

### move_drag.py

`````python
"""Drag a file or folder onto another folder inside project8: it is moved
there, with mv in the terminal.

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

    def __init__(self, app, path, on_leave):
        """on_leave() is called when the mouse reaches another program."""
        self.app = app
        self.root = app.root
        self.path = path
        self.on_leave = on_leave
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
        if row:
            return Path(row)
        return getattr(widget, "folder", None)       # a part of the address bar

    def can_go_in(self, folder):
        return (folder not in (self.path.parent, LINUX)
                and not folder.is_relative_to(self.path) and folder.is_dir())

    def mark(self, widget, row):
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
            name = f"Move {name} to {self.folder.name or self.folder}"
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
`````

### com.py

`````python
"""Talking to Windows' COM objects, used for web pages and for dragging files.

You don't call the functions of a COM object by name, you call "function number
5 of this object". call() does that. ComObject is the other way round: an object
made here, whose functions Windows calls.

Never touch Tk inside such a function: it runs in the middle of Tk's own event
handling and crashes Python. Only note what happened and look at it later.
"""

import ctypes
import uuid

POINTER = ctypes.c_void_p
E_NOINTERFACE = ctypes.c_long(0x80004002).value
IUNKNOWN = uuid.UUID("00000000-0000-0000-c000-000000000046").bytes_le
ADD_REF, RELEASE = 1, 2                          # the same numbers in every object


class ComError(Exception):
    """Windows refused, or something it needs is missing."""


def check_result(result):
    if result < 0:
        raise ComError(f"Windows error {result & 0xFFFFFFFF:#x}")


def call(obj, number, *args):
    """Call function `number` of a COM object. args are ctypes values."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(POINTER))).contents
    function = ctypes.WINFUNCTYPE(ctypes.c_long, POINTER, *(type(a) for a in args))(table[number])
    check_result(function(obj, *args))


def count(obj, number):
    """ADD_REF: keep this object. RELEASE: we no longer need it."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(POINTER))).contents
    ctypes.WINFUNCTYPE(ctypes.c_ulong, POINTER)(table[number])(obj)


def get_pointer(obj, number, *args):
    """Call a function whose last value is where it puts its answer."""
    value = POINTER()
    call(obj, number, *args, ctypes.pointer(value))
    return value


class ComObject:
    """An object whose functions Windows can call. kind is its ID; functions
    is a list of (types of the values it gets, Python function).
    Keep a reference to it while Windows uses it."""

    def __init__(self, kind, functions):
        known = (IUNKNOWN, uuid.UUID(kind).bytes_le)

        def query(this, iid, out):
            found = ctypes.string_at(iid, 16) in known
            ctypes.cast(out, ctypes.POINTER(POINTER))[0] = this if found else None
            return 0 if found else E_NOINTERFACE

        counter = ctypes.WINFUNCTYPE(ctypes.c_ulong, POINTER)
        self.functions = [
            ctypes.WINFUNCTYPE(ctypes.c_long, POINTER, POINTER, POINTER)(query),
            counter(lambda _: 1), counter(lambda _: 1),
            *(ctypes.WINFUNCTYPE(ctypes.c_long, POINTER, *types)(function)
              for types, function in functions)]
        self.table = (POINTER * len(self.functions))(
            *(ctypes.cast(function, POINTER) for function in self.functions))
        self.object = POINTER(ctypes.addressof(self.table))
        self.pointer = POINTER(ctypes.addressof(self.object))
`````

## Programs and web pages in tabs

### app_tab.py

`````python
"""A tab that holds the window of another program: Chrome, VS Code, Notepad ...

One tab is one window, and a program can have several. The window follows the
tab: it moves and resizes with it and goes behind project8 when another tab is
shown. Drag it away by its title bar, or close the tab, and it is on its own
again. project8 never closes it."""

import time
import tkinter as tk

import app_windows
import theme
from app_windows import START_MENU, AppWindow
from theme import px

SHORT_NAMES = {"vscode": "visual studio code", "code": "visual studio code",
               "google": "google chrome", "chrome": "google chrome",
               "edge": "microsoft edge", "explorer": "file explorer"}
OFFERED = ["Google Chrome", "Visual Studio Code", "Notepad", "Claude"]   # in the + menu
CHECK = 60                      # milliseconds between looks at the window
DRAGGED = 30                    # pixels; a window further away was dragged out
SWAP_SECONDS = 1                # for a program to replace its window by another
START_SECONDS = 30              # for a program to show its window


class AppTab(tk.Frame):
    def __init__(self, parent, window, on_title, on_select, on_gone, on_expand, on_tight):
        """on_title(text) when the title changes, on_select() when the window is
        used while another tab is shown, on_gone(text) when it has left the tab,
        on_tight() when the program doesn't get small enough for the tab.
        Raises PermissionError if Windows doesn't let us move the window."""
        window.take()
        super().__init__(parent, bg=theme.LIST)
        self.window = window
        self.on_title, self.on_select, self.on_gone = on_title, on_select, on_gone
        self.on_tight = on_tight
        self.main = int(self.winfo_toplevel().wm_frame(), 16)
        self.name = window.program
        self.target = None           # where the window has to be
        self.arrived = None          # its place once it got there
        self.since = 0               # when target changed
        self.parked = False          # minimised together with project8
        self.active = None           # the window being used at the last look
        self.known = self.recent = app_windows.open_windows()      # for swap()
        self.looked = self.closed = time.monotonic()

        bar = tk.Frame(self, bg=theme.BAR, padx=px(6), pady=px(1))
        bar.pack(fill="x")
        tk.Label(bar, text=f"{self.name}  -  drag it away by its title bar to take it out",
                 bg=theme.BAR, fg=theme.MUTED, font=theme.UI_SMALL).pack(side="left")
        self.expand_button = theme.IconButton(bar, "expand", "Full height", on_expand)
        self.expand_button.pack(side="right")
        self.area = tk.Frame(self, bg=theme.LIST)
        self.area.pack(fill="both", expand=True)
        back = tk.Label(self.area, text=f"Click here to bring {self.name} back", bg=theme.LIST,
                        fg=theme.FAINT, font=theme.UI, cursor="hand2")
        back.place(relx=0.5, rely=0.5, anchor="center")
        back.bind("<Button-1>", lambda e: self.follow(again=True))

        self.area.bind("<Configure>", lambda e: self.follow())
        self.area.bind("<Map>", lambda e: self.follow(again=True))
        self.area.bind("<Destroy>", lambda e: self.let_go())
        self.job = self.after(CHECK, self.check)

    def follow(self, again=False):
        """Put the window over the tab, if it isn't there (again: in any case)."""
        if self.window is None or self.parked or not self.area.winfo_viewable():
            return
        target = (self.area.winfo_rootx(), self.area.winfo_rooty(),
                  self.area.winfo_width(), self.area.winfo_height())
        if min(target[2:]) > 10 and (again or target != self.target):
            self.target, self.arrived, self.since = target, None, time.monotonic()
            self.window.move(*target)

    def check(self):
        self.job = self.after(CHECK, self.check)
        window = self.window
        now = time.monotonic()
        if not window.exists():
            if not self.swap() and now - self.closed > SWAP_SECONDS:
                self.window = None                   # you closed the program
                self.on_gone(f"{self.name} was closed")
            return
        self.closed = now
        if now - self.looked > 2:
            self.looked, self.known, self.recent = now, self.recent, app_windows.open_windows()
        self.on_title(window.title or self.name)
        if self.minimised_together():
            return
        shown = bool(self.area.winfo_viewable())
        self.keep_order(shown)
        if shown:
            self.follow()
            if not window.is_minimised() and not app_windows.mouse_is_down():
                self.check_place()

    def swap(self):
        """Chrome first asks who you are, and then opens another window. The tab
        goes on with that one: the same program, opened in the last seconds."""
        new = next((window for window in app_windows.open_windows()
                    if window not in self.known and window.program == self.name), None)
        if new is not None:
            new.take()
            self.window, self.known = new, app_windows.open_windows()
            self.follow(again=True)
        return new is not None

    def minimised_together(self):
        """Minimise and show it with project8. Returns whether project8 is minimised."""
        minimised = self.winfo_toplevel().state() == "iconic"
        if minimised and not self.parked and not self.window.is_minimised():
            self.parked = True
            self.window.minimise()
        elif self.parked and not minimised:
            self.parked = False
            self.window.restore()
            self.target = None
        return minimised

    def keep_order(self, shown):
        """Right above project8 while its tab is shown, otherwise behind it."""
        active, before = app_windows.active_window(), self.active
        self.active = active
        if active == self.window.handle and active != before:
            if shown:
                AppWindow(self.main).put_below(active)
            elif before is not None:
                self.on_select()                     # chosen with Alt+Tab or the taskbar
        elif active == self.main and self.window.is_above(self.main) != shown:
            if shown:
                self.window.put_above(self.main)
            else:
                self.window.put_below(self.main)

    def check_place(self):
        """Was it dragged away, or only resized?"""
        place, waited = self.window.place(), time.monotonic() - self.since
        away = max(abs(place[0] - self.target[0]), abs(place[1] - self.target[1]))
        maximised = self.window.is_maximised()
        if away <= 2 and not maximised:
            # A program can refuse to get as small as the tab. So its size is only
            # compared with the one it had when it got here.
            if self.arrived and place != self.arrived:
                self.follow(again=True)
            elif not self.arrived and waited > 0.3:
                self.arrived = place
                if place[2] > self.target[2] + 2 or place[3] > self.target[3] + 2:
                    self.on_tight()
        elif self.arrived and (away > DRAGGED or maximised):
            self.window.before = None                # it stays where you put it
            self.on_gone(f"{self.name} is on its own again")
        elif self.arrived or waited > 1:
            self.follow(again=True)

    def let_go(self):
        """The tab is being closed: the window goes back to where it was."""
        self.after_cancel(self.job)
        window, self.window = self.window, None
        if window is not None and window.before is not None and window.exists():
            window.put_back()
            window.put_above(self.main)


class AppTabs:
    """The part of the main window that opens these tabs (for FileExplorerApp)."""

    def app_menu(self, menu):
        """Fill the + menu: a web page, the open windows, and programs to start."""
        menu.delete(0, "end")
        menu.add_command(label="Web page", command=self.open_start_page)
        menu.add_separator()
        for window in self.free_windows()[:12]:
            name, title = window.program, window.title
            label = title if name.lower() in title.lower() else f"{title}  -  {name}"
            menu.add_command(label=label if len(label) <= 60 else label[:59] + "…",
                             command=lambda window=window: self.hold_window(window))
        menu.add_separator()
        for name in OFFERED:
            if name in START_MENU.programs:
                menu.add_command(label=f"Start {name}",
                                 command=lambda name=name: self.start_app(name))

    def free_windows(self):
        """Open windows that aren't in a tab yet."""
        held = [tab["frame"].window for tab in self.result_tabs
                if isinstance(tab["frame"], AppTab)]
        return [window for window in app_windows.open_windows() if window not in held]

    def open_app(self, words):
        """app chrome: an open window of it that has no tab yet, or a new one."""
        words = SHORT_NAMES.get(words.lower(), words)
        for window in self.free_windows():
            if words.lower() in f"{window.program}\n{window.title}".lower():
                self.hold_window(window)
                return
        self.status_var.set(f"Looking for {words} ...")
        self.find_and_start(words)

    def find_and_start(self, words):
        if not START_MENU.is_ready():
            self.root.after(100, self.find_and_start, words)
            return
        name = START_MENU.find(words)
        if name is None:
            self.status_var.set(f"No open window and no program in the Start menu: {words}")
        else:
            self.start_app(name)

    def start_app(self, name):
        """Start a program and put its new window in a tab."""
        before = app_windows.open_windows()
        try:
            START_MENU.start(name)
        except OSError as err:
            self.status_var.set(f"{name} did not start: {err.strerror}")
            return
        self.status_var.set(f"Starting {name} ...")
        self.wait_for_window(name, before, None, time.monotonic() + START_SECONDS)

    def wait_for_window(self, name, before, last, end):
        """A new window counts when it is there twice: not a short welcome picture."""
        def belongs(window):
            program = window.program.lower()
            return (program in name.lower() or name.lower() in program
                    or name.lower() in window.title.lower())

        new = next((window for window in self.free_windows()
                    if window not in before and belongs(window)), None)
        if new is not None and new == last:
            self.hold_window(new)
        elif time.monotonic() < end:
            self.root.after(400, self.wait_for_window, name, before, new, end)
        else:
            self.status_var.set(f"{name} opened no new window. Pick it from the + menu")

    def hold_window(self, window):
        """Put an open window in a new tab."""
        def on_title(text):
            tab["button"].set_text(text if len(text) <= 24 else text[:23] + "…")

        def on_gone(text):
            self.close_result_tab(tab)
            self.status_var.set(text)

        def on_tight():
            if not tab["tall"] and tab is self.active_result:
                self.toggle_web_size()
            else:
                self.status_var.set(f"{frame.name} doesn't get smaller. Drag the dividers")

        try:
            frame = AppTab(self.result_body, window, on_title,
                           lambda: self.select_result_tab(tab), on_gone, self.toggle_web_size,
                           on_tight)
        except PermissionError as err:
            self.status_var.set(str(err))
            return
        tab = self.add_result_tab(frame.name, frame)
        self.select_result_tab(tab)
        self.status_var.set("")
`````

### app_windows.py

`````python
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
ABOVE, OWNER = 3, 4                          # GetWindow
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
        return _description(path) if path else self.title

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


def _description(path):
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
`````

### web_tab.py

`````python
"""A web tab for the results area: back, reload and an address bar, with the
page underneath. The page itself is drawn by web_page.py."""

import tkinter as tk
from tkinter import ttk
from urllib.parse import quote_plus

import theme
from theme import px
from web_page import WebPage

# Short names:  web cyberchef
SITES = {
    "google": "https://www.google.com/",
    "cyberchef": "https://gchq.github.io/CyberChef/",
}
BLANK = "about:blank"
ZOOM = 0.8              # the area is small, so fit more in (Ctrl+scroll changes it)


def to_url(text):
    """What was typed -> an address: a short name, a web address, or a search."""
    text = text.strip()
    if not text:
        return BLANK
    if text.lower() in SITES:
        return SITES[text.lower()]
    if text.lower().startswith(("http://", "https://")):
        return text
    host = text.split("/")[0]
    if " " not in text and host.startswith(("localhost", "127.0.0.1")):
        return "http://" + text
    if " " not in text and "." in host.strip("."):
        return "https://" + text
    return "https://www.google.com/search?q=" + quote_plus(text)


class WebTab(tk.Frame):
    def __init__(self, parent, url, on_title, on_open, on_expand):
        """on_title(text) when the page's title changes, on_open(url) when a
        link wants a new tab, on_expand() for the full height button. Raises ComError if Edge can't start."""
        super().__init__(parent, bg=theme.LIST)
        self.on_title = on_title
        self.on_open = on_open
        self.typing = False          # don't replace the address while it is edited

        bar = tk.Frame(self, bg=theme.BAR, padx=px(6), pady=px(3))
        bar.pack(fill="x")
        theme.IconButton(bar, "back", "Back", lambda: self.page.back()).pack(side="left")
        theme.IconButton(bar, "reload", "Reload", lambda: self.page.reload()).pack(side="left")
        self.expand_button = theme.IconButton(bar, "expand", "Full height", on_expand)
        self.expand_button.pack(side="right")
        field = ttk.Frame(bar, style="Field.TFrame", padding=(px(8), px(3)))
        field.pack(side="left", fill="x", expand=True, padx=px(6))
        self.address = tk.Entry(field, bg=theme.FIELD, fg=theme.TEXT, font=theme.UI_SMALL,
                                insertbackground=theme.ACCENT, relief="flat", bd=0,
                                highlightthickness=0)
        self.address.pack(fill="x")
        self.address.bind("<Return>", self.on_enter)
        self.address.bind("<FocusIn>", lambda e: self.set_typing(True))
        self.address.bind("<FocusOut>", lambda e: self.set_typing(False))

        area = tk.Frame(self, bg=theme.LIST)
        area.pack(fill="both", expand=True)
        self.page = WebPage(area, url, ZOOM)
        self.bind("<Map>", lambda e: self.page.show(True))
        self.bind("<Unmap>", lambda e: self.page.show(False))
        area.bind("<Destroy>", lambda e: self.page.close())
        self.show_address()
        self.check()

    def set_typing(self, typing):
        self.typing = typing

    def on_enter(self, _event):
        self.typing = False
        self.page.go(to_url(self.address.get()))
        self.page.focus()

    def show_address(self):
        url = self.page.address()
        url = "" if url == BLANK else url
        if not self.typing and url != self.address.get():
            self.address.delete(0, "end")
            self.address.insert(0, url)

    def check(self):
        for kind, text in self.page.check():
            if kind == "title" and text != BLANK:
                self.on_title(text)
            elif kind == "open":
                self.on_open(text)
            elif kind == "error":
                tk.Label(self, text=text, bg=theme.LIST, fg=theme.MUTED,
                         font=theme.UI).place(relx=0.5, rely=0.5, anchor="center")
        self.show_address()
        self.after(150, self.check)
`````

### web_page.py

`````python
"""A web page inside a Tk frame, using WebView2 (the Edge engine that is part
of Windows 11). Nothing has to be installed.

WebView2Loader.dll is Microsoft's official way to start it. It comes from their
NuGet package Microsoft.Web.WebView2 (version 1.0.4402.50) and finds the Edge
engine by itself, also after Edge updates.

WebView2 is a COM library (see com.py); the function numbers come from
Microsoft's WebView2.h. WebView2 answers later by calling a Callback.
Callbacks only note what happened in self.events; check() looks at them at a
safe moment.
"""

import ctypes
import os
from ctypes import wintypes
from pathlib import Path

from com import ADD_REF, POINTER, ComError, ComObject, call, check_result, count, get_pointer

DATA_FOLDER = Path(os.environ["LOCALAPPDATA"]) / "project8" / "web"    # cookies, cache
LOADER = Path(__file__).with_name("WebView2Loader.dll")
NOT_INSTALLED = ctypes.c_long(0x80070002).value          # "file not found": no Edge engine

# Function numbers
ENV_CREATE_CONTROLLER = 3
CTRL_SHOW, CTRL_BOUNDS, CTRL_ZOOM, CTRL_FOCUS, CTRL_CLOSE, CTRL_GET_PAGE = 4, 6, 8, 12, 24, 25
PAGE_GET_URL, PAGE_GO, PAGE_RELOAD, PAGE_BACK = 4, 5, 31, 40
PAGE_ON_NEW_WINDOW, PAGE_ON_TITLE, PAGE_GET_TITLE = 44, 46, 48
NEW_WINDOW_GET_URL, NEW_WINDOW_SET_HANDLED, NEW_WINDOW_WAS_CLICKED = 3, 6, 8

# The kinds of callback: WebView2 asks each one for its ID before using it
ON_EDGE_STARTED = "4e8a3389-c9d8-4bd2-b6b5-124fee6cc14d"
ON_VIEW_CREATED = "6c4819f3-c9b7-4260-8127-c9f5bde7f68c"
ON_TITLE_CHANGED = "f5f2b923-953e-4042-9f95-f3a118e1afd4"
ON_NEW_WINDOW = "d4c185fe-c81c-4989-97af-2d3fa7ab5651"


def get_text(obj, number):
    value = get_pointer(obj, number)
    text = ctypes.wstring_at(value) if value else ""
    ctypes.windll.ole32.CoTaskMemFree(value)
    return text


class Callback(ComObject):
    """A COM object with one function, which calls a Python function with the
    two values WebView2 sends. Keep a reference to it while it is in use."""

    def __init__(self, kind, function):
        def invoke(_this, first, second):
            function(first, second)
            return 0

        super().__init__(kind, [((POINTER, POINTER), invoke)])


class WebPage:
    _environment = None                   # shared by all pages (the Edge process)

    def __init__(self, frame, url, zoom=1.0):
        """Show url in frame. It appears once Edge has started (about 1 s)."""
        self.frame = frame
        self.url = url
        self.zoom = zoom
        self.controller = None            # the view: size, visible, zoom
        self.page = None                  # the web page: address, back, title
        self.events = []                  # ("title", text), ("open", url), ("error", text)
        self.closed = False
        self.callbacks = []
        frame.bind("<Configure>", lambda e: self.fit())
        self.window = wintypes.HWND(frame.winfo_id())
        if WebPage._environment:
            self._create_view()
        else:
            self._start_edge()

    def _keep(self, kind, function):
        callback = Callback(kind, function)
        self.callbacks.append(callback)
        return callback.pointer

    # Starting up: Edge -> view -> page --------------------------------

    def _start_edge(self):
        try:
            start = ctypes.WinDLL(str(LOADER)).CreateCoreWebView2EnvironmentWithOptions
        except OSError as err:
            raise ComError(f"Could not load {LOADER.name}: {err.strerror}") from err
        ctypes.windll.ole32.CoInitializeEx(None, 2)
        DATA_FOLDER.mkdir(parents=True, exist_ok=True)
        # (folder of the engine: None = find it, our data, options, when it has started)
        start.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p, POINTER, POINTER)
        start.restype = ctypes.c_long
        result = start(None, str(DATA_FOLDER), None,
                       self._keep(ON_EDGE_STARTED, self._edge_started))
        if result == NOT_INSTALLED:
            raise ComError("Microsoft Edge WebView2 isn't installed")
        check_result(result)

    def _edge_started(self, result, environment):
        if not environment:
            self.events.append(("error", f"Edge did not start ({(result or 0) & 0xFFFFFFFF:#x})"))
            return
        WebPage._environment = POINTER(environment)
        count(environment, ADD_REF)                     # keep it after this callback
        if not self.closed:
            self._create_view()

    def _create_view(self):
        call(WebPage._environment, ENV_CREATE_CONTROLLER, self.window,
             self._keep(ON_VIEW_CREATED, self._view_created))

    def _view_created(self, result, controller):
        if not controller:
            self.events.append(("error", f"No web view ({(result or 0) & 0xFFFFFFFF:#x})"))
            return
        controller = POINTER(controller)
        if self.closed:
            call(controller, CTRL_CLOSE)
            return
        count(controller, ADD_REF)
        self.controller = controller
        self.page = get_pointer(controller, CTRL_GET_PAGE)
        token = ctypes.pointer(ctypes.c_int64())
        call(self.page, PAGE_ON_TITLE, self._keep(ON_TITLE_CHANGED, self._title_changed), token)
        call(self.page, PAGE_ON_NEW_WINDOW, self._keep(ON_NEW_WINDOW, self._new_window), token)
        call(controller, CTRL_ZOOM, ctypes.c_double(self.zoom))
        call(self.page, PAGE_GO, ctypes.c_wchar_p(self.url))
        self.events.append(("ready", ""))

    def _title_changed(self, _page, _args):
        self.events.append(("title", get_text(self.page, PAGE_GET_TITLE)))

    def _new_window(self, _page, args):
        """A link that wants its own window: report it, to open as a tab.
        Windows the page opens by itself (pop-up ads) are dropped."""
        clicked = ctypes.c_int()
        call(POINTER(args), NEW_WINDOW_WAS_CLICKED, ctypes.pointer(clicked))
        url = get_text(POINTER(args), NEW_WINDOW_GET_URL)
        if clicked.value and url.startswith(("http://", "https://")):
            self.events.append(("open", url))
        call(POINTER(args), NEW_WINDOW_SET_HANDLED, ctypes.c_int(1))

    # Used by the tab --------------------------------------------------

    def check(self):
        """What happened since the last check: a list of (kind, text)."""
        events, self.events = self.events, []
        if ("ready", "") in events:
            self.fit()
            self.show(self.frame.winfo_viewable())
        return events

    def fit(self):
        if self.controller:
            call(self.controller, CTRL_BOUNDS, wintypes.RECT(
                0, 0, self.frame.winfo_width(), self.frame.winfo_height()))

    def show(self, visible):
        if self.controller:
            call(self.controller, CTRL_SHOW, ctypes.c_int(bool(visible)))

    def focus(self):
        if self.controller:
            call(self.controller, CTRL_FOCUS, ctypes.c_int(0))

    def address(self):
        return get_text(self.page, PAGE_GET_URL) if self.page else self.url

    def go(self, url):
        self.url = url
        if self.page:
            call(self.page, PAGE_GO, ctypes.c_wchar_p(url))

    def back(self):
        if self.page:
            call(self.page, PAGE_BACK)

    def reload(self):
        if self.page:
            call(self.page, PAGE_RELOAD)

    def close(self):
        self.closed = True
        if self.controller:
            call(self.controller, CTRL_CLOSE)
            self.controller = self.page = None
`````

## Window and look

### gui_chrome.py

`````python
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
import shutil
import tkinter as tk
import uuid
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

import admin
import shell_icons
import theme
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
        new_menu.add_command(label="Terminal", command=lambda: self.terminals.new_menu())
        new_menu.add_command(label="Web page", command=self.open_start_page)
        button(bar, "new", "New folder, file, terminal or web page",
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
            keys.append(("<Control-{}>", "c", lambda e: self.terminal.on_ctrl_c(e)))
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
                self.terminal.fill_in(f"rm -r {self.terminal.names_for(paths)}")
            else:                            # asks y/N, see finish_command
                self.run_in_terminal(f"rm -r {self.quoted(paths)}")
        return "break"

    def details_selected(self):
        paths = self.selected_paths() or [self.current_path]
        if self.terminal.real and self.terminal.can_use(paths):
            self.terminal.run(f"stat {self.terminal.names_for(paths)}")
            return
        if self.terminal.real:               # its output is under a project8 terminal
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

    def sort_items(self, items):
        """Folders first, then files, each in the chosen order."""
        def stat_of(p):
            try:
                return p.stat()
            except OSError:
                return None

        def key(p):
            st = stat_of(p)
            if self.sort_by == "time":
                return -(st.st_mtime if st else 0)          # newest first, like ls -t
            if self.sort_by == "size":
                return -(st.st_size if st and not p.is_dir() else 0)   # biggest first
            if self.sort_by == "extension":
                return (p.suffix.lower(), p.name.lower())
            return p.name.lower()

        dirs = sorted((p for p in items if p.is_dir()), key=key, reverse=self.sort_reverse)
        files = sorted((p for p in items if not p.is_dir()), key=key, reverse=self.sort_reverse)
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

        if shutil.which("wsl"):       # WSL installed: its files live here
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
`````

### address_bar.py

`````python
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
`````

### theme.py

`````python
"""The look of project8: colours, fonts, icons and rounded widgets.

Everything visual is here, so changing a colour in this file changes it
everywhere. Icons come from Windows' own icon font (Segoe Fluent Icons) and
are drawn with Pillow, because Tk can't draw smooth rounded shapes itself.
"""

import ctypes
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from PIL import Image, ImageDraw, ImageFont, ImageTk

# Window: like Windows 11's File Explorer in dark mode
BAR = "#202020"
FIELD = "#2D2D2D"                 # address bar, search box
SIDE = "#191919"
LIST = "#191919"
LINE = "#333333"
HOVER = "#383838"
PILL = "#333333"                  # the tab being shown
SELECT = "#1F4E79"
TEXT = "#F2F2F2"
MUTED = "#A6A6A6"
FAINT = "#7D7D7D"
ACCENT = "#4CC2FF"
RED = "#C42B1C"

# Terminal and output: a little darker, like Windows Terminal
TERM = "#0F0F0F"
TERM_TEXT = "#E4E4E7"
TERM_MUTED = "#9A9AA0"
TERM_SELECT = "#2F5C8F"
TERM_HEADER = "#1B2A38"           # the line with the command, above its output

UI = ("Segoe UI Variable Text", 10)
UI_SMALL = ("Segoe UI Variable Text", 9)
READING = ("Segoe UI Variable Text", 11)
MONO = ("Cascadia Mono", 10)

TOP_SHARE = 0.4                   # file list and terminal; the rest is for reading

ICON_FONTS = (r"C:\Windows\Fonts\SegoeIcons.ttf",    # Windows 11
              r"C:\Windows\Fonts\segmdl2.ttf")       # Windows 10
GLYPHS = {
    "select_all": 0xE8B3, "back": 0xE72B, "forward": 0xE72A, "up": 0xE74A, "search": 0xE721, "pc": 0xE7F4,
    "history": 0xE81C, "previous": 0xE70E, "next": 0xE70D, "read": 0xE8D2,
    "new": 0xE710, "cut": 0xE8C6, "copy": 0xE8C8, "paste": 0xE77F,
    "rename": 0xE8AC, "open": 0xE8A7, "delete": 0xE74D, "sort": 0xE8CB,
    "view": 0xE8FD, "more": 0xE712, "details": 0xE946, "process": 0xE9D9, "reload": 0xE72C,
    "expand": 0xE740, "shrink": 0xE73F, "close": 0xE711,
    "linux": 0xE756,
}

LOOKS = {"Bar": BAR, "List": LIST, "Term": TERM}    # what a button or tab is on

_state = {"scale": 1.0, "images": {}}


# ----------------------------------------------------------------------
# Screen scaling
# ----------------------------------------------------------------------

def sharp_text():
    """Call before tk.Tk(): tells Windows we handle screen scaling (125%...)
    ourselves. Otherwise it stretches the window and the text is blurry."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except OSError:
        pass                          # already set


def px(n):
    """A size in pixels, scaled to the screen: px(10) is 12 or 13 at 125%."""
    return round(n * _state["scale"])


# ----------------------------------------------------------------------
# Images
# ----------------------------------------------------------------------

def _cached(key, draw):
    """Tk forgets images nobody keeps a reference to, so keep them here."""
    images = _state["images"]
    if key not in images:
        images[key] = ImageTk.PhotoImage(draw())
    return images[key]


def _draw_icon(name, colour, size, box, pad_right=0):
    """One icon centred in a box x box square. Drawn 4x too big and shrunk,
    which smooths the edges."""
    big = box * 4
    image = Image.new("RGBA", (big + pad_right * 4, big), (0, 0, 0, 0))
    path = next(p for p in ICON_FONTS if Path(p).exists())
    ImageDraw.Draw(image).text((big / 2, big / 2), chr(GLYPHS[name]), fill=colour, anchor="mm",
                               font=ImageFont.truetype(path, size * 4))
    return image.resize((box + pad_right, box), Image.Resampling.LANCZOS)


def row_icon(name, colour):
    """An icon for a row of a list, with a little space after it."""
    return _cached(("row", name, colour),
                   lambda: _draw_icon(name, colour, px(16), px(18), pad_right=px(5)))


def _button_icon(name, colour):
    return _cached(("button", name, colour), lambda: _draw_icon(name, colour, px(16), px(20)))


def _small_icon(name, colour):
    return _cached(("small", name, colour), lambda: _draw_icon(name, colour, px(8), px(16)))


def _rounded(fill, radius, border=None, size=None, margin=0):
    """A rounded box. ttk fills a bigger area by repeating its middle and keeps
    its corners. Repeating a small one hundreds of times is slow, so it is wide."""
    def draw():
        w, h = size or (px(300), px(30))
        image = Image.new("RGBA", (w * 4, h * 4), (0, 0, 0, 0))
        ImageDraw.Draw(image).rounded_rectangle(
            (margin * 4, margin * 4, (w - margin) * 4 - 1, (h - margin) * 4 - 1),
            radius * 4, fill=fill, outline=border, width=4 * px(1) if border else 0)
        return image.resize((w, h), Image.Resampling.LANCZOS)
    return _cached(("rounded", fill, radius, border, size, margin), draw)


def _solid(colour, size):
    return _cached(("solid", colour, size), lambda: Image.new("RGBA", size, colour))


# ----------------------------------------------------------------------
# Styles
# ----------------------------------------------------------------------

def setup(root):
    """Define the ttk styles. Call once, right after tk.Tk()."""
    _state["scale"] = root.winfo_fpixels("1i") / 96
    _state["images"] = {}
    style = ttk.Style(root)
    style.theme_use("clam")

    # File lists and sidebar: no border, no dotted focus box
    for name, background, selected, selected_text, height in (
            ("Files", LIST, SELECT, "#FFFFFF", 28), ("Side", SIDE, HOVER, TEXT, 28),
            ("Bin", LIST, SELECT, "#FFFFFF", 28)):
        tree = f"{name}.Treeview"
        style.configure(tree, background=background, fieldbackground=background,
                        foreground=TEXT, font=UI, rowheight=px(height), indent=px(10))
        style.map(tree, background=[("selected", selected)],
                  foreground=[("selected", selected_text)])
        style.layout(tree, [("Treeview.treearea", {"sticky": "nswe"})])

    centred = {"side": "left", "sticky": ""}
    icon_and_text = [("Treeitem.image", centred), ("Treeitem.text", centred)]
    style.layout("Files.Treeview.Item", [
        ("Treeitem.padding", {"sticky": "nswe", "children": icon_and_text})])
    for name in ("Side", "Bin"):      # these have folders that open in place
        style.layout(f"{name}.Treeview.Item", [
            ("Treeitem.padding", {"sticky": "nswe", "children":
                                  [("Treeitem.indicator", centred)] + icon_and_text})])
        style.configure(f"{name}.Treeview.Item", padding=(px(2), 0, 0, 0), foreground=MUTED,
                        indicatorsize=px(7), indicatormargins=(px(3), px(2), px(4), px(2)))
    style.configure("Files.Treeview.Item", padding=(px(12), 0, 0, 0))

    for name in ("Files", "Bin"):
        heading = f"{name}.Treeview.Heading"
        style.layout(heading, [
            ("Treeheading.cell", {"sticky": "nswe"}),
            ("Treeheading.padding", {"sticky": "nswe", "children":
                                     [("Treeheading.text", {"sticky": "we"})]})])
        style.configure(heading, background=LIST, foreground=MUTED,
                        font=UI_SMALL, padding=(px(8), px(6)))
        style.map(heading, background=[("active", HOVER)])

    # Thin rounded scrollbars without arrows; hidden when everything fits
    for name, track, thumb, hover in (("Light", LIST, "#5A5A5A", "#8A8A8A"),
                                      ("Side", SIDE, "#5A5A5A", "#8A8A8A"),
                                      ("Dark", TERM, "#4B4B50", "#6A6A70")):
        wide, gap = px(12), px(3)
        for way, sticky in (("Vertical", "ns"), ("Horizontal", "we")):
            size = (wide, px(200)) if way == "Vertical" else (px(200), wide)
            smallest = {"width": wide, "height": wide}
            style.element_create(f"{name}{way}.trough", "image", _solid(track, size), **smallest)
            style.element_create(
                f"{name}{way}.thumb", "image", _rounded(thumb, px(3), size=size, margin=gap),
                ("disabled", _solid(track, size)),
                ("active", _rounded(hover, px(3), size=size, margin=gap)),
                border=px(5), sticky="nswe", **smallest)
            style.layout(f"{name}.{way}.TScrollbar", [
                (f"{name}{way}.trough", {"sticky": sticky, "children": [
                    (f"{name}{way}.thumb", {"expand": "1", "sticky": "nswe"})]})])
            style.configure(f"{name}.{way}.TScrollbar", background=track)

    # Rounded boxes: text fields, tabs, and buttons the mouse is on
    radius = px(6)
    boxes = [("Field", BAR, [_rounded(FIELD, radius, LINE),
                             ("focus", _rounded(FIELD, radius, ACCENT))])]
    for look, back in LOOKS.items():
        boxes.append((f"{look}Tab", back, [_rounded(back, radius),
                                           ("selected", _rounded(PILL, radius))]))
        boxes.append((f"{look}Button", back, [
            _rounded(back, radius), ("alternate", _rounded(RED, radius)),
            ("active", _rounded(HOVER, radius))]))
    for name, back, images in boxes:
        style.element_create(f"{name}.box", "image", *images, border=radius, sticky="nswe",
                             width=2 * radius, height=2 * radius)
        style.layout(f"{name}.TFrame", [(f"{name}.box", {"sticky": "nswe"})])
        style.configure(f"{name}.TFrame", background=back)


def style_window(root):
    """Window icon, and a title bar in the toolbar's colour (Windows 11)."""
    root.iconbitmap(default=Path(__file__).with_name("project8.ico"))
    root.update_idletasks()
    window = ctypes.c_void_p(ctypes.windll.user32.GetParent(root.winfo_id()))
    dark = ctypes.c_int(1)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(window, 20, ctypes.byref(dark), 4)   # white title
    try:                              # dark menus; Windows has no official way to ask
        ctypes.WinDLL("uxtheme")[135](2)
    except (AttributeError, OSError):
        pass
    red, green, blue = (int(BAR[i:i + 2], 16) for i in (1, 3, 5))
    colour = ctypes.c_int(red | green << 8 | blue << 16)
    caption_color = 35                # DWMWA_CAPTION_COLOR; ignored on Windows 10
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        window, caption_color, ctypes.byref(colour), ctypes.sizeof(colour))


# ----------------------------------------------------------------------
# Widgets
# ----------------------------------------------------------------------

def scrollbar(parent, command, look="Light", orient="vertical"):
    return ttk.Scrollbar(parent, orient=orient, command=command,
                         style=f"{look}.{orient.capitalize()}.TScrollbar")


def line(parent, colour=LINE):
    """A 1-pixel horizontal divider."""
    return tk.Frame(parent, bg=colour, height=1)


class IconButton(ttk.Frame):
    """A toolbar button: an icon, often with its name, and a tip on hover.
    look says what it is on: "Bar", "List" or "Term"."""

    def __init__(self, parent, icon, tip, command, label="", look="Bar"):
        super().__init__(parent, style=f"{look}Button.TFrame", padding=(px(4), px(4)))
        self.back = LOOKS[look]
        self.icon = icon
        self.label = label
        self.command = command
        self.red = False
        self.hover = False
        self.enabled = True
        self.tip_text = tip
        self.tip = None
        self.tip_job = None
        self.face = tk.Label(self, text=label, compound="left", font=UI, bd=0, padx=px(2), pady=0)
        self.face.pack()
        for part in (self, self.face):
            part.bind("<Enter>", self.on_enter)
            part.bind("<Leave>", self.on_leave)
            part.bind("<ButtonPress-1>", lambda e: self.hide_tip())
            part.bind("<ButtonRelease-1>", self.on_release)
        self.paint()

    def paint(self):
        lit = self.hover and self.enabled
        self.state(["alternate" if self.red else "!alternate", "active" if lit else "!active"])
        colour = TEXT if self.enabled else "#5E5E5E"
        self.face.configure(image=_button_icon(self.icon, colour), fg=colour,
                            bg=RED if self.red else HOVER if lit else self.back,
                            cursor="hand2" if self.enabled else "arrow")

    def invoke(self):
        if self.enabled:
            self.command()

    def on_release(self, event):
        if self.winfo_containing(event.x_root, event.y_root) in (self, self.face):
            self.invoke()

    def show_label(self, shown):
        """In a narrow window only the icons are shown."""
        self.face.configure(text=self.label if shown else "")

    def set_icon(self, icon, tip):
        self.icon, self.tip_text = icon, tip
        self.paint()

    def set_red(self, red, tip):
        """Red while red is True; tip is the new hover text."""
        self.tip_text = tip
        if red != self.red:
            self.red = red
            self.paint()

    def set_enabled(self, enabled):
        if enabled != self.enabled:
            self.enabled = enabled
            self.paint()

    def on_enter(self, _event):
        self.hover = True
        self.paint()
        self.hide_tip()
        self.tip_job = self.after(500, self.show_tip)

    def on_leave(self, _event):
        self.hover = False
        self.paint()
        self.hide_tip()

    def show_tip(self):
        self.tip_job = None
        self.tip = tk.Toplevel(self)
        self.tip.overrideredirect(True)
        self.tip.attributes("-topmost", True)
        tk.Label(self.tip, text=self.tip_text, bg="#3A3A3A", fg="#FFFFFF", font=UI_SMALL,
                 padx=px(8), pady=px(4)).pack()
        self.tip.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - self.tip.winfo_width()) // 2
        x = min(x, self.winfo_screenwidth() - self.tip.winfo_width() - px(4))
        self.tip.geometry(f"+{max(x, 0)}+{self.winfo_rooty() + self.winfo_height() + px(4)}")

    def hide_tip(self):
        if self.tip_job is not None:
            self.after_cancel(self.tip_job)
            self.tip_job = None
        if self.tip is not None:
            self.tip.destroy()
            self.tip = None


class TabButton(ttk.Frame):
    """A rounded tab. Click the name to show it, the x to close it."""

    def __init__(self, parent, text, on_click, on_close=None, look="List"):
        super().__init__(parent, style=f"{look}Tab.TFrame", padding=(px(4), px(3)))
        self.colours = (LOOKS[look], PILL)
        self.label = tk.Label(self, text=text, font=UI_SMALL, padx=px(6), pady=0, cursor="hand2")
        self.label.pack(side="left")
        self.label.bind("<Button-1>", lambda e: on_click())
        self.close = tk.Label(self, image=_small_icon("close", MUTED), bd=0, cursor="hand2")
        self.close.bind("<Button-1>", lambda e: on_close())
        self.can_close(on_close is not None)
        self.set_active(False)

    def can_close(self, possible):
        if possible:
            self.close.pack(side="left")
        else:
            self.close.pack_forget()

    def set_active(self, active):
        self.state(["selected" if active else "!selected"])
        for part in (self.label, self.close):
            part.configure(bg=self.colours[active])
        self.label.configure(fg=TEXT if active else MUTED)

    def set_text(self, text):
        if text != self.label.cget("text"):
            self.label.configure(text=text)
`````

### shell_icons.py

`````python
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
`````

## Small helpers

### zip_tool.py

`````python
"""zip and unzip for the terminal. It runs as its own program (started by
cmd_zip / cmd_unzip in unix_commands.py), so a big archive doesn't freeze the
window and Ctrl+C can stop it.

    zip_tool.py zip <part> <folder names start from> <archive> <file or folder>...
    zip_tool.py unzip <part> <into> <password or ""> <replace: yes / no> <archive>...
    zip_tool.py list <archive>...

Files are written to <part> and renamed once complete, so stopping never leaves
half a file under a real name. The terminal deletes <part> after Ctrl+C.
"""

import os
import shutil
import sys
import time
import zipfile
import zlib
from pathlib import Path

ENCRYPTED, UTF8_NAME = 0x1, 0x800   # flag bits in a zip entry


def size_text(size):
    for unit in ("bytes", "KB", "MB"):
        if size < 1024:
            return f"{size:.0f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def make(part, base, archive, names):
    part, base, archive = Path(part), Path(base), Path(archive)
    count = failed = 0
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as out:
        for name in names:
            top = Path(name)
            start = base if top.is_relative_to(base) and top != base else top.parent
            for path in [top, *(sorted(top.rglob("*")) if top.is_dir() else ())]:
                if path in (archive, part):
                    continue                   # zipping the folder it is in
                inside = path.relative_to(start)
                try:
                    out.write(path, inside)
                except OSError as err:
                    print(f"zip: {inside}: {err.strerror or err}")
                    failed += 1
                    continue
                if not path.is_dir():
                    count += 1
                    print(f"  adding: {inside}")
    os.replace(part, archive)
    print(f"\n{archive.name}: {count} file(s), {size_text(archive.stat().st_size)}")
    return 1 if failed else 0


def real_name(info):
    """The entry's name. Old Chinese zips hold GBK names without saying so."""
    if not info.flag_bits & UTF8_NAME:
        for encoding in ("utf-8", "gbk"):
            try:
                return info.filename.encode("cp437").decode(encoding)
            except UnicodeError:
                pass
    return info.filename


def safe_path(name):
    """A path that stays inside the folder: an entry called ..\\..\\x or C:\\x
    must not write anywhere else."""
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".", "..")]
    parts = [p.translate({ord(c): "_" for c in ':<>|"?*'}).rstrip(". ") or "_" for p in parts]
    return Path(*parts)


def unpack(part, into, password, replace, archive):
    part, into = Path(part), Path(into)
    count = skipped = 0
    with zipfile.ZipFile(archive) as source:
        entries = source.infolist()
        if not password and any(e.flag_bits & ENCRYPTED for e in entries):
            print(f"{Path(archive).name} needs a password:  unzip -P <password> <file>")
            return 1
        into.mkdir(parents=True, exist_ok=True)
        total = sum(e.file_size for e in entries)
        if total > shutil.disk_usage(into).free:
            print(f"Not enough space: it unpacks to {size_text(total)}")
            return 1
        for entry in entries:
            name = safe_path(real_name(entry))
            target = into / name
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if target.exists() and (target.is_dir() or replace != "yes"):
                print(f"  already there, skipped: {name}")
                skipped += 1
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with source.open(entry, pwd=password.encode() or None) as data, \
                        open(part, "wb") as out:
                    shutil.copyfileobj(data, out)
                os.replace(part, target)
            except NotImplementedError:
                print("This zip uses a newer encryption or compression. Try:  "
                      "linux 7z x -p<password> <file>")
                return 1
            except (RuntimeError, zipfile.BadZipFile, zlib.error) as err:
                wrong = entry.flag_bits & ENCRYPTED
                print(f"unzip: {name}: {'wrong password' if wrong else f'damaged ({err})'}")
                return 1
            finally:
                part.unlink(missing_ok=True)
            try:
                when = time.mktime((*entry.date_time, 0, 0, -1))
                os.utime(target, (when, when))
            except (ValueError, OverflowError, OSError):
                pass                           # a nonsense date in the zip
            count += 1
            print(f"  extracting: {name}")
    print(f"\n{Path(archive).name}: {count} file(s) unpacked into {into}" +
          (f", {skipped} skipped (-o replaces them)" if skipped else ""))
    return 0


def show(archive):
    with zipfile.ZipFile(archive) as source:
        entries = source.infolist()
    for entry in entries:
        year, month, day, hour, minute, _ = entry.date_time
        lock = "  (password)" if entry.flag_bits & ENCRYPTED else ""
        print(f"{size_text(entry.file_size):>11}  {year}-{month:02}-{day:02} "
              f"{hour:02}:{minute:02}  {real_name(entry)}{lock}")
    print(f"\n{Path(archive).name}: {len(entries)} item(s), "
          f"{size_text(sum(e.file_size for e in entries))} unpacked")
    return 0


def main(action, *args):
    sys.stdout.reconfigure(encoding="utf-8")
    if action == "zip":
        part, base, archive, *names = args
        jobs = [lambda: make(part, base, archive, names)]
    elif action == "unzip":
        part, into, password, replace, *archives = args
        jobs = [lambda a=a: unpack(part, into, password, replace, a) for a in archives]
    else:
        jobs = [lambda a=a: show(a) for a in args]

    failed = 0
    for job in jobs:
        try:
            failed |= job()
        except (OSError, zipfile.BadZipFile) as err:
            print(f"{action}: {err}")
            failed = 1
    return failed


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
`````

### one_window.py

`````python
"""Only one project8 window: opening it again brings the open one to the front."""

import ctypes
import time

NAME = "project8-window"
ALREADY_EXISTS = 183
ACCESS_DENIED = 5                 # it exists, and belongs to an administrator window
RESTORE = 9
WAIT = 3                          # seconds for a window that is still opening
CLOSING = 15                      # seconds for the old window to close

user32 = ctypes.WinDLL("user32")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateMutexW.restype = ctypes.c_void_p
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
user32.SetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p]
user32.GetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
user32.GetPropW.restype = ctypes.c_void_p
for function in (user32.ShowWindow, user32.SetForegroundWindow, user32.IsIconic):
    function.argtypes = [ctypes.c_void_p] + [ctypes.c_int] * (function is user32.ShowWindow)
CALLBACK = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)


def mark(root):
    """Put our name on the window, so the next start can find it."""
    user32.SetPropW(user32.GetParent(root.winfo_id()), NAME, 1)


def _find():
    found = []

    @CALLBACK
    def look(window, _extra):
        if user32.GetPropW(window, NAME):
            found.append(window)
        return not found              # stop at the first

    user32.EnumWindows(look, None)
    return found[0] if found else None


def _take_name():
    """True if no other project8 is open. Windows keeps the name until we end,
    so the next start sees it."""
    handle = kernel32.CreateMutexW(None, False, NAME)
    if ctypes.get_last_error() not in (ALREADY_EXISTS, ACCESS_DENIED):
        return True
    if handle:
        kernel32.CloseHandle(handle)
    return False


def wait_until_closed():
    """Take over from the window that started us (Restart as administrator)."""
    until = time.monotonic() + CLOSING
    while not _take_name() and time.monotonic() < until:
        time.sleep(0.1)


def show_open_window():
    """True if project8 was open already; its window is now in front."""
    if _take_name():
        return False
    until = time.monotonic() + WAIT
    while (window := _find()) is None:
        if time.monotonic() > until:
            return False              # the other one is closing: open normally
        time.sleep(0.1)
    if user32.IsIconic(window):
        user32.ShowWindow(window, RESTORE)
    user32.SetForegroundWindow(window)
    return True
`````

### admin.py

`````python
"""Administrator rights, only when you ask for them.

project8 normally starts without them, because everything it opens (terminals,
programs, web pages) gets the same rights as project8 itself.
"""

import ctypes
import subprocess
import sys
from pathlib import Path

PROGRAM = Path(__file__).with_name("GUI-interface.py")
IN_EXE = Path(sys.executable).name.lower() == "project8.exe"     # made by build/build.py
REPLACE = "--replace"             # the new window waits until the old one has closed
STARTED = 32                      # ShellExecute answers more than this when it worked
SHOW = 1

shell32 = ctypes.WinDLL("shell32")
shell32.ShellExecuteW.restype = ctypes.c_ssize_t
shell32.ShellExecuteW.argtypes = [ctypes.c_void_p] + [ctypes.c_wchar_p] * 4 + [ctypes.c_int]


def is_admin():
    return bool(shell32.IsUserAnAdmin())


def start_as_admin(folder):
    """Open a second project8 as administrator. Windows asks the user first;
    False if they said no."""
    program = [] if IN_EXE else [str(PROGRAM)]
    arguments = subprocess.list2cmdline([*program, REPLACE, str(folder)])
    return shell32.ShellExecuteW(None, "runas", sys.executable, arguments,
                                 str(PROGRAM.parent), SHOW) > STARTED


def folder_from_start(arguments):
    """The folder start_as_admin passed on, or None after a normal start."""
    if len(arguments) == 2 and arguments[0] == REPLACE:
        return Path(arguments[1])
    return None
`````

## Making project8.exe

### build/launcher.c

`````c
/* project8.exe: loads the Python that comes with it (files\python) and runs
   files\app\GUI-interface.py in this same process. So Windows shows one program,
   project8.exe, and no Python has to be installed. build.py compiles it. */

#include <windows.h>
#include <stdlib.h>
#include <wchar.h>

#define ROOM 32768                     /* the longest path Windows allows */

static int fail(const wchar_t *what)
{
    wchar_t text[ROOM + 200];
    _snwprintf(text, ROOM + 200,
               L"%ls\n\nKeep project8.exe together with the folder \"files\".", what);
    text[ROOM + 199] = 0;
    MessageBoxW(NULL, text, L"project8", MB_ICONERROR);
    return 1;
}

int WINAPI wWinMain(HINSTANCE self, HINSTANCE before, PWSTR line, int show)
{
    static wchar_t program[ROOM], folder[ROOM], library[ROOM + 64], script[ROOM + 64];
    (void)self; (void)before; (void)line; (void)show;

    DWORD length = GetModuleFileNameW(NULL, program, ROOM);
    if (length == 0 || length >= ROOM)
        return fail(L"The path of project8.exe is too long.");
    wcscpy(folder, program);
    *wcsrchr(folder, L'\\') = 0;
    _snwprintf(library, ROOM + 64, L"%ls\\files\\python\\%ls", folder, PYTHON_DLL);
    _snwprintf(script, ROOM + 64, L"%ls\\files\\app\\GUI-interface.py", folder);

    if (GetFileAttributesW(script) == INVALID_FILE_ATTRIBUTES)
        return fail(L"files\\app\\GUI-interface.py is missing.");
    /* With its full path, so that no other Python on this computer is used */
    HMODULE python = LoadLibraryExW(library, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    if (python == NULL)
        return fail(L"The Python in \"files\" could not be loaded.");
    int (*run)(int, wchar_t **) = (int (*)(int, wchar_t **))(void *)GetProcAddress(python, "Py_Main");
    if (run == NULL)
        return fail(L"The Python in \"files\" is damaged.");

    /* project8.exe a b   ->   python GUI-interface.py a b */
    wchar_t **words = calloc(__argc + 2, sizeof *words);
    if (words == NULL)
        return fail(L"Out of memory.");
    words[0] = program;
    words[1] = script;
    for (int i = 1; i < __argc; i++)
        words[i + 1] = __wargv[i];
    return run(__argc + 1, words);
}
`````

### build/build.py

`````python
"""Makes project8.exe. Run this in the folder "source":

    python build/build.py

It makes the folder project8-app beside "source", and dist/project8-app.zip with
the same inside, to give to others:

    project8.exe    the launcher (launcher.c)
    README.md       the guide
    files           what the exe needs: the project8 code, and the parts of this
                    computer's Python that it uses, with Tk and Pillow, so
                    nobody has to install them

It also renews project8-source.md, all code in one file (one_file.py).
It needs gcc, for example from MSYS2 (https://www.msys2.org).
"""

import os
import py_compile
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import zipfile
from pathlib import Path

import PIL

import one_file

PROJECT = Path(__file__).resolve().parent.parent
HERE = PROJECT / "build"
OUT = PROJECT.parent / "project8-app"
FILES = OUT / "files"
PACK = PROJECT / "dist" / "project8-app"
PYTHON = Path(sys.base_prefix)
VERSION = f"python{sys.version_info.major}{sys.version_info.minor}"

APP = ["*.py", "linux_start.sh", "project8.ico", "WebView2Loader.dll"]
NOT_NEEDED = {"test", "idlelib", "ensurepip", "turtledemo", "site-packages", "venv",
              "__pycache__", "lib2to3", "pydoc_data"}
LIBRARIES = ["_bz2", "_ctypes", "_decimal", "_elementtree", "_lzma", "_queue", "_socket",
             "_tkinter", "_uuid", "pyexpat", "select", "unicodedata"]
DLLS = ["libffi-8.dll", "tcl86t.dll", "tk86t.dll", "zlib1.dll"]


def compile_launcher():
    gcc, windres = shutil.which("gcc"), shutil.which("windres")
    if not gcc or not windres:
        sys.exit("gcc and windres are needed (https://www.msys2.org)")
    with tempfile.TemporaryDirectory() as temp:
        resources = Path(temp, "resources.o")
        subprocess.run([windres, "project8.rc", str(resources)], cwd=HERE, check=True)
        subprocess.run(
            [gcc, "-municode", "-mwindows", "-static", "-s", "-O2", "-Wall", "-Wextra", "-Werror",
             f'-DPYTHON_DLL=L"{VERSION}.dll"', "launcher.c", str(resources),
             "-o", str(OUT / "project8.exe")], cwd=HERE, check=True)


def pack_library(target):
    """Python's own modules, compiled, in one zip: smaller and quicker to copy."""
    library = PYTHON / "Lib"
    with (tempfile.TemporaryDirectory() as temp,
          zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as pack):
        compiled = os.path.join(temp, "one.pyc")
        for folder, inside, files in os.walk(library):
            inside[:] = [name for name in inside if name not in NOT_NEEDED]
            for name in files:
                if name.endswith(".py"):
                    path = Path(folder, name)
                    shown = path.relative_to(library)
                    # dfile: error messages must not contain a path of this computer
                    py_compile.compile(str(path), compiled, dfile=str(shown), doraise=True,
                                       invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
                    pack.write(compiled, shown.with_suffix(".pyc"))


def copy_python():
    target = FILES / "python"
    target.mkdir()
    for name in (f"{VERSION}.dll", "python3.dll", "python.exe", "vcruntime140.dll",
                 "vcruntime140_1.dll"):
        shutil.copy2(PYTHON / name, target)
    for name in [f"{module}.pyd" for module in LIBRARIES] + DLLS:
        shutil.copy2(PYTHON / "DLLs" / name, target)
    pack_library(target / f"{VERSION}.zip")
    for name in ("tcl8.6", "tk8.6", "tcl8"):
        shutil.copytree(PYTHON / "tcl" / name, target / "tcl" / name,
                        ignore=shutil.ignore_patterns("demos", "tzdata"))
    shutil.copytree(Path(PIL.__file__).parent, target / "PIL",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyi", "_avif*", "_webp*",
                                                  "_imagingcms*", "py.typed"))
    # The only places where this Python looks for modules
    (target / f"{VERSION}._pth").write_text(f"{VERSION}.zip\n.\n..\\app\n", encoding="utf-8")


def copy_app():
    target = FILES / "app"
    target.mkdir()
    for pattern in APP:
        for path in PROJECT.glob(pattern):
            shutil.copy2(path, target)
    shutil.copy2(PROJECT / "install.ps1", FILES)
    guide = (PROJECT.parent / "README.md").read_text(encoding="utf-8")
    guide = guide.replace("[中文](source/README.zh.md)\n\n", "")      # not in this folder
    (OUT / "README.md").write_text(guide, encoding="utf-8")


def copy_licenses():
    target = FILES / "licenses"
    target.mkdir()
    shutil.copy2(PYTHON / "LICENSE.txt", target / "Python.txt")
    shutil.copy2(PROJECT / "WebView2Loader.LICENSE.txt", target / "WebView2Loader.txt")
    packages = Path(sysconfig.get_path("purelib"))
    for path in packages.glob("pillow-*.dist-info/**/LICENSE*"):
        if path.is_file():
            shutil.copy2(path, target / "Pillow.txt")
    for path in (PYTHON / "tcl").glob("*/license.terms"):
        shutil.copy2(path, target / "Tcl-Tk.txt")


def main():
    if OUT.exists():
        old = OUT.with_name("project8-app.old")
        try:
            OUT.rename(old)              # not possible while it is used
        except PermissionError:
            sys.exit("Close project8 first (or what else uses the folder project8-app)")
        shutil.rmtree(old)
    FILES.mkdir(parents=True)
    compile_launcher()
    copy_python()
    copy_app()
    copy_licenses()
    pack = shutil.make_archive(str(PACK), "zip", OUT.parent, OUT.name)
    print(one_file.write())
    size = sum(path.stat().st_size for path in OUT.rglob("*") if path.is_file())
    print(f"{OUT / 'project8.exe'}\n{pack}\n"
          f"{size / 1e6:.0f} MB, as a zip {os.path.getsize(pack) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
`````

### build/one_file.py

`````python
"""Puts all source code into one file to read or share: project8-source.md."""

import ast
import re
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent
TARGET = SOURCE.parent / "project8-source.md"

GROUPS = [
    ("Start here", [
        "GUI-interface.py", "cli_interface.py", "unix_commands.py"]),
    ("Real terminal", [
        "real_terminal.py", "screen.py", "console.py", "terminal_tabs.py", "linux_start.sh",
        "wsl_bridge.py", "running.py", "ports.py", "completion.py"]),
    ("Undo and Recycle Bin", [
        "changes.py", "revert.py", "recycle_bin.py"]),
    ("Clipboard and dragging", [
        "file_clipboard.py", "file_drag.py", "move_drag.py", "com.py"]),
    ("Programs and web pages in tabs", [
        "app_tab.py", "app_windows.py", "web_tab.py", "web_page.py"]),
    ("Window and look", [
        "gui_chrome.py", "address_bar.py", "theme.py", "shell_icons.py"]),
    ("Small helpers", [
        "zip_tool.py", "one_window.py", "admin.py"]),
    ("Making project8.exe", [
        "build/launcher.c", "build/build.py", "build/one_file.py", "build/project8.rc",
        "build/project8.manifest", "install.ps1"]),
    ("Tests", [
        "tests/helper.py", "tests/test_screen.py", "tests/test_terminal.py",
        "tests/test_linux.py", "tests/test_clipboard.py", "tests/test_drag.py",
        "tests/test_web.py", "tests/test_apps.py", "tests/other_program.ps1"]),
]
LANGUAGES = {".py": "python", ".c": "c", ".rc": "c", ".manifest": "xml", ".ps1": "powershell",
             ".sh": "bash"}
PURPOSES = {      # the other files say it in their first lines
    "GUI-interface.py": "The program itself: the window, the file list, and what connects the parts",
    "linux_start.sh": "Runs when a Linux tab starts: prompt, folder sharing and Tab",
    "build/launcher.c": "The program project8.exe: loads Python and starts project8",
    "build/project8.rc": "Icon and version of project8.exe",
    "build/project8.manifest": "Windows settings of project8.exe",
    "install.ps1": "Adds project8 to the Start menu and the desktop",
    "tests/other_program.ps1": "A second program for the clipboard and drag tests",
}


def purpose(name, text):
    if name in PURPOSES:
        return PURPOSES[name]
    first = " ".join(ast.get_docstring(ast.parse(text)).split("\n\n")[0].split())
    return re.split(r"(?<=[.:])\s", first)[0].rstrip(".:")


def write():
    names = [name for _, files in GROUPS for name in files]
    there = {path.relative_to(SOURCE).as_posix() for folder in (".", "build", "tests")
             for path in (SOURCE / folder).iterdir() if path.suffix in LANGUAGES}
    if there != set(names):
        raise SystemExit(f"one_file.py: GROUPS doesn't match the files: {there ^ set(names)}")
    texts = {name: (SOURCE / name).read_text(encoding="utf-8-sig") for name in names}
    lines = {name: text.count("\n") for name, text in texts.items()}

    parts = [f"# project8: all source code\n\nA file manager and terminal for Windows that share "
             f"one folder. {len(names)} files, {sum(lines.values()):,} lines.\n\n"
             "This file is for reading. The separate files are in the folder `source`.\n\n"
             "## Contents\n"]
    for title, files in GROUPS:
        parts.append(f"\n**{title}**\n\n")
        parts += [f"- `{name}` ({lines[name]} lines): {purpose(name, texts[name])}\n"
                  for name in files]
    for title, files in GROUPS:
        parts.append(f"\n## {title}\n")
        parts += [f"\n### {name}\n\n`````{LANGUAGES[Path(name).suffix]}\n"
                  f"{texts[name].rstrip()}\n`````\n" for name in files]
    TARGET.write_text("".join(parts), encoding="utf-8", newline="\n")
    return TARGET


if __name__ == "__main__":
    print(write())
`````

### build/project8.rc

`````c
#include <windows.h>
1 ICON "../project8.ico"
1 RT_MANIFEST "project8.manifest"

1 VERSIONINFO
FILEVERSION 1,0,0,0
PRODUCTVERSION 1,0,0,0
FILETYPE VFT_APP
BEGIN
    BLOCK "StringFileInfo"
    BEGIN
        BLOCK "040904B0"
        BEGIN
            VALUE "FileDescription", "project8"
            VALUE "ProductName", "project8"
            VALUE "FileVersion", "1.0"
            VALUE "ProductVersion", "1.0"
            VALUE "OriginalFilename", "project8.exe"
        END
    END
    BLOCK "VarFileInfo"
    BEGIN
        VALUE "Translation", 0x0409, 1200
    END
END
`````

### build/project8.manifest

`````xml
<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3">
    <security><requestedPrivileges>
      <requestedExecutionLevel level="asInvoker" uiAccess="false"/>
    </requestedPrivileges></security>
  </trustInfo>
  <compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1">
    <application><supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/></application>
  </compatibility>
  <application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings>
    <longPathAware xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">true</longPathAware>
  </windowsSettings></application>
  <dependency><dependentAssembly>
    <assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" version="6.0.0.0"
      processorArchitecture="*" publicKeyToken="6595b64144ccf1df" language="*"/>
  </dependentAssembly></dependency>
</assembly>
`````

### install.ps1

`````powershell
# Adds project8 to the Start menu and the desktop, with its own icon.
# Run it again if this folder is moved:
#     powershell -ExecutionPolicy Bypass -File install.ps1

# The exe is one folder up from project8-app\files, or beside the folder source.
# Without it, Python runs the code.
$program = '..\project8.exe', '..\project8-app\project8.exe' |
    ForEach-Object { Join-Path $PSScriptRoot $_ } | Where-Object { Test-Path $_ } |
    Select-Object -First 1 | Resolve-Path | ForEach-Object Path
$arguments = ''
$icon = $program
if (-not $program) {
    $program = (Get-Command pythonw.exe -ErrorAction Stop).Source
    $arguments = '"' + (Join-Path $PSScriptRoot 'GUI-interface.py') + '"'
    $icon = Join-Path $PSScriptRoot 'project8.ico'
}
$places = [Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop')
# Pinned to the taskbar by you? Then that shortcut has to follow too
$taskbar = Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'
if (Test-Path (Join-Path $taskbar 'project8.lnk')) { $places += $taskbar }

# A shortcut also carries the name the program gives itself ("project8"), so
# Windows knows the window belongs to it. Only this Windows interface sets it.
Add-Type @'
using System;
using System.Runtime.InteropServices;

public static class AppName {
    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    struct Key { public Guid Format; public int Id; }

    [StructLayout(LayoutKind.Sequential)]
    struct Value { public short Type; short a, b, c; public IntPtr Text; IntPtr d; }

    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"),
     InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IPropertyStore {
        void GetCount(out uint count);
        void GetAt(uint index, out Key key);
        void GetValue(ref Key key, out Value value);
        void SetValue(ref Key key, ref Value value);
        void Commit();
    }

    [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
    static extern void SHGetPropertyStoreFromParsingName(
        string path, IntPtr context, int flags, ref Guid id, out IPropertyStore store);

    public static void Set(string shortcut, string name) {
        Guid id = typeof(IPropertyStore).GUID;
        IPropertyStore store;
        SHGetPropertyStoreFromParsingName(shortcut, IntPtr.Zero, 2, ref id, out store);  // 2 = write
        Key key = new Key { Format = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), Id = 5 };
        Value value = new Value { Type = 31, Text = Marshal.StringToCoTaskMemUni(name) };
        store.SetValue(ref key, ref value);
        store.Commit();
        Marshal.FreeCoTaskMem(value.Text);
        Marshal.ReleaseComObject(store);
    }
}
'@

foreach ($place in $places) {
    $file = Join-Path $place 'project8.lnk'
    $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($file)
    $shortcut.TargetPath = $program
    $shortcut.Arguments = $arguments
    $shortcut.WorkingDirectory = Split-Path $program
    $shortcut.IconLocation = $icon
    $shortcut.Description = 'File manager and terminal in one window'
    $shortcut.Save()
    [AppName]::Set($file, 'project8')
    "Added $file"
}
`````

## Tests

### tests/helper.py

`````python
"""What the tests share: one real project8 window, a folder to play in, and
ways to type into its terminals.

Nothing here touches your own files. What a test deletes is taken out of the
Recycle Bin again at the end."""

import atexit
import importlib.util
import os
import shutil
import sys
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path

PROJECT = Path(os.environ.get("P8_TEST_FOLDER")               # the app folder of a built project8
               or Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(PROJECT))

# pylint: disable=wrong-import-position
import recycle_bin
import revert
import theme
import web_page
import wsl_bridge
from terminal_tabs import TerminalTabs

# The file has a - in its name, so a normal import can't find it
spec = importlib.util.spec_from_file_location("gui", PROJECT / "GUI-interface.py")
gui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gui)

HAS_LINUX = wsl_bridge.wsl_available()
HOME = Path(tempfile.mkdtemp(prefix="p8test_")).resolve()      # all test folders are in here


class Window:
    """The window is made once and used by all tests, because starting takes time."""
    root = app = linux = None
    errors = []

    @classmethod
    def get(cls):
        if cls.root is None:
            web_page.DATA_FOLDER = HOME / "web"
            theme.sharp_text()
            cls.root = tk.Tk()
            theme.setup(cls.root)
            cls.root.report_callback_exception = lambda *error: cls.errors.append(error)
            cls.app = gui.FileExplorerApp(cls.root)
            TerminalTabs(cls.root, cls.app)          # starts with a project8 terminal
            atexit.register(cls.close)
        return cls

    @classmethod
    def close(cls):
        cls.app.terminals.end()
        for _ in range(100):             # Edge and bash need a moment to let go of it
            shutil.rmtree(HOME, ignore_errors=True)
            if not HOME.exists():
                break
            time.sleep(0.1)


class AppTest(unittest.TestCase):
    """A test with the window, in its own empty folder: self.folder."""

    def setUp(self):
        window = Window.get()
        self.root, self.app = window.root, window.app
        Window.errors.clear()
        self.terminals = self.app.terminals
        self.terminal = next(pane for pane in self.terminals.items if not pane.real)
        self.terminals.select(self.terminal)
        self.folder = Path(tempfile.mkdtemp(dir=HOME)).resolve()
        self.run_command(f'cd "{self.folder}"')

    def tearDown(self):
        for tab in list(self.app.result_tabs):
            self.app.close_result_tab(tab)
        self.terminals.select(self.terminal)
        self.run_command(f'cd "{HOME}"')
        for item in recycle_bin.contents():          # only what this test deleted
            if item.was.is_relative_to(self.folder):
                item.restore(self.app.free_name)
        shutil.rmtree(self.folder, ignore_errors=True)
        self.assertEqual(Window.errors, [], "an error happened inside the window")

    # Waiting ------------------------------------------------------------

    def wait(self, seconds):
        """Let the window work for a moment."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)

    def wait_for(self, condition, what, seconds=20):
        """Let the window work until condition() is true."""
        end = time.monotonic() + seconds
        while not condition():
            if time.monotonic() > end:
                self.fail(f"waited {seconds} s for: {what}")
            self.root.update()
            time.sleep(0.01)
        self.wait(0.1)

    # The project8 terminal ------------------------------------------------

    def run_command(self, line, answer=None):
        """Type a command; answer its y/N question if it has one."""
        pane = self.terminal
        pane.run_command(line)
        self.wait_for(lambda: not pane.busy or pane.pending_answer, line)
        if answer is not None:
            self.assertIsNotNone(pane.pending_answer, f"{line} did not ask anything")
            self.type_answer(answer)
        # It may go on in a tab of its own; then its step comes at the end
        self.wait_for(lambda: not self.app.changes.open, f"the end of {line}")

    def type_answer(self, answer):
        self.terminal.text.insert("end", answer)
        self.terminal.on_enter(None)
        self.wait_for(lambda: not self.terminal.busy, "the end of the command")

    def output(self):
        return self.terminal.output_tab.text.get("1.0", "end")

    # Files ----------------------------------------------------------------

    def names(self, folder=None):
        return sorted(path.name for path in (folder or self.folder).iterdir())

    def make(self, name, text="text"):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def select(self, *names):
        """Select these in the file list."""
        self.app.load_directory(self.app.current_path)
        self.app.tree.selection_set([str(self.app.current_path / name) for name in names])
        self.app.set_sel_source(self.app.tree)

    # The Revert tab ---------------------------------------------------------

    def revert_view(self):
        tab = self.app.tab_of(revert.RevertView)
        return tab and tab["frame"]

    def choose(self, *names):
        """Select files in the Revert tab (none: all) and click its button."""
        self.wait_for(self.revert_view, "the Revert tab")
        view = self.revert_view()
        if names:
            view.tree.selection_set([row for row, (_, change) in view.rows.items()
                                     if change and change.path.name in names])
        else:
            view.select_all()
        self.wait(0.2)
        view.go()


@unittest.skipUnless(HAS_LINUX, "WSL is not installed")
class LinuxTest(AppTest):
    """A test in a real Linux tab: self.linux."""

    def setUp(self):
        super().setUp()
        self.root.deiconify()
        if Window.linux is None or Window.linux.closed:
            Window.linux = self.terminals.open("linux")
        self.linux = Window.linux
        self.terminals.select(self.linux)
        self.wait_for(lambda: self.linux.at_prompt, "Linux to start", 60)
        self.bash(f"cd '{wsl_bridge.linux_path(str(self.folder))}'; clear")

    def type_line(self, line):
        self.linux.type(line + "\r")

    def wait_for_prompt(self):
        self.wait_for(lambda: self.linux.at_prompt, "the prompt")

    def bash(self, line):
        """Run a command in bash and return what is on the screen."""
        self.type_line(line)
        self.wait_for_prompt()
        return self.screen()

    def screen(self):
        rows = ("".join(cell[0] for cell in row).rstrip() for row in self.linux.screen.lines)
        return "\n".join(rows)
`````

### tests/test_screen.py

`````python
"""screen.py: does the screen look right after what a program prints?"""

import unittest

import helper  # noqa: F401  (finds the project)  pylint: disable=unused-import
from screen import Screen


class ScreenTest(unittest.TestCase):
    def setUp(self):
        self.codes = []
        self.screen = Screen(10, 3, lambda text: None,
                             lambda number, text: self.codes.append((number, text)))

    def rows(self):
        return ["".join(cell[0] for cell in row).rstrip() for row in self.screen.lines]

    def test_text_and_new_lines(self):
        self.screen.feed("one\r\ntwo")
        self.assertEqual(self.rows(), ["one", "two", ""])

    def test_long_line_goes_on_in_the_next_row(self):
        self.screen.feed("0123456789abc")
        self.assertEqual(self.rows(), ["0123456789", "abc", ""])

    def test_rows_that_leave_at_the_top_are_history(self):
        self.screen.feed("a\r\nb\r\nc\r\nd")
        self.assertEqual(self.rows(), ["b", "c", "d"])
        self.assertEqual(len(self.screen.history), 1)

    def test_moving_the_cursor(self):
        self.screen.feed("\x1b[2;4Hx")                # row 2, column 4
        self.assertEqual(self.rows(), ["", "   x", ""])

    def test_clearing(self):
        self.screen.feed("abc\x1b[2J")
        self.assertEqual(self.rows(), ["", "", ""])

    def test_code_cut_in_two(self):
        """Output arrives in pieces, which can end in the middle of a code."""
        self.screen.feed("a\x1b[3")
        self.screen.feed("1mb")
        self.assertEqual(self.rows()[0], "ab")

    def test_message_for_project8(self):
        self.screen.feed("\x1b]9;9;C:\\Users\x1b\\")
        self.assertEqual(self.codes, [("9", "9;C:\\Users")])
        self.assertEqual(self.rows(), ["", "", ""])


if __name__ == "__main__":
    unittest.main()
`````

### tests/test_terminal.py

`````python
"""The project8 terminal: its commands, the Recycle Bin, changes and revert."""

import unittest

from completion import PROGRAMS
from helper import AppTest


class Commands(AppTest):
    def test_cd_moves_the_file_list(self):
        self.make("sub/a.txt")
        self.run_command("cd sub")
        self.assertEqual(self.app.current_path, self.folder / "sub")

    def test_make_copy_move(self):
        self.run_command("mkdir box")
        self.run_command("touch a.txt")
        self.run_command("cp a.txt box")
        self.run_command("mv a.txt b.txt")
        self.assertEqual(self.names(), ["b.txt", "box"])
        self.assertEqual(self.names(self.folder / "box"), ["a.txt"])

    def test_at_stands_for_the_selected_files(self):
        self.make("my notes.txt")
        self.make("other.txt")
        self.run_command("mkdir box")
        self.select("my notes.txt")
        self.run_command("cp @ box")
        self.assertEqual(self.names(self.folder / "box"), ["my notes.txt"])

    def test_grep_finds_text_in_files(self):
        self.make("deep/in/here.txt", "the flag{1} is here")
        self.run_command("grep -r flag .")
        self.assertIn("flag{1}", self.output())

    def test_zip_and_unzip(self):
        self.make("a.txt", "hello")
        self.run_command("zip a.zip a.txt")
        self.run_command("unzip a.zip out")
        self.assertEqual((self.folder / "out/a.txt").read_text(), "hello")


class Tab(AppTest):
    def tab(self, typed):
        """What the line is after typing this and pressing Tab."""
        self.terminal.replace_input(typed)
        self.terminal.on_tab(None)
        line = self.terminal.text.get("input_start", "end-1c")
        self.terminal.replace_input("")
        return line

    def test_commands(self):
        PROGRAMS.load()
        self.wait_for(lambda: not PROGRAMS.thread.is_alive(), "the list of programs", 60)
        self.assertEqual(self.tab("histo"), "history ")             # ours
        self.assertEqual(self.tab("ipconf"), "ipconfig ")           # of Windows
        self.assertEqual(self.tab("cat a.txt | finds"), "cat a.txt | findstr ")
        self.assertEqual(self.tab("git sta"), "git sta")            # stash or status
        self.assertIn("stash\nstatus\n", self.output())
        self.assertEqual(self.tab("web cy"), "web cyberchef ")

    def test_files(self):
        self.make("history of rome.txt")
        (self.folder / "holiday").mkdir()
        self.make("holiday.txt")
        self.assertEqual(self.tab("cat hist"), 'cat "history of rome.txt"')
        self.assertEqual(self.tab("cd h"), "cd holiday\\")          # only folders
        self.assertEqual(self.tab("cat HOL"), "cat holiday")
        self.assertEqual(self.tab("cat nothing"), "cat nothing")


class RecycleBin(AppTest):
    def test_rm_asks_first(self):
        self.make("a.txt")
        self.run_command("rm a.txt", "n")
        self.assertEqual(self.names(), ["a.txt"])
        self.run_command("rm a.txt", "y")
        self.assertEqual(self.names(), [])

    def test_restore_brings_it_back(self):
        self.make("only for this test.txt", "precious")
        self.run_command('rm "only for this test.txt"', "y")
        self.run_command('restore "only for this test.txt"')
        self.assertEqual((self.folder / "only for this test.txt").read_text(), "precious")


class Revert(AppTest):
    def last_step(self):
        return self.app.changes.steps[-1]

    def revert(self, *names, answer="y"):
        self.terminal.run_command(f"revert {self.last_step().number}")
        self.choose(*names)
        self.wait_for(lambda: self.terminal.pending_answer, "the question")
        self.type_answer(answer)

    def test_takes_back_what_a_script_did(self):
        """project8 knows nothing about this script: it compares the folder."""
        self.make("data/a.csv", "AAA")
        self.make("clean.py", "import shutil; shutil.rmtree('data'); open('new.txt', 'w')")
        self.run_command("python clean.py")
        self.assertEqual(self.names(), ["clean.py", "new.txt"])
        self.revert()
        self.assertEqual(self.names(), ["clean.py", "data"])
        self.assertEqual((self.folder / "data/a.csv").read_text(), "AAA")

    def test_only_the_chosen_file(self):
        self.run_command("touch a.txt b.txt")
        self.revert("a.txt")
        self.assertEqual(self.names(), ["b.txt"])

    def test_no_means_no(self):
        self.run_command("touch a.txt")
        self.revert(answer="n")
        self.assertEqual(self.names(), ["a.txt"])

    def test_a_revert_can_be_reverted(self):
        self.run_command("touch a.txt")
        self.revert()
        self.revert()
        self.assertEqual(self.names(), ["a.txt"])

    def test_contents_are_not_taken_back(self):
        """Only files that came or went can be taken back, as the README says."""
        self.make("a.txt", "old")
        self.run_command("python -c \"open('a.txt', 'w').write('new text')\"")
        self.assertEqual([change.kind for change in self.last_step().changes], ["changed"])
        self.assertEqual(self.app.changes.can_revert([self.last_step().number]), [])

    def test_later_steps_on_the_same_file_go_back_too(self):
        """One revert is enough, also when many steps rely on each other."""
        self.run_command("touch a.txt")
        first = self.last_step().number
        self.run_command("touch other.txt")
        self.run_command("mv a.txt b.txt")
        self.run_command("rm b.txt", "y")
        self.terminal.run_command(f"revert {first}")
        self.wait_for(self.revert_view, "the Revert tab")
        view = self.revert_view()
        view.tree.selection_set(str(first))          # only that step
        self.wait(0.2)
        self.assertIn("2 later on the same files", view.note.cget("text"))
        view.go()
        self.wait_for(lambda: self.terminal.pending_answer, "the question")
        self.assertEqual(len(view.tree.selection()), 3, "what goes back must be shown")
        self.assertFalse(view.button.enabled, "it can't be clicked twice")
        self.assertIn(f"Steps {first + 2}, {first + 3} used the same files later", self.output())
        self.type_answer("y")
        self.assertEqual(self.names(), ["other.txt"], "only the steps that belong together")

    def test_folders_that_rely_on_each_other(self):
        self.run_command("mkdir one")
        first = self.last_step().number
        for line in ("touch one/a.txt", "mv one two", "touch two/b.txt", "mkdir two/deep",
                     "mv two/b.txt two/deep", "mv two three"):
            self.run_command(line)
        self.terminal.run_command(f"revert {first}")
        self.choose()
        self.wait_for(lambda: self.terminal.pending_answer, "the question")
        self.type_answer("y")
        self.assertEqual(self.names(), [])
        self.revert()                                # and all of it back again
        self.assertEqual(self.names(), ["three"])
        self.assertEqual(self.names(self.folder / "three/deep"), ["b.txt"])
        self.assertEqual(self.names(self.folder / "three"), ["a.txt", "deep"])


if __name__ == "__main__":
    unittest.main()
`````

### tests/test_linux.py

`````python
"""The Linux tab: real bash, and what project8 adds to it."""

import unittest

import recycle_bin
from helper import LinuxTest


class Linux(LinuxTest):
    def test_file_list_follows_cd(self):
        self.bash("mkdir sub && cd sub")
        self.wait_for(lambda: self.app.current_path == self.folder / "sub", "the file list")

    def test_rm_uses_the_recycle_bin(self):
        self.make("a.txt")
        self.bash("rm a.txt")
        self.assertEqual(self.names(), [])
        self.assertIn(self.folder / "a.txt", [item.was for item in recycle_bin.contents()])

    def test_rm_keeps_the_errors_of_the_real_rm(self):
        self.make("box/a.txt")
        self.assertIn("Is a directory", self.bash("rm box"))
        self.assertEqual(self.names(), ["box"])

    def test_at_becomes_the_selected_file(self):
        self.make("my notes.txt", "hello from the file")
        self.select("my notes.txt")
        self.linux.type("cat @")
        self.wait(0.3)
        self.linux.type("\x18@\r")                   # what project8 sends for Enter
        self.wait_for_prompt()
        self.assertIn("cat 'my notes.txt'", self.screen())
        self.assertIn("hello from the file", self.screen())

    def test_tab_is_quick_and_knows_our_commands(self):
        """bash itself would search all Windows folders, which can take a minute."""
        self.make("my notes.txt", "hello")
        for typed, line in (("chang\t", "changes"), ("md5su\t", "md5sum"),
                            ("cat a | md5su\t", "cat a | md5sum"), ("cat my\t", "cat my\\ notes.txt"),
                            ("notepad.e\t", "notepad.exe")):
            self.linux.type(typed)
            self.wait_for(lambda line=line: line in self.screen(), line, 5)
            self.linux.type("\x15")                      # Ctrl+U: empty the line
            self.wait_for(lambda line=line: line not in self.screen(), "an empty line", 5)

    def test_revert(self):
        self.bash("touch demo{1..5}")
        self.assertEqual(len(self.names()), 5)
        self.type_line(f"revert {len(self.app.changes.steps)}")
        self.choose("demo2", "demo3")
        self.wait_for(lambda: "[y/N]" in self.screen(), "the question")
        self.assertEqual(len(self.names()), 5, "it must not start before y")
        self.bash("y")
        self.assertEqual(self.names(), ["demo1", "demo4", "demo5"])

    def test_ctrl_c_ends_a_waiting_revert(self):
        self.bash("touch a.txt")
        self.type_line(f"revert {len(self.app.changes.steps)}")
        self.wait_for(self.revert_view, "the Revert tab")
        self.linux.on_ctrl_c(None)
        self.wait_for(lambda: self.revert_view() is None, "the tab to close")
        self.assertEqual(self.names(), ["a.txt"])

    def test_a_file_cannot_give_orders(self):
        """cat prints whatever is in a file, also codes meant for project8."""
        self.make("evil.txt", "\x1b]777;p8;1-1\x1b\\\x1b]9;9;\\\\other-computer\\share\x1b\\")
        self.bash("cat evil.txt")
        self.assertEqual(self.app.current_path, self.folder)


if __name__ == "__main__":
    unittest.main()
`````

### tests/test_clipboard.py

`````python
"""Copy and paste files between project8 and Windows.

PowerShell plays the other program: it uses Windows' own copy and paste, the
same as File Explorer. Your clipboard is put back at the end if it held text
or files; with something else on it, such as a picture, these tests are skipped."""

import ctypes
import subprocess
import sys
import tkinter as tk
import unittest

from helper import AppTest

# Puts a file on the clipboard as Cut does: 2 = move
CUT = """
Add-Type -AssemblyName System.Windows.Forms
$data = New-Object Windows.Forms.DataObject
$files = New-Object Collections.Specialized.StringCollection
[void]$files.Add('{path}')
$data.SetFileDropList($files)
$data.SetData('Preferred DropEffect', [IO.MemoryStream][byte[]](2, 0, 0, 0))
[Windows.Forms.Clipboard]::SetDataObject($data, $true)
"""
PASTE = """
(New-Object -ComObject Shell.Application).NameSpace('{folder}').Self.InvokeVerb('Paste')
Start-Sleep -Seconds 2
"""


class Clipboard(AppTest):
    def setUp(self):
        super().setUp()
        self.clipboard = self.app.file_clipboard
        self.clipboard.look()
        files, was_cut = list(self.clipboard.paths), self.clipboard.is_cut
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            text = ""
        if not files and not text and self.holds_something():
            self.skipTest("your clipboard holds something these tests can't put back")
        self.addCleanup(self.put_back, files, was_cut, text)
        self.make("from/a b.txt", "hello")
        (self.folder / "to").mkdir()

    def put_back(self, files, was_cut, text):
        self.clipboard.clear()
        if files:
            self.clipboard.put(files, was_cut)
        elif text:
            self.clipboard.put_text(text)

    @staticmethod
    def holds_something():
        user32 = ctypes.windll.user32
        if not user32.OpenClipboard(None):
            return True                              # can't tell, so better not
        kind, kinds = 0, set()
        while kind := user32.EnumClipboardFormats(kind):
            kinds.add(kind)
        user32.CloseClipboard()
        return bool(kinds - {1, 7, 13, 16})          # these are text, and it was empty

    def powershell(self, script):
        job = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-Command", script],
                               stdout=subprocess.PIPE, text=True,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        self.wait_for(lambda: job.poll() is not None, "PowerShell", 30)
        return job.communicate()[0]

    def copy_here(self, mode):
        self.run_command("cd from")
        self.select("a b.txt")
        self.app.put_on_clipboard(mode)

    def paste_here(self):
        self.run_command(f'cd "{self.folder / "to"}"')
        self.app.paste_via_terminal()
        self.wait_for(self.terminal.is_free, "cp or mv")

    def text_to_copy(self, content):
        """A text area in which this is selected."""
        text = tk.Text(self.root)
        self.addCleanup(text.destroy)
        text.insert("1.0", content)
        text.tag_add("sel", "1.0", "end-1c")
        return text

    def test_copy_here_paste_in_windows(self):
        self.copy_here("copy")
        self.powershell(PASTE.format(folder=self.folder / "to"))
        self.assertEqual(self.names(self.folder / "to"), ["a b.txt"])
        self.assertEqual(self.names(self.folder / "from"), ["a b.txt"])

    def test_cut_here_paste_in_windows(self):
        self.copy_here("cut")
        self.powershell(PASTE.format(folder=self.folder / "to"))
        self.assertEqual(self.names(self.folder / "to"), ["a b.txt"])
        self.assertEqual(self.names(self.folder / "from"), [])

    def test_copy_in_windows_paste_here(self):
        self.powershell(f"Set-Clipboard -LiteralPath '{self.folder / 'from/a b.txt'}'")
        self.paste_here()
        self.assertEqual(self.names(self.folder / "to"), ["a b.txt"])
        self.assertEqual(self.names(self.folder / "from"), ["a b.txt"])

    def test_cut_in_windows_paste_here(self):
        self.powershell(CUT.format(path=self.folder / "from" / "a b.txt"))
        self.assertEqual(self.app.clipboard_mode, "cut")
        self.paste_here()
        self.assertEqual(self.names(self.folder / "to"), ["a b.txt"])
        self.assertEqual(self.names(self.folder / "from"), [])
        self.assertEqual(self.app.clipboard, [], "a cut can be pasted only once")

    def test_copying_text_replaces_the_files(self):
        self.copy_here("cut")
        self.powershell("Set-Clipboard 'some text'")
        self.assertEqual(self.app.clipboard, [])
        self.app.update_toolbar()
        self.assertFalse(self.app.cut_shown, "the cut file must not stay gray")

    def test_copying_text_many_times(self):
        """Other programs look at the clipboard too, and can be in the way."""
        self.copy_here("copy")
        text = self.text_to_copy("some text")
        copied = 0
        for _ in range(100):
            self.clipboard.put([self.folder / "from"], False)
            self.app.copy_text(text)
            if self.app.status_var.get() == "Copied text":
                copied += 1
                self.assertEqual(self.app.clipboard, [])
            self.app.status_var.set("")
        # Now and then one keeps it for a second. Then we must not say "Copied".
        self.assertGreater(copied, 90)

    def test_says_so_when_the_clipboard_is_in_use(self):
        self.copy_here("copy")
        text = self.text_to_copy("some text")
        other = subprocess.Popen(
            [sys.executable, "-c", "import ctypes, time; ctypes.windll.user32.OpenClipboard(None);"
             " print(1, flush=True); time.sleep(60)"], stdout=subprocess.PIPE)
        self.addCleanup(other.stdout.close)
        other.stdout.readline()
        try:
            self.app.copy_text(text)
            self.assertIn("Another program", self.app.status_var.get())
            self.app.put_on_clipboard("copy")
            self.assertIn("Another program", self.app.status_var.get())
        finally:
            other.kill()
            other.wait()
        self.app.copy_text(self.text_to_copy("état\n文字 😀"))
        self.assertEqual(self.app.status_var.get(), "Copied text")
        self.assertEqual(self.root.clipboard_get(), "état\n文字 😀")


if __name__ == "__main__":
    unittest.main()
`````

### tests/test_drag.py

`````python
"""Dragging files onto folders, and between project8 and another program.

These tests really move your mouse, so leave it alone for a moment."""

import ctypes
import subprocess
import threading
import time
import unittest
from pathlib import Path

from helper import AppTest

user32 = ctypes.windll.user32
OTHER_PROGRAM = Path(__file__).with_name("other_program.ps1")
OTHER = (60, 40)                      # a place in its window
BUTTON_DOWN, BUTTON_UP, ESCAPE, KEY_UP = 2, 4, 0x1B, 2


def drag_mouse(start, end, escape=False):
    """Hold the left button at start and let go at end. Runs beside the
    window, which is busy while Windows does the dragging."""
    user32.SetCursorPos(*start)
    time.sleep(0.2)
    user32.mouse_event(BUTTON_DOWN, 0, 0, 0, 0)
    time.sleep(0.1)
    for step in range(1, 21):
        user32.SetCursorPos(*(a + (b - a) * step // 20 for a, b in zip(start, end)))
        time.sleep(0.02)
    time.sleep(0.2)
    if escape:
        user32.keybd_event(ESCAPE, 0, 0, 0)
        user32.keybd_event(ESCAPE, 0, KEY_UP, 0)
        time.sleep(0.2)
    user32.mouse_event(BUTTON_UP, 0, 0, 0, 0)


class DragTest(AppTest):
    def setUp(self):
        super().setUp()
        self.root.deiconify()
        self.root.state("normal")     # beside the other program, not over it
        self.root.geometry("1100x700+0+150")
        self.addCleanup(self.root.state, "zoomed")
        self.root.attributes("-topmost", True)
        self.addCleanup(self.root.attributes, "-topmost", False)
        self.log = self.folder / "log.txt"
        (self.folder / "here").mkdir()
        self.run_command("cd here")
        self.here = self.folder / "here"

    def start_other(self, give=(), text=False):
        names = ",".join(f"'{path}'" for path in give)
        script = f"& '{OTHER_PROGRAM}' -Log '{self.log}'" + (f" -Give {names}" if give else "")
        job = subprocess.Popen(
            ["powershell", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-Command",
             script + (" -Text" if text else "")], creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(job.wait)
        self.addCleanup(job.kill)
        self.wait_for(lambda: "ready" in self.read_log(), "the other program", 30)
        self.wait(0.3)

    def read_log(self):
        try:
            return self.log.read_text(encoding="utf-8-sig")
        except OSError:               # not there yet, or being written
            return ""

    def drag(self, start, end, escape=False):
        mouse = threading.Thread(target=drag_mouse, args=(start, end, escape))
        mouse.start()
        self.wait_for(lambda: not mouse.is_alive(), "the mouse")
        self.wait(0.5)

    def name_spot(self, name):
        """A place on the name, on the screen."""
        tree = self.app.tree
        self.root.update()
        _, top, _, height = tree.bbox(str(self.here / name), "#0")
        y = top + height // 2
        x = next(x for x in range(300) if "text" in tree.identify_element(x, y))
        return tree.winfo_rootx() + x + 10, tree.winfo_rooty() + y

    def list_spot(self):
        """An empty place in the file list, on the screen."""
        tree = self.app.tree
        return (tree.winfo_rootx() + tree.winfo_width() // 2,
                tree.winfo_rooty() + tree.winfo_height() - 20)


class DragIn(DragTest):
    def test_several_files(self):
        files = [self.make("from/a b.txt", "hello"), self.make("from/été 文件.txt")]
        self.make("from/box/inside.txt")
        self.start_other([*files, self.folder / "from/box"])
        self.drag(OTHER, self.list_spot())
        self.wait_for(self.terminal.is_free, "cp")
        self.assertEqual(self.names(self.here), ["a b.txt", "box", "été 文件.txt"])
        self.assertEqual(self.names(self.here / "box"), ["inside.txt"])
        self.assertEqual(self.names(self.folder / "from"), ["a b.txt", "box", "été 文件.txt"])
        # Told "Copy", so it doesn't delete its own files
        self.assertIn("gave: Copy", self.read_log())

    def test_a_name_that_is_taken(self):
        self.make("here/a.txt", "old")
        self.start_other([self.make("from/a.txt", "new")])
        self.drag(OTHER, self.list_spot())
        self.wait_for(self.terminal.is_free, "cp")
        self.assertEqual(self.names(self.here), ["a - Copy.txt", "a.txt"])
        self.assertEqual((self.here / "a.txt").read_text(), "old")

    def test_text_is_not_taken(self):
        self.start_other(text=True)
        self.drag(OTHER, self.list_spot())
        self.assertIn("gave: None", self.read_log())

    def test_escape_cancels(self):
        self.start_other([self.make("from/a.txt")])
        self.drag(OTHER, self.list_spot(), escape=True)
        self.assertIn("gave: None", self.read_log())
        self.assertEqual(self.names(self.here), [])


class DragOut(DragTest):
    def setUp(self):
        super().setUp()
        for name in ("a b.txt", "c.txt", "d.txt"):
            self.make(f"here/{name}")
        self.app.load_directory(self.here)

    def picked(self):
        return sorted(path.name for path in self.app.selected_paths())

    def test_one_file(self):
        self.start_other()
        self.drag(self.name_spot("a b.txt"), OTHER)
        self.assertEqual(self.read_log().splitlines(), ["may: Copy", str(self.here / "a b.txt")])
        self.assertEqual(self.names(self.here), ["a b.txt", "c.txt", "d.txt"])
        self.assertIn("a b.txt", self.app.status_var.get())

    def test_many_times_while_a_command_prints(self):
        """Also with Esc, and with the window busy: nothing may hang or crash."""
        self.start_other()
        self.terminal.run_command(
            "python -c \"import time; [print(i, time.sleep(.01)) for i in range(1200)]\"")
        for turn in range(8):
            self.log.write_text("", encoding="utf-8")
            self.drag(self.name_spot("c.txt"), OTHER, escape=turn % 2 == 1)
            self.assertEqual("c.txt" in self.read_log(), turn % 2 == 0)
        self.wait_for(self.terminal.is_free, "the command", 30)
        self.assertEqual(self.names(self.here), ["a b.txt", "c.txt", "d.txt"])

    def test_dropped_on_our_own_list(self):
        self.drag(self.name_spot("a b.txt"), self.list_spot())
        self.wait(0.5)
        self.assertEqual(self.names(self.here), ["a b.txt", "c.txt", "d.txt"])

    def test_dragging_beside_the_name_selects(self):
        (x, top), (_, bottom) = self.name_spot("a b.txt"), self.name_spot("d.txt")
        self.drag((x + 200, top), (x + 200, bottom))
        self.assertEqual(self.picked(), ["a b.txt", "c.txt", "d.txt"])

    def test_clicks_work_after_a_drag(self):
        self.start_other()
        self.drag(self.name_spot("a b.txt"), OTHER)
        self.drag(self.name_spot("c.txt"), self.name_spot("c.txt"))        # a click
        self.assertEqual(self.picked(), ["c.txt"])

    def test_the_file_is_gone(self):
        spot = self.name_spot("c.txt")
        (self.here / "c.txt").unlink()
        self.drag(spot, OTHER)
        self.assertIn("Can't drag", self.app.status_var.get())


class DragInside(DragTest):
    def setUp(self):
        super().setUp()
        self.make("here/a b.txt")
        self.make("here/box/old.txt")
        (self.here / "empty").mkdir()
        self.app.load_directory(self.here)

    def drop(self, start, end, escape=False):
        self.drag(start, end, escape)
        self.wait_for(self.terminal.is_free, "mv")

    def test_file_and_folder_into_a_folder(self):
        self.drop(self.name_spot("a b.txt"), self.name_spot("box"))
        self.assertIn('mv "a b.txt" box', self.output())
        self.drop(self.name_spot("box"), self.name_spot("empty"))
        self.assertEqual(self.names(self.here), ["empty"])
        self.assertEqual(self.names(self.here / "empty/box"), ["a b.txt", "old.txt"])

    def test_a_name_that_is_taken(self):
        self.make("here/box/a b.txt", "old")
        self.drop(self.name_spot("a b.txt"), self.name_spot("box"))
        self.assertEqual(self.names(self.here / "box"), ["a b - Copy.txt", "a b.txt", "old.txt"])
        self.assertEqual((self.here / "box/a b.txt").read_text(), "old")

    def test_nothing_happens(self):
        """On a file, on itself, on empty space, and after Esc."""
        before = len(self.app.changes.steps)
        for start, end, escape in (("box", "a b.txt", False), ("a b.txt", None, False),
                                   ("a b.txt", "box", True)):
            self.drop(self.name_spot(start), self.name_spot(end) if end else self.list_spot(),
                      escape)
            self.assertIsNone(self.app.moving)
        x, y = self.name_spot("box")
        self.drop((x, y), (x + 60, y))
        self.assertEqual(len(self.app.changes.steps), before)
        self.assertEqual(self.names(self.here), ["a b.txt", "box", "empty"])

    def test_up_with_the_address_bar(self):
        self.root.update()
        part = next(label for label in self.app.address.parts.winfo_children()
                    if getattr(label, "folder", None) == self.folder)
        self.drop(self.name_spot("a b.txt"),
                  (part.winfo_rootx() + part.winfo_width() // 2, part.winfo_rooty() + 8))
        self.assertIn("a b.txt", self.names())
        self.assertNotIn("a b.txt", self.names(self.here))

    def test_into_the_sidebar(self):
        side = self.app.side
        row = self.app.add_side_folder("", self.here / "empty", "test")
        self.addCleanup(self.app.fill_sidebar)
        side.see(row)
        self.root.update()
        left, top, _, height = side.bbox(row)
        self.drop(self.name_spot("a b.txt"),
                  (side.winfo_rootx() + left + 60, side.winfo_rooty() + top + height // 2))
        self.assertEqual(self.names(self.here / "empty"), ["a b.txt"])

    def test_revert_takes_it_back(self):
        self.drop(self.name_spot("a b.txt"), self.name_spot("box"))
        self.terminal.run_command(f"revert {self.app.changes.steps[-1].number}")
        self.choose()
        self.wait_for(lambda: self.terminal.pending_answer, "the question")
        self.type_answer("y")
        self.assertIn("a b.txt", self.names(self.here))


if __name__ == "__main__":
    unittest.main()
`````

### tests/test_web.py

`````python
"""Web tabs, with a small web server on this computer instead of the internet."""

import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import web_page
from helper import AppTest
from web_tab import to_url


class Addresses(unittest.TestCase):
    def test_what_is_typed(self):
        for typed, opens in {
                "cyberchef": "https://gchq.github.io/CyberChef/",
                "example.com": "https://example.com",
                "localhost:8000": "http://localhost:8000",
                "what is rot13": "https://www.google.com/search?q=what+is+rot13"}.items():
            self.assertEqual(to_url(typed), opens)


class Pages(BaseHTTPRequestHandler):
    def do_GET(self):                             # pylint: disable=invalid-name
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(f"<title>page {self.path}</title>".encode())

    def log_message(self, *_args):                # pylint: disable=arguments-differ
        pass


class WebTabs(AppTest):
    def setUp(self):
        super().setUp()
        self.root.deiconify()
        server = ThreadingHTTPServer(("127.0.0.1", 0), Pages)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.address = f"127.0.0.1:{server.server_port}"

    def title(self):
        return self.app.result_tabs[-1]["button"].label.cget("text")

    def test_open_go_and_back(self):
        self.run_command(f"web {self.address}/one")
        self.wait_for(lambda: self.title() == "page /one", "the page")
        page = self.app.result_tabs[-1]["frame"].page
        page.go(f"http://{self.address}/two")
        self.wait_for(lambda: self.title() == "page /two", "the second page")
        page.back()
        self.wait_for(lambda: self.title() == "page /one", "the first page again")

    def test_says_so_when_the_loader_is_missing(self):
        loader, environment = web_page.LOADER, web_page.WebPage._environment
        web_page.LOADER, web_page.WebPage._environment = loader.with_name("no.dll"), None
        try:
            self.assertIn("no.dll", self.app.open_web("about:blank"))
        finally:
            web_page.LOADER, web_page.WebPage._environment = loader, environment


if __name__ == "__main__":
    unittest.main()
`````

### tests/test_apps.py

`````python
"""Windows of other programs in a tab. PowerShell plays the other program."""

import ctypes
import subprocess
import unittest

import app_windows
from app_tab import AppTab
from helper import AppTest

user32 = ctypes.windll.user32
TITLES = "project8 app one", "project8 app two"
WINDOW = """
Add-Type -AssemblyName System.Windows.Forms
$form = New-Object Windows.Forms.Form -Property @{
    Text = '%s'; StartPosition = 'Manual'; Location = '40,60'; Size = '420,300' }
[void]$form.ShowDialog()
"""


def close_to(one, other):
    return all(abs(a - b) <= 2 for a, b in zip(one, other))


class Apps(AppTest):
    def setUp(self):
        super().setUp()
        self.root.deiconify()
        self.root.state("normal")
        self.root.geometry("1400x900+200+40")
        self.wait(0.3)
        self.others = []
        for title in TITLES:
            other = subprocess.Popen(
                ["powershell", "-NoProfile", "-STA", "-Command", WINDOW % title],
                creationflags=subprocess.CREATE_NO_WINDOW)
            self.others.append(other)
            self.addCleanup(other.wait)
            self.addCleanup(other.kill)
        self.wait_for(lambda: all(self.find(title) for title in TITLES), "the two programs")
        self.windows = [self.find(title) for title in TITLES]
        self.homes = [window.place() for window in self.windows]

    def tearDown(self):
        for tab in self.tabs():
            self.app.close_result_tab(tab)
        self.root.deiconify()
        super().tearDown()

    @staticmethod
    def find(title):
        return next((w for w in app_windows.open_windows() if w.title == title), None)

    def tabs(self):
        return [tab for tab in self.app.result_tabs if isinstance(tab["frame"], AppTab)]

    def hold(self, number):
        """app <title>, until the window is in its tab."""
        self.run_command(f"app {TITLES[number]}")
        tab = self.tabs()[-1]
        self.assertEqual(tab["frame"].window, self.windows[number])
        self.wait_in(tab)
        return tab

    def wait_in(self, tab):
        def is_there():
            area = tab["frame"].area
            return tab["frame"].arrived and close_to(
                tab["frame"].window.place(),
                (area.winfo_rootx(), area.winfo_rooty(), area.winfo_width(), area.winfo_height()))
        self.wait_for(is_there, "the window in its tab")

    def test_follows_the_tab(self):
        tab = self.hold(0)
        self.root.geometry("1300x850+260+70")
        self.wait(0.3)
        self.wait_in(tab)
        self.app.toggle_web_size()
        self.wait(0.3)
        self.wait_in(tab)
        self.app.toggle_web_size()

    def test_goes_back_when_the_tab_is_closed(self):
        self.app.close_result_tab(self.hold(0))
        self.wait_for(lambda: close_to(self.windows[0].place(), self.homes[0]), "the old place")
        self.assertIsNone(self.others[0].poll(), "the program must stay open")

    def test_one_tab_for_each_window(self):
        first, _ = self.hold(0), self.hold(1)
        self.assertEqual(len(self.tabs()), 2)
        main = first["frame"].main
        # Windows only lets a real click make project8 the window being used
        free = first["button"].master                # the bar with the tabs
        user32.SetCursorPos(free.winfo_rootx() + free.winfo_width() - 5, free.winfo_rooty() + 3)
        user32.mouse_event(0x2, 0, 0, 0, 0)
        user32.mouse_event(0x4, 0, 0, 0, 0)
        self.wait_for(lambda: app_windows.active_window() == main, "project8 to be used")
        self.wait_for(lambda: self.windows[1].is_above(main)
                      and not self.windows[0].is_above(main), "only the second window in front")
        self.app.select_result_tab(first)
        self.wait_for(lambda: self.windows[0].is_above(main)
                      and not self.windows[1].is_above(main), "only the first window in front")

    def test_tall_only_where_you_want_it(self):
        first = self.hold(0)
        self.app.toggle_web_size()
        self.wait(0.3)
        self.wait_in(first)
        second = self.hold(1)
        self.assertGreater(first["frame"].window.place()[3], second["frame"].window.place()[3])

    def test_the_next_window_of_the_same_program(self):
        """Chrome: first "Who's using Chrome?", then the real window."""
        tab = self.hold(0)
        other = subprocess.Popen(
            ["powershell", "-NoProfile", "-STA", "-Command", WINDOW % "project8 app three"],
            creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        tab["frame"].looked = float("inf")            # as if it opened just now
        self.wait_for(lambda: self.find("project8 app three"), "the new window")
        self.others[0].kill()
        self.wait_for(lambda: tab["frame"].window.title == "project8 app three", "the swap")
        self.wait_in(tab)

    def test_dragged_away(self):
        self.hold(0)
        self.windows[0].move(60, 80, 500, 400)
        self.wait_for(lambda: not self.tabs(), "the tab to close")
        self.wait(0.3)
        self.assertTrue(close_to(self.windows[0].place(), (60, 80, 500, 400)))

    def test_program_closed(self):
        self.hold(0)
        self.others[0].kill()
        self.wait_for(lambda: not self.tabs(), "the tab to close")

    def test_minimised_with_project8(self):
        tab = self.hold(0)
        self.root.iconify()
        self.wait_for(self.windows[0].is_minimised, "the window to be minimised too")
        self.root.deiconify()
        self.wait_in(tab)

    def test_unknown_name(self):
        self.run_command("app no such program here")
        self.wait_for(lambda: "No open window" in self.app.status_var.get(), "the message")


class Names(unittest.TestCase):
    def test_start_menu(self):
        menu = app_windows.StartMenu()
        menu.programs = {"Notepad++": "1", "Notepad": "2", "Word": "3"}
        self.assertEqual(menu.find("notepad"), "Notepad")
        self.assertEqual(menu.find("note"), "Notepad")
        self.assertIsNone(menu.find("excel"))


if __name__ == "__main__":
    unittest.main()
`````

### tests/other_program.ps1

`````powershell
# Plays another program in test_drag.py: a small window in the top left corner
# made with Windows' own parts, so it knows nothing about project8.
#   Files in -Give can be dragged out of it. What is dropped on it is written to
#   -Log: the files, and what may be done with them (Copy, Move ...).
param([string]$Log, [string[]]$Give, [switch]$Text)
Add-Type -AssemblyName System.Windows.Forms
$form = New-Object Windows.Forms.Form -Property @{
    Text = 'project8 test'; StartPosition = 'Manual'; Location = '0,0'; Size = '120,80'
    TopMost = $true; AllowDrop = $true; FormBorderStyle = 'None'; BackColor = 'SteelBlue' }
$form.Add_MouseDown({
    $data = New-Object Windows.Forms.DataObject
    if ($Text) { $data.SetText('only text') }
    else {
        $files = New-Object Collections.Specialized.StringCollection
        $files.AddRange($Give)
        $data.SetFileDropList($files) }
    $result = $form.DoDragDrop($data, 'Copy,Move')       # like Explorer: the target chooses
    Set-Content -LiteralPath $Log "gave: $result" -Encoding utf8 })
$form.Add_DragEnter({ $_.Effect = $_.AllowedEffect -band 'Copy' })
$form.Add_DragDrop({
    $lines = @("may: $($_.AllowedEffect)") + $_.Data.GetData('FileDrop')
    Set-Content -LiteralPath $Log $lines -Encoding utf8 })
$form.Add_Shown({ Set-Content -LiteralPath $Log 'ready' -Encoding utf8 })
[void]$form.ShowDialog()
`````
