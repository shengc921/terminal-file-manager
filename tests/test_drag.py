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
