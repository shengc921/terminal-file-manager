"""A real terminal in a tab: Linux, PowerShell or Command Prompt. Everything
works in it that works in Windows Terminal: vim, nano, gdb, nc, ssh, sudo,
interactive Python.

    console.py   runs the shell
    screen.py    works out what its screen looks like
    this file    shows that screen, and sends it what you type

It shares the current folder with the file list: each prompt tells us where
the shell is, and clicking a folder types a cd into it."""

import os
import re
import shlex
import shutil
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import font

import recycle_bin
import revert
import screen
import theme
import wsl_bridge
from changes import Change
from console import Console, environment
from theme import px

HISTORY_LINES = 10_000            # kept above the screen
FRAME = 15                        # milliseconds between looking for new output
WORK = 0.03                       # seconds of output handled at a time
FOR_US = {"app", "changes", "trash", "restore", "web"}     # linux_start.sh sends these on
# An @ on its own, not in quotes: the selected files. me@host is left alone.
AT = re.compile(r"""'[^']*'|"(?:\\.|[^"\\])*"|\\.|(?P<at>(?<!\S)@(?![^\s;|&)]))""", re.DOTALL)
OWN_FOLDERS = re.compile(r"[A-Za-z]:\\|\\\\wsl(\.localhost|\$)\\", re.IGNORECASE)

POWERSHELL_PROMPT = (
    "$p8 = $function:prompt; function global:prompt { [char]27 + ']9;9;' + $PWD.ProviderPath"
    " + [char]27 + '\\' + (& $p8) }")
SHELLS = {"linux": "Linux", "powershell": "PowerShell", "cmd": "Command Prompt"}

# The Escape key, sent so that the next letter isn't taken for Alt+letter
ESCAPE = "\x1b[27;1;27;1;0;1_\x1b[27;1;27;0;0;1_"
KEYS = {"Return": "\r", "KP_Enter": "\r", "BackSpace": "\x7f", "Tab": "\t", "Escape": ESCAPE,
        "ISO_Left_Tab": "\x1b[Z"}
ARROWS = {"Up": "A", "Down": "B", "Right": "C", "Left": "D", "Home": "H", "End": "F",
          "F1": "P", "F2": "Q", "F3": "R", "F4": "S"}
NUMBERED = {"Insert": 2, "Delete": 3, "Prior": 5, "Next": 6, "F5": 15, "F6": 17, "F7": 18,
            "F8": 19, "F9": 20, "F10": 21, "F11": 23, "F12": 24}
SHIFT, CTRL, ALT = 0x1, 0x4, 0x20000


def key_codes(key, letter, state, app_arrows):
    """What a terminal sends for a key; "" for none."""
    shift, ctrl, alt = (bool(state & bit) for bit in (SHIFT, CTRL, ALT))
    held = 1 + shift + 2 * alt + 4 * ctrl
    if key in ARROWS:
        if held > 1:
            return f"\x1b[1;{held}{ARROWS[key]}"
        return ("\x1bO" if app_arrows or key in ("F1", "F2", "F3", "F4") else "\x1b[") + ARROWS[key]
    if key in NUMBERED:
        return f"\x1b[{NUMBERED[key]}{f';{held}' if held > 1 else ''}~"
    if key == "Tab" and shift:
        return "\x1b[Z"
    if key == "BackSpace" and ctrl:
        return "\x17"                     # delete the word before
    if key in KEYS:
        return ("\x1b" if alt and key != "Escape" else "") + KEYS[key]
    if ctrl and key == "space":
        return "\x00"
    if not letter:
        return ""
    # Some keyboards type @ or { with AltGr, which arrives as Ctrl+Alt
    return "\x1b" + letter if alt and not ctrl else letter


