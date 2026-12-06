"""The television: channels stay live, the remote works as Paragon TV's did, times are saved."""

import pytest

from pr7tv.engine.channel import MODE_ALWAYSPAUSE, MODE_REALTIME, MODE_RESUME, Channel
from pr7tv.engine.config import PtvConfig
from pr7tv.engine.playlist import Playlist, PlaylistItem
from pr7tv.engine.tv import MAX_SKIPPED_ITEMS, Player, Television


class Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


class FakePlayer(Player):
    def __init__(self, clock):
        self.clock = clock
        self.playing = None
        self.paused = False
        self.played = []

    def play(self, path, start=0.0):
        self.playing = (path, start, self.clock())
        self.paused = False
        self.played.append((path, start))

    def stop(self):
        self.playing = None

    def pause(self):
        if self.playing is not None and not self.paused:
            path, start, since = self.playing
            self.playing = (path, start + (self.clock() - since), self.clock())
        self.paused = True

    def is_playing(self):
        return self.playing is not None

    def is_paused(self):
        return self.paused

    def position(self):
        if self.playing is None:
            return None
        path, start, since = self.playing
        return start if self.paused else start + (self.clock() - since)

    def end_item(self):
        self.playing = None
        self.on_ended()

    def fail(self):
        self.playing = None
        self.on_failed()


def channel(number, durations, valid=True, mode=MODE_REALTIME, played=0):
    c = Channel(number, Playlist([PlaylistItem(d, "ch%d-item%d" % (number, i)) for i, d in enumerate(durations)]))
    c.isValid = valid
    c.mode = mode
    c.totalTimePlayed = played
    return c


def make_tv(channels, settings=None, now=1000.0):
    clock = Clock(now)
    player = FakePlayer(clock)
    config = PtvConfig({}, settings or {})
    return Television(channels, player, config, clock), player, clock


def test_real_time_channel_starts_where_its_time_says():
    # 250 s into a channel of 100 s items: the third item, 50 s in.
    tv, player, clock = make_tv([channel(1, [100, 100, 100, 100], played=250)], {"CurrentChannel": "1"})
    tv.start(time_started=clock(), force_reset=False)
    assert player.played[-1] == ("ch1-item2", 50)


def test_coming_back_to_a_channel_it_has_moved_on():
    tv, player, clock = make_tv([channel(1, [100] * 10), channel(2, [600] * 3)], {"CurrentChannel": "1"})
    tv.start(clock(), False)
    assert player.played[-1] == ("ch1-item0", 0)
    clock.now += 30
    tv.set_channel(2)
    clock.now += 300                     # five minutes on channel 2
    tv.set_channel(1)                    # channel 1 was at 30 s; 300 s later: item 3, 30 s in
    assert player.played[-1] == ("ch1-item3", 30)
    assert tv.previous == 2


def test_paused_and_always_paused_channels():
    tv, player, clock = make_tv([channel(1, [100] * 3), channel(2, [100] * 3, mode=MODE_ALWAYSPAUSE)],
                                {"CurrentChannel": "2"})
    tv.start(clock(), False)
    clock.now += 40
    tv.set_channel(1)                    # leaving an always-pause channel pauses it at 40 s
    clock.now += 500
    tv.set_channel(2)                    # it comes back where it was, and (as in Paragon TV) plays
    assert player.played[-1] == ("ch2-item0", 40)
    assert not player.paused
    clock.now += 10
    tv.set_channel(1)                    # channel 1 moved on 510 s: third item, 50 s in
    assert player.played[-1] == ("ch1-item2", 50)
    clock.now += 15
    player.pause()                       # paused by hand on an ordinary channel ...
    tv.set_channel(2)
    clock.now += 500
    tv.set_channel(1)                    # ... comes back at the same moment, paused
    assert player.played[-1] == ("ch1-item2", 65) and player.paused


def test_hidden_channels_are_skipped_and_numbers_wrap():
    chans = [channel(1, [100], valid=False), channel(2, [100]), channel(3, [100], valid=False), channel(4, [100])]
    tv, player, clock = make_tv(chans, {"CurrentChannel": "1"})
    assert tv.fix_channel(1) == 2
    assert tv.fix_channel(3) == 4 and tv.fix_channel(3, increasing=False) == 2
    assert tv.fix_channel(5) == 2 and tv.fix_channel(0) == 4
    tv.start(clock(), force_reset=True)  # a rebuild morning opens on the first channel that shows
    assert tv.current == 2


def test_up_down_and_the_two_second_lockout():
    tv, player, clock = make_tv([channel(n, [100]) for n in range(1, 4)], {"CurrentChannel": "3"})
    tv.start(clock(), False)
    assert not tv.channel_up()           # straight after a change: ignored
    clock.now += 1.5
    assert not tv.channel_up()           # still within two seconds
    clock.now += 0.5
    assert tv.channel_up() and tv.current == 1
    clock.now += 2
    assert tv.channel_down() and tv.current == 3


