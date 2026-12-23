"""The commands  changes  and  revert , and their tabs under the file list.

    changes      only shows what each command did
    revert 5     1. the terminal waits (Ctrl+C cancels)
                 2. the Revert tab lists what can be taken back; you select
                    some of it and click the button. Later steps that used the
                    same files are in the list too, and go back with them
                 3. the same terminal asks y/N, and only y does it

What happened is recorded in changes.py."""

import tkinter as tk
from tkinter import ttk

import recycle_bin
import shell_icons
import theme
from theme import px

NOT_HERE = ("not in a snapshot's terminal. Type compare to see what you changed here,"
            " or go to another terminal tab")
WAITING = "Waiting: select files in the Revert tab. Ctrl+C cancels.\n"


def steps_text(numbers):
    """[3] -> 'Step 3', [3, 6] -> 'Steps 3, 6'"""
    return f"Step{'s' if len(numbers) > 1 else ''} {', '.join(map(str, numbers))}"


class Revert:
    """One revert command, from the waiting to the answer. Made by start()."""

    def __init__(self, app, terminal, line, folder):
        self.app = app
        self.terminal = terminal      # asks with ask_revert(text); revert_closed() ends it
        self.line = line
        self.folder = folder          # where the terminal is
        self.offered = []             # what the tab lists: [(step, change)]
        self.added = []               # numbers of the steps in it that were not typed
        self.chosen = []

    def choose(self, pairs):
        """The button. Returns why it can't be done, or "" when the terminal asks."""
        wanted = {step.number for step, _ in pairs}
        pairs = self.app.changes.with_later(pairs)
        for step, change in pairs:
            if not change.possible():
                return (f"Can't: step {step.number} removed {step.shown(change.path)} later,"
                        " and it wasn't kept.")
            if (step, change) not in self.offered:
                return (f"Step {step.number} just used {step.shown(change.path)} too."
                        " Press Ctrl+C and type the command again.")
            if any(self.folder.is_relative_to(place) for place in change.places()):
                return f"The terminal is inside {step.shown(change.path)}. Cancel and go out of it first."
        self.chosen = pairs
        lines = [f"  {step.number}  {step.shown(change.path)}: {change.will()}\n"
                 for step, change in pairs[:10]]
        if len(pairs) > 10:
            lines.append(f"  ... and {len(pairs) - 10} more\n")
        extra = sorted({step.number for step, _ in pairs} - wanted)
        if extra:
            lines.append(f"({steps_text(extra)} used the same files later,"
                         " so that goes back too)\n")
        self.terminal.ask_revert(
            "".join(lines) + f"Revert {self.app.count_text(len(pairs))}? [y/N] ")
        return ""

    def answer(self, yes):
        """Do it, or not. Returns what to print."""
        self.close()
        if not yes:
            return "Cancelled.\n"
        said, notes = "", []
        in_bin = recycle_bin.contents() if any(
            change.kind == "removed" and change.kept is None for _, change in self.chosen) else []
        panes = [pane for pane in self.app.terminals.items if not pane.real]
        for step, change in self.chosen:
            try:
                notes.append(self.app.changes.take_back(
                    change, self.to_bin, self.app.free_name, in_bin))
            except OSError as err:
                said += f"revert: {step.shown(change.path)}: {err.strerror or err}\n"
                continue
            for pane in panes:                       # files open in cat and vi tabs
                if change.kind == "moved":
                    pane.retarget_tabs(change.to, change.path)
                elif change.kind == "added":
                    pane.close_tabs_in([change.path])
        self.app.changes.add(self.line, self.folder, notes)
        self.app.refresh_bin()
        self.app.refresh_changes()
        return f"{said}Reverted {len(notes)} of {len(self.chosen)}.\n"

    @staticmethod
    def to_bin(paths, free_name):
        return recycle_bin.delete(paths, free_name, recycle_bin.recycle)

    def close(self):
        """Ended, for whatever reason: the tab goes away."""
        if self.app.reverting is self:
            self.app.reverting = None
            tab = self.app.tab_of(RevertView)
            if tab is not None:
                self.app.close_result_tab(tab)

    def tab_closed(self):
        """The user closed the tab: the terminal needn't wait any longer."""
        if self.app.reverting is self:
            self.app.reverting = None
            self.terminal.revert_closed()


