"""The sidebar: Paragon TV's SidebarWindow and script.paragontv.Sidebar.xml (no Qt).

Opened from the overlay with the menu keys (Kodi's context menu, M, S) or Left while the info is up.
The menu's words are part of the background (SIDEBAR BG.png); the window draws only the focused row:
ptvButtonFocus.png with its name in black (FontSize_38). The other rows' labels have an empty <font/>,
so Kodi draws nothing for them, and the same goes for the channel name / show / time labels
(6002-6004), which SidebarWindow fills in. What shows besides: the time (System.Time) at the top and
the time left of what's playing (VideoPlayer / MusicPlayer.TimeRemaining(hh:mm:ss)) at the bottom.

Keys (SidebarWindow.onAction, the list's navigation): Up / Down move, wrapping round (the list has no
<onup> / <ondown>, so Kodi wraps); Select picks; Back or Right closes. The list is refilled on every
open with the first row selected (populateMenu), and the window always focuses it (defaultcontrol
always). It slides in from the left and out again in 0.3 s (WindowOpen / WindowClose); Paragon TV's
doModal returns, and the chosen thing happens, once it has slid out.
"""

import datetime

MENU = [
    ("EPG Guide", "epg"),
    ("Speed Dial", "speeddial"),
    ("Favorites", "favorites"),
    ("On Demand", "browse"),
    ("Playback", "settings"),
    ("Paragon Home", "homespeeddial"),
    ("Silence", "mute"),
    ("Blackout", "blackout"),
    ("Video Info", "codecinfo"),
]
SLIDE_SECONDS = 0.3


def kodi_time(when):
    """Kodi's System.Time in a 12-hour region (the boxes'): "9:05 PM"."""
    return datetime.datetime.fromtimestamp(when).strftime("%I:%M %p").lstrip("0")


def hh_mm_ss(seconds):
    """Kodi's TimeRemaining(hh:mm:ss): StringUtils::SecondsToTimeString, TIME_FORMAT_HH_MM_SS."""
    seconds = max(0, int(seconds))
    return "%02d:%02d:%02d" % (seconds // 3600, seconds // 60 % 60, seconds % 60)


class Sidebar:
    def __init__(self):
        self.open = False
        self.selected = 0

    def show(self):
        self.open = True
        self.selected = 0

    def up(self):
        self.selected = (self.selected - 1) % len(MENU)

    def down(self):
        self.selected = (self.selected + 1) % len(MENU)

    def select(self):
        """Select: the window closes with the row's action."""
        self.open = False
        return MENU[self.selected][1]

    def close(self):
        """Back or Right: closed, nothing chosen."""
        self.open = False

    def view(self, now, time_left=None):
        """time_left: seconds left of what's playing, or None when nothing plays (the label hides)."""
        return {"open": self.open, "selected": self.selected, "label": MENU[self.selected][0],
                "clock": kodi_time(now), "time_left": hh_mm_ss(time_left) if time_left is not None else ""}
