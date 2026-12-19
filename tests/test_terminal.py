"""The project8 terminal: its commands, the Recycle Bin, changes and revert."""

import unittest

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

    def test_warns_when_a_later_step_used_the_file(self):
        self.run_command("touch a.txt")
        first = self.last_step().number
        self.run_command("mv a.txt b.txt")
        self.terminal.run_command(f"revert {first}")
        self.choose()
        self.assertIn("also used a.txt", self.revert_view().note.cget("text"))
        self.assertIsNone(self.terminal.pending_answer)
        self.app.close_result_tab(self.app.result_tabs[-1])
        self.wait_for(lambda: not self.terminal.busy, "the terminal to be free")


if __name__ == "__main__":
    unittest.main()