def test_typed_numbers_and_speed_dial():
    chans = [channel(n, [100]) for n in range(1, 100)]
    tv, player, clock = make_tv(chans, {"CurrentChannel": "1", "SpeedDialChannel1": "5", "SpeedDialChannel3": "70"})
    tv.start(clock(), False)
    clock.now += 3
    tv.press_digit(7)
    clock.now += 1
    tv.press_digit(0)
    clock.now += 1
    assert tv.press_select() and tv.current == 70
    clock.now += 3
    tv.press_digit(1)                    # a speed dial key with nothing typed: straight to 5
    assert tv.current == 5
    clock.now += 3
    tv.press_digit(9)
    clock.now += 6                       # the label went: the number's dropped
    assert not tv.press_select() and tv.current == 5
    assert tv.tune(19) and tv.current == 19   # the scheduler tunes directly
    clock.now += 3
    tv.press_digit(7)
    tv.press_digit(1)                    # a speed dial digit after another digit is just a digit
    assert tv.current == 19 and tv.input_channel == 71
    tv.press_digit(7)
    tv.press_digit(7)                    # three digits at most
    assert tv.input_channel == 717


def test_the_next_item_and_round_again():
    tv, player, clock = make_tv([channel(1, [100, 100])], {"CurrentChannel": "1"})
    tv.start(clock(), False)
    player.end_item()
    assert player.played[-1] == ("ch1-item1", 0)
    player.end_item()
    assert player.played[-1] == ("ch1-item0", 0)


def test_dead_items_are_skipped_then_the_watchdog_turns_it_off():
    tv, player, clock = make_tv([channel(1, [100] * 10)], {"CurrentChannel": "1"})
    tv.start(clock(), False)
    for n in range(MAX_SKIPPED_ITEMS):
        player.fail()
        assert tv.tick()                 # skipped: the next item plays
        assert player.played[-1] == ("ch1-item%d" % (n + 1), 0)
        player.playing = None            # and dies too
        player.on_failed()
    assert tv.tick() and tv.tick()
    assert not tv.tick()                 # three ticks with nothing: off


def test_times_saved_on_exit():
    chans = [channel(1, [100] * 5, mode=MODE_REALTIME, played=40),
             channel(2, [100] * 5, mode=MODE_RESUME),
             channel(3, [100] * 5, mode=MODE_RESUME),
             channel(4, [100] * 5, valid=False)]
    tv, player, clock = make_tv(chans, {"CurrentChannel": "2"})
    tv.start(clock(), False)
    clock.now += 2
    tv.set_channel(3)
    clock.now += 150
    player.end_item()                    # channel 3 moves on to its second item ...
    clock.now += 20
    tv.tick()                            # ... 20 s in
    chans[1].playlistPosition, chans[1].showTimeOffset = 2, 30
    tv.stop()
    saved = tv.config.settings2
    assert saved["Channel_1_time"] == str(int(172 + 40))    # real time: time on + time played before
    assert saved["Channel_2_time"] == "230"                 # resume: 2 items + 30 s
    assert float(saved["Channel_3_time"]) == 100 + 20       # the one on: where it was
    assert "Channel_4_time" not in saved
    assert saved["LastExitTime"] == "1172" and tv.config.settings["CurrentChannel"] == "3"


def test_special_programming_returns_to_where_the_channel_is_live():
    """Overlay.preemptChannelWithShow, then returnToLivePosition: on from where the channel was left by the
    time away (left 50 s into a 100 s item, away 400 s: the third item, 150 s in)."""
    tv, player, clock = make_tv([channel(1, [100, 200, 300, 400]), channel(2, [100] * 3)], {"CurrentChannel": "1"})
    tv.start(clock(), False)
    clock.now += 50
    ended = []
    tv.on_demand_ended = lambda: ended.append(True)
    tv.preempt("nfs://x/episode.mkv")
    assert tv.preempting and player.played[-1] == ("nfs://x/episode.mkv", 0)
    clock.now += 400
    player.end_item()                                  # the episode played out: the app's to handle
    assert ended == [True] and player.playing is None
    assert tv.return_to_live() and not tv.preempting
    assert player.played[-1] == ("ch1-item2", 150)


def test_a_channel_change_during_special_programming():
    """Paragon TV left isPreempting on after a channel change: Stop later went back to the first channel, live."""
    tv, player, clock = make_tv([channel(1, [1000] * 3), channel(2, [100] * 3)], {"CurrentChannel": "1"})
    tv.start(clock(), False)
    clock.now += 10
    tv.preempt("nfs://x/episode.mkv")
    clock.now += 5
    tv.channel_up()
    assert tv.current == 2 and tv.preempting and tv.on_demand is None
    clock.now += 100
    player.end_item()                                  # a channel item: the next one, as ever
    assert player.played[-1][0] == "ch2-item1"
    assert tv.return_to_live() and tv.current == 1 and player.played[-1] == ("ch1-item0", 115)
