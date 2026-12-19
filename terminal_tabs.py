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
