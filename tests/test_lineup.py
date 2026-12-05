"""PR7-TV starts its channels up as Paragon TV does.

Paragon TV's own start-up (ChannelList.setupList, tests/reference) and PR7-TV's
Lineup run on the same settings, saved channels and library, at the same
moment, from the same random state, and must leave every channel in the
same state (shown or not, where in its playlist, how far into the item, time
played, paused, start mode, name), write the same settings and leave the
same channel files.

Generated: up to six channels (TV / movie genre, a smart playlist, channel 1
hidden), saved channel files or none, times played from none to weeks (and
broken), channels marked changed, Force Channel Reset, every reset setting
(Automatic, Daily, Weekly, Monthly, Never, Every Time) with the last reset at
any distance (or in the future), every start mode and thread mode, satellite
mode.
"""

import os
import random
from dataclasses import replace

import pytest

from pr7tv.engine.builder import ChannelBuilder
from pr7tv.engine.config import PtvConfig
from pr7tv.engine.entries import make_entry
from pr7tv.engine.lineup import Lineup
from pr7tv.engine.playlist import m3u_text
from reference_ptv import ReferencePTV, setup_list
from test_parity import GENRES, ParityLibrary, make_library

SCENARIOS = 250
NOW = 1_800_000_000


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    return ReferencePTV(str(tmp_path_factory.mktemp("ptv-profile")))


def _saved_m3u(rng, items):
    """A channel file as a box would have one: entries, often with "1x05. " titles. (text, length)"""
    chosen = rng.sample(items, min(len(items), rng.choice([rng.randint(1, 40), rng.randint(100, 300)])))
    texts = []
    total = 0
    for item in chosen:
        if item.showtitle and rng.random() < 0.7:
            item = replace(item, label="%dx%02d. %s" % (item.season, item.episode, item.label))
        entry = make_entry(item, show_season_episode=rng.random() < 0.5)
        if entry is not None:
            texts.append(entry.text)
            total += int(entry.info.split(",", 1)[0])
    text = m3u_text(texts)
    if texts and rng.random() < 0.05:
        text = text.replace("#EXTINF:", "#EXTINF:abc", 1)  # a broken duration
    return text, total


def _scenario(rng, profile):
    items = [i for i in make_library(rng) if i.kind in ("episodes", "movies")]
    count = rng.randint(1, 6)
    settings2 = {}
    m3us = {}
    for number in range(1, count + 1):
        kind = rng.choice(["3", "3", "4", "0", "9999"]) if number > 1 else rng.choice(["3", "3", "4"])
        if kind == "9999":
            continue
        settings2["Channel_%d_type" % number] = kind
        if kind == "0":
            path = os.path.join(profile, "playlists", "video", "Holiday TV.xsp")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write('<smartplaylist type="episodes"><name>Holiday TV</name><match>all</match>'
                             '<rule field="plot" operator="contains"><value>night</value></rule>'
                             '</smartplaylist>')
            settings2["Channel_%d_1" % number] = "special://profile/playlists/video/Holiday TV.xsp"
        else:
            settings2["Channel_%d_1" % number] = rng.choice(GENRES)
        if number == 1 and rng.random() < 0.4:
            settings2.update({"Channel_1_rulecount": "1", "Channel_1_rule_1_id": "5"})
        length = 0
        if rng.random() < 0.7:
            if rng.random() < 0.9:
                m3us[number], length = _saved_m3u(rng, items)
            else:
                m3us[number] = "not a playlist\n"
        if rng.random() < 0.8:
            day = 86400
            settings2["Channel_%d_time" % number] = rng.choice(
                [str(rng.randint(0, 3000)), str(rng.randint(3000, 400000)), "", "x", "0", str(length),
                 str(length - 1), str(length + 1), str(2 * day), str(2 * day + 1),
                 str(rng.randint(day, 2 * day + 13 * 3600)), str(length + rng.randint(day, 3 * day)),
                 str(max(2 * day + 1, length - rng.randint(0, 11 * 3600)))])
        if rng.random() < 0.2:
            settings2["Channel_%d_changed" % number] = rng.choice(["True", "False"])
    if rng.random() < 0.8:
        day = 86400
        settings2["LastResetTime"] = str(NOW - rng.choice(
            [0, 3600, 2 * day, 10 * day, 40 * day, -3600, day - 1, day, day + 1, 6 * day + 12 * 3600,
             7 * day - 1, 7 * day, 7 * day + 1, 30 * day - 1, 30 * day, 30 * day + 1]))
    if rng.random() < 0.8:
        settings2["LastExitTime"] = str(NOW - rng.randint(0, 86400))
    settings2["EpisodeHistory_Enabled"] = rng.choice(["true", "false"])

    settings = {"ChannelResetSetting": str(rng.randint(0, 5)), "StartMode": str(rng.randint(0, 2)),
                "ThreadMode": str(rng.randint(0, 2)), "ForceChannelReset": rng.choice(["true", "false", "false"]),
                "MediaLimit": str(rng.randint(0, 7)), "ShowSeEp": rng.choice(["true", "false"])}
    if rng.random() < 0.15:
        settings["SatelliteMode"] = "true"
    return items, settings2, settings, m3us


@pytest.mark.parametrize("scenario", range(SCENARIOS))
def test_same_start_up_as_paragon_tv(reference, tmp_path, scenario):
    rng = random.Random(scenario)
    items, settings2, settings, m3us = _scenario(rng, reference.profile)
    seed = rng.randint(0, 2 ** 32)
    time_started = NOW + rng.randint(0, 30)
    salt = "lineup-%d" % scenario

    theirs = setup_list(reference, settings2, settings, items, salt, seed, NOW, time_started, m3us)

    data = str(tmp_path)
    os.makedirs(os.path.join(data, "cache"), exist_ok=True)
    for number, text in m3us.items():
        with open(os.path.join(data, "cache", "channel_%d.m3u" % number), "w", encoding="utf-8") as handle:
            handle.write(text)
    config = PtvConfig(settings2, settings, folder=data)
    library = ParityLibrary(items)
    library.salt = salt
    builder = ChannelBuilder(config, library, data, rng=random.Random(seed), kodi_profile=reference.profile)
    lineup = Lineup(config, builder, clock=lambda: NOW, rng=builder.rng)
    channels = lineup.setup(time_started)

    ours = [dict(valid=c.isValid, position=c.playlistPosition, offset=c.showTimeOffset, played=c.totalTimePlayed,
                 paused=c.isPaused, mode=c.mode, name=c.name, file=os.path.basename(c.fileName)) for c in channels]
    assert ours == theirs["channels"], "scenario %d" % scenario
    assert config.settings2 == theirs["settings2"], "scenario %d: settings2.xml" % scenario
    assert config.settings.get("ForceChannelReset") == theirs["settings"].get("ForceChannelReset"), \
        "scenario %d: ForceChannelReset" % scenario
    ours_m3u = {}
    for name in os.listdir(os.path.join(data, "cache")):
        if name.startswith("channel_") and name.endswith(".m3u"):
            with open(os.path.join(data, "cache", name), encoding="utf-8") as handle:
                ours_m3u[int(name[8:-4])] = handle.read()
    assert ours_m3u == theirs["m3u"], "scenario %d: channel files" % scenario
