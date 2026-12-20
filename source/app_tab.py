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
