"""Snapshots: what was in the files before each command that changed them.

Before a command, small files of its folder are read into memory (Memory). Only
the old content of files the command really changed is written to the disk:

    steps\\12.json      what step 12 did, and to which files
    content\\<hash>.z    a file's old content, compressed; the same content is
                        kept only once, however many steps need it. Also the
                        list of all files in the folder, before and after
    open\\               copies being worked in (old_folder.py)
    out\\                copies for the clipboard, made by Ctrl+C

The last 100 steps are kept, also after project8 closes, and every step with a
bookmark. A snapshot is never put over a file: you get a copy of it."""

import hashlib
import json
import os
import queue
import shutil
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

import recycle_bin

FOLDER = Path(os.environ["LOCALAPPDATA"]) / "project8" / "snapshots"
STEPS = 100                       # kept, besides those with a bookmark
BIGGEST = 5 * 1024 ** 2           # a bigger file is not kept
ALL = 500 * 1024 ** 2             # for all snapshots together, compressed
ONE_STEP = 200 * 1024 ** 2
FILES = 2000                      # in one step
IN_MEMORY = 100 * 1024 ** 2
READ_SECONDS = 1                  # at most this long before a command starts
CLOSE_SECONDS = 10
AT_ONCE = 16                      # files read at the same time: the virus scanner takes its time
NOT_INSIDE = {".git", "node_modules", "__pycache__", ".venv", "venv"}   # huge, not looked into
PACKED = {".zip", ".7z", ".rar", ".gz", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".mp3",
          ".mp4", ".pdf", ".docx", ".pptx", ".xlsx"}      # compressed already


class Content:
    """What is in a file, ready to be stored."""

    def __init__(self, data, suffix=""):
        self.size = len(data)
        self.name = hashlib.sha256(data).hexdigest()
        self.data = data
        self.time = None              # when the file was last changed
        if suffix.lower() not in PACKED:
            small = zlib.compress(data, 1)
            if len(small) < len(data):
                self.name, self.data = self.name + ".z", small


def same(name, data):
    """Is data what the content with this name holds?"""
    return hashlib.sha256(data).hexdigest() == name.split(".")[0]


def look_of(path):
    info = os.stat(path)
    return info.st_size, info.st_mtime_ns


def grab(path, look=None):
    """The Content of a file. None: too big, unreadable, or (with look) not
    the same file any more as when it looked like that."""
    try:
        if os.path.getsize(path) > BIGGEST:
            return None
        with open(path, "rb") as file:
            changed = os.fstat(file.fileno()).st_mtime_ns
            data = file.read(BIGGEST + 1)
        if len(data) > BIGGEST or (look is not None and look_of(path) != look):
            return None
    except OSError:
        return None
    content = Content(data, os.path.splitext(path)[1])
    content.time = changed
    return content


class Memory:
    """The small files of the folders where commands run, before they run."""

    def __init__(self):
        self.known = {}               # path -> (look, Content)

    def read(self, files):
        """files: {path: changes.Seen}. Returns {path: Content}. What takes too
        long now is read before the next command."""
        until = time.monotonic() + READ_SECONDS
        looks = {path: seen.look for path, seen in files.items() if seen.readable}
        found = {path: known for path, known in self.known.items() if looks.get(path) == known[0]}
        used = sum(len(content.data) for _, content in found.values())
        # The files changed last are probably the ones being worked on
        todo = sorted(looks.keys() - found.keys(), key=lambda path: looks[path][1], reverse=True)
        with ThreadPoolExecutor(AT_ONCE) as pool:
            while todo and used < IN_MEMORY and time.monotonic() < until:
                now, todo = todo[:2 * AT_ONCE], todo[2 * AT_ONCE:]
                for path, content in zip(now, pool.map(lambda path: grab(path, looks[path]), now)):
                    if content is not None:
                        found[path] = (looks[path], content)
                        used += len(content.data)
        self.known = found
        return {path: content for path, (_, content) in found.items()}


class File(NamedTuple):
    """A line in the list of a folder."""
    kind: str                         # "file", "folder", or "closed": not looked into
    size: int = 0
    time: int = 0                     # last changed, in nanoseconds
    content: str = None               # the name of its content, if it is kept


