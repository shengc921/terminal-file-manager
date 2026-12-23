"""A tab that holds the window of another program: Chrome, VS Code, Notepad ...

One tab is one window, and a program can have several. The window follows the
tab: it moves and resizes with it and goes behind project8 when another tab is
shown. Drag it away by its title bar, or close the tab, and it is on its own
again; drag any window onto the area and it gets a tab. project8 never closes it."""

import os
import time
import tkinter as tk

import app_windows
import theme
import websites
from app_windows import START_MENU, AppWindow
from theme import px

SHORT_NAMES = {"vscode": "visual studio code", "code": "visual studio code",
               "google": "google chrome", "chrome": "google chrome",
               "edge": "microsoft edge", "explorer": "file explorer"}
OFFERED = ["Google Chrome", "Visual Studio Code", "Notepad", "Claude"]   # in the + menu
CHECK = 60                      # milliseconds between looks at the window
DRAGGED = 30                    # pixels; a window further away was dragged out
TITLE_BAR = 60                  # pixels; a window is dragged by this part of it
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
        elif self.arrived and (maximised or away > DRAGGED and not self.holds(place)):
            self.window.before = None                # it stays where you put it
            self.on_gone(f"{self.name} is on its own again")
        elif self.arrived or waited > 1:
            self.follow(again=True)

    def holds(self, place):
        """Is the title bar still over the tab? Then it wasn't meant to leave."""
        x, y = place[0] + place[2] // 2, place[1] + px(10)
        left, top, width, height = self.target
        return left <= x < left + width and top <= y < top + height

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
        """Right-click on +: the open windows, and programs to start."""
        menu.delete(0, "end")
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
        def is_it(window, is_new):
            program = window.program.lower()
            return is_new and (program in name.lower() or name.lower() in program
                               or name.lower() in window.title.lower())
        try:
            self.catch_window(name, lambda: START_MENU.start(name), is_it)
        except OSError as err:
            self.status_var.set(f"{name} did not start: {err.strerror}")

    def open_file(self, path):
        """Open a file in its Windows app, in a tab here. Raises OSError."""
        name = path.stem.lower()

        def is_it(window, is_new):
            named = bool(name) and name in window.title.lower()
            in_use = app_windows.active_window() == window.handle
            # VS Code and others show it in the window they already have
            return named or in_use if is_new else named and in_use

        self.catch_window(path.name, lambda: os.startfile(path), is_it)

    def open_browser(self):
        """The + button: a new window of your browser, in a tab here."""
        try:
            self.open_web()
        except OSError as err:
            self.status_var.set(f"Could not open your browser: {err.strerror or err}")

    def open_web(self, url=None):
        """Open a page (None: the browser's own first page) in a tab. Raises OSError."""
        program = app_windows.description(websites.browser())
        self.catch_window(program, lambda: websites.open_in_browser(url),
                          lambda window, is_new: is_new and window.program == program)

    def catch_window(self, name, start, is_it):
        """Call start() and put the window that comes of it in a tab.
        is_it(window, is_new) says whether that is the one."""
        before = app_windows.open_windows()
        start()
        self.status_var.set(f"Opening {name} ...")
        self.wait_for_window(name, before, is_it, None, time.monotonic() + START_SECONDS)

    def wait_for_window(self, name, before, is_it, last, end):
        """A window counts when it is there twice: not a short welcome picture."""
        found = next((window for window in self.free_windows()
                      if is_it(window, window not in before)), None)
        if found is not None and found == last:
            self.hold_window(found)
        elif time.monotonic() < end:
            self.root.after(300, self.wait_for_window, name, before, is_it, found, end)
        elif self.status_var.get() == f"Opening {name} ...":
            self.status_var.set("")

    def watch_dragging(self):
        """A window of another program, dragged by its title bar and let go over
        the area under the file list, gets a tab."""
        self.root.after(CHECK, self.watch_dragging)
        if app_windows.mouse_is_down():
            window = AppWindow(app_windows.active_window())
            if self.dragged is None or self.dragged[0] != window:
                self.dragged = window, window.place()
                self.drop_hint = False
            over = self.is_dropped_here(*self.dragged)
            if over != self.drop_hint:
                self.drop_hint = over
                self.status_var.set("Let go to put it in a tab" if over else "")
        elif self.dragged is not None:
            (window, start), self.dragged = self.dragged, None
            if self.is_dropped_here(window, start):
                self.hold_window(window)

    def is_dropped_here(self, window, start):
        x, y = app_windows.mouse_place()
        area = self.results_frame
        left, top = area.winfo_rootx(), area.winfo_rooty()
        if not (left <= x < left + area.winfo_width() and top <= y < top + area.winfo_height()):
            return False
        now = window.place()
        moved = [a != b for a, b in zip(now, start)]
        if not (moved[0] or moved[1]) or not 0 <= y - now[1] < TITLE_BAR:
            return False
        # Its other side moved too? Otherwise it was only made larger or smaller
        if now[0] + now[2] == start[0] + start[2] and now[1] + now[3] == start[1] + start[3]:
            return False
        free = self.free_windows()
        held = [tab["frame"].window for tab in self.result_tabs
                if isinstance(tab["frame"], AppTab)]
        main = int(self.root.wm_frame(), 16)
        return window in free and app_windows.first_behind(window, x, y, held) == main

    def hold_window(self, window):
        """Put an open window in a new tab."""
        def on_title(text):
            tab["button"].set_text(text if len(text) <= 24 else text[:23] + "…")

        def on_gone(text):
            self.close_result_tab(tab)
            self.status_var.set(text)

        def on_tight():
            if not tab["tall"] and tab is self.active_result:
                self.toggle_tall()
            else:
                self.status_var.set(f"{frame.name} doesn't get smaller. Drag the dividers")

        try:
            frame = AppTab(self.result_body, window, on_title,
                           lambda: self.select_result_tab(tab), on_gone, self.toggle_tall,
                           on_tight)
        except PermissionError as err:
            self.status_var.set(str(err))
            return
        tab = self.add_result_tab(frame.name, frame)
        self.select_result_tab(tab)
        self.status_var.set("")
