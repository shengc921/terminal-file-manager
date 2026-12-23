"""Which files each command added, removed or moved, so that it can be undone.

project8's own commands (rm, mv, mkdir ...) say what they did. For every other
command the folder is compared before and after, so it doesn't matter what the
command was. revert does not put back what was inside a changed file; its old
content is in the Snapshots tab (snapshots.py).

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
from snapshots import BIGGEST, NOT_INSIDE, Memory, Snapshots, look_of, tree_of

KEEP_IN = Path(os.environ["LOCALAPPDATA"]) / "project8" / "undo"
LIMIT = 2000                      # files in a folder; with more, only its top level is compared
LIMIT_AFTER = 50_000              # a command may add many
LINK_SECONDS = 1.5                # at most this long before a command starts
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
        # Reading a file that is in the cloud would download it
        self.readable = not (self.is_dir or is_link or info.st_size > BIGGEST
                             or info.st_file_attributes & IN_THE_CLOUD)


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

    def __init__(self, kind, path, to=None, kept=None, undoes=None, old=None):
        self.kind = kind              # "added", "removed", "moved" or "changed"
        self.path = Path(path)
        self.to = to                  # moved: the new place
        self.kept = kept              # removed: [(path, is_dir, second name or None)],
        #                               or None when it is in the Recycle Bin
        self.undoes = undoes          # the Change this one took back
        # For the snapshot. changed: the old Content, or (second name, None).
        # removed: {path: Content} of the files in it
        self.old = old
        self.renamed = {}             # removed: files in it that only moved -> their new path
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
            return "nothing: see snapshots"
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

    def __init__(self, line, folder, deep, files, links, contents, step_count):
        self.line = line
        self.folder = folder
        self.deep = deep
        self.files = files
        self.links = links
        self.contents = contents      # {path: Content} of the small files
        self.step_count = step_count


def _inside(one, other):
    """Is one the same place as other, or in it?"""
    return Path(str(one).lower()).is_relative_to(str(other).lower())


class Changes:
    """The steps of all project8 terminals, until the window closes."""

    def __init__(self):
        self.steps = []
        self.keeper = Keeper()
        self.memory = Memory()
        self.snapshots = Snapshots()
        # Numbers go on where the last project8 stopped, so that step 12 is the
        # same one in Changes and in Snapshots
        self.first = self.snapshots.last_number() + 1
        self.open = []                # Before, for commands still running
        self.missed = set()           # folders where commands could not be recorded

    def close(self):
        self.snapshots.close()                   # first: it may still read second names
        self.keeper.close()

    # Recording --------------------------------------------------------

    def begin(self, line, folder):
        """Call just before a command starts. None: it can't be recorded."""
        folder = Path(folder)
        if self.snapshots.is_workspace(folder):
            return None                          # compare shows what happened there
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
        before = Before(line, folder, deep, files, links, self.memory.read(files), len(self.steps))
        self.open.append(before)
        return before

    def _in_use(self):
        links = {link for before in self.open for link in before.links.values()}
        for step in self.steps:
            for change in step.changes:
                links.update(link for _, _, link in change.kept or () if link)
                if isinstance(change.old, tuple):
                    links.add(change.old[0])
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
        seen = None if after is None else (before.files, after, before.deep)
        return self.add(before.line, before.folder, [*told, *found], note, seen)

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
        found = [Change("removed", top, kept=kept, old=before.contents)
                 for top, kept in inside.items()]
        Changes._find_renamed(found, added)
        found += [Change("added", path) for path in sorted(added)
                  if os.path.dirname(path) not in new]
        found += [Change("changed", path, old=Changes._old_content(before, path))
                  for path, seen in before.files.items()
                  if path in after and seen.look != after[path].look]
        return found

    @staticmethod
    def _old_content(before, path):
        if path in before.contents:
            return before.contents[path]
        link = before.links.get(path)            # some programs write a new file and
        try:                                     # swap it in: then the link is the old one
            if link and look_of(link) == before.files[path].look:
                return link, None
        except OSError:
            pass
        return None

    @staticmethod
    def _find_renamed(removed, added):
        """Windows gives each file a number that stays when it gets another name.
        The second name of a removed file still knows it."""
        links = {path: (change, link) for change in removed
                 for path, _, link in change.kept if link}
        if not links or not added or len(added) > LIMIT:
            return
        numbers = {}
        for path in added:
            try:
                numbers[os.stat(path).st_ino] = path
            except OSError:
                continue
        for path, (change, link) in links.items():
            try:
                new = numbers.get(os.stat(link).st_ino)
            except OSError:
                continue
            if new:
                change.renamed[str(path)] = new

    def add(self, line, folder, changes, note="", seen=None):
        """seen: the scans before and after, and if they were deep. Commands of
        project8 itself have none: they know exactly what they did."""
        changes = [real for change in changes if (real := self._outside(change))]
        if not changes:
            return None
        if self.snapshots.is_workspace(folder):         # typed there, but it did more
            folder, seen = changes[0].path.parent, None
        for change in changes:
            # Reverting a revert puts the first one in effect again, and so on
            undone, reverted = change.undoes, True
            while undone is not None:
                undone.reverted = reverted
                undone, reverted = undone.undoes, not reverted
        step = Step(self.first + len(self.steps), line, folder, changes, note)
        self.steps.append(step)
        self.snapshots.save(step, *self._lists(step.folder, seen))
        return step

    def _outside(self, change):
        """What this change means for your real files: None if it was all in the
        copy of a snapshot. A file moved out of a copy is new."""
        inside = [self.snapshots.is_workspace(place) for place in change.places()]
        if all(inside):
            return None
        if change.kind == "moved" and inside[0]:
            return Change("added", change.to)
        return change

    @staticmethod
    def _lists(folder, seen):
        """What was in the folder before and after, for the snapshot."""
        if seen is None:
            if str(folder).startswith("\\\\"):
                return None, None
            after, deep = scan(folder, True, LIMIT), True
            if after is None:
                after, deep = scan(folder, False, LIMIT), False
            return None, None if after is None else (tree_of(folder, after, deep), deep)
        before, after, deep = seen
        deep = deep and len(after) <= 2 * LIMIT
        return ((tree_of(folder, before, deep), deep), (tree_of(folder, after, deep), deep))

    # Reverting --------------------------------------------------------

    def numbers(self, text):
        """'5', '5-7' or '5,7' -> [5], [5, 6, 7], [5, 7]"""
        chosen = set()
        for part in text.split(","):
            match = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
            if not match:
                raise ValueError(f"'{text}' is not a step, like 5 or 5-7")
            first, last = sorted((int(match[1]), int(match[2] or match[1])))
            end = self.first + len(self.steps) - 1
            if first < self.first or last > end:
                raise ValueError(f"there is no step {last if last > end else first}"
                                 " since project8 was opened (type changes to see them)")
            chosen.update(range(first, last + 1))
        return sorted(chosen)

    def can_revert(self, numbers):
        """What can be taken back in these steps, newest first: [(step, change)]."""
        steps = [self.steps[number - self.first] for number in numbers]
        in_steps = {id(change) for step in steps for change in step.changes}
        return [(step, change) for step in reversed(steps) for change in reversed(step.changes)
                if change.possible() and not change.reverted
                # 5-8, where 8 took back 5: nothing is left to do for either
                and not (change.undoes is not None and id(change.undoes) in in_steps)]

    def with_later(self, pairs):
        """These changes and every later one, still in effect, that used the
        same files: after  touch a  and  mv a b , a can't go before b is a
        again. And what used b after that, and so on. Newest first."""
        taken = {id(change) for _, change in pairs}
        found, todo = list(pairs), list(pairs)
        while todo:
            step, change = todo.pop()
            for later in self.steps[step.number - self.first + 1:]:
                for other in later.changes:
                    if id(other) not in taken and self._same_file(change, other):
                        taken.add(id(other))
                        found.append((later, other))
                        todo.append((later, other))
        return [(step, change) for step in reversed(self.steps)
                for change in reversed(step.changes) if id(change) in taken]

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
