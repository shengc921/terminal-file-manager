"""A folder as it was: what the Snapshots tab opens.

Each step only keeps a list of the files that were there (snapshots.py). What
was in them is put together when you ask for it:

    a file that a later command changed or removed    its kept old content
    a file nobody touched since                       the file itself, as it is now
    a file changed outside project8 since             gone: it is shown in grey

Workspace is a copy of such a folder that can be changed, with a terminal in
it. Saving it makes a new snapshot; the one it came from stays as it was."""

import os
import re
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from snapshots import (AT_ONCE, BIGGEST, ONE_STEP, Entry, File, Snapshot, add_parents, grab,
                       look_of)


class OldFolder:
    """A step's folder, before or after its command."""

    def __init__(self, snapshots, step, after):
        self.snapshots = snapshots
        self.step = step
        self.after = after
        self.files = snapshots.read_tree(step.after if after else step.before) or {}
        self.version = None
        self.contents = {}            # (path, size, time) -> content name
        self.moves = []               # (when, old path, new path), oldest first
        self.changes = {}             # path in the folder -> what the step did to it
        for entry in step.entries:
            for path, what in self._changed(entry):
                if path.is_relative_to(step.folder):
                    self.changes[str(path.relative_to(step.folder))] = what

    def _changed(self, entry):
        if self.after:
            if entry.to:
                yield entry.to, "moved"
            elif entry.kind in ("added", "changed"):
                yield entry.path, entry.kind
        elif entry.kind != "added":
            yield entry.path, "moved" if entry.to else entry.kind

    def label(self):
        if self.step.number < 0:
            return re.sub(r'[<>:"/\\|?*]', "_", self.step.bookmark or "snapshot").strip(" .")
        return f"{'after' if self.after else 'before'} step {self.step.number}"

    def inside(self, folder=""):
        """[(name, its path in the folder, File)], folders first."""
        found = [(os.path.basename(path), path, file) for path, file in self.files.items()
                 if os.path.dirname(path) == folder]
        return sorted(found, key=lambda one: (one[2].kind == "file", one[0].lower()))

    def change_in(self, path):
        """What the step did to this file, or "inside" for a folder around one."""
        what = self.changes.get(path)
        if what is None and any(other.startswith(path + "\\") for other in self.changes):
            return "inside"
        while what is None and path:             # cp -r: only the folder is noted
            path = os.path.dirname(path)
            what = "added" if self.changes.get(path) == "added" else None
        return what

    # What was in a file -------------------------------------------------

    def _learn(self):
        """Look through the steps for old content and for files that moved."""
        if self.version == self.snapshots.version:
            return
        self.version = self.snapshots.version
        self.contents.clear()
        self.moves.clear()
        with self.snapshots.lock:
            steps = list(self.snapshots.steps)
        for step in steps:
            later = step.number > self.step.number or (step is self.step and not self.after)
            for entry in step.entries:
                for path in (entry.path, entry.to):
                    if path and entry.content:
                        key = (str(path).lower(), entry.size, entry.time)
                        self.contents[key] = entry.content
                if entry.to and later and step.number > 0 and self.step.number > 0:
                    self.moves.append((entry.path, entry.to))

    def source(self, path):
        """Where its content is: the name of kept content, a Path, or None."""
        file = self.files[path]
        if file.kind != "file":
            return None
        if file.content:
            return file.content
        self._learn()
        place = self.step.folder / path
        places = [place]
        for old, new in self.moves:
            if place.is_relative_to(old):
                place = new / place.relative_to(old)
                places.append(place)
        for place in places:
            kept = self.contents.get((str(place).lower(), file.size, file.time))
            if kept:
                return kept
        for place in reversed(places):
            try:
                if look_of(place) == (file.size, file.time):
                    return place
            except OSError:
                continue
        return None

    def read(self, path):
        source = self.source(path)
        if isinstance(source, Path):
            try:
                return source.read_bytes()
            except OSError:
                return None
        return source and self.snapshots.read_content(source)

    def below(self, path):
        """The files in this folder and in the ones inside it."""
        start = path + "\\" if path else ""
        return [one for one in self.files if one.startswith(start)]

    def write(self, path, target):
        """Put the old file at target, with its old time. False: not there any more,
        or too big."""
        file = self.files[path]
        data = self.read(path) if file.size <= BIGGEST else None
        if data is None:
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        os.utime(target, ns=(file.time, file.time))
        return True

    def write_all(self, folder, path=""):
        """The folder at path, with everything in it, becomes folder. Returns
        what could not be written."""
        folder.mkdir(parents=True, exist_ok=True)
        files, missing = [], []
        for one in self.below(path):
            kind = self.files[one].kind
            target = folder / (os.path.relpath(one, path) if path else one)
            if kind == "file":
                files.append((one, target))
            elif kind == "folder":
                target.mkdir(parents=True, exist_ok=True)
            else:                                # never looked into
                missing.append(one)
        with ThreadPoolExecutor(AT_ONCE) as pool:
            done = pool.map(lambda pair: self.write(*pair), files)
            missing += [one for (one, _), worked in zip(files, done) if not worked]
        return missing

    def copies(self, paths):
        """Write these files or folders somewhere, for the clipboard or a drag."""
        made, missing = [], []
        base = self.snapshots.new_out()
        for number, path in enumerate(paths):
            target = base / str(number) / self.label() / os.path.basename(path)
            if self.files[path].kind == "file":
                if self.write(path, target):
                    made.append(target)
                else:
                    missing.append(path)
            elif self.files[path].kind == "folder":
                missing += self.write_all(target, path)
                made.append(target)
            else:
                missing.append(path)
        return made, missing


