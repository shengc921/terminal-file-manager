"""What Tab can fill in in a project8 terminal: commands, and the words that
come after some of them. File names are done in cli_interface.py.

The commands of Windows and Linux are looked up once, in the background, so
that Tab never has to wait for them. (bash tabs have their own completion; see
the end of linux_start.sh.)
"""

import os
import subprocess
import threading
from pathlib import Path

import wsl_bridge
from unix_commands import CORE_COMMANDS, UNIX_COMMANDS
from websites import SITES

OURS = CORE_COMMANDS | UNIX_COMMANDS | {"linux"}
BEFORE_A_COMMAND = {"linux", "sudo", "which"}        # a command comes after these too
NEXT_WORD = {
    "app": ["chrome", "claude", "notepad", "vscode"],
    "web": sorted(SITES),
    "git": ["add", "branch", "checkout", "clone", "commit", "diff", "fetch", "init", "log",
            "merge", "pull", "push", "rebase", "remote", "reset", "restore", "revert",
            "show", "stash", "status", "switch", "tag"],
}
ONLY_FOLDERS = {"cd", "chdir", "rmdir"}

# Without the Windows programs, which Linux can also see: that takes a minute
LIST_LINUX = "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin compgen -c"


class Programs:
    """Names of the programs installed in Windows and in Linux."""

    def __init__(self):
        self.windows = set()
        self.linux = set()
        self.thread = None

    def load(self):
        """Start looking them up. Only the first call does something."""
        if self.thread is None:
            self.thread = threading.Thread(target=self._look, daemon=True)
            self.thread.start()

    def _look(self):
        endings = tuple(os.environ.get("PATHEXT", ".EXE;.BAT;.CMD").lower().split(";"))
        found = set(wsl_bridge.CMD_INTERNAL)
        for folder in os.environ["PATH"].split(os.pathsep):
            try:
                names = os.listdir(folder) if folder else []
            except OSError:
                continue
            found.update(Path(name).stem for name in names if name.lower().endswith(endings))
        self.windows = found
        if wsl_bridge.wsl_available():
            try:
                answer = subprocess.run(
                    [*wsl_bridge.wsl(), "-e", "bash", "-c", LIST_LINUX], capture_output=True, timeout=60,
                    check=False, creationflags=subprocess.CREATE_NO_WINDOW).stdout
            except (OSError, subprocess.TimeoutExpired):
                return
            self.linux = {name for name in answer.decode("utf-8", "replace").split()
                          if name[0].isalnum()}


PROGRAMS = Programs()


def words_for(before, typed, cwd):
    """Commands (or words like the status in  git status ) that start with
    typed. before is the line up to it. Empty: it must be a file name."""
    before = before.strip().lower()
    if not typed or "\\" in typed or "/" in typed:
        return NEXT_WORD.get(before, []) if not typed else []
    if before in NEXT_WORD:
        names = NEXT_WORD[before]
    elif not before or before in BEFORE_A_COMMAND or before.endswith(("|", "&&")):
        if before in ("linux", "sudo") or before.startswith("linux "):
            names = PROGRAMS.linux
        else:
            names = OURS | PROGRAMS.windows | PROGRAMS.linux | scripts(cwd)
    else:
        return []
    typed = typed.lower()
    # Our own first. Windows doesn't mind capitals: Fc and fc are one command
    found = {}
    for name in sorted(names, key=lambda name: (name not in OURS, name.lower(), name.isupper())):
        if name.lower().startswith(typed):
            found.setdefault(name.lower(), name)
    return list(found.values())


def scripts(folder):
    """Files in this folder that can be run by typing their name."""
    try:
        return {name for name in os.listdir(folder)
                if name.lower().endswith((".exe", ".bat", ".cmd", ".py")) and " " not in name}
    except OSError:
        return set()
