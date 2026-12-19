"""Which files each command added, removed or moved, so that it can be undone.

project8's own commands (rm, mv, mkdir ...) say what they did. For every other
command the folder is compared before and after, so it doesn't matter what the
command was. What is inside a file is not kept: a changed file is listed, but
not put back (that is what Git is for).

A file a command deletes is gone before we can look. So each file gets a second
name (a "hard link") in our own folder first. That takes no extra space, and
the content stays until its last name is deleted.
"""

import os
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path

import recycle_bin

KEEP_IN = Path(os.environ["LOCALAPPDATA"]) / "project8" / "undo"
LIMIT = 2000                      # files in a folder; with more, only its top level is compared
LIMIT_AFTER = 50_000              # a command may add many
LINK_SECONDS = 1.5                # at most this long before a command starts
NOT_INSIDE = {".git", "node_modules", "__pycache__", ".venv", "venv"}   # huge, not looked into
READ_ONLY, IN_THE_CLOUD = 0x1, 0x1000 | 0x400000      # files that don't get a second name


class Seen:
    """A file or folder at one moment."""

    def __init__(self, entry):
        info = entry.stat(follow_symlinks=False)
        is_link = entry.is_symlink() or entry.is_junction()
        self.is_dir = entry.is_dir(follow_symlinks=False) or entry.is_junction()
        self.closed = is_link or (self.is_dir and entry.name in NOT_INSIDE)
        self.look = None if self.is_dir else (info.st_size, info.st_mtime_ns)
        self.linkable = not (self.is_dir or is_link
                             or info.st_file_attributes & (READ_ONLY | IN_THE_CLOUD))


def scan(folder, deep, limit):
    """{path: Seen} for what is in folder, or None if that is too much."""
    found, todo = {}, [str(folder)]
    while todo:
        try:
            with os.scandir(todo.pop()) as entries:
                for entry in entries:
                    try:
                        seen = found[entry.path] = Seen(entry)
                    except OSError:
                        continue                 # gone this moment
                    if deep and seen.is_dir and not seen.closed:
                        todo.append(entry.path)
                    if len(found) > limit:
                        return None
        except OSError:
            continue                             # no right to look in there
    return found


class Keeper:
    """The second names. They are deleted when project8 closes."""

    def __init__(self):
        self.folder = None
        self.lock = None
        self.links = {}               # path -> (look, second name)
        self.number = 0

    def open(self):
        KEEP_IN.mkdir(parents=True, exist_ok=True)
        for old in KEEP_IN.iterdir():            # left behind by a crash
            try:
                (old / "open").unlink(missing_ok=True)     # fails while its project8 is open
                shutil.rmtree(old)
            except OSError:
                continue
        self.folder = Path(tempfile.mkdtemp(dir=KEEP_IN))
        # pylint: disable-next=consider-using-with
        self.lock = open(self.folder / "open", "w", encoding="utf-8")

    def keep(self, seen_files, in_use):
        """Second names for these files: {path: second name}. Those nobody
        needs any more (in_use: still needed) are deleted."""
        if self.folder is None:
            self.open()
        until = time.monotonic() + LINK_SECONDS
        links = {}
        for path, seen in seen_files.items():
            if not seen.linkable:
                continue
            look, link = self.links.get(path, (None, None))
            if look != seen.look and time.monotonic() < until:
                self.number += 1
                link = str(self.folder / str(self.number))
                try:
                    os.link(path, link)
                except OSError:                  # another drive, or not allowed
                    continue
                look = seen.look
            if look == seen.look:
                links[path] = (look, link)
        wanted = {link for _, link in links.values()} | in_use
        unused = [link for _, link in self.links.values() if link not in wanted]
        self.links = links
        if unused:
            threading.Thread(target=self.forget, args=(unused,), daemon=True).start()
        return {path: link for path, (_, link) in links.items()}

    @staticmethod
    def forget(links):
        for link in links:
            try:
                os.unlink(link)
            except OSError:
                pass

    def close(self):
        if self.folder is not None:
            self.lock.close()
            shutil.rmtree(self.folder, ignore_errors=True)
            self.folder = None


