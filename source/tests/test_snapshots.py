"""The Snapshots tab: what is kept, what it says about now, and copying old files."""

import json
import tempfile
import time
import unittest
from pathlib import Path

from helper import HOME, AppTest, LinuxTest      # first: it finds the other files

# pylint: disable=wrong-import-order
import snapshot_folder
import snapshot_tab
import snapshots
from changes import Change, Step
from move_drag import MoveDrag


class FakeClipboard:
    """Instead of the real one, which you may be using."""

    def __init__(self):
        self.paths, self.is_cut = [], False

    def look(self):
        pass

    def put(self, paths, cut):
        self.paths, self.is_cut = list(paths), cut
        return True

    def clear(self):
        self.paths = []


class SnapshotTest(AppTest):
    def setUp(self):
        super().setUp()
        real, self.app.file_clipboard = self.app.file_clipboard, FakeClipboard()
        self.addCleanup(setattr, self.app, "file_clipboard", real)
        self.kept = self.app.changes.snapshots

    def last(self):
        """The snapshot of the last step, once it is saved."""
        self.wait_for(lambda: not self.kept.jobs.unfinished_tasks, "the snapshot")
        self.assertEqual(self.kept.problem, "")
        self.assertEqual(self.kept.steps[-1].number, self.app.changes.steps[-1].number)
        return self.kept.steps[-1]

    def old(self, name):
        """What the last snapshot has for this file: (kind, text)."""
        step = self.last()
        entry = next(entry for entry in step.entries if step.shown(entry.path) == name)
        data = self.kept.read(entry)
        return entry.kind, None if data is None else data.decode()

    def now(self, step, name):
        entry = next(entry for entry in step.entries if step.shown(entry.path) == name)
        return self.kept.now(step, entry)[0]

    def python(self, code):
        """A program project8 knows nothing about."""
        (self.folder.parent / "script.py").write_text(code, encoding="utf-8")
        self.run_command("python ../script.py")

    def view(self):
        self.last()
        self.run_command("snapshots")
        self.wait(0.4)
        return self.app.tab_of(snapshot_tab.SnapshotView)["frame"]

    def pick(self, view, *rows):
        view.tree.selection_set(rows)
        self.wait(0.2)


class Keeping(SnapshotTest):
    def test_edited_in_place(self):
        self.make("a.txt", "old")
        self.python("open('a.txt', 'r+').write('NEW and longer')")
        self.assertEqual(self.old("a.txt"), ("changed", "old"))

    def test_replaced_by_a_new_file(self):
        self.make("a.txt", "old")
        self.python("import os; open('b', 'w').write('newer'); os.replace('b', 'a.txt')")
        self.assertEqual(self.old("a.txt"), ("changed", "old"))

    def test_deleted_folder(self):
        self.make("data/deep/a.csv", "AAA")
        self.python("import shutil; shutil.rmtree('data')")
        self.assertEqual(self.old("data\\deep\\a.csv"), ("removed", "AAA"))

    def test_rm(self):
        self.make("a.txt", "alone")
        self.run_command("rm a.txt", "y")
        self.assertEqual(self.old("a.txt"), ("removed", "alone"))
        self.make("data/deep/a.csv", "AAA")
        self.run_command("rm -r data", "y")
        self.assertEqual(self.old("data\\deep\\a.csv"), ("removed", "AAA"))

    def test_copied_over(self):
        self.make("a.txt", "old")
        self.make("b.txt", "new one")
        self.run_command("cp b.txt a.txt", "y")
        self.assertEqual(self.old("a.txt"), ("changed", "old"))
        self.assertEqual(len(self.last().entries), 1)

    def test_folder_copied_into_a_folder(self):
        self.make("from/x/a.txt", "new one")
        self.make("to/from/x/a.txt", "old")
        self.run_command("cp -r from to", "y")
        self.assertEqual(self.old("to\\from\\x\\a.txt"), ("changed", "old"))

    def test_vi(self):
        self.make("a.txt", "old\n")
        steps = len(self.app.changes.steps)
        self.run_command("vi a.txt")
        tab = self.terminal.active
        self.terminal.save_tab(tab)
        self.assertEqual(len(self.app.changes.steps), steps, "nothing was changed")
        tab.text.insert("1.0", "very ")
        self.terminal.save_tab(tab)
        self.assertEqual(self.old("a.txt"), ("changed", "old\r\n"))
        self.terminal.close_tab(tab, force=True)

    def test_too_big(self):
        with open(self.folder / "big.txt", "wb") as file:
            file.truncate(snapshots.BIGGEST + 1)
        self.python("open('big.txt', 'r+').write('x' * 9)")
        self.assertEqual(self.old("big.txt"), ("changed", None))