class RealTerminal:
    real = True                       # not a TerminalPane

    def __init__(self, root, app, top, shell):
        self.root = root
        self.app = app
        self.shell = shell
        self.folder = app.current_path    # where it is while not shown
        self.visited = []                 # for the Back and Forward buttons
        self.undone = []
        self.number = 0                   # its tab, filled in by TerminalTabs
        self.button = None
        self.tabs = []                    # it has no tabs of files below it
        self.closed = False
        self.console_link = None          # the Console, once the size is known
        self.screen = None
        self.at_prompt = False            # False while a program runs in it
        self.started = 0.0
        self.resize_job = None
        self.styles = {}                  # (colours, flags) -> tag name
        self.talk = None                  # folder for linux_start.sh's questions
        self.shell_folder = None          # where the shell was at its last prompt
        self.before = None                # the folder before the running command (changes.py)
        self.waiting = ""                 # the question a revert waits with (linux_start.sh)
        self.notes = []                   # what rm did meanwhile
        self.first = 1                    # the text line where the screen begins

        self.console = tk.Frame(top, bg=theme.TERM)
        self.text = tk.Text(
            self.console, bg=theme.TERM, fg=theme.TERM_TEXT, font=theme.MONO, wrap="none",
            insertbackground=theme.TERM_TEXT, blockcursor=True, bd=0, highlightthickness=0,
            selectbackground=theme.TERM_SELECT, inactiveselectbackground=theme.TERM_SELECT,
            padx=px(12), pady=px(8), width=1, height=1)
        bar = theme.scrollbar(self.console, self.text.yview, look="Dark")
        self.text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.font = font.Font(font=theme.MONO)

        self.text.bind("<Key>", self.on_key)
        app.bind_copy_keys(self.text)     # Ctrl+Shift+C / V; Ctrl+C goes to on_ctrl_c
        self.text.bind("<<Paste>>", self.on_paste)
        self.text.bind("<<PasteSelection>>", lambda e: "break")
        self.text.bind("<<Cut>>", lambda e: "break")
        self.text.bind("<MouseWheel>", self.on_wheel)
        self.text.bind("<ButtonRelease-1>", lambda e: self.place_cursor(), add="+")
        self.text.bind("<Configure>", self.on_resize)

    # Starting and ending --------------------------------------------------

    def command(self):
        """(command line, folder to start in, extra environment)"""
        folder = str(self.folder)
        if self.shell == "linux":
            script = wsl_bridge.linux_path(str(Path(__file__).with_name("linux_start.sh")))
            place = wsl_bridge.linux_path(folder)
            self.talk = Path(tempfile.mkdtemp(prefix="project8-"))
            # WSLENV: which variables Linux gets (/p: as a Linux path)
            return (f'wsl.exe --cd "{place}" -e bash --rcfile "{script}"', Path.home(),
                    {"P8_DIR": str(self.talk), "WSLENV": "P8_DIR/p"})
        if self.shell == "powershell":
            return f'powershell.exe -NoLogo -NoExit -Command "{POWERSHELL_PROMPT}"', folder, {}
        return "cmd.exe", folder, {"PROMPT": "$e]9;9;$P$e\\$P$G"}

    def start(self, cols, rows):
        self.screen = screen.Screen(cols, rows, self.send, self.on_code)
        self.text.insert("1.0", "\n" * (rows - 1))
        command, folder, extra = self.command()
        self.started = time.monotonic()
        try:
            self.console_link = Console(command, folder, cols, rows, environment(**extra))
        except OSError as err:
            self.screen.feed(f"Could not start {SHELLS[self.shell]}: {err}")
            self.draw()
            return
        self.poll()

    def poll(self):
        if self.closed:
            return
        ended = self.console_link.exit_code()     # before reading, to miss nothing
        until = time.monotonic() + WORK
        got = False
        while time.monotonic() < until and (data := self.console_link.read()):
            self.screen.feed(data)
            got = True
        if got:
            self.draw()
        elif ended is not None:
            self.ended(ended)
            return
        self.root.after(1 if got else FRAME, self.poll)

    def ended(self, code):
        """After exit: close the tab. If it never really started, show why."""
        if code != 0 and time.monotonic() - self.started < 5:
            self.screen.feed(f"\r\n{SHELLS[self.shell]} ended with code {code}.\r\n")
            self.at_prompt = False
            self.draw()
        else:
            self.app.terminals.close(self)

    def shut_down(self):
        self.closed = True
        if self.console_link is not None:
            self.console_link.close()
        self.record()
        if self.talk is not None:
            shutil.rmtree(self.talk, ignore_errors=True)
        self.console.destroy()

    # Size -----------------------------------------------------------------

    def on_resize(self, _event):
        if self.resize_job is not None:
            self.root.after_cancel(self.resize_job)
        self.resize_job = self.root.after(80, self.resize)

    def resize(self):
        self.resize_job = None
        if self.closed or not self.text.winfo_ismapped():
            return
        cols = (self.text.winfo_width() - 2 * px(12)) // self.font.measure("0")
        rows = (self.text.winfo_height() - 2 * px(8)) // self.font.metrics("linespace")
        cols, rows = max(20, min(cols, 500)), max(4, min(rows, 200))
        if self.screen is None:
            self.start(cols, rows)
        elif (cols, rows) != (self.screen.cols, self.screen.rows):
            self.screen.resize(cols, rows)
            if self.console_link is not None:
                self.console_link.resize(cols, rows)
            self.draw()

    # Showing the screen -----------------------------------------------------

    def tag_for(self, style):
        if style not in self.styles:
            colour, back, flags = style
            colour, back = colour or theme.TERM_TEXT, back or theme.TERM
            if flags & screen.REVERSE:
                colour, back = back, colour
            if flags & screen.DIM:
                colour = theme.TERM_MUTED
            if flags & screen.HIDDEN:
                colour = back
            look = [word for bit, word in ((screen.BOLD, "bold"), (screen.ITALIC, "italic"))
                    if flags & bit]
            name = f"style{len(self.styles)}"
            self.text.tag_configure(
                name, foreground=colour, underline=bool(flags & screen.UNDERLINE),
                overstrike=bool(flags & screen.STRIKE), font=(*theme.MONO, *look),
                # Only if it has one, or it would cover the selection's colour
                background=back if back != theme.TERM else "")
            self.text.tag_raise("sel")
            self.styles[style] = name
        return self.styles[style]

    def pieces(self, row, keep=0):
        """A row as text, tag, text, tag ... without the empty end (but at
        least keep places)."""
        end = len(row)
        while end > keep and row[end - 1] == screen.BLANK:
            end -= 1
        parts = []
        start = 0
        while start < end:
            style = row[start][1]
            stop = start + 1
            while stop < end and row[stop][1] == style:
                stop += 1
            parts += ["".join(cell[0] for cell in row[start:stop]),
                      "" if style == screen.PLAIN else self.tag_for(style)]
            start = stop
        return parts

    def draw(self):
        view = self.screen
        text = self.text
        at_end = text.yview()[1] > 0.999          # not if you scrolled up to read

        # Rows that left the screen are now history, above it
        for row in view.history[-HISTORY_LINES:]:
            text.insert(f"{self.first}.0", "\n")
            parts = self.pieces(row)
            if parts:
                text.insert(f"{self.first}.0", *parts)
            self.first += 1
        view.history.clear()
        extra = self.first - 1 - HISTORY_LINES
        if extra > 500:
            text.delete("1.0", f"{extra + 1}.0")
            self.first -= extra

        # As many lines as the screen has rows
        wanted = self.first + view.rows - 1
        have = int(text.index("end-1c").split(".")[0])
        if have < wanted:
            text.insert("end-1c", "\n" * (wanted - have))
        elif have > wanted:
            text.delete(f"{wanted}.end", "end-1c")

        view.changed.add(view.y)
        for number in view.changed:
            if number < view.rows:
                line = self.first + number
                parts = self.pieces(view.lines[number], view.x if number == view.y else 0)
                text.delete(f"{line}.0", f"{line}.end")
                if parts:
                    text.insert(f"{line}.0", *parts)
        view.changed = {view.y}                   # its padding for the cursor goes next time

        self.place_cursor()
        if at_end:
            text.yview_moveto(1.0)
            text.xview_moveto(0)
        if view.bells:
            view.bells = 0
            text.bell()

    def place_cursor(self):
        """The program decides where the cursor is, not a mouse click."""
        if self.screen is None:
            return
        view = self.screen
        before = "".join(cell[0] for cell in view.lines[view.y][:view.x])
        self.text.mark_set("insert", f"{self.first + view.y}.{len(before)}")
        shown = px(2) if view.mode(25) else 0
        if self.text.cget("insertwidth") != shown:
            self.text.configure(insertwidth=shown, blockcursor=bool(shown))

    # Keys, mouse, paste -----------------------------------------------------

    def send(self, text):
        if self.console_link is not None and text:
            self.console_link.write(text)

    def type(self, text):
        """Send what the user typed."""
        if "\r" in text:
            self.at_prompt = False            # until the next prompt
        self.send(text)
        self.text.yview_moveto(1.0)

    def on_key(self, event):
        if event.keysym == "F4" and event.state & ALT:
            return None                       # Windows: close the window
        if event.state & SHIFT and event.keysym in ("Prior", "Next"):
            self.text.yview_scroll(-1 if event.keysym == "Prior" else 1, "pages")
            return "break"
        if self.screen is not None:
            codes = key_codes(event.keysym, event.char, event.state, self.screen.mode(1))
            if codes:
                self.text.tag_remove("sel", "1.0", "end")
                if codes == "\r" and self.at_prompt and self.shell == "linux" and self.has_at():
                    codes = "\x18@\r"         # linux_start.sh fills in the names first
                self.type(codes)
        return "break"

    def has_at(self):
        """Is there an @ in the command? It may be a few lines long; looking a
        line too far up does no harm, as bash checks the command itself."""
        rows = self.screen.lines[max(0, self.screen.y - 8):self.screen.y + 1]
        return any(cell[0] == "@" for row in rows for cell in row)

    def on_ctrl_c(self, _event):
        self.type("\x03")
        return "break"

    def on_paste(self, _event):
        """Paste text, or the names of the files that were copied."""
        if self.app.clipboard:
            self.type(self.names_for(self.app.clipboard) + " ")
            return "break"
        try:
            text = self.text.clipboard_get()
        except tk.TclError:                   # empty, or a picture
            return "break"
        # A pasted ESC could end the paste early and run what follows
        text = text.replace("\r\n", "\r").replace("\n", "\r").replace("\x1b", "")
        if self.screen is not None and self.screen.mode(2004):
            self.send(f"\x1b[200~{text}\x1b[201~")
        else:
            self.type(text)
        return "break"

    def on_wheel(self, event):
        if self.screen is not None and self.screen.main is not None:
            key = "Up" if event.delta > 0 else "Down"      # vim and less have no history
            self.send(key_codes(key, "", 0, self.screen.mode(1)) * 3)
            return "break"
        return None

    # The current folder -------------------------------------------------------

    def on_code(self, number, text):
        """OSC 9;9 comes with every prompt and names the shell's folder.
        OSC 777;p8 says that linux_start.sh has a question for us."""
        if number == "777" and text.startswith("p8;"):
            self.answer(text[3:])
            return
        if number != "9" or not text.startswith("9;"):
            return
        self.at_prompt = True
        self.record()
        if self.reverting is not None:        # Ctrl+C: bash is back at its prompt
            self.reverting.close()
        name = text[2:].strip('"')
        # Any program can print this code, even a file shown with cat. Only
        # local folders count, so it can't make us connect to another computer.
        if not OWN_FOLDERS.match(name):
            return
        self.shell_folder = Path(name)
        self.root.after_idle(self.follow, self.shell_folder)

    # Questions from linux_start.sh ----------------------------------------

    def answer(self, name):
        """A file shown with cat can print this code too, but it can't put a
        question in our folder, so nothing happens then."""
        if self.talk is None or not re.fullmatch(r"\d+-\d+", name):
            return
        question = self.talk / f"{name}.ask"
        try:
            what, *words = question.read_bytes().decode("utf-8", "replace").split("\0")[:-1]
            question.unlink()
        except (OSError, ValueError):
            return
        reply = ""
        if what == "before":
            folder = wsl_bridge.windows_path(words[0])
            if folder is not None and self.before is None:
                self.before = self.app.changes.begin(words[1], folder)
        elif what == "at":
            reply = self.fill_at(*words)
        elif what == "rm":
            reply = self.to_bin(words)
        elif what == "revert":
            reply = self.start_revert(words[0], words[1:])
        elif what == "chosen":                # answered later, by ask_revert
            self.waiting = name
            return
        elif what == "answer" and self.reverting is not None:
            reply = self.reverting.answer(words[0].strip().lower() in ("y", "yes"))
        elif what == "run" and words[0] in FOR_US:
            line = " ".join(f'"{word}"' if " " in word else word for word in words)
            self.root.after_idle(lambda: self.app.terminals.for_commands().run_command(line))
        self.reply(name, reply)

    def reply(self, name, reply):
        try:
            for old in self.talk.glob("*.done"):
                old.unlink()
            part = self.talk / f"{name}.part"
            part.write_text(reply, encoding="utf-8", newline="\n")
            part.rename(self.talk / f"{name}.done")
        except OSError:
            pass                              # bash gives up waiting by itself

    @property
    def reverting(self):
        job = self.app.reverting
        return job if job is not None and job.terminal is self else None

    def start_revert(self, place, words):
        """revert 5, typed in bash. Returns what is wrong, or "" """
        try:
            revert.start(self.app, self, words, wsl_bridge.windows_path(place) or self.cwd)
        except ValueError as err:
            return f"revert: {err}"
        self.waiting = ""
        return ""

    def ask_revert(self, text):
        """Files were chosen: bash is waiting to show this question."""
        if not self.waiting:                  # not yet, the button was very quick
            if self.reverting is not None:
                self.root.after(50, self.ask_revert, text)
            return
        if self.app.terminal is not self:
            self.app.terminals.select(self)
        self.text.focus_force()
        self.reply(self.waiting, text)

    def revert_closed(self):
        """The Revert tab was closed."""
        self.send("\x03")

    def fill_at(self, place, line):
        """The command with the selected files in place of @, or "" if it has
        no @ or nothing is selected."""
        if not any(found["at"] for found in AT.finditer(line)):
            return ""
        paths = self.app.selected_paths()
        if not paths:
            self.app.status_var.set("@: select files in the file list first")
            return ""
        if place == wsl_bridge.linux_path(str(self.cwd)):
            names = self.names_for(paths)
        else:                                 # the file list shows another folder
            names = shlex.join(wsl_bridge.linux_path(str(path)) for path in paths)
        return AT.sub(lambda found: names if found["at"] else found[0], line)

    def to_bin(self, names):
        """rm on a Windows drive. Returns what went wrong."""
        paths = [wsl_bridge.windows_path(name) for name in names]
        paths = [path for path in paths if path is not None]
        recycle_bin.delete(paths, self.app.free_name, recycle_bin.recycle)
        left = [path for path in paths if os.path.lexists(path)]
        self.notes += [Change("removed", path) for path in paths if path not in left]
        self.root.after_idle(self.app.refresh_bin)
        return "\n".join(f"rm: cannot remove '{wsl_bridge.linux_path(str(path))}': "
                         "in use, or needs administrator rights" for path in left)

    def record(self):
        """The command has ended: see what it did to the files."""
        before, self.before = self.before, None
        notes, self.notes = self.notes, []
        if before is not None:
            self.app.changes.end(before, notes)
            self.app.refresh_changes()

    def follow(self, folder):
        if self.closed or not folder.is_dir():
            return
        if self.app.terminal is self:
            self.app.load_directory(folder)   # also shows what the command changed
        else:
            self.folder = folder
            self.app.terminals.refresh()

    @property
    def cwd(self):
        return self.app.current_path if self.app.terminal is self else self.folder

    def go(self, folder):
        """Type a cd into the shell (the file list follows its next prompt)."""
        if folder == self.app.current_path.parent:
            line = "cd .."
        elif self.shell == "linux":
            line = f"cd {shlex.quote(wsl_bridge.linux_path(str(folder)))}"
        elif self.shell == "powershell":
            line = "cd -LiteralPath '" + str(folder).replace("'", "''") + "'"
        else:
            line = f'cd /d "{folder}"'
        self.run(line)

    def run(self, line):
        # First remove what was typed: Ctrl+E Ctrl+U in bash, Escape in the others
        self.type(("\x05\x15" if self.shell == "linux" else ESCAPE) + line + "\r")

    def can_use(self, paths):
        """Can Delete and Details use this shell's own rm and stat? Only in Linux
        at its prompt, for files on Windows drives (rm uses the Recycle Bin there)."""
        return (self.shell == "linux" and self.at_prompt and self.shell_folder == self.cwd
                and all(re.match(r"[A-Za-z]:\\", str(path)) for path in paths))

    def fill_in(self, line):
        """Put a command at the prompt. It runs when you press Enter."""
        self.type("\x05\x15" + line)        # first remove what was typed
        self.text.focus_set()
        self.app.status_var.set("Press Enter in the terminal to delete, Ctrl+C to cancel")

    # What TerminalTabs and the window ask of every terminal ----------------------

    def is_free(self):
        return self.at_prompt

    def names_for(self, paths):
        """File names as you would type them in this shell."""
        names = []
        for path in paths:
            name = str(path.relative_to(self.cwd)) if path.is_relative_to(self.cwd) else str(path)
            if self.shell == "linux":
                name = wsl_bridge.linux_path(name)
                names.append(shlex.quote(f"./{name}" if name.startswith("-") else name))
            elif self.shell == "powershell":
                safe = re.fullmatch(r"[\w.\\:-]+", name) and not name.startswith("-")
                names.append(name if safe else "'" + name.replace("'", "''") + "'")
            else:
                names.append(name if re.fullmatch(r"[\w.\\:-]+", name) else f'"{name}"')
        return " ".join(names)

    def on_path_change(self):
        self.app.terminals.refresh()

    def update_hint(self):
        self.app.terminals.refresh()

    def all_running(self):
        return []

    def find_tab(self, _path):
        return None