def start(app, terminal, words, folder):
    """Show the Revert tab. ValueError says why it can't. No words: every step."""
    if terminal.view is not None:
        raise ValueError(NOT_HERE)
    if app.reverting is not None:
        raise ValueError("another terminal is busy with a revert. Finish that one first")
    if len(words) > 1:
        raise ValueError("type only the step, like  revert 5  or  revert 5-10 ."
                         " You choose the files in the Revert tab")
    changes = app.changes
    numbers = changes.numbers(words[0]) if words else range(changes.first, changes.first + len(changes.steps))
    job = Revert(app, terminal, " ".join(["revert", *words]), folder)
    job.offered = changes.can_revert(numbers)
    if not job.offered:
        raise ValueError("nothing to take back there (type changes to see why)")
    job.offered = changes.with_later(job.offered)
    job.added = sorted({step.number for step, _ in job.offered} - set(numbers))
    app.reverting = job
    view = RevertView(app.result_body, app, job)
    app.select_result_tab(app.add_result_tab("Revert", view, view.tree))


class RevertCommands:
    """Mixed into TerminalPane (cli_interface.py). RealTerminal has its own."""

    def cmd_changes(self):
        self.app.open_changes()
        if not self.app.changes.steps:
            self.write("No command has added, removed or moved a file yet.\n")

    def cmd_revert(self, rest):
        try:
            start(self.app, self, self.split_names(rest), self.cwd)
        except ValueError as err:
            self.write(f"revert: {err}\n", "error")
            return
        self.write(WAITING, both=True)
        self.reverting = self.app.reverting          # finish_command comes later

    def ask_revert(self, text):
        job = self.reverting

        def on_answer(yes):
            self.reverting = None
            self.write(job.answer(yes))
        self.write(text, both=True)
        self.pending_answer = on_answer
        self.finish_command()

    def revert_closed(self):
        """The tab was closed, or Ctrl+C was pressed. The window may be closing too."""
        def stop():
            if self.closed or self.reverting is None:
                return
            if self.pending_answer is not None:
                self.replace_input("^C")             # not "y", so the answer is no
                self.on_enter(None)
                return
            self.reverting = None
            self.write("Cancelled.\n")
            self.finish_command()
        self.root.after_idle(stop)


class StepsView(tk.Frame):
    """A list of steps, with what each did to files inside it."""

    COLUMNS = (("#0", "Step / file", 230), ("what", "What happened", 130),
               ("will", "Revert will", 200))

    def __init__(self, parent, app):
        super().__init__(parent, bg=theme.LIST)
        self.app = app
        self.rows = {}                # row -> (step, change or None for the step itself)
        self.bar = tk.Frame(self, bg=theme.LIST, padx=px(8), pady=px(4))
        self.bar.pack(fill="x")
        self.note = tk.Label(self.bar, bg=theme.LIST, fg=theme.MUTED, font=theme.UI_SMALL,
                             anchor="w", justify="left")

        self.tree = ttk.Treeview(self, columns=("what", "will"), style="Bin.Treeview")
        for col, text, width in self.COLUMNS:
            self.tree.heading(col, text=text, anchor="w")
            self.tree.column(col, width=px(width), minwidth=px(60), anchor="w")
        self.tree.tag_configure("done", foreground=theme.FAINT)
        scroll = theme.scrollbar(self, self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)

    def add_step(self, step, changes, is_open):
        count = len(changes)
        done = step.reverted()
        row = self.tree.insert(
            "", "end", iid=str(step.number), text=f"{step.number}  {step.line}", open=is_open,
            values=(f"{count} change" + ("" if count == 1 else "s"),
                    "reverted" if done else step.note), tags=("done",) if done else ())
        self.rows[row] = (step, None)
        for change in changes:
            child = self.tree.insert(
                row, "end", text=step.shown(change.path),
                image=shell_icons.look_up(change.path, self.is_folder(change))[0],
                values=(change.what(step.shown), change.will()),
                tags=() if change.possible() and not change.reverted else ("done",))
            self.rows[child] = (step, change)

    @staticmethod
    def is_folder(change):
        if change.kept:
            return change.kept[0][1]
        if change.path.exists() or change.to:
            return any(place.is_dir() for place in change.places())
        return not change.path.suffix            # gone: a guess, only for the icon