class Now(SnapshotTest):
    def test_what_it_says(self):
        for name in ("same.txt", "other.txt", "gone.txt", "name.txt"):
            self.make(name, "old " + name)
        self.python("for n in ('same', 'other', 'gone', 'name'): open(n + '.txt', 'a').write('+')")
        step = self.last()
        self.make("same.txt", "old same.txt")
        self.run_command("rm gone.txt", "y")
        self.run_command("mv name.txt new.txt")
        self.last()
        self.assertEqual([self.now(step, name) for name in
                          ("same.txt", "other.txt", "gone.txt", "name.txt")],
                         ["Same as now", "Different", "Gone", "Renamed to new.txt, and different"])

    def test_a_new_file_with_the_old_name(self):
        self.make("a.txt", "one")
        self.run_command("mv a.txt b.txt")
        step = self.last()
        self.make("a.txt", "another")
        self.assertEqual(self.now(step, "a.txt"), "Renamed to b.txt")

    def test_renamed_by_a_program(self):
        self.make("data/a.txt", "one")
        self.python("import os; os.rename('data', 'info')")
        self.assertEqual(self.now(self.last(), "data\\a.txt"), "Renamed to info\\a.txt")

    def test_folder_renamed_later(self):
        self.make("data/a.txt", "one")
        self.python("open('data/a.txt', 'w').write('two!')")
        step = self.last()
        self.run_command("mv data info")
        self.last()
        self.assertEqual(self.now(step, "data\\a.txt"), "Renamed to info\\a.txt, and different")


