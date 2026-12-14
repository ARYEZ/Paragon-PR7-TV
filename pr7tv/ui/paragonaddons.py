"""skin.paragon's Paragon Add-ons window (720p/Custom_ParagonAddons.xml, window 1115, ActivateWindow(1115) from the
home menu), no Qt: the three Paragon add-ons, each a radio button (on = installed; Select switched it on / off
through Paragon TV's ptv_toggle_addon.py) with a Configure button beneath (Addon.OpenSettings). SETTINGS1 BG.png;
"Paragon Add-ons" (fontsize_70) at (100, 200); the grouplist at (100, 269), 450 x 190, 2 apart, showing two add-ons
at a time and scrolling for the third: radios 50 high (FontSize_32, white / black, text 40 in, the radio 40 x 40 at
405), Configure 42 high (FontSize_28, 77white / black, text 70 in, focus.png). Up / Down move (no wrap); Back closes.

On PR7-TV: Paragon TV is PR7-TV itself (always on; its Configure is Paragon TV's settings); Paragon Paradex isn't
here as an add-on (its artwork download is on the home menu); Paragon Sentry (2026-12-12) switches on and off here
(on: it opens, and again at each start, as its service ran it), its Configure its settings. Paragon Home
(2026-12-13): on, the box runs it; off, it doesn't (a box that's only to watch), its Configure its settings.
Paragon Transit: on, its service runs here (the network watch, the offline alerts, the history); off, it doesn't;
its Configure its settings. Its speed dial is on the home menu either way.
"""

ROWS = [("radio", "Paragon TV", "script.paragontv"), ("button", "Configure", "script.paragontv"),
        ("radio", "Paragon Paradex", "script.paragon.paradex"), ("button", "Configure", "script.paragon.paradex"),
        ("radio", "Paragon Sentry", "script.paragonsentry"), ("button", "Configure", "script.paragonsentry"),
        ("radio", "Paragon Home", "script.paragon.home"), ("button", "Configure", "script.paragon.home"),
        ("radio", "Paragon Transit", "script.paragon.transit"), ("button", "Configure", "script.paragon.transit")]
HEIGHT = 190
INSTALLED = {"script.paragontv"}


class ParagonAddons:
    close_seconds = 0.2

    def __init__(self, installed=None):
        self.installed = set(INSTALLED) | set(installed or ())   # Paragon Sentry: on when switched on here
        self.focus = 0
        self.offset = 0
        self.open = True

    def _y(self, index):
        return sum((50 if ROWS[i][0] == "radio" else 42) + 2 for i in range(index))

    def _scroll(self):
        top, height = self._y(self.focus), 50 if ROWS[self.focus][0] == "radio" else 42
        if top < self.offset:
            self.offset = top
        elif top + height > self.offset + HEIGHT:
            self.offset = top + height - HEIGHT

    def up(self):
        if self.focus > 0:
            self.focus -= 1
            self._scroll()

    def down(self):
        if self.focus < len(ROWS) - 1:
            self.focus += 1
            self._scroll()

    def choose(self):
        """("configure", add-on id) or ("toggle", add-on id)."""
        kind, _label, addon = ROWS[self.focus]
        return ("toggle" if kind == "radio" else "configure", addon)

    def cancel(self):
        self.open = False

    def view(self):
        return {"open": self.open, "offset": self.offset, "rows": [
            {"kind": kind, "label": label, "y": self._y(i) - self.offset, "focused": i == self.focus,
             "on": addon in self.installed} for i, (kind, label, addon) in enumerate(ROWS)]}