class Change:
    """One thing that happened to one file or folder."""

    def __init__(self, kind, path, to=None, kept=None, undoes=None):
        self.kind = kind              # "added", "removed", "moved" or "changed"
        self.path = Path(path)
        self.to = to                  # moved: the new place
        self.kept = kept              # removed: [(path, is_dir, second name or None)],
        #                               or None when it is in the Recycle Bin
        self.undoes = undoes          # the Change this one took back
        self.when = time.time()
        self.reverted = False

    def places(self):
        return [self.path] + ([self.to] if self.to else [])

    def lost(self):
        """Files in it that can't be brought back."""
        return [path for path, is_dir, link in self.kept or () if not is_dir and link is None]

    def possible(self):
        if self.kind == "changed":
            return False
        return not self.kept or len(self.lost()) < len(self.kept)

    def what(self, shown):
        return f"moved to {shown(self.to)}" if self.kind == "moved" else self.kind

    def will(self):
        """What reverting does with it."""
        if self.reverted:
            return "reverted"
        if self.kind == "added":
            return "move it to the Recycle Bin"
        if self.kind == "moved":
            return "move it back"
        if self.kind == "changed":
            return "nothing: old content isn't kept"
        if not self.possible():
            return "can't: it wasn't kept"
        lost = len(self.lost())
        return "bring it back" + (f", except {lost} in it" if lost else "")


class Step:
    """One command and what it did."""

    def __init__(self, number, line, folder, changes, note=""):
        self.number = number
        self.line = line
        self.folder = Path(folder)
        self.changes = changes
        self.note = note

    def shown(self, path):
        return str(path.relative_to(self.folder)) if path.is_relative_to(self.folder) else str(path)

    def reverted(self):
        possible = [change for change in self.changes if change.possible()]
        return bool(possible) and all(change.reverted for change in possible)


class Before:
    """A folder just before a command starts."""

    def __init__(self, line, folder, deep, files, links, step_count):
        self.line = line
        self.folder = folder
        self.deep = deep
        self.files = files
        self.links = links
        self.step_count = step_count


def _inside(one, other):
    """Is one the same place as other, or in it?"""
    return Path(str(one).lower()).is_relative_to(str(other).lower())


