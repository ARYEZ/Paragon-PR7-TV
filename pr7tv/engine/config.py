"""Paragon TV's settings, read as Paragon TV reads them.

PR7-TV starts from a box's existing Paragon TV set-up, so it reads the same
two files from the add-on's data folder (userdata/addon_data/script.paragontv):

- settings2.xml: the channels (Channel_N_type, Channel_N_1, Channel_N_2,
  Channel_N_rule_..., Channel_N_time, ...) and some options;
- settings.xml: the add-on's options as Kodi saved them.

A setting is looked up in settings2.xml first, then settings.xml, then
Paragon TV's default (defaults.py), which is the order Paragon TV used; the
ones in ADDON_ONLY Paragon TV read from settings.xml alone. Both
files are lines of <setting id="..." value="..." />; a " in a value is
written &quot;.
"""

import os
import re

from .defaults import DEFAULTS

_RE_ID = re.compile('setting id="(.*?)"')
_RE_VALUE = re.compile(' value="(.*?)"')

# Read by Paragon TV with ADDON.getSetting (settings.xml), not settings2.xml.
ADDON_ONLY = {"ChannelResetSetting", "StartMode", "MediaLimit", "ShowSeEp",
              "ShowCapOverrides", "SatelliteMode"}

# MediaLimit's choices: 10, 25, 50, 100, 250, 500, 1000 items, no limit.
MEDIA_LIMIT = (10, 25, 50, 100, 250, 500, 1000, 0)

# Channel types (Channel_N_type) Paragon TV can build.
TYPE_PLAYLIST = 0
TYPE_TV_GENRE = 3
TYPE_MOVIE_GENRE = 4
TYPE_MUSIC_GENRE = 12
NO_TYPE = 9999


def read_settings_file(path):
    """{id: value} from a settings file; {} when there isn't one."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()
    except OSError:
        return {}

    values = {}
    for line in lines:
        name = _RE_ID.search(line)
        if not name:
            continue
        value = _RE_VALUE.search(line)
        if value:
            values.setdefault(name.group(1), value.group(1).replace("&quot;", '"'))
    return values


def write_settings_file(path, values, sort=False):
    """Write {id: value} as Paragon TV wrote settings2.xml (" as &quot;), atomically."""
    names = sorted(values) if sort else list(values)
    lines = ["<settings>\n"]
    for name in names:
        lines.append('    <setting id="%s" value="%s" />\n' % (name, str(values[name]).replace('"', "&quot;")))
    lines.append("</settings>\n")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as handle:
        handle.write("".join(lines))
    os.replace(path + ".new", path)


class PtvConfig:
    """Paragon TV's two settings files. `folder` is where they're saved (None: in memory only)."""

    def __init__(self, settings2=None, settings=None, folder=None):
        self.settings2 = dict(settings2 or {})
        self.settings = dict(settings or {})
        self.folder = folder

    @classmethod
    def from_folder(cls, folder):
        """The settings in a Paragon TV data folder."""
        return cls(read_settings_file(os.path.join(folder, "settings2.xml")),
                   read_settings_file(os.path.join(folder, "settings.xml")), folder)

    def reload(self):
        """Read both files again, in place (Paragon TV read them afresh each time it started; a satellite's
        settings2.xml is replaced by the master's push while it's off)."""
        if self.folder:
            fresh = PtvConfig.from_folder(self.folder)
            self.settings2, self.settings = fresh.settings2, fresh.settings

    def set(self, name, value):
        """Paragon TV's ADDON_SETTINGS.setSetting: into settings2.xml, saved at once."""
        self.settings2[name] = str(value)
        self.save_settings2()

    def set_addon(self, name, value):
        """Paragon TV's ADDON.setSetting: into settings.xml (Kodi kept it sorted by id)."""
        self.settings[name] = str(value)
        if self.folder:
            write_settings_file(os.path.join(self.folder, "settings.xml"), self.settings, sort=True)

    def save_settings2(self):
        if self.folder:
            write_settings_file(os.path.join(self.folder, "settings2.xml"), self.settings2)

    def get(self, name):
        if name in self.settings2 and name not in ADDON_ONLY:
            return self.settings2[name]
        if name in self.settings:
            return self.settings[name]
        return DEFAULTS.get(name, "")

    def flag(self, name):
        return self.get(name) == "true"

    def number(self, name, default=0):
        try:
            return int(self.get(name))
        except ValueError:
            return default

    def media_limit(self):
        index = self.number("MediaLimit", 1)
        return MEDIA_LIMIT[index] if 0 <= index < len(MEDIA_LIMIT) else 0

    def channel_type(self, number):
        try:
            return int(self.settings2["Channel_%d_type" % number])
        except (KeyError, ValueError):
            return NO_TYPE

    def channel_settings(self, number):
        return (self.settings2.get("Channel_%d_1" % number, ""),
                self.settings2.get("Channel_%d_2" % number, ""))

    def channel_count(self, resolve=lambda path: path):
        """The highest channel number that's set up (Paragon TV's findMaxChannels).

        resolve turns a type 0 channel's playlist (special://profile/...) into a path.
        """
        highest = 0
        for number in range(1, 1000):
            kind = self.channel_type(number)
            setting1 = self.channel_settings(number)[0]
            if kind == TYPE_PLAYLIST:
                if setting1 and os.path.exists(resolve(setting1)):
                    highest = number
            elif kind < 8 or kind == TYPE_MUSIC_GENRE:
                if setting1:
                    highest = number
        return highest
