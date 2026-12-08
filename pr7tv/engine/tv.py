"""The television: which channel is on, where it is, and what the remote does.

Ported from Paragon TV's Overlay (setChannel, channelUp / channelDown,
fixChannel, the number keys and speed dial, the player timer and what it does
when nothing plays, resetChannelTimes, and the times saved on exit). No
screen here: the player is whatever plays video (Qt Multimedia or mpv, see
tools/video_test.py), behind the small Player interface below, and the
screens ask this what to show.

How a channel stays "live": each channel remembers the item it was on, how
far in, and when it was last seen. Tuning to it moves it on by the time since
then (item by item), so it's where it would have been had it been on all
along. Paragon TV played a channel's whole playlist on repeat; here the next
item is started when one ends, which is the same.
"""

import logging
import time as _time

from .channel import MODE_ALWAYSPAUSE, MODE_RESUME

log = logging.getLogger("pr7tv.tv")

MAX_SKIPPED_ITEMS = 3
SKIP_ITEM, RETUNE, COUNT_TOWARD_WATCHDOG = "skip", "retune", "count"
WATCHDOG_TICKS = 3
ACTION_LOCKOUT = 2.0      # keys right after a channel change are ignored
LABEL_SECONDS = 5.0       # a typed number is dropped when the label goes


def what_to_do_with_nothing_playing(died, ran_out, skipped, exiting, stopped, limit=MAX_SKIPPED_ITEMS):
    """Paragon TV's decision, unchanged: skip a dead item, re-tune a channel that ran out, else count."""
    if exiting or stopped:
        return COUNT_TOWARD_WATCHDOG
    if died:
        return SKIP_ITEM if skipped < limit else COUNT_TOWARD_WATCHDOG
    if ran_out:
        return RETUNE
    return COUNT_TOWARD_WATCHDOG


class Player:
    """What the television needs from a video engine. Calls on_ended / on_failed when they happen."""

    on_ended = None    # the item played to its end
    on_failed = None   # the item couldn't be played, or stopped by itself

    def play(self, path, start=0.0):
        raise NotImplementedError

    def stop(self):
        raise NotImplementedError

    def pause(self):
        raise NotImplementedError

    def is_playing(self):
        raise NotImplementedError

    def is_paused(self):
        raise NotImplementedError

    def position(self):
        """Seconds into the item, or None."""
        raise NotImplementedError


