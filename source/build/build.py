"""Makes project8.exe. Run this in the folder "source":

    python build/build.py

It makes the folder project8-app beside "source", and dist/project8-app.zip with
the same inside, to give to others:

    project8.exe    the launcher (launcher.c)
    README.md       the guide
    LICENSE
    files           what the exe needs: the project8 code, and the parts of this
                    computer's Python that it uses, with Tk and Pillow, so
                    nobody has to install them

It also renews project8-source.md, all code in one file (one_file.py).
It needs gcc, for example from MSYS2 (https://www.msys2.org).
"""

import os
import py_compile
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import zipfile
from pathlib import Path

import PIL

import one_file

PROJECT = Path(__file__).resolve().parent.parent
HERE = PROJECT / "build"
OUT = PROJECT.parent / "project8-app"
FILES = OUT / "files"
PACK = PROJECT / "dist" / "project8-app"
PYTHON = Path(sys.base_prefix)
VERSION = f"python{sys.version_info.major}{sys.version_info.minor}"

APP = ["*.py", "linux_start.sh", "project8.ico"]
NOT_NEEDED = {"test", "idlelib", "ensurepip", "turtledemo", "site-packages", "venv",
              "__pycache__", "lib2to3", "pydoc_data"}
LIBRARIES = ["_bz2", "_ctypes", "_decimal", "_elementtree", "_lzma", "_queue", "_socket",
             "_tkinter", "_uuid", "pyexpat", "select", "unicodedata"]
DLLS = ["libffi-8.dll", "tcl86t.dll", "tk86t.dll", "zlib1.dll"]


def compile_launcher():
    gcc, windres = shutil.which("gcc"), shutil.which("windres")
    if not gcc or not windres:
        sys.exit("gcc and windres are needed (https://www.msys2.org)")
    with tempfile.TemporaryDirectory() as temp:
        resources = Path(temp, "resources.o")
        subprocess.run([windres, "project8.rc", str(resources)], cwd=HERE, check=True)
        subprocess.run(
            [gcc, "-municode", "-mwindows", "-static", "-s", "-O2", "-Wall", "-Wextra", "-Werror",
             f'-DPYTHON_DLL=L"{VERSION}.dll"', "launcher.c", str(resources),
             "-o", str(OUT / "project8.exe")], cwd=HERE, check=True)


def pack_library(target):
    """Python's own modules, compiled, in one zip: smaller and quicker to copy."""
    library = PYTHON / "Lib"
    with (tempfile.TemporaryDirectory() as temp,
          zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as pack):
        compiled = os.path.join(temp, "one.pyc")
        for folder, inside, files in os.walk(library):
            inside[:] = [name for name in inside if name not in NOT_NEEDED]
            for name in files:
                if name.endswith(".py"):
                    path = Path(folder, name)
                    shown = path.relative_to(library)
                    # dfile: error messages must not contain a path of this computer
                    py_compile.compile(str(path), compiled, dfile=str(shown), doraise=True,
                                       invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
                    pack.write(compiled, shown.with_suffix(".pyc"))


def copy_python():
    target = FILES / "python"
    target.mkdir()
    for name in (f"{VERSION}.dll", "python3.dll", "python.exe", "vcruntime140.dll",
                 "vcruntime140_1.dll"):
        shutil.copy2(PYTHON / name, target)
    for name in [f"{module}.pyd" for module in LIBRARIES] + DLLS:
        shutil.copy2(PYTHON / "DLLs" / name, target)
    pack_library(target / f"{VERSION}.zip")
    for name in ("tcl8.6", "tk8.6", "tcl8"):
        shutil.copytree(PYTHON / "tcl" / name, target / "tcl" / name,
                        ignore=shutil.ignore_patterns("demos", "tzdata"))
    shutil.copytree(Path(PIL.__file__).parent, target / "PIL",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyi", "_avif*", "_webp*",
                                                  "_imagingcms*", "py.typed"))
    # The only places where this Python looks for modules
    (target / f"{VERSION}._pth").write_text(f"{VERSION}.zip\n.\n..\\app\n", encoding="utf-8")


def copy_app():
    target = FILES / "app"
    target.mkdir()
    for pattern in APP:
        for path in PROJECT.glob(pattern):
            shutil.copy2(path, target)
    shutil.copy2(PROJECT / "install.ps1", FILES)
    guide = (PROJECT.parent / "README.md").read_text(encoding="utf-8")
    guide = guide.replace("[中文](source/README.zh.md)\n\n", "")      # not in this folder
    (OUT / "README.md").write_text(guide, encoding="utf-8")
    shutil.copy2(PROJECT.parent / "LICENSE", OUT)


def copy_licenses():
    target = FILES / "licenses"
    target.mkdir()
    shutil.copy2(PYTHON / "LICENSE.txt", target / "Python.txt")
    packages = Path(sysconfig.get_path("purelib"))
    for path in packages.glob("pillow-*.dist-info/**/LICENSE*"):
        if path.is_file():
            shutil.copy2(path, target / "Pillow.txt")
    for path in (PYTHON / "tcl").glob("*/license.terms"):
        shutil.copy2(path, target / "Tcl-Tk.txt")


def make_zip():
    """Without __pycache__: Python makes it when project8 runs, and it contains
    the path of this computer, with your user name."""
    PACK.parent.mkdir(exist_ok=True)
    target = f"{PACK}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as pack:
        for path in sorted(OUT.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                pack.write(path, path.relative_to(OUT.parent))
    return target


def main():
    try:
        (OUT / "project8.exe").unlink(missing_ok=True)       # not possible while it runs
    except PermissionError:
        sys.exit("Close project8 first")
    if FILES.exists():
        shutil.rmtree(FILES)
    FILES.mkdir(parents=True)
    compile_launcher()
    copy_python()
    copy_app()
    copy_licenses()
    pack = make_zip()
    print(one_file.write())
    size = sum(path.stat().st_size for path in OUT.rglob("*") if path.is_file())
    print(f"{OUT / 'project8.exe'}\n{pack}\n"
          f"{size / 1e6:.0f} MB, as a zip {os.path.getsize(pack) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
