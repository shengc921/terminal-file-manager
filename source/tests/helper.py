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
from datetime import date, timedelta
from pathlib import Path

PROJECT = Path(os.environ.get("P8_TEST_FOLDER")               # the app folder of a built project8
               or Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(PROJECT))

# pylint: disable=wrong-import-position
import recycle_bin
import revert
import snapshots
import theme
import wsl_bridge
from terminal_tabs import TerminalTabs

# The file has a - in its name, so a normal import can't find it
spec = importlib.util.spec_from_file_location("gui", PROJECT / "GUI-interface.py")
gui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gui)

HAS_LINUX = wsl_bridge.wsl_available()
HOME = Path(tempfile.mkdtemp(prefix="p8test_")).resolve()      # all test folders are in here
snapshots.FOLDER = HOME / "snapshots"                          # not among your own


class LongAgo(date):
    """Its own day folder in the Recycle Bin for each test program, so that it
    stays away from what you deleted today, and from tests running beside it."""

    @classmethod
    def today(cls):
        return date(1990, 1, 1) + timedelta(days=os.getpid() % 10_000)


recycle_bin.date = LongAgo


class Window:
    """The window is made once and used by all tests, because starting takes time."""
    root = app = linux = None
    errors = []

    @classmethod
    def get(cls):
        if cls.root is None:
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
            if item.was.is_relative_to(HOME):         # a snapshot's copy is there too
                item.was = self.folder / item.was.name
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
            Window.linux = self.terminals.open(True)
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
