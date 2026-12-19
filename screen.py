"""The screen of a real terminal, without any window: feed() takes what a
program prints and keeps track of which letter, in which colour, is where.

Programs move the cursor, change colours and so on with codes such as
ESC[2J (clear) or ESC[31m (red). The names used here: CSI = ESC[ ...,
OSC = ESC] ..., SGR = the colour codes."""

import re
import unicodedata

TOKENS = re.compile(
    r"\x1b\[(?P<params>[0-?]*)(?P<between>[ -/]*)(?P<csi>[@-~])"
    r"|\x1b\](?P<osc>[^\x07\x1b]*)(?:\x07|\x1b\\)"
    r"|\x1b[PX^_][^\x1b]*\x1b\\"                        # other long codes: skipped
    r"|\x1b(?P<set>[()*+])(?P<charset>.)"
    r"|\x1b(?P<esc>[ -'\-./]*[0-OQ-WYZ\\`a-~])"
    r"|(?P<control>[\x00-\x1a\x1c-\x1f\x7f])"
    r"|(?P<text>[^\x00-\x1f\x7f]+)", re.DOTALL)
MAX_CODE = 100_000                # an unfinished code longer than this is garbage

PLAIN = (None, None, 0)           # text colour, background, and these:
BOLD, DIM, ITALIC, UNDERLINE, REVERSE, STRIKE, HIDDEN = 1, 2, 4, 8, 16, 32, 64
SGR_ON = {1: BOLD, 2: DIM, 3: ITALIC, 4: UNDERLINE, 7: REVERSE, 8: HIDDEN, 9: STRIKE}
SGR_OFF = {22: BOLD | DIM, 23: ITALIC, 24: UNDERLINE, 27: REVERSE, 28: HIDDEN, 29: STRIKE}
BLANK = (" ", PLAIN)

COLOURS = ("#3B3B3B #E74856 #16C60C #F9F1A5 #5A9BFF #C678DD #61D6D6 #CCCCCC "
           "#767676 #FF6B76 #4BE04B #FFFF9E #82B4FF #E39BF0 #8BF0F0 #F2F2F2").split()
LINE_DRAWING = str.maketrans("`afgjklmnopqrstuvwxyz{|}~", "◆▒°±┘┐┌└┼⎺⎻─⎼⎽├┤┴┬│≤≥π≠£·")


