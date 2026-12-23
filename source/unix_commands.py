"""Linux-style commands for the project8 terminal, like the ones in WSL.

    mv [-f] [-n] <from>... <to>     move or rename
    cp [-r] [-f] [-n] <from>... <to> copy (-r for folders)
    mkdir [-p] <folder>...          make folders (-p: with parents, no error if there)
    rmdir <folder>...               remove empty folders
    touch <file>...                 make an empty file, or update its time
    head / tail [-n N] <file>...    first / last N lines (default 10)
    grep [-i -n -v -l -c -r] <pattern> [files]
                                    lines matching a regex (-r: every file in
                                    the folders, results also open in a tab)

head, tail, wc and grep with no files use what is selected in the file
window, the same as giving them @.
    wc [-l -w -c] <file>...         count lines, words, bytes
    stat [file]...                  size, type and times of a file or folder
    which <command>                 where a command comes from
    open [file or folder]           open with its Windows app (. = Explorer)
    history                         the commands you typed
    zip <name.zip> <files>...       pack files and folders
    unzip [-l] [-o] [-P <password>] <file.zip>... [<folder>]
                                    unpack, here or into the folder
                                    (-l: only list, -o: replace files)

They are built in rather than run by cmd.exe, so they understand * ? ~ and @
the same way everywhere, and the file list updates when they finish.
Replacing a file with mv / cp asks first, and the old file goes to the
Recycle Bin instead of being lost.

TerminalPane inherits from UnixCommands, so self.write, self.app and the
rest of the terminal are available here.
"""

import glob
import os
import re
import shlex
import shutil
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

from changes import Change
from snapshots import grab
from running import Running

UNIX_COMMANDS = {"mv", "cp", "mkdir", "rmdir", "touch", "head", "tail",
                 "grep", "wc", "which", "open", "history", "stat", "zip", "unzip"}
CORE_COMMANDS = {"cd", "chdir", "web", "ls", "pwd", "cls", "clear", "rm", "cat", "vi",
                 "vim", "nano", "find", "close", "help", "exit", "trash", "restore",
                 "changes", "snapshots", "compare", "revert", "app"}

PYTHON = str(Path(sys.base_prefix, "python.exe"))    # sys.executable may be project8.exe
MAX_TEXT_SIZE = 20 * 1024 * 1024       # head/tail/grep skip files bigger than this
GREP_FILE_LIMIT = 2000                 # grep -r looks at this many files at most...
GREP_SECONDS = 5                       # ...or for this long
GREP_LINE_LIMIT = 2000                 # and prints at most this many lines
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


def parse(rest, value_flags=""):
    """Split '-rf -n 5 "my file" b' into ({'r', 'f', 'n': '5'}, ['my file', 'b']).

    value_flags lists the letters that take a value (-n 5, -n5). -5 means
    -n 5 (head -5). Everything after -- is a name, even if it starts with -.
    Raises ValueError for a missing quote or value.
    """
    try:
        words = shlex.split(rest, posix=False)
    except ValueError as err:
        raise ValueError("missing closing quote") from err
    flags, args = {}, []
    only_names = False
    i = 0
    while i < len(words):
        word = words[i]
        if only_names or not word.startswith("-") or word == "-":
            args.append(word.replace('"', ""))
        elif word == "--":
            only_names = True
        elif word[1:].isdigit():
            flags["n"] = word[1:]
        else:
            letters = word.lstrip("-")
            for j, letter in enumerate(letters):
                if letter in value_flags:
                    value = letters[j + 1:]
                    if not value:
                        i += 1
                        if i >= len(words):
                            raise ValueError(f"option -{letter} needs a value")
                        value = words[i].replace('"', "")
                    flags[letter] = value
                    break
                flags[letter] = True
        i += 1
    return flags, args


