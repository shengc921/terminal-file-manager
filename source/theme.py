"""The look of project8: colours, fonts, icons and rounded widgets.

Everything visual is here, so changing a colour in this file changes it
everywhere. Icons come from Windows' own icon font (Segoe Fluent Icons) and
are drawn with Pillow, because Tk can't draw smooth rounded shapes itself.
"""

import ctypes
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from PIL import Image, ImageDraw, ImageFont, ImageTk

# Window: like Windows 11's File Explorer in dark mode
BAR = "#202020"
FIELD = "#2D2D2D"                 # address bar, search box
SIDE = "#191919"
LIST = "#191919"
LINE = "#333333"
HOVER = "#383838"
PILL = "#333333"                  # the tab being shown
SELECT = "#1F4E79"
TEXT = "#F2F2F2"
MUTED = "#A6A6A6"
FAINT = "#7D7D7D"
ACCENT = "#4CC2FF"
RED = "#C42B1C"

# Terminal and output: a little darker, like Windows Terminal
TERM = "#0F0F0F"
TERM_TEXT = "#E4E4E7"
TERM_MUTED = "#9A9AA0"
TERM_SELECT = "#2F5C8F"
TERM_HEADER = "#1B2A38"           # the line with the command, above its output

UI = ("Segoe UI Variable Text", 10)
UI_SMALL = ("Segoe UI Variable Text", 9)
READING = ("Segoe UI Variable Text", 11)
MONO = ("Cascadia Mono", 10)

TOP_SHARE = 0.4                   # file list and terminal; the rest is for reading

ICON_FONTS = (r"C:\Windows\Fonts\SegoeIcons.ttf",    # Windows 11
              r"C:\Windows\Fonts\segmdl2.ttf")       # Windows 10
GLYPHS = {
    "select_all": 0xE8B3, "back": 0xE72B, "forward": 0xE72A, "up": 0xE74A, "search": 0xE721, "pc": 0xE7F4,
    "history": 0xE81C, "previous": 0xE70E, "next": 0xE70D, "read": 0xE8D2,
    "new": 0xE710, "cut": 0xE8C6, "copy": 0xE8C8, "paste": 0xE77F,
    "rename": 0xE8AC, "open": 0xE8A7, "delete": 0xE74D, "sort": 0xE8CB,
    "view": 0xE8FD, "more": 0xE712, "details": 0xE946, "process": 0xE9D9, "reload": 0xE72C,
    "expand": 0xE740, "shrink": 0xE73F, "close": 0xE711,
    "linux": 0xE756, "star": 0xE734, "star_full": 0xE735,
}

LOOKS = {"Bar": BAR, "List": LIST, "Term": TERM}    # what a button or tab is on

_state = {"scale": 1.0, "images": {}}


# ----------------------------------------------------------------------
# Screen scaling
# ----------------------------------------------------------------------

