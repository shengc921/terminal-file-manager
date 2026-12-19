"""Copy and paste files between project8 and Windows.

PowerShell plays the other program: it uses Windows' own copy and paste, the
same as File Explorer. Your clipboard is put back at the end if it held text
or files; with something else on it, such as a picture, these tests are skipped."""

import ctypes
import subprocess
import tkinter as tk
import unittest

from helper import AppTest

# Puts a file on the clipboard as Cut does: 2 = move
CUT = """
Add-Type -AssemblyName System.Windows.Forms
$data = New-Object Windows.Forms.DataObject
$files = New-Object Collections.Specialized.StringCollection
[void]$files.Add('{path}')
$data.SetFileDropList($files)
$data.SetData('Preferred DropEffect', [IO.MemoryStream][byte[]](2, 0, 0, 0))
[Windows.Forms.Clipboard]::SetDataObject($data, $true)
"""
PASTE = """
(New-Object -ComObject Shell.Application).NameSpace('{folder}').Self.InvokeVerb('Paste')
Start-Sleep -Seconds 2
"""


class Clipboard(AppTest):
    def setUp(self):
        super().setUp()
        self.clipboard = self.app.file_clipboard
        self.clipboard.look()
        files, was_cut = list(self.clipboard.paths), self.clipboard.is_cut
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            text = ""
        if not files and not text and self.holds_something():
            self.skipTest("your clipboard holds something these tests can't put back")
        self.addCleanup(self.put_back, files, was_cut, text)
        self.make("from/a b.txt", "hello")
        (self.folder / "to").mkdir()

    def put_back(self, files, was_cut, text):
        self.clipboard.clear()
        if files:
            self.clipboard.put(files, was_cut)
        elif text:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.root.update()

    @staticmethod
    def holds_something():
        user32 = ctypes.windll.user32
        if not user32.OpenClipboard(None):
            return True                              # can't tell, so better not
        kind, kinds = 0, set()
        while kind := user32.EnumClipboardFormats(kind):
            kinds.add(kind)
        user32.CloseClipboard()
        return bool(kinds - {16})                    # 16: the language of a text, no data

    def powershell(self, script):
        job = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-Command", script],
                               stdout=subprocess.PIPE, text=True,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        self.wait_for(lambda: job.poll() is not None, "PowerShell", 30)
        return job.communicate()[0]

    def copy_here(self, mode):
        self.run_command("cd from")
        self.select("a b.txt")
        self.app.put_on_clipboard(mode)

    def paste_here(self):
        self.run_command(f'cd "{self.folder / "to"}"')
        self.app.paste_via_terminal()
        self.wait_for(self.terminal.is_free, "cp or mv")

    def test_copy_here_paste_in_windows(self):
        self.copy_here("copy")
        self.powershell(PASTE.format(folder=self.folder / "to"))
        self.assertEqual(self.names(self.folder / "to"), ["a b.txt"])
        self.assertEqual(self.names(self.folder / "from"), ["a b.txt"])

    def test_cut_here_paste_in_windows(self):
        self.copy_here("cut")
        self.powershell(PASTE.format(folder=self.folder / "to"))
        self.assertEqual(self.names(self.folder / "to"), ["a b.txt"])
        self.assertEqual(self.names(self.folder / "from"), [])

    def test_copy_in_windows_paste_here(self):
        self.powershell(f"Set-Clipboard -LiteralPath '{self.folder / 'from/a b.txt'}'")
        self.paste_here()
        self.assertEqual(self.names(self.folder / "to"), ["a b.txt"])
        self.assertEqual(self.names(self.folder / "from"), ["a b.txt"])

    def test_cut_in_windows_paste_here(self):
        self.powershell(CUT.format(path=self.folder / "from" / "a b.txt"))
        self.assertEqual(self.app.clipboard_mode, "cut")
        self.paste_here()
        self.assertEqual(self.names(self.folder / "to"), ["a b.txt"])
        self.assertEqual(self.names(self.folder / "from"), [])
        self.assertEqual(self.app.clipboard, [], "a cut can be pasted only once")

    def test_copying_text_replaces_the_files(self):
        self.copy_here("cut")
        self.powershell("Set-Clipboard 'some text'")
        self.assertEqual(self.app.clipboard, [])
        self.app.update_toolbar()
        self.assertFalse(self.app.cut_shown, "the cut file must not stay gray")

    def test_copying_text_many_times(self):
        """Other programs look at the clipboard too, and can be in the way."""
        self.copy_here("copy")
        text = self.terminal.output_tab.text
        text.insert("end", "some text")
        text.tag_add("sel", "end-5c", "end-1c")
        for _ in range(100):
            self.clipboard.put([self.folder / "from"], False)
            self.app.copy_text(text)
            self.assertEqual(self.app.clipboard, [])


if __name__ == "__main__":
    unittest.main()
