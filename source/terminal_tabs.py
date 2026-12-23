"""The terminals, one tab each. Every terminal has its own folder, its own
output and files below it, and its own history; switching changes all of them,
and the file list goes to that terminal's folder.

A terminal opened in a snapshot (snapshot_folder.py) goes with the tab of that
snapshot instead: the file list stays with the terminal shown before, app.terminal.

There are two kinds: Linux (RealTerminal), and project8's own (TerminalPane) for
computers without WSL and for what the toolbar's buttons run."""

import tkinter as tk
from tkinter import messagebox

import admin
import theme
import wsl_bridge
from cli_interface import TerminalPane
from real_terminal import RealTerminal
from theme import px


class TerminalTabs:

    def __init__(self, root, app, linux=False):
        """linux: the kind of the first tab, as for open."""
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
        self.plus = theme.IconButton(bar, "new", "New terminal in this folder"
                                     " (right-click: choose which)", self.new)
        for part in (self.plus, self.plus.face):
            part.bind("<Button-3>", self.choose)
        self.plus.pack(side="left")
        self.bar = tk.Frame(bar, bg=theme.BAR)
        self.bar.pack(side="left", padx=(px(4), 0))

        self.open(linux)

    def new(self):
        """The + button: Linux, or without WSL project8's own terminal."""
        self.open(wsl_bridge.wsl_available())

    def choose(self, event):
        menu = tk.Menu(self.root, tearoff=0)
        if wsl_bridge.wsl_available():
            menu.add_command(label="Linux", command=lambda: self.open(True))
        menu.add_command(label="project8 terminal", command=self.open)
        menu.tk_popup(event.x_root, event.y_root)

    def open(self, linux=False, show=True, folder=None, view=None):
        """A new tab: Linux, or project8's own terminal.
        folder: where it starts, if not in the folder of the file list.
        view: the tab of the snapshot it works in."""
        self.opened += 1
        here = self.app.current_path
        self.app.current_path = folder or here        # a new terminal starts there
        try:
            if linux:
                pane = RealTerminal(self.root, self.app, self.top)
            else:
                pane = TerminalPane(self.root, self.app, self.top, self.bottom)
        finally:
            self.app.current_path = here
        pane.view = view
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
        if not self.app.terminal.real:
            return self.app.terminal
        pane = next((item for item in self.items if not item.real and item.view is None), None)
        if pane is None:
            pane = self.open(show=False)
        if pane.folder != self.app.current_path and pane.is_free():
            pane.go_to(self.app.current_path)
        return pane

    def select(self, pane):
        if self.active is not None and self.active is not pane:
            self.active.console.pack_forget()
            if not self.active.real:
                self.active.viewer.pack_forget()
        changed = self.active is not pane
        self.active = pane
        if changed:
            pane.console.pack(fill="both", expand=True)
            if not pane.real:
                pane.viewer.pack(fill="both", expand=True)
            # A real terminal shows everything in one place: it gets all the room
            self.halves.paneconfigure(self.bottom, hide=pane.real)
            self.halves.paneconfigure(self.top, hide=self.full_height and not pane.real)
        if pane.view is not None:
            self.app.show_view(pane.view)
        elif pane is not self.app.terminal:
            self.give_list(pane)
        for item in self.items:
            item.button.set_active(item is pane)
            item.button.can_close(item.view is not None or len(self.with_list()) > 1)
        pane.update_hint()
        pane.text.focus_set()

    def with_list(self):
        """The terminals the file list can go with: not those of snapshots."""
        return [pane for pane in self.items if pane.view is None]

    def give_list(self, pane):
        """The file list goes with this terminal from now on."""
        if self.app.terminal is not None:
            self.app.terminal.folder = self.app.current_path    # where to come back to
        self.app.terminal = pane
        folder = pane.folder
        while not folder.is_dir() and folder != folder.parent:
            folder = folder.parent                      # deleted meanwhile
        self.app.going_back = True                      # not a step for Back
        self.app.load_directory(folder)
        self.app.going_back = False

    def close(self, pane):
        """Close one terminal and stop what runs in it. The last one closes
        the window."""
        if pane not in self.items:
            return
        if self.with_list() == [pane]:
            self.close_window()
            return
        if not self.may_discard([pane]):
            return
        position = self.items.index(pane)
        self.items.remove(pane)
        self.end_revert(pane)
        pane.shut_down()
        pane.button.destroy()
        if pane is self.app.terminal:
            self.give_list(self.with_list()[0])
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
        self.app.changes.close()
        self.root.destroy()

    def may_discard(self, panes):
        unsaved = [tab.path.name for pane in panes for tab in pane.tabs if pane.has_unsaved(tab)]
        if panes is self.items:              # the window closes: copies of snapshots go too
            unsaved += [f"the copy of {tab['frame'].title()}" for tab in self.app.result_tabs
                        if hasattr(tab["frame"], "unsaved") and tab["frame"].unsaved()]
        return not unsaved or messagebox.askyesno(
            "Unsaved changes",
            "Not saved yet:\n  " + "\n  ".join(unsaved)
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
            kind = "Linux: " if pane.real else "project8: "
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
