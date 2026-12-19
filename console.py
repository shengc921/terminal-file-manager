"""Runs a program in a real Windows console (ConPTY, which Windows Terminal
uses too). The program sees a keyboard and a screen, so vim, gdb, nc and
password prompts work. What it draws arrives as text with codes in it, which
screen.py understands."""

import codecs
import ctypes
import os
import queue
import threading
from ctypes import wintypes

PSEUDOCONSOLE = 0x00020016        # "attach the program to this console"
EXTENDED_STARTUP, UNICODE_ENVIRONMENT, USE_HANDLES = 0x00080000, 0x400, 0x100
STILL_ACTIVE = 259

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class Size(ctypes.Structure):
    _fields_ = [("cols", ctypes.c_short), ("rows", ctypes.c_short)]


class StartupInfo(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("reserved", wintypes.LPWSTR),
                ("desktop", wintypes.LPWSTR), ("title", wintypes.LPWSTR),
                ("numbers", wintypes.DWORD * 7), ("flags", wintypes.DWORD),
                ("show", wintypes.WORD), ("reserved2", wintypes.WORD),
                ("reserved3", ctypes.c_void_p), ("stdin", wintypes.HANDLE),
                ("stdout", wintypes.HANDLE), ("stderr", wintypes.HANDLE),
                ("attributes", ctypes.c_void_p)]


class ProcessInfo(ctypes.Structure):
    _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE),
                ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]


kernel32.CreatePseudoConsole.argtypes = [Size, wintypes.HANDLE, wintypes.HANDLE, wintypes.DWORD,
                                         ctypes.POINTER(ctypes.c_void_p)]
kernel32.ResizePseudoConsole.argtypes = [ctypes.c_void_p, Size]
kernel32.ClosePseudoConsole.argtypes = [ctypes.c_void_p]
kernel32.ClosePseudoConsole.restype = None
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
kernel32.UpdateProcThreadAttribute.argtypes = [
    ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t,
    ctypes.c_void_p, ctypes.c_void_p]
kernel32.CreateProcessW.argtypes = [
    wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL,
    wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p]
for _name in ("ReadFile", "WriteFile"):
    getattr(kernel32, _name).argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                         ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]


def _check(worked):
    if not worked:
        raise ctypes.WinError(ctypes.get_last_error())


def _pipe():
    reader, writer = wintypes.HANDLE(), wintypes.HANDLE()
    _check(kernel32.CreatePipe(ctypes.byref(reader), ctypes.byref(writer), None, 0))
    return reader, writer


class Console:

    def __init__(self, command, cwd, cols, rows, env):
        """Start command (one string). Raises OSError if it can't."""
        self.closing = False
        self.handle = ctypes.c_void_p()
        self.lock = threading.Lock()      # resizing while closing would crash
        # Limited, so a program that prints endlessly waits for the window
        self.output = queue.Queue(maxsize=12)
        self.input = queue.Queue()
        self.decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")

        their_input, self.writer = _pipe()
        self.reader, their_output = _pipe()
        result = kernel32.CreatePseudoConsole(Size(cols, rows), their_input, their_output, 0,
                                              ctypes.byref(self.handle))
        kernel32.CloseHandle(their_input)
        kernel32.CloseHandle(their_output)
        if result != 0:
            raise ctypes.WinError(result)
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._write, daemon=True).start()
        try:
            self.process = self._start(command, cwd, env)
        except OSError:
            self.process = None
            self.close()
            raise

    def _start(self, command, cwd, env):
        size = ctypes.c_size_t()
        kernel32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))
        attributes = ctypes.create_string_buffer(size.value)
        _check(kernel32.InitializeProcThreadAttributeList(attributes, 1, 0, ctypes.byref(size)))
        _check(kernel32.UpdateProcThreadAttribute(attributes, 0, PSEUDOCONSOLE, self.handle,
                                                  ctypes.sizeof(self.handle), None, None))
        startup = StartupInfo()
        startup.cb = ctypes.sizeof(startup)
        startup.flags = USE_HANDLES       # with none given: don't use ours, use the console
        startup.attributes = ctypes.addressof(attributes)
        info = ProcessInfo()
        block = ctypes.create_unicode_buffer(
            "\0".join(f"{name}={value}" for name, value in sorted(env.items())) + "\0")
        _check(kernel32.CreateProcessW(
            None, ctypes.create_unicode_buffer(command), None, None, False,
            EXTENDED_STARTUP | UNICODE_ENVIRONMENT, block, str(cwd),
            ctypes.byref(startup), ctypes.byref(info)))
        kernel32.CloseHandle(info.thread)
        kernel32.DeleteProcThreadAttributeList(attributes)
        return info.process

    # Used by the window -------------------------------------------------

    def read(self):
        """What arrived since the last time, at most one piece; "" if nothing."""
        try:
            return self.decoder.decode(self.output.get_nowait())
        except queue.Empty:
            return ""

    def write(self, text):
        self.input.put(text.encode("utf-8", errors="replace"))

    def resize(self, cols, rows):
        with self.lock:
            if not self.closing:
                kernel32.ResizePseudoConsole(self.handle, Size(cols, rows))

    def exit_code(self):
        """None while the program is running."""
        code = wintypes.DWORD()
        kernel32.GetExitCodeProcess(self.process, ctypes.byref(code))
        return None if code.value == STILL_ACTIVE else code.value

    def close(self):
        """End the program and everything in this console."""
        with self.lock:
            if self.closing:
                return
            self.closing = True
        self.input.put(None)
        # Waits for the last output to be read, so not in the window's thread.
        # Not a daemon thread: it must finish even if project8 is closing.
        threading.Thread(target=self._close).start()

    # In the background ----------------------------------------------------

    def _close(self):
        kernel32.ClosePseudoConsole(self.handle)
        if self.process:
            kernel32.CloseHandle(self.process)

    def _read(self):
        buffer = ctypes.create_string_buffer(16384)
        count = wintypes.DWORD()
        while kernel32.ReadFile(self.reader, buffer, len(buffer), ctypes.byref(count), None):
            data = buffer.raw[:count.value]
            while not self.closing:       # once closing, throw the rest away
                try:
                    self.output.put(data, timeout=0.1)
                    break
                except queue.Full:
                    pass
        kernel32.CloseHandle(self.reader)

    def _write(self):
        count = wintypes.DWORD()
        while (data := self.input.get()) is not None:
            if not kernel32.WriteFile(self.writer, data, len(data), ctypes.byref(count), None):
                break
        kernel32.CloseHandle(self.writer)


def environment(**extra):
    return dict(os.environ) | extra
