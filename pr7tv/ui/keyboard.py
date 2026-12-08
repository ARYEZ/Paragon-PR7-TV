"""Kodi 17's on-screen keyboard (xbmcgui.Dialog().input, Kodi's DialogKeyboard) as skin.paragon draws it (no Qt).

Kodi's side (GUIDialogKeyboardGeneric.cpp, 17.6): the keys are buttons 100 + 20 * row + column, labelled from the
keyboard layout (system/keyboardlayouts/english.xml, "English QWERTY", Kodi's default and only layout unless
changed); an empty one is hidden. Shift (302) is for one key, then off again; Caps Lock (303) stays; Symbols (304)
swaps in the symbol rows. Backspace (8), Space (32), Done (300), cursor left / right (305, 306), the layout (309).
Buttons from 500 up type nothing (".com", 4302, has no action in the skin: pressing it does nothing, as in Kodi).
A remote's Back cancels (Dialog().input then gives ""); a real keyboard types into it, its Backspace deletes and
its Enter is Done.

The skin's side (720p/DialogKeyboard.xml, window 103): KEYBOARD BG.png, the heading (311) and the text (312), and
five rows of buttons in horizontal grouplists (4 px apart, 48 x 48 unless sized) in a group at (230, 255): the
grouplists at x 21 and y 24, 76, 128, 180, 232. The keys past the layout's tenth (110, 111, 130...) are hidden
stand-ins; the skin shows copies of them (4110 = "SendClick(110)", labelled as 110) in the rows, so those show as
empty keys, except 4171, shown only while 171 has a key. Up / down follow the buttons' onup / ondown; a grouplist
as the target is its last focused button (its first at first). Left / right move along the row and stop at its
ends. The window opens with Done (300) focused.
"""

LAYOUT = {                    # english.xml, English QWERTY
    "lower": ["1234567890", "qwertyuiop", "asdfghjkl:", "zxcvbnm./@"],
    "shift": ["1234567890", "QWERTYUIOP", "ASDFGHJKL:", "ZXCVBNM./@"],
    "symbol": [")!@#$%^&*(", "[]{}-_=+;:", "'\",.<>/?\\|", "`~"],
}
LAYOUT_NAME = "English QWERTY"

# (grouplist, y in the group, [(button, width)])
ROWS = [
    (7001, 24, [(400, 48)] + [(100 + n, 48) for n in range(10)] + [(4110, 48), (4111, 48), (8, 102)]),
    (7002, 76, [(302, 75)] + [(120 + n, 48) for n in range(10)] + [(4130, 48), (4131, 48), (4302, 75)]),
    (7003, 128, [(303, 89)] + [(140 + n, 48) for n in range(9)] + [(4149, 48), (4150, 48), (4151, 48), (307, 61)]),
    (7004, 180, [(304, 102)] + [(160 + n, 48) for n in range(7)] + [(4167 + n, 48) for n in range(5)]
     + [(305, 48), (306, 48)]),
    (7005, 232, [(309, 185), (32, 400), (300, 185)]),
]
GROUP = (230 + 21, 255)       # the group's (230, 255) and the grouplists' left of 21
GAP = 4

UP = {400: 309, 8: 300, 302: 400, 4302: 8, 303: 302, 307: 4302, 304: 303, 305: 4151, 306: 307, 309: 304, 32: 7004,
      300: 306}
DOWN = {400: 302, 8: 4302, 302: 303, 4302: 307, 303: 304, 307: 306, 304: 309, 305: 300, 306: 300, 309: 7001,
        32: 7001, 300: 7001, 129: 4149, 147: 4167, 148: 4168, 4149: 4169, 4150: 4170, 4151: 305}
for _n in range(10):
    UP[100 + _n] = 7005
    DOWN[100 + _n] = 120 + _n
    UP[120 + _n] = 100 + _n
for _n in range(9):
    DOWN[120 + _n] = 140 + _n
for _n in range(7):
    DOWN[140 + _n] = 160 + _n
for _n in range(9):
    UP[140 + _n] = 120 + _n
for _n in range(7):
    UP[160 + _n] = 140 + _n
    DOWN[160 + _n] = 32
UP.update({4110: 7005, 4111: 7005, 4130: 4110, 4131: 4111, 4149: 129, 4150: 4130, 4151: 4131,
           4167: 147, 4168: 148, 4169: 4149, 4170: 4150, 4171: 4151})
DOWN.update({4110: 4130, 4111: 4131, 4130: 4150, 4131: 4151, 4167: 32, 4168: 32, 4169: 32, 4170: 32, 4171: 32})

