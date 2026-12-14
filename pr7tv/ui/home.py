"""The home screen: skin.paragon's Home window (720p/Home.xml, IncludesHome.xml HomeMenuWraplist), shown whenever the
television is off, as Kodi's home screen was when Paragon TV was closed.

As the owner's skin draws it: PTVL BG.png (BackgroundItems46), and the selected main-menu item's name in one big
FontSize_90 label under the PARAGON TV mark (a black copy, then a white one 3 px right and 4 px up), static (the
wraplist navigating it, id 20, draws nothing and doesn't scroll); on the left the time (FontSize_200) and the date
(FontSize_50, black then white 5 px right and down), HomeMenuExtraInfo; the window slides 35 px up and fades in
(HomeMenu_OpenCloseSlideAnimation: CommonVisibleEffect). Up / Down go round the menu (the wraplist's onleft /
onright are itself and a vertical wraplist wraps).

The menu: the skin's main menu (shortcuts/mainmenu.DATA.xml) as PR7-TV can have it (the owner's choices,
2026-12-07): Paragon TV starts the television (in the skin it opened Paragon TV's settings); Paragon Home added;
Settings opens the box's own settings (the LibreELEC item that also did is off the menu: the owner, 2026-12-11);
Reboot, after it, restarts the box once you say yes (the owner, 2026-12-12); Paragon Transit (the owner's
script.paragon.transit, "Transit" second on skin.paragon's home menu, RunAddOn) after Paragon Home, so the items
before it keep their places;
Paragon Paradex and Paragon Add-ons, Kodi add-ons, stay on the menu. TV Shows, Movies and Music aren't on it. Paragon TV shows no name under the
mark (the mark says it); every other item does.

No Qt here: App draws `view()` with qml/Home.qml.
"""

import datetime

from .sidebar import kodi_time

ITEMS = (
    ("settings", "Settings"),
    ("reboot", "Reboot"),
    ("paragontv", "Paragon TV"),
    ("paragonhome", "Paragon Home"),
    ("transit", "Paragon Transit"),
    ("paradex", "Paragon Paradex"),
    ("paragonaddons", "Paragon Add-ons"),
)
START = "paragontv"


class Home:
    def __init__(self, items=ITEMS):
        self.items = list(items)
        self.index = [key for key, _ in self.items].index(START)

    def up(self):
        self.index = (self.index - 1) % len(self.items)

    def down(self):
        self.index = (self.index + 1) % len(self.items)

    def reset(self):
        """Paragon TV selected again (each time the television goes off)."""
        self.index = [key for key, _ in self.items].index(START)

    @property
    def selected(self):
        return self.items[self.index][0]

    @property
    def name(self):
        return self.items[self.index][1]

    def view(self, open_, when=None):
        """when: the time now (a timestamp), for the clock and date (HomeMenuExtraInfo)."""
        # no name under the PARAGON TV mark for Paragon TV itself: the mark says it (the owner, 2026-12-07)
        view = {"open": bool(open_), "label": "" if self.selected == "paragontv" else self.name, "key": self.selected}
        if when is not None:
            view["time"] = kodi_time(when)
            view["date"] = kodi_date(when)
        return view


def kodi_date(when):
    """Kodi's System.Date, the region's long date (the boxes': USA): "Monday, December 7, 2026"."""
    day = datetime.datetime.fromtimestamp(when)
    return "%s, %s %d, %d" % (day.strftime("%A"), day.strftime("%B"), day.day, day.year)