class Workspace:
    """A copy of an old folder that can be changed."""

    def __init__(self, old):
        self.old = old
        name = f"{'Step ' + str(old.step.number) if old.step.number > 0 else old.label()}"
        self.base = old.snapshots.new_workspace()
        self.folder = (self.base.resolve()
                       / f"{name} - {old.step.folder.name or 'drive'}")
        self.missing = []             # files of the old folder that are not in the copy
        self.numbers = {}             # Windows' number of a file -> its old path
        self.renamed = {}             # new path -> old path, from compared()
        self.saved = {}               # the files when last saved: {path: File}
        self.problem = ""
        self.ready = False
        threading.Thread(target=self._fill, daemon=True).start()

    def _fill(self):
        try:
            self.missing = self.old.write_all(self.folder)
            self.saved = self.now()
            for path, file in self.saved.items():
                if file.kind == "file":
                    self.numbers[os.stat(self.folder / path).st_ino] = path
        except OSError as err:
            self.problem = f"Could not make the copy: {err.strerror or err}"
        self.ready = True

    def now(self):
        """{path: File} of what is in it."""
        found, todo = {}, [""]
        while todo:
            folder = todo.pop()
            try:
                with os.scandir(self.folder / folder) as entries:
                    for entry in entries:
                        path = os.path.join(folder, entry.name)
                        info = entry.stat(follow_symlinks=False)
                        if entry.is_dir(follow_symlinks=False) and not entry.is_junction():
                            found[path] = File("folder")
                            todo.append(path)
                        else:
                            found[path] = File("file", info.st_size, info.st_mtime_ns)
            except OSError:
                continue              # it is being changed: look again later
        return found

    def is_changed(self, files):
        return self.ready and files != self.saved

    def compared(self, files):
        """{path: what happened to it}, against the old folder."""
        found = {}
        for path, file in files.items():
            old = self.old.files.get(path)
            if old is None:
                found[path] = "added"
            elif file.kind == "file" and (old.size, old.time) != (file.size, file.time):
                found[path] = "changed"
        gone = set(self.missing)
        found.update((path, "removed") for path in self.old.files
                     if path not in files and path not in gone)
        self.renamed.clear()
        for path in [path for path, what in found.items() if what == "added"]:
            try:
                old = self.numbers.get(os.stat(self.folder / path).st_ino)
            except OSError:
                continue
            if found.get(old) == "removed":
                del found[old]
                found[path] = "moved"
                self.renamed[path] = old
        return found

    def save(self, name):
        """Make a new snapshot of it, in the background."""
        files = self.now()
        self.saved = files
        self.old.snapshots.do(f"'{name}'", lambda: self._save(name, files))

    def _save(self, name, files):
        """Everything small in it is stored, so it needs no other step."""
        old, snapshots, folder = self.old, self.old.snapshots, self.old.step.folder
        used = 0

        def store(content):
            nonlocal used
            if content is None or used + len(content.data) > ONE_STEP:
                return None
            used += len(content.data)
            snapshots.store(content)
            return content.name

        after, moved = {}, {}
        real = [path for path, file in files.items() if file.kind == "file"]
        with ThreadPoolExecutor(AT_ONCE) as pool:
            for start in range(0, len(real), 2 * AT_ONCE):
                part = real[start:start + 2 * AT_ONCE]
                for path, content in zip(part, pool.map(lambda one: grab(self.folder / one), part)):
                    file = files[path]
                    after[path] = File("file", file.size, file.time, store(content))
        for path, file in files.items():
            if file.kind != "file":
                after[path] = file
            elif path not in old.files:
                try:
                    was = self.numbers.get(os.stat(self.folder / path).st_ino)
                except OSError:
                    continue
                if was and was not in files:
                    moved[was] = path
        gone = set(self.missing)
        for path in gone:                        # not copied, so not removed either
            after.setdefault(path, old.files[path])
            add_parents(after, path)

        before, entries = {}, []
        for path, file in old.files.items():
            now = after.get(path)
            if file.kind != "file" or path in gone:
                before[path] = file
            elif now and (now.size, now.time) == (file.size, file.time):
                before[path] = now
            else:
                source = old.source(path)
                content = source if isinstance(source, str) else source and store(grab(source))
                before[path] = File("file", file.size, file.time, content)
            kind = None
            if now is None:
                kind = "removed"
            elif file.kind == "file" and before[path].content != now.content:
                kind = "changed"
            if kind and not (file.kind == "folder" and old.below(path)):
                entries.append(Entry(
                    folder / path, "moved" if path in moved else kind,
                    folder / moved[path] if path in moved else None,
                    before[path].content, file.size, file.kind != "file", file.time))
        entries += [Entry(folder / path, "added", is_dir=file.kind != "file")
                    for path, file in after.items()
                    if path not in old.files and path not in moved.values()
                    and after_parent_is_old(path, old.files)]

        step = old.step
        came_from = f"step {step.number}" if step.number > 0 else step.bookmark or "a snapshot"
        snapshots.add_saved(Snapshot(
            0, f"from {came_from}", folder, time.time(), entries, bookmark=name,
            before=snapshots.store_tree(before), after=snapshots.store_tree(after),
            holds=sorted({file.content for tree in (before, after) for file in tree.values()
                          if file.content})))

    def remove(self):
        self.old.snapshots.remove_workspace(self.base, self.old.step.folder)


def after_parent_is_old(path, old):
    """Of a new folder only the folder itself is listed, not all that is in it."""
    parent = os.path.dirname(path)
    return not parent or parent in old
