"""The station end to end, with a stand-in player: library, channels on and off, the day plan's steps."""

import json
import os
import threading

from pr7tv.engine.config import write_settings_file
from pr7tv.engine.schedule import Step
from pr7tv.engine.station import Station
from test_nfo import _episode
from test_tv import Clock, FakePlayer


def _station(tmp_path, channels=("Comedy", "Drama"), settings=None):
    media = str(tmp_path / "media")
    for n in range(1, 7):
        _episode(media, "Show %d" % n, 1, n, "Ep %d" % n, seconds=600 + 60 * n,
                 genre="Comedy" if n % 2 else "Drama")
    data = str(tmp_path / "data")
    os.makedirs(data, exist_ok=True)
    settings2 = {}
    for number, genre in enumerate(channels, 1):
        settings2["Channel_%d_type" % number] = "3"
        settings2["Channel_%d_1" % number] = genre
    write_settings_file(os.path.join(data, "settings2.xml"), settings2)
    write_settings_file(os.path.join(data, "settings.xml"), settings or {}, sort=True)
    with open(os.path.join(data, "pr7tv.json"), "w") as handle:
        json.dump({"video": [{"local": media, "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}]}, handle)
    clock = Clock(1_800_000_000.0)
    player = FakePlayer(clock)
    return Station(data, player, clock=clock), player, clock, data


def test_on_off_and_on_again(tmp_path):
    station, player, clock, data = _station(tmp_path)
    assert not station.turn_on()                       # nothing scanned yet: no channel to show
    assert station.scan() == 6
    assert station.turn_on() and station.on
    assert player.playing[0].startswith("nfs://10.0.0.39/mnt/user/TELEVISION/")
    clock.now += 300
    assert station.turn_off() and not station.on
    with open(os.path.join(data, "settings2.xml")) as handle:
        saved = handle.read()
    assert 'id="Channel_1_time"' in saved and 'id="LastExitTime"' in saved
    first = open(os.path.join(data, "cache", "channel_1.m3u")).read()
    clock.now += 60
    again = Station(data, player, clock=clock)         # the library comes from library.json, not a scan
    assert len(again.library.items) == 6
    assert again.turn_on()
    assert open(os.path.join(data, "cache", "channel_1.m3u")).read() == first   # loaded, not rebuilt


def test_a_rebuild_morning(tmp_path):
    station, player, clock, data = _station(tmp_path, settings={"CurrentChannel": "2"})
    station.scan()
    station.turn_on()
    station.turn_off()
    station.do(Step("Delta", 1, "05:00", tasks=("VideoLibrary", "ForceReset", "NFOTelevision")))
    assert station.config.get("ForceChannelReset") == "true"
    station.do(Step("Delta", 2, "05:40", rebuild=True, channel="2", volume="50"))
    assert station.on and station.tv.current == 1      # a rebuild opens on the first channel, untuned
    assert station.config.get("ForceChannelReset").lower() == "false"   # taken by the start-up
    station.do(Step("Delta", 3, "06:00", action=1))
    assert not station.on
    clock.now += 2700
    station.do(Step("Delta", 5, "06:45", channel="2", tune=True, volume="50"))
    assert station.on and station.tv.current == 2      # First Wake: straight to the channel
    assert station.config.get("ForceChannelReset") == "false"


def test_no_shutdown_while_starting_up(tmp_path):
    station, player, clock, data = _station(tmp_path)
    station.scan()
    station.busy.acquire()
    try:
        assert not station.turn_off()
    finally:
        station.busy.release()
    assert station.turn_off()
