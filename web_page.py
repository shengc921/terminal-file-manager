"""A web page inside a Tk frame, using WebView2 (the Edge engine that is part
of Windows 11). Nothing has to be installed.

WebView2Loader.dll is Microsoft's official way to start it. It comes from their
NuGet package Microsoft.Web.WebView2 (version 1.0.4402.50) and finds the Edge
engine by itself, also after Edge updates.

WebView2 is a COM library: you don't call its functions by name, you call
"function number 5 of this object". call() does that; the numbers come from
Microsoft's WebView2.h. WebView2 answers later by calling a Callback.

Never touch Tk inside a Callback: it runs in the middle of Tk's own event
handling and crashes Python. Callbacks only note what happened in self.events;
check() looks at them at a safe moment.
"""

import ctypes
import os
import uuid
from ctypes import wintypes
from pathlib import Path

DATA_FOLDER = Path(os.environ["LOCALAPPDATA"]) / "project8" / "web"    # cookies, cache
LOADER = Path(__file__).with_name("WebView2Loader.dll")
NOT_INSTALLED = ctypes.c_long(0x80070002).value          # "file not found": no Edge engine

# Function numbers
ADD_REF = 1
ENV_CREATE_CONTROLLER = 3
CTRL_SHOW, CTRL_BOUNDS, CTRL_ZOOM, CTRL_FOCUS, CTRL_CLOSE, CTRL_GET_PAGE = 4, 6, 8, 12, 24, 25
PAGE_GET_URL, PAGE_GO, PAGE_RELOAD, PAGE_BACK = 4, 5, 31, 40
PAGE_ON_NEW_WINDOW, PAGE_ON_TITLE, PAGE_GET_TITLE = 44, 46, 48
NEW_WINDOW_GET_URL, NEW_WINDOW_SET_HANDLED, NEW_WINDOW_WAS_CLICKED = 3, 6, 8

POINTER = ctypes.c_void_p
E_NOINTERFACE = ctypes.c_long(0x80004002).value
IUNKNOWN = uuid.UUID("00000000-0000-0000-c000-000000000046").bytes_le

# The kinds of callback: WebView2 asks each one for its ID before using it
ON_EDGE_STARTED = "4e8a3389-c9d8-4bd2-b6b5-124fee6cc14d"
ON_VIEW_CREATED = "6c4819f3-c9b7-4260-8127-c9f5bde7f68c"
ON_TITLE_CHANGED = "f5f2b923-953e-4042-9f95-f3a118e1afd4"
ON_NEW_WINDOW = "d4c185fe-c81c-4989-97af-2d3fa7ab5651"


class WebError(Exception):
    """WebView2 is missing or refused to start."""