class Tab(SnapshotTest):
    def changed(self):
        """A step that changed a.txt and sub/b.txt."""
        self.make("a.txt", "port = 80\nuser = admin\nend\n")
        self.make("sub/b.txt", "bbb")
        self.python("open('a.txt', 'w').write('port = 80\\nuser = guest\\nend\\n');"
                    "open('sub/b.txt', 'w').write('other')")
        return self.last()

    def row(self, step, name):
        for number, entry in enumerate(step.entries):
            if step.shown(entry.path) == name:
                return f"{step.number}/{number}"
        raise AssertionError(name)

    def test_before_and_now(self):
        step = self.changed()
        view = self.view()
        self.pick(view, self.row(step, "a.txt"))
        before, now = view.texts
        self.assertEqual(before.get("1.0", "end-2c"), "port = 80\nuser = admin\nend")
        self.assertEqual(now.get("1.0", "end-2c"), "port = 80\nuser = guest\nend")
        self.assertEqual([str(place) for place in before.tag_ranges("old")], ["2.0", "3.0"])
        self.assertEqual([str(place) for place in now.tag_ranges("new")], ["2.0", "3.0"])
        self.assertIn("Different", view.titles[1]["text"])

    def test_copy_and_paste_replaces_nothing(self):
        step = self.changed()
        view = self.view()
        self.pick(view, self.row(step, "a.txt"))
        view.tree.focus_force()
        view.tree.event_generate("<Control-c>")
        self.wait_for(lambda: self.app.file_clipboard.paths, "the copy")
        self.app.paste_via_terminal()
        self.wait_for(self.terminal.is_free, "the paste")
        name = f"a (before step {step.number}).txt"
        self.assertIn("admin", (self.folder / name).read_text())
        self.assertIn("guest", (self.folder / "a.txt").read_text())
        (self.folder / "a.txt").unlink()
        self.app.paste_via_terminal()
        self.wait_for(self.terminal.is_free, "the paste")
        self.assertIn("admin", (self.folder / "a.txt").read_text())

    def test_other_files_are_still_called_copy(self):
        self.app.file_clipboard.put([self.make("a.txt", "one")], False)
        self.app.paste_via_terminal()
        self.wait_for(self.terminal.is_free, "the paste")
        self.assertEqual(self.names(), ["a - Copy.txt", "a.txt"])

    def test_whole_step_is_a_folder(self):
        step = self.changed()
        view = self.view()
        self.pick(view, str(step.number))
        view.copy()
        self.app.paste_via_terminal()
        self.wait_for(self.terminal.is_free, "the paste")
        folder = self.folder / f"before step {step.number}"
        self.assertEqual((folder / "sub/b.txt").read_text(), "bbb")
        self.assertIn("admin", (folder / "a.txt").read_text())

    def test_bookmark(self):
        step = self.changed()
        view = self.view()
        self.pick(view, str(step.number))
        view.toggle_bookmark()
        self.wait(0.3)
        self.assertIs(self.root.focus_get(), view.name)
        view.name.insert(0, "good one")
        view.name.event_generate("<Return>")
        self.wait(0.2)
        self.assertEqual(step.bookmark, "good one")
        self.make("c.txt")
        self.run_command("rm c.txt", "y")
        self.last()
        view.toggle_filter()
        self.assertEqual(view.tree.get_children(), (str(step.number),))
        self.assertIn("good one", view.tree.item(str(step.number), "text"))
        self.assertEqual(snapshots.Snapshots(self.kept.folder).steps[-2].bookmark, "good one")
        self.pick(view, str(step.number))
        view.toggle_bookmark()
        self.assertIsNone(step.bookmark)

    def test_not_text(self):
        (self.folder / "a.bin").write_bytes(b"\0\1\2")
        self.run_command("rm a.bin", "y")
        step = self.last()
        view = self.view()
        self.pick(view, self.row(step, "a.bin"))
        self.assertIn("Not text", view.texts[0].get("1.0", "end"))
        self.assertIn("not there any more", view.texts[1].get("1.0", "end"))


class FolderTest(SnapshotTest):

    def open(self, step):
        self.app.open_snapshot(step)
        self.wait(0.2)
        view = next(tab["frame"] for tab in self.app.result_tabs
                    if getattr(tab["frame"], "step", None) is step)
        return view

    def tearDown(self):
        """Close the snapshots with their terminals first, as a click on x does."""
        for tab in self.app.result_tabs:
            if isinstance(tab["frame"], snapshot_folder.FolderView):
                tab["frame"].leave()
        self.terminal = self.terminals.with_list()[0]
        super().tearDown()

    def states(self, view):
        return {view.tree.item(row, "text"): view.tree.set(row, "state")
                for row in view.tree.get_children()}

    def changed(self):
        """a.txt and sub/b.txt changed, gone.txt removed, new.txt made."""
        for name in ("a.txt", "sub/b.txt", "gone.txt", "same.txt"):
            self.make(name, "old " + name)
        self.python("import os; open('a.txt', 'w').write('now'); os.remove('gone.txt');"
                    "open('sub/b.txt', 'w').write('now'); open('new.txt', 'w').write('new')")
        return self.last()


