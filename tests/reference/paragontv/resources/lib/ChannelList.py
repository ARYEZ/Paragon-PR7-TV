# -*- coding: utf-8 -*-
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

import datetime
import json
import os
import random
import re
import threading
import time
from collections import deque
from xml.dom.minidom import parse

import xbmc
import xbmcgui
from Channel import Channel
from EpisodeHistory import EpisodeHistory
from FileAccess import FileAccess
from Globals import *
from VideoParser import VideoParser


# Patterns used per JSON item while building channels, compiled once instead
# of looked up in re's cache on every search. The pattern strings are the
# exact literals the call sites used before.
_RE_JSON_ITEM = re.compile("{(.*?)}", re.DOTALL)
_RE_GENRE_LIST = re.compile('"genre" *: *\[(.*?)\]')
_RE_FILE = re.compile('"file" *: *"(.*?)",')
_RE_GENRE_FIELD = re.compile('"genre" *: *(\[[^\]]*\]|"[^"]*")')
_RE_DURATION = re.compile('"duration" *: *([0-9]*?),')
_RE_RUNTIME = re.compile('"runtime" *: *([0-9]*?),')
_RE_LABEL = re.compile('"label" *: *"(.*?)"')
_RE_ALBUM = re.compile('"album" *: *"(.*?)"')
_RE_ARTIST = re.compile('"artist" *: *"(.*?)"')
_RE_TRACK = re.compile('"track" *: *(.*?),')
_RE_SHOWTITLE = re.compile('"showtitle" *: *"(.*?)"')
_RE_PLOT = re.compile('"plot" *: *"(.*?)",')
_RE_SEASON = re.compile('"season" *: *(.*?),')
_RE_EPISODE = re.compile('"episode" *: *(.*?),')

# buildFileList shows its "added N entries" progress line on the first entry
# and every this-many entries; the others are held back and only shown if
# something other than the next "added" line would come after them (see
# _flushAddedProgress). Each update is a GUI call that drops the GIL.
_DIALOG_EVERY = 25


def _showCapKey(name):
    """How a show name is matched against the per-show cap overrides."""
    return uni(name).strip().lower()


def _loadShowCapOverrides():
    """The per-show episode caps set with the Show Cap Editor.

    ShowCapOverrides is "Show Name:N,Other Show:M", N episodes per 100 (1-100),
    keyed by library title; parsed exactly as the editor parses it. Returns
    {_showCapKey(name): N}. Unset, empty or unreadable gives {} -- the build
    then caps every show as before.
    """
    overrides = {}
    try:
        cap_str = uni(ADDON.getSetting("ShowCapOverrides") or "")
    except Exception:
        return overrides

    if not cap_str.strip():
        return overrides

    for entry in cap_str.split(","):
        entry = entry.strip()
        if ":" in entry:
            parts = entry.rsplit(":", 1)
            try:
                cap_value = int(parts[1].strip())
            except ValueError:
                continue
            overrides[_showCapKey(parts[0])] = min(100, max(1, cap_value))

    return overrides


