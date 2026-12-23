import ctypes
import os
import tkinter as tk
from tkinter import ttk
from pathlib import Path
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
from snapshot_folder import FolderView
from snapshot_tab import SnapshotView
from theme import px


class FileExplorerApp(ExplorerChrome, AppTabs):

    def __init__(self, root):
        self.root = root
        root.configure(bg=theme.BAR)

        # Start in the Desktop (or the user folder, if there is none)
        desktop = standard_folder("Desktop")
        self.current_path = desktop if desktop.is_dir() else Path.home()

        self.terminal = None         # the one the file list goes with, once it is built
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
        #   |         | programs    |                 |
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

        self.results_frame = results_frame
        self.build_results(results_frame)
        self.dragged = None          # (window of another program, its place) while the mouse is down
        self.drop_hint = False
        self.watch_dragging()

        self.tree.focus_set()

        # Load initial folder
        self.load_directory(self.current_path)

        # Files can be dropped on the list from other programs
        self.drop_target = DropTarget(top_frame.winfo_id())
        self.check_drops()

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
        # list of dicts: title, frame, button, tree (None for a program)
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
            self.result_bar, "new", "Open your browser here (right-click: other programs)",
            self.open_browser, look="List")
        for part in (plus, plus.face):
            part.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))
        plus.pack(side="left", padx=(0, px(4)))

        self.result_body = tk.Frame(frame, bg=theme.LIST)
        self.result_body.pack(fill="both", expand=True)
        self.result_placeholder = tk.Label(
            self.result_body,
            text="Drag any window here by its title bar, or click + for your browser\n"
                 "Files you open come here too. Right-click + for other programs",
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

    def open_snapshots(self):
        """The Snapshots tab. It keeps itself up to date."""
        tab = self.tab_of(SnapshotView)
        if tab is None:
            view = SnapshotView(self.result_body, self)
            tab = self.add_result_tab("Snapshots", view, view.tree)
        self.select_result_tab(tab)

    def open_snapshot(self, step, entry=None):
        """A tab with the folder of this step. entry: the file to show in it."""
        tab = next((tab for tab in self.result_tabs if isinstance(tab["frame"], FolderView)
                    and tab["frame"].step is step), None)
        if tab is None:
            view = FolderView(self.result_body, self, step)
            tab = self.add_result_tab(view.title(), view, view.tree)
        self.select_result_tab(tab)
        place = entry and (entry.to if tab["frame"].old.after and entry.to else entry.path)
        if place and place.is_relative_to(step.folder):
            name = str(place.relative_to(step.folder))
            tab["frame"].go_to(os.path.dirname(name), name)

    def show_view(self, view):
        tab = next((tab for tab in self.result_tabs if tab["frame"] is view), None)
        if tab is not None:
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

    def toggle_tall(self):
        """Programs can cover the file list too, each tab by itself."""
        self.active_result["tall"] = not self.active_result["tall"]
        self.fit_results()

    def fit_results(self):
        """Hide the file list while a tall program is being shown."""
        tab = self.active_result
        is_app = tab is not None and tab["tree"] is None
        self.lists.paneconfigure(self.top_frame, hide=is_app and tab["tall"])
        if is_app:
            tab["frame"].expand_button.set_icon(
                *(("shrink", "Show the file list again") if tab["tall"]
                  else ("expand", "Full height")))

    def add_result_tab(self, title, frame, tree=None):
        tab = {"title": title, "frame": frame, "tree": tree, "tall": False}
        tab["button"] = theme.TabButton(
            self.result_bar, title, on_click=lambda: self.select_result_tab(tab),
            on_close=lambda: self.ask_to_close(tab))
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

    def ask_to_close(self, tab):
        may_close = getattr(tab["frame"], "may_close", None)
        if may_close is None or may_close():
            self.close_result_tab(tab)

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
                try:
                    self.open_file(target)
                except OSError as err:
                    self.status_var.set(f"{target.name}: {err.strerror or err}")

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
        if not hasattr(tree, "dragged"):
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
                tree = event.widget
                from_snapshot = getattr(tree, "dragged", None)
                path = from_snapshot(name) if from_snapshot else Path(name)
                if path is not None:
                    self.moving = MoveDrag(self, path, lambda: self.take_out(tree, path),
                                           copy=from_snapshot is not None)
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
                self.bring_here([moving.path], cut=not moving.copy, folder=folder)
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
    os.chdir(Path.home())            # else programs opened from here keep our folder in use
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
    TerminalTabs(root, app, wsl_bridge.wsl_available())
    root.mainloop()


if __name__ == "__main__":
    main()