def call(obj, number, *args):
    """Call function `number` of a COM object. args are ctypes values."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(POINTER))).contents
    function = ctypes.WINFUNCTYPE(ctypes.c_long, POINTER, *(type(a) for a in args))(table[number])
    result = function(obj, *args)
    if result < 0:
        raise WebError(f"WebView2 error {result & 0xFFFFFFFF:#x}")


def get_pointer(obj, number):
    value = POINTER()
    call(obj, number, ctypes.pointer(value))
    return value


def get_text(obj, number):
    value = get_pointer(obj, number)
    text = ctypes.wstring_at(value) if value else ""
    ctypes.windll.ole32.CoTaskMemFree(value)
    return text


class Callback:
    """A COM object with one function, which calls a Python function with the
    two values WebView2 sends. Keep a reference to it while it is in use."""

    def __init__(self, kind, function):
        known = (IUNKNOWN, uuid.UUID(kind).bytes_le)

        def query(this, iid, out):
            found = ctypes.string_at(iid, 16) in known
            ctypes.cast(out, ctypes.POINTER(POINTER))[0] = this if found else None
            return 0 if found else E_NOINTERFACE

        def invoke(_this, first, second):
            function(first, second)
            return 0

        count = ctypes.WINFUNCTYPE(ctypes.c_ulong, POINTER)
        three = ctypes.WINFUNCTYPE(ctypes.c_long, POINTER, POINTER, POINTER)
        self.functions = (three(query), count(lambda _: 1), count(lambda _: 1), three(invoke))
        self.table = (POINTER * 4)(*(ctypes.cast(f, POINTER) for f in self.functions))
        self.object = POINTER(ctypes.addressof(self.table))
        self.pointer = POINTER(ctypes.addressof(self.object))


class WebPage:
    _environment = None                   # shared by all pages (the Edge process)

    def __init__(self, frame, url, zoom=1.0):
        """Show url in frame. It appears once Edge has started (about 1 s)."""
        self.frame = frame
        self.url = url
        self.zoom = zoom
        self.controller = None            # the view: size, visible, zoom
        self.page = None                  # the web page: address, back, title
        self.events = []                  # ("title", text), ("open", url), ("error", text)
        self.closed = False
        self.callbacks = []
        frame.bind("<Configure>", lambda e: self.fit())
        self.window = wintypes.HWND(frame.winfo_id())
        if WebPage._environment:
            self._create_view()
        else:
            self._start_edge()

    def _keep(self, kind, function):
        callback = Callback(kind, function)
        self.callbacks.append(callback)
        return callback.pointer

    # Starting up: Edge -> view -> page --------------------------------

    def _start_edge(self):
        try:
            start = ctypes.WinDLL(str(LOADER)).CreateCoreWebView2EnvironmentWithOptions
        except OSError as err:
            raise WebError(f"Could not load {LOADER.name}: {err.strerror}") from err
        ctypes.windll.ole32.CoInitializeEx(None, 2)
        DATA_FOLDER.mkdir(parents=True, exist_ok=True)
        # (folder of the engine: None = find it, our data, options, when it has started)
        start.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p, POINTER, POINTER)
        start.restype = ctypes.c_long
        result = start(None, str(DATA_FOLDER), None,
                       self._keep(ON_EDGE_STARTED, self._edge_started))
        if result == NOT_INSTALLED:
            raise WebError("Microsoft Edge WebView2 isn't installed")
        if result < 0:
            raise WebError(f"WebView2 error {result & 0xFFFFFFFF:#x}")

    def _edge_started(self, result, environment):
        if not environment:
            self.events.append(("error", f"Edge did not start ({(result or 0) & 0xFFFFFFFF:#x})"))
            return
        WebPage._environment = POINTER(environment)
        ctypes.WINFUNCTYPE(ctypes.c_ulong, POINTER)(    # keep it after this callback
            ctypes.cast(environment, ctypes.POINTER(ctypes.POINTER(POINTER))).contents[ADD_REF]
        )(environment)
        if not self.closed:
            self._create_view()

    def _create_view(self):
        call(WebPage._environment, ENV_CREATE_CONTROLLER, self.window,
             self._keep(ON_VIEW_CREATED, self._view_created))

    def _view_created(self, result, controller):
        if not controller:
            self.events.append(("error", f"No web view ({(result or 0) & 0xFFFFFFFF:#x})"))
            return
        controller = POINTER(controller)
        if self.closed:
            call(controller, CTRL_CLOSE)
            return
        call(controller, ADD_REF)
        self.controller = controller
        self.page = get_pointer(controller, CTRL_GET_PAGE)
        token = ctypes.pointer(ctypes.c_int64())
        call(self.page, PAGE_ON_TITLE, self._keep(ON_TITLE_CHANGED, self._title_changed), token)
        call(self.page, PAGE_ON_NEW_WINDOW, self._keep(ON_NEW_WINDOW, self._new_window), token)
        call(controller, CTRL_ZOOM, ctypes.c_double(self.zoom))
        call(self.page, PAGE_GO, ctypes.c_wchar_p(self.url))
        self.events.append(("ready", ""))

    def _title_changed(self, _page, _args):
        self.events.append(("title", get_text(self.page, PAGE_GET_TITLE)))

    def _new_window(self, _page, args):
        """A link that wants its own window: report it, to open as a tab.
        Windows the page opens by itself (pop-up ads) are dropped."""
        clicked = ctypes.c_int()
        call(POINTER(args), NEW_WINDOW_WAS_CLICKED, ctypes.pointer(clicked))
        url = get_text(POINTER(args), NEW_WINDOW_GET_URL)
        if clicked.value and url.startswith(("http://", "https://")):
            self.events.append(("open", url))
        call(POINTER(args), NEW_WINDOW_SET_HANDLED, ctypes.c_int(1))

    # Used by the tab --------------------------------------------------

    def check(self):
        """What happened since the last check: a list of (kind, text)."""
        events, self.events = self.events, []
        if ("ready", "") in events:
            self.fit()
            self.show(self.frame.winfo_viewable())
        return events

    def fit(self):
        if self.controller:
            call(self.controller, CTRL_BOUNDS, wintypes.RECT(
                0, 0, self.frame.winfo_width(), self.frame.winfo_height()))

    def show(self, visible):
        if self.controller:
            call(self.controller, CTRL_SHOW, ctypes.c_int(bool(visible)))

    def focus(self):
        if self.controller:
            call(self.controller, CTRL_FOCUS, ctypes.c_int(0))

    def address(self):
        return get_text(self.page, PAGE_GET_URL) if self.page else self.url

    def go(self, url):
        self.url = url
        if self.page:
            call(self.page, PAGE_GO, ctypes.c_wchar_p(url))

    def back(self):
        if self.page:
            call(self.page, PAGE_BACK)

    def reload(self):
        if self.page:
            call(self.page, PAGE_RELOAD)

    def close(self):
        self.closed = True
        if self.controller:
            call(self.controller, CTRL_CLOSE)
            self.controller = self.page = None