def sharp_text():
    """Call before tk.Tk(): tells Windows we handle screen scaling (125%...)
    ourselves. Otherwise it stretches the window and the text is blurry."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except OSError:
        pass                          # already set


def px(n):
    """A size in pixels, scaled to the screen: px(10) is 12 or 13 at 125%."""
    return round(n * _state["scale"])


# ----------------------------------------------------------------------
# Images
# ----------------------------------------------------------------------

def _cached(key, draw):
    """Tk forgets images nobody keeps a reference to, so keep them here."""
    images = _state["images"]
    if key not in images:
        images[key] = ImageTk.PhotoImage(draw())
    return images[key]


def _draw_icon(name, colour, size, box, pad_right=0):
    """One icon centred in a box x box square. Drawn 4x too big and shrunk,
    which smooths the edges."""
    big = box * 4
    image = Image.new("RGBA", (big + pad_right * 4, big), (0, 0, 0, 0))
    path = next(p for p in ICON_FONTS if Path(p).exists())
    ImageDraw.Draw(image).text((big / 2, big / 2), chr(GLYPHS[name]), fill=colour, anchor="mm",
                               font=ImageFont.truetype(path, size * 4))
    return image.resize((box + pad_right, box), Image.Resampling.LANCZOS)


def row_icon(name, colour):
    """An icon for a row of a list, with a little space after it."""
    return _cached(("row", name, colour),
                   lambda: _draw_icon(name, colour, px(16), px(18), pad_right=px(5)))


def _button_icon(name, colour):
    return _cached(("button", name, colour), lambda: _draw_icon(name, colour, px(16), px(20)))


def _small_icon(name, colour):
    return _cached(("small", name, colour), lambda: _draw_icon(name, colour, px(8), px(16)))


def _rounded(fill, radius, border=None, size=None, margin=0):
    """A rounded box. ttk fills a bigger area by repeating its middle and keeps
    its corners. Repeating a small one hundreds of times is slow, so it is wide."""
    def draw():
        w, h = size or (px(300), px(30))
        image = Image.new("RGBA", (w * 4, h * 4), (0, 0, 0, 0))
        ImageDraw.Draw(image).rounded_rectangle(
            (margin * 4, margin * 4, (w - margin) * 4 - 1, (h - margin) * 4 - 1),
            radius * 4, fill=fill, outline=border, width=4 * px(1) if border else 0)
        return image.resize((w, h), Image.Resampling.LANCZOS)
    return _cached(("rounded", fill, radius, border, size, margin), draw)


def _solid(colour, size):
    return _cached(("solid", colour, size), lambda: Image.new("RGBA", size, colour))


# ----------------------------------------------------------------------
# Styles
# ----------------------------------------------------------------------

def setup(root):
    """Define the ttk styles. Call once, right after tk.Tk()."""
    _state["scale"] = root.winfo_fpixels("1i") / 96
    _state["images"] = {}
    style = ttk.Style(root)
    style.theme_use("clam")

    # File lists and sidebar: no border, no dotted focus box
    for name, background, selected, selected_text, height in (
            ("Files", LIST, SELECT, "#FFFFFF", 28), ("Side", SIDE, HOVER, TEXT, 28),
            ("Bin", LIST, SELECT, "#FFFFFF", 28)):
        tree = f"{name}.Treeview"
        style.configure(tree, background=background, fieldbackground=background,
                        foreground=TEXT, font=UI, rowheight=px(height), indent=px(10))
        style.map(tree, background=[("selected", selected)],
                  foreground=[("selected", selected_text)])
        style.layout(tree, [("Treeview.treearea", {"sticky": "nswe"})])

    centred = {"side": "left", "sticky": ""}
    icon_and_text = [("Treeitem.image", centred), ("Treeitem.text", centred)]
    style.layout("Files.Treeview.Item", [
        ("Treeitem.padding", {"sticky": "nswe", "children": icon_and_text})])
    for name in ("Side", "Bin"):      # these have folders that open in place
        style.layout(f"{name}.Treeview.Item", [
            ("Treeitem.padding", {"sticky": "nswe", "children":
                                  [("Treeitem.indicator", centred)] + icon_and_text})])
        style.configure(f"{name}.Treeview.Item", padding=(px(2), 0, 0, 0), foreground=MUTED,
                        indicatorsize=px(7), indicatormargins=(px(3), px(2), px(4), px(2)))
    style.configure("Files.Treeview.Item", padding=(px(12), 0, 0, 0))

    for name in ("Files", "Bin"):
        heading = f"{name}.Treeview.Heading"
        style.layout(heading, [
            ("Treeheading.cell", {"sticky": "nswe"}),
            ("Treeheading.padding", {"sticky": "nswe", "children":
                                     [("Treeheading.text", {"sticky": "we"})]})])
        style.configure(heading, background=LIST, foreground=MUTED,
                        font=UI_SMALL, padding=(px(8), px(6)))
        style.map(heading, background=[("active", HOVER)])

    # Thin rounded scrollbars without arrows; hidden when everything fits
    for name, track, thumb, hover in (("Light", LIST, "#5A5A5A", "#8A8A8A"),
                                      ("Side", SIDE, "#5A5A5A", "#8A8A8A"),
                                      ("Dark", TERM, "#4B4B50", "#6A6A70")):
        wide, gap = px(12), px(3)
        for way, sticky in (("Vertical", "ns"), ("Horizontal", "we")):
            size = (wide, px(200)) if way == "Vertical" else (px(200), wide)
            smallest = {"width": wide, "height": wide}
            style.element_create(f"{name}{way}.trough", "image", _solid(track, size), **smallest)
            style.element_create(
                f"{name}{way}.thumb", "image", _rounded(thumb, px(3), size=size, margin=gap),
                ("disabled", _solid(track, size)),
                ("active", _rounded(hover, px(3), size=size, margin=gap)),
                border=px(5), sticky="nswe", **smallest)
            style.layout(f"{name}.{way}.TScrollbar", [
                (f"{name}{way}.trough", {"sticky": sticky, "children": [
                    (f"{name}{way}.thumb", {"expand": "1", "sticky": "nswe"})]})])
            style.configure(f"{name}.{way}.TScrollbar", background=track)

    # Rounded boxes: text fields, tabs, and buttons the mouse is on
    radius = px(6)
    boxes = [("Field", BAR, [_rounded(FIELD, radius, LINE),
                             ("focus", _rounded(FIELD, radius, ACCENT))])]
    for look, back in LOOKS.items():
        boxes.append((f"{look}Tab", back, [_rounded(back, radius),
                                           ("selected", _rounded(PILL, radius))]))
        boxes.append((f"{look}Button", back, [
            _rounded(back, radius), ("alternate", _rounded(RED, radius)),
            ("active", _rounded(HOVER, radius))]))
    for name, back, images in boxes:
        style.element_create(f"{name}.box", "image", *images, border=radius, sticky="nswe",
                             width=2 * radius, height=2 * radius)
        style.layout(f"{name}.TFrame", [(f"{name}.box", {"sticky": "nswe"})])
        style.configure(f"{name}.TFrame", background=back)


def style_window(root):
    """Window icon, and a title bar in the toolbar's colour (Windows 11)."""
    root.iconbitmap(default=Path(__file__).with_name("project8.ico"))
    root.update_idletasks()
    window = ctypes.c_void_p(ctypes.windll.user32.GetParent(root.winfo_id()))
    dark = ctypes.c_int(1)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(window, 20, ctypes.byref(dark), 4)   # white title
    try:                              # dark menus; Windows has no official way to ask
        ctypes.WinDLL("uxtheme")[135](2)
    except (AttributeError, OSError):
        pass
    red, green, blue = (int(BAR[i:i + 2], 16) for i in (1, 3, 5))
    colour = ctypes.c_int(red | green << 8 | blue << 16)
    caption_color = 35                # DWMWA_CAPTION_COLOR; ignored on Windows 10
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        window, caption_color, ctypes.byref(colour), ctypes.sizeof(colour))


