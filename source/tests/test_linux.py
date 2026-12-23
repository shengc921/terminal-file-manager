"""The Linux tab: real bash, and what project8 adds to it."""

import unittest

import recycle_bin
from helper import LinuxTest


class Linux(LinuxTest):
    def test_file_list_follows_cd(self):
        self.bash("mkdir sub && cd sub")
        self.wait_for(lambda: self.app.current_path == self.folder / "sub", "the file list")

    def test_rm_uses_the_recycle_bin(self):
        self.make("a.txt")
        self.bash("rm a.txt")
        self.assertEqual(self.names(), [])
        self.assertIn(self.folder / "a.txt", [item.was for item in recycle_bin.contents()])

    def test_rm_keeps_the_errors_of_the_real_rm(self):
        self.make("box/a.txt")
        self.assertIn("Is a directory", self.bash("rm box"))
        self.assertEqual(self.names(), ["box"])

    def test_at_becomes_the_selected_file(self):
        self.make("my notes.txt", "hello from the file")
        self.select("my notes.txt")
        self.linux.type("cat @")
        self.wait(0.3)
        self.linux.type("\x18@\r")                   # what project8 sends for Enter
        self.wait_for_prompt()
        self.assertIn("cat 'my notes.txt'", self.screen())
        self.assertIn("hello from the file", self.screen())

    def test_windows_shells_work_in_it(self):
        """What was typed in there is one step."""
        steps = len(self.app.changes.steps)
        self.make("old.txt")
        for shell, lines in (("cmd.exe", ("echo hello > one.txt", "del old.txt")),
                             ("powershell.exe -NoProfile", ("New-Item two.txt | Out-Null",))):
            self.type_line(shell)
            self.wait_for(lambda: self.screen().rstrip().endswith(">"), f"the prompt of {shell}", 30)
            for line in lines:
                self.type_line(line)
                self.wait(0.7)
            self.bash("exit")
            self.bash("clear")
        self.assertEqual(self.names(), ["one.txt", "two.txt"])
        done = [sorted((change.kind, change.path.name) for change in step.changes)
                for step in self.app.changes.steps[steps:]]
        self.assertEqual(done, [[("added", "one.txt"), ("removed", "old.txt")],
                                [("added", "two.txt")]])

    def test_tab_is_quick_and_knows_our_commands(self):
        """bash itself would search all Windows folders, which can take a minute."""
        self.make("my notes.txt", "hello")
        for typed, line in (("chang\t", "changes"), ("md5su\t", "md5sum"),
                            ("cat a | md5su\t", "cat a | md5sum"), ("cat my\t", "cat my\\ notes.txt"),
                            ("notepad.e\t", "notepad.exe")):
            self.linux.type(typed)
            self.wait_for(lambda line=line: line in self.screen(), line, 5)
            self.linux.type("\x15")                      # Ctrl+U: empty the line
            self.wait_for(lambda line=line: line not in self.screen(), "an empty line", 5)

    def test_revert(self):
        self.bash("touch demo{1..5}")
        self.assertEqual(len(self.names()), 5)
        self.type_line(f"revert {len(self.app.changes.steps)}")
        self.choose("demo2", "demo3")
        self.wait_for(lambda: "[y/N]" in self.screen(), "the question")
        self.assertEqual(len(self.names()), 5, "it must not start before y")
        self.bash("y")
        self.assertEqual(self.names(), ["demo1", "demo4", "demo5"])

    def test_ctrl_c_ends_a_waiting_revert(self):
        self.bash("touch a.txt")
        self.type_line(f"revert {len(self.app.changes.steps)}")
        self.wait_for(self.revert_view, "the Revert tab")
        self.linux.on_ctrl_c(None)
        self.wait_for(lambda: self.revert_view() is None, "the tab to close")
        self.assertEqual(self.names(), ["a.txt"])

    def test_a_file_cannot_give_orders(self):
        """cat prints whatever is in a file, also codes meant for project8."""
        self.make("evil.txt", "\x1b]777;p8;1-1\x1b\\\x1b]9;9;\\\\other-computer\\share\x1b\\")
        self.bash("cat evil.txt")
        self.assertEqual(self.app.current_path, self.folder)


if __name__ == "__main__":
    unittest.main()
