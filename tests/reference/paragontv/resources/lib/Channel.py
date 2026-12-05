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

from Globals import *
from Playlist import _INT_TYPES, Playlist
from Rules import *


class Channel:
    def __init__(self):
        self.Playlist = Playlist()
        self.name = ""
        self.playlistPosition = 0
        self.showTimeOffset = 0
        self.lastAccessTime = 0
        self.totalTimePlayed = 0
        self.fileName = ""
        self.isPaused = False
        self.isValid = False
        self.isRandom = False
        self.mode = 0
        self.ruleList = []
        self.channelNumber = 0
        self.isSetup = False

    def log(self, msg, level=xbmc.LOGDEBUG):
        log("Channel: " + msg, level)

    def setPlaylist(self, filename):
        return self.Playlist.load(filename)

    def loadRules(self, channel):
        del self.ruleList[:]
        listrules = RulesList()
        self.channelNumber = channel

        try:
            rulecount = int(
                ADDON_SETTINGS.getSetting("Channel_" + str(channel) + "_rulecount")
            )

            for i in range(rulecount):
                ruleid = int(
                    ADDON_SETTINGS.getSetting(
                        "Channel_" + str(channel) + "_rule_" + str(i + 1) + "_id"
                    )
                )

                for rule in listrules.ruleList:
                    if rule.getId() == ruleid:
                        self.ruleList.append(rule.copy())

                        for x in range(rule.getOptionCount()):
                            self.ruleList[-1].optionValues[x] = (
                                ADDON_SETTINGS.getSetting(
                                    "Channel_"
                                    + str(channel)
                                    + "_rule_"
                                    + str(i + 1)
                                    + "_opt_"
                                    + str(x + 1)
                                )
                            )

                        self.log("Added rule - " + self.ruleList[-1].getTitle())
                        break
        except:
            self.ruleList = []

    def setPaused(self, paused):
        self.isPaused = paused

    def setShowTime(self, thetime):
        self.showTimeOffset = thetime // 1

    def setShowPosition(self, show):
        show = int(show)
        self.playlistPosition = self.fixPlaylistIndex(show)

    def setAccessTime(self, thetime):
        self.lastAccessTime = thetime // 1

    def getCurrentDuration(self):
        return self.getItemDuration(self.playlistPosition)

    # The getItem*() accessors below are what the overlay and EPG call in
    # their loops. For an integer index (the only kind that can index the
    # list) they take a single lock hold via Playlist.getWrappedItem();
    # anything else keeps the original wrap-then-fetch path unchanged.
    def getItemDuration(self, index):
        if type(index) in _INT_TYPES:
            item = self.Playlist.getWrappedItem(index)
            return item.duration if item is not None else 0

        return self.Playlist.getduration(self.fixPlaylistIndex(index))

    def getTotalDuration(self):
        return self.Playlist.totalDuration

    def getCurrentDescription(self):
        return self.getItemDescription(self.playlistPosition)

    def getItemDescription(self, index):
        if type(index) in _INT_TYPES:
            item = self.Playlist.getWrappedItem(index)
            return item.description if item is not None else ""

        return self.Playlist.getdescription(self.fixPlaylistIndex(index))

    def getCurrentEpisodeTitle(self):
        return self.getItemEpisodeTitle(self.playlistPosition)

    def getItemEpisodeTitle(self, index):
        if type(index) in _INT_TYPES:
            item = self.Playlist.getWrappedItem(index)

            if item is None:
                return ""

            epit = item.episodetitle
            if ". " in epit:
                param, epit = epit.split(". ", 1)
            return epit

        return self.Playlist.getepisodetitle(self.fixPlaylistIndex(index))

    def getCurrentTitle(self):
        return self.getItemTitle(self.playlistPosition)

    def getItemTitle(self, index):
        if type(index) in _INT_TYPES:
            item = self.Playlist.getWrappedItem(index)
            return item.title if item is not None else ""

        return self.Playlist.getTitle(self.fixPlaylistIndex(index))

    def getCurrentFilename(self):
        return self.getItemFilename(self.playlistPosition)

    def getItemFilename(self, index):
        if type(index) in _INT_TYPES:
            item = self.Playlist.getWrappedItem(index)
            return item.filename if item is not None else ""

        return self.Playlist.getfilename(self.fixPlaylistIndex(index))

    def fixPlaylistIndex(self, index):
        # One size() snapshot instead of a locked size() call per comparison
        # and per step. For an int/long the subtract/add loops land on
        # exactly index % size (same value, same type); anything else (a
        # float) still walks the loops, against the same snapshot.
        size = self.Playlist.size()

        if size == 0:
            return index

        if type(index) in _INT_TYPES:
            return index % size

        while index >= size:
            index -= size

        while index < 0:
            index += size

        return index

    def addShowPosition(self, addition):
        self.setShowPosition(self.playlistPosition + addition)
