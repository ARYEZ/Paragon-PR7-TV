"""The speed dial: Paragon TV's SpeedDialWindow and script.paragontv.SpeedDial.xml (no Qt).

Three show slots down the left, four channel slots down the right. A slot shows its picture (Kodi:
aspectratio "scale", filling the slot and cropping) or, when it's empty, just the background; the
focused slot gets its frame (focusshow.png, focuschan1-4.png: "EPISODE LIST", "SPEED DIAL: ONE"...).

Assignments (Overlay.loadSpeedDial, then SpeedDialWindow.loadSpeedDialSettings over them):
speeddial.json in the data folder first ({"channels": {"1": 12}, "shows": {"1": {...}}}), the
settings SpeedDialChannelN / SpeedDialShowN when it's missing or empty; then the window reads the
settings again and they win where they're set (a show as a dict written by str(), or the old
"title|channel|path").

Pictures (updateWindowProperties, on every open): a channel's is in the logo folder, "<name>_landscape.png",
then "genre_<name in lower case>_landscape.png", then "<name>.png"; only for channels up to the last one.
A show's: its folder's landscape.jpg / .png, fanart, banner when the saved path is a folder that exists,
else the library's art for the first show whose title contains the name, landscape before fanart before
banner (Kodi's local art for a show is its folder's files, so the same files are looked for there).

Keys: the buttons' <onup> / <ondown> / <onleft> / <onright> (no wrapping), Back closes. Kodi keeps the
window between opens and focuses the button that had the focus when it closed (CGUIWindow::
SaveControlStates / RestoreControlStates: defaultcontrol 9201 isn't "always").
"""

import ast
import json
import os

from ..engine.library import EPISODES

SHOWS = (9201, 9202, 9203)
CHANNELS = (9301, 9302, 9303, 9304)
BUTTONS = SHOWS + CHANNELS
NAVIGATION = {
    9201: {"down": 9202, "right": 9301},
    9202: {"up": 9201, "down": 9203, "right": 9302},
    9203: {"up": 9202, "right": 9303},
    9301: {"left": 9201, "down": 9302},
    9302: {"left": 9202, "up": 9301, "down": 9303},
    9303: {"left": 9203, "up": 9302, "down": 9304},
    9304: {"left": 9203, "up": 9303},
}
SHOW_ART = ("landscape.jpg", "landscape.png", "fanart.jpg", "fanart.png", "banner.jpg", "banner.png")


def load_overlay(data_dir, config):
    """Overlay.loadSpeedDial: speeddial.json, else (missing or empty) the settings. The number keys 1-4 go by
    these until the speed dial window has been opened (whose read the overlay then shares)."""
    channels, shows = {}, {}
    loaded = False
    path = os.path.join(data_dir, "speeddial.json")
    try:
        if os.path.exists(path):
            with open(path) as handle:
                data = json.load(handle)
            for key, value in data.get("channels", {}).items():
                try:
                    slot, channel = int(key), int(value)
                except (TypeError, ValueError):
                    continue
                if channel > 0:
                    channels[slot] = channel
            shows = data.get("shows", {})
            loaded = True
    except (OSError, ValueError, AttributeError):
        pass
    if not loaded or (not channels and not shows):
        for slot in range(1, 5):
            try:
                channel = int(config.get("SpeedDialChannel%d" % slot))
            except (TypeError, ValueError):
                continue
            if channel > 0:
                channels[slot] = channel
        for slot in range(1, 4):
            info = config.get("SpeedDialShow%d" % slot)
            if info:
                shows[str(slot)] = info
    return channels, shows


def load(data_dir, config):
    """(channels {slot: channel}, shows {"slot": info}) as the speed dial window ends up with them: the
    overlay's, then the window's own read of the settings (loadSpeedDialSettings) over them."""
    channels, shows = load_overlay(data_dir, config)
    for slot in range(1, 4):
        info = config.get("SpeedDialShow%d" % slot)
        if info:
            try:
                shows[str(slot)] = ast.literal_eval(info)
            except (ValueError, SyntaxError):
                parts = info.split("|")
                if len(parts) >= 3:
                    shows[str(slot)] = {"title": parts[0], "channel": int(parts[1]) if parts[1].isdigit() else 0,
                                        "path": parts[2]}
    for slot in range(1, 5):
        number = config.get("SpeedDialChannel%d" % slot)
        if number and number != "0":
            try:
                channels[slot] = int(number)
            except ValueError:
                pass
    return channels, shows


def show_name_and_path(info):
    if isinstance(info, dict):
        return info.get("title", ""), info.get("path", "")
    parts = str(info).split("|")
    return parts[0], parts[2] if len(parts) > 2 else None


