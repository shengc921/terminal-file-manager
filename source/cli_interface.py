"""A cmd-style terminal that shares its current folder with the GUI.

Built-in commands (handled here, so they can talk to the GUI):
    cd / chdir   change folder -> the GUI follows
                 cd alone goes to C:\\, cd ~ to your user folder, cd d: to D:\\
    ls [pattern] list the folder. With a pattern (ls *.txt) the matches open
                 in a tab in the file list and turn yellow in its list
    find <name>  search this folder and the ones inside it, e.g.  find *.pdf
                 (results open in a tab in the file list)
    web [site]   open your browser, or a website in it, in a tab under the file list:
                 web cyberchef   web example.com   web what is rot13
    app <name>   put the window of a program in a tab under the file list, e.g.
                 app chrome   app vscode   app notepad   (again: another window)
    pwd          print the current folder
    cls / clear  clear the screen
    rm [-r] [-f] <files>
                 move files to the Recycle Bin, e.g.  rm *.tmp
                 -r  also folders    -f  don't ask y/N
                 rm on its own deletes what is selected in the file list
    trash [word] the Recycle Bin, one folder per day (word: only those names)
    restore <name>       put a deleted file back where it was (the newest one)
    restore 2026-12-19   ... or everything deleted that day
    changes      what each command added, removed or moved, in numbered steps
    snapshots    folders as they were before the last 100 commands that changed
                 files. Double-click one to walk through it and copy files out
    compare [file]       in the terminal of a snapshot: what you changed there
    revert 5             take back step 5     (revert 5-10: steps 5 to 10)
                 then select the files in the Revert tab and answer y
    cat <file>   show a file in its own tab below (read-only)
    vi <file>    edit a file in its own tab below (Ctrl+S save+close, Esc back)
    vi / cat     on their own: open each file selected in the file list
    :w :wq :q!   save / save+close / discard+close the vi tab being shown
    close        close the tab being shown
    help         list these commands
    exit         close this terminal (the last one closes the program)

Linux-style, like WSL (see unix_commands.py):
    mv [-f -n] <from>... <to>        move / rename   (replacing asks first)
    cp [-r -f -n] <from>... <to>     copy, -r for folders
    mkdir [-p] / rmdir / touch       make folders / remove empty ones / make files
    head / tail [-n N] <file>        first / last lines
    grep [-i -n -v -l -c -r] <pattern> [files]   search inside files
    wc [-l -w -c] <file>             count lines, words, bytes
    which / open / history           find a command / open in Windows / past commands
    zip <name.zip> <files>           pack files and folders, e.g.  zip notes.zip @
    unzip <file.zip> [<folder>]      unpack here, or into the folder
                                     -l list only   -o replace   -P <password>
    stat [file]                      size, type and dates of a file or folder
    ls -l                            long listing with sizes and dates

Anything else is run by cmd.exe in the current folder (dir, echo,
python script.py ...), and its output is printed here. Commands Windows
doesn't have (file, strings, exiftool ...) run in Linux via WSL instead,
and apt / sudo open their own Linux window, since they ask for a password.
    linux <command>   always run in Linux, e.g.  linux echo hi | tr a-z A-Z

Whatever a command prints shows in the Output tab below. Older output stays
above it: scroll up, or use Past commands.

+ next to the terminal's tab opens another terminal. Each has its own folder,
output and history. A Linux tab (it needs WSL) is a real terminal, for programs
you type into: nc, gdb, ssh, vim, python ...

A command that runs longer than a second (a server, a long script, zip ...)
moves to its own tab, so you can keep typing here. To stop it, click in its
tab and press Ctrl+C. Once it has ended, Ctrl+C or x closes the tab.

Ctrl+C       stop the running command (nothing running: clears the line)
Ctrl+Shift+C / Ctrl+Shift+V   copy / paste, for text and for files

@  or $sel   the files selected in the GUI, e.g.  vi @   rm @   python x.py @
Tab          complete a command, file or folder name (again: list the choices)
"""

import codecs
import fnmatch
import glob
import os
import shlex
import shutil
import re
import time
import tkinter as tk
from tkinter import messagebox
from datetime import datetime
from pathlib import Path

import admin
import recycle_bin
import theme
import wsl_bridge
from changes import Change
from completion import ONLY_FOLDERS, PROGRAMS, words_for
from recycle_bin import recycle
from revert import NOT_HERE, RevertCommands
from running import Running
from snapshots import grab, same
from theme import px
from unix_commands import UNIX_COMMANDS, UnixCommands
from websites import to_url

MAX_PROMPT = 40                   # longer folder paths are shortened in the prompt
MAX_WRAP = 20_000                 # files with a longer line than this don't wrap
MAX_VIEW_SIZE = 5 * 1024 * 1024   # don't load files bigger than 5 MB

TAG_COLOURS = {
    "dir": "#64A8FF",
    "error": "#FF6961",
    "dim": theme.TERM_MUTED,
    "placeholder": "#6E6E73",
}

PLACEHOLDER = (
    "\n  Output of your commands shows up here (ls, python3 x.py, ...)\n"
    "  Scroll up, or use Past commands, to see older output\n\n"
    "  cat <file>   open a file in a read-only tab\n"
    "  vi <file>    open a file in an editor tab\n"
    "               Ctrl+S save+close, or Esc back, then :wq or :q!\n"
    "  vi @         one tab per file selected in the file list\n"
    "  close        close the tab being shown\n"
)

# $sel, or a lone @ (not part of a name like me@x.com), means "the selection"
SEL_PATTERN = re.compile(r"\$sel\b|(?<!\S)@(?!\S)", re.IGNORECASE)

PAST_COMMANDS = 20         # shown in the Past commands menu
MAX_OUTPUT_LINES = 20_000  # the Output tab keeps the latest ones
OWN_TAB_SECONDS = 1       # a command still running after this gets its own tab
STOP_SECONDS = 4          # after Ctrl+C: how long to wait for it to end

FIND_LIMIT = 500          # find stops after this many results...
FIND_SECONDS = 5          # ...or after this long
FIND_SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv"}   # huge, rarely wanted


MAX_BINARY_VIEW = 256 * 1024   # binary files: show only the start (long
                                # lines with no newlines make Tk very slow)
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")   # all but \t and \n


def _hex_bytes(err):
    """Decode error handler: show a byte that isn't valid UTF-8 as <8f>."""
    bad = err.object[err.start:err.end]
    return "".join(f"<{b:02x}>" for b in bad), err.end


codecs.register_error("vim_hex", _hex_bytes)


def binary_to_text(data):
    """Turn raw bytes into text you can look at, like vim does.

    Readable UTF-8 stays as it is, control bytes become ^@ ^A ... ^? and
    bytes that aren't UTF-8 become <8f>.
    """
    text = data.decode("utf-8", errors="vim_hex").replace("\r\n", "\n")
    return CONTROL_CHARS.sub(
        lambda m: "^?" if m.group() == "\x7f" else "^" + chr(ord(m.group()) + 64),
        text,
    )


def quote_if_needed(name):
    """Put "quotes" around a name cmd would otherwise split or misread."""
    return f'"{name}"' if any(c in name for c in " &()^,;=!%+'") else name


CD_PATTERN = re.compile(r"^\s*(cd|chdir)(?=$|[\s\\./])\s*(.*)$", re.IGNORECASE)


NOT_ALLOWED = (5, 120)            # what recycle answers when Windows refuses


def to_bin(paths, free_name):
    """Delete: into today's folder in the Recycle Bin. 0, or an error code."""
    return recycle_bin.delete(paths, free_name, recycle)


class Tab:
    """One tab of the bottom half: Output, a cat / vi file, or a command."""

    def __init__(self, kind, path=None):
        self.kind = kind             # "output", "cat", "vi" or "process"
        self.path = path             # the file (cat and vi)
        self.run = None              # the command (process)
        self.shows_port = False      # its button says  server :8000
        self.encoding = "utf-8"      # how to write it back (vi)
        self.newline = "\n"
        self.frame = None            # the page shown when the tab is active
        self.text = None
        self.gutter = None           # line numbers (files only)
        self.button = None           # the tab's button in the bar
        self.binary = False          # shown with ^@ / <8f>, read-only
        self.reading = False         # shown in the reading view