def decode(data):
    """Bytes -> text: UTF-8, then GBK (Chinese Windows), then latin-1."""
    for encoding in ("utf-8-sig", "gbk", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue


class UnixCommands:
    """Mixed into TerminalPane (cli_interface.py), which provides these.
    Declared here so tools like pylint know where they come from."""

    app: "FileExplorerApp"                # the file list (GUI-interface.py)
    history: list                         # commands typed so far
    tabs: list                            # the bottom-right tabs
    pending_answer: object                # function waiting for a y/N answer
    notes: list                           # what the command did to files (Change)
    step_line: str                        # the command, for the Changes tab
    pending_highlight: object             # paths to light up when a command ends

    def write(self, s, tag=None, both=False):
        raise NotImplementedError         # TerminalPane's own version is used

    def update_tab_title(self, tab):
        raise NotImplementedError

    def start(self, run, before=None):
        raise NotImplementedError

    def selected_names(self):
        raise NotImplementedError

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def fail(self, message):
        self.write(message + "\n", "error")

    def to_path(self, name):
        """A name typed by the user -> a full path (handles ~)."""
        if name == "~" or name.startswith(("~\\", "~/")):
            name = str(Path.home()) + name[1:]
        return (self.cwd / name).resolve()

    def expand(self, cmd, names):
        """Names, which may hold * and ?, -> existing paths.

        Prints an error for each name that matches nothing.
        """
        cwd = self.cwd
        paths = []
        for name in names:
            path = self.to_path(name)
            if path.exists():
                matches = [path]                   # a real name, even "a[1].txt"
            elif glob.has_magic(name):
                matches = [(cwd / m).resolve() for m in sorted(glob.glob(name, root_dir=cwd))]
            else:
                matches = []
            if not matches:
                self.fail(f"{cmd}: cannot access '{name}': No such file or folder")
            paths.extend(p for p in matches if p not in paths)
        return paths

    def shown(self, path):
        """How to print a path: relative to the current folder if inside it."""
        cwd = self.cwd
        return str(path.relative_to(cwd)) if path.is_relative_to(cwd) else str(path)

    def read_text(self, cmd, path, quiet=False):
        """A file's text, or None (after saying why, unless quiet)."""
        def why(reason):
            if not quiet:
                self.fail(f"{cmd}: {self.shown(path)}: {reason}")
        if path.is_dir():
            return why("Is a folder")
        try:
            if path.stat().st_size > MAX_TEXT_SIZE:
                return why("file is larger than 20 MB")
            data = path.read_bytes()
        except OSError as err:
            return why(err.strerror or str(err))
        if b"\x00" in data[:8192]:
            return why("binary file")
        return decode(data)

    # ------------------------------------------------------------------
    # zip and unzip (the work is done by zip_tool.py, in the background)
    # ------------------------------------------------------------------

    def run_zip_tool(self, action, name, part, *args):
        """part: the unfinished file's path, or None if it writes nothing."""
        tool = Path(__file__).with_name("zip_tool.py")
        words = [tool, action, *([part] if part else []), *args]
        before = None
        if part is not None:                   # compare the folder it makes files in
            folder = part.parent if part.parent.is_dir() else part.parent.parent
            before = self.app.changes.begin(self.step_line, folder)
        run = Running(f"{action} {name}", self.cwd,
                      program=[PYTHON, "-I", "-u", *map(str, words)])
        run.part = part
        self.start(run, before)

    @staticmethod
    def part_in(folder):
        """An unused name for an unfinished file, also if several zips are being made."""
        return folder / f"unfinished-{os.getpid()}-{time.monotonic_ns()}.p8part"

    def cmd_zip(self, rest):
        from cli_interface import to_bin      # here, to avoid a circular import

        try:
            flags, args = parse(rest, "P")
        except ValueError as err:
            return self.fail(f"zip: {err}")
        if "P" in flags or "e" in flags:
            return self.fail("zip: can't make password zips here. Use:  "
                             "linux zip -r -P <password> <name.zip> <files>")
        names = args[1:] or (self.selected_names() if args else [])
        if not names:
            return self.fail("usage: zip <name.zip> <files or folders>   e.g.  zip notes.zip @")
        archive = self.to_path(args[0])
        if not archive.suffix:
            archive = archive.with_name(archive.name + ".zip")
        if archive.is_dir() or (archive.exists() and not zipfile.is_zipfile(archive)):
            return self.fail(f"zip: '{args[0]}' is not a zip. The new zip's name comes first:  "
                             "zip <name.zip> <files>")
        if not archive.parent.is_dir():
            return self.fail(f"zip: no such folder: {archive.parent}")
        files = [p for p in self.expand("zip", names) if p != archive]
        if not files:
            return

        def pack():
            self.run_zip_tool("zip", archive.name, self.part_in(archive.parent),
                              self.cwd, archive, *files)

        if not archive.exists():
            return pack()
        self.write(f"Replace {self.shown(archive)}? The old one goes to the "
                   "Recycle Bin. [y/N] ", both=True)

        def on_answer(yes):
            if not yes:
                self.write("Cancelled.\n")
            elif to_bin([archive], self.app.free_name) != 0:
                self.fail("zip: could not move the old one to the Recycle Bin")
            else:
                self.notes.append(Change("removed", archive))
                pack()
        self.pending_answer = on_answer

    def means_folder(self, name):
        """An existing folder, or a new name that doesn't look like a file."""
        path = self.to_path(name)
        return path.is_dir() or not (path.exists() or path.suffix or glob.has_magic(name))

    def cmd_unzip(self, rest):
        try:
            flags, args = parse(rest, "dP")
        except ValueError as err:
            return self.fail(f"unzip: {err}")
        names = args or self.selected_names()
        if not names:
            return self.fail("usage: unzip [-l] [-o] [-P <password>] <file.zip> [<folder>]")

        # A folder can't be a zip, so it must be where to unpack to:
        # unzip hello a.zip, unzip a.zip hello. Linux's -d hello works too.
        folders = [flags["d"]] if "d" in flags else []
        if len(names) > 1:
            folders += [name for name in names if self.means_folder(name)]
            names = [name for name in names if not self.means_folder(name)]
        if len(folders) > 1:
            return self.fail("unzip: more than one folder to unpack into: " + ", ".join(folders))
        found = [self.expand("unzip", [name]) for name in names]
        if not names or not all(found):
            return self.fail("unzip: nothing was unpacked")
        archives = [path for paths in found for path in paths]
        if any(path.is_dir() for path in archives):
            return self.fail("unzip: that is a folder. Which zip?  unzip <file.zip> [<folder>]")
        if "l" in flags:
            return self.run_zip_tool("list", archives[0].name, None, *archives)
        into = self.to_path(folders[0] if folders else ".")
        self.run_zip_tool("unzip", archives[0].name, self.part_in(into), into, flags.get("P", ""),
                          "yes" if "o" in flags else "no", *archives)

    # ------------------------------------------------------------------
    # mv and cp
    # ------------------------------------------------------------------

    def cmd_mv(self, rest):
        self.move_or_copy("mv", rest)

    def cmd_cp(self, rest):
        self.move_or_copy("cp", rest)

    def move_or_copy(self, cmd, rest):
        try:
            flags, args = parse(rest)
        except ValueError as err:
            return self.fail(f"{cmd}: {err}")
        if len(args) < 2:
            extra = "[-r] " if cmd == "cp" else ""
            return self.fail(f"usage: {cmd} {extra}[-f] [-n] <from>... <to>   "
                             f"e.g.  {cmd} @ backup\\")

        sources = self.expand(cmd, args[:-1])
        if not sources:
            return
        dest = self.to_path(args[-1])
        into = dest.is_dir()             # mv a.txt folder  ->  folder\a.txt
        if len(sources) > 1 and not into:
            return self.fail(f"{cmd}: target '{args[-1]}' is not a folder")

        cwd = self.cwd
        plan = []                        # (from, to) pairs
        for src in sources:
            target = dest / src.name if into else dest
            name = self.shown(src)
            if src == target:
                self.fail(f"{cmd}: '{name}' and '{self.shown(target)}' are the same file")
            elif src.is_dir() and cmd == "cp" and "r" not in flags:
                self.fail(f"cp: -r not given; skipping folder '{name}'")
            elif src.is_dir() and target.is_relative_to(src):
                self.fail(f"{cmd}: cannot put folder '{name}' inside itself")
            elif cmd == "mv" and cwd.is_relative_to(src):
                self.fail(f"mv: cannot move '{name}': it contains the current folder")
            elif not target.parent.is_dir():
                self.fail(f"{cmd}: cannot create '{self.shown(target)}': No such folder")
            else:
                plan.append((src, target))
        if not plan:
            return

        clashes = [t for _, t in plan if t.exists()]
        if clashes and "n" in flags:                 # -n: never replace
            plan = [(s, t) for s, t in plan if not t.exists()]
            clashes = []
        if clashes and "f" not in flags:             # ask first
            for target in clashes[:10]:
                self.write(f"  {self.shown(target)}\n", both=True)
            if len(clashes) > 10:
                self.write(f"  ... and {len(clashes) - 10} more\n", both=True)
            self.write(f"Replace {len(clashes)} existing item(s)? "
                       "The old ones go to the Recycle Bin. [y/N] ", both=True)

            def on_answer(yes):
                if yes:
                    self.do_move_or_copy(cmd, plan)
                else:
                    self.write("Cancelled.\n")
            self.pending_answer = on_answer
            return
        self.do_move_or_copy(cmd, plan)

    def do_move_or_copy(self, cmd, plan):
        from cli_interface import to_bin      # here, to avoid a circular import

        done = []
        for src, target in plan:
            new = [] if target.exists() else [target]
            try:
                if target.exists():
                    if src.is_dir() and target.is_dir() and cmd == "cp":
                        # cp -r merges into it: only what isn't there yet is new
                        new = [target / part.relative_to(src) for part in src.rglob("*")]
                        self.notes += [Change("changed", part, old=grab(part))
                                       for part in new if part.is_file()]
                        new = [part for part in new if not part.exists() and part.parent.exists()]
                    elif src.is_dir() or target.is_dir():
                        raise OSError(f"'{self.shown(target)}' already exists "
                                      "(a folder can't replace or be replaced by something else)")
                    elif to_bin([target], self.app.free_name) != 0:
                        raise OSError(f"could not move the old '{target.name}' "
                                      "to the Recycle Bin")
                    else:
                        self.notes.append(Change("removed", target))
                        new = [target]
                if cmd == "mv":
                    shutil.move(str(src), str(target))
                    self.notes.append(Change("moved", src, to=target))
                    self.retarget_tabs(src, target)
                elif src.is_dir():
                    shutil.copytree(src, target, dirs_exist_ok=True)
                else:
                    shutil.copy2(src, target)
                done.append(target)
            except OSError as err:
                self.fail(f"{cmd}: '{self.shown(src)}': {err.strerror or err}")
            if cmd == "cp":                             # also what was copied before an error
                self.notes += [Change("added", path) for path in new if path.exists()]

        if done:
            verb = "Moved" if cmd == "mv" else "Copied"
            self.write(f"{verb} {self.app.count_text(len(done))}.\n")
            self.pending_highlight = done          # light them up in the GUI

    def retarget_tabs(self, src, target):
        """A moved file that is open in a tab keeps its tab, with the new name."""
        for tab in self.tabs:
            if tab.path is not None and tab.path.is_relative_to(src):
                tab.path = target / tab.path.relative_to(src)
                self.update_tab_title(tab)

    # ------------------------------------------------------------------
    # mkdir, rmdir, touch
    # ------------------------------------------------------------------

    def cmd_mkdir(self, rest):
        try:
            flags, args = parse(rest)
        except ValueError as err:
            return self.fail(f"mkdir: {err}")
        if not args:
            return self.fail("usage: mkdir [-p] <folder>...")
        made = []
        for name in args:
            path = self.to_path(name)
            new = None if path.exists() else path
            while new is not None and not new.parent.exists():
                new = new.parent             # -p: the first one that is new
            try:
                path.mkdir(parents="p" in flags, exist_ok="p" in flags)
                made.append(path)
                if new is not None:
                    self.notes.append(Change("added", new))
            except FileExistsError:
                self.fail(f"mkdir: cannot create folder '{name}': it already exists")
            except FileNotFoundError:
                self.fail(f"mkdir: cannot create folder '{name}': "
                          "its parent doesn't exist (use mkdir -p)")
            except OSError as err:
                self.fail(f"mkdir: cannot create folder '{name}': {err.strerror}")
        self.pending_highlight = made

    def cmd_rmdir(self, rest):
        try:
            _, args = parse(rest)
        except ValueError as err:
            return self.fail(f"rmdir: {err}")
        if not args:
            return self.fail("usage: rmdir <empty folder>...")
        for path in self.expand("rmdir", args):
            if not path.is_dir():
                self.fail(f"rmdir: '{self.shown(path)}': Not a folder")
            elif self.cwd.is_relative_to(path):
                self.fail(f"rmdir: '{self.shown(path)}': it contains the current folder")
            elif any(path.iterdir()):
                self.fail(f"rmdir: '{self.shown(path)}': folder not empty (use rm -r)")
            else:
                try:
                    path.rmdir()
                    self.notes.append(Change("removed", path, kept=[(path, True, None)]))
                except OSError as err:
                    self.fail(f"rmdir: '{self.shown(path)}': {err.strerror}")

    def cmd_touch(self, rest):
        try:
            _, args = parse(rest)
        except ValueError as err:
            return self.fail(f"touch: {err}")
        if not args:
            return self.fail("usage: touch <file>...")
        touched = []
        for name in args:
            path = self.to_path(name)
            is_new = not path.exists()
            try:
                path.touch(exist_ok=True)       # new and empty, or just a new time
                touched.append(path)
                if is_new:
                    self.notes.append(Change("added", path))
            except OSError as err:
                self.fail(f"touch: cannot touch '{name}': {err.strerror}")
        self.pending_highlight = touched

    # ------------------------------------------------------------------
    # head, tail, wc
    # ------------------------------------------------------------------

    def cmd_head(self, rest):
        self.head_or_tail("head", rest)

    def cmd_tail(self, rest):
        self.head_or_tail("tail", rest)

    def head_or_tail(self, cmd, rest):
        try:
            flags, args = parse(rest, value_flags="n")
            count = int(flags.get("n", 10))
        except ValueError as err:
            return self.fail(f"{cmd}: {err}")
        args = args or self.selected_names()       # no files: the selection
        if not args:
            return self.fail(f"usage: {cmd} [-n N] <file>...   "
                             "(or select files in the file list)")
        paths = self.expand(cmd, args)
        for i, path in enumerate(paths):
            text = self.read_text(cmd, path)
            if text is None:
                continue
            if len(paths) > 1:
                self.write(("\n" if i else "") + f"==> {self.shown(path)} <==\n", "dim")
            lines = text.splitlines()
            part = lines[:count] if cmd == "head" else lines[max(0, len(lines) - count):]
            if count and part:
                self.write("\n".join(part) + "\n")

    def cmd_wc(self, rest):
        try:
            flags, args = parse(rest)
        except ValueError as err:
            return self.fail(f"wc: {err}")
        args = args or self.selected_names()       # no files: the selection
        if not args:
            return self.fail("usage: wc [-l] [-w] [-c] <file>...   "
                             "(or select files in the file list)")
        show = [k for k in "lwc" if k in flags] or ["l", "w", "c"]
        totals = {"l": 0, "w": 0, "c": 0}
        rows = 0
        for path in self.expand("wc", args):
            if path.is_dir():
                self.fail(f"wc: {self.shown(path)}: Is a folder")
                continue
            try:
                data = path.read_bytes()
            except OSError as err:
                self.fail(f"wc: {self.shown(path)}: {err.strerror}")
                continue
            counts = {"l": data.count(b"\n"), "w": len(data.split()), "c": len(data)}
            for k in totals:
                totals[k] += counts[k]
            self.write("".join(f"{counts[k]:>8}" for k in show) + f"  {self.shown(path)}\n")
            rows += 1
        if rows > 1:
            self.write("".join(f"{totals[k]:>8}" for k in show) + "  total\n")

    # ------------------------------------------------------------------
    # grep
    # ------------------------------------------------------------------

    def cmd_grep(self, rest):
        try:
            flags, args = parse(rest)
        except ValueError as err:
            return self.fail(f"grep: {err}")
        if not args:
            return self.fail("usage: grep [-i -n -v -l -c -r] <pattern> [files or folders]")
        recursive = "r" in flags or "R" in flags
        pattern, names = args[0], args[1:]
        if not names and not recursive:
            # No files: search what is selected in the file list. A
            # selected folder is searched all the way down.
            names = self.selected_names()
            if any(self.to_path(n).is_dir() for n in names):
                recursive = True
        try:
            regex = re.compile(pattern, re.IGNORECASE if "i" in flags else 0)
        except re.error as err:
            return self.fail(f"grep: bad pattern: {err}")

        if recursive:
            files, stopped = self.grep_walk(self.expand("grep", names or ["."]))
        else:
            if not names:
                return self.fail("grep: which files? e.g.  grep hello *.txt   "
                                 "or  grep -r hello   or select files first "
                                 "(there are no pipes here)")
            files, stopped = [], None
            for path in self.expand("grep", names):
                if path.is_dir():
                    self.fail(f"grep: {self.shown(path)}: Is a folder (use grep -r)")
                else:
                    files.append(path)

        with_names = recursive or len(files) > 1
        invert = "v" in flags
        matched_files = []
        printed = 0
        for path in files:
            text = self.read_text("grep", path, quiet=recursive)
            if text is None:
                continue
            hits = 0
            for number, line in enumerate(text.splitlines(), 1):
                if bool(regex.search(line)) == invert:
                    continue
                hits += 1
                if "l" in flags or "c" in flags:
                    if "l" in flags:
                        break
                    continue
                if printed >= GREP_LINE_LIMIT:
                    continue
                if with_names:
                    self.write(self.shown(path) + ":", "dir")
                if "n" in flags:
                    self.write(f"{number}:", "dim")
                self.write(line[:500] + "\n")
                printed += 1
            if "c" in flags:
                self.write((self.shown(path) + ":" if with_names else "") + f"{hits}\n")
            elif hits and "l" in flags:
                self.write(self.shown(path) + "\n", "dir")
            if hits:
                matched_files.append(path)

        if printed >= GREP_LINE_LIMIT:
            self.write(f"(stopped printing after {GREP_LINE_LIMIT} lines)\n", "dim")
        if stopped:
            self.write(f"({stopped})\n", "dim")
        if not matched_files:
            if "c" not in flags:                   # -c already printed 0
                self.write("no matches\n", "dim")
        elif with_names:
            # Like find: the matching files open in a tab in the file list
            cwd = self.cwd
            self.app.show_results(f"grep {pattern}", matched_files, cwd)
            inside = [p for p in matched_files if p.is_relative_to(cwd)]
            self.pending_highlight = sorted({cwd / p.relative_to(cwd).parts[0] for p in inside})

    def grep_walk(self, roots):
        """Every file under roots (folders searched all the way down)."""
        files, stopped = [], None
        deadline = time.monotonic() + GREP_SECONDS
        for root in roots:
            if root.is_file():
                files.append(root)
                continue
            for folder, dirs, names in os.walk(root):
                dirs[:] = sorted((d for d in dirs if d.lower() not in SKIP_DIRS), key=str.lower)
                files.extend(Path(folder) / n for n in sorted(names, key=str.lower))
                if len(files) >= GREP_FILE_LIMIT:
                    return files[:GREP_FILE_LIMIT], f"looked at the first {GREP_FILE_LIMIT} files only"
                if time.monotonic() > deadline:
                    return files, f"stopped listing files after {GREP_SECONDS} seconds"
        return files, stopped

    # ------------------------------------------------------------------
    # which, open, history
    # ------------------------------------------------------------------

    def cmd_which(self, rest):
        _, args = parse(rest)
        if not args:
            return self.fail("usage: which <command>...")
        for name in args:
            if name.lower() in UNIX_COMMANDS | CORE_COMMANDS:
                self.write(f"{name}: built into this terminal\n")
            elif shutil.which(name):
                self.write(shutil.which(name) + "\n")
            else:
                self.fail(f"which: no {name} (not built in, not on PATH)")

    def cmd_open(self, rest):
        _, args = parse(rest)
        for path in self.expand("open", args or ["."]):
            try:
                self.app.open_file(path)        # its Windows app; folders -> Explorer
            except OSError as err:
                self.fail(f"open: {self.shown(path)}: {err.strerror or err}")

    def cmd_stat(self, rest):
        _, args = parse(rest)
        args = args or self.selected_names() or ["."]
        for i, path in enumerate(self.expand("stat", args)):
            try:
                st = path.stat()
            except OSError as err:
                self.fail(f"stat: {self.shown(path)}: {err.strerror}")
                continue
            def when(t):
                return datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S")
            if path.is_dir():
                try:
                    inside = sum(1 for _ in path.iterdir())
                    kind = f"folder ({inside} items inside)"
                except OSError:
                    kind = "folder"
            else:
                kind = f"{path.suffix.upper().lstrip('.') or 'plain'} file"
            self.write(("\n" if i else "") + f"  File: {path.name or path}\n", "dir")
            self.write(f"  Path: {path}\n"
                       f"  Type: {kind}\n"
                       f"  Size: {st.st_size:,} bytes\n"
                       f"Modify: {when(st.st_mtime)}\n"
                       f"Access: {when(st.st_atime)}\n"
                       f"Create: {when(st.st_birthtime if hasattr(st, 'st_birthtime') else st.st_ctime)}\n")

    def cmd_history(self, _rest):
        for number, line in enumerate(self.history, 1):
            self.write(f"{number:>5}  {line}\n")
