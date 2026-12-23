"""Puts all source code into one file to read or share: project8-source.md."""

import ast
import re
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent
TARGET = SOURCE.parent / "project8-source.md"

GROUPS = [
    ("Start here", [
        "GUI-interface.py", "cli_interface.py", "unix_commands.py"]),
    ("Real terminal", [
        "real_terminal.py", "screen.py", "console.py", "terminal_tabs.py", "linux_start.sh",
        "wsl_bridge.py", "running.py", "ports.py", "completion.py"]),
    ("Undo and Recycle Bin", [
        "changes.py", "revert.py", "snapshots.py", "snapshot_tab.py", "old_folder.py", "snapshot_folder.py",
        "recycle_bin.py"]),
    ("Clipboard and dragging", [
        "file_clipboard.py", "file_drag.py", "move_drag.py", "com.py"]),
    ("Other programs in tabs", [
        "app_tab.py", "app_windows.py", "websites.py"]),
    ("Window and look", [
        "gui_chrome.py", "address_bar.py", "theme.py", "shell_icons.py"]),
    ("Small helpers", [
        "zip_tool.py", "one_window.py", "admin.py"]),
    ("Making project8.exe", [
        "build/launcher.c", "build/build.py", "build/one_file.py", "build/project8.rc",
        "build/project8.manifest", "install.ps1"]),
    ("Tests", [
        "tests/run.py", "tests/helper.py", "tests/test_screen.py", "tests/test_terminal.py",
        "tests/test_linux.py", "tests/test_snapshots.py", "tests/test_clipboard.py", "tests/test_drag.py",
        "tests/test_apps.py", "tests/other_program.ps1"]),
]
LANGUAGES = {".py": "python", ".c": "c", ".rc": "c", ".manifest": "xml", ".ps1": "powershell",
             ".sh": "bash"}
PURPOSES = {      # the other files say it in their first lines
    "GUI-interface.py": "The program itself: the window, the file list, and what connects the parts",
    "linux_start.sh": "Runs when a Linux tab starts: prompt, folder sharing and Tab",
    "build/launcher.c": "The program project8.exe: loads Python and starts project8",
    "build/project8.rc": "Icon and version of project8.exe",
    "build/project8.manifest": "Windows settings of project8.exe",
    "install.ps1": "Adds project8 to the Start menu and the desktop",
    "tests/other_program.ps1": "A second program for the clipboard and drag tests",
}


def purpose(name, text):
    if name in PURPOSES:
        return PURPOSES[name]
    first = " ".join(ast.get_docstring(ast.parse(text)).split("\n\n")[0].split())
    return re.split(r"(?<=[.:])\s", first)[0].rstrip(".:")


def write():
    names = [name for _, files in GROUPS for name in files]
    there = {path.relative_to(SOURCE).as_posix() for folder in (".", "build", "tests")
             for path in (SOURCE / folder).iterdir() if path.suffix in LANGUAGES}
    if there != set(names):
        raise SystemExit(f"one_file.py: GROUPS doesn't match the files: {there ^ set(names)}")
    texts = {name: (SOURCE / name).read_text(encoding="utf-8-sig") for name in names}
    lines = {name: text.count("\n") for name, text in texts.items()}

    parts = [f"# project8: all source code\n\nA file manager and terminal for Windows that share "
             f"one folder. {len(names)} files, {sum(lines.values()):,} lines.\n\n"
             "This file is for reading. The separate files are in the folder `source`.\n\n"
             "## Contents\n"]
    for title, files in GROUPS:
        parts.append(f"\n**{title}**\n\n")
        parts += [f"- `{name}` ({lines[name]} lines): {purpose(name, texts[name])}\n"
                  for name in files]
    for title, files in GROUPS:
        parts.append(f"\n## {title}\n")
        parts += [f"\n### {name}\n\n`````{LANGUAGES[Path(name).suffix]}\n"
                  f"{texts[name].rstrip()}\n`````\n" for name in files]
    TARGET.write_text("".join(parts), encoding="utf-8", newline="\n")
    return TARGET


if __name__ == "__main__":
    print(write())