# ----------------------------------------------------------------------
# Widgets
# ----------------------------------------------------------------------

def scrollbar(parent, command, look="Light", orient="vertical"):
    return ttk.Scrollbar(parent, orient=orient, command=command,
                         style=f"{look}.{orient.capitalize()}.TScrollbar")


def line(parent, colour=LINE):
    """A 1-pixel horizontal divider."""
    return tk.Frame(parent, bg=colour, height=1)


class IconButton(ttk.Frame):
    """A toolbar button: an icon, often with its name, and a tip on hover.
    look says what it is on: "Bar", "List" or "Term"."""

    def __init__(self, parent, icon, tip, command, label="", look="Bar"):
        super().__init__(parent, style=f"{look}Button.TFrame", padding=(px(4), px(4)))
        self.back = LOOKS[look]
        self.icon = icon
        self.label = label
        self.command = command
        self.red = False
        self.hover = False
        self.enabled = True
        self.tip_text = tip
        self.tip = None
        self.tip_job = None
        self.face = tk.Label(self, text=label, compound="left", font=UI, bd=0, padx=px(2), pady=0)
        self.face.pack()
        for part in (self, self.face):
            part.bind("<Enter>", self.on_enter)
            part.bind("<Leave>", self.on_leave)
            part.bind("<ButtonPress-1>", lambda e: self.hide_tip())
            part.bind("<ButtonRelease-1>", self.on_release)
        self.paint()

    def paint(self):
        lit = self.hover and self.enabled
        self.state(["alternate" if self.red else "!alternate", "active" if lit else "!active"])
        colour = TEXT if self.enabled else "#5E5E5E"
        self.face.configure(image=_button_icon(self.icon, colour), fg=colour,
                            bg=RED if self.red else HOVER if lit else self.back,
                            cursor="hand2" if self.enabled else "arrow")

    def invoke(self):
        if self.enabled:
            self.command()

    def on_release(self, event):
        if self.winfo_containing(event.x_root, event.y_root) in (self, self.face):
            self.invoke()

    def show_label(self, shown):
        """In a narrow window only the icons are shown."""
        self.face.configure(text=self.label if shown else "")

    def set_icon(self, icon, tip):
        self.icon, self.tip_text = icon, tip
        self.paint()

    def set_red(self, red, tip):
        """Red while red is True; tip is the new hover text."""
        self.tip_text = tip
        if red != self.red:
            self.red = red
            self.paint()

    def set_enabled(self, enabled):
        if enabled != self.enabled:
            self.enabled = enabled
            self.paint()

    def on_enter(self, _event):
        self.hover = True
        self.paint()
        self.hide_tip()
        self.tip_job = self.after(500, self.show_tip)

    def on_leave(self, _event):
        self.hover = False
        self.paint()
        self.hide_tip()

    def show_tip(self):
        self.tip_job = None
        self.tip = tk.Toplevel(self)
        self.tip.overrideredirect(True)
        self.tip.attributes("-topmost", True)
        tk.Label(self.tip, text=self.tip_text, bg="#3A3A3A", fg="#FFFFFF", font=UI_SMALL,
                 padx=px(8), pady=px(4)).pack()
        self.tip.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - self.tip.winfo_width()) // 2
        x = min(x, self.winfo_screenwidth() - self.tip.winfo_width() - px(4))
        self.tip.geometry(f"+{max(x, 0)}+{self.winfo_rooty() + self.winfo_height() + px(4)}")

    def hide_tip(self):
        if self.tip_job is not None:
            self.after_cancel(self.tip_job)
            self.tip_job = None
        if self.tip is not None:
            self.tip.destroy()
            self.tip = None


class TabButton(ttk.Frame):
    """A rounded tab. Click the name to show it, the x to close it."""

    def __init__(self, parent, text, on_click, on_close=None, look="List"):
        super().__init__(parent, style=f"{look}Tab.TFrame", padding=(px(4), px(3)))
        self.colours = (LOOKS[look], PILL)
        self.label = tk.Label(self, text=text, font=UI_SMALL, padx=px(6), pady=0, cursor="hand2")
        self.label.pack(side="left")
        self.label.bind("<Button-1>", lambda e: on_click())
        self.close = tk.Label(self, image=_small_icon("close", MUTED), bd=0, cursor="hand2")
        self.close.bind("<Button-1>", lambda e: on_close())
        self.can_close(on_close is not None)
        self.set_active(False)

    def can_close(self, possible):
        if possible:
            self.close.pack(side="left")
        else:
            self.close.pack_forget()

    def set_active(self, active):
        self.state(["selected" if active else "!selected"])
        for part in (self.label, self.close):
            part.configure(bg=self.colours[active])
        self.label.configure(fg=TEXT if active else MUTED)

    def set_text(self, text):
        if text != self.label.cget("text"):
            self.label.configure(text=text)
