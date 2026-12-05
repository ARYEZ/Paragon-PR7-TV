"""The channel line-up at start-up: load each channel, or rebuild it, and place it in time.

Ported from Paragon TV's ChannelList (readConfig, findMaxChannels, setupList,
setupChannel, clearPlaylistHistory, getChannelName). For each channel in turn:

- a channel whose settings say it changed (Channel_N_changed, set for every
  channel by Force Channel Reset) is rebuilt;
- otherwise its saved channel_N.m3u is loaded with the time it has played
  (Channel_N_time), and rebuilt anyway when ChannelResetSetting says it's
  due: Automatic (once it's played through), Daily / Weekly / Monthly (since
  LastResetTime), Never, or Every Time;
- rebuilding happens here when ThreadMode isn't "On" (Paragon TV's other
  mode left it to a background thread, not ported yet);
- a channel that has played over two days has the part more than 12 hours
  behind it cut off its playlist;
- then the start mode (Resume, Real Time, Random) places it in time.

Times and random draws come from outside (clock, rng), so a start-up can be
replayed exactly.
"""

import logging
import os
import random as _random
import time as _time

from .builder import ChannelBuilder, NotBuiltYet
from .channel import (MODE_ALWAYSPAUSE, MODE_RANDOM, MODE_REALTIME, MODE_RESUME, MODE_STARTMODES,
                      START_MODE_FLAGS, Channel)
from .config import NO_TYPE, TYPE_MOVIE_GENRE, TYPE_MUSIC_GENRE, TYPE_PLAYLIST, TYPE_TV_GENRE
from .playlist import Playlist
from .rules import DontAddChannel, UnportedRule, rules_for
import xml.etree.ElementTree as ET

log = logging.getLogger("pr7tv.lineup")

DAY = 60 * 60 * 24


def smart_playlist_name(path):
    """A smart playlist's <name>, or "" when it can't be read (Paragon TV's getSmartPlaylistName)."""
    try:
        node = ET.parse(path).getroot().find(".//name")
    except (OSError, ET.ParseError):
        return ""
    return node.text if node is not None and node.text else ""


def channel_name(kind_type, setting1, resolve=lambda path: path):
    if not setting1:
        return ""
    if kind_type == TYPE_PLAYLIST:
        return smart_playlist_name(resolve(setting1))
    if kind_type == TYPE_TV_GENRE:
        return setting1 + " TV"
    if kind_type == TYPE_MOVIE_GENRE:
        return setting1 + " Movies"
    if kind_type == TYPE_MUSIC_GENRE:
        return "Music Genre - " + setting1
    return ""


def _int(text, default):
    try:
        return int(text)
    except (TypeError, ValueError):
        return default


