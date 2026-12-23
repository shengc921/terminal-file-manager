"""Run Linux commands in WSL (your default Linux) from the project8 terminal.

A command that isn't built in goes to cmd.exe as before, unless Windows
doesn't know it. Then, if WSL is installed, it runs in Linux instead:

    file xxx.pdf           ->  Linux's file, in this same folder (/mnt/c/...)
    md5sum @               ->  @ becomes 'sub dir/a.txt' (Linux-style paths)
    linux echo hi | tr a-z A-Z
                           ->  linux <command> always runs in Linux, so the
                               whole line (pipes too) goes to bash, even if
                               it starts with a word Windows knows (echo)

apt / sudo need your password, and this terminal can't take typed input
while a command runs, so they open in their own Linux window instead:

    apt install exiftool   ->  new window running  sudo apt install exiftool

The first Linux command after a while takes a few seconds (WSL starting up).
"""

import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

# Commands cmd.exe has built in (they are not .exe files, so shutil.which
# can't find them)
CMD_INTERNAL = {
    "assoc", "break", "call", "cd", "chdir", "cls", "color", "copy", "date",
    "del", "dir", "echo", "endlocal", "erase", "exit", "for", "ftype", "goto",
    "if", "md", "mkdir", "mklink", "move", "path", "pause", "popd", "prompt",
    "pushd", "rd", "rem", "ren", "rename", "rmdir", "set", "setlocal", "shift",
    "start", "time", "title", "type", "ver", "verify", "vol",
}

# apt subcommands that change the system, so need sudo (and a password)
APT_NEEDS_ROOT = {"install", "remove", "purge", "update", "upgrade",
                  "full-upgrade", "dist-upgrade", "autoremove", "reinstall"}


@lru_cache(maxsize=1)
def wsl():
    """How to start your Linux: ["wsl"], or [] without one. Checked once.

    Every Windows 11 has a wsl.exe, also without a Linux. And Docker adds a
    Linux of its own, without bash: if that is the default, take the next one."""
    if not shutil.which("wsl"):
        return []
    try:
        result = subprocess.run(["wsl", "-l", "-q"], stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=10, check=False, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if result.returncode != 0:
        return []
    names = result.stdout.decode("utf-16-le", errors="ignore").replace("\x00", "").split()
    usable = [name for name in names if not name.lower().startswith("docker-desktop")]
    if not usable:
        return []
    return ["wsl"] if usable[0] == names[0] else ["wsl", "-d", usable[0]]


def wsl_available():
    return bool(wsl())


def windows_path(name):
    """/mnt/c/Users/x -> C:\\Users\\x, or None for a place inside Linux."""
    parts = name.split("/")
    if len(parts) < 3 or parts[:2] != ["", "mnt"] or len(parts[2]) != 1:
        return None
    return Path(f"{parts[2].upper()}:\\", *parts[3:])


def linux_path(name):
    """A Windows name as Linux sees it:
        sub\\a.txt                               -> sub/a.txt
        C:\\Users\\x                              -> /mnt/c/Users/x  (WSL's C: drive)
        \\\\wsl.localhost\\kali-linux\\home\\x  -> /home/x         (a file inside Linux)
    \\\\wsl$\\... is the older name for \\\\wsl.localhost\\... and works the same.
    """
    name = name.replace("\\", "/")
    if len(name) >= 2 and name[1] == ":" and name[0].isalpha():
        return f"/mnt/{name[0].lower()}{name[2:]}"

    # //wsl.localhost/<distro>/rest  ->  /rest
    parts = name.split("/")
    if (name.startswith("//") and len(parts) > 3
            and parts[2].lower() in ("wsl.localhost", "wsl$")):
        return "/" + "/".join(parts[4:])     # parts: '', '', host, distro, rest...
    return name


def first_word(line):
    word = line.strip().split(maxsplit=1)[0] if line.strip() else ""
    return word.strip('"')


def is_windows_command(word, cwd):
    """Would cmd.exe know what to run for this word?"""
    if not word:
        return True
    lower = word.lower()
    if lower in CMD_INTERNAL or shutil.which(word):
        return True
    # a script or program typed by its path:  hello.py  .\run.bat  C:\x\y.exe
    return (Path(cwd) / word).exists()


def where_to_run(line, cwd):
    """'windows' (cmd.exe), 'linux' (WSL, output shown here) or
    'linux-window' (WSL in its own window, for apt / sudo)."""
    words = line.split()
    word = first_word(line).lower()
    if not wsl_available():
        return "windows"
    if word == "linux":               # linux <anything>: always Linux
        return "linux"
    if word == "sudo" or (word in ("apt", "apt-get") and len(words) > 1
                          and words[1] in APT_NEEDS_ROOT):
        return "linux-window"
    if is_windows_command(first_word(line), cwd):
        return "windows"
    return "linux"


def window_command(line):
    """The bash script for an apt / sudo command in its own window: adds
    sudo if missing, then waits for Enter so you can read the result."""
    if first_word(line).lower() != "sudo":
        line = "sudo " + line
    script = (f"echo '$ {line}'; {line}; status=$?; echo; "
              "read -rp \"Finished (exit code $status). Press Enter to close. \" _")
    return line, [*wsl(), "-e", "bash", "-c", script]


def open_window(line, cwd):
    """Start an apt / sudo command in a new console window. Returns the
    command as it will run (with sudo added if it was missing)."""
    shown, args = window_command(line)
    subprocess.Popen(args, cwd=cwd, creationflags=subprocess.CREATE_NEW_CONSOLE)  # pylint: disable=consider-using-with
    return shown


def start_bash(cwd):
    """Start bash in WSL, reading its commands from stdin, so their quotes and
    pipes need no escaping. setsid puts everything it starts in one group,
    which kill_linux can end together."""
    return subprocess.Popen(
        [*wsl(), "-e", "setsid", "-w", "bash", "-s"],
        cwd=cwd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def without_linux(line):
    if first_word(line).lower() == "linux":
        line = line.strip()[len("linux"):].strip()
    return line


def bash_script(line):
    """A typed command as bytes for bash, without the word linux."""
    line = without_linux(line)
    # bytes with a plain \n: text mode on Windows would send \r\n, and bash
    # would see the \r as part of the last word
    return line.encode("utf-8") + b"\n"


def wait_for_port(pid):
    """Wait until bash (pid), or a program it started, opens a port others can
    connect to. Returns the port, or None once the command has ended."""
    script = f"""
        while kill -0 {pid} 2>/dev/null; do
            open=$(ss -ltnpH 2>/dev/null)
            for p in $(ps -o pid= -s {pid}); do
                port=$(grep "pid=$p," <<< "$open" | awk '{{print $4}}' | grep -oE '[0-9]+$' | head -1)
                [ -n "$port" ] && echo "$port" && exit
            done
            sleep 0.5
        done"""
    answer = subprocess.run([*wsl(), "-e", "bash", "-c", script], capture_output=True,
                            check=False, creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
    return int(answer) if answer.isdigit() else None


def kill_linux(pid):
    """End bash and everything it started: first politely, like Ctrl+C (INT),
    then by force for anything that ignored it."""
    script = f"kill -INT -- -{pid}; sleep 0.5; kill -KILL -- -{pid}"
    subprocess.run([*wsl(), "-e", "bash", "-c", script], capture_output=True,
                   check=False, creationflags=subprocess.CREATE_NO_WINDOW)
