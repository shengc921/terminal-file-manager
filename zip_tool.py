"""zip and unzip for the terminal. It runs as its own program (started by
cmd_zip / cmd_unzip in unix_commands.py), so a big archive doesn't freeze the
window and Ctrl+C can stop it.

    zip_tool.py zip <part> <folder names start from> <archive> <file or folder>...
    zip_tool.py unzip <part> <into> <password or ""> <replace: yes / no> <archive>...
    zip_tool.py list <archive>...

Files are written to <part> and renamed once complete, so stopping never leaves
half a file under a real name. The terminal deletes <part> after Ctrl+C.
"""

import os
import shutil
import sys
import time
import zipfile
import zlib
from pathlib import Path

ENCRYPTED, UTF8_NAME = 0x1, 0x800   # flag bits in a zip entry


def size_text(size):
    for unit in ("bytes", "KB", "MB"):
        if size < 1024:
            return f"{size:.0f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def make(part, base, archive, names):
    part, base, archive = Path(part), Path(base), Path(archive)
    count = failed = 0
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as out:
        for name in names:
            top = Path(name)
            start = base if top.is_relative_to(base) and top != base else top.parent
            for path in [top, *(sorted(top.rglob("*")) if top.is_dir() else ())]:
                if path in (archive, part):
                    continue                   # zipping the folder it is in
                inside = path.relative_to(start)
                try:
                    out.write(path, inside)
                except OSError as err:
                    print(f"zip: {inside}: {err.strerror or err}")
                    failed += 1
                    continue
                if not path.is_dir():
                    count += 1
                    print(f"  adding: {inside}")
    os.replace(part, archive)
    print(f"\n{archive.name}: {count} file(s), {size_text(archive.stat().st_size)}")
    return 1 if failed else 0


def real_name(info):
    """The entry's name. Old Chinese zips hold GBK names without saying so."""
    if not info.flag_bits & UTF8_NAME:
        for encoding in ("utf-8", "gbk"):
            try:
                return info.filename.encode("cp437").decode(encoding)
            except UnicodeError:
                pass
    return info.filename


def safe_path(name):
    """A path that stays inside the folder: an entry called ..\\..\\x or C:\\x
    must not write anywhere else."""
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".", "..")]
    parts = [p.translate({ord(c): "_" for c in ':<>|"?*'}).rstrip(". ") or "_" for p in parts]
    return Path(*parts)


def unpack(part, into, password, replace, archive):
    part, into = Path(part), Path(into)
    count = skipped = 0
    with zipfile.ZipFile(archive) as source:
        entries = source.infolist()
        if not password and any(e.flag_bits & ENCRYPTED for e in entries):
            print(f"{Path(archive).name} needs a password:  unzip -P <password> <file>")
            return 1
        into.mkdir(parents=True, exist_ok=True)
        total = sum(e.file_size for e in entries)
        if total > shutil.disk_usage(into).free:
            print(f"Not enough space: it unpacks to {size_text(total)}")
            return 1
        for entry in entries:
            name = safe_path(real_name(entry))
            target = into / name
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if target.exists() and (target.is_dir() or replace != "yes"):
                print(f"  already there, skipped: {name}")
                skipped += 1
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with source.open(entry, pwd=password.encode() or None) as data, \
                        open(part, "wb") as out:
                    shutil.copyfileobj(data, out)
                os.replace(part, target)
            except NotImplementedError:
                print("This zip uses a newer encryption or compression. Try:  "
                      "linux 7z x -p<password> <file>")
                return 1
            except (RuntimeError, zipfile.BadZipFile, zlib.error) as err:
                wrong = entry.flag_bits & ENCRYPTED
                print(f"unzip: {name}: {'wrong password' if wrong else f'damaged ({err})'}")
                return 1
            finally:
                part.unlink(missing_ok=True)
            try:
                when = time.mktime((*entry.date_time, 0, 0, -1))
                os.utime(target, (when, when))
            except (ValueError, OverflowError, OSError):
                pass                           # a nonsense date in the zip
            count += 1
            print(f"  extracting: {name}")
    print(f"\n{Path(archive).name}: {count} file(s) unpacked into {into}" +
          (f", {skipped} skipped (-o replaces them)" if skipped else ""))
    return 0


def show(archive):
    with zipfile.ZipFile(archive) as source:
        entries = source.infolist()
    for entry in entries:
        year, month, day, hour, minute, _ = entry.date_time
        lock = "  (password)" if entry.flag_bits & ENCRYPTED else ""
        print(f"{size_text(entry.file_size):>11}  {year}-{month:02}-{day:02} "
              f"{hour:02}:{minute:02}  {real_name(entry)}{lock}")
    print(f"\n{Path(archive).name}: {len(entries)} item(s), "
          f"{size_text(sum(e.file_size for e in entries))} unpacked")
    return 0


def main(action, *args):
    sys.stdout.reconfigure(encoding="utf-8")
    if action == "zip":
        part, base, archive, *names = args
        jobs = [lambda: make(part, base, archive, names)]
    elif action == "unzip":
        part, into, password, replace, *archives = args
        jobs = [lambda a=a: unpack(part, into, password, replace, a) for a in archives]
    else:
        jobs = [lambda a=a: show(a) for a in args]

    failed = 0
    for job in jobs:
        try:
            failed |= job()
        except (OSError, zipfile.BadZipFile) as err:
            print(f"{action}: {err}")
            failed = 1
    return failed


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
