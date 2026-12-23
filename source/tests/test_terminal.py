"""The project8 terminal: its commands, the Recycle Bin, changes and revert."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import recycle_bin
import wsl_bridge
from completion import PROGRAMS
from helper import AppTest


class Commands(AppTest):
    def test_cd_moves_the_file_list(self):
        self.make("sub/a.txt")
        self.run_command("cd sub")
        self.assertEqual(self.app.current_path, self.folder / "sub")

    def test_make_copy_move(self):
        self.run_command("mkdir box")
        self.run_command("touch a.txt")
        self.run_command("cp a.txt box")
        self.run_command("mv a.txt b.txt")
        self.assertEqual(self.names(), ["b.txt", "box"])
        self.assertEqual(self.names(self.folder / "box"), ["a.txt"])

    def test_at_stands_for_the_selected_files(self):
        self.make("my notes.txt")
        self.make("other.txt")
        self.run_command("mkdir box")
        self.select("my notes.txt")
        self.run_command("cp @ box")
        self.assertEqual(self.names(self.folder / "box"), ["my notes.txt"])

    def test_grep_finds_text_in_files(self):
        self.make("deep/in/here.txt", "the flag{1} is here")
        self.run_command("grep -r flag .")
        self.assertIn("flag{1}", self.output())

    def test_zip_and_unzip(self):
        self.make("a.txt", "hello")
        self.run_command("zip a.zip a.txt")
        self.run_command("unzip a.zip out")
        self.assertEqual((self.folder / "out/a.txt").read_text(), "hello")


class Tab(AppTest):
    def tab(self, typed):
        """What the line is after typing this and pressing Tab."""
        self.terminal.replace_input(typed)
        self.terminal.on_tab(None)
        line = self.terminal.text.get("input_start", "end-1c")
        self.terminal.replace_input("")
        return line

    def test_commands(self):
        PROGRAMS.load()
        self.wait_for(lambda: not PROGRAMS.thread.is_alive(), "the list of programs", 60)
        self.assertEqual(self.tab("histo"), "history ")             # ours
        self.assertEqual(self.tab("ipconf"), "ipconfig ")           # of Windows
        self.assertEqual(self.tab("cat a.txt | finds"), "cat a.txt | findstr ")
        self.assertEqual(self.tab("git sta"), "git sta")            # stash or status
        self.assertIn("stash\nstatus\n", self.output())
        self.assertEqual(self.tab("web cy"), "web cyberchef ")

    def test_files(self):
        self.make("history of rome.txt")
        (self.folder / "holiday").mkdir()
        self.make("holiday.txt")
        self.assertEqual(self.tab("cat hist"), 'cat "history of rome.txt"')
        self.assertEqual(self.tab("cd h"), "cd holiday\\")          # only folders
        self.assertEqual(self.tab("cat HOL"), "cat holiday")
        self.assertEqual(self.tab("cat nothing"), "cat nothing")


class NewTerminal(AppTest):
    def test_plus_opens_linux_if_there_is_one(self):
        real = wsl_bridge.wsl_available
        self.addCleanup(setattr, wsl_bridge, "wsl_available", real)
        self.addCleanup(self.terminals.__dict__.pop, "open", None)
        opened = []
        self.terminals.open = opened.append
        for linux in (True, False):
            wsl_bridge.wsl_available = lambda linux=linux: linux
            self.terminals.new()
        self.assertEqual(opened, [True, False])


class RecycleBin(AppTest):
    def test_rm_asks_first(self):
        self.make("a.txt")
        self.run_command("rm a.txt", "n")
        self.assertEqual(self.names(), ["a.txt"])
        self.run_command("rm a.txt", "y")
        self.assertEqual(self.names(), [])

    def test_restore_brings_it_back(self):
        self.make("only for this test.txt", "precious")
        self.run_command('rm "only for this test.txt"', "y")
        self.run_command('restore "only for this test.txt"')
        self.assertEqual((self.folder / "only for this test.txt").read_text(), "precious")

    def test_restore_while_the_day_folder_is_in_use(self):
        """What could not be cleaned up is no reason to say that restore failed."""
        with tempfile.TemporaryDirectory() as place:
            day = Path(place, "2026-01-02")
            day.mkdir()
            (day / recycle_bin.LIST).touch()
            (day / "a.txt").write_text("precious")
            folder = SimpleNamespace(content=day, was=day, record=Path(place, "record"))
            folder.record.touch()
            item = recycle_bin.InDay(folder, day / "a.txt", self.folder / "a.txt", None)
            real = Path.unlink
            self.addCleanup(setattr, Path, "unlink", real)

            def in_use(path, missing_ok=False):
                raise PermissionError(32, "in use", str(path))
            Path.unlink = in_use
            item.restore(self.app.free_name)
            Path.unlink = real
            self.assertEqual((self.folder / "a.txt").read_text(), "precious")
            self.assertTrue(folder.record.exists())


class Revert(AppTest):
    def last_step(self):
        return self.app.changes.steps[-1]

    def revert(self, *names, answer="y"):
        self.terminal.run_command(f"revert {self.last_step().number}")
        self.choose(*names)
        self.wait_for(lambda: self.terminal.pending_answer, "the question")
        self.type_answer(answer)

    def test_takes_back_what_a_script_did(self):
        """project8 knows nothing about this script: it compares the folder."""
        self.make("data/a.csv", "AAA")
        self.make("clean.py", "import shutil; shutil.rmtree('data'); open('new.txt', 'w')")
        self.run_command("python clean.py")
        self.assertEqual(self.names(), ["clean.py", "new.txt"])
        self.revert()
        self.assertEqual(self.names(), ["clean.py", "data"])
        self.assertEqual((self.folder / "data/a.csv").read_text(), "AAA")

    def test_only_the_chosen_file(self):
        self.run_command("touch a.txt b.txt")
        self.revert("a.txt")
        self.assertEqual(self.names(), ["b.txt"])

    def test_no_means_no(self):
        self.run_command("touch a.txt")
        self.revert(answer="n")
        self.assertEqual(self.names(), ["a.txt"])

    def test_a_revert_can_be_reverted(self):
        self.run_command("touch a.txt")
        self.revert()
        self.revert()
        self.assertEqual(self.names(), ["a.txt"])

    def test_contents_are_not_taken_back(self):
        """Only files that came or went can be taken back, as the README says."""
        self.make("a.txt", "old")
        self.run_command("python -c \"open('a.txt', 'w').write('new text')\"")
        self.assertEqual([change.kind for change in self.last_step().changes], ["changed"])
        self.assertEqual(self.app.changes.can_revert([self.last_step().number]), [])

    def test_later_steps_on_the_same_file_go_back_too(self):
        """One revert is enough, also when many steps rely on each other."""
        self.run_command("touch a.txt")
        first = self.last_step().number
        self.run_command("touch other.txt")
        self.run_command("mv a.txt b.txt")
        self.run_command("rm b.txt", "y")
        self.terminal.run_command(f"revert {first}")
        self.wait_for(self.revert_view, "the Revert tab")
        view = self.revert_view()
        view.tree.selection_set(str(first))          # only that step
        self.wait(0.2)
        self.assertIn("2 later on the same files", view.note.cget("text"))
        view.go()
        self.wait_for(lambda: self.terminal.pending_answer, "the question")
        self.assertEqual(len(view.tree.selection()), 3, "what goes back must be shown")
        self.assertFalse(view.button.enabled, "it can't be clicked twice")
        self.assertIn(f"Steps {first + 2}, {first + 3} used the same files later", self.output())
        self.type_answer("y")
        self.assertEqual(self.names(), ["other.txt"], "only the steps that belong together")

    def test_folders_that_rely_on_each_other(self):
        self.run_command("mkdir one")
        first = self.last_step().number
        for line in ("touch one/a.txt", "mv one two", "touch two/b.txt", "mkdir two/deep",
                     "mv two/b.txt two/deep", "mv two three"):
            self.run_command(line)
        self.terminal.run_command(f"revert {first}")
        self.choose()
        self.wait_for(lambda: self.terminal.pending_answer, "the question")
        self.type_answer("y")
        self.assertEqual(self.names(), [])
        self.revert()                                # and all of it back again
        self.assertEqual(self.names(), ["three"])
        self.assertEqual(self.names(self.folder / "three/deep"), ["b.txt"])
        self.assertEqual(self.names(self.folder / "three"), ["a.txt", "deep"])


if __name__ == "__main__":
    unittest.main()