class Folder(FolderTest):
    """The folder of a snapshot, in a tab of its own."""

    def test_before_and_after(self):
        view = self.open(self.changed())
        self.assertEqual(self.states(view), {"sub": "Changes inside", "a.txt": "Changed",
                                             "gone.txt": "Removed", "same.txt": ""})
        view.set_side(True)
        self.assertEqual(self.states(view), {"sub": "Changes inside", "a.txt": "Changed",
                                             "new.txt": "New", "same.txt": ""})
        self.assertIn("added", view.tree.item("new.txt", "tags"))
        view.go_to("sub")
        self.assertEqual(self.states(view), {"b.txt": "Changed"})
        view.go_up()
        self.assertEqual(view.tree.selection(), ("sub",))

    def test_opens_on_after_when_there_is_nothing_before(self):
        self.run_command("touch file1.txt")
        self.assertEqual(self.states(self.open(self.last())), {"file1.txt": "New"})

    def test_it_stays_as_it_was(self):
        """Also what later commands did to files this step did not touch."""
        step = self.changed()
        self.run_command("mv same.txt other.txt")
        self.python("open('other.txt', 'w').write('later')")
        self.run_command("rm other.txt", "y")
        self.run_command("rm -r sub", "y")
        self.last()
        view = self.open(step)
        self.assertEqual(self.states(view), {"sub": "Changes inside", "a.txt": "Changed",
                                             "gone.txt": "Removed", "same.txt": ""})
        self.assertEqual({name: view.old.read(name) for name in
                          ("a.txt", "same.txt", "gone.txt", "sub\\b.txt")},
                         {"a.txt": b"old a.txt", "same.txt": b"old same.txt",
                          "gone.txt": b"old gone.txt", "sub\\b.txt": b"old sub/b.txt"})
        view.set_side(True)
        self.assertEqual(view.old.read("sub\\b.txt"), b"now")

    def test_own_commands_know_what_was_there(self):
        self.make("a.txt", "one")
        self.make("b.txt", "two")
        self.make("data/deep/c.txt", "three")
        self.run_command("mv a.txt b.txt", "y")
        moved = self.last()
        self.run_command("rm -r data", "y")
        removed = self.last()
        before, after = (self.kept.read_tree(name) for name in (moved.before, moved.after))
        self.assertEqual(sorted(before), ["a.txt", "b.txt", "data", "data\\deep",
                                          "data\\deep\\c.txt"])
        self.assertEqual(sorted(after), ["b.txt", "data", "data\\deep", "data\\deep\\c.txt"])
        view = self.open(moved)
        self.assertEqual((view.old.read("a.txt"), view.old.read("b.txt")), (b"one", b"two"))
        view = self.open(removed)
        view.go_to("data\\deep")
        self.assertEqual(self.states(view), {"c.txt": "Removed"})
        self.assertEqual(view.old.read("data\\deep\\c.txt"), b"three")

    def test_changed_outside_is_not_shown_as_old(self):
        step = self.changed()
        time.sleep(0.02)
        self.make("same.txt", "edited in another program")
        view = self.open(step)
        self.assertEqual(self.states(view)["same.txt"], "Not kept")
        self.assertIsNone(view.old.read("same.txt"))

    def test_compare(self):
        view = self.open(self.changed())
        self.pick(view, "a.txt")
        before, now = view.compare.texts
        self.assertEqual((before.get("1.0", "end-2c"), now.get("1.0", "end-2c")),
                         ("old a.txt", "now"))

    def test_out_of_it(self):
        step = self.changed()
        view = self.open(step)
        out = view.dragged("a.txt")
        self.app.bring_here([out], cut=False, folder=self.folder)
        self.wait_for(self.terminal.is_free, "cp")
        name = f"a (before step {step.number}).txt"
        self.assertEqual((self.folder / name).read_text(), "old a.txt")
        self.assertEqual((self.folder / "a.txt").read_text(), "now")
        self.pick(view, "gone.txt", "sub")
        view.copy()
        self.app.paste_via_terminal()
        self.wait_for(self.terminal.is_free, "the paste")
        self.assertEqual((self.folder / "gone.txt").read_text(), "old gone.txt")
        name = f"sub (before step {step.number})"
        self.assertEqual((self.folder / name / "b.txt").read_text(), "old sub/b.txt")

    def test_where_it_can_be_dropped(self):
        """Anywhere in the file list; a file of the present needs a folder."""
        (self.folder / "sub").mkdir()
        path = self.make("a.txt")
        self.app.load_directory(self.folder)
        drag = MoveDrag.__new__(MoveDrag)
        drag.app, drag.copy = self.app, True
        for row, folder in (("", self.folder), (str(path), self.folder),
                            (str(self.folder / "sub"), self.folder / "sub")):
            self.assertEqual(drag.folder_of(self.app.tree, row), folder)
        drag.copy = False
        self.assertEqual(drag.folder_of(self.app.tree, str(path)), path)