def find_show_art(name, path, library_items, local_path):
    """A show slot's picture (findShowLandscape), or ""."""
    if path and os.path.exists(path):
        for art in SHOW_ART:
            candidate = os.path.join(path, art)
            if os.path.exists(candidate):
                return candidate
    wanted = name.lower()
    for item in library_items:
        if item.kind != EPISODES or wanted not in item.showtitle.lower():
            continue
        local = local_path(item.file)
        if not local:
            return ""
        folder = os.path.dirname(local)
        for show_folder in (folder, os.path.dirname(folder)):   # the show's folder: where tvshow.nfo is
            if os.path.exists(os.path.join(show_folder, "tvshow.nfo")):
                break
        else:
            show_folder = folder
        for art in ("landscape", "fanart", "banner"):
            for ext in (".jpg", ".png"):
                candidate = os.path.join(show_folder, art + ext)
                if os.path.exists(candidate):
                    return candidate
        return ""
    return ""


def find_channel_art(logos_dir, name):
    """A channel slot's picture (findChannelLandscape), or ""."""
    for file_name in (name + "_landscape.png", "genre_" + name.lower() + "_landscape.png", name + ".png"):
        candidate = os.path.join(logos_dir, file_name)
        if os.path.exists(candidate):
            return candidate
    return ""


def all_shows(library_items):
    """SpeedDialWindow.getAllShows: the library's TV shows by label (Kodi's VideoLibrary.GetTVShows sorted by
    label, ascending: case aside and numbers by value). Their ids are their order in the library, as Kodi
    numbers shows as it adds them; the path is Paragon TV's "videodb://tvshows/titles/<id>/"."""
    ids = {}
    for item in library_items:
        if item.kind == EPISODES and item.showtitle and item.showtitle not in ids:
            ids[item.showtitle] = len(ids) + 1
    titles = sorted(ids, key=natural_key)
    return [{"name": title, "channel": 0, "path": "videodb://tvshows/titles/%d/" % ids[title]} for title in titles]


def natural_key(text):
    """StringUtils::AlphaNumericCompare, near enough: case ignored, runs of digits compared as numbers."""
    import re
    return [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.split(r"(\d+)", text.lower()) if part]


