"""A channel: its playlist and where in it the channel is now.

Ported from Paragon TV's Channel.py and the start-up half of
ChannelList.setupChannel (the start modes and the walk to the saved offset).
"""

import random as _random

from .playlist import Playlist

MODE_RESUME = 1
MODE_ALWAYSPAUSE = 2
MODE_ORDERAIRDATE = 4
MODE_RANDOM = 8
MODE_REALTIME = 16
MODE_STARTMODES = MODE_RANDOM | MODE_REALTIME | MODE_RESUME

# Paragon TV's StartMode setting: Resume, Real Time, Random.
START_MODE_FLAGS = (MODE_RESUME, MODE_REALTIME, MODE_RANDOM)


class Channel:
    def __init__(self, number=0, playlist=None):
        self.number = number
        self.playlist = playlist or Playlist()
        self.name = ""
        self.playlistPosition = 0
        self.showTimeOffset = 0
        self.totalTimePlayed = 0
        self.isPaused = False
        self.isValid = False
        self.isRandom = False
        self.isSetup = False
        self.mode = 0
        self.lastAccessTime = 0
        self.fileName = ""
        self.rules = []

    def totalDuration(self):
        return self.playlist.totalDuration

    def currentItem(self):
        return self.playlist.item(self.playlistPosition)

    def currentDuration(self):
        item = self.currentItem()
        return item.duration if item is not None else 0

    def setShowTime(self, seconds):
        self.showTimeOffset = seconds // 1

    def setAccessTime(self, when):
        self.lastAccessTime = when // 1

    def setPaused(self, paused):
        self.isPaused = paused

    def itemDuration(self, index):
        item = self.playlist.item(index)
        return item.duration if item is not None else 0

    def setShowPosition(self, show):
        size = self.playlist.size()
        self.playlistPosition = int(show) % size if size else int(show)

    def addShowPosition(self, addition):
        self.setShowPosition(self.playlistPosition + addition)

    def start(self, start_mode, time_started=0, last_exit_time=0, rng=_random):
        """Place the channel where it should start, as Paragon TV does on load.

        start_mode is the StartMode setting (0 Resume, 1 Real Time, 2 Random),
        used when the channel's rules gave it no start mode of its own.
        Resume starts at the time played so far; Real Time adds the time the
        box was off; Random starts anywhere.
        """
        if self.mode & MODE_STARTMODES == 0 and 0 <= start_mode < len(START_MODE_FLAGS):
            self.mode |= START_MODE_FLAGS[start_mode]

        if self.mode & MODE_ALWAYSPAUSE:
            self.isPaused = True

        if self.mode & MODE_RANDOM:
            self.showTimeOffset = rng.randint(0, self.totalDuration())

        if self.mode & MODE_REALTIME:
            self.totalTimePlayed += int(time_started) - last_exit_time

        if self.mode & MODE_RESUME:
            self.showTimeOffset = self.totalTimePlayed
            self.totalTimePlayed = 0

        # Only walk when there is length to walk through: an empty playlist,
        # or one whose items all last 0 s, would never get past the offset.
        while self.totalDuration() > 0 and self.showTimeOffset > self.currentDuration():
            self.showTimeOffset -= self.currentDuration()
            self.addShowPosition(1)
