"""What the overlay shows and when, as Paragon TV's Overlay did (no Qt needed)."""

import os

from pr7tv.engine.config import PtvConfig
from pr7tv.engine.playlist import PlaylistItem
from pr7tv.engine.tv import Television
from pr7tv.ui.state import ALREADY_SEEN, COMING_UP, NOW_PLAYING, ScreenState, ascii_name, time_left_text
from test_tv import Clock, FakePlayer, channel

ITEMS = [PlaylistItem(1300, "nfs://s/TELEVISION/Show/Season 1/a.mkv", "Plot A", "Show", "1x01. Pilot (S01E01)"),
         PlaylistItem(300, "nfs://s/BUMPERS/Bump/b.mkv", "Plot B", "Bump", "A Bumper (S01E02)"),
         PlaylistItem(1200, "nfs://s/TELEVISION/Other/c.mkv", "Plot C", "Other", "2x05. Five")]


def make(settings=None, logos="", local=lambda path: None):
    chans = [channel(1, [0]), channel(2, [0])]
    for c in chans:
        c.playlist._items = list(ITEMS)
        c.playlist.totalDuration = sum(i.duration for i in ITEMS)
        c.name = "Animation Elite TV"
    clock = Clock(1000.0)
    player = FakePlayer(clock)
    config = PtvConfig({}, dict({"CurrentChannel": "1"}, **(settings or {})))
    tv = Television(chans, player, config, clock)
    tv.start(clock(), False)
    return ScreenState(tv, config, logos, "/icon.png", local_path=local), tv, player, clock


def test_info_after_a_change_then_gone():
    state, tv, player, clock = make({"InfoOnChange": "true"})
    view = state.view(clock())
    assert view["info"] and view["label"] == "1" and view["status"] == NOW_PLAYING
    assert (view["title"], view["episode"], view["plot"]) == ("Show", "Pilot (S01E01)", "Plot A")
    clock.now += 5.1
    view = state.view(clock())
    assert not view["info"] and view["label"] == ""


def test_without_info_on_change_only_typed_changes_show_it():
    state, tv, player, clock = make()
    assert not state.view(clock())["info"]
    clock.now += 3
    tv.press_digit(2)
    state.digit_typed(clock())
    assert state.view(clock())["label"] == "2"
    tv.press_select()
    state.channel_changed(clock(), typed=True)
    view = state.view(clock())
    assert view["info"] and view["channel"] == 2


def test_info_key_toggles_and_right_moves_on():
    state, tv, player, clock = make()
    state.info_key(clock())
    assert state.view(clock())["info"]
    assert state.right(clock())
    view = state.view(clock())
    assert view["status"] == COMING_UP and view["title"] == "Bump" and view["episode"] == "A Bumper (S01E02)"
    state.info_offset = -1
    assert state.view(clock())["status"] == ALREADY_SEEN
    state.info_key(clock())
    assert not state.view(clock())["info"]
    assert not state.right(clock())             # right with no info: not used here


def test_coming_up_once_between_90_and_8_seconds_left():
    state, tv, player, clock = make({"EnableComingUp": "true"})
    clock.now += 1300 - 120
    state.next_check = 0
    assert state.view(clock())["coming_up"] is None          # two minutes left: not yet
    clock.now += 60
    state.next_check = 0
    shown = state.view(clock())["coming_up"]
    assert shown["title"] == "Bump" and shown["image"] == "/icon.png"
    clock.now += 8.5
    state.next_check = 0
    assert state.view(clock())["coming_up"] is None          # 8 s, then once only for this item


def test_coming_up_finds_the_shows_art(tmp_path):
    show = tmp_path / "BUMPERS" / "Bump"
    show.mkdir(parents=True)
    (show / "fanart.jpg").write_bytes(b"")
    local = lambda path: str(tmp_path / path.split("nfs://s/", 1)[1])  # noqa: E731
    state, tv, player, clock = make({"EnableComingUp": "true"}, local=local)
    state.view(clock())                  # the change itself (checking starts 10 s after it)
    clock.now += 1300 - 60
    state.next_check = 0
    assert state.view(clock())["coming_up"]["image"] == str(show / "fanart.jpg")