class Changes:
    """The steps of all project8 terminals, until the window closes."""

    def __init__(self):
        self.steps = []
        self.keeper = Keeper()
        self.open = []                # Before, for commands still running
        self.missed = set()           # folders where commands could not be recorded

    # Recording --------------------------------------------------------

    def begin(self, line, folder):
        """Call just before a command starts. None: it can't be recorded."""
        folder = Path(folder)
        files, deep = None, True
        if not str(folder).startswith("\\\\"):   # Linux and network folders are too slow
            files = scan(folder, True, LIMIT)
            if files is None:
                files, deep = scan(folder, False, LIMIT), False
        if files is None:
            self.missed.add(folder)
            return None
        try:
            links = self.keeper.keep(files, self._in_use())
        except OSError:                          # no room for our folder: go without
            links = {}
        before = Before(line, folder, deep, files, links, len(self.steps))
        self.open.append(before)
        return before

    def _in_use(self):
        links = {link for before in self.open for link in before.links.values()}
        for step in self.steps:
            for change in step.changes:
                links.update(link for _, _, link in change.kept or () if link)
        return links

    def end(self, before, told=()):
        """Call when the command has ended. told: changes it reported itself."""
        self.open.remove(before)
        after = scan(before.folder, before.deep, LIMIT_AFTER)
        if after is None:
            self.missed.add(before.folder)
            found = []
        else:
            # Not what other commands did meanwhile: they have their own step
            others = [place for step in self.steps[before.step_count:]
                      for change in step.changes for place in change.places()]
            found = [change for change in self._compare(before, after)
                     if not any(_inside(change.path, place) for place in others)
                     and not any(change.kind == known.kind and _inside(change.path, known.path)
                                 for known in told)]
        note = "" if before.deep else "big folder: top level only"
        return self.add(before.line, before.folder, [*told, *found], note)

    @staticmethod
    def _compare(before, after):
        removed = [path for path in before.files if path not in after]
        added = [path for path in after if path not in before.files
                 and os.path.basename(path) != "__pycache__"]
        gone, new = set(removed), set(added)
        inside = {}                   # removed folder at the top -> everything in it
        for path in sorted(removed, key=len):
            top = path
            while os.path.dirname(top) in gone:
                top = os.path.dirname(top)
            seen = before.files[path]
            # A folder we didn't look into can't be brought back
            is_dir = seen.is_dir and not seen.closed and before.deep
            inside.setdefault(top, []).append((Path(path), is_dir, before.links.get(path)))
        found = [Change("removed", top, kept=kept) for top, kept in inside.items()]
        found += [Change("added", path) for path in sorted(added)
                  if os.path.dirname(path) not in new]
        found += [Change("changed", path) for path, seen in before.files.items()
                  if path in after and seen.look != after[path].look]
        return found

    def add(self, line, folder, changes, note=""):
        if not changes:
            return None
        for change in changes:
            # Reverting a revert puts the first one in effect again, and so on
            undone, reverted = change.undoes, True
            while undone is not None:
                undone.reverted = reverted
                undone, reverted = undone.undoes, not reverted
        step = Step(len(self.steps) + 1, line, folder, changes, note)
        self.steps.append(step)
        return step

    # Reverting --------------------------------------------------------

    def numbers(self, text):
        """'5', '5-7' or '5,7' -> [5], [5, 6, 7], [5, 7]"""
        chosen = set()
        for part in text.split(","):
            match = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
            if not match:
                raise ValueError(f"'{text}' is not a step, like 5 or 5-7")
            first, last = sorted((int(match[1]), int(match[2] or match[1])))
            if first < 1 or last > len(self.steps):
                raise ValueError(f"there is no step {first if first < 1 else last}"
                                 " (type changes to see them)")
            chosen.update(range(first, last + 1))
        return sorted(chosen)

    def can_revert(self, numbers):
        """What can be taken back in these steps, newest first: [(step, change)]."""
        steps = [self.steps[number - 1] for number in numbers]
        in_steps = {id(change) for step in steps for change in step.changes}
        return [(step, change) for step in reversed(steps) for change in reversed(step.changes)
                if change.possible() and not change.reverted
                # 5-8, where 8 took back 5: nothing is left to do for either
                and not (change.undoes is not None and id(change.undoes) in in_steps)]

    def in_the_way(self, chosen, offered):
        """Why these can't be taken back: a later step, still in effect, used
        the same file. "" if nothing is in the way."""
        taken = {id(change) for _, change in chosen}
        listed = {id(change) for _, change in offered}
        for step, change in chosen:
            for later in self.steps[step.number:]:
                for other in later.changes:
                    if id(other) in taken or not self._same_file(change, other):
                        continue
                    name = step.shown(change.path)
                    if id(other) in listed:
                        return (f"Step {later.number} also used {name}."
                                f" Select {later.shown(other.path)} there too.")
                    return (f"Step {later.number} also used {name}. Press Ctrl+C, then type"
                            f" revert {step.number}-{later.number}")
        return ""

    @staticmethod
    def _same_file(change, later):
        """Did a later command, still in effect, use the same file?"""
        if later.reverted or later.undoes is not None or later.kind == "changed":
            return False
        return any(_inside(a, b) or _inside(b, a)
                   for a in change.places() for b in later.places())

    @staticmethod
    def take_back(change, to_bin, free_name, bin_items):
        """Undo one change. Returns the opposite Change; OSError says why not."""
        path = change.path
        if change.kind == "added":
            if not os.path.lexists(path):
                raise OSError("it is already gone")
            to_bin([path], free_name)
            if os.path.lexists(path):
                raise OSError("could not move it to the Recycle Bin (is it open somewhere?)")
            return Change("removed", path, undoes=change)
        if os.path.lexists(path):
            raise OSError("there is something with that name already")
        if change.kind == "moved":
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(change.to), str(path))
            return Change("moved", change.to, to=path, undoes=change)
        if change.kept is None:
            item = recycle_bin.find(bin_items, path, change.when)
            if item is None:
                raise OSError("it is no longer in the Recycle Bin")
            item.restore(free_name)
            bin_items.remove(item)
        else:
            for place, is_dir, link in change.kept:    # a folder comes before what is in it
                if is_dir:
                    place.mkdir(parents=True, exist_ok=True)
                elif link is not None:
                    place.parent.mkdir(parents=True, exist_ok=True)
                    os.link(link, place)
        return Change("added", path, undoes=change)