def tree_of(folder, seen_files, deep):
    """{path in the folder: File}, from changes.scan. Without deep it only
    knows what is directly in the folder."""
    found, start = {}, len(str(folder).rstrip("\\")) + 1
    for path, seen in seen_files.items():
        name = path[start:]
        if not deep and "\\" in name:
            continue
        found[name] = (File("file", *seen.look) if not seen.is_dir
                       else File("folder" if deep and not seen.closed else "closed"))
    return found


def add_parents(tree, path):
    while path := os.path.dirname(path):
        tree.setdefault(path, File("folder"))


def tree_before(after, folder, entries, deep):
    """The list before a command: the one after it, with the changes undone."""
    tree = dict(after)

    def name_of(path):
        name = str(path.relative_to(folder)) if path.is_relative_to(folder) else None
        return name if name and (deep or "\\" not in name) else None

    def take(name):
        """Remove it, with what is in it: [(the rest of the path, File)]"""
        return [(one[len(name):], tree.pop(one)) for one in list(tree)
                if one == name or one.startswith(name + "\\")]
    for entry in entries:
        name, new = name_of(entry.path), entry.to and name_of(entry.to)
        if entry.kind == "added" and name:
            take(name)
        elif entry.to:
            for rest, file in take(new) if new else ():
                if name:
                    tree[name + rest] = file
    for entry in entries:
        name = name_of(entry.path)
        if name is None or entry.kind == "added" or (entry.is_dir and name in tree):
            continue
        tree[name] = (File("folder" if deep else "closed") if entry.is_dir else
                      File("file", entry.size or 0, entry.time or 0, entry.content))
        add_parents(tree, name)
    return tree


class Entry:
    """One file in a snapshot."""

    def __init__(self, path, kind, to=None, content=None, size=None, is_dir=False, time=None):
        self.path = Path(path)
        self.kind = kind              # "removed", "changed", "added" or "moved"
        self.to = Path(to) if to else None       # its new name, if this step gave it one
        self.content = content        # the name of the stored content, or None: not kept
        self.size = size
        self.is_dir = is_dir
        self.time = time              # when the old file was last changed

    def as_dict(self):
        return {"path": str(self.path), "kind": self.kind, "to": self.to and str(self.to),
                "content": self.content, "size": self.size, "is_dir": self.is_dir,
                "time": self.time}


class Snapshot:
    """One step, with the files it changed, or one you saved yourself."""

    def __init__(self, number, line, folder, when, entries, more=0, bookmark=None,
                 before=None, after=None, holds=()):
        self.number = number          # below 0: saved by you, not a step
        self.before = before          # names of the lists of the folder (File),
        self.after = after            # None in steps from before these were kept
        self.holds = holds            # more content that has to stay
        self.line = line
        self.folder = Path(folder)
        self.when = when
        self.entries = entries
        self.more = more              # files that were too many to keep
        self.bookmark = bookmark      # None: no bookmark. "" is one without a name

    def shown(self, path):
        return str(path.relative_to(self.folder)) if path.is_relative_to(self.folder) else str(path)

    def label(self):
        return f"before step {self.number}"

    def needs(self):
        """All content that has to stay for it."""
        return {entry.content for entry in self.entries if entry.content} | {
            name for name in (self.before, self.after, *self.holds) if name}

    def as_dict(self):
        return {"number": self.number, "line": self.line, "folder": str(self.folder),
                "when": self.when, "more": self.more, "bookmark": self.bookmark,
                "before": self.before, "after": self.after, "holds": list(self.holds),
                "entries": [entry.as_dict() for entry in self.entries]}


def moved_in(folder):
    """What is in this workspace but older than it. All that project8 or you
    made there is newer; a file keeps its age when it is moved."""
    start = folder.stat().st_birthtime_ns
    found, todo = [], [folder]
    while todo:
        with os.scandir(todo.pop()) as entries:
            for entry in entries:
                if os.stat(entry.path, follow_symlinks=False).st_birthtime_ns < start:
                    found.append(Path(entry.path))
                elif entry.is_dir(follow_symlinks=False) and not entry.is_junction():
                    todo.append(entry.path)
    return found


def _free_name(folder, name):
    target, number = folder / name, 2
    while os.path.lexists(target):
        target = folder / f"{Path(name).stem} ({number}){Path(name).suffix}"
        number += 1
    return target


