"""Talking to Windows' COM objects, used for web pages and for dragging files.

You don't call the functions of a COM object by name, you call "function number
5 of this object". call() does that. ComObject is the other way round: an object
made here, whose functions Windows calls.

Never touch Tk inside such a function: it runs in the middle of Tk's own event
handling and crashes Python. Only note what happened and look at it later.
"""

import ctypes
import uuid

POINTER = ctypes.c_void_p
E_NOINTERFACE = ctypes.c_long(0x80004002).value
IUNKNOWN = uuid.UUID("00000000-0000-0000-c000-000000000046").bytes_le
ADD_REF, RELEASE = 1, 2                          # the same numbers in every object


class ComError(Exception):
    """Windows refused, or something it needs is missing."""


def check_result(result):
    if result < 0:
        raise ComError(f"Windows error {result & 0xFFFFFFFF:#x}")


def call(obj, number, *args):
    """Call function `number` of a COM object. args are ctypes values."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(POINTER))).contents
    function = ctypes.WINFUNCTYPE(ctypes.c_long, POINTER, *(type(a) for a in args))(table[number])
    check_result(function(obj, *args))


def count(obj, number):
    """ADD_REF: keep this object. RELEASE: we no longer need it."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(POINTER))).contents
    ctypes.WINFUNCTYPE(ctypes.c_ulong, POINTER)(table[number])(obj)


def get_pointer(obj, number, *args):
    """Call a function whose last value is where it puts its answer."""
    value = POINTER()
    call(obj, number, *args, ctypes.pointer(value))
    return value


class ComObject:
    """An object whose functions Windows can call. kind is its ID; functions
    is a list of (types of the values it gets, Python function).
    Keep a reference to it while Windows uses it."""

    def __init__(self, kind, functions):
        known = (IUNKNOWN, uuid.UUID(kind).bytes_le)

        def query(this, iid, out):
            found = ctypes.string_at(iid, 16) in known
            ctypes.cast(out, ctypes.POINTER(POINTER))[0] = this if found else None
            return 0 if found else E_NOINTERFACE

        counter = ctypes.WINFUNCTYPE(ctypes.c_ulong, POINTER)
        self.functions = [
            ctypes.WINFUNCTYPE(ctypes.c_long, POINTER, POINTER, POINTER)(query),
            counter(lambda _: 1), counter(lambda _: 1),
            *(ctypes.WINFUNCTYPE(ctypes.c_long, POINTER, *types)(function)
              for types, function in functions)]
        self.table = (POINTER * len(self.functions))(
            *(ctypes.cast(function, POINTER) for function in self.functions))
        self.object = POINTER(ctypes.addressof(self.table))
        self.pointer = POINTER(ctypes.addressof(self.object))
