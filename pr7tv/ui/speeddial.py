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


def load(data_dir, config):
    """(channels {slot: channel}, shows {"slot": info}) as the speed dial window ends up with them."""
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
    # the window's own read of the settings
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


class SpeedDial:
    def __init__(self, tv, config, data_dir, logos_dir, show_art=lambda name, path: ""):
        """show_art(name, path) -> a show's picture (find_show_art with the library)."""
        self.tv = tv
        self.config = config
        self.data_dir = data_dir
        self.logos_dir = logos_dir
        self.show_art = show_art
        self.open = False
        self.focus = SHOWS[0]
        self.channels, self.shows = {}, {}
        self.show_images = [""] * 3
        self.channel_images = [""] * 4

    def show(self):
        self.channels, self.shows = load(self.data_dir, self.config)
        self.show_images = []
        for slot in range(1, 4):
            info = self.shows.get(str(slot))
            image = ""
            if info:
                name, path = show_name_and_path(info)
                image = self.show_art(name, path)
            self.show_images.append(image)
        self.channel_images = []
        for slot in range(1, 5):
            number = self.channels.get(slot)
            image = ""
            if number and number <= self.tv.max_channels:
                image = find_channel_art(self.logos_dir, self.tv.channels[number - 1].name)
            self.channel_images.append(image)
        self.open = True

    def move(self, direction):
        self.focus = NAVIGATION[self.focus].get(direction, self.focus)

    def close(self):
        self.open = False

    def direct(self):
        try:
            return int(self.config.get("SpeedDialDefaultAction")) == 0
        except ValueError:
            return True

    def select(self):
        """Select on the focused slot: what Paragon TV does next.

        ("channel", n): closed, tune to n. ("playshow", info): closed, the show's episodes (the episode
        browser). ("show menu" / "channel menu", slot): its menu (SpeedDialDefaultAction "Show Menu").
        ("assign show" / "assign channel", slot): an empty slot, offered for assigning. The menus and
        assigning are Kodi select dialogs.
        """
        if self.focus in SHOWS:
            slot = self.focus - 9200
            if str(slot) not in self.shows:
                return ("assign show", slot)
            if self.direct():
                self.open = False
                return ("playshow", self.shows[str(slot)])
            return ("show menu", slot)
        slot = self.focus - 9300
        if slot not in self.channels:
            return ("assign channel", slot)
        if self.direct():
            self.open = False
            return ("channel", self.channels[slot])
        return ("channel menu", slot)

    def view(self):
        return {"open": self.open, "focus": BUTTONS.index(self.focus),
                "shows": self.show_images, "channels": self.channel_images}