class ChangesView(StepsView):
    """The Changes tab. Only for reading: nothing in it can be selected."""

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.tree.configure(selectmode="none")
        self.note.pack(side="left")

    def show(self):
        """Fill the list again, newest step first."""
        was_known = set(self.tree.get_children())
        was_open = {row for row in was_known if self.tree.item(row, "open")}
        self.tree.delete(*was_known)
        self.rows.clear()
        shell_icons.new_folder_shown()
        steps = self.app.changes.steps
        for step in reversed(steps):
            row = str(step.number)
            self.add_step(step, step.changes,
                          row in was_open or (step is steps[-1] and row not in was_known))
        missed = ", ".join(sorted(str(folder) for folder in self.app.changes.missed))
        self.note.configure(text=f"Not recorded: commands in {missed}" if missed
                            else "To take back a step, type its number:  revert 5")


class RevertView(StepsView):
    """The Revert tab: select what to take back, then click the button."""

    HINT = "Select what to take back. Nothing happens before you answer y."

    def __init__(self, parent, app, job):
        super().__init__(parent, app)
        self.job = job
        self.button = theme.IconButton(self.bar, "back", "Then answer y in the terminal",
                                       self.go, "Revert selected", look="List")
        self.button.pack(side="left")
        self.all = theme.IconButton(self.bar, "select_all", "Select everything (Ctrl+A)",
                                    self.select_all, "Select all", look="List")
        self.all.pack(side="left", padx=(px(4), 0))
        self.note.pack(side="left", padx=px(8), fill="x", expand=True)
        self.note.bind("<Configure>", lambda e: self.note.configure(wraplength=e.width))
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.tree.bind("<Control-a>", self.select_all)
        self.tree.bind("<Control-A>", self.select_all)
        app.bind_drag(self.tree)
        self.hint = self.HINT
        if job.added:
            self.hint = (f"{steps_text(job.added)} used the same files later,"
                         f" so also listed. {self.HINT}")
        shell_icons.new_folder_shown()
        steps = {}
        for step, change in job.offered:
            steps.setdefault(step.number, (step, []))[1].append(change)
        for step, changes in steps.values():
            self.add_step(step, changes[::-1], True)      # as in the Changes tab
        self.on_select()

    def chosen(self):
        """The selected files; a selected step means everything in it."""
        rows = set(self.tree.selection())
        return [self.rows[child] for row in self.tree.get_children()
                for child in self.tree.get_children(row) if row in rows or child in rows]

    def on_select(self, _event=None):
        if self.job.chosen:
            return                    # the terminal is asking now
        chosen = self.chosen()
        count = len(chosen)
        more = len(self.app.changes.with_later(chosen)) - count
        self.button.set_enabled(bool(count))
        self.note.configure(fg=theme.MUTED, text=f"{self.app.count_text(count)} selected" + (
            f", and {more} later on the same files" if more else "") if count else self.hint)
        if count:
            self.app.drop_selection()

    def select_all(self, _event=None):
        if str(self.tree.cget("selectmode")) != "none":
            self.tree.selection_set([row for row, (_, change) in self.rows.items() if change])
        return "break"

    def go(self):
        pairs = self.chosen()
        if not pairs:
            return
        problem = self.job.choose(pairs)
        if problem:
            self.note.configure(text=problem, fg="#FF99A4")
            return
        # Show what goes back with it as selected too
        self.tree.selection_set([row for row, pair in self.rows.items()
                                 if pair in self.job.chosen])
        # The terminal asks now. What it asks about must not change meanwhile.
        self.button.set_enabled(False)
        self.all.set_enabled(False)
        self.tree.configure(selectmode="none")
        for event in ("<ButtonPress-1>", "<B1-Motion>"):
            self.tree.unbind(event)
        self.note.configure(text="Answer y or n in the terminal", fg=theme.TEXT)

    def destroy(self):
        super().destroy()
        self.job.tab_closed()
