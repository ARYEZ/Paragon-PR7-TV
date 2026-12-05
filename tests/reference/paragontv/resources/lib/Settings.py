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
import re
import threading
import traceback

import Globals
import xbmc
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
from FileAccess import FileAccess

# loadSettings() runs these over every line of settings2.xml, and it runs
# whenever a caller forces a re-read -- setupChannel does, once per channel at
# startup. Compiled once here instead of looked up in re's cache on each of
# the two searches per line. Same pattern literals as before.
_RE_SETTING_ID = re.compile('setting id="(.*?)"')
_RE_SETTING_VALUE = re.compile(' value="(.*?)"')


class Settings:
    def __init__(self):
        self.logfile = xbmcvfs.translatePath(
            os.path.join(Globals.SETTINGS_LOC, "settings2.xml")
        )
        self.currentSettings = []
        # name -> its FIRST [name, value] entry in currentSettings, so lookups
        # are O(1) instead of a scan of every setting (startup alone does
        # thousands). Kept in step by loadSettings() and setSetting(), the
        # only places currentSettings changes; first-entry-wins matches the
        # old scan when settings2.xml holds a duplicate id.
        self._index = {}
        # The lines of settings2.xml that currentSettings is exactly the parse
        # of, or None when that is not known (never loaded, or changed since
        # by setSetting). setupChannel forces a reload per channel, and at
        # startup the file is the same each time: the parse is a function of
        # the lines alone, so re-parsing identical lines would rebuild the
        # same settings. The file is still read every time -- another process
        # (the autopilot sync, a satellite push) can replace it at any moment
        # -- only the parse of unchanged lines is skipped.
        self._parsedLines = None
        # Bumped by every setSetting, so a reload that a setSetting on another
        # thread overlapped does not record its lines as the settings' source.
        self._changes = 0
        self.alwaysWrite = 1
        # While > 0 a reload keeps what is in memory (see holdReloads)
        self._reloadHold = 0
        # Serialises reload, setSetting and write across threads. Reentrant:
        # setSetting writes while holding it. Readers don't take it -- a
        # reload builds the new settings aside and swaps them in at once, so
        # a read sees either the old set or the new one, never an empty one.
        self._lock = threading.RLock()

    def holdReloads(self):
        """Make loadSettings() keep the in-memory settings until released.

        For a batch of setSetting calls made with write-on-save off and
        written once at the end (Overlay's exit save of every channel's
        time): a forced reload on another thread in the middle -- the channel
        thread's setupChannel does one per channel -- would otherwise replace
        those unwritten values with the file's, and the final write would
        then save the old ones. Pair every call with releaseReloads().
        """
        self._reloadHold += 1

    def releaseReloads(self):
        if self._reloadHold > 0:
            self._reloadHold -= 1

    def loadSettings(self):
        with self._lock:
            self._loadSettingsLocked()

    def _loadSettingsLocked(self):
        self.log("Loading settings from " + self.logfile)

        if self._reloadHold:
            self.log("Reload held while a batch of settings is being saved")
            return
        curset = None

        if FileAccess.exists(self.logfile):
            try:
                fle = FileAccess.open(self.logfile, "r")
                curset = fle.readlines()
                fle.close()
            except:
                self.log("Exception when reading settings: ")
                self.log(traceback.format_exc(), xbmc.LOGERROR)
                # Keep the settings already in memory. This used to clear
                # them first and then fail on the unread lines, leaving an
                # empty set that the next write-on-save setSetting would have
                # written over settings2.xml.
                return

        parsed = self._parsedLines

        if curset is not None and parsed is not None and curset == parsed:
            return

        self._parsedLines = None
        changes = self._changes
        # Built aside and swapped in below. Clearing the live list and index
        # first left a window in which a getSetting on another thread found
        # nothing and fell back to the add-on's own settings ("" for anything
        # that only lives in settings2.xml -- an EPG tagline, say).
        newSettings = []
        newIndex = {}

        if curset is not None:
            for line in curset:
                name = _RE_SETTING_ID.search(line)

                if name:
                    val = _RE_SETTING_VALUE.search(line)

                    if val:
                        entry = [name.group(1), val.group(1).replace("&quot;", '"')]
                        newSettings.append(entry)

                        if entry[0] not in newIndex:
                            newIndex[entry[0]] = entry

        self._index = newIndex
        self.currentSettings = newSettings

        if curset is not None:
            self._parsedLines = curset

            if self._changes != changes:
                self._parsedLines = None

    def disableWriteOnSave(self):
        self.alwaysWrite = 0

    def log(self, msg, level=xbmc.LOGDEBUG):
        Globals.log("Settings: " + msg, level)

    def getSetting(self, name, force=False):
        if force:
            self.loadSettings()

        result = self.getSettingNew(name)

        if result is None:
            return self.realGetSetting(name)

        return result

    def getSettingNew(self, name):
        entry = self._index.get(name)

        if entry is None:
            return None

        return entry[1]

    def realGetSetting(self, name):
        try:
            val = Globals.ADDON.getSetting(name)
            return val
        except:
            return ""

    def setSetting(self, name, value):
        with self._lock:
            self._setSettingLocked(name, value)

    def _setSettingLocked(self, name, value):
        # Before the change, so a reload on another thread that has not yet
        # decided to skip its parse does not skip past this change.
        self._parsedLines = None
        entry = self._index.get(name)

        if entry is not None:
            entry[1] = value
        else:
            entry = [name, value]
            self.currentSettings.append(entry)
            self._index[name] = entry

        # And after it, so a reload that parsed while this was changing is not
        # left marked as a clean parse.
        self._changes += 1
        self._parsedLines = None

        if self.alwaysWrite == 1:
            self.writeSettings()

    def writeSettings(self):
        with self._lock:
            self._writeSettingsLocked()

    def _writeSettingsLocked(self):
        try:
            fle = FileAccess.open(self.logfile, "w")
        except:
            self.log("Unable to open the file for writing")
            return

        # Build the lines in a list and join once (+= on the text in this loop
        # was quadratic in the number of settings).
        parts = [Globals.uni("<settings>\n")]

        for setting in self.currentSettings:
            parts.append(
                Globals.uni('    <setting id="')
                + Globals.uni(setting[0])
                + Globals.uni('" value="')
                # A " in a value ended it early on the way back in (the value
                # pattern stops at the first "): a tagline of 'The "Best" of
                # TV' read back as 'The '. Written as &quot;, read back as ".
                + Globals.uni(setting[1]).replace(u'"', u"&quot;")
                + Globals.uni('" />\n')
            )

        parts.append(Globals.uni("</settings>\n"))
        fle.write(Globals.uni("").join(parts))
        fle.close()
