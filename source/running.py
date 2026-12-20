"""One command that is running outside the terminal (cmd.exe, or Linux via WSL).

A background thread reads what the command prints, so the window keeps
working. The terminal picks the output up with read(), and stop() is Ctrl+C.
"""

import codecs
import os
import queue
import subprocess
import threading
import time

import ports
import wsl_bridge

HIDDEN = subprocess.CREATE_NO_WINDOW


class Running:

    def __init__(self, line, cwd, linux=False, program=None):
        """program = a list to start directly, without cmd.exe (zip); line is
        then only what to call it. It must print UTF-8."""
        self.line = line
        self.program = program
        self.part = None                  # unfinished file to delete after Ctrl+C
        self.cwd = cwd
        self.before = None                # the folder before it started (changes.py)
        self.notes = []                   # changes the terminal itself made for it
        self.linux = linux
        self.proc = None
        self.linux_pid = None             # bash's process number inside Linux
        self.code = None                  # exit code, once finished
        self.started = time.monotonic()
        self.sent_time = None             # when the command itself began (Linux may start first)
        self.port = None                  # set once it turns out to be a server
        self.stop_time = None             # when Ctrl+C was pressed
        self.finished = threading.Event()
        self.ended = False                # set by the terminal once it has shown the end
        # Limited, so a command that prints endlessly waits for the window
        # instead of filling up the memory
        self.output = queue.Queue(maxsize=50)
        threading.Thread(target=self._work, daemon=True).start()

    # Used by the terminal ---------------------------------------------

    def seconds(self):
        return int(time.monotonic() - self.started)

    def takes_long(self, seconds):
        return self.sent_time is not None and time.monotonic() - self.sent_time > seconds

    def read(self, limit=32_000):
        """What was printed since the last read, at most about limit letters."""
        parts = []
        size = 0
        while size < limit:
            try:
                parts.append(self.output.get_nowait())
            except queue.Empty:
                break
            size += len(parts[-1])
        return "".join(parts)

    def stop(self):
        """Ctrl+C: end the command and everything it started."""
        if self.stop_time is None:
            self.stop_time = time.monotonic()
            threading.Thread(target=self._kill).start()   # takes a moment

    # In the background ------------------------------------------------

    def _work(self):
        try:
            if self.linux:
                self._start_linux()
                encoding = "utf-8"                        # Linux prints UTF-8
            else:
                self._start_windows()
                # cmd prints in the console code page, wsl.exe in UTF-8
                first = wsl_bridge.first_word(self.line).lower()
                encoding = "utf-8" if self.program or first in ("wsl", "wsl.exe") else "oem"
            self.sent_time = time.monotonic()
            if self.stop_time is not None:                # stopped while starting
                self._kill()
            threading.Thread(target=self._watch_port, daemon=True).start()
            self._read_output(encoding)
            self.code = self.proc.wait()
        except OSError as err:
            self._print(f"{err}\n")
        self.finished.set()

    def _start_windows(self):
        # Python holds its output back when it isn't printing to a real
        # console; this makes print() show up straight away
        env = os.environ | {"PYTHONUNBUFFERED": "1"}
        self.proc = subprocess.Popen(  # pylint: disable=consider-using-with
            self.program or self.line, shell=self.program is None, cwd=self.cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=HIDDEN)

    def _start_linux(self):
        self.proc = wsl_bridge.start_bash(self.cwd)
        # bash says its process number first; stop() needs it, because
        # ending wsl.exe doesn't end the programs inside Linux
        self.proc.stdin.write(b"echo $$\n")
        self.proc.stdin.flush()
        answer = self.proc.stdout.readline().strip()
        if answer.isdigit():
            self.linux_pid = int(answer)
            if self.stop_time is None:
                self.proc.stdin.write(wsl_bridge.bash_script(self.line))
        else:
            self._print(answer.decode("utf-8", errors="replace").replace("\0", "") + "\n")
        self.proc.stdin.close()

    def _watch_port(self):
        """Notice when the command starts serving (http.server, flask, ...)."""
        while not self.finished.wait(0.5) and self.port is None:
            if not self.linux:
                self.port = ports.port_of(self.proc.pid)
            elif self.linux_pid is not None:
                self.port = wsl_bridge.wait_for_port(self.linux_pid)
                return

    def _read_output(self, encoding):
        """Read whatever is there, without waiting for the end of a line."""
        decoder = codecs.getincrementaldecoder(encoding)(errors="replace")
        held = ""                         # a \r whose \n may still be coming
        while chunk := self.proc.stdout.read1(8192):
            text = held + decoder.decode(chunk)
            held = "\r" if text.endswith("\r") else ""
            self._print(text.removesuffix("\r").replace("\r\n", "\n"))
        self._print(held + decoder.decode(b"", final=True))

    def _print(self, text):
        while text and self.stop_time is None:            # after Ctrl+C: drop it
            try:
                self.output.put(text, timeout=0.1)
                return
            except queue.Full:
                pass                      # the window is still catching up

    def _kill(self):
        if self.linux_pid is not None:
            wsl_bridge.kill_linux(self.linux_pid)
        if self.proc is not None and not (self.linux and self.linux_pid is None):
            # /T = also the programs it started: cmd.exe -> python -> ...
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)],
                           capture_output=True, check=False, creationflags=HIDDEN)
            if self.part is not None:
                self.proc.wait(5)
                self._delete_part()

    def _delete_part(self):
        for _ in range(50):               # a virus scanner may still be reading it
            try:
                self.part.unlink(missing_ok=True)
                return
            except PermissionError:
                time.sleep(0.2)
