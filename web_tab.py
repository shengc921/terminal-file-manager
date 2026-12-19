"""A web tab for the results area: back, reload and an address bar, with the
page underneath. The page itself is drawn by web_page.py."""

import tkinter as tk
from tkinter import ttk
from urllib.parse import quote_plus

import theme
from theme import px
from web_page import WebPage

# Short names:  web cyberchef
SITES = {
    "google": "https://www.google.com/",
    "cyberchef": "https://gchq.github.io/CyberChef/",
}
BLANK = "about:blank"
ZOOM = 0.8              # the area is small, so fit more in (Ctrl+scroll changes it)


def to_url(text):
    """What was typed -> an address: a short name, a web address, or a search."""
    text = text.strip()
    if not text:
        return BLANK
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


class WebTab(tk.Frame):
    def __init__(self, parent, url, on_title, on_open, on_expand):
        """on_title(text) when the page's title changes, on_open(url) when a
        link wants a new tab, on_expand() for the full height button. Raises WebError if Edge can't start."""
        super().__init__(parent, bg=theme.LIST)
        self.on_title = on_title
        self.on_open = on_open
        self.typing = False          # don't replace the address while it is edited

        bar = tk.Frame(self, bg=theme.BAR, padx=px(6), pady=px(3))
        bar.pack(fill="x")
        theme.IconButton(bar, "back", "Back", lambda: self.page.back()).pack(side="left")
        theme.IconButton(bar, "reload", "Reload", lambda: self.page.reload()).pack(side="left")
        self.expand_button = theme.IconButton(bar, "expand", "Full height", on_expand)
        self.expand_button.pack(side="right")
        field = ttk.Frame(bar, style="Field.TFrame", padding=(px(8), px(3)))
        field.pack(side="left", fill="x", expand=True, padx=px(6))
        self.address = tk.Entry(field, bg=theme.FIELD, fg=theme.TEXT, font=theme.UI_SMALL,
                                insertbackground=theme.ACCENT, relief="flat", bd=0,
                                highlightthickness=0)
        self.address.pack(fill="x")
        self.address.bind("<Return>", self.on_enter)
        self.address.bind("<FocusIn>", lambda e: self.set_typing(True))
        self.address.bind("<FocusOut>", lambda e: self.set_typing(False))

        area = tk.Frame(self, bg=theme.LIST)
        area.pack(fill="both", expand=True)
        self.page = WebPage(area, url, ZOOM)
        self.bind("<Map>", lambda e: self.page.show(True))
        self.bind("<Unmap>", lambda e: self.page.show(False))
        area.bind("<Destroy>", lambda e: self.page.close())
        self.show_address()
        self.check()

    def set_typing(self, typing):
        self.typing = typing

    def on_enter(self, _event):
        self.typing = False
        self.page.go(to_url(self.address.get()))
        self.page.focus()

    def show_address(self):
        url = self.page.address()
        url = "" if url == BLANK else url
        if not self.typing and url != self.address.get():
            self.address.delete(0, "end")
            self.address.insert(0, url)

    def check(self):
        for kind, text in self.page.check():
            if kind == "title" and text != BLANK:
                self.on_title(text)
            elif kind == "open":
                self.on_open(text)
            elif kind == "error":
                tk.Label(self, text=text, bg=theme.LIST, fg=theme.MUTED,
                         font=theme.UI).place(relx=0.5, rely=0.5, anchor="center")
        self.show_address()
        self.after(150, self.check)