class Copy(FolderTest):
    """A terminal in a copy of a snapshot."""

    def work_in(self, view):
        view.open_terminal()
        self.wait_for(lambda: view.pane is not None, "the terminal in the copy")
        self.assertEqual(view.pane.cwd, view.work.folder)
        self.assertEqual(self.app.current_path, self.folder, "the file list stays")
        self.terminal = view.pane
        return view.work.folder

    def test_work_in_it_and_save(self):
        step = self.changed()
        steps = len(self.kept.steps)
        view = self.open(step)
        folder = self.work_in(view)
        self.assertEqual((folder / "gone.txt").read_text(), "old gone.txt")
        self.assertFalse(view.unsaved())
        self.run_command("mv gone.txt found.txt")
        self.run_command("rm sub/b.txt", "y")
        (folder / "a.txt").write_text("my own", encoding="utf-8")
        view.look()
        self.assertTrue(view.unsaved())
        self.assertEqual(self.states(view)["a.txt"], "Changed")
        self.assertEqual((self.folder / "a.txt").read_text(), "now", "the real one")

        view.name.insert(0, "my: version")
        view.save()
        self.assertTrue(self.kept.wait())
        self.assertEqual(self.kept.problem, "")
        self.assertFalse(view.unsaved())
        self.assertEqual(len(self.kept.steps), steps + 1, "only the saved one is new")
        saved = self.kept.steps[-1]
        self.assertEqual((saved.bookmark, saved.line, saved.number < 0),
                         ("my: version", f"from step {step.number}", True))
        self.assertEqual({(saved.shown(entry.path), entry.kind) for entry in saved.entries},
                         {("a.txt", "changed"), ("gone.txt", "moved"), ("sub\\b.txt", "removed")})
        # Everything it needs is in it, also after project8 was closed
        again = snapshots.Snapshots(self.kept.folder)
        mine = next(one for one in again.steps if one.number == saved.number)
        for name in ("a.txt", "same.txt"):
            (self.folder / name).unlink()
        after = snapshot_folder.OldFolder(again, mine, True)
        self.assertEqual({name: after.read(name) for name in after.files if name != "sub"},
                         {"a.txt": b"my own", "found.txt": b"old gone.txt",
                          "same.txt": b"old same.txt"})
        before = snapshot_folder.OldFolder(again, mine, False)
        self.assertEqual(before.read("sub\\b.txt"), b"old sub/b.txt")
        self.assertEqual(self.app.changes.snapshots.last_number(), step.number)

    def test_its_terminal_goes_with_its_tab(self):
        view = self.open(self.changed())
        folder = self.work_in(view)
        self.run_command("cd sub")
        self.assertEqual((view.at, self.app.current_path), ("sub", self.folder))
        self.run_command("touch here.txt")
        self.assertIn("here.txt", self.states(view))
        self.assertFalse((self.folder / "sub" / "here.txt").exists())
        view.go_up()                                  # and the other way round
        self.wait_for(self.terminal.is_free, "cd ..")
        self.assertEqual((view.at, self.terminal.cwd), ("", folder))
        self.run_command(f'cd "{self.folder}"')
        self.assertEqual((self.terminal.cwd, view.at), (self.folder, ""))
        self.assertIn("You left the snapshot", self.output())
        self.run_command("cd")
        self.assertEqual(self.terminal.cwd, folder)
        self.run_command("ls *.txt")
        self.assertIn("match", view.tree.item("a.txt", "tags"))

        # What the window does is still for the real folder
        self.app.visit(self.folder / "sub")
        self.wait_for(lambda: self.app.current_path == self.folder / "sub", "the file list")
        self.assertEqual(self.terminal.cwd, folder)
        self.assertIs(self.terminals.active, self.terminal)

    def test_rm_alone_takes_what_is_selected_in_the_snapshot(self):
        """Never what is selected in the file list."""
        view = self.open(self.changed())
        folder = self.work_in(view)
        self.app.tree.selection_set(str(self.folder / "same.txt"))
        self.app.set_sel_source(self.app.tree)
        self.run_command("rm")
        self.assertIsNone(self.terminal.pending_answer)
        self.assertTrue((self.folder / "same.txt").exists())
        view.tree.selection_set("a.txt")
        self.run_command("rm", "y")
        self.assertFalse((folder / "a.txt").exists())
        self.assertTrue((self.folder / "a.txt").exists())
        self.assertTrue((self.folder / "same.txt").exists())

    def test_moving_out_of_it(self):
        """It is a new file for your real folder, and revert knows that."""
        view = self.open(self.changed())
        folder = self.work_in(view)
        self.run_command(f'mv gone.txt "{self.folder}"')
        step = self.last()
        self.assertEqual((self.folder / "gone.txt").read_text(), "old gone.txt")
        self.assertEqual(step.folder, self.folder)
        self.assertEqual([(entry.kind, entry.path) for entry in step.entries],
                         [("added", self.folder / "gone.txt")])
        self.assertTrue(view.unsaved())
        self.assertFalse((folder / "gone.txt").exists())
        self.run_command(f'cd "{self.folder}"')
        self.run_command("rm same.txt", "y")
        self.assertEqual(self.last().folder, self.folder)

    def test_moving_a_real_file_into_it(self):
        """Closing the snapshot must not delete it for good."""
        self.make("mine/deep.txt", "mine too")
        view = self.open(self.changed())
        folder = self.work_in(view)
        self.run_command(f'mv "{self.folder / "same.txt"}" mine.txt')
        self.run_command(f'mv "{self.folder / "mine"}" sub')
        self.run_command("touch made.txt")
        view.leave()
        self.terminal = self.terminals.with_list()[0]
        self.app.close_result_tab(self.app.active_result)
        self.wait_for(lambda: not folder.exists(), "the copy to go away")
        self.assertEqual((self.folder / "mine.txt").read_text(), "old same.txt")
        self.assertEqual((self.folder / "mine" / "deep.txt").read_text(), "mine too")
        self.assertFalse((self.folder / "made.txt").exists())

    def test_a_second_window_leaves_it_alone(self):
        view = self.open(self.changed())
        folder = self.work_in(view)
        snapshots.Snapshots(self.kept.folder)
        self.assertEqual((folder / "gone.txt").read_text(), "old gone.txt")

    def test_compare_command(self):
        view = self.open(self.changed())
        folder = self.work_in(view)
        steps = len(self.app.changes.steps)
        self.run_command("compare")
        self.assertIn("Nothing changed", self.output())
        self.run_command("mv gone.txt found.txt")
        self.run_command("rm same.txt", "y")
        self.run_command("mkdir made")
        self.run_command("touch made/x.txt")
        (folder / "a.txt").write_text("my own", encoding="utf-8")
        self.app.open_changes()                       # another tab in front
        self.run_command("compare")
        self.assertIs(self.app.active_result["frame"], view)
        printed = [line.split(maxsplit=1) for line in self.output().splitlines()
                   if line.startswith("  ")]
        for line in (["Changed", "a.txt"], ["Removed", "same.txt"], ["New", "made"],
                     ["Renamed", "gone.txt -> found.txt"]):
            self.assertIn(line, printed)
        self.assertNotIn(["New", "made\\x.txt"], printed)
        self.assertEqual({name: view.tree.item(name, "tags")[0] for name in
                          ("a.txt", "same.txt", "found.txt", "made")},
                         {"a.txt": "changed", "same.txt": "removed", "found.txt": "moved",
                          "made": "added"})
        self.run_command("compare a.txt")
        self.wait(0.1)
        before, now = view.compare.texts
        self.assertEqual((before.get("1.0", "end-2c"), now.get("1.0", "end-2c")),
                         ("old a.txt", "my own"))
        self.assertEqual(len(self.app.changes.steps), steps, "none of it is a real step")

    def test_not_in_its_terminal(self):
        view = self.open(self.changed())
        self.work_in(view)
        tabs = len(self.app.result_tabs)
        for line in ("changes", "snapshots", "revert", "revert 1"):
            self.run_command(line)
            self.assertIn("not in a snapshot", self.output(), line)
        self.assertEqual(len(self.app.result_tabs), tabs)
        self.assertIsNone(self.app.reverting)

    def test_compare_elsewhere(self):
        self.run_command("compare")
        self.assertIn("works in the terminal of a snapshot", self.output())

    def test_closing(self):
        view = self.open(self.changed())
        real = self.terminal
        folder = self.work_in(view)
        self.terminal = real
        (folder / "a.txt").write_text("my own", encoding="utf-8")
        asked, answers = [], [False, True]
        box = snapshot_folder.messagebox
        self.addCleanup(setattr, snapshot_folder, "messagebox", box)
        snapshot_folder.messagebox = type("Box", (), {
            "askyesno": staticmethod(lambda *a, **k: asked.append(a) or answers.pop(0))})
        tab = next(tab for tab in self.app.result_tabs if tab["frame"] is view)
        self.app.ask_to_close(tab)
        self.assertIn(tab, self.app.result_tabs)
        self.app.ask_to_close(tab)
        self.assertNotIn(tab, self.app.result_tabs)
        self.assertEqual(len(asked), 2)
        self.assertNotIn(view.pane, self.terminals.items)
        self.assertFalse(self.app.current_path.is_relative_to(folder))
        self.wait_for(lambda: not folder.exists(), "the copy to go away")

    def test_from_the_list(self):
        step = self.changed()
        view = self.view()
        self.pick(view, str(step.number))
        view.open_folder()
        self.assertIsInstance(self.app.active_result["frame"], snapshot_folder.FolderView)


