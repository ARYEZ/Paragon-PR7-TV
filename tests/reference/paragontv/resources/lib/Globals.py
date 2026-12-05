#   Copyright (C) 2025 Aryez
#
#
# This file is part of Paragon TV.
#
# Paragon TV is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# Paragon TV is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Paragon TV.  If not, see <http://www.gnu.org/licenses/>.

import os

import Settings
import xbmc
import xbmcaddon
import xbmcvfs
# Kodi 19 moved these three from xbmc to xbmcvfs. This add-on targets
# Krypton, where they are still on xbmc and xbmcvfs has no such names -- so
# call sites written the Kodi 19 way raise AttributeError there. Named once
# here, they work on both, and the whole set is done at once rather than
# waiting for each to surface on the television in turn.
for _moved in ("translatePath", "makeLegalFilename", "validatePath"):
    if not hasattr(xbmcvfs, _moved) and hasattr(xbmc, _moved):
        setattr(xbmcvfs, _moved, getattr(xbmc, _moved))
del _moved
from FileAccess import FileLock


def log(msg, level=xbmc.LOGDEBUG):
    try:
        xbmc.log(ADDON_ID + "-" + ascii(msg), level)
    except:
        pass


def uni(string, encoding="utf-8"):
    # Py2 decoded byte-strings to unicode and passed text/non-strings through.
    # On Python 3 all text is already str; only bytes need decoding.
    if isinstance(string, bytes):
        return string.decode(encoding)

    return string


def ascii(string):
    """Text with everything outside ASCII dropped.

    This is what turns a channel name into a file name -- the logos are
    looked up as `<ascii(name)>.png` -- so it has to strip on both Pythons or
    a channel with an accent in it silently stops finding its logo.

    The str test alone did not do that on Krypton. There str is bytes, so an
    accented name arrived as unicode, failed the test and came back
    unstripped; and a byte string that did match got .encode('ascii') called
    on it, which on Python 2 means an implicit decode first and raises on the
    very characters this exists to remove.
    """
    if isinstance(string, bytes):
        string = string.decode("utf-8", "ignore")
    if hasattr(string, "encode"):
        return string.encode("ascii", "ignore").decode("ascii")
    return string


ADDON = xbmcaddon.Addon(id="script.paragontv")
ADDON_ID = ADDON.getAddonInfo("id")
ADDON_NAME = ADDON.getAddonInfo("name")
LANGUAGE = ADDON.getLocalizedString

# Python 2/3 compatible path handling
_addon_path = ADDON.getAddonInfo("path")
CWD = _addon_path.decode("utf-8") if isinstance(_addon_path, bytes) else _addon_path

VERSION = ADDON.getAddonInfo("version")

TIMEOUT = 15 * 1000
PREP_CHANNEL_TIME = 60 * 60 * 24 * 5
NOTIFICATION_CHECK_TIME = 5
NOTIFICATION_TIME_BEFORE_END = 90
NOTIFICATION_DISPLAY_TIME = 8

MODE_RESUME = 1
MODE_ALWAYSPAUSE = 2
MODE_ORDERAIRDATE = 4
MODE_RANDOM = 8
MODE_REALTIME = 16
MODE_STARTMODES = MODE_RANDOM | MODE_REALTIME | MODE_RESUME

# Python 2/3 compatible path handling
_profile_path = ADDON.getAddonInfo("profile")
SETTINGS_LOC = _profile_path.decode("utf-8") if isinstance(_profile_path, bytes) else _profile_path
CHANNEL_SHARING = False
LOCK_LOC = xbmcvfs.translatePath(os.path.join(SETTINGS_LOC, "cache" + "/"))

if ADDON.getSetting("ChannelSharing") == "true":
    CHANNEL_SHARING = True
    LOCK_LOC = xbmcvfs.translatePath(
        os.path.join(ADDON.getSetting("SettingsFolder"), "cache" + "/")
    )

IMAGES_LOC = xbmcvfs.translatePath(os.path.join(CWD, "resources", "images" + "/"))
LOGOS_LOC = xbmcvfs.translatePath(os.path.join(CWD, "resources", "logos" + "/"))
CHANNELS_LOC = os.path.join(SETTINGS_LOC, "cache" + "/")
GEN_CHAN_LOC = os.path.join(CHANNELS_LOC, "generated" + "/")
MADE_CHAN_LOC = os.path.join(CHANNELS_LOC, "stored" + "/")
CHANNELBUG_LOC = xbmcvfs.translatePath(os.path.join(CHANNELS_LOC, "ChannelBug" + "/"))

SHORT_CLIP_ENUM = [15, 30, 60, 90, 120, 180, 240, 300, 360]
SEEK_FORWARD = [10, 30, 60, 180, 300, 600, 1800]
SEEK_BACKWARD = [-10, -30, -60, -180, -300, -600, -1800]
MEDIA_LIMIT = [10, 25, 50, 100, 250, 500, 1000, 0]
NUM_COLOUR = [
    "0xFFFF0000",
    "0xFF00FF00",
    "0xFF0000FF",
    "0xFFFFFF00",
    "0xFF00FFFF",
    "0xFFFFA500",
    "0xFFFF00FF",
    "0xFF808080",
    "0xFFFFFFFF",
]

GlobalFileLock = FileLock()
ADDON_SETTINGS = Settings.Settings()

TIME_BAR = "ptvTimeBar.png"
BUTTON_NO_FOCUS = "ptvButtonNoFocus.png"
BUTTON_FOCUS = "ptvButtonFocus.png"

RULES_ACTION_START = 1
RULES_ACTION_JSON = 2
RULES_ACTION_LIST = 4
RULES_ACTION_BEFORE_CLEAR = 8
RULES_ACTION_BEFORE_TIME = 16
RULES_ACTION_FINAL_MADE = 32
RULES_ACTION_FINAL_LOADED = 64
RULES_ACTION_OVERLAY_SET_CHANNEL = 128
RULES_ACTION_OVERLAY_SET_CHANNEL_END = 256

# Maximum is 10 for this
RULES_PER_PAGE = 4

ACTION_MOVE_LEFT = 1
ACTION_MOVE_RIGHT = 2
ACTION_MOVE_UP = 3
ACTION_MOVE_DOWN = 4
ACTION_PAGEUP = 5
ACTION_PAGEDOWN = 6
ACTION_SELECT_ITEM = 7
ACTION_PREVIOUS_MENU = (
    9,
    10,
    92,
    216,
    247,
    257,
    275,
    61467,
    61448,
)
ACTION_SHOW_INFO = 11
ACTION_STOP = 13
ACTION_OSD = 122
ACTION_NUMBER_0 = 58
ACTION_NUMBER_9 = 67
ACTION_INVALID = 999