def _showCapFor(limit, perHundred):
    """A per-100 cap scaled to a channel of `limit` episodes, at least 1."""
    return max(1, (limit * perHundred) // 100)


class ChannelList:
    def __init__(self):
        self.showGenreList = []
        self.movieGenreList = []
        self.musicGenreList = []
        self.channels = []
        self.videoParser = VideoParser()
        self.sleepTime = 0
        self.threadPaused = False
        self.runningActionChannel = 0
        self.runningActionId = 0
        self.enteredChannelCount = 0
        self.background = True
        self.globalBumperPosition = 1  # Shared bumper position across all channels
        self._bumperPool = None  # Lazily built, shuffled pool of ALL bumpers
        self._pendingAdded = None  # A held-back "added N entries" dialog update
        self.isSatellite = False  # Load-only consumer of the master's pushed channels
        self._inSetup = threading.local()  # Channels this thread is setting up
        random.seed()

    def readConfig(self):
        self.channelResetSetting = int(ADDON.getSetting("ChannelResetSetting"))
        self.log("Channel Reset Setting is " + str(self.channelResetSetting))
        self.forceReset = ADDON.getSetting("ForceChannelReset") == "true"
        self.log("Force Reset is " + str(self.forceReset))
        # Satellite boxes are pure consumers: they only ever LOAD the channels
        # the master pushes to them and never build their own.
        self.isSatellite = ADDON.getSetting("SatelliteMode") == "true"
        if self.isSatellite:
            self.log("PTV-SATELLITE: load-only mode ON - will load the master's "
                     "pushed channels and never build locally",
                     getattr(xbmc, "LOGNOTICE", xbmc.LOGINFO))
        self.updateDialog = xbmcgui.DialogProgress()
        self.startMode = int(ADDON.getSetting("StartMode"))
        self.log("Start Mode is " + str(self.startMode))
        self.backgroundUpdating = int(ADDON.getSetting("ThreadMode"))
        self.mediaLimit = MEDIA_LIMIT[int(ADDON.getSetting("MediaLimit"))]
        self.showSeasonEpisode = ADDON.getSetting("ShowSeEp") == "true"
        self.findMaxChannels()

        if self.forceReset:
            ADDON.setSetting("ForceChannelReset", "False")
            self.forceReset = False

        try:
            self.lastResetTime = int(ADDON_SETTINGS.getSetting("LastResetTime"))
        except:
            self.lastResetTime = 0

        try:
            self.lastExitTime = int(ADDON_SETTINGS.getSetting("LastExitTime"))
        except:
            self.lastExitTime = int(time.time())

        # Load global bumper position
        try:
            self.globalBumperPosition = int(ADDON_SETTINGS.getSetting("GlobalBumperPosition"))
            if self.globalBumperPosition < 1:
                self.globalBumperPosition = 1
        except:
            self.globalBumperPosition = 1

        self.log("Global Bumper Position loaded: " + str(self.globalBumperPosition))

    def setupList(self):
        self.readConfig()
        self.updateDialog.create(ADDON_NAME, "Updating channel list")
        self.updateDialog.update(0, "Updating channel list")
        self.updateDialogProgress = 0
        foundvalid = False
        makenewlists = False
        self.background = False

        if (self.backgroundUpdating > 0 and self.myOverlay.isMaster == True
                and not self.isSatellite):
            makenewlists = True

        # Go through all channels, create their arrays, and setup the new playlist
        for i in range(self.maxChannels):
            self.updateDialogProgress = i * 100 // self.enteredChannelCount
            self.updateDialog.update(
                self.updateDialogProgress,
                "Loading channel " + str(i + 1),
                "waiting for file lock",
            )
            self.channels.append(Channel())

            # If the user pressed cancel, stop everything and exit
            if self.updateDialog.iscanceled():
                self.log("Update channels cancelled")
                self.updateDialog.close()
                return None

            self.setupChannel(i + 1, False, makenewlists, False)

            if self.channels[i].isValid:
                foundvalid = True

        if makenewlists == True:
            ADDON.setSetting("ForceChannelReset", "false")

        # Fallback: if nothing loaded, try a build pass -- but NEVER on a
        # satellite. A satellite with no valid channels simply has nothing
        # pushed yet; it waits for the master rather than building its own.
        if foundvalid == False and makenewlists == False and not self.isSatellite:
            for i in range(self.maxChannels):
                self.updateDialogProgress = i * 100 // self.enteredChannelCount
                self.updateDialog.update(
                    self.updateDialogProgress,
                    "Updating channel " + str(i + 1),
                    "waiting for file lock",
                    "",
                )
                self.setupChannel(i + 1, False, True, False)

                if self.channels[i].isValid:
                    foundvalid = True
                    break

        if self.isSatellite:
            valid = sum(1 for ch in self.channels if ch.isValid)
            self.log(
                "PTV-SATELLITE: startup complete - loaded %d of %d channels from "
                "the master's push, built 0 locally" % (valid, self.maxChannels),
                getattr(xbmc, "LOGNOTICE", xbmc.LOGINFO),
            )

        self.updateDialog.update(100, "Update complete")
        self.updateDialog.close()

        return self.channels

    def log(self, msg, level=xbmc.LOGDEBUG):
        log("ChannelList: " + msg, level)

    # Determine the maximum number of channels by opening consecutive
    # playlists until we don't find one
    def findMaxChannels(self):
        self.log("findMaxChannels")
        self.maxChannels = 0
        self.enteredChannelCount = 0

        for i in range(999):
            chtype = 9999
            chsetting1 = ""
            chsetting2 = ""

            try:
                chtype = int(
                    ADDON_SETTINGS.getSetting("Channel_" + str(i + 1) + "_type")
                )
                chsetting1 = ADDON_SETTINGS.getSetting("Channel_" + str(i + 1) + "_1")
                chsetting2 = ADDON_SETTINGS.getSetting("Channel_" + str(i + 1) + "_2")
            except:
                pass

            if chtype == 0:
                if FileAccess.exists(xbmc.translatePath(chsetting1)):
                    self.maxChannels = i + 1
                    self.enteredChannelCount += 1
            elif chtype < 8 or chtype == 12:  # Added check for type 12
                if len(chsetting1) > 0:
                    self.maxChannels = i + 1
                    self.enteredChannelCount += 1

            if self.forceReset and (chtype != 9999):
                ADDON_SETTINGS.setSetting("Channel_" + str(i + 1) + "_changed", "True")

        self.log("findMaxChannels return " + str(self.maxChannels))

    def sendJSON(self, command):
        # On Krypton's Python 2, executeJSONRPC ASCII-encodes a unicode command
        # and dies on any non-ASCII character in it (e.g. a curly apostrophe in
        # a folder path when enumerating a directory tree). Send UTF-8 bytes so
        # the whole query survives regardless of what characters the paths hold.
        if not isinstance(command, bytes):
            command = command.encode("utf-8")
        data = xbmc.executeJSONRPC(command)
        return unicode(data, "utf-8", errors="ignore")

    def setupChannel(self, channel, background=False, makenewlist=False, append=False):
        # Refuse to re-enter a channel this thread is already setting up. A
        # channel marked changed has isSetup cleared while it rebuilds, so an
        # interleave rule sourcing from it (itself, or a pair interleaving each
        # other) called setupChannel on it again -- which cleared isSetup again
        # and recursed, rebuilding over and over (one library query each) until
        # Python's recursion limit, swallowed by a bare except. The refused call
        # changes nothing, so the rule sees the channel as it stands and goes
        # on as for any empty target. Tracked per thread: the background
        # builder and the startup load never block each other.
        try:
            active = self._inSetup.channels
        except AttributeError:
            if not hasattr(self, "_inSetup"):
                self._inSetup = threading.local()
            active = self._inSetup.channels = set()

        if channel in active:
            self.log(
                "setupChannel " + str(channel) + " is already being set up; not re-entering",
                xbmc.LOGWARNING,
            )
            return False

        active.add(channel)
        try:
            return self._setupChannel(channel, background, makenewlist, append)
        finally:
            active.discard(channel)

    def _setupChannel(self, channel, background=False, makenewlist=False, append=False):
        self.log("setupChannel " + str(channel))
        returnval = False
        createlist = makenewlist
        chtype = 9999
        chsetting1 = ""
        chsetting2 = ""
        needsreset = False
        self.background = background
        self.settingChannel = channel

        # Satellites only ever LOAD the master's pushed channels -- never build.
        # Force load-only no matter what flags the caller passed.
        if self.isSatellite:
            makenewlist = False
            append = False
            createlist = False

        try:
            chtype = int(ADDON_SETTINGS.getSetting("Channel_" + str(channel) + "_type"))
            chsetting1 = ADDON_SETTINGS.getSetting("Channel_" + str(channel) + "_1")
            chsetting2 = ADDON_SETTINGS.getSetting("Channel_" + str(channel) + "_2")
        except:
            pass

        while len(self.channels) < channel:
            self.channels.append(Channel())

        if chtype == 9999:
            self.channels[channel - 1].isValid = False
            return False

        self.channels[channel - 1].isSetup = True

        # Load channel-specific rules
        self.channels[channel - 1].loadRules(channel)

        # NEW: Apply global rules if enabled
        try:
            from GlobalRulesHandler import GlobalRulesHandler

            globalHandler = GlobalRulesHandler()

            # Apply global rules based on channel type
            if globalHandler.isChannelTypeEnabled(chtype):
                self.log(
                    "Applying global rules to channel "
                    + str(channel)
                    + " (type "
                    + str(chtype)
                    + ")"
                )
                globalHandler.applyGlobalRules(self.channels[channel - 1], chtype)
        except Exception as e:
            self.log("Error applying global rules: " + str(e))

        # Run start actions after all rules are loaded
        self.runActions(RULES_ACTION_START, channel, self.channels[channel - 1])

        try:
            # On a satellite, ignore the pushed Channel_N_changed flag: the m3u
            # that just arrived IS the current build, so load it rather than
            # treating it as needing a (never-happening) local rebuild.
            if not self.isSatellite:
                needsreset = (
                    ADDON_SETTINGS.getSetting("Channel_" + str(channel) + "_changed")
                    == "True"
                )

            if needsreset:
                self.channels[channel - 1].isSetup = False
        except:
            pass

        # If possible, use an existing playlist
        # Don't do this if we're appending an existing channel
        # Don't load if we need to reset anyway
        if (
            FileAccess.exists(CHANNELS_LOC + "channel_" + str(channel) + ".m3u")
            and append == False
            and needsreset == False
        ):
            try:
                self.channels[channel - 1].totalTimePlayed = int(
                    ADDON_SETTINGS.getSetting("Channel_" + str(channel) + "_time", True)
                )
                createlist = True

                if self.background == False:
                    self.updateDialog.update(
                        self.updateDialogProgress,
                        "Loading channel " + str(channel),
                        "reading playlist",
                        "",
                    )

                if (
                    self.channels[channel - 1].setPlaylist(
                        CHANNELS_LOC + "channel_" + str(channel) + ".m3u"
                    )
                    == True
                ):
                    self.channels[channel - 1].isValid = True
                    self.channels[channel - 1].fileName = (
                        CHANNELS_LOC + "channel_" + str(channel) + ".m3u"
                    )
                    returnval = True

                    # If this channel has been watched for longer than it lasts, reset the channel
                    if (
                        self.channelResetSetting == 0
                        and self.channels[channel - 1].totalTimePlayed
                        < self.channels[channel - 1].getTotalDuration()
                    ):
                        createlist = False

                    if self.channelResetSetting > 0 and self.channelResetSetting < 4:
                        timedif = time.time() - self.lastResetTime

                        if self.channelResetSetting == 1 and timedif < (60 * 60 * 24):
                            createlist = False

                        if self.channelResetSetting == 2 and timedif < (
                            60 * 60 * 24 * 7
                        ):
                            createlist = False

                        if self.channelResetSetting == 3 and timedif < (
                            60 * 60 * 24 * 30
                        ):
                            createlist = False

                        if timedif < 0:
                            createlist = False

                    if self.channelResetSetting == 4:
                        createlist = False
            except:
                pass

        # Satellites never rebuild -- re-assert load-only in case the load
        # block above re-enabled createlist based on reset timing.
        if self.isSatellite:
            createlist = False

        if createlist or needsreset:
            self.channels[channel - 1].isValid = False

            if makenewlist:
                try:
                    os.remove(CHANNELS_LOC + "channel_" + str(channel) + ".m3u")
                except:
                    pass

                append = False

                if createlist:
                    ADDON_SETTINGS.setSetting("LastResetTime", str(int(time.time())))

        if append == False:
            # if there is no start mode in the channel mode flags, set it to the default
            if self.channels[channel - 1].mode & MODE_STARTMODES == 0:
                if self.startMode == 0:
                    self.channels[channel - 1].mode |= MODE_RESUME
                elif self.startMode == 1:
                    self.channels[channel - 1].mode |= MODE_REALTIME
                elif self.startMode == 2:
                    self.channels[channel - 1].mode |= MODE_RANDOM

        if ((createlist or needsreset) and makenewlist) or append:
            if self.background == False:
                self.updateDialogProgress = (
                    (channel - 1) * 100 // self.enteredChannelCount
                )
                self.updateDialog.update(
                    self.updateDialogProgress,
                    "Updating channel " + str(channel),
                    "adding videos",
                    "",
                )

            if (
                self.makeChannelList(channel, chtype, chsetting1, chsetting2, append)
                == True
            ):
                if (
                    self.channels[channel - 1].setPlaylist(
                        CHANNELS_LOC + "channel_" + str(channel) + ".m3u"
                    )
                    == True
                ):
                    returnval = True
                    self.channels[channel - 1].fileName = (
                        CHANNELS_LOC + "channel_" + str(channel) + ".m3u"
                    )
                    self.channels[channel - 1].isValid = True

                    # Don't reset variables on an appending channel
                    if append == False:
                        self.channels[channel - 1].totalTimePlayed = 0
                        ADDON_SETTINGS.setSetting(
                            "Channel_" + str(channel) + "_time", "0"
                        )

                        if needsreset:
                            ADDON_SETTINGS.setSetting(
                                "Channel_" + str(channel) + "_changed", "False"
                            )
                            self.channels[channel - 1].isSetup = True

        self.runActions(RULES_ACTION_BEFORE_CLEAR, channel, self.channels[channel - 1])

        # Don't clear history when appending channels
        if self.background == False and append == False and self.myOverlay.isMaster:
            self.updateDialogProgress = (channel - 1) * 100 // self.enteredChannelCount
            self.updateDialog.update(
                self.updateDialogProgress,
                "Loading channel " + str(channel),
                "clearing history",
                "",
            )
            self.clearPlaylistHistory(channel)

        if append == False:
            self.runActions(
                RULES_ACTION_BEFORE_TIME, channel, self.channels[channel - 1]
            )

            if self.channels[channel - 1].mode & MODE_ALWAYSPAUSE > 0:
                self.channels[channel - 1].isPaused = True

            if self.channels[channel - 1].mode & MODE_RANDOM > 0:
                self.channels[channel - 1].showTimeOffset = random.randint(
                    0, self.channels[channel - 1].getTotalDuration()
                )

            if self.channels[channel - 1].mode & MODE_REALTIME > 0:
                timedif = int(self.myOverlay.timeStarted) - self.lastExitTime
                self.channels[channel - 1].totalTimePlayed += timedif

            if self.channels[channel - 1].mode & MODE_RESUME > 0:
                self.channels[channel - 1].showTimeOffset = self.channels[
                    channel - 1
                ].totalTimePlayed
                self.channels[channel - 1].totalTimePlayed = 0

            # An empty playlist (or one whose items all last 0 s) never gets
            # past its saved offset: each step subtracts nothing, so startup
            # hung here. Only walk when there is length to walk through.
            while (
                self.channels[channel - 1].getTotalDuration() > 0
                and self.channels[channel - 1].showTimeOffset
                > self.channels[channel - 1].getCurrentDuration()
            ):
                self.channels[channel - 1].showTimeOffset -= self.channels[
                    channel - 1
                ].getCurrentDuration()
                self.channels[channel - 1].addShowPosition(1)

        self.channels[channel - 1].name = self.getChannelName(chtype, chsetting1)

        if ((createlist or needsreset) and makenewlist) and returnval:
            self.runActions(
                RULES_ACTION_FINAL_MADE, channel, self.channels[channel - 1]
            )
        else:
            self.runActions(
                RULES_ACTION_FINAL_LOADED, channel, self.channels[channel - 1]
            )

        return returnval

    def clearPlaylistHistory(self, channel):
        self.log("clearPlaylistHistory")

        if self.channels[channel - 1].isValid == False:
            self.log("channel not valid, ignoring")
            return

        # if we actually need to clear anything
        if self.channels[channel - 1].totalTimePlayed > (60 * 60 * 24 * 2):
            try:
                fle = FileAccess.open(
                    CHANNELS_LOC + "channel_" + str(channel) + ".m3u", "w"
                )
            except:
                self.log(
                    "clearPlaylistHistory Unable to open the smart playlist",
                    xbmc.LOGERROR,
                )
                return

            # Accumulate into a list and join once; appending with += to a
            # unicode string in this loop was O(n^2). Also cache each item's
            # duration (it was fetched twice per item).
            parts = [uni("#EXTM3U\n")]
            tottime = 0
            timeremoved = 0
            chan = self.channels[channel - 1]

            # One consistent snapshot of the playlist under a single lock
            # hold, instead of five locked accessor calls (each also wrapping
            # the index) per entry.
            for item in chan.Playlist.getItemsSnapshot():
                dur = item.duration
                tottime += dur

                if tottime > (chan.totalTimePlayed - (60 * 60 * 12)):
                    epit = item.episodetitle
                    if ". " in epit:
                        param, epit = epit.split(". ", 1)
                    tmpstr = str(dur) + ","
                    tmpstr += (
                        item.title
                        + "//"
                        + epit
                        + "//"
                        + item.description
                    )
                    tmpstr = uni(tmpstr[:2036])
                    tmpstr = (
                        tmpstr.replace("\\n", " ")
                        .replace("\\r", " ")
                        .replace('\\"', '"')
                    )
                    tmpstr = (
                        uni(tmpstr)
                        + uni("\n")
                        + uni(item.filename)
                    )
                    parts.append(uni("#EXTINF:") + uni(tmpstr) + uni("\n"))
                else:
                    timeremoved = tottime

            fle.write(uni("").join(parts))
            fle.close()

            if timeremoved > 0:
                if (
                    self.channels[channel - 1].setPlaylist(
                        CHANNELS_LOC + "channel_" + str(channel) + ".m3u"
                    )
                    == False
                ):
                    self.channels[channel - 1].isValid = False
                else:
                    self.channels[channel - 1].totalTimePlayed -= timeremoved
                    # Write this now so anything sharing the playlists will get the proper info
                    ADDON_SETTINGS.setSetting(
                        "Channel_" + str(channel) + "_time",
                        str(self.channels[channel - 1].totalTimePlayed),
                    )

    def getChannelName(self, chtype, setting1):
        self.log("getChannelName " + str(chtype))

        if len(setting1) == 0:
            return ""

        if chtype == 0:
            return self.getSmartPlaylistName(setting1)
        elif chtype == 3:
            return setting1 + " TV"
        elif chtype == 4:
            return setting1 + " Movies"
        elif chtype == 12:
            return "Music Genre - " + setting1

        return ""

    def getSmartPlaylistName(self, fle):
        self.log("getSmartPlaylistName")
        fle = xbmc.translatePath(fle)

        try:
            xml = FileAccess.open(fle, "r")
        except:
            self.log("getSmartPlaylistName Unable to open " + fle)
            return ""

        try:
            dom = parse(xml)
        except:
            self.log("getSmartPlaylistName Unable to parse " + fle)
            xml.close()
            return ""

        xml.close()

        try:
            plname = dom.getElementsByTagName("name")
            self.log("getSmartPlaylistName return " + plname[0].childNodes[0].nodeValue)
            return plname[0].childNodes[0].nodeValue
        except:
            self.log("getSmartPlaylistName return")
            return ""

    # Open the smart playlist and read the name out of it...this is the channel name
    # Smart Distribution Methods - WORKING VERSION WITHOUT EPISODE TRACKING
    def weighted_choice(self, options, weights):
        """
        Select an option based on weighted probabilities.

        Args:
            options: List of options to choose from
            weights: List of weights corresponding to each option

        Returns:
            Selected option
        """
        total = sum(weights)
        if total == 0:
            return random.choice(options)

        r = random.uniform(0, total)
        upto = 0
        for i, w in enumerate(weights):
            if upto + w >= r:
                return options[i]
            upto += w

        return options[-1]

    def applySmartDistribution(self, fileList, limit, channel):
        """
        Applies smart distribution WITH episode history tracking.

        Features:
        - Every show gets at least 1 episode
        - Hard cap of 5% (max 5 episodes per 100 total)
        - Exception: channels with <10 shows get no hard cap
        - Per-show caps from the Show Cap Editor (N per 100) override both
        - Weighted selection favors smaller shows
        - Episode history tracking (per-show exhaustion)

        Args:
            fileList: List of all available episodes (episode strings)
            limit: Maximum number of episodes to return
            channel: Channel number being processed

        Returns:
            List of distributed episodes
        """
        self.log(
            "applySmartDistribution: Starting for channel %d with %d episodes, limit %d"
            % (channel, len(fileList), limit)
        )

        if len(fileList) == 0:
            return []

        # Check if episode history tracking is enabled
        history_enabled = ADDON_SETTINGS.getSetting("EpisodeHistory_Enabled") == "true"
        episode_history = None

        if history_enabled:
            episode_history = EpisodeHistory(channel)
            episode_history.load()
            self.log("applySmartDistribution: Episode history tracking ENABLED")
        else:
            self.log("applySmartDistribution: Episode history tracking DISABLED")

        # Parse fileList to group episodes by show
        episodes_by_show = {}

        for episode_str in fileList:
            try:
                # Parse the episode string (format: duration,show//episode//description\nfilepath)
                parts = episode_str.split("\n")
                if len(parts) >= 2:
                    info_parts = parts[0].split(",", 1)
                    if len(info_parts) >= 2:
                        # Extract show name
                        show_info = info_parts[1].split("//")
                        show_name = show_info[0] if show_info else "Unknown"

                        if show_name not in episodes_by_show:
                            episodes_by_show[show_name] = []
                        episodes_by_show[show_name].append(episode_str)
            except:
                self.log(
                    "applySmartDistribution: Error parsing episode string",
                    xbmc.LOGWARNING,
                )
                continue

        # Apply episode history filtering if enabled
        # Also track total episode counts for each show
        show_totals = {}
        if history_enabled and episode_history:
            original_count = sum(len(eps) for eps in episodes_by_show.values())

            for show_name in list(episodes_by_show.keys()):
                all_episodes = episodes_by_show[show_name]
                # Store total count before filtering
                show_totals[show_name] = len(all_episodes)
                available_episodes = episode_history.get_available_episodes(show_name, all_episodes)
                episodes_by_show[show_name] = available_episodes

                filtered_count = len(all_episodes) - len(available_episodes)
                if filtered_count > 0:
                    self.log(
                        "  %s: Filtered %d played episodes, %d available"
                        % (show_name, filtered_count, len(available_episodes))
                    )

            filtered_total = sum(len(eps) for eps in episodes_by_show.values())
            self.log(
                "applySmartDistribution: History filter: %d -> %d episodes"
                % (original_count, filtered_total)
            )
        else:
            # If history not enabled, still capture totals for potential future use
            for show_name in episodes_by_show.keys():
                show_totals[show_name] = len(episodes_by_show[show_name])

        # Count unique shows
        num_shows = len(episodes_by_show)
        self.log("applySmartDistribution: Found %d unique shows" % num_shows)

        # Log show breakdown
        for show, episodes in episodes_by_show.items():
            self.log("  %s: %d episodes" % (show, len(episodes)))

        # Determine if we should apply hard cap
        apply_hard_cap = num_shows >= 10

        if apply_hard_cap:
            hard_cap_per_show = max(1, int(limit * 0.05))  # 5% cap, minimum 1
            self.log(
                "applySmartDistribution: Hard cap ENABLED - %d episodes max per show"
                % hard_cap_per_show
            )
        else:
            hard_cap_per_show = limit  # No limit for small channels
            self.log(
                "applySmartDistribution: Hard cap DISABLED - only %d shows" % num_shows
            )

        # Randomize episodes within each show
        for show in episodes_by_show:
            random.shuffle(episodes_by_show[show])

        # First pass: Give every show at least 1 episode
        distributed_list = []
        episodes_taken = {}

        for show in episodes_by_show:
            if len(distributed_list) >= limit:
                break
            if len(episodes_by_show[show]) > 0:
                selected_episode = episodes_by_show[show][0]
                distributed_list.append(selected_episode)
                episodes_taken[show] = 1
                # Extract filename for logging
                try:
                    filename = os.path.basename(selected_episode.split("\n")[1])
                    self.log("  Guaranteed episode for %s: %s" % (show, filename))
                except:
                    self.log("  Guaranteed episode for %s" % show)
            else:
                episodes_taken[show] = 0

        # Second pass: Distribute remaining slots using weighted selection
        remaining_slots = limit - len(distributed_list)
        self.log(
            "applySmartDistribution: %d guaranteed episodes, %d remaining slots"
            % (len(distributed_list), remaining_slots)
        )

        # Per-show weights live in a fixed-order list and only the picked show's
        # weight is recomputed each slot -- the weight of every other show is
        # unchanged by a pick. (Previously every show's weight was recomputed
        # into a fresh dict on every slot: O(slots x shows).) Selection below is
        # the same single random draw and cumulative walk as weighted_choice(),
        # over the same weights in the same show order.
        show_order = list(episodes_by_show)
        avail_counts = [len(episodes_by_show[s]) for s in show_order]
        taken_counts = [episodes_taken.get(s, 0) for s in show_order]

        # Per-show caps from the Show Cap Editor ("N per 100") replace the
        # channel's cap for those shows -- on any channel, including the small
        # ones that otherwise have no cap, since the cap was set on purpose.
        # Every other show keeps hard_cap_per_show. With no overrides set this
        # is hard_cap_per_show for every show, as before.
        cap_overrides = _loadShowCapOverrides()
        show_caps = []
        for s in show_order:
            per_hundred = cap_overrides.get(_showCapKey(s))
            if per_hundred is None:
                show_caps.append(hard_cap_per_show)
            else:
                show_caps.append(_showCapFor(limit, per_hundred))
                self.log(
                    "applySmartDistribution: %s capped at %d (%d per 100)"
                    % (s, show_caps[-1], per_hundred)
                )

        def show_weight(i):
            current_taken = taken_counts[i]
            available_episodes = avail_counts[i]

            # Ineligible (0) if show is at its cap or has no more episodes
            if (
                current_taken >= show_caps[i]
                or current_taken >= available_episodes
            ):
                return 0

            # Weight calculation: smaller libraries get higher weights
            # Base weight of 100, then divide by library size
            base_weight = 100.0
            size_factor = max(1, available_episodes)
            weight = base_weight / size_factor

            # Bonus for shows with fewer episodes taken so far
            taken_penalty = current_taken * 10
            return max(1, weight - taken_penalty)

        weight_list = [show_weight(i) for i in range(len(show_order))]
        eligible_count = len([w for w in weight_list if w])

        for slot in range(remaining_slots):
            # If no eligible shows, break
            if eligible_count == 0:
                break

            # Weighted pick (eligible weights are always >= 1, so ineligible
            # zero-weight entries never change the running sum or get picked).
            total = sum(weight_list)
            r = random.uniform(0, total)
            upto = 0
            pick = -1
            last_eligible = -1
            for i, w in enumerate(weight_list):
                if not w:
                    continue
                last_eligible = i
                if upto + w >= r:
                    pick = i
                    break
                upto += w
            if pick == -1:
                pick = last_eligible
            selected_show = show_order[pick]

            # Add next episode from selected show
            ep_index = taken_counts[pick]
            if ep_index < avail_counts[pick]:
                selected_episode = episodes_by_show[selected_show][ep_index]
                distributed_list.append(selected_episode)
                taken_counts[pick] += 1
                episodes_taken[selected_show] = taken_counts[pick]

            # Only the picked show's weight/eligibility can have changed.
            new_weight = show_weight(pick)
            if weight_list[pick] and not new_weight:
                eligible_count -= 1
            weight_list[pick] = new_weight

        # Apply episode spacing
        distributed_list = self.spaceEpisodes(distributed_list, minimum_spacing=3)

        # Log final distribution
        self.log("applySmartDistribution: Final distribution:")
        show_counts = {}
        for episode_str in distributed_list:
            try:
                parts = episode_str.split("\n")[0].split(",", 1)
                if len(parts) >= 2:
                    show_name = parts[1].split("//")[0]
                    show_counts[show_name] = show_counts.get(show_name, 0) + 1
            except:
                pass

        for show, count in sorted(show_counts.items()):
            self.log("  %s: %d episodes" % (show, count))

        # Save episode history if enabled. In watch-based mode the player marks
        # episodes as the viewer actually watches them, so the build must NOT
        # mark everything it queued as played -- it only persists the
        # total_available tracking that get_available_episodes updated above.
        if history_enabled and episode_history:
            watch_based = ADDON_SETTINGS.getSetting("WatchBasedHistory") == "true"
            if not watch_based:
                episode_history.mark_episodes_played(distributed_list, show_totals)
            episode_history.save()
            self.log("applySmartDistribution: Episode history saved (watch_based=%s)"
                     % watch_based)

        # Check if distribution statistics tracking is enabled
        stats_enabled = ADDON_SETTINGS.getSetting("DistributionStats_Enabled") == "true"

        if stats_enabled:
            # Calculate distribution statistics
            stats = self.calculateDistributionStats(distributed_list, limit, minimum_spacing=3)

            # Log statistics
            self.log("applySmartDistribution: Distribution Statistics:")
            self.log("  Shows: %d" % stats["num_shows"])
            self.log("  Hard cap violations: %d" % stats["cap_violations"])
            self.log("  Spacing violations: %d" % stats["spacing_violations"])
            self.log("  Average spacing: %.1f episodes" % stats["average_spacing"])

            # Save statistics to file for dashboard
            self.saveDistributionStats(channel, stats)

            # Show statistics dashboard if auto-show enabled
            show_stats = ADDON_SETTINGS.getSetting("ShowDistributionStats") == "true"
            if show_stats:
                self.showDistributionStatsDashboard(channel)
        else:
            self.log("applySmartDistribution: Distribution statistics tracking DISABLED")

        self.log(
            "applySmartDistribution: Completed - returning %d episodes"
            % len(distributed_list)
        )
        return distributed_list

    def spaceEpisodes(self, episode_list, minimum_spacing=3):
        """
        Rearranges episodes to ensure episodes from the same show don't appear too close together.
        STRICTLY enforces minimum spacing with graceful fallback.

        Args:
            episode_list: List of episode strings
            minimum_spacing: Minimum number of other episodes between episodes of the same show

        Returns:
            Rearranged episode list
        """
        self.log(
            "spaceEpisodes: STRICT spacing enforcement - minimum gap of %d" % minimum_spacing
        )

        if len(episode_list) <= 1:
            return episode_list

        # Extract show names from episodes
        show_episodes = {}
        for i, episode in enumerate(episode_list):
            try:
                parts = episode.split("\n")[0].split(",", 1)
                if len(parts) >= 2:
                    show_name = parts[1].split("//")[0]
                    if show_name not in show_episodes:
                        show_episodes[show_name] = []
                    show_episodes[show_name].append((i, episode))
            except:
                continue

        # If we only have one show, just return the original list
        if len(show_episodes) <= 1:
            return episode_list

        # Build spaced list with STRICT enforcement.
        #
        # Each step places the show with the largest gap since it last aired
        # (never-aired shows count as an infinite gap; ties go to the show with
        # the most remaining episodes, then to the original show order). That
        # greedy rule reduces to a fixed schedule:
        #   1. every show is placed once, never-aired first, ordered by most
        #      episodes (stable, so equal counts keep the original order);
        #   2. after that the largest gap always belongs to the show that aired
        #      longest ago -- a round-robin over the shows that still have
        #      episodes.
        # A queue produces exactly that order in O(n), instead of rescanning
        # and sorting every remaining show for every placed episode.
        spaced_list = []
        last_show_positions = {}
        remaining_episodes = {}
        spacing_violations = 0

        # Initialize remaining episodes
        for show, eps in show_episodes.items():
            remaining_episodes[show] = [ep for ep in eps]

        next_index = dict((show, 0) for show in remaining_episodes)
        rotation = deque(
            sorted(
                list(remaining_episodes.keys()),
                key=lambda s: len(remaining_episodes[s]),
                reverse=True,
            )
        )

        while rotation:
            selected_show = rotation.popleft()

            if selected_show in last_show_positions:
                actual_spacing = len(spaced_list) - last_show_positions[selected_show] - 1
            else:
                actual_spacing = float('inf')  # Never placed before - always valid

            if actual_spacing >= minimum_spacing:
                if actual_spacing != float('inf'):
                    self.log(
                        "  Placed %s with spacing=%d (strict)" % (selected_show, actual_spacing)
                    )
            else:
                # FALLBACK - no show meets the gap; this is the best effort
                spacing_violations += 1
                self.log(
                    "  WARNING: Spacing violation #%d - Placed %s with spacing=%d (minimum=%d)"
                    % (spacing_violations, selected_show, actual_spacing, minimum_spacing),
                    xbmc.LOGWARNING
                )

            # Add episode from selected show
            eps = remaining_episodes[selected_show]
            episode = eps[next_index[selected_show]]
            next_index[selected_show] += 1
            spaced_list.append(episode[1])
            last_show_positions[selected_show] = len(spaced_list) - 1

            # Back of the rotation while the show still has episodes
            if next_index[selected_show] < len(eps):
                rotation.append(selected_show)

        # Final summary
        if spacing_violations > 0:
            self.log(
                "spaceEpisodes: Completed with %d spacing violations (%.1f%%)"
                % (spacing_violations, 100.0 * spacing_violations / len(spaced_list)),
                xbmc.LOGWARNING
            )
        else:
            self.log("spaceEpisodes: Completed - PERFECT spacing maintained for all %d episodes" % len(spaced_list))

        return spaced_list

    def calculateDistributionStats(self, distributed_list, limit, minimum_spacing=3):
        """
        Calculate statistics about the distributed episode list.

        Args:
            distributed_list: Final distributed episode list
            limit: Total number of episodes in the list
            minimum_spacing: Minimum spacing that was enforced

        Returns:
            Dictionary with statistics
        """
        if len(distributed_list) == 0:
            return {
                "cap_violations": 0,
                "spacing_violations": 0,
                "average_spacing": 0,
                "num_shows": 0,
                "show_counts": {}
            }

        # Parse episodes to count shows and check distribution
        show_counts = {}
        show_positions = {}  # Track positions of each show's episodes

        for idx, episode_str in enumerate(distributed_list):
            try:
                parts = episode_str.split("\n")[0].split(",", 1)
                if len(parts) >= 2:
                    show_name = parts[1].split("//")[0]
                    show_counts[show_name] = show_counts.get(show_name, 0) + 1

                    if show_name not in show_positions:
                        show_positions[show_name] = []
                    show_positions[show_name].append(idx)
            except:
                pass

        # Check for cap violations: the 5% cap (10+ shows only), or a show's
        # own cap from the Show Cap Editor, which applies on any channel
        hard_cap = max(1, int(limit * 0.05))
        cap_overrides = _loadShowCapOverrides()
        cap_violations = 0
        for show, count in show_counts.items():
            per_hundred = cap_overrides.get(_showCapKey(show))
            if per_hundred is not None:
                if count > _showCapFor(limit, per_hundred):
                    cap_violations += 1
            elif count > hard_cap and len(show_counts) >= 10:  # Only applies with 10+ shows
                cap_violations += 1

        # Calculate spacing violations and average spacing
        spacing_violations = 0
        total_spacings = 0
        spacing_sum = 0

        for show, positions in show_positions.items():
            if len(positions) > 1:
                for i in range(len(positions) - 1):
                    spacing = positions[i + 1] - positions[i] - 1
                    spacing_sum += spacing
                    total_spacings += 1

                    if spacing < minimum_spacing:
                        spacing_violations += 1

        average_spacing = spacing_sum / total_spacings if total_spacings > 0 else 0

        return {
            "cap_violations": cap_violations,
            "spacing_violations": spacing_violations,
            "average_spacing": average_spacing,
            "num_shows": len(show_counts),
            "show_counts": show_counts,
            "hard_cap": hard_cap,
            "minimum_spacing": minimum_spacing
        }

    def showDistributionStats(self, stats, channel):
        """
        Display distribution statistics in a notification.

        Args:
            stats: Statistics dictionary from calculateDistributionStats
            channel: Channel number
        """
        # Build message lines
        lines = []

        # Hard cap status
        if stats["num_shows"] >= 10:
            if stats["cap_violations"] == 0:
                lines.append("[COLOR green][OK][/COLOR] No show exceeds 5% cap (max %d)" % stats["hard_cap"])
            else:
                lines.append("[COLOR red][X][/COLOR] %d show(s) exceed 5%% cap" % stats["cap_violations"])
        else:
            lines.append("[COLOR cyan][-][/COLOR] Hard cap disabled (%d shows)" % stats["num_shows"])

        # Spacing status
        if stats["spacing_violations"] == 0:
            lines.append("[COLOR green][OK][/COLOR] Perfect spacing maintained")
        else:
            # Check if violations are unavoidable (very few shows)
            if stats["num_shows"] <= 2:
                lines.append("[COLOR yellow][!][/COLOR] %d spacing violations (unavoidable with %d show%s)" % (
                    stats["spacing_violations"],
                    stats["num_shows"],
                    "" if stats["num_shows"] == 1 else "s"
                ))
            else:
                lines.append("[COLOR yellow][!][/COLOR] %d spacing violations" % stats["spacing_violations"])

        # Average spacing
        if stats["average_spacing"] > 0:
            lines.append("[COLOR cyan][-][/COLOR] Average spacing: %.1f episodes" % stats["average_spacing"])

        # Show dialog
        message = "\n".join(lines)
        xbmcgui.Dialog().ok(
            "Channel %d - Distribution Statistics" % channel,
            message
        )

    def saveDistributionStats(self, channel, stats):
        """
        Save distribution statistics to JSON file for dashboard viewing.

        Args:
            channel: Channel number
            stats: Statistics dictionary from calculateDistributionStats
        """
        try:
            # Get stats directory
            settings_folder = ADDON.getAddonInfo("profile")
            cache_loc = xbmc.translatePath(os.path.join(settings_folder, "cache"))
            stats_dir = xbmc.translatePath(os.path.join(cache_loc, "distribution_stats"))

            # Create directory if needed
            if not os.path.exists(stats_dir):
                os.makedirs(stats_dir)

            # Add timestamp
            stats["timestamp"] = datetime.datetime.now().isoformat()

            # Save to file
            stats_file = os.path.join(stats_dir, "channel_{}_stats.json".format(channel))
            with open(stats_file, "w") as f:
                json.dump(stats, f, indent=2)

            self.log("Saved distribution stats for channel {}".format(channel))

        except Exception as e:
            self.log("Failed to save distribution stats: {}".format(str(e)), xbmc.LOGERROR)

    def showDistributionStatsDashboard(self, channel):
        """
        Launch the distribution statistics dashboard.

        Args:
            channel: Channel number (for context, dashboard shows all channels)
        """
        try:
            import ptv_distribution_stats
            dashboard = ptv_distribution_stats.DistributionStatsDashboard()
            dashboard.show_main_dashboard()
        except Exception as e:
            self.log("Failed to show distribution dashboard: {}".format(str(e)), xbmc.LOGERROR)
            # Fallback to simple dialog
            xbmcgui.Dialog().ok(
                "Distribution Statistics",
                "Unable to load dashboard.",
                "Check log for details."
            )

    def makeChannelList(self, channel, chtype, setting1, setting2, append=False):
        self.log("makeChannelList " + str(channel))
        israndom = False
        fileList = []

        if chtype == 0:
            if (
                FileAccess.copy(setting1, MADE_CHAN_LOC + os.path.split(setting1)[1])
                == False
            ):
                if (
                    FileAccess.exists(MADE_CHAN_LOC + os.path.split(setting1)[1])
                    == False
                ):
                    self.log("Unable to copy or find playlist " + setting1)
                    return False
            fle = MADE_CHAN_LOC + os.path.split(setting1)[1]
        else:
            fle = self.makeTypePlaylist(chtype, setting1, setting2)

        if len(fle) == 0:
            self.log(
                "Unable to locate the playlist for channel " + str(channel),
                xbmc.LOGERROR,
            )
            return False

        try:
            xml = FileAccess.open(fle, "r")
        except:
            self.log(
                "makeChannelList Unable to open the smart playlist " + fle,
                xbmc.LOGERROR,
            )
            return False

        try:
            dom = parse(xml)
        except:
            self.log("makeChannelList Problem parsing playlist " + fle, xbmc.LOGERROR)
            xml.close()
            return False

        xml.close()

        if self.getSmartPlaylistType(dom) == "mixed":
            fileList = self.buildMixedFileList(dom, channel)
        else:
            fileList = self.buildFileList(fle, channel)

            # Apply smart distribution for TV Genre channels only
            if chtype == 3:  # TV Genre channel
                use_smart_dist = True
                try:
                    use_smart_dist = (
                        ADDON_SETTINGS.getSetting(
                            "Channel_" + str(channel) + "_smartdist"
                        )
                        != "false"
                    )
                except:
                    use_smart_dist = True

                if use_smart_dist and len(fileList) > 0:
                    limit = min(len(fileList), 16384)
                    fileList = self.applySmartDistribution(fileList, limit, channel)
                    self.log("Applied smart distribution to channel %d" % channel)

        try:
            order = dom.getElementsByTagName("order")

            if order[0].childNodes[0].nodeValue.lower() == "random":
                israndom = True
        except:
            pass

        try:
            if append == True:
                channelplaylist = FileAccess.open(
                    CHANNELS_LOC + "channel_" + str(channel) + ".m3u", "r"
                )
                channelplaylist.seek(0, 2)
                channelplaylist.close()
            else:
                channelplaylist = FileAccess.open(
                    CHANNELS_LOC + "channel_" + str(channel) + ".m3u", "w"
                )
        except:
            self.log(
                "Unable to open the cache file "
                + CHANNELS_LOC
                + "channel_"
                + str(channel)
                + ".m3u",
                xbmc.LOGERROR,
            )
            return False

        if append == False:
            channelplaylist.write(uni("#EXTM3U\n"))

        # Only randomize if not using smart distribution
        if israndom and chtype != 3:
            random.shuffle(fileList)

        if len(fileList) > 16384:
            fileList = fileList[:16384]

        fileList = self.runActions(RULES_ACTION_LIST, channel, fileList)
        self.channels[channel - 1].isRandom = israndom

        if append:
            if len(fileList) + self.channels[channel - 1].Playlist.size() > 16384:
                fileList = fileList[
                    : (16384 - self.channels[channel - 1].Playlist.size())
                ]
        else:
            if len(fileList) > 16384:
                fileList = fileList[:16384]

        # Build the body once and write it in a single call instead of one
        # write per entry (each write is a round-trip to the m3u on NFS).
        body = uni("").join(
            uni("#EXTINF:") + uni(string) + uni("\n") for string in fileList
        )
        if body:
            channelplaylist.write(body)

        channelplaylist.close()
        self.log("makeChannelList return")
        return True

    def makeTypePlaylist(self, chtype, setting1, setting2):
        if chtype == 3:
            if len(self.showGenreList) == 0:
                self.fillTVInfo()
            return self.createGenrePlaylist("episodes", chtype, setting1)
        elif chtype == 4:
            if len(self.movieGenreList) == 0:
                self.fillMovieInfo()
            return self.createGenrePlaylist("movies", chtype, setting1)
        elif chtype == 12:
            if len(self.musicGenreList) == 0:
                self.fillMusicInfo()
            return self.createGenrePlaylist("songs", chtype, setting1)

        self.log("makeTypePlaylists invalid channel type: " + str(chtype))
        return ""

    def createGenrePlaylist(self, pltype, chtype, genre):
        flename = xbmc.makeLegalFilename(GEN_CHAN_LOC + pltype + "_" + genre + ".xsp")

        try:
            fle = FileAccess.open(flename, "w")
        except:
            self.Error(LANGUAGE(30034) + " " + flename, xbmc.LOGERROR)
            return ""

        self.writeXSPHeader(fle, pltype, self.getChannelName(chtype, genre))
        genre = self.cleanString(genre)
        fle.write('    <rule field="genre" operator="is">\n')
        fle.write("        <value>" + genre + "</value>\n")
        fle.write("    </rule>\n")
        self.writeXSPFooter(fle, 0, "random")
        fle.close()
        return flename

    def writeXSPHeader(self, fle, pltype, plname):
        fle.write('<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>\n')
        fle.write('<smartplaylist type="' + pltype + '">\n')
        plname = self.cleanString(plname)
        fle.write("    <name>" + plname + "</name>\n")
        fle.write("    <match>one</match>\n")

    def writeXSPFooter(self, fle, limit, order):
        # Channels 70-99 are the music channels (music-genre TV, music-video
        # bumpers, and audio-track stations). They rotate short clips and are
        # meant to play all day without looping prematurely, so they are exempt
        # from the MediaLimit episode cap and keep their full rotation.
        try:
            curchan = int(self.settingChannel)
        except (TypeError, ValueError, AttributeError):
            curchan = 0
        capExempt = 70 <= curchan <= 99

        if self.mediaLimit > 0 and not capExempt:
            fle.write("    <limit>" + str(self.mediaLimit) + "</limit>\n")

        fle.write('    <order direction="ascending">' + order + "</order>\n")
        fle.write("</smartplaylist>\n")

    def cleanString(self, string):
        newstr = uni(string)
        newstr = newstr.replace("&", "&amp;")
        newstr = newstr.replace(">", "&gt;")
        newstr = newstr.replace("<", "&lt;")
        return uni(newstr)

    # Genre de-duplication for fillTVInfo / fillMovieInfo / fillMusicInfo.
    # They used to compare each genre against every collected one (with a
    # threadPause() per comparison); a dict from each entry's lower-cased name
    # to the index of the FIRST entry with that name answers the same
    # first-match question in O(1).
    def _genreIndex(self, genreList, sortbycount):
        index = {}

        for g in range(len(genreList)):
            itm = genreList[g]

            if sortbycount:
                itm = itm[0]

            key = itm.lower()

            if key not in index:
                index[key] = g

        return index

    def _addGenre(self, genreList, index, genre, curgenre, sortbycount):
        g = index.get(curgenre)

        if g is not None:
            if sortbycount:
                genreList[g][1] += 1

            return

        name = genre.strip('"').strip()

        if sortbycount:
            genreList.append([name, 1])
        else:
            genreList.append(name)

        key = name.lower()

        if key not in index:
            index[key] = len(genreList) - 1

    def fillTVInfo(self, sortbycount=False):
        self.log("fillTVInfo")
        json_query = '{"jsonrpc": "2.0", "method": "VideoLibrary.GetTVShows", "params": {"properties":["studio", "genre"]}, "id": 1}'

        if self.background == False:
            self.updateDialog.update(
                self.updateDialogProgress,
                "Updating channel " + str(self.settingChannel),
                "adding videos",
                "reading TV data",
            )

        json_folder_detail = self.sendJSON(json_query)
        detail = _RE_JSON_ITEM.findall(json_folder_detail)
        seen = self._genreIndex(self.showGenreList, sortbycount)

        for f in detail:
            if self.threadPause() == False:
                del self.showGenreList[:]
                return

            match = _RE_GENRE_LIST.search(f)

            if match:
                genres = match.group(1).split(",")

                for genre in genres:
                    curgenre = genre.lower().strip('"').strip()

                    if len(self.showGenreList) > 0 and self.threadPause() == False:
                        del self.showGenreList[:]
                        return

                    self._addGenre(self.showGenreList, seen, genre, curgenre, sortbycount)

        if sortbycount:
            self.showGenreList.sort(key=lambda x: x[1], reverse=True)
        else:
            self.showGenreList.sort(key=lambda x: x.lower())

        if len(self.showGenreList) == 0:
            self.log(json_folder_detail)

        self.log("found genres " + str(self.showGenreList))

    def fillMovieInfo(self, sortbycount=False):
        self.log("fillMovieInfo")
        json_query = '{"jsonrpc": "2.0", "method": "VideoLibrary.GetMovies", "params": {"properties":["studio", "genre"]}, "id": 1}'

        if self.background == False:
            self.updateDialog.update(
                self.updateDialogProgress,
                "Updating channel " + str(self.settingChannel),
                "adding videos",
                "reading movie data",
            )

        json_folder_detail = self.sendJSON(json_query)
        detail = _RE_JSON_ITEM.findall(json_folder_detail)
        seen = self._genreIndex(self.movieGenreList, sortbycount)

        for f in detail:
            if self.threadPause() == False:
                del self.movieGenreList[:]
                break

            match = _RE_GENRE_LIST.search(f)

            if match:
                genres = match.group(1).split(",")

                for genre in genres:
                    curgenre = genre.lower().strip('"').strip()
                    self._addGenre(self.movieGenreList, seen, genre, curgenre, sortbycount)

        if sortbycount:
            self.movieGenreList.sort(key=lambda x: x[1], reverse=True)
        else:
            self.movieGenreList.sort(key=lambda x: x.lower())

        if len(self.movieGenreList) == 0:
            self.log(json_folder_detail)

        self.log("found genres " + str(self.movieGenreList))

    def fillMusicInfo(self, sortbycount=False):
        self.log("fillMusicInfo")
        self.musicGenreList = []
        json_query = '{"jsonrpc": "2.0", "method": "AudioLibrary.GetAlbums", "params": {"properties":["genre"]}, "id": 1}'

        if self.background == False:
            self.updateDialog.update(
                self.updateDialogProgress,
                "Updating channel " + str(self.settingChannel),
                "adding music",
                "reading music data",
            )

        json_folder_detail = self.sendJSON(json_query)
        self.log("fillMusicInfo response length: " + str(len(json_folder_detail)))

        # Log first 500 chars of response to see what we're getting
        self.log("fillMusicInfo response preview: " + json_folder_detail[:500])

        # Parse the response
        detail = _RE_JSON_ITEM.findall(json_folder_detail)
        seen = self._genreIndex(self.musicGenreList, sortbycount)

        for f in detail:
            if self.threadPause() == False:
                del self.musicGenreList[:]
                return

            match = _RE_GENRE_LIST.search(f)

            if match:
                genres = match.group(1).split(",")

                for genre in genres:
                    curgenre = genre.lower().strip('"').strip()

                    if len(self.musicGenreList) > 0 and self.threadPause() == False:
                        del self.musicGenreList[:]
                        return

                    self._addGenre(self.musicGenreList, seen, genre, curgenre, sortbycount)

        # Sort the genre list
        if sortbycount:
            self.musicGenreList.sort(key=lambda x: x[1], reverse=True)
        else:
            self.musicGenreList.sort(key=lambda x: x.lower())

        # Log the final list
        self.log("fillMusicInfo final list: " + str(self.musicGenreList))

    def makeMixedList(self, list1, list2):
        self.log("makeMixedList")
        newlist = []

        for item in list1:
            curitem = item.lower()

            for a in list2:
                if curitem == a.lower():
                    newlist.append(item)
                    break

        self.log("makeMixedList return " + str(newlist))
        return newlist

    def buildFileList(self, dir_name, channel, media_type_override=None, genre_filter=None):
        self.log("buildFileList")
        fileList = []
        seasoneplist = []
        filecount = 0

        # Determine media type based on channel type (or an explicit override,
        # used when enumerating the bumpers folder, which is always video).
        media_type = "video"
        if media_type_override:
            media_type = media_type_override
        elif self.channels[channel - 1].isValid:
            chtype = int(ADDON_SETTINGS.getSetting("Channel_" + str(channel) + "_type"))
            if chtype == 12:  # Music genre
                media_type = "music"

        json_query = (
            '{"jsonrpc": "2.0", "method": "Files.GetDirectory", "params": {"directory": "%s", "media": "%s", "properties":["season","episode","playcount","duration","runtime","showtitle","album","artist","plot","track","genre"]}, "id": 1}'
            % (self.escapeDirJSON(dir_name), media_type)
        )

        if self.background == False:
            self._flushAddedProgress()
            self.updateDialog.update(
                self.updateDialogProgress,
                "Updating channel " + str(self.settingChannel),
                "adding items",
                "querying database",
            )

        json_folder_detail = self.sendJSON(json_query)
        file_detail = _RE_JSON_ITEM.findall(json_folder_detail)

        for f in file_detail:
            if self.threadPause() == False:
                del fileList[:]
                break

            f = uni(f)
            match = _RE_FILE.search(f)
            istvshow = False

            if match:
                if match.group(1).endswith("/") or match.group(1).endswith("\\"):
                    fileList.extend(self.buildFileList(match.group(1), channel, media_type_override, genre_filter))
                else:
                    f = self.runActions(RULES_ACTION_JSON, channel, f)

                    # A JSON rule (unwatched/watched/plot filter) answers ""
                    # to drop an item. Such an item can never be added -- with
                    # no "label" in it the entry build below always raises --
                    # but it used to reach the duration fallback first and be
                    # probed over the network by VideoParser for nothing.
                    if f == "":
                        continue

                    # Optional genre filter: only keep files tagged with the
                    # requested genre. Used by the bumper pool so only true
                    # bumpers (genre "Bumpers") are pulled from the folder,
                    # even though the folder also holds other-genre clips.
                    if genre_filter:
                        gm = _RE_GENRE_FIELD.search(f)
                        if not gm or genre_filter.lower() not in gm.group(1).lower():
                            continue

                    duration = _RE_DURATION.search(f)

                    try:
                        dur = int(duration.group(1))
                    except:
                        dur = 0

                    if dur == 0:
                        duration = _RE_RUNTIME.search(f)
                        try:
                            dur = int(duration.group(1))
                        except:
                            dur = 0

                    if dur == 0:
                        try:
                            dur = self.videoParser.getVideoLength(
                                uni(match.group(1)).replace("\\\\", "\\")
                            )
                        except:
                            dur = 0

                    try:
                        if dur > 0:
                            filecount += 1
                            seasonval = -1
                            epval = -1

                            if self.background == False:
                                if filecount == 1:
                                    progress = (
                                        self.updateDialogProgress,
                                        "Updating channel " + str(self.settingChannel),
                                        "adding items",
                                        "added " + str(filecount) + " entry",
                                    )
                                else:
                                    progress = (
                                        self.updateDialogProgress,
                                        "Updating channel " + str(self.settingChannel),
                                        "adding items",
                                        "added " + str(filecount) + " entries",
                                    )

                                if filecount == 1 or filecount % _DIALOG_EVERY == 0:
                                    self._pendingAdded = None
                                    self.updateDialog.update(*progress)
                                else:
                                    self._pendingAdded = progress

                            title = _RE_LABEL.search(f)
                            tmpstr = str(dur) + ","

                            # Check if this is music content
                            album = _RE_ALBUM.search(f)
                            artist = _RE_ARTIST.search(f)

                            if artist and album and artist.group(1) and album.group(1):
                                # This is a music file
                                track = _RE_TRACK.search(f)
                                tracknum = ""
                                try:
                                    tracknum = str(int(track.group(1))) + ". "
                                except:
                                    pass

                                tmpstr += (
                                    artist.group(1)
                                    + "//"
                                    + tracknum
                                    + title.group(1)
                                    + "//"
                                    + album.group(1)
                                )
                            else:
                                # Video content handling (unchanged)
                                showtitle = _RE_SHOWTITLE.search(f)
                                plot = _RE_PLOT.search(f)

                                if plot == None:
                                    theplot = ""
                                else:
                                    theplot = plot.group(1)

                                # This is a TV show
                                if showtitle != None and len(showtitle.group(1)) > 0:
                                    season = _RE_SEASON.search(f)
                                    episode = _RE_EPISODE.search(f)
                                    swtitle = title.group(1)

                                    try:
                                        seasonval = int(season.group(1))
                                        epval = int(episode.group(1))

                                        if self.showSeasonEpisode:
                                            swtitle = (
                                                swtitle
                                                + " (S"
                                                + ("0" if seasonval < 10 else "")
                                                + str(seasonval)
                                                + "E"
                                                + ("0" if epval < 10 else "")
                                                + str(epval)
                                                + ")"
                                            )
                                    except:
                                        seasonval = -1
                                        epval = -1

                                    tmpstr += (
                                        showtitle.group(1)
                                        + "//"
                                        + swtitle
                                        + "//"
                                        + theplot
                                    )
                                    istvshow = True
                                else:
                                    tmpstr += title.group(1) + "//" + "//" + theplot

                            tmpstr = tmpstr[:2036]
                            tmpstr = (
                                tmpstr.replace("\\n", " ")
                                .replace("\\r", " ")
                                .replace('\\"', '"')
                            )
                            tmpstr = (
                                tmpstr + "\n" + match.group(1).replace("\\\\", "\\")
                            )

                            if self.channels[channel - 1].mode & MODE_ORDERAIRDATE > 0:
                                seasoneplist.append([seasonval, epval, tmpstr])
                            else:
                                fileList.append(tmpstr)
                    except:
                        pass
            else:
                continue

        # Leave the progress line where the per-entry updates left it.
        self._flushAddedProgress()

        if self.channels[channel - 1].mode & MODE_ORDERAIRDATE > 0:
            seasoneplist.sort(key=lambda seep: seep[1])
            seasoneplist.sort(key=lambda seep: seep[0])

            for seepitem in seasoneplist:
                fileList.append(seepitem[2])

        if filecount == 0:
            self.log(json_folder_detail)

        self.log("buildFileList return")
        return fileList

    def getBumperPool(self, channel):
        """Return a shuffled pool of EVERY bumper in the Bumpers Directory.

        Built once and cached for the life of this ChannelList. This lets the
        interleave rule draw bumpers from the whole library instead of a
        MediaLimit-capped source channel, so lowering the episode cap no longer
        starves bumper variety. Returns an empty list when no Bumpers Directory
        is configured (the rule then falls back to its old source-channel path).
        """
        if self._bumperPool is not None:
            return self._bumperPool

        self._bumperPool = []
        try:
            bumpers_path = ADDON_SETTINGS.getSetting("NFOBumpersPath")
        except Exception:
            bumpers_path = ""

        if not bumpers_path:
            self.log("Bumper pool: no Bumpers Directory configured, using source channel",
                     xbmc.LOGINFO)
            return self._bumperPool

        try:
            # Only true bumpers (genre "Bumpers"). The folder also holds clips
            # tagged with other genres (documentary/news/music); those belong to
            # their own channels and must not be interleaved everywhere.
            pool = self.buildFileList(
                bumpers_path, channel, media_type_override="video", genre_filter="Bumpers"
            )
        except Exception as e:
            # Keep this one visible -- an empty pool here silently degrades to
            # the old repeating behavior, which is exactly what bit us before.
            self.log("Bumper pool: failed to read bumpers folder: %s" % str(e), xbmc.LOGERROR)
            pool = []

        random.shuffle(pool)
        self._bumperPool = pool
        self.log(
            "Bumper pool: loaded %d bumpers from %s" % (len(pool), bumpers_path),
            xbmc.LOGINFO,
        )
        return self._bumperPool

    def nextBumper(self, channel):
        """Return the next bumper (episode-string) without replacement.

        Uses globalBumperPosition as a cursor shared across all channels, so no
        bumper repeats within a channel -- or across channels -- until the whole
        library has played. The pool is reshuffled each time the cursor wraps,
        so successive cycles are in a different order. Returns None when no
        bumper library is available.
        """
        pool = self.getBumperPool(channel)
        if not pool:
            return None

        pos = self.globalBumperPosition
        if pos < 0 or pos >= len(pool):
            random.shuffle(pool)
            pos = 0

        item = pool[pos]
        self.globalBumperPosition = pos + 1
        return item

    def saveBumperPosition(self):
        """Persist the shared bumper cursor so the cycle continues across
        rebuilds instead of restarting from the top each rerack."""
        try:
            ADDON_SETTINGS.setSetting("GlobalBumperPosition", str(self.globalBumperPosition))
        except Exception:
            pass

    def currentChannelFilePaths(self, channel):
        """Return the set of file paths already in the channel's current .m3u.

        Used by the bumper interleave as a belt-and-suspenders guard: a bumper
        already present in the channel is never placed again. On an append /
        extend the earlier build is on disk, so this is read just before the
        new entries are written, catching the cross-build bumper repeats the
        shared cursor can still produce when the pool is reshuffled between
        passes. Empty if the playlist does not exist yet or cannot be read.
        """
        paths = set()
        m3u = CHANNELS_LOC + "channel_" + str(channel) + ".m3u"
        try:
            if not FileAccess.exists(m3u):
                return paths
            fh = FileAccess.open(m3u, "r")
            try:
                lines = fh.readlines()
            finally:
                fh.close()
        except Exception:
            return paths

        i = 0
        n = len(lines)
        while i < n:
            if lines[i].startswith("#EXTINF:"):
                if i + 1 < n:
                    fp = lines[i + 1].strip()
                    if fp:
                        paths.add(fp)
                i += 2
            else:
                i += 1
        return paths

    def buildMixedFileList(self, dom1, channel):
        fileList = []
        self.log("buildMixedFileList")

        try:
            rules = dom1.getElementsByTagName("rule")
            order = dom1.getElementsByTagName("order")
        except:
            self.log("buildMixedFileList Problem parsing playlist", xbmc.LOGERROR)
            return fileList

        for rule in rules:
            rulename = rule.childNodes[0].nodeValue

            if FileAccess.exists(
                xbmc.translatePath("special://profile/playlists/video/") + rulename
            ):
                FileAccess.copy(
                    xbmc.translatePath("special://profile/playlists/video/") + rulename,
                    MADE_CHAN_LOC + rulename,
                )
                fileList.extend(self.buildFileList(MADE_CHAN_LOC + rulename, channel))
            else:
                fileList.extend(self.buildFileList(GEN_CHAN_LOC + rulename, channel))

        self.log("buildMixedFileList returning")
        return fileList

    # Run rules for a channel
    def runActions(self, action, channel, parameter):
        # No per-call log here: runActions runs once per file for the JSON pass,
        # so logging each call floods the log during a build.
        if channel < 1:
            return parameter

        self.runningActionChannel = channel
        index = 0

        for rule in self.channels[channel - 1].ruleList:
            if rule.actions & action > 0:
                self.runningActionId = index

                if self.background == False:
                    self._flushAddedProgress()
                    self.updateDialog.update(
                        self.updateDialogProgress,
                        "Updating channel " + str(self.settingChannel),
                        "processing rule " + str(index + 1),
                        "",
                    )

                parameter = rule.runAction(action, self, parameter)

            index += 1

        self.runningActionChannel = 0
        self.runningActionId = 0
        return parameter

    def _flushAddedProgress(self):
        """Show a held-back "added N entries" update, if there is one.

        buildFileList holds back most of its per-entry "added" updates. A
        held-back one is only ever replaced by the next "added" update; before
        any other progress update (a rule, a sub-directory query) and when a
        buildFileList call ends it is shown first. So the dialog shows the
        same sequence as before minus "added" lines that were immediately
        overwritten by the next one -- and always ends on the same text.
        """
        pending = getattr(self, "_pendingAdded", None)

        if pending is not None:
            self._pendingAdded = None
            self.updateDialog.update(*pending)

    def threadPause(self):
        if threading.activeCount() > 1:
            while self.threadPaused == True and self.myOverlay.isExiting == False:
                time.sleep(self.sleepTime)

            # This will fail when using config.py
            try:
                if self.myOverlay.isExiting == True:
                    self.log("IsExiting")
                    return False
            except:
                pass

        return True

    def escapeDirJSON(self, dir_name):
        mydir = uni(dir_name)

        if mydir.find(":"):
            mydir = mydir.replace("\\", "\\\\")

        return mydir

    def getSmartPlaylistType(self, dom):
        self.log("getSmartPlaylistType")

        try:
            pltype = dom.getElementsByTagName("smartplaylist")
            return pltype[0].attributes["type"].value
        except:
            self.log("Unable to get the playlist type.", xbmc.LOGERROR)
            return ""

    def Error(self, msg, severity=xbmc.LOGWARNING):
        self.log(msg, severity)
        # Text as an argument, not in a comma-split builtin string (a comma
        # in msg broke it)
        xbmcgui.Dialog().notification(
            "Paragon TV", msg, xbmcgui.NOTIFICATION_INFO, 3000
        )
        return
