"""PR7-TV reads channel_N.m3u files the way Paragon TV reads them, and starts a
channel where Paragon TV would."""

import os
import random

import pytest

from pr7tv.engine.channel import MODE_RANDOM, MODE_REALTIME, MODE_RESUME, Channel
from pr7tv.engine.playlist import Playlist, PlaylistItem, m3u_text, parse_m3u
from reference_ptv import ReferencePTV


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    ref = ReferencePTV(str(tmp_path_factory.mktemp("ptv-profile")))
    import Playlist as old_playlist
    ref.Playlist = old_playlist.Playlist
    return ref


def _line(rng):
    title = rng.choice(["Show", "Show//Ep", "Show//1x01. Ep//Plot", "Show//Ep//Plot//more", "", "Café"])
    duration = rng.choice(["1300", "1336.865", "0", "45"])
    return rng.choice([
        "#EXTINF:%s,%s" % (duration, title),
        "#EXTINF:%s" % duration,
        "#EXTINF:,%s" % title,
        "nfs://10.0.0.39/tv/a file.mkv",
        "# a comment",
        "",
    ])


def _m3u(rng):
    lines = [_line(rng) for _ in range(rng.randint(0, 5))]
    if rng.random() < 0.9:
        lines.append("#EXTM3U")
    lines += [_line(rng) for _ in range(rng.randint(0, 30))]
    end = rng.choice(["\n", "\r\n", "\r"])
    return end.join(lines) + rng.choice(["", end])


def _old(reference, path):
    playlist = reference.Playlist()
    try:
        ok = playlist.load(path)
    except ValueError:
        return "error"
    items = [(i.duration, i.filename, i.description, i.title, i.episodetitle) for i in playlist.itemlist]
    return ok, items, playlist.totalDuration


def _new(path):
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            items = parse_m3u(handle.read())
    except ValueError:
        return "error"
    items = items or []
    playlist = Playlist(items)
    return bool(items), [(i.duration, i.filename, i.description, i.title, i.episodetitle) for i in items], \
        playlist.totalDuration


@pytest.mark.parametrize("seed", range(300))
def test_reads_m3u_like_paragon_tv(reference, tmp_path, seed):
    rng = random.Random(seed)
    path = os.path.join(str(tmp_path), "channel.m3u")
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(_m3u(rng))
    assert _new(path) == _old(reference, path)


def test_writes_what_it_reads():
    text = m3u_text(["1300,Show//Ep 1//A plot\nnfs://a/1.mkv", "60,Movie////\nnfs://b/2.mkv"])
    assert text == "#EXTM3U\n#EXTINF:1300,Show//Ep 1//A plot\nnfs://a/1.mkv\n#EXTINF:60,Movie////\nnfs://b/2.mkv\n"
    assert parse_m3u(text) == [PlaylistItem(1300, "nfs://a/1.mkv", "A plot", "Show", "Ep 1"),
                               PlaylistItem(60, "nfs://b/2.mkv", "", "Movie", "")]


def test_guide_drops_the_episode_number():
    assert PlaylistItem(episodetitle="1x01. Pilot").shown_episode_title == "Pilot"
    assert PlaylistItem(episodetitle="Pilot").shown_episode_title == "Pilot"


def _channel(durations):
    return Channel(1, Playlist([PlaylistItem(d, "f%d" % i) for i, d in enumerate(durations)]))


def test_resume_walks_to_the_saved_time():
    channel = _channel([100, 200, 300])
    channel.totalTimePlayed = 350
    channel.start(start_mode=0)
    assert channel.mode & MODE_RESUME
    assert (channel.playlistPosition, channel.showTimeOffset, channel.totalTimePlayed) == (2, 50, 0)


def test_resume_wraps_round_the_playlist():
    channel = _channel([100, 200, 300])
    channel.totalTimePlayed = 650
    channel.start(start_mode=0)
    assert (channel.playlistPosition, channel.showTimeOffset) == (0, 50)


def test_real_time_adds_the_time_the_box_was_off():
    channel = _channel([100, 200, 300])
    channel.totalTimePlayed = 50
    channel.start(start_mode=1, time_started=1000, last_exit_time=900)
    assert channel.mode & MODE_REALTIME
    assert channel.totalTimePlayed == 150
    assert (channel.playlistPosition, channel.showTimeOffset) == (0, 0)


def test_random_starts_anywhere_in_the_channel():
    channel = _channel([100, 200, 300])
    channel.start(start_mode=2, rng=random.Random(4))
    assert channel.mode & MODE_RANDOM
    assert 0 <= channel.showTimeOffset <= 300


def test_a_channel_with_no_length_does_not_hang():
    channel = _channel([0, 0])
    channel.totalTimePlayed = 500
    channel.start(start_mode=0)
    assert (channel.playlistPosition, channel.showTimeOffset) == (0, 500)
