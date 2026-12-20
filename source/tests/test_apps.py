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
