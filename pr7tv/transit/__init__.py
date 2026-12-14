"""Paragon Transit (Aryez/script.paragon.transit) on a PR7-TV box: the owner's add-on for moving folders between the
boxes, its speed dial window and its network watch, run from its own code (addon/, pinned in PIN with every file's
sha256 in MANIFEST; tools/vendor_transit.sh brings a new version in) the way Paragon Home runs (runner.py: its
service.py in a process of its own while it's switched on, its default.py when it's opened), with stand-ins for
Kodi's modules (kodi.py over Paragon Home's, vfs.py for the files on the other boxes) talking to the app over the
same kind of bridge (the app's side: ui/transit.py).
"""

import os

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.join(HERE, "addon")
TRANSIT_ID = "script.paragon.transit"
NAME = "Paragon Transit"
ICON = os.path.join(ADDON, "icon.png")


def pinned():
    try:
        with open(os.path.join(HERE, "PIN"), encoding="utf-8") as handle:
            return handle.read().strip()
    except OSError:
        return ""


def profile(storage):
    """Transit's data folder, where Kodi kept it (its boxes and slots, places.json; its settings; its history)."""
    return os.path.join(storage, ".kodi", "userdata", "addon_data", TRANSIT_ID)
