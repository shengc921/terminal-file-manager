"""Windows of other programs in a tab. PowerShell plays the other program."""

import ctypes
import ctypes.wintypes
import subprocess
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

import app_tab
import app_windows
import websites
import wsl_bridge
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
        self.windows[1].move(1100, 60, 420, 300)          # so that you can see both
        self.wait(0.3)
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
        self.app.toggle_tall()
        self.wait(0.3)
        self.wait_in(tab)
        self.app.toggle_tall()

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
        spot = free.winfo_rootx() + free.winfo_width() - 5, free.winfo_rooty() + 3
        self.to_front(main)
        self.wait(0.3)
        self.check_under_mouse(spot, main)
        user32.SetCursorPos(*spot)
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
        self.app.toggle_tall()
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


    # Getting windows into a tab in other ways ------------------------------

    def drag(self, start, end):
        """Really move the mouse, with the button down, from a title_bar()."""
        window = next(w for w in self.windows if close_to(self.top_middle(w), start))
        self.check_under_mouse(start, window.handle)

        def move():
            user32.SetCursorPos(*start)
            time.sleep(0.3)
            user32.mouse_event(0x2, 0, 0, 0, 0)
            time.sleep(0.3)
            for step in range(1, 21):
                user32.SetCursorPos(*(a + (b - a) * step // 20 for a, b in zip(start, end)))
                time.sleep(0.02)
            time.sleep(0.3)
            user32.mouse_event(0x4, 0, 0, 0, 0)
        mouse = threading.Thread(target=move)
        mouse.start()
        self.wait_for(lambda: not mouse.is_alive(), "the mouse")
        self.wait(0.5)

    def title_bar(self, number):
        """Where to take hold of the window, after bringing it to the front."""
        window = self.windows[number]
        self.to_front(int(self.root.wm_frame(), 16))
        self.to_front(window.handle)
        self.wait(0.3)
        return self.top_middle(window)

    @staticmethod
    def top_middle(window):
        x, y, width, _ = window.place()
        return x + width // 2, y + 12

    @staticmethod
    def to_front(handle):
        for order in (-1, -2):                       # above everything, and normal again
            app_windows.user32.SetWindowPos(handle, order, 0, 0, 0, 0, 0x13)

    def check_under_mouse(self, spot, handle):
        """Never press the button in a window of yours."""
        under = user32.WindowFromPoint(ctypes.wintypes.POINT(*spot))
        if app_windows.user32.GetAncestor(under, 2) != handle:
            self.skipTest("another window is in the way")

    def middle_of(self, widget):
        return (widget.winfo_rootx() + widget.winfo_width() // 2,
                widget.winfo_rooty() + widget.winfo_height() // 2)

    def replace(self, owner, name, new):
        """Until the end of this test."""
        self.addCleanup(setattr, owner, name, getattr(owner, name))
        setattr(owner, name, new)

    def test_drag_a_window_in_and_out(self):
        self.drag(self.title_bar(0), self.middle_of(self.app.result_body))
        self.assertEqual([tab["frame"].window for tab in self.tabs()], [self.windows[0]])
        tab = self.tabs()[0]
        self.wait_in(tab)
        x, y = self.title_bar(0)
        self.drag((x, y), (x + 40, y + 40))              # only a little: it snaps back
        self.assertEqual(self.tabs(), [tab])
        self.wait_in(tab)
        self.drag(self.title_bar(0), (500, 20))
        self.assertEqual(self.tabs(), [])

    def test_drag_a_window_past(self):
        self.drag(self.title_bar(0), self.middle_of(self.app.tree))
        self.assertEqual(self.tabs(), [], "only the area under the file list takes windows")

    def test_open_puts_the_new_window_in_a_tab(self):
        path = self.make("hello file.txt")
        script = WINDOW % "hello file - Some Program"

        def start(opened):
            self.assertEqual(Path(opened), path)
            other = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-Command", script],
                                     creationflags=subprocess.CREATE_NO_WINDOW)
            self.addCleanup(other.wait)
            self.addCleanup(other.kill)

        self.replace(app_tab.os, "startfile", start)
        self.run_command('open "hello file.txt"')
        self.wait_for(self.tabs, "the tab")
        self.assertEqual(self.tabs()[0]["frame"].window.title, "hello file - Some Program")


class Web(AppTest):
    """The browser itself is not started."""

    def replace(self, place, name, value):
        self.addCleanup(setattr, place, name, getattr(place, name))
        setattr(place, name, value)

    def test_web_uses_the_browser(self):
        started = []
        self.replace(websites, "subprocess", SimpleNamespace(Popen=started.append))
        self.run_command("web cyberchef")
        (program, option, url), = started
        self.assertTrue(Path(program).is_file())
        self.assertEqual((option, url), ("--new-window", websites.SITES["cyberchef"]))

    def test_plus_opens_the_browser(self):
        started = []
        self.replace(websites, "subprocess", SimpleNamespace(Popen=started.append))
        self.replace(websites, "browser", lambda: r"C:\chrome.exe")
        self.app.open_browser()
        self.replace(websites, "browser", lambda: r"C:\Mozilla Firefox\firefox.exe")
        self.run_command("web")
        self.assertEqual([words[1:] for words in started], [["--new-window"], ["-browser"]])

        def none():
            raise OSError(0, "no default browser found")
        self.replace(websites, "browser", none)
        self.app.open_browser()
        self.assertIn("no default browser", self.app.status_var.get())


class Names(unittest.TestCase):
    def test_what_is_typed_after_web(self):
        for typed, opens in {
                "cyberchef": "https://gchq.github.io/CyberChef/",
                "example.com": "https://example.com",
                "localhost:8000": "http://localhost:8000",
                "what is rot13": "https://www.google.com/search?q=what+is+rot13"}.items():
            self.assertEqual(websites.to_url(typed), opens)

    def test_which_linux(self):
        """Docker's own Linux has no bash; Windows has a wsl.exe even without Linux."""
        real = wsl_bridge.subprocess, wsl_bridge.shutil
        self.addCleanup(lambda: (setattr(wsl_bridge, "subprocess", real[0]),
                                 setattr(wsl_bridge, "shutil", real[1]),
                                 wsl_bridge.wsl.cache_clear()))
        wsl_bridge.shutil = SimpleNamespace(which=lambda name: name)
        for names, code, start in (("kali-linux\r\n", 0, ["wsl"]),
                                   ("Ubuntu\r\ndocker-desktop\r\n", 0, ["wsl"]),
                                   ("docker-desktop\r\nUbuntu\r\n", 0, ["wsl", "-d", "Ubuntu"]),
                                   ("docker-desktop\r\n", 0, []), ("", 0, []),
                                   ("Windows Subsystem for Linux is not installed", 1, [])):
            answer = SimpleNamespace(returncode=code, stdout=names.encode("utf-16-le"))
            wsl_bridge.subprocess = SimpleNamespace(
                run=lambda *a, answer=answer, **k: answer, DEVNULL=0, CREATE_NO_WINDOW=0,
                TimeoutExpired=real[0].TimeoutExpired)
            wsl_bridge.wsl.cache_clear()
            self.assertEqual(wsl_bridge.wsl(), start, names)

    def test_start_menu(self):
        menu = app_windows.StartMenu()
        menu.programs = {"Notepad++": "1", "Notepad": "2", "Word": "3"}
        self.assertEqual(menu.find("notepad"), "Notepad")
        self.assertEqual(menu.find("note"), "Notepad")
        self.assertIsNone(menu.find("excel"))


if __name__ == "__main__":
    unittest.main()