NAMES = {400: "Esc", 8: "Backspace", 302: "Shift", 303: "Caps Lock", 304: "Symbols", 307: "IP", 4302: ".com",
         305: "BCK", 306: "FWD", 32: "Space", 300: "enter", 309: LAYOUT_NAME}
CLOSE_SECONDS = 0.3


class Keyboard:
    close_seconds = CLOSE_SECONDS

    def __init__(self, heading, text="", hidden=False):
        self.heading = heading
        self.text = text or ""
        self.cursor = len(self.text)
        self.hidden = hidden
        self.shift = False
        self.kind = "lower"           # lower / caps / symbols (Kodi's m_keyType)
        self.focus = 300
        self.remembered = {}          # a grouplist's last focused button
        self.open = True
        self.done = None              # the text once Done, None if cancelled

    # -- the keys --------------------------------------------------------------------------
    def _rows(self):
        if self.kind == "symbols":
            return LAYOUT["symbol"]
        upper = (self.kind == "caps") != self.shift
        return LAYOUT["shift" if upper else "lower"]

    def char(self, button):
        """The character key `button` (100..179) types now, "" if it has none."""
        if not 100 <= button < 180:
            return ""
        row, column = divmod(button - 100, 20)
        rows = self._rows()
        return rows[row][column] if row < len(rows) and column < len(rows[row]) else ""

    def label(self, button):
        if 4100 <= button < 4180:
            return self.char(button - 4000)
        if 100 <= button < 180:
            return self.char(button)
        return NAMES.get(button, "")

    def visible(self, button):
        return button != 4171 or bool(self.char(171))

    def _row_of(self, button):
        for grouplist, _y, buttons in ROWS:
            if any(b == button for b, _w in buttons):
                return grouplist, [b for b, _w in buttons if self.visible(b)]
        return None, []

    # -- moving ----------------------------------------------------------------------------
    def _go(self, target):
        if target is None:
            return
        if target >= 7001:
            row = next(buttons for grouplist, _y, buttons in ROWS if grouplist == target)
            target = self.remembered.get(target, row[0][0])
        if self.visible(target):
            self.focus = target
            grouplist, _ = self._row_of(target)
            self.remembered[grouplist] = target

    def up(self):
        self._go(UP.get(self.focus))

    def down(self):
        self._go(DOWN.get(self.focus))

    def _along(self, step):
        grouplist, row = self._row_of(self.focus)
        index = row.index(self.focus) + step
        if 0 <= index < len(row):
            self._go(row[index])

    def left(self):
        self._along(-1)

    def right(self):
        self._along(1)

    # -- typing ----------------------------------------------------------------------------
    def type(self, characters):
        self.text = self.text[:self.cursor] + characters + self.text[self.cursor:]
        self.cursor += len(characters)

    def backspace(self):
        if self.cursor > 0:
            self.text = self.text[:self.cursor - 1] + self.text[self.cursor:]
            self.cursor -= 1

    def choose(self):
        """Select on the focused button. True once the dialog is closing (Done / Esc)."""
        button = self.focus
        if 4100 <= button < 4180:
            button -= 4000                           # the skin's SendClick
        if button == 8:
            self.backspace()
        elif button == 32:
            self.type(" ")
        elif button == 300:
            return self.finish()
        elif button == 400:
            return self.cancel()
        elif button == 302:
            self.shift = not self.shift
        elif button == 303:
            self.kind = {"lower": "caps", "caps": "lower"}.get(self.kind, self.kind)
        elif button == 304:
            self.kind = "lower" if self.kind == "symbols" else "symbols"
        elif button == 305:
            self.cursor = max(0, self.cursor - 1)
        elif button == 306:
            self.cursor = min(len(self.text), self.cursor + 1)
        elif 100 <= button < 180 and self.char(button):
            self.type(self.char(button))
            if self.shift:
                self.shift = False
        return False

    def finish(self):
        self.open = False
        self.done = self.text
        return True

    def cancel(self):
        self.open = False
        self.done = None
        return True

    def view(self):
        rows = []
        for grouplist, y, buttons in ROWS:
            x, row = 0, []
            for button, width in buttons:
                if not self.visible(button):
                    continue
                row.append({"id": button, "x": GROUP[0] + x, "y": GROUP[1] + y, "width": width,
                            "label": self.label(button), "focused": button == self.focus,
                            "selected": (button == 302 and self.shift) or (button == 303 and self.kind == "caps")
                            or (button == 304 and self.kind == "symbols"),
                            "radio": button in (302, 303, 304)})
                x += width + GAP
            rows.extend(row)
        shown = "*" * len(self.text) if self.hidden else self.text
        return {"open": self.open, "heading": self.heading, "text": shown, "cursor": self.cursor, "keys": rows}