def colour(number):
    """One of the 256 numbered colours as #rrggbb."""
    if number < 16:
        return COLOURS[number]
    if number < 232:
        number -= 16
        levels = (0, 95, 135, 175, 215, 255)
        return "#%02x%02x%02x" % (levels[number // 36], levels[number // 6 % 6],
                                  levels[number % 6])
    return "#%02x%02x%02x" % ((8 + (number - 232) * 10,) * 3)


def width_of(letter):
    """2 for Chinese and emoji, 0 for accents that join the letter before."""
    if letter < "\u0300":
        return 1
    if unicodedata.category(letter) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(letter) in "WF" else 1


class Screen:

    def __init__(self, cols, rows, reply, on_code):
        """reply(text) answers a question from the program; on_code(number,
        text) is called for OSC codes (the title, the current folder)."""
        self.cols, self.rows = cols, rows
        self.reply = reply
        self.on_code = on_code
        self.unfinished = ""              # a code whose end is still to come
        self.history = []                 # rows that left at the top, until taken
        self.bells = 0
        self.reset()

    def reset(self):
        self.lines = [self.blank_row() for _ in range(self.rows)]
        self.changed = set(range(self.rows))
        self.x = self.y = 0
        self.wrap_next = False            # the last column is full
        self.style = PLAIN
        self.top, self.bottom = 0, self.rows - 1       # the part that scrolls
        self.saved = (0, 0, PLAIN)
        self.main = None                  # the normal screen, while vim has its own
        self.modes = {7: True, 25: True}  # 7 wrap, 25 cursor shown, 1 arrows, 2004 paste
        self.line_drawing = False
        self.last = " "

    def blank_row(self):
        # Erasing uses the current background colour
        style = getattr(self, "style", PLAIN)
        cell = BLANK if style[1] is None else (" ", (None, style[1], 0))
        return [cell] * self.cols

    def mode(self, number):
        return self.modes.get(number, False)

    def resize(self, cols, rows):
        for lines in filter(None, (self.lines, self.main and self.main[0])):
            for row in lines:
                row[cols:] = [BLANK] * (cols - len(row))
        while len(self.lines) > rows:     # drop empty rows below, else the top ones
            if self.y < len(self.lines) - 1:
                self.lines.pop()
            else:
                self.push(self.lines.pop(0))
                self.y -= 1
        self.cols, self.rows = cols, rows
        for lines in filter(None, (self.lines, self.main and self.main[0])):
            del lines[rows:]
            lines.extend([BLANK] * cols for _ in range(rows - len(lines)))
        self.x, self.y = min(self.x, cols - 1), min(self.y, rows - 1)
        self.top, self.bottom = 0, rows - 1
        self.wrap_next = False
        self.changed = set(range(rows))

    def push(self, row):
        if self.main is None:             # vim's own screen has no history
            self.history.append(row)

    # ------------------------------------------------------------------

    def feed(self, data):
        data = self.unfinished + data
        self.unfinished = ""
        position = 0
        while position < len(data):
            token = TOKENS.match(data, position)
            if token is None:             # starts with an ESC that isn't complete
                if len(data) - position < MAX_CODE and not self.is_broken(data, position):
                    self.unfinished = data[position:]
                    return
                position += 1
                continue
            position = token.end()
            kind = token.lastgroup
            if kind == "text":
                self.write(token["text"])
            elif kind == "control":
                self.control(token["control"])
            elif kind == "csi":
                self.csi(token["params"], token["between"], token["csi"])
            elif kind == "osc":
                number, _, text = token["osc"].partition(";")
                self.on_code(number, text)
            elif kind == "charset":
                if token["set"] == "(":
                    self.line_drawing = token["charset"] == "0"
            elif kind == "esc":
                self.escape(token["esc"])

    @staticmethod
    def is_broken(data, position):
        """True if more text can't complete this code: another one has begun."""
        following = data.find("\x1b", position + 1)
        return following != -1 and following + 1 < len(data) and data[following + 1] != "\\"

    def write(self, text):
        if self.line_drawing:
            text = text.translate(LINE_DRAWING)
        self.last = text[-1]
        if text.isascii():                # the usual case: a piece of a row at a time
            while text:
                self.wrap_if_full()
                piece = text[:self.cols - self.x]
                text = text[len(piece):]
                self.put([(letter, self.style) for letter in piece])
            return
        for letter in text:
            width = width_of(letter)
            if width == 0:
                before = self.x - (0 if self.wrap_next else 1)
                if before >= 0 and self.lines[self.y][before][0] == "" and before > 0:
                    before -= 1
                if before >= 0:
                    old, style = self.lines[self.y][before]
                    if len(old) < 8:
                        self.lines[self.y][before] = (old + letter, style)
                        self.changed.add(self.y)
                continue
            self.wrap_if_full()
            if width == 2 and self.x == self.cols - 1 and self.mode(7):
                self.x = 0
                self.line_feed()
            # A wide letter takes two places; the second one is empty
            self.put([(letter, self.style), ("", self.style)][:width])

    def wrap_if_full(self):
        if self.wrap_next:
            self.wrap_next = False
            if self.mode(7):
                self.x = 0
                self.line_feed()

    def put(self, cells):
        row = self.lines[self.y]
        cells = cells[:self.cols - self.x]
        end = self.x + len(cells)
        if row[self.x][0] == "" and self.x > 0:         # half of a wide letter is left
            row[self.x - 1] = (" ", row[self.x - 1][1])
        if end < self.cols and row[end][0] == "":
            row[end] = (" ", row[end][1])
        row[self.x:end] = cells
        self.changed.add(self.y)
        self.x = end
        if self.x >= self.cols:
            self.x = self.cols - 1
            self.wrap_next = True

    def control(self, letter):
        if letter == "\r":
            self.x = 0
        elif letter in "\n\x0b\x0c":
            self.line_feed()
        elif letter == "\b":
            self.x = max(0, self.x - 1)
        elif letter == "\t":
            self.x = min(self.cols - 1, (self.x // 8 + 1) * 8)
        elif letter == "\x07":
            self.bells += 1
            return
        self.wrap_next = False

    def line_feed(self):
        if self.y == self.bottom:
            self.scroll(1)
        elif self.y < self.rows - 1:
            self.y += 1

    def scroll(self, count, top=None):
        """Move the rows from top to the end of the scrolling part up (or down
        if count is negative)."""
        region = top is None
        top = self.top if region else top
        for _ in range(min(abs(count), self.bottom - top + 1)):
            if count > 0:
                row = self.lines.pop(top)
                if region and top == 0:
                    self.push(row)
                self.lines.insert(self.bottom, self.blank_row())
            else:
                self.lines.pop(self.bottom)
                self.lines.insert(top, self.blank_row())
        self.changed.update(range(top, self.bottom + 1))

    def escape(self, code):
        if code == "7":
            self.saved = (self.x, self.y, self.style)
        elif code == "8":
            self.x, self.y, self.style = self.saved
            self.x, self.y = min(self.x, self.cols - 1), min(self.y, self.rows - 1)
        elif code in "DE":
            self.x = 0 if code == "E" else self.x
            self.line_feed()
        elif code == "M":
            if self.y == self.top:
                self.scroll(-1)
            else:
                self.y = max(0, self.y - 1)
        elif code == "c":
            self.reset()
        self.wrap_next = False

    # CSI codes ------------------------------------------------------------

    def csi(self, params, between, code):
        if code == "m":
            if not between and params[:1] not in ("<", "=", ">", "?"):
                self.sgr(params)
            return
        private = params[:1] if params[:1] in ("<", "=", ">", "?") else ""
        numbers = [int(n) if n.isdecimal() else 0
                   for n in re.split("[;:]", params[len(private):])]
        numbers = [min(n, 99_999) for n in numbers]
        if code in "hl":
            if private == "?":
                for number in numbers:
                    self.set_mode(number, code == "h")
            return
        if code == "c" and not private:           # "what are you?"
            self.reply("\x1b[?61;6;22c")
            return
        if code == "n" and numbers[0] == 6:       # "where is the cursor?"
            self.reply(f"\x1b[{self.y + 1};{self.x + 1}R")
            return
        if code == "n" and numbers[0] == 5:
            self.reply("\x1b[0n")
            return
        if private or between:
            return
        first = max(1, numbers[0])
        second = max(1, numbers[1]) if len(numbers) > 1 else 1
        row = self.lines[self.y]
        blank = self.blank_row()[:1]
        if code != "b":
            self.wrap_next = False

        if code in "AF":
            self.y = max(self.top if self.y >= self.top else 0, self.y - first)
        elif code in "BEe":
            self.y = min(self.bottom if self.y <= self.bottom else self.rows - 1, self.y + first)
        elif code in "Ca":
            self.x = min(self.cols - 1, self.x + first)
        elif code == "D":
            self.x = max(0, self.x - first)
        elif code in "G`":
            self.x = min(self.cols, first) - 1
        elif code == "d":
            self.y = min(self.rows, first) - 1
        elif code in "Hf":
            self.y, self.x = min(self.rows, first) - 1, min(self.cols, second) - 1
        elif code == "I":
            self.x = min(self.cols - 1, (self.x // 8 + first) * 8)
        elif code == "Z":
            self.x = max(0, ((self.x + 7) // 8 - first) * 8)
        elif code == "J":
            self.erase_screen(numbers[0])
        elif code == "K":
            start, end = ((self.x, self.cols), (0, self.x + 1), (0, self.cols))[min(numbers[0], 2)]
            row[start:end] = blank * (end - start)
            self.changed.add(self.y)
        elif code == "X":
            end = min(self.cols, self.x + first)
            row[self.x:end] = blank * (end - self.x)
            self.changed.add(self.y)
        elif code == "P":
            del row[self.x:self.x + first]
            row.extend(blank * (self.cols - len(row)))
            self.changed.add(self.y)
        elif code == "@":
            row[self.x:self.x] = blank * min(first, self.cols)
            del row[self.cols:]
            self.changed.add(self.y)
        elif code in "LM" and self.top <= self.y <= self.bottom:
            self.scroll(first if code == "M" else -first, top=self.y)
            self.x = 0
        elif code == "S":
            self.scroll(first)
        elif code == "T":
            self.scroll(-first)
        elif code == "b":                         # the last letter again
            self.write(self.last * min(first, self.cols * self.rows))
        elif code == "r":
            bottom = min(self.rows, numbers[1]) if len(numbers) > 1 and numbers[1] else self.rows
            if first < bottom:
                self.top, self.bottom = first - 1, bottom - 1
                self.x = self.y = 0
        elif code == "s":
            self.escape("7")
        elif code == "u":
            self.escape("8")
        if code in "EF":
            self.x = 0

    def erase_screen(self, what):
        if what == 3:
            return                                # the history: keep it
        rows = {0: range(self.y + 1, self.rows), 1: range(self.y)}.get(what, range(self.rows))
        for number in rows:
            self.lines[number] = self.blank_row()
        row, blank = self.lines[self.y], self.blank_row()
        if what == 0:
            row[self.x:] = blank[self.x:]
        elif what == 1:
            row[:self.x + 1] = blank[:self.x + 1]
        self.changed.update(range(self.rows))

    def set_mode(self, number, on):
        self.modes[number] = on
        if number in (47, 1047, 1049) and on != (self.main is not None):
            if on:                                # vim, less, top: a screen of their own
                self.main = (self.lines, self.x, self.y, self.style)
                self.lines = [[BLANK] * self.cols for _ in range(self.rows)]
            else:
                self.lines, self.x, self.y, self.style = self.main
                self.main = None
                self.x, self.y = min(self.x, self.cols - 1), min(self.y, self.rows - 1)
            self.top, self.bottom = 0, self.rows - 1
            self.wrap_next = False
            self.changed = set(range(self.rows))

    def sgr(self, params):
        text, back, flags = self.style
        codes = []
        for part in (params or "0").split(";"):
            pieces = part.split(":")              # 38:2::r:g:b, or 4:3 (wavy underline)
            if pieces[0] in ("38", "48") and len(pieces) > 2:
                wanted = pieces[:2] + (pieces[-3:] if pieces[1] == "2" else pieces[2:3])
                codes += wanted
            else:
                codes.append("24" if part == "4:0" else pieces[0])
        codes = [int(code) if code.isdecimal() else 0 for code in codes]
        position = 0
        while position < len(codes):
            code = codes[position]
            position += 1
            if code == 0:
                text, back, flags = PLAIN
            elif code in SGR_ON:
                flags |= SGR_ON[code]
            elif code in SGR_OFF:
                flags &= ~SGR_OFF[code]
            elif code in (38, 48):
                kind = codes[position] if position < len(codes) else 0
                values = [min(v, 255) for v in codes[position + 1:position + (4 if kind == 2 else 2)]]
                position += 1 + len(values)
                if kind == 2 and len(values) == 3:
                    chosen = "#%02x%02x%02x" % tuple(values)
                elif kind == 5 and values:
                    chosen = colour(values[0])
                else:
                    continue
                text, back = (chosen, back) if code == 38 else (text, chosen)
            elif 30 <= code <= 37 or 90 <= code <= 97:
                text = COLOURS[code - 30 if code < 40 else code - 82]
            elif 40 <= code <= 47 or 100 <= code <= 107:
                back = COLOURS[code - 40 if code < 50 else code - 92]
            elif code == 39:
                text = None
            elif code == 49:
                back = None
        self.style = (text, back, flags)