class SpeedDial:
    """The window and its flows. Flows (press, context) are generators: they yield ("select", heading, labels)
    for each Kodi select dialog and get the chosen row (-1: backed out) sent in, or ("ok", heading, message)
    for Kodi's OK dialog; they end returning what the overlay does next: ("channel", n), ("playshow", info) or
    None (the window stays up)."""

    def __init__(self, tv, config, data_dir, logos_dir, show_art=lambda name, path: "", library_items=lambda: []):
        """show_art(name, path) -> a show's picture (find_show_art with the library); library_items() -> the
        library's items (for the list of shows to assign)."""
        self.tv = tv
        self.config = config
        self.data_dir = data_dir
        self.logos_dir = logos_dir
        self.show_art = show_art
        self.library_items = library_items
        self.open = False
        self.focus = SHOWS[0]
        self.channels, self.shows = load(data_dir, config)
        self.show_images = [""] * 3
        self.channel_images = [""] * 4
        self._art = {}
        self._art_at = None

    ART_KEPT = 600.0        # seconds a show's picture, once looked up, is used again before looking afresh

    def show(self, now=None):
        """Overlay.showSpeedDialMenu: the assignments read afresh. Paragon TV looked the shows' pictures up afresh
        each open: a library search and several file checks on the share per show, before the window drew (an odd
        pause on the boxes, the owner, 2026-12-12); here what was found is used again for ten minutes (a picture
        that has gone since is looked for again)."""
        import time
        now = time.monotonic() if now is None else now
        self.channels, self.shows = load(self.data_dir, self.config)
        if self._art_at is None or now - self._art_at > self.ART_KEPT:
            self._art, self._art_at = {}, now
        else:
            self._art = {key: art for key, art in self._art.items() if not art or os.path.exists(art)}
        self.refresh()
        self.open = True

    def refresh(self):
        """updateWindowProperties."""
        self.show_images = []
        for slot in range(1, 4):
            info = self.shows.get(str(slot))
            image = ""
            if info:
                key = show_name_and_path(info)
                if key not in self._art:
                    self._art[key] = self.show_art(*key)
                image = self._art[key]
            self.show_images.append(image)
        self.channel_images = []
        for slot in range(1, 5):
            number = self.channels.get(slot)
            image = ""
            if number and number <= self.tv.max_channels:
                image = find_channel_art(self.logos_dir, self.tv.channels[number - 1].name)
            self.channel_images.append(image)

    def save(self):
        """Overlay.saveSpeedDial: speeddial.json and the settings. Paragon TV wrote the JSON file when it
        stopped and each setting as it was changed; both are written at once here, which ends the same."""
        import time
        data = {"channels": {str(k): v for k, v in self.channels.items()}, "shows": self.shows,
                "version": "1.0", "lastUpdated": time.strftime("%Y-%m-%d %H:%M:%S")}
        try:
            with open(os.path.join(self.data_dir, "speeddial.json"), "w") as handle:
                json.dump(data, handle, indent=2)
        except OSError:
            pass
        for slot in range(1, 5):
            self.config.set_addon("SpeedDialChannel%d" % slot, str(self.channels.get(slot, 0)))
        for slot in range(1, 4):
            info = self.shows.get(str(slot))
            self.config.set_addon("SpeedDialShow%d" % slot, str(info) if info else "")

    def move(self, direction):
        self.focus = NAVIGATION[self.focus].get(direction, self.focus)

    def close(self):
        self.open = False

    def direct(self):
        try:
            return int(self.config.get("SpeedDialDefaultAction")) == 0
        except ValueError:
            return True

    # -- the flows ---------------------------------------------------------------------------

    def press(self):
        """Select on the focused slot (onClick -> handleShowButton / handleChannelButton)."""
        if self.focus in SHOWS:
            slot = self.focus - 9200
            if str(slot) not in self.shows:
                return (yield from self.assign_show(slot))
            if self.direct():
                self.open = False
                return ("playshow", self.shows[str(slot)])
            return (yield from self.show_menu(slot))
        slot = self.focus - 9300
        if slot not in self.channels:
            return (yield from self.assign_channel(slot))
        if self.direct():
            self.open = False
            return ("channel", self.channels[slot])
        return (yield from self.channel_menu(slot))

    def context(self):
        """The context menu key (a long press): with Direct Jump and "Long Press for Menu" on, the focused
        slot's menu (which does nothing for an empty slot)."""
        if self.direct() and self.config.get("SpeedDialHoldForMenu") == "true":
            if self.focus in SHOWS:
                return (yield from self.show_menu(self.focus - 9200))
            return (yield from self.channel_menu(self.focus - 9300))
        return None

    def show_menu(self, slot):
        if str(slot) not in self.shows:
            return None
        choice = yield ("select", "Show %d Action" % slot, ["Play Show", "Change Assignment", "Remove Assignment"])
        if choice == 0:
            self.open = False
            return ("playshow", self.shows[str(slot)])
        if choice == 1:
            return (yield from self.assign_show(slot))
        if choice == 2:
            del self.shows[str(slot)]
            self.save()
            self.refresh()
        return None

    def channel_menu(self, slot):
        if slot not in self.channels:
            return None
        channel = self.channels[slot]
        name = self.tv.channels[channel - 1].name if channel <= self.tv.max_channels else "Unknown"
        options = ["Jump to Channel %d (%s)" % (channel, name), "Change Assignment", "Remove Assignment"]
        choice = yield ("select", "Channel %d Action" % slot, options)
        if choice == 0:
            self.open = False
            return ("channel", channel)
        if choice == 1:
            return (yield from self.assign_channel(slot))
        if choice == 2:
            del self.channels[slot]
            self.save()
            self.refresh()
        return None

    def assign_show(self, slot):
        shows = all_shows(self.library_items())
        if not shows:
            yield ("ok", "No Shows", "No shows found in your channels.")
            return None
        choice = yield ("select", "Select Show for Slot %d" % slot, [show["name"] for show in shows])
        if choice >= 0:
            show = shows[choice]
            self.shows[str(slot)] = {"title": show["name"], "path": show.get("path", ""), "channel": show.get("channel", 0)}
            self.save()
            self.refresh()
        return None

    def assign_channel(self, slot):
        current = self.tv.current
        choice = yield ("select", "Assign Channel", ["Current Channel (%d)" % current, "Select from List"])
        if choice == 0:
            self.channels[slot] = current
        elif choice == 1:
            listed = ["%d - %s" % (n, self.tv.channels[n - 1].name)
                      for n in range(1, self.tv.max_channels + 1) if self.tv.channels[n - 1].isValid]
            if not listed:
                return None
            pick = yield ("select", "Select Channel", listed)
            if pick < 0:
                return None
            self.channels[slot] = int(listed[pick].split(" - ")[0])
        else:
            return None
        self.save()
        self.refresh()
        return None

    def view(self):
        return {"open": self.open, "focus": BUTTONS.index(self.focus),
                "shows": self.show_images, "channels": self.channel_images}