class OnTheDisk(unittest.TestCase):
    """Without the window: what stays, and for how long."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=HOME))
        self.kept = snapshots.Snapshots(self.folder)
        self.addCleanup(self.kept.close)

    def save(self, number, data):
        old = snapshots.Content(data)
        self.kept.save(Step(number, f"command {number}", self.folder,
                            [Change("changed", self.folder / "a", old=old)]), None, None)
        self.assertTrue(self.kept.wait())
        self.assertEqual(self.kept.problem, "")

    def limit(self, name, value):
        self.addCleanup(setattr, snapshots, name, getattr(snapshots, name))
        setattr(snapshots, name, value)

    def stored(self):
        return len(list((self.folder / "content").iterdir()))

    def test_only_the_last_ones_and_bookmarks(self):
        self.limit("STEPS", 3)
        self.save(1, b"one")
        self.kept.set_bookmark(self.kept.steps[0], "")
        for number in range(2, 8):
            self.save(number, b"content %d" % number)
        again = snapshots.Snapshots(self.folder)
        self.assertEqual([step.number for step in again.steps], [1, 5, 6, 7])
        self.assertEqual(again.read(again.steps[0].entries[0]), b"one")
        self.assertEqual(self.stored(), 4)

    def test_same_content_is_kept_once(self):
        for number in range(1, 4):
            self.save(number, b"the same")
        self.assertEqual(self.stored(), 1)

    def test_text_takes_less_space(self):
        self.save(1, b"print('hello')\n" * 1000)
        self.assertLess(self.kept.space(), 1000)
        self.assertEqual(self.kept.read(self.kept.steps[0].entries[0]), b"print('hello')\n" * 1000)

    def test_full(self):
        self.limit("ALL", 100)
        for number in range(1, 5):
            self.save(number, bytes(range(number, number + 45)))
        self.assertEqual([step.number for step in self.kept.steps], [3, 4])

    def test_damaged_files_do_not_stop_it(self):
        self.save(1, b"one")
        self.save(2, b"two")
        (self.folder / "steps" / "1.json").write_text("{", encoding="utf-8")
        for file in (self.folder / "content").iterdir():
            file.write_bytes(b"something else")
        again = snapshots.Snapshots(self.folder)
        self.assertEqual([step.number for step in again.steps], [2])
        self.assertIsNone(again.read(again.steps[0].entries[0]))

    def test_steps_of_the_first_version(self):
        """They have no list of the folder, and must still load."""
        self.save(1, b"one")
        file = self.folder / "steps" / "1.json"
        data = json.loads(file.read_text(encoding="utf-8"))
        for name in ("before", "after", "holds"):
            del data[name]
        for entry in data["entries"]:
            del entry["time"]
        file.write_text(json.dumps(data), encoding="utf-8")
        again = snapshots.Snapshots(self.folder)
        self.assertEqual(again.read(again.steps[0].entries[0]), b"one")
        self.assertIsNone(again.steps[0].after)

    def test_reading_stops_in_time(self):
        self.limit("READ_SECONDS", 0)
        seen = type("Seen", (), {"readable": True, "look": (3, 0)})()
        started = time.monotonic()
        self.assertEqual(snapshots.Memory().read({str(self.folder / str(i)): seen
                                                  for i in range(2000)}), {})
        self.assertLess(time.monotonic() - started, 1)


class InLinux(LinuxTest):
    def test_linux_commands(self):
        path = self.make("a.txt", "old")
        steps = len(self.app.changes.steps)
        self.type_line("sed -i s/old/new/ a.txt")
        self.wait_for(lambda: len(self.app.changes.steps) > steps, "the end of sed")
        self.assertEqual(path.read_text(), "new")
        kept = self.app.changes.snapshots
        self.assertTrue(kept.wait())
        entry = kept.steps[-1].entries[0]
        self.assertEqual((entry.kind, kept.read(entry)), ("changed", b"old"))
        self.type_line("snapshots")
        self.wait_for(lambda: self.app.tab_of(snapshot_tab.SnapshotView), "the Snapshots tab")

    def test_a_linux_terminal_in_a_snapshot(self):
        self.make("a.txt", "old")
        self.type_line("rm a.txt")
        self.wait_for(lambda: self.app.changes.steps and not self.app.changes.open
                      and not (self.folder / "a.txt").exists(), "rm")
        kept = self.app.changes.snapshots
        self.assertTrue(kept.wait())
        self.app.open_snapshot(kept.steps[-1])
        view = self.app.active_result["frame"]
        self.addCleanup(view.leave)
        view.open_terminal()
        self.wait_for(lambda: view.pane is not None and view.pane.at_prompt, "Linux there", 60)
        view.pane.type("cat a.txt > b.txt\r")
        self.wait_for(lambda: (view.work.folder / "b.txt").exists(), "b.txt")
        self.wait_for(lambda: view.pane.at_prompt, "the prompt")
        self.wait_for(lambda: "b.txt" in view.rows, "b.txt in the tab")
        self.assertEqual(self.app.current_path, self.folder)
        for line, said in (("compare", "New"), ("changes", "not in a snapshot"),
                           ("snapshots", "not in a snapshot"), ("revert", "not in a snapshot")):
            view.pane.type(f"clear; {line}\r")
            self.wait_for(lambda: said in view.pane.text.get("1.0", "end")
                          and view.pane.at_prompt, line)


if __name__ == "__main__":
    unittest.main()