class Television:
    def __init__(self, channels, player, config, clock=_time.time):
        """channels: the line-up (Channel objects, channel N at index N-1)."""
        self.channels = channels
        self.player = player
        self.config = config
        self.clock = clock
        self.max_channels = len(channels)
        self.current = 0
        self.previous = 0
        self.playing_index = 0       # the item of the current channel that's playing
        self.tunes = 0               # how many times set_channel has tuned (channel 99 starts over on each)
        self.input_channel = -1
        self.input_at = 0.0
        self.last_action = 0.0
        self.time_started = 0
        self.last_play_time = 0
        self.last_playlist_position = 0
        self.not_playing = 0
        self.skipped = 0
        self.died = False
        self.ran_out = False
        self.exiting = False
        self.stopped = False
        self.speed_dial = self._speed_dial()
        # Special Programming (Overlay.preemptChannelWithShow): an episode played in place of the channel
        self.preempting = False
        self.on_demand = None             # the file playing in place of the channel
        self.preempted_channel = 0
        self.preempt_start = 0.0
        self.preempted_position = None    # where the channel was (kept from the last time if nothing played)
        self.preempted_index = None
        self.on_demand_ended = None       # called when Special Programming's episode plays out
        player.on_ended = self._item_ended
        player.on_failed = self._item_failed

    # -- start-up ----------------------------------------------------------------------

    def start(self, time_started, force_reset):
        """Paragon TV's onInit after the line-up: every channel's clock, then the channel it was on.

        force_reset is ForceChannelReset as it was before the line-up took it
        (Paragon TV then opened on the first channel that shows).
        """
        self.time_started = time_started
        for channel in self.channels:
            channel.setAccessTime(time_started - channel.totalTimePlayed)
        try:
            if force_reset:
                raise ValueError
            self.current = self.fix_channel(int(self.config.get("CurrentChannel")))
        except ValueError:
            self.current = self.fix_channel(1)
        number = self.current
        self.current = 0
        self.set_channel(number)

    def _speed_dial(self):
        dial = {}
        for key in range(1, 5):
            try:
                number = int(self.config.get("SpeedDialChannel%d" % key))
            except ValueError:
                continue
            if number > 0:
                dial[key] = number
        return dial

    # -- tuning ---------------------------------------------------------------------------

    def valid(self, number):
        return 1 <= number <= self.max_channels and self.channels[number - 1].isValid

    def set_channel(self, number):
        """Tune to a channel, where it should be now. False if it can't be shown."""
        if self.stopped or not self.valid(number):
            log.error("set_channel: channel %s can't be shown", number)
            return False
        if self.current != number:
            self.previous = self.current

        if self.current and number != self.current and self.player.is_playing():
            outgoing = self.channels[self.current - 1]
            outgoing.setPaused(self.player.is_paused())
            if outgoing.mode & MODE_ALWAYSPAUSE:
                outgoing.setPaused(True)
            position = self.player.position()
            if position is not None:
                outgoing.setShowTime(position)
                outgoing.setShowPosition(self.playing_index)
                outgoing.setAccessTime(self.clock())

        self.current = number
        channel = self.channels[number - 1]
        now = self.clock()
        behind = now - channel.lastAccessTime
        if not channel.isPaused:
            while channel.currentDuration() > 0 and channel.showTimeOffset + behind > channel.currentDuration():
                behind -= channel.currentDuration() - channel.showTimeOffset
                channel.addShowPosition(1)
                channel.setShowTime(0)

        self.playing_index = channel.playlistPosition
        self.on_demand = None             # a channel plays now (Special Programming stays "on" till X: Paragon TV)
        item = channel.currentItem()
        if item is None:
            return False
        if channel.isPaused:
            channel.setPaused(False)
            self.player.play(item.filename, channel.showTimeOffset)
            if not channel.mode & MODE_ALWAYSPAUSE:
                self.player.pause()
        else:
            self.player.play(item.filename, channel.showTimeOffset + behind + int(self.clock() - now))
        channel.setAccessTime(now)
        self.last_action = self.clock()
        self.tunes += 1
        return True

    def fix_channel(self, number, increasing=True):
        """The nearest channel that shows, going the given way (Paragon TV's fixChannel)."""
        if self.max_channels == 0:
            return number
        while number < 1 or number > self.max_channels:
            if number < 1:
                number = self.max_channels + number
            if number > self.max_channels:
                number -= self.max_channels
        if not self.channels[number - 1].isValid:
            step = 1 if increasing else -1
            for _ in range(self.max_channels):
                number += step
                if number < 1:
                    number = self.max_channels
                elif number > self.max_channels:
                    number = 1
                if self.channels[number - 1].isValid:
                    return number
            return self.current
        return number

    def tune(self, number):
        """Straight to a channel, as the scheduler does (no keys typed, so no speed dial in the way)."""
        return self.set_channel(self.fix_channel(number))

    # -- the remote -----------------------------------------------------------------------

    def _locked(self):
        return self.clock() - self.last_action < ACTION_LOCKOUT

    def channel_up(self):
        if self._locked() or self.max_channels == 1:
            return False
        return self.set_channel(self.fix_channel(self.current + 1))

    def channel_down(self):
        if self._locked() or self.max_channels == 1:
            return False
        return self.set_channel(self.fix_channel(self.current - 1, False))

    def press_digit(self, digit):
        """A number key. A speed dial key (1-4) with nothing typed yet jumps at once: then the channel it
        jumped to is returned (Paragon TV said so in a notification), else None."""
        if self._locked():
            return None
        self._expire_input()
        if self.input_channel < 0 and digit in self.speed_dial:
            target = self.speed_dial[digit]
            if target <= self.max_channels and self.channels[target - 1].isValid:
                self.set_channel(target)
                return target
        if self.input_channel < 0:
            self.input_channel = digit
        elif self.input_channel < 100:
            self.input_channel = self.input_channel * 10 + digit
        self.input_at = self.clock()
        return None

    def press_select(self):
        """Select: tune to the typed number. False when nothing was typed (Paragon TV showed the info)."""
        if self._locked():
            return False
        self._expire_input()
        if self.input_channel > 0:
            number, self.input_channel = self.input_channel, -1
            if number != self.current and number <= self.max_channels:
                self.set_channel(number)
            return True
        return False

    def _expire_input(self):
        if self.input_channel >= 0 and self.clock() - self.input_at >= LABEL_SECONDS:
            self.input_channel = -1

    # -- playing ----------------------------------------------------------------------------

    # -- Special Programming -------------------------------------------------------------------

    def preempt(self, path):
        """Overlay.preemptChannelWithShow: note where the channel is, then play the chosen episode."""
        self.preempted_channel = self.current
        self.preempt_start = self.clock()
        if self.player.is_playing():
            position = self.player.position()
            self.preempted_position = position if position is not None else 0
            self.preempted_index = self.playing_index
        self.preempting = True
        self.on_demand = path
        self.player.play(path, 0)

    def return_to_live(self):
        """Overlay.returnToLivePosition (OnDemandReturnMode 1, the owner's): back to the channel where it is
        now, as if it had played on: from where it was left, on by the time away. The channel's anchor is
        set to that spot at this moment, so set_channel's catch-up adds nothing."""
        self.preempting = False
        self.on_demand = None
        channel = self.channels[self.preempted_channel - 1]
        now = self.clock()
        position = channel.playlistPosition if self.preempted_index is None else int(self.preempted_index)
        remaining = (self.preempted_position or 0) + (now - self.preempt_start)
        size = channel.playlist.size()
        duration = channel.itemDuration(position)
        guard = 0
        while duration > 0 and remaining >= duration and guard < 100000:
            remaining -= duration
            position = (position + 1) % size if size else position + 1
            duration = channel.itemDuration(position)
            guard += 1
        channel.setPaused(False)
        channel.setShowPosition(position)
        channel.setShowTime(remaining)
        channel.setAccessTime(now)
        return self.set_channel(self.preempted_channel)

    def _item_ended(self):
        """The item played out: the next one on the channel (its playlist repeats). Special Programming's
        episode ending is the App's to handle (back to live)."""
        if not self.current or self.exiting:
            return
        if self.on_demand is not None and self.on_demand_ended is not None:
            self.on_demand_ended()
            return
        channel = self.channels[self.current - 1]
        size = channel.playlist.size()
        if not size:
            self.ran_out = True
            return
        self.playing_index = (self.playing_index + 1) % size
        item = channel.playlist.item(self.playing_index)
        self.player.play(item.filename, 0)

    def _item_failed(self):
        if not self.exiting:
            self.died = True

    def tick(self):
        """Every 2 s (Paragon TV's player timer). Returns False when the television should go off."""
        if self.player.is_playing():
            position = self.player.position()
            if position is not None:
                self.last_play_time = int(position)
                self.last_playlist_position = self.playing_index
            self.not_playing = 0
            self.skipped = 0
        else:
            doing = what_to_do_with_nothing_playing(self.died, self.ran_out, self.skipped,
                                                    self.exiting, self.stopped)
            self.died = self.ran_out = False
            if doing == SKIP_ITEM:
                self.skipped += 1
                self.not_playing = 0
                log.warning("playback died - skipping an item on channel %d (%d of %d)",
                            self.current, self.skipped, MAX_SKIPPED_ITEMS)
                # As Paragon TV: one item on from where the channel was tuned,
                # then the usual catch-up by the time since.
                channel = self.channels[self.current - 1]
                channel.addShowPosition(1)
                channel.setShowTime(0)
                self.set_channel(self.current)
            elif doing == RETUNE:
                self.not_playing = 0
                self.set_channel(self.current)
            else:
                self.not_playing += 1
        return self.not_playing < WATCHDOG_TICKS

    # -- going off --------------------------------------------------------------------------

    def stop(self, is_master=True):
        """Turn the television off and save where every channel is (Paragon TV's end())."""
        if self.player.is_playing():
            position = self.player.position()
            if position is not None:
                self.last_play_time = position
                self.last_playlist_position = self.playing_index
        self.exiting = True
        self.player.stop()
        now = self.clock()
        if is_master:
            self.config.set_addon("CurrentChannel", str(self.current))
            self.config.settings2["LastExitTime"] = str(int(now))
        if self.time_started > 0 and is_master and any(c.isValid for c in self.channels):
            for number, channel in enumerate(self.channels, 1):
                if not channel.isValid:
                    continue
                name = "Channel_%d_time" % number
                if not channel.mode & MODE_RESUME:
                    value = int(now - self.time_started + channel.totalTimePlayed)
                elif number == self.current:
                    value = sum(channel.itemDuration(i) for i in range(self.last_playlist_position))
                    value = value + self.last_play_time
                else:
                    value = int(sum(channel.itemDuration(i) for i in range(channel.playlistPosition))
                                + channel.showTimeOffset)
                self.config.settings2[name] = str(value)
        self.config.save_settings2()
        self.stopped = True