class TerminalPane(UnixCommands, RevertCommands):
    real = False                     # True for a RealTerminal

    def __init__(self, root, app, top, bottom):
        """top and bottom: where its console and its output tabs go. They are
        shown by TerminalTabs."""
        self.root = root
        self.app = app               # the FileExplorerApp (shares current_path)
        self.folder = app.current_path   # where this terminal is while not shown
        self.visited = []            # folders for the Back button
        self.undone = []             # and for Forward
        self.closed = False
        self.number = 0              # its tab, filled in by TerminalTabs
        self.button = None

        self.history = []
        self.history_pos = 0
        self.busy = False            # True while a command is running
        self.reverting = None        # the Revert this terminal waits for (revert.py)
        self.came_from = None        # the terminal to go back to after a y/N answer
        self.last_line = ""          # printed last, for the status text then
        self.notes = []              # what the command did to files (Change)
        self.step_line = ""          # the command, as the Changes tab shows it
        self.unseen_error = None     # printed while another terminal was shown
        self.pending_answer = None   # function waiting for a y/N answer (rm)
        self.running = None          # the cmd.exe / Linux command running now
        # While a command runs, what it prints is copied to the Output tab.
        # capture_header is the "C:\...>command" line shown at its top.
        self.capture_header = None
        self.capture_started = False
        # Paths to paint yellow in the GUI once the command finishes
        self.pending_highlight = None
        self.output_start = "1.0"     # where the running command's output began
        self.typed_line = ""           # the last command as typed (before @)

        # 1. Console on top, output underneath
        self.console = console_frame = tk.Frame(top, bg=theme.TERM)
        self.viewer = viewer_frame = tk.Frame(bottom, bg=theme.TERM)

        # 2. The text area that acts as the console
        self.text = self.dark_text(console_frame, wrap="char")
        bar = theme.scrollbar(console_frame, self.text.yview, look="Dark")
        self.text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)

        # 3. The tabbed display (Output, cat, vi)
        self.build_viewer(viewer_frame)

        # 4. Keys
        self.text.bind("<Configure>", lambda e: self.text.see("end"))   # resized
        self.text.bind("<Key>", self.on_key)
        app.bind_copy_keys(self.text)    # Ctrl+Shift+C / V, and Ctrl+C = stop
        self.text.bind("<Return>", self.on_enter)
        self.text.bind("<BackSpace>", self.on_backspace)
        self.text.bind("<Left>", self.on_left)
        self.text.bind("<Home>", self.on_home)
        self.text.bind("<Up>", lambda e: self.history_step(-1))
        self.text.bind("<Down>", lambda e: self.history_step(1))
        self.text.bind("<Tab>", self.on_tab)
        PROGRAMS.load()
        self.text.bind("<<Cut>>", self.on_cut)
        self.text.bind("<<Paste>>", self.on_paste)

        # 5. Commands from the GUI's buttons
        self.command_queue = []          # commands from the GUI, waiting their turn
        self.saved_input = None          # what you were typing when they came

        self.write("project8 terminal - type 'help' for built-in commands\n\n")
        self.show_prompt()

    view = None                       # the tab of a snapshot, if this terminal works in its copy

    @property
    def cwd(self):
        """This terminal's folder: the file list's, while they go together."""
        return self.app.current_path if self.app.terminal is self else self.folder

    def go_to(self, folder):
        if self.app.terminal is self:
            self.app.load_directory(folder)
        else:
            self.folder = folder.resolve()
            self.on_path_change()

    @staticmethod
    def dark_text(parent, **options):
        """A text area in the terminal's colours, with the output colours."""
        text = tk.Text(parent, bg=theme.TERM, fg=theme.TERM_TEXT,
                       insertbackground=theme.TERM_TEXT, insertwidth=px(2),
                       selectbackground=theme.TERM_SELECT, font=theme.MONO,
                       borderwidth=0, highlightthickness=0,
                       padx=px(12), pady=px(10), **options)
        for name, colour in TAG_COLOURS.items():
            text.tag_configure(name, foreground=colour)
        text.tag_configure("header", foreground=theme.ACCENT, background=theme.TERM_HEADER,
                           spacing1=px(4), spacing3=px(4))
        text.tag_configure("huge", wrap="none")
        text.tag_raise("sel")
        return text

    # ------------------------------------------------------------------
    # Display area (bottom half): one tab per thing being shown
    # ------------------------------------------------------------------
    #   Output       always there, reused: what the last command printed
    #   cat: <file>  read-only view, one tab per file
    #   python x.py  a command that is taking a while; Ctrl+C in it stops it
    #   server :8000 the same, once it has opened a port
    #   vi: <file>   editor, one tab per file; stays open until :wq / :q!

    def build_viewer(self, frame):
        self.tabs = []
        self.active = None           # the tab being shown

        # Bar: tab buttons on the left, key hints on the right
        bar = tk.Frame(frame, bg=theme.TERM, padx=px(8), pady=px(4))
        bar.pack(side="top", fill="x")

        def button(icon, tip, command, label=""):
            b = theme.IconButton(bar, icon, tip, command, label, look="Term")
            b.pack(side="right")
            return b

        self.expand_button = button("expand", "Full height", lambda:
                                    self.app.terminals.set_full_height(
                                        not self.app.terminals.full_height))
        if self.app.terminals.full_height:
            self.app.terminals.set_full_height(False)
        button("read", "Reading view: easier for long text",
               lambda: self.set_reading(self.active, not self.active.reading))
        self.next_button = button("next", "Next command's output", lambda: self.step_block(1))
        self.previous_button = button("previous", "Previous command's output",
                                      lambda: self.step_block(-1))
        self.past_button = button("history", "Output of past commands", self.past_menu,
                                  "Past commands")
        self.view_hint = tk.Label(bar, bg=theme.TERM, fg=theme.TERM_MUTED, font=theme.UI_SMALL,
                                  anchor="e", padx=px(6))
        self.view_hint.pack(side="right")
        self.view_hint.bind("<Button-1>", lambda e: self.stop(self.shown_run()))
        self.tab_bar = tk.Frame(bar, bg=theme.TERM)
        self.tab_bar.pack(side="left")

        def fit(event):                      # leave room for the tabs
            wide = event.width > px(560)
            self.past_button.show_label(wide)
            if wide:
                self.view_hint.pack(side="right")
            else:
                self.view_hint.pack_forget()

        bar.bind("<Configure>", fit)

        # Only the active tab's page is packed in here at a time
        self.tab_body = tk.Frame(frame, bg=theme.TERM)
        self.tab_body.pack(fill="both", expand=True)

        self.blocks = []             # the commands in the Output tab: (mark, command)
        self.block_shown = 0         # which one is at the top
        self.blocks_made = 0
        self.output_tab = self.new_tab("output")
        self.spacer = None           # made by new_block
        self.output_tab.text.bind("<Configure>", lambda e: self.fit_spacer(), add="+")
        self.clear_output()
        self.select_tab(self.output_tab)

    def new_tab(self, kind, path=None, run=None):
        """Make a tab's page and its button in the bar."""
        tab = Tab(kind, path)
        tab.run = run
        is_file = kind in ("cat", "vi")
        tab.frame = tk.Frame(self.tab_body, bg=theme.TERM)
        tab.text = self.dark_text(tab.frame, wrap="word",
                                  undo=kind == "vi", spacing2=px(2), spacing3=px(2))
        tab.text.bind("<Configure>", lambda e: self.fit_margins(tab))
        yscroll = theme.scrollbar(tab.frame, tab.text.yview, look="Dark")
        yscroll.pack(side="right", fill="y")
        if not is_file:
            tab.text.configure(yscrollcommand=yscroll.set)
        else:
            # Files get line numbers, drawn beside the first row of each line
            # (a long line wraps over several rows, so it can be selected whole)
            tab.gutter = tk.Canvas(tab.frame, width=px(52), bg=theme.TERM,
                                   highlightthickness=0, bd=0)
            tab.gutter.pack(side="left", fill="y")

            def redraw(_event=None):
                tab.text.after_idle(self.update_gutter, tab)

            def on_scrolled(first, last):
                yscroll.set(first, last)
                redraw()

            tab.text.configure(yscrollcommand=on_scrolled)
            for event in ("<Configure>", "<KeyRelease>"):
                tab.text.bind(event, redraw, add="+")
        tab.text.pack(side="left", fill="both", expand=True)
        tab.text.bind("<Escape>", lambda e: self.back_to_console())
        self.app.bind_copy_keys(tab.text)

        if kind == "vi":
            def on_save(_event):
                # Ctrl+S = save and close (like :wq); :w saves and keeps it
                if self.save_tab(tab):
                    self.close_tab(tab, force=True)
                    # Carry on with the next vi tab (vi @), else the terminal
                    if self.active.kind == "vi":
                        self.active.text.focus_set()
                    else:
                        self.text.focus_set()
                return "break"
            tab.text.bind("<Control-s>", on_save)
            tab.text.bind("<Control-S>", on_save)
            tab.text.bind("<<Modified>>", lambda e: self.update_tab_title(tab))

        # The button in the bar: click the name to show it, x to close it
        tab.button = theme.TabButton(
            self.tab_bar, "", on_click=lambda: self.on_tab_click(tab),
            on_close=None if kind == "output" else lambda: self.close_tab(tab), look="Term")
        tab.button.pack(side="left", padx=(0, px(4)))

        self.tabs.append(tab)
        self.update_tab_title(tab)
        return tab

    def on_tab_click(self, tab):
        self.select_tab(tab)
        if tab.kind == "process":
            tab.text.focus_set()             # ready for Ctrl+C

    def select_tab(self, tab):
        if self.active is not None and self.active is not tab:
            self.active.frame.pack_forget()
        self.active = tab
        tab.frame.pack(fill="both", expand=True)
        for t in self.tabs:
            t.button.set_active(t is tab)
        self.update_hint()

    def close_tab(self, tab, force=False):
        """Close a file tab (asks first if it has unsaved edits), or a command's
        tab, which stops the command.

        The Output tab can't be closed; closing it just empties it.
        Returns True if the tab went away.
        """
        if tab.kind == "output":
            self.clear_output()
            return True
        if not force and self.has_unsaved(tab):
            if not messagebox.askyesno(
                "Unsaved changes",
                f"{tab.path.name} has unsaved changes.\nDiscard them?",
                parent=self.root,
            ):
                return False
        if tab.run is not None:
            tab.run.stop()
            if tab.run.before is not None:   # once it has really stopped
                self.root.after(1500, self.record, tab.run)
        tab.frame.destroy()
        tab.button.destroy()
        self.tabs.remove(tab)
        if self.active is tab:
            self.active = None
            self.select_tab(self.tabs[-1])
        self.update_hint()                   # the process button may go grey
        return True

    def find_tab(self, path):
        return next((t for t in self.tabs if t.path == path), None)

    def has_unsaved(self, tab):
        return tab.kind == "vi" and tab.text.edit_modified()

    def update_tab_title(self, tab):
        if tab.kind == "output":
            name = "Output"
        elif tab.kind == "process":
            line = tab.run.line
            name = line if len(line) <= 22 else line[:21] + "…"
            if tab.run.port:
                name = f"server :{tab.run.port}"
            if tab.run.ended:
                name += "  ✓" if tab.run.code == 0 and tab.run.stop_time is None else "  ✗"
        else:
            name = f"{tab.kind}: {tab.path.name}"
            if self.has_unsaved(tab):
                name += " *"
            if tab.kind == "vi" and not tab.path.exists():
                name += " [New]"
            if tab.binary:
                name += " [binary]"
        tab.button.set_text(name)
        if tab is self.active:
            self.update_hint()

    def update_hint(self):
        self.app.terminals.refresh()
        on_output = self.active.kind == "output"
        self.previous_button.set_enabled(bool(self.blocks) and not (on_output and self.block_shown == 0))
        self.next_button.set_enabled(on_output and self.block_shown < len(self.blocks) - 1)
        self.past_button.set_enabled(bool(self.blocks))
        run = self.shown_run()
        if run is not None:
            if run.stop_time is not None:
                text = "Stopping..."
            else:
                text = f"●  {run.seconds()}s   Stop (Ctrl+C)"
            self.view_hint.configure(text=text, fg="#FF9F0A", cursor="hand2")
            return
        hints = {
            "output": "",
            "cat": "read-only",
            "process": "ended",
            "vi": "Ctrl+S save+close",
        }
        self.view_hint.configure(text=hints[self.active.kind], fg=theme.TERM_MUTED,
                                 cursor="")

    def update_gutter(self, tab):
        """Draw the numbers of the lines being shown."""
        if tab.gutter is None or not tab.gutter.winfo_exists():
            return
        tab.gutter.delete("all")
        right = tab.gutter.winfo_width() - px(8)
        line = int(tab.text.index("@0,0").split(".")[0])
        last = int(tab.text.index(f"@0,{tab.text.winfo_height()}").split(".")[0])
        for number in range(line, last + 1):
            box = tab.text.dlineinfo(f"{number}.0")     # None: starts above the top
            if box:
                tab.gutter.create_text(right, box[1], text=str(number), anchor="ne",
                                       font=theme.MONO, fill="#6E6E73")

    def set_tab_text(self, tab, content, tag=None):
        if tab.gutter is not None:
            # Tk gets very slow wrapping a huge line (a big base64 blob)
            longest = max(map(len, content.split("\n")))
            tab.text.configure(wrap="none" if longest > MAX_WRAP else "word")
        tab.text.configure(state="normal")
        tab.text.delete("1.0", "end")
        tab.text.insert("1.0", content, tag)
        tab.text.edit_reset()            # clear undo history
        tab.text.edit_modified(False)
        tab.text.mark_set("insert", "1.0")
        tab.text.see("1.0")
        if tab.kind != "vi":
            tab.text.configure(state="disabled")
        self.update_gutter(tab)
        self.update_tab_title(tab)

    # The Output tab: one block per command, the newest at the bottom -------

    def mirror_to_output(self, s, tag=None):
        """Copy what a command prints into its block in the Output tab."""
        out = self.output_tab
        if not self.capture_started:
            self.capture_started = True
            self.new_block(self.capture_header)
            self.select_tab(out)
        self.append(out.text, s, tag, "tail")

    def new_block(self, header):
        """Start the output of one command: a coloured line, then what it
        prints. The earlier ones stay above it."""
        text = self.output_tab.text
        text.configure(state="normal")
        if not self.blocks:
            text.delete("1.0", "end")
            text.insert("1.0", "\n")
            # Empty space under the last output, so it can start at the top of
            # the page even when it is short. Older output is above it.
            self.spacer = tk.Frame(text, bg=theme.TERM, width=1, height=1)
            text.window_create("2.0", window=self.spacer)
            text.mark_set("tail", "1.0")     # output goes in here, before the spacer
        elif text.compare("tail", ">", "1.0"):
            if text.get("tail -1c") != "\n":
                text.insert("tail", "\n")
            text.insert("tail", "\n")
        self.blocks_made += 1
        mark = f"block{self.blocks_made}"
        text.mark_set(mark, "tail")
        text.mark_gravity(mark, "left")
        text.insert("tail", header, "header")
        text.configure(state="disabled")
        self.blocks.append((mark, header.strip()))
        self.show_block(len(self.blocks) - 1)

    def show_block(self, number):
        """Scroll so that this command's output starts at the top."""
        if self.blocks:
            self.block_shown = max(0, min(number, len(self.blocks) - 1))
            self.fit_spacer()
            self.output_tab.text.yview(self.blocks[self.block_shown][0])

    def fit_spacer(self):
        text = self.output_tab.text
        if self.blocks and text.winfo_height() > 1:
            used = text.count(self.blocks[-1][0], "tail", "update", "ypixels") or 0
            used = used[0] if isinstance(used, tuple) else used
            self.spacer.configure(height=max(1, text.winfo_height() - used))

    def step_block(self, step):
        if self.active is self.output_tab:
            self.show_block(self.block_shown + step)
        else:
            self.show_block(len(self.blocks) - 1)
        self.select_tab(self.output_tab)

    def past_menu(self):
        menu = tk.Menu(self.root, tearoff=0)

        def go(number):
            self.select_tab(self.output_tab)
            self.show_block(number)
            self.update_hint()

        for number in reversed(range(max(0, len(self.blocks) - PAST_COMMANDS), len(self.blocks))):
            command = self.blocks[number][1].split(">", 1)[-1]
            menu.add_command(label=command[:70], command=lambda number=number: go(number))
        menu.add_separator()
        menu.add_command(label="Clear the output", command=self.clear_output)
        button = self.past_button
        menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def clear_output(self):
        self.blocks.clear()
        self.block_shown = 0
        self.set_tab_text(self.output_tab, PLACEHOLDER, tag="placeholder")
        if self.active is not None:
            self.update_hint()

    def take_block(self):
        """Remove the newest block from the Output tab and return its text."""
        text = self.output_tab.text
        mark, _header = self.blocks.pop()
        shown = text.get(mark, "tail")
        if self.blocks:
            text.configure(state="normal")
            text.delete(mark, "tail")
            text.configure(state="disabled")
            self.show_block(len(self.blocks) - 1)
        else:
            self.clear_output()
        return shown

    # Reading view: for pages of sentences instead of code -------------------

    @staticmethod
    def is_wordy(content):
        """Mostly long lines of words, like notes or an article."""
        lines = [line for line in content.split("\n") if line.strip()]
        long = [line for line in lines if len(line) > 110 and line.count(" ") > len(line) / 12]
        return len(long) >= 2 and sum(map(len, long)) > sum(map(len, lines)) / 2

    def set_reading(self, tab, on):
        """A normal font with more room between lines and paragraphs."""
        tab.reading = on
        tab.text.configure(font=theme.READING if on else theme.MONO,
                           spacing2=px(5 if on else 2), spacing3=px(9 if on else 2))
        self.fit_margins(tab)
        if tab is self.output_tab:
            self.fit_spacer()
        tab.text.after_idle(self.update_gutter, tab)

    @staticmethod
    def fit_margins(tab):
        """Lines of about 80 letters are easiest to follow, so a wide page
        gets wide margins in the reading view."""
        space = (tab.text.winfo_width() - px(620)) // 2
        wanted = max(px(20), space) if tab.reading else px(12)
        if int(str(tab.text.cget("padx"))) != wanted:
            tab.text.configure(padx=wanted)

    def back_to_console(self):
        if self.app.terminals.full_height:
            self.app.terminals.set_full_height(False)
        self.text.focus_set()

    @staticmethod
    def append(text, s, tag=None, where="end-1c"):
        """Add output to the Output tab (at its "tail") or a command's tab."""
        follow = text.yview()[1] > 0.999         # not if you scrolled up to read
        text.configure(state="normal")
        text.insert(where, s, tag)
        if len(text.get(f"{where} linestart", where)) > MAX_WRAP or len(s) > MAX_WRAP:
            # Tk gets very slow wrapping a huge line, so that one stays unwrapped
            text.tag_add("huge", f"{where} -{len(s)}c linestart", where)
        extra = int(text.index("end").split(".")[0]) - MAX_OUTPUT_LINES
        if extra > 1000:
            text.delete("1.0", f"{extra}.0")
            text.insert("1.0", f"(only the last {MAX_OUTPUT_LINES:,} lines are kept)\n", "dim")
        text.configure(state="disabled")
        if follow and where != "tail":
            text.see("end")

    def open_file_tab(self, arg, editable):
        """Open a file in its own tab. Used by cat and vi."""
        name = arg.replace('"', "").strip()
        if not name:
            self.write(f"usage: {'vi' if editable else 'cat'} <file>\n", "error")
            return
        path = (self.cwd / name).resolve()

        if path.is_dir():
            self.write(f"{name}: is a folder\n", "error")
            return
        if not path.exists() and not editable:
            self.write(f"{name}: no such file\n", "error")
            return

        # Already open in vi: just show it (don't throw away the edits)
        existing = self.find_tab(path)
        if existing is not None and existing.kind == "vi":
            self.select_tab(existing)
            existing.text.focus_set()
            return

        for pane in self.app.terminals.items:
            other = pane.find_tab(path)
            if editable and pane is not self and other is not None and other.kind == "vi":
                self.write(f"{name}: already being edited in terminal {pane.number}\n", "error")
                return

        content, encoding, newline = "", "utf-8", "\r\n"   # defaults for a new file
        binary = False
        if path.exists():
            try:
                if path.stat().st_size > MAX_VIEW_SIZE:
                    self.write(f"{name}: file is larger than 5 MB\n", "error")
                    return
                data = path.read_bytes()
            except OSError as err:
                self.write(f"{name}: {err.strerror}\n", "error")
                return
            binary = b"\x00" in data[:8192]
        if binary:
            # Show the bytes the way vim does, but read-only: saving the
            # ^@ / <8f> stand-ins would write those characters, not the
            # original bytes, and break the file.
            content = binary_to_text(data[:MAX_BINARY_VIEW])
            editable = False
            note = "first 256 KB, " if len(data) > MAX_BINARY_VIEW else ""
            self.write(f"{name}: binary file, opened read-only ({note}"
                       "^@ = byte 0, <8f> = byte 0x8f)\n", "dim")
        elif path.exists():
            # Try UTF-8 first, then GBK (common for Chinese Windows files).
            # latin-1 accepts any bytes, so it is the last resort.
            # Keep a BOM only if the file had one: "utf-8-sig" also reads
            # BOM-less files, but would then add a BOM when saving.
            utf8 = "utf-8-sig" if data.startswith(codecs.BOM_UTF8) else "utf-8"
            for encoding in (utf8, "gbk", "latin-1"):
                try:
                    content = data.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
            newline = "\r\n" if b"\r\n" in data else "\n"
            content = content.replace("\r\n", "\n")

        if existing is not None:             # a cat tab
            if not editable:
                existing.binary = binary
                self.set_tab_text(existing, content)    # cat again = reload
                self.select_tab(existing)
                return
            self.close_tab(existing, force=True)        # becomes a vi tab

        tab = self.new_tab("vi" if editable else "cat", path)
        tab.binary = binary
        tab.encoding = encoding
        tab.newline = newline
        self.set_tab_text(tab, content)
        self.set_reading(tab, not binary and self.is_wordy(content))
        self.select_tab(tab)
        if editable:
            tab.text.focus_set()

    def save_tab(self, tab):
        """Write a vi tab to disk. Returns True if it worked."""
        content = tab.text.get("1.0", "end-1c").replace("\n", tab.newline)
        try:
            data = content.encode(tab.encoding)
        except UnicodeEncodeError:
            # e.g. a GBK file where you typed an emoji: switch to UTF-8
            tab.encoding = "utf-8"
            data = content.encode("utf-8")
        is_new = not tab.path.exists()
        old = None if is_new else grab(tab.path)
        try:
            tab.path.write_bytes(data)
        except OSError as err:
            messagebox.showerror("Save failed", str(err), parent=self.root)
            return False

        if is_new or old is None or not same(old.name, data):
            self.app.changes.add(f"vi {quote_if_needed(tab.path.name)}", tab.path.parent,
                                 [Change("added" if is_new else "changed", tab.path, old=old)])
            self.app.refresh_changes()
        tab.text.edit_modified(False)
        self.update_tab_title(tab)
        # A new file should appear in the GUI
        if tab.path.parent == self.app.current_path and not self.busy:
            self.app.load_directory(self.app.current_path)
        return True

    def cmd_colon(self, line):
        """vi's :w  :wq  :x  :q  :q!  for the vi tab being shown."""
        tab = self.active
        cmd = line[1:].strip()
        if tab is not None and tab.kind == "cat":
            # Read-only tabs (cat, binary files): :q closes, nothing saves
            if cmd in ("q", "q!", "wq", "x"):
                if cmd in ("wq", "x"):
                    self.write("E45: read-only file, closed without saving\n", "error")
                self.close_tab(tab, force=True)
            elif cmd == "w":
                self.write("E45: read-only file, can't save it\n", "error")
            else:
                self.write(f"E492: Not an editor command: {cmd}\n", "error")
            return
        if tab is None or tab.kind != "vi":
            self.write(f"{line}: no vi file is showing (click its tab first)\n", "error")
            return
        if cmd == "w":
            if self.save_tab(tab):
                self.write(f'"{tab.path.name}" written\n')
        elif cmd in ("wq", "x"):
            if self.save_tab(tab):
                self.close_tab(tab, force=True)
        elif cmd == "q":
            if self.has_unsaved(tab):
                self.write("E37: No write since last change (add ! to override)\n", "error")
            else:
                self.close_tab(tab, force=True)
        elif cmd == "q!":
            self.close_tab(tab, force=True)
        else:
            self.write(f"E492: Not an editor command: {cmd}\n", "error")

    def shut_down(self):
        """The terminal is being closed (TerminalTabs asked about unsaved edits)."""
        self.closed = True
        for run in self.all_running():
            run.stop()
        self.command_queue.clear()
        self.tabs.clear()
        self.console.destroy()
        self.viewer.destroy()

    # ------------------------------------------------------------------
    # Prompt and output
    # ------------------------------------------------------------------

    def write(self, s, tag=None, both=False):
        """Print to the console.

        While a command runs, its output goes to the Output tab instead, so
        it isn't shown twice. both=True puts it in both places (used for
        rm's y/N question, which is answered up here).
        """
        if tag == "error" and self.app.terminals.active not in (self, None):
            self.unseen_error = s.strip()    # shown by finish_command instead
        self.last_line = s.strip() or self.last_line
        if self.capture_header is not None:
            self.mirror_to_output(s, tag)
            if not both:
                return
        self.text.insert("end", s, tag)
        self.text.see("end")

    def prompt_text(self):
        """The folder, shortened to its last two names if it is long. The
        full path is in the address bar, and pwd prints it."""
        path = self.cwd
        if len(str(path)) <= MAX_PROMPT:
            return f"{path}>"
        for names in (path.parts[-2:], path.parts[-1:]):
            short = "…\\" + "\\".join(names)
            if len(short) <= MAX_PROMPT:
                return f"{short}>"
        return f"{short[:MAX_PROMPT - 1]}…>"

    def show_prompt(self):
        # "prompt_start" = where the prompt begins, "input_start" = where
        # the user's typing begins. Text before input_start is read-only.
        self.text.mark_set("prompt_start", "end-1c")
        self.text.mark_gravity("prompt_start", "left")
        self.write(self.prompt_text())
        self.text.mark_set("input_start", "end-1c")
        self.text.mark_gravity("input_start", "left")
        self.text.mark_set("insert", "end")

    def current_input(self):
        return self.text.get("input_start", "end-1c")

    def replace_input(self, new):
        self.text.delete("input_start", "end-1c")
        self.write(new, both=True)       # typed input always stays up here

    def on_path_change(self):
        """Called by the GUI when its folder changes."""
        self.app.terminals.refresh()
        if self.busy or self.pending_answer is not None:
            return   # the prompt will be drawn when the command finishes
        # Redraw the prompt line, keeping whatever the user had typed
        typed = self.current_input()
        self.text.delete("prompt_start", "end-1c")
        self.show_prompt()
        self.write(typed)

    # ------------------------------------------------------------------
    # Keeping the old output read-only
    # ------------------------------------------------------------------

    def before_input(self, index):
        return self.text.compare(index, "<", "input_start")

    def selection_touches_old_text(self):
        ranges = self.text.tag_ranges("sel")
        return bool(ranges) and self.before_input(ranges[0])

    def on_key(self, event):
        ctrl = event.state & 0x0004
        if ctrl:
            # Allow paste/cut/select-all and word movement (Ctrl+C has its
            # own handler, on_ctrl_c). Block the rest:
            # Tk's text box has Emacs-style keys (Ctrl+K deletes a line,
            # Ctrl+O inserts one...) that could damage the old output.
            allowed = {"v", "x", "a", "slash", "left", "right", "home", "end",
                       "control_l", "control_r"}
            return None if event.keysym.lower() in allowed else "break"
        if self.busy:
            return "break"       # no typing while a command runs
        if event.char and event.char.isprintable() or event.keysym == "Delete":
            if self.selection_touches_old_text():
                self.text.tag_remove("sel", "1.0", "end")
            if self.before_input("insert"):
                self.text.mark_set("insert", "end")
        return None

    def on_ctrl_c(self, event):
        """In a command's own tab: stops that command. Anywhere else: stops the
        running command. Never copies."""
        tab = next((t for t in self.tabs if t.text is event.widget), None)
        if tab is not None and tab.kind == "process":
            if tab.run.ended:
                self.close_tab(tab)
            else:
                self.stop(tab.run)
        elif self.running is not None:
            self.stop(self.running)
        elif self.pending_answer is not None:
            self.replace_input("^C")         # not "y", so the answer is no
            self.on_enter(None)
        elif self.reverting is not None:     # waiting for the Revert tab
            self.reverting.close()
            self.revert_closed()
        elif not self.busy and event.widget is self.text:
            self.write("^C\n")               # forget the typed line
            self.history_pos = len(self.history)
            self.show_prompt()
        return "break"

    def all_running(self):
        """The command in the terminal and those in their own tabs."""
        runs = [self.running] + [tab.run for tab in self.tabs]
        return [run for run in runs if run is not None and not run.ended]

    def shown_run(self):
        """What the Running / Stop text at the top right is about."""
        if self.active is not None and self.active.kind == "process":
            return None if self.active.run.ended else self.active.run
        return self.running

    def stop(self, run):
        if run is not None and run.stop_time is None:
            if run is self.running:
                self.command_queue.clear()   # e.g. the rest of a long Paste
            run.stop()
            self.update_hint()

    def on_backspace(self, _event):
        if self.busy:
            return "break"
        if self.text.tag_ranges("sel"):
            if self.selection_touches_old_text():
                return "break"
            return None
        if self.before_input("insert") or self.text.compare("insert", "==", "input_start"):
            return "break"
        return None

    def on_left(self, _event):
        if self.text.compare("insert", "<=", "input_start"):
            return "break"
        return None

    def on_home(self, _event):
        self.text.mark_set("insert", "input_start")
        return "break"

    def on_cut(self, _event):
        if self.busy or self.selection_touches_old_text():
            return "break"
        return None

    def on_paste(self, _event):
        if self.busy:
            return "break"
        if self.selection_touches_old_text():
            self.text.tag_remove("sel", "1.0", "end")
        if self.before_input("insert"):
            self.text.mark_set("insert", "end")
        return None

    def history_step(self, step):
        if self.busy or not self.history:
            return "break"
        self.history_pos = max(0, min(len(self.history), self.history_pos + step))
        entry = self.history[self.history_pos] if self.history_pos < len(self.history) else ""
        self.replace_input(entry)
        return "break"

    # ------------------------------------------------------------------
    # Running commands
    # ------------------------------------------------------------------

    def on_enter(self, _event):
        if self.busy:
            return "break"
        line = self.current_input().replace("\n", " ").strip()
        if self.pending_answer is not None and self.capture_header is not None:
            self.mirror_to_output(line)      # the typed y/N answer
        self.write("\n", both=True)          # end the line the user typed on
        self.output_start = self.text.index("end-1c")
        if self.pending_answer is None:
            # A new command: copy what it prints to the Output tab. Not for
            # :wq and friends, which would hide the vi tab they act on.
            if line and not line.startswith(":"):
                self.capture_header = f"{self.prompt_text()}{line}\n"
            self.capture_started = False

        # Answering a question (rm's y/N) instead of typing a new command
        if self.pending_answer is not None:
            answer_func, self.pending_answer = self.pending_answer, None
            self.busy = True
            answer_func(line.lower() in ("y", "yes"))     # False for Ctrl+C
            if self.running is None:
                self.finish_command()
            return "break"

        if line:
            self.history.append(line)        # kept with $sel, not expanded
        self.history_pos = len(self.history)

        self.busy = True
        self.typed_line = line               # before @ is expanded
        try:
            line = self.expand_sel(line)
        except ValueError as err:
            self.write(f"{err}\n", "error")
            self.finish_command()
            return "break"
        if self.capture_header is not None:
            # Show the expanded command, so you can see what $sel became
            self.capture_header = f"{self.prompt_text()}{line}\n"

        self.step_line = line
        if self.run_builtin(line):
            # zip carries on in the background, revert waits for the Revert tab
            if self.running is None and self.reverting is None:
                self.finish_command()
        else:
            self.run_external(line)
        return "break"

    def finish_command(self):
        said = self.last_line                # before the prompt is printed
        if self.capture_started:             # start reading at its first line
            self.show_block(len(self.blocks) - 1)
        if self.pending_answer is None:
            if self.notes:
                self.app.changes.add(self.step_line, self.cwd, self.notes)
                self.notes = []
                self.app.refresh_changes()
            self.capture_header = None
            # Refresh the GUI after every command (it may have made or
            # deleted files). Done while still busy, so on_path_change
            # doesn't redraw the prompt in the middle of the output.
            self.app.load_directory(self.app.current_path)
            if self.view is not None:
                self.view.follow(self.cwd)
            # ls <pattern> / find: paint the matches yellow in the GUI
            if self.pending_highlight is not None:
                count = (self.view or self.app).highlight(self.pending_highlight)
                self.app.status_var.set(f"{self.app.count_text(count)} highlighted")
                self.pending_highlight = None
        if self.unseen_error is not None:
            self.app.status_var.set(" ".join(self.unseen_error.split("\n")[0].split()))
            self.unseen_error = None
        self.busy = False

        # A question was asked: let the user type the answer right after it
        # instead of showing a new prompt
        if self.pending_answer is not None:
            self.text.mark_set("input_start", "end-1c")
            self.text.mark_set("insert", "end")
            if self.app.terminals.active is not self:
                self.came_from = self.app.terminals.active
                self.app.terminals.select(self)
            self.back_to_console()           # e.g. Delete in the GUI: answer here
            self.text.focus_force()
            return

        # Like cmd: a blank line after a command that printed something
        printed = self.text.compare("end-1c", ">", self.output_start)
        if printed:
            if self.text.get("end-2c", "end-1c") != "\n":
                self.write("\n")
            self.write("\n")
        self.show_prompt()

        # Commands sent by the GUI's buttons wait their turn here
        if self.command_queue:
            self.root.after(10, self.run_next_queued)
        elif self.saved_input:
            self.write(self.saved_input)     # give back what you were typing
            self.saved_input = None
        if self.came_from is not None and not self.command_queue:
            back, self.came_from = self.came_from, None      # answered: go back there
            if back in self.app.terminals.items and self.app.terminals.active is self:
                self.app.terminals.select(back)
                self.app.status_var.set(said)

    # ------------------------------------------------------------------
    # Commands sent by the file list (toolbar, sidebar)
    # ------------------------------------------------------------------

    def run_command(self, line):
        """Type line at the prompt and run it, as if you had. If a command
        is still running (or waiting for y/N), it runs after that."""
        self.command_queue.append(line)
        self.run_next_queued()

    def is_free(self):
        """False while a command runs, waits for y/N, or others are queued."""
        return not (self.busy or self.pending_answer is not None or self.command_queue)

    def run_next_queued(self):
        if self.busy or self.pending_answer is not None or not self.command_queue:
            return
        typed = self.current_input()
        if typed and self.saved_input is None:
            self.saved_input = typed         # put back after the queue is done
        self.replace_input(self.command_queue.pop(0))
        self.on_enter(None)

    def quote(self, name):
        return quote_if_needed(name)

    def names_for(self, paths):
        """Paths as you would type them here: relative to this folder if
        inside it, quoted if they have spaces."""
        cwd = self.cwd
        names = []
        for path in paths:
            name = str(path.relative_to(cwd)) if path.is_relative_to(cwd) else str(path)
            names.append(quote_if_needed(name))
        return " ".join(names)

    def cmd_compare(self, rest):
        """In a snapshot's terminal: what you changed in the copy."""
        if self.view is None:
            self.write("compare: this works in the terminal of a snapshot. Type snapshots,"
                       " double-click a step and click Open terminal\n", "error")
            return
        names = self.split_names(rest)
        try:
            lines = self.view.show_changes(self.to_path(names[0]) if names else None)
        except ValueError as err:
            self.write(f"compare: {err}\n", "error")
            return
        self.write("".join(f"{line}\n" for line in lines))

    def run_builtin(self, line):
        """Handle our own commands. Returns False if it isn't one of them."""
        if not line:
            return True

        if line.startswith(":"):
            self.cmd_colon(line)
            return True

        cd = CD_PATTERN.match(line)
        if cd:
            self.cmd_cd(cd.group(2))
            return True

        word, _, rest = line.partition(" ")
        word = word.lower()
        rest = rest.strip()

        if word == "ls":
            self.cmd_ls(rest)
        elif word == "pwd":
            self.write(f"{self.cwd}\n")
        elif word in ("cls", "clear"):
            self.text.delete("1.0", "end")
        elif word == "help":
            self.write(__doc__.split("\n\n", 1)[1])
        elif word == "rm":
            self.cmd_rm(rest)
        elif word == "trash":
            self.app.open_bin(rest.strip('"'))
        elif word == "restore":
            self.cmd_restore(rest)
        elif word in ("changes", "snapshots") and self.view is not None:
            self.write(f"{word}: {NOT_HERE}\n", "error")
        elif word == "compare" and (self.view is not None or not shutil.which("compare")):
            self.cmd_compare(rest)
        elif word == "changes":
            self.cmd_changes()
        elif word == "snapshots":
            self.app.open_snapshots()
        elif word == "revert":
            self.cmd_revert(rest)
        elif word == "web":
            self.cmd_web(rest)
        elif word == "app":
            if rest:
                self.app.open_app(rest.strip('"'))
            else:
                self.write("usage: app <name of a program, e.g. chrome or notepad>\n", "error")
        elif word == "find":
            self.cmd_find(rest)
        elif word in ("cat", "vi", "vim", "nano"):
            # Several files (vi @, vi a.txt b.txt) each get their own tab.
            # On its own (just  vi ) it opens the files selected in the GUI.
            names = self.split_names(rest)
            if not names:
                names = self.selected_names()
                if not names:
                    self.write(f"usage: {word} <file>   (or select files in the "
                               f"file list, then just {word})\n", "error")
                    return True
            for name in names:
                self.open_file_tab(name, editable=(word != "cat"))
            # Show the first one, so you work through them in order
            first = self.find_tab((self.cwd / names[0]).resolve())
            if len(names) > 1 and first is not None:
                self.select_tab(first)
                if first.kind == "vi":
                    first.text.focus_set()
        elif word == "close":
            self.close_tab(self.active)
        elif word == "exit":
            self.root.after_idle(self.app.terminals.close, self)
        elif word in UNIX_COMMANDS:
            getattr(self, f"cmd_{word}")(rest)     # mv, cp, grep... (unix_commands.py)
        else:
            return False
        return True

    # ------------------------------------------------------------------
    # $sel, find and Tab completion
    # ------------------------------------------------------------------

    def expand_sel(self, line, linux=False):
        """Replace $sel / @ with the files selected in the GUI.

        e.g. selecting a.txt and "my notes.txt" turns  rm @  into
        rm a.txt "my notes.txt". For a command going to Linux (linux=True)
        it is  rm a.txt 'my notes.txt'  with / instead of \\, since bash
        reads \\ as an escape. Raises ValueError if nothing is selected.
        """
        match = SEL_PATTERN.search(line)
        if not match:
            return line
        names = self.selected_names()
        if not names:
            raise ValueError(f"{match.group()}: nothing is selected in the file list")
        if linux:
            quoted = " ".join(shlex.quote(wsl_bridge.linux_path(n)) for n in names)
        else:
            quoted = " ".join(quote_if_needed(n) for n in names)
        return SEL_PATTERN.sub(lambda m: quoted, line)

    def selected_paths(self):
        """In the file list, or in the tab of this terminal's snapshot."""
        return (self.view or self.app).selected_paths()

    def selected_names(self):
        """Names of the files selected in the GUI (the list clicked last:
        the top file list or a result tab). sub\\notes.pdf for things under
        this folder, the full path otherwise."""
        cwd = self.cwd
        return [str(p.relative_to(cwd)) if p.is_relative_to(cwd) else str(p)
                for p in self.selected_paths()]

    def split_names(self, rest):
        """Split 'a.txt "my notes.txt"' into names, quotes removed.

        A whole unquoted line that is an existing file (vi my notes.txt)
        stays one name, as before.
        """
        if '"' not in rest and (self.cwd / rest).is_file():
            return [rest]
        try:
            words = shlex.split(rest, posix=False)
        except ValueError:
            words = [rest]
        return [w.replace('"', "") for w in words]

    def cmd_find(self, rest):
        """find <pattern>: search this folder and every folder inside it by
        name. Without * or ? it matches any name containing the text."""
        pattern = rest.replace('"', "").strip().lower()
        if not pattern:
            self.write("usage: find <name or pattern>   e.g.  find *.pdf\n", "error")
            return
        if not glob.has_magic(pattern):
            pattern = f"*{pattern}*"

        cwd = self.cwd
        found = []
        stopped = None
        deadline = time.monotonic() + FIND_SECONDS
        for folder, dirs, files in os.walk(cwd):      # unreadable folders are skipped
            dirs[:] = sorted((d for d in dirs if d.lower() not in FIND_SKIP), key=str.lower)
            for name in sorted(dirs + files, key=str.lower):
                if fnmatch.fnmatch(name.lower(), pattern):
                    found.append(Path(folder) / name)
            if len(found) >= FIND_LIMIT:
                stopped = f"stopped after {FIND_LIMIT} results"
                break
            if time.monotonic() > deadline:
                stopped = f"stopped after {FIND_SECONDS} seconds"
                break

        if not found:
            self.write("File Not Found\n", "error")
            return
        found = found[:FIND_LIMIT]
        # The list goes in a tab in the file list (bottom left)
        self.app.show_results(f"find {rest.strip()}", found, cwd)
        self.write(f"{len(found)} found: see the tab in the file list (bottom left)", "dim")
        self.write(f" ({stopped})\n" if stopped else "\n", "dim")

        # In the GUI, light up the rows here that are (or contain) a match
        tops = {cwd / path.relative_to(cwd).parts[0] for path in found}
        self.pending_highlight = sorted(tops)

    def on_tab(self, _event):
        """Complete the command, file or folder name being typed."""
        if self.busy:
            return "break"
        if self.before_input("insert"):
            self.text.mark_set("insert", "end-1c")

        # The word being typed: after the last space that isn't in quotes
        before = self.text.get("input_start", "insert")
        start, in_quote = 0, False
        for i, ch in enumerate(before):
            if ch == '"':
                in_quote = not in_quote
            elif ch == " " and not in_quote:
                start = i + 1
        typed = before[start:].replace('"', "")

        words = words_for(before[:start], typed, self.cwd) if '"' not in before[start:] else []
        if words:
            common = words[0] if len(words) == 1 else self.common_start(words)
            if len(words) > 1 and len(common) == len(typed):
                self.show_choices([(word, False) for word in words])
                return "break"
            self.complete(start, common + (" " if len(words) == 1 else ""))
            return "break"

        cut = max(typed.rfind("\\"), typed.rfind("/")) + 1
        folder_part, prefix = typed[:cut], typed[cut:]
        base = self.cwd / folder_part     # absolute C:\... works too
        try:
            entries = sorted(base.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            self.text.bell()
            return "break"
        only_folders = before[:start].strip().lower() in ONLY_FOLDERS
        matches = [p for p in entries if p.name.lower().startswith(prefix.lower())
                   and (p.is_dir() or not only_folders)]
        if not matches:
            self.text.bell()
            return "break"

        if len(matches) == 1:
            match = matches[0]
            completed = folder_part + match.name
            if match.is_dir() and quote_if_needed(completed) == completed:
                completed += "\\"            # ready to type the next part
        else:
            common = self.common_start([p.name for p in matches])
            if len(common) == len(prefix):       # can't go further: list them
                self.show_choices([(p.name, p.is_dir()) for p in matches])
                return "break"
            completed = folder_part + common

        self.complete(start, quote_if_needed(completed))
        return "break"

    @staticmethod
    def common_start(names):
        """What all these names begin with; capitals don't matter."""
        return names[0][:len(os.path.commonprefix([name.lower() for name in names]))]

    def complete(self, start, text):
        """Put text in place of the word being typed, which begins at start."""
        self.text.delete(f"input_start + {start} chars", "insert")
        self.text.insert("insert", text)
        self.text.see("insert")

    def show_choices(self, matches):
        """Tab with several matches, (name, is it a folder): list them in the Output tab."""
        out = self.output_tab
        if self.blocks and self.blocks[-1][1].startswith("Tab: "):
            self.take_block()                # only keep the latest choices
        self.new_block(f"Tab: {len(matches)} matches\n")
        for name, is_dir in matches[:500]:
            self.append(out.text, name + ("\\\n" if is_dir else "\n"),
                        "dir" if is_dir else None, "tail")
        self.show_block(len(self.blocks) - 1)
        self.select_tab(out)

    def cmd_cd(self, arg):
        arg = arg.replace('"', "").strip()   # Windows names can't contain "
        if arg.lower().startswith("/d"):          # cmd's "cd /d D:\..."
            arg = arg[2:].strip()
        if not arg:
            # Plain cd: go to the top of the drive (C:\). pwd still prints
            # the folder, and cd ~ goes to your user folder.
            arg = self.cwd.anchor if self.view is None else self.view.work.folder
        elif re.fullmatch(r"[A-Za-z]:", arg):
            arg += "\\"                            # cd d:  ->  D:\

        target = Path.home() if arg == "~" else self.cwd / arg
        if target.is_dir():
            was_in = self.view is not None and self.cwd.is_relative_to(self.view.work.folder)
            self.go_to(target)                    # the GUI follows from here
            if was_in and not self.cwd.is_relative_to(self.view.work.folder):
                self.write("You left the snapshot: commands here now change your real files."
                           " Type  cd  to go back.\n", "dim")
        else:
            self.write("The system cannot find the path specified.\n", "error")

    def cmd_ls(self, pattern):
        """ls [-l] [-t | -S | -X | --sort=name] [-r] [--format=long|list] [pattern or folder]

        -l prints sizes and dates. -a is accepted and ignored (hidden files
        are always shown). The sort options (-t newest first, -S biggest
        first, -X by extension, -r reversed) and --format also change how
        the file list sorts and shows its list; that is what the GUI's
        Sort and View buttons run.
        """
        words = pattern.split()
        letters = "".join(w[1:] for w in words if w.startswith("-") and not w.startswith("--"))
        options = dict(w[2:].partition("=")[::2] for w in words if w.startswith("--"))
        pattern = " ".join(w for w in words if not w.startswith("-")).replace('"', "")
        long = "l" in letters

        sort_key = options.get("sort")
        for letter, key in (("t", "time"), ("S", "size"), ("X", "extension")):
            if letter in letters:
                sort_key = key
        if sort_key is not None or "r" in letters:
            if sort_key not in ("name", "time", "size", "extension"):
                sort_key = "name"
            if self.view is None:            # a snapshot's tab keeps its own order
                self.app.set_sort(sort_key, "r" in letters)
        view = options.get("format")
        if view is not None and self.view is None:
            self.app.set_view("long" if view in ("long", "verbose") else "list")

        folder = self.cwd
        if pattern and not glob.has_magic(pattern) and (folder / pattern).is_dir():
            folder = (folder / pattern).resolve()      # ls sub  lists sub's contents
            pattern = ""
        try:
            order = () if self.view is None else (sort_key or "name", "r" in letters)
            items = self.app.sort_items(list(folder.iterdir()), *order)   # same as the GUI
        except PermissionError:
            self.write("Access is denied.\n", "error")
            return

        if pattern:
            items = [p for p in items if fnmatch.fnmatch(p.name.lower(), pattern.lower())]
            if not items:
                self.write("File Not Found\n", "error")
                return
            # A pattern: list the matches in a tab in the file list
            # (bottom left) and light them up in its file list
            self.pending_highlight = items
            if self.view is not None:        # its tab is there already
                self.write("".join(f"{p.name}\n" for p in items))
                return
            self.app.show_results(f"ls {pattern}", items, self.cwd)
            self.write(f"{self.app.count_text(len(items))} matched: "
                       "see the tab in the file list (bottom left)\n", "dim")
            return

        for p in items:
            if long:
                try:
                    st = p.stat()
                except OSError:
                    continue
                when = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
                size = "<DIR>" if p.is_dir() else f"{st.st_size:,}"
                self.write(f"{when}  {size:>14}  ")
            if p.is_dir():
                self.write(p.name + "\\\n", "dir")
            else:
                self.write(p.name + "\n")

    def cmd_rm(self, rest):
        # 1. Split into flags and names. posix=False keeps Windows
        #    backslashes; quotes ("my file.txt") are stripped below.
        try:
            words = shlex.split(rest, posix=False)
        except ValueError:
            self.write("rm: missing closing quote\n", "error")
            return
        flags = {c for w in words if w.startswith("-") for c in w[1:].lower()}
        names = [w.strip('"') for w in words if not w.startswith("-")]
        recursive, force = "r" in flags, "f" in flags
        cwd = self.cwd
        chosen = {}                  # name -> path, for a bare rm (the selection)
        if not names:
            # A bare rm deletes what is selected in the file list
            # (top list or a result tab), e.g. after  ls *.txt
            selected = self.selected_paths()
            if not selected:
                self.write("usage: rm [-r] [-f] <files>   "
                           "(or select files in the file list, then just rm)\n", "error")
                return
            for path in selected:
                shown = path.relative_to(cwd) if path.is_relative_to(cwd) else path
                chosen[str(shown)] = path
            names = list(chosen)

        # 2. Turn names (which may contain * or ?) into real paths
        targets = []
        for name in names:
            if name in chosen:       # selected: already a real path
                matches = [chosen[name]] if chosen[name].exists() else []
            elif glob.has_magic(name):
                matches = [cwd / m for m in glob.glob(name, root_dir=cwd)]
            else:
                matches = [cwd / name] if (cwd / name).exists() else []
            if not matches:
                if not force:
                    self.write(f"rm: cannot remove '{name}': No such file or folder\n", "error")
                continue
            for path in matches:
                path = path.resolve()
                if path == cwd or cwd.is_relative_to(path):
                    self.write(f"rm: refusing to remove '{name}': "
                               "it contains the current folder\n", "error")
                elif path.is_dir() and not recursive:
                    self.write(f"rm: cannot remove '{name}': is a folder (use rm -r)\n", "error")
                elif path not in targets:
                    targets.append(path)

        if not targets:
            return

        # 3. -f deletes straight away; otherwise show what will go and ask
        if force:
            self.delete_paths(targets)
            return

        self.mark_doomed(targets)
        for path in targets[:10]:
            shown = path.relative_to(cwd) if path.is_relative_to(cwd) else path
            self.write(f"  {shown}{chr(92) if path.is_dir() else ''}\n",
                       "dir" if path.is_dir() else None, both=True)
        if len(targets) > 10:
            self.write(f"  ... and {len(targets) - 10} more\n", both=True)
        # The question is answered up here, so it is shown up here too
        self.write(f"Move {len(targets)} item(s) to the Recycle Bin? [y/N] ", both=True)

        def on_answer(yes):
            if yes:
                self.delete_paths(targets)
            else:
                self.write("Cancelled.\n")
                self.app.load_directory(self.app.current_path)  # remove the red
        self.pending_answer = on_answer

    def cmd_web(self, rest):
        try:
            self.app.open_web(to_url(rest) if rest else None)
        except OSError as err:
            self.write(f"web: {err.strerror or err}\n", "error")

    def mark_doomed(self, paths):
        """Paint the rows about to be deleted red in the GUI: in the top
        list and in every result tab."""
        if self.view is not None:
            self.view.highlight(paths, "doomed")
        trees = [self.app.tree] + [t["tree"] for t in self.app.result_tabs if t["tree"]]
        for tree in trees:
            first = None
            for path in paths:
                iid = str(path)
                if tree.exists(iid):
                    tree.item(iid, tags=("doomed",))   # replaces the zebra colour
                    first = first or iid
            if first:
                tree.see(first)

    @staticmethod
    def why_kept(result):
        if result not in NOT_ALLOWED:
            return f"error {result}"
        if admin.is_admin():
            return "Windows protects it, even from an administrator"
        return "needs administrator rights: click ... in the toolbar, then Restart as administrator"

    def delete_paths(self, paths):
        result = to_bin(paths, self.app.free_name)
        gone = [p for p in paths if not p.exists()]
        left = [p for p in paths if p.exists()]

        if gone:
            self.write(f"Moved {len(gone)} item(s) to the Recycle Bin.\n")
        for p in left:
            self.write(f"rm: could not remove '{p.name}' ({self.why_kept(result)})\n", "error")

        self.notes += [Change("removed", path) for path in gone]
        self.close_tabs_in(gone)
        self.app.load_directory(self.app.current_path)
        self.app.refresh_bin()

    @staticmethod
    def to_bin(paths, free_name):
        return to_bin(paths, free_name)

    def close_tabs_in(self, gone):
        """Close tabs of deleted files (unless they have unsaved edits)."""
        for tab in list(self.tabs):
            if tab.path is not None and not self.has_unsaved(tab) and any(
                    tab.path.is_relative_to(path) for path in gone):
                self.close_tab(tab, force=True)

    def cmd_restore(self, rest):
        words = self.split_names(rest)
        if not words:
            self.write("usage: restore <name or date>...   (trash shows what is there)\n", "error")
            return
        items = recycle_bin.contents()
        chosen = []
        for word in words:
            found = recycle_bin.pick(items, word)
            if not found:
                self.write(f"restore: '{word}' is not in the Recycle Bin\n", "error")
            chosen += [item for item in found if item not in chosen]
        if len(chosen) <= 1 or not any(recycle_bin.is_day(word) for word in words):
            self.restore(chosen)
            return

        # A whole day can be hundreds of files: ask first
        self.write(f"Put {len(chosen)} items back where they were? [y/N] ", both=True)

        def on_answer(yes):
            if yes:
                self.restore(chosen)
            else:
                self.write("Cancelled.\n")
        self.pending_answer = on_answer

    def restore(self, items):
        done = 0
        for item in items:
            try:
                target = item.restore(self.app.free_name)
            except OSError as err:
                self.write(f"restore: '{item.was.name}': {err.strerror}\n", "error")
                continue
            done += 1
            self.notes.append(Change("added", target))
            if done <= 10:
                self.write(f"  {target}\n", "dir" if item.is_dir else None)
        if done > 10:
            self.write(f"  ... and {done - 10} more\n")
        if done:
            self.write(f"Restored {self.app.count_text(done)}.\n")
        self.app.load_directory(self.app.current_path)
        self.app.refresh_bin()

    def run_external(self, line):
        """Run a command in a background thread: with cmd.exe, or in Linux
        (WSL) if Windows doesn't know the command (see wsl_bridge.py)."""
        cwd = self.cwd
        where = wsl_bridge.where_to_run(line, cwd)
        if where != "windows":
            line = self.expand_sel(self.typed_line, linux=True)   # @ the bash way
            if self.capture_header is not None and not self.capture_started:
                self.capture_header = f"{self.prompt_text()}{line}\n"   # show what runs

        if where == "linux-window":
            # apt / sudo want a password: they get their own Linux window
            try:
                shown = wsl_bridge.open_window(line, cwd)
            except OSError as err:
                self.write(f"{err}\n", "error")
            else:
                self.write(f"Opened a Linux window running:  {shown}\n"
                           "Type your password there (it won't show as you type).\n", "dim")
            self.finish_command()
            return

        if where == "linux":
            self.write("(not a Windows command: running it in Linux via WSL)\n", "dim")

        before = self.app.changes.begin(line, cwd)
        self.start(Running(line, cwd, linux=where == "linux"), before)

    def start(self, run, before=None):
        """Show a command that now runs in the background, until it ends.
        before: the folder it works in, from Changes.begin."""
        run.before = before
        if before is not None:
            run.notes, self.notes = self.notes, []
        self.mirror_to_output("")        # show the command now, output or not
        self.running = run
        self.update_hint()
        self.root.after(10, self.poll_output)

    def poll_output(self):
        """Show what the running command printed, 20 times a second.

        Tkinter may only be touched from the main thread, so the command's
        own thread (running.py) collects the output and this picks it up.
        """
        if self.closed:
            return
        run = self.running
        finished = run.finished.is_set()     # before reading, to miss nothing
        text = run.read()
        if run.stop_time is not None:
            # Linux still starting up: the command was never sent to it
            if run.linux and run.linux_pid is None:
                finished = True
            if finished or self.gave_up(run):
                self.running = None
                self.record(run)
                self.text.insert("end-1c", "^C\n")
                self.write(*self.ending(run, finished))
                self.finish_command()
                self.update_hint()
                return
        elif text:
            self.write(text)
        elif finished:
            self.running = None
            self.record(run)
            if run.linux and run.code == 127:
                self.write(*self.ending(run))
            self.finish_command()            # also refreshes the GUI
            self.update_hint()
            return
        if run.stop_time is None and not finished and (run.port or run.takes_long(OWN_TAB_SECONDS)):
            self.move_to_own_tab(run)
            return
        self.update_hint()
        self.root.after(50, self.poll_output)

    def record(self, run):
        """The command has ended: see what it did to the files."""
        if run.before is not None:
            before, run.before = run.before, None
            self.app.changes.end(before, run.notes)
            self.app.refresh_changes()

    @staticmethod
    def gave_up(run):
        return time.monotonic() - run.stop_time > STOP_SECONDS

    @staticmethod
    def ending(run, finished=True):
        """How a command ended: (text, colour) for write or append."""
        if run.stop_time is not None:
            text = f"\nStopped after {run.seconds()}s (Ctrl+C)\n"
            if not finished:
                text += "It did not end in time and may still be running.\n"
            return text, "error"
        if run.linux and run.code == 127:        # bash's "command not found"
            return ("Not installed in Linux either. To install it:  "
                    f"apt install {wsl_bridge.first_word(wsl_bridge.without_linux(run.line))}\n"), "dim"
        if run.code:
            return f"\nEnded after {run.seconds()}s with exit code {run.code}\n", "error"
        return f"\nFinished after {run.seconds()}s\n", "dim"

    def move_to_own_tab(self, run):
        """The running command isn't done in a moment: give it its own tab, so
        the terminal and the Output tab are free again."""
        shown = self.take_block()
        for old in list(self.tabs):              # the same command, run before
            if old.run is not None and old.run.ended and old.run.line == run.line:
                self.close_tab(old)
        tab = self.new_tab("process", run=run)
        self.set_tab_text(tab, shown)
        tab.text.tag_add("header", "1.0", "2.0")     # the command itself
        self.capture_started = False
        self.select_tab(tab)
        self.running = None
        self.finish_command()
        self.poll_tab(tab)

    def poll_tab(self, tab):
        """Like poll_output, for a command in its own tab."""
        if self.closed or tab not in self.tabs:
            return                           # closed with x, which stopped it
        run = tab.run
        finished = run.finished.is_set()     # before reading, to miss nothing
        text = run.read()
        stopped = run.stop_time is not None
        if text and not stopped:
            self.append(tab.text, text)
        elif finished or stopped and self.gave_up(run):
            run.ended = True
            self.record(run)
            if stopped and finished and run.port:
                had_focus = self.app.focused() is tab.text
                self.close_tab(tab)          # a stopped server has nothing more to say
                if had_focus:
                    self.text.focus_set()
            else:
                self.append(tab.text, *self.ending(run, finished))
                self.update_tab_title(tab)
            self.update_hint()
            if self.is_free():               # it may have made files
                self.app.load_directory(self.app.current_path)
            return
        elif run.port and not tab.shows_port:
            tab.shows_port = True
            self.update_tab_title(tab)
        self.update_hint()
        self.root.after(50, self.poll_tab, tab)
