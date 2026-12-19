"""Dragging files between project8 and another program.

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
OTHER = (100, 100)                    # a place in its window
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


if __name__ == "__main__":
    unittest.main()