class Lineup:
    def __init__(self, config, builder, clock=_time.time, rng=_random):
        self.config = config
        self.builder = builder
        self.clock = clock
        self.rng = rng
        self.channels = []

    # -- Paragon TV's readConfig / findMaxChannels ---------------------------------

    def read_config(self):
        config = self.config
        self.reset_setting = _int(config.get("ChannelResetSetting"), 0)
        self.force_reset = config.get("ForceChannelReset") == "true"
        self.satellite = config.get("SatelliteMode") == "true"
        self.start_mode = _int(config.get("StartMode"), 1)
        self.thread_mode = _int(config.get("ThreadMode"), 1)
        self.max_channels = self.builder.channel_count()
        if self.force_reset:
            for number in range(1, 1000):
                if self.config.channel_type(number) != NO_TYPE:
                    config.settings2["Channel_%d_changed" % number] = "True"
            config.save_settings2()
            config.set_addon("ForceChannelReset", "False")
            self.force_reset = False
        self.last_reset = _int(config.get("LastResetTime"), 0)
        self.last_exit = _int(config.get("LastExitTime"), int(self.clock()))

    # -- Paragon TV's setupList ---------------------------------------------------------

    def setup(self, time_started, is_master=True):
        """Set every channel up, as Paragon TV did on start-up. The channels, numbered from 1."""
        self.read_config()
        self.time_started = time_started
        self.is_master = is_master
        make_new = self.thread_mode > 0 and is_master and not self.satellite
        self.channels = []
        found = False
        for number in range(1, self.max_channels + 1):
            self.channels.append(Channel(number))
            self.setup_channel(number, False, make_new)
            found = found or self.channels[number - 1].isValid
        if make_new:
            self.config.set_addon("ForceChannelReset", "false")
        if not found and not make_new and not self.satellite:
            for number in range(1, self.max_channels + 1):
                self.setup_channel(number, False, True)
                if self.channels[number - 1].isValid:
                    break
        return self.channels

    def channel(self, number):
        while len(self.channels) < number:
            self.channels.append(Channel(len(self.channels) + 1))
        return self.channels[number - 1]

    # -- Paragon TV's setupChannel --------------------------------------------------------

    def setup_channel(self, number, background=False, make_new=False):
        config = self.config
        if self.satellite:
            make_new = False
        create = make_new
        kind_type = config.channel_type(number)
        setting1 = config.channel_settings(number)[0]
        channel = self.channel(number)
        if kind_type == NO_TYPE:
            channel.isValid = False
            return False

        channel.isSetup = True
        try:
            channel.rules = rules_for(config, number, kind_type)
        except UnportedRule as error:
            log.error("%s; channel left out", error)
            channel.isValid = False
            return False

        needs_reset = False
        if not self.satellite:
            needs_reset = config.get("Channel_%d_changed" % number) == "True"
        if needs_reset:
            channel.isSetup = False

        returned = False
        m3u = self.builder.m3u_path(number)
        if os.path.exists(m3u) and not needs_reset:
            played = _int(config.get("Channel_%d_time" % number), None)
            if played is not None:
                channel.totalTimePlayed = played
                create = True
                try:
                    loaded = channel.playlist.load(m3u)
                except ValueError:  # a broken duration: Paragon TV gave up on loading, as here
                    loaded = False
                if loaded:
                    channel.isValid = True
                    channel.fileName = m3u
                    returned = True
                    if self.reset_setting == 0 and channel.totalTimePlayed < channel.totalDuration():
                        create = False
                    if 0 < self.reset_setting < 4:
                        since = self.clock() - self.last_reset
                        if self.reset_setting == 1 and since < DAY:
                            create = False
                        if self.reset_setting == 2 and since < DAY * 7:
                            create = False
                        if self.reset_setting == 3 and since < DAY * 30:
                            create = False
                        if since < 0:
                            create = False
                    if self.reset_setting == 4:
                        create = False

        if self.satellite:
            create = False

        if create or needs_reset:
            channel.isValid = False
            if make_new:
                try:
                    os.remove(m3u)
                except OSError:
                    pass
                if create:
                    config.set("LastResetTime", str(int(self.clock())))

        if channel.mode & MODE_STARTMODES == 0 and 0 <= self.start_mode < len(START_MODE_FLAGS):
            channel.mode |= START_MODE_FLAGS[self.start_mode]

        if (create or needs_reset) and make_new:
            try:
                self.builder.build(number, channel.mode)
                built = True
            except NotBuiltYet as error:
                log.error("channel %d: %s", number, error)
                built = False
            except Exception as error:  # a playlist that can't be read, ...: as Paragon TV, not valid
                log.error("channel %d couldn't be built: %s", number, error)
                built = False
            try:
                loaded = built and channel.playlist.load(m3u)
            except ValueError:
                loaded = False
            if loaded:
                returned = True
                channel.fileName = m3u
                channel.isValid = True
                channel.totalTimePlayed = 0
                config.set("Channel_%d_time" % number, "0")
                if needs_reset:
                    config.set("Channel_%d_changed" % number, "False")
                    channel.isSetup = True

        if not background and self.is_master:
            self.clear_history(number)

        if channel.mode & MODE_ALWAYSPAUSE:
            channel.isPaused = True
        if channel.mode & MODE_RANDOM:
            channel.showTimeOffset = self.rng.randint(0, channel.totalDuration())
        if channel.mode & MODE_REALTIME:
            channel.totalTimePlayed += int(self.time_started) - self.last_exit
        if channel.mode & MODE_RESUME:
            channel.showTimeOffset = channel.totalTimePlayed
            channel.totalTimePlayed = 0
        while channel.totalDuration() > 0 and channel.showTimeOffset > channel.currentDuration():
            channel.showTimeOffset -= channel.currentDuration()
            channel.addShowPosition(1)

        channel.name = channel_name(kind_type, setting1, self.builder.resolve)
        if any(isinstance(rule, DontAddChannel) for rule in channel.rules):
            channel.isValid = False
        return returned

    # -- Paragon TV's clearPlaylistHistory ---------------------------------------------------

    def clear_history(self, number):
        """Cut what's more than 12 hours behind a channel that has played over two days."""
        channel = self.channels[number - 1]
        if not channel.isValid or channel.totalTimePlayed <= DAY * 2:
            return
        parts = ["#EXTM3U\n"]
        total = removed = 0
        for item in channel.playlist.items():
            total += item.duration
            if total > channel.totalTimePlayed - 60 * 60 * 12:
                info = ("%d,%s//%s//%s" % (item.duration, item.title, item.shown_episode_title,
                                           item.description))[:2036]
                info = info.replace("\\n", " ").replace("\\r", " ").replace('\\"', '"')
                parts.append("#EXTINF:" + info + "\n" + item.filename + "\n")
            else:
                removed = total
        path = self.builder.m3u_path(number)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("".join(parts))
        if removed > 0:
            if not channel.playlist.load(path):
                channel.isValid = False
            else:
                channel.totalTimePlayed -= removed
                self.config.set("Channel_%d_time" % number, str(channel.totalTimePlayed))


__all__ = ["Lineup", "channel_name", "ChannelBuilder"]
