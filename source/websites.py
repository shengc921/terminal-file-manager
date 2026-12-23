"""The command  web . Pages open in your own browser, with the accounts and
bookmarks you have there. project8 keeps nothing about them; it only puts the
browser's window in a tab (app_tab.py)."""

import ctypes
import subprocess
from ctypes import wintypes
from urllib.parse import quote_plus

# Short names:  web cyberchef
SITES = {
    "google": "https://www.google.com/",
    "cyberchef": "https://gchq.github.io/CyberChef/",
}
PROGRAM_OF = 2                       # AssocQueryString: which .exe opens this


def to_url(text):
    """What was typed -> an address: a short name, a web address, or a search."""
    text = text.strip()
    if text.lower() in SITES:
        return SITES[text.lower()]
    if text.lower().startswith(("http://", "https://")):
        return text
    host = text.split("/")[0]
    if " " not in text and host.startswith(("localhost", "127.0.0.1")):
        return "http://" + text
    if " " not in text and "." in host.strip("."):
        return "https://" + text
    return "https://www.google.com/search?q=" + quote_plus(text)


def browser():
    """The path of your default browser. Raises OSError if there is none."""
    path, size = ctypes.create_unicode_buffer(1000), wintypes.DWORD(1000)
    if ctypes.windll.shlwapi.AssocQueryStringW(0, PROGRAM_OF, "https", "open", path,
                                               ctypes.byref(size)):
        raise OSError(0, "no default browser found")
    return path.value


def open_in_browser(url=None):
    """In a window of its own; without an address, the page it always starts with.
    Chrome, Edge, Firefox and Brave all know --new-window, but Firefox only with
    an address."""
    program = browser()
    if url is None and "firefox" in program.lower():
        words = ["-browser"]
    else:
        words = ["--new-window", *([url] if url else [])]
    subprocess.Popen([program, *words])     # pylint: disable=consider-using-with