class Snapshots:
    """All of them. Saving happens in a thread, so the window never waits."""

    def __init__(self, folder=None):
        self.folder = Path(folder or FOLDER)
        self.steps = []               # Snapshot, oldest first
        self.sizes = {}               # content name -> bytes on the disk
        self.version = 0              # goes up when something changed, for the tab
        self.problem = ""             # why the last one could not be saved
        self.lock = threading.RLock()
        self.jobs = queue.Queue()
        self.thread = None
        self.outs = 0
        self.locks = {}               # workspace -> a file held open while it is used
        self.load()

    # On the disk --------------------------------------------------------

    def load(self):
        for file in (self.folder / "steps").glob("*.json"):
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                data["entries"] = [Entry(**entry) for entry in data["entries"]]
                self.steps.append(Snapshot(**data))
            except (OSError, ValueError, KeyError, TypeError):
                continue              # a damaged file: the others still count
        self.steps.sort(key=lambda step: step.when)
        try:
            with os.scandir(self.folder / "content") as files:
                self.sizes = {file.name: file.stat().st_size for file in files}
        except OSError:
            pass
        shutil.rmtree(self.folder / "out", ignore_errors=True)
        work = self.folder / "open"
        for old in list(work.iterdir()) if work.is_dir() else ():
            self.remove_workspace(old)           # left behind by a crash
        self.clean()

    def last_number(self):
        return max([0, *(step.number for step in self.steps)])

    def _write(self, step):
        folder = self.folder / "steps"
        folder.mkdir(parents=True, exist_ok=True)
        unfinished = folder / f"{step.number}.unfinished"
        unfinished.write_text(json.dumps(step.as_dict(), ensure_ascii=False), encoding="utf-8")
        os.replace(unfinished, folder / f"{step.number}.json")

    def store(self, content):
        if content.name not in self.sizes:
            folder = self.folder / "content"
            folder.mkdir(parents=True, exist_ok=True)
            unfinished = folder / "unfinished"
            unfinished.write_bytes(content.data)
            os.replace(unfinished, folder / content.name)
            with self.lock:
                self.sizes[content.name] = len(content.data)

    def read(self, entry):
        """The old content, or None if it wasn't kept."""
        return entry.content and self.read_content(entry.content)

    def read_content(self, name):
        try:
            data = (self.folder / "content" / name).read_bytes()
            data = zlib.decompress(data) if name.endswith(".z") else data
        except (OSError, zlib.error):
            return None
        return data if same(name, data) else None

    def store_tree(self, tree):
        content = Content(json.dumps(tree, ensure_ascii=False, sort_keys=True).encode())
        self.store(content)
        return content.name

    def read_tree(self, name):
        data = name and self.read_content(name)
        return {path: File(*file) for path, file in json.loads(data).items()} if data else None

    def clean(self):
        """Remove the oldest steps, and content that no step needs any more."""
        with self.lock:
            plain = [step for step in self.steps if step.bookmark is None]
            for step in plain[:-STEPS]:
                self._drop(step)
            plain = plain[-STEPS:]
            used = self._used()
            # The newest always stays, even when bookmarks fill all the space
            while len(plain) > 1 and sum(self.sizes.get(name, 0) for name in used) > ALL:
                self._drop(plain.pop(0))
                used = self._used()
            for name in set(self.sizes) - used:
                try:
                    (self.folder / "content" / name).unlink(missing_ok=True)
                    del self.sizes[name]
                except OSError:
                    continue          # in use: next time

    def _used(self, bookmarks_only=False):
        return set().union(*(step.needs() for step in self.steps
                             if not (bookmarks_only and step.bookmark is None)))

    def _drop(self, step):
        try:
            (self.folder / "steps" / f"{step.number}.json").unlink(missing_ok=True)
        except OSError:
            return
        self.steps.remove(step)

    def space(self, bookmarks_only=False):
        with self.lock:
            return sum(self.sizes.get(name, 0) for name in self._used(bookmarks_only))

    # Saving -------------------------------------------------------------

    def save(self, step, before, after):
        """step: a changes.Step that just ended. before and after: the lists of
        its folder, as (tree_of(...), deep); None if it is not known."""
        moved = {}
        for change in step.changes:              # it may change again at any moment
            if change.kind == "moved" and change.to.is_file():
                try:
                    moved[change] = look_of(change.to)
                except OSError:
                    pass
        when = time.time()
        self.do(f"Step {step.number}", lambda: self._save(step, when, moved, before, after))

    def do(self, what, job):
        """Do this in the background, after what is waiting there."""
        if self.thread is None:
            self.thread = threading.Thread(target=self._work, daemon=True)
            self.thread.start()
        self.jobs.put((what, job))

    def _work(self):
        while True:
            job = self.jobs.get()
            try:
                if job is None:
                    return
                job[1]()
                self.problem = ""
            except Exception as err:             # pylint: disable=broad-exception-caught
                # e.g. the disk is full. Whatever it is: the next ones must still work
                self.problem = f"{job[0]} was not saved: {getattr(err, 'strerror', None) or err}"
            finally:
                self.version += 1
                self.jobs.task_done()

    def _save(self, step, when, moved, before, after):
        entries, sources, used, more = {}, [], 0, 0
        for entry, source in self._files_of(step, moved):
            old = entries.get(entry.path)
            if old is not None:
                # rm and a new file with that name, in one step: it was changed
                if old.kind == "removed" and entry.kind == "added":
                    old.kind = "changed"
                continue
            if len(entries) >= FILES:
                more += 1
                continue
            entries[entry.path] = entry
            sources.append((entry, source))
        with ThreadPoolExecutor(AT_ONCE) as pool:
            for start in range(0, len(sources), 2 * AT_ONCE):
                now = sources[start:start + 2 * AT_ONCE]
                contents = pool.map(self._content_from, [source for _, source in now])
                for (entry, _), content in zip(now, contents):
                    if content is None or used + len(content.data) > ONE_STEP:
                        continue
                    used += len(content.data)
                    self.store(content)
                    entry.content, entry.size = content.name, content.size
                    entry.time = content.time
        entries = list(entries.values())
        lists = [None, None]
        if after is not None:
            tree, deep = after
            old = tree_before(tree, step.folder, entries, deep)
            if before is not None:               # known exactly; only add what is kept
                kept = {path: file.content for path, file in old.items() if file.content}
                old = {path: file._replace(content=kept.get(path))
                       for path, file in before[0].items()}
            lists = [self.store_tree(old), self.store_tree(tree)]
        self._add(Snapshot(step.number, step.line, step.folder, when, entries, more,
                           before=lists[0], after=lists[1]))

    def _add(self, snapshot):
        with self.lock:
            self._write(snapshot)
            self.steps.append(snapshot)
            self.clean()

    def add_saved(self, snapshot):
        """One you made yourself (old_folder.Workspace)."""
        snapshot.number = min([0, *(step.number for step in self.steps)]) - 1
        self._add(snapshot)

    @staticmethod
    def _content_from(source):
        return source if source is None or isinstance(source, Content) else grab(*source)

    @staticmethod
    def _files_of(step, moved):
        """[(Entry, its old content)]. The content is a Content, or (path, look)
        to read it from, or None."""
        in_bin = None
        for change in step.changes:
            if change.kind == "changed":
                yield Entry(change.path, "changed"), change.old
            elif change.kind == "added":
                yield Entry(change.path, "added", is_dir=change.path.is_dir()), None
            elif change.kind == "moved":
                yield (Entry(change.path, "moved", change.to, is_dir=change.to.is_dir()),
                       (change.to, moved[change]) if change in moved else None)
            elif change.kept is not None:
                for path, is_dir, link in change.kept:
                    if not is_dir:
                        old = (change.old or {}).get(str(path))
                        yield (Entry(path, "removed", change.renamed.get(str(path))),
                               old or (link and (link, None)))
                    elif len(change.kept) == 1:
                        yield Entry(path, "removed", is_dir=True), None
            else:
                if in_bin is None:
                    in_bin = recycle_bin.contents()
                item = recycle_bin.find(in_bin, change.path, change.when)
                if item is None or not item.is_dir:
                    yield Entry(change.path, "removed"), item and (item.content, None)
                    continue
                empty = True
                for folder, inside, files in os.walk(item.content):
                    inside[:] = [name for name in inside if name not in NOT_INSIDE]
                    for name in files:
                        empty = False
                        file = Path(folder, name)
                        yield (Entry(change.path / file.relative_to(item.content), "removed"),
                               (file, None))
                if empty:
                    yield Entry(change.path, "removed", is_dir=True), None

    def wait(self, seconds=CLOSE_SECONDS):
        """Until everything is saved. False: it took too long."""
        end = time.monotonic() + seconds
        while self.jobs.unfinished_tasks:
            if time.monotonic() > end:
                return False
            time.sleep(0.01)
        return True

    def close(self):
        self.wait()
        self.jobs.put(None)

    # Bookmarks ----------------------------------------------------------

    def set_bookmark(self, step, name):
        """name: None takes the bookmark away. OSError: it could not be saved."""
        with self.lock:
            before, step.bookmark = step.bookmark, name
            try:
                self._write(step)
            except OSError:
                step.bookmark = before
                raise
        self.version += 1             # without it, the step may go at the next command

    # What became of a file ----------------------------------------------

    def place_now(self, step, entry):
        """Where the file is now, as far as project8's steps know."""
        path = entry.to or entry.path
        if step.number < 0:
            return entry.path         # it only happened in the snapshot
        if entry.kind == "removed" and entry.to is None:
            return path
        with self.lock:
            later = [other for other in self.steps if other.number > step.number]
        for other in later:
            for change in other.entries:
                if change.to is not None and path.is_relative_to(change.path):
                    path = change.to / path.relative_to(change.path)
                    break
        return path

    def now(self, step, entry):
        """(what to say about it, where it is now or None)"""
        place = self.place_now(step, entry)
        renamed = place != entry.path and place.exists()
        if not renamed:
            place = entry.path
        if not place.exists():
            return "Gone", None
        if entry.is_dir or entry.kind == "added":
            return (f"Renamed to {step.shown(place)}" if renamed else "Still there"), place
        if entry.content is None:
            is_same = None
        else:
            try:
                is_same = (place.stat().st_size == entry.size
                           and same(entry.content, place.read_bytes()))
            except OSError:
                is_same = None
        if renamed:
            return (f"Renamed to {step.shown(place)}"
                    + (", and different" if is_same is False else "")), place
        return {True: "Same as now", False: "Different", None: "Still there"}[is_same], place

    # Copies for the clipboard -------------------------------------------

    def new_out(self):
        """An empty place for copies."""
        base = self.folder / "out"
        self.outs += 1
        for old in base.iterdir() if base.exists() else ():
            if old.name != str(self.outs - 1):   # that one may still be being pasted
                shutil.rmtree(old, ignore_errors=True)
        return base / str(self.outs)

    def is_workspace(self, folder):
        """Is it in a copy of a snapshot? What happens there is not a step."""
        return Path(folder).is_relative_to((self.folder / "open").resolve())

    def new_workspace(self):
        number = 1
        while True:
            folder = self.folder / "open" / str(number)
            try:
                folder.mkdir(parents=True)
                break
            except FileExistsError:              # another project8 window has it
                number += 1
        # pylint: disable-next=consider-using-with
        self.locks[folder] = open(folder / "in use", "w", encoding="utf-8")
        return folder

    def remove_workspace(self, folder, home=None):
        """Files of yours that were moved into it go to the folder home first, or
        to the Recycle Bin if that is not known or gone."""
        if folder in self.locks:
            self.locks.pop(folder).close()
        try:
            (folder / "in use").unlink(missing_ok=True)      # fails while a project8 uses it
            yours = moved_in(folder)
            if home is not None and home.is_dir():
                for path in yours:
                    shutil.move(path, _free_name(home, path.name))
            else:
                recycle_bin.delete(yours, _free_name, recycle_bin.recycle)
        except OSError:
            return
        if not any(os.path.lexists(path) for path in yours):
            shutil.rmtree(folder, ignore_errors=True)

    def copies(self, chosen):
        """chosen: [(step, entry, or None for all of the step)]. Writes the old
        files and returns their paths. A whole step is one folder, with its
        files placed as they were, so that they still find each other."""
        base = self.new_out()
        made = []
        for number, (step, entry) in enumerate(chosen):
            folder = base / str(number) / step.label()
            wrote = False
            for one in step.entries if entry is None else [entry]:
                data = self.read(one)
                if data is None:
                    continue
                path = folder / (one.path.name if entry else self._inside(step, one.path))
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                wrote = True
                if entry:
                    made.append(path)
            if entry is None and wrote:
                made.append(folder)
        return made

    @staticmethod
    def _inside(step, path):
        if path.is_relative_to(step.folder):
            return path.relative_to(step.folder)
        return Path("other places", path.drive.strip(":\\") or "network",
                    path.relative_to(path.anchor))

    def paste_name(self, path):
        """A copy whose name is taken: 'a (before step 3).txt'."""
        out = self.folder / "out"
        if not path.is_relative_to(out) or len(path.relative_to(out).parts) != 4:
            return path.name          # a whole step says it in its own name
        stem, suffix = (path.stem, path.suffix) if path.is_file() else (path.name, "")
        return f"{stem} ({path.parent.name}){suffix}"