def test_logos_and_the_bug(tmp_path):
    (tmp_path / "Animation Elite TV.png").write_bytes(b"")
    state, tv, player, clock = make({"ShowChannelBug": "true"}, logos=str(tmp_path))
    view = state.view(clock())
    assert view["logo"] == view["bug"] == os.path.join(str(tmp_path), "Animation Elite TV.png")
    assert ascii_name("Café TV") == "Caf TV"


def test_paused_and_music():
    state, tv, player, clock = make()
    player.pause()
    assert state.view(clock())["paused"]
    song = PlaylistItem(218, "nfs://s/AUDIO/All That Remains/x/This Calling.mp3", "", "This Calling", "")
    tv.channels[0].playlist._items = [song]
    tv.playing_index = 0
    player.play(song.filename, 30)
    state.artist_of = lambda path: "All That Remains"
    music = state.view(clock())["music"]
    assert music["title"] == "This Calling" and music["artist"] == "All That Remains"
    assert music["time_left"] == "3:08" == time_left_text(188)


def test_music_fanart_is_the_artists_first(tmp_path):
    """updateNowPlayingArt: the artist's folder (above the album's) first, then the album's; .jpg or .png."""
    from pr7tv.ui.state import ScreenState
    album = tmp_path / "AUDIO" / "Artist" / "Album"
    album.mkdir(parents=True)
    (album / "fanart.jpg").write_bytes(b"")
    state = ScreenState.__new__(ScreenState)
    state.local_path = lambda recorded: str(album / "song.mp3")
    assert state.music_fanart("x") == str(album / "fanart.jpg")
    (album.parent / "fanart.png").write_bytes(b"")
    assert state.music_fanart("x") == str(album.parent / "fanart.png")


def test_paragon_tvs_own_bug_pictures(tmp_path):
    """The ChannelBug folder's picture for the channel (Paragon TV's cache/ChannelBug), at the skin's 25 %; only for
    a channel with a logo, as updateChannelBug; without one there, the logo at 10 %."""
    logos, bugs = tmp_path / "logos", tmp_path / "ChannelBug"
    logos.mkdir(); bugs.mkdir()
    (logos / "Animation Elite TV.png").write_bytes(b"")
    state, tv, player, clock = make({"ShowChannelBug": "true"}, logos=str(logos))
    state.bugs_dir = str(bugs)
    view = state.view(clock())
    assert (view["bug"], view["bug_opacity"]) == (str(logos / "Animation Elite TV.png"), 0.1)
    (bugs / "Animation Elite TV.png").write_bytes(b"")
    view = state.view(clock())
    assert (view["bug"], view["bug_opacity"]) == (str(bugs / "Animation Elite TV.png"), 0.25)
    (logos / "Animation Elite TV.png").unlink()                     # no logo: no bug, as Paragon TV
    assert state.view(clock())["bug"] == ""
    state.show_bug = False
    (logos / "Animation Elite TV.png").write_bytes(b"")
    assert state.view(clock())["bug"] == ""


def test_the_pause_picture_is_the_show_actually_playing(tmp_path):
    """Paused during Special Programming (the speed dial, On Demand): the picked show's art, not that of the
    channel's show it stands in for (Overlay.updateNowPlayingArt reads Player.getPlayingFile(); the owner,
    2026-12-12)."""
    for show in ("Show", "Other"):
        folder = tmp_path / "TELEVISION" / show / "Season 1"
        folder.mkdir(parents=True)
        (folder / "a.mkv").write_bytes(b"")
        (tmp_path / "TELEVISION" / show / "landscape.jpg").write_bytes(b"")
    local = lambda path: str(tmp_path / path.split("nfs://s/", 1)[1])  # noqa: E731
    state, tv, player, clock = make({}, local=local)
    state.view(clock())
    player.pause()
    assert state.view(clock())["art"] == str(tmp_path / "TELEVISION" / "Show" / "landscape.jpg")   # the channel's
    player.pause()
    tv.preempt("nfs://s/TELEVISION/Other/Season 1/a.mkv")
    player.pause()
    assert state.view(clock())["art"] == str(tmp_path / "TELEVISION" / "Other" / "landscape.jpg")  # the picked one
