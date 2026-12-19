"""Finds out whether a running command is a server: has it, or a program it
started, opened a port that others can connect to? (Windows' own tables)"""

import ctypes
import struct
from ctypes import wintypes

LISTENERS_WITH_PID = 3
# Address family -> (size of a row, where the port is, where the pid is)
TABLES = {2: (24, 8, 20), 23: (56, 20, 52)}          # IPv4, IPv6


class ProcessEntry(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("heap", ctypes.c_size_t), ("module", wintypes.DWORD),
                ("threads", wintypes.DWORD), ("parent", wintypes.DWORD),
                ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                ("name", ctypes.c_wchar * 260)]


def family(pid):
    """pid and every process started by it, directly or not."""
    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = wintypes.HANDLE(kernel.CreateToolhelp32Snapshot(2, 0))    # 2 = processes
    entry = ProcessEntry(size=ctypes.sizeof(ProcessEntry))
    children = {}
    more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        children.setdefault(entry.parent, []).append(entry.pid)
        more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    kernel.CloseHandle(snapshot)

    found = {pid}
    waiting = [pid]
    while waiting:
        for child in children.get(waiting.pop(), []):
            if child not in found:
                found.add(child)
                waiting.append(child)
    return found


def open_ports():
    """(port, pid) of everything on this computer that accepts connections."""
    get_table = ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
    for address_family, (row_size, port_at, pid_at) in TABLES.items():
        size = wintypes.DWORD(0)
        get_table(None, ctypes.byref(size), False, address_family, LISTENERS_WITH_PID, 0)
        size.value += 20 * row_size                  # in case more appear meanwhile
        table = ctypes.create_string_buffer(size.value)
        if get_table(table, ctypes.byref(size), False, address_family, LISTENERS_WITH_PID, 0):
            continue
        for row in range(struct.unpack_from("<I", table)[0]):
            start = 4 + row * row_size
            yield (struct.unpack_from(">H", table, start + port_at)[0],
                   struct.unpack_from("<I", table, start + pid_at)[0])


def port_of(pid):
    """The lowest port opened by this process or its children, or None."""
    pids = family(pid)
    return min((port for port, owner in open_ports() if owner in pids), default=None)
