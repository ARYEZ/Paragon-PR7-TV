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


# -- a share that can't be read keeps its shows --------------------------------------------------------

def _files(station):
    return sorted(item.file.rsplit("/", 1)[-1][:7] for item in station.library.items)


def test_an_unmounted_share_keeps_its_shows(tmp_path):
    import shutil
    station, player, clock, data = _station(tmp_path)
    assert station.scan() == 6
    before = _files(station)
    media = str(tmp_path / "media")
    shutil.rmtree(media)
    os.makedirs(media)                     # the mount point is there, the share isn't mounted on it
    assert station.scan() == 6 and _files(station) == before
    shutil.rmtree(media)                   # not even the mount point (the server unreachable)
    assert station.scan() == 6 and _files(station) == before
    again = Station(data, player, clock=clock)
    assert len(again.library.items) == 6   # what's saved in library.json too


def test_a_readable_share_drops_what_was_deleted(tmp_path):
    import shutil
    station, player, clock, data = _station(tmp_path)
    station.scan()
    shutil.rmtree(str(tmp_path / "media" / "Show 3"))
    assert station.scan() == 5 and "01x03 -" not in _files(station)


def test_a_share_that_goes_away_mid_scan_keeps_what_it_couldnt_read(tmp_path, monkeypatch):
    import pr7tv.engine.nfo as nfo
    station, player, clock, data = _station(tmp_path)
    station.scan()
    before = _files(station)
    real_open = open

    def flaky_open(path, *args, **kwargs):     # the share drops out while Show 2's NFO is read
        if "Show 2" in str(path) and str(path).endswith(".nfo"):
            raise OSError(5, "Input/output error")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(nfo, "open", flaky_open, raising=False)
    import shutil
    shutil.rmtree(str(tmp_path / "media" / "Show 5"))    # and Show 5 really went
    assert station.scan() == 6 and _files(station) == before   # kept Show 2 (unreadable) and Show 5 (can't tell)


def test_music_keeps_its_songs_too(tmp_path):
    import shutil
    from test_music import _mp3
    station, player, clock, data = _station(tmp_path)
    music = str(tmp_path / "music")
    os.makedirs(os.path.join(music, "Artist"))
    _mp3(os.path.join(music, "Artist", "song.mp3"), 200)
    with open(os.path.join(data, "pr7tv.json")) as handle:
        sources = json.load(handle)
    sources["music"] = [{"local": music, "recorded": "nfs://10.0.0.39/mnt/user/AUDIO"}]
    with open(os.path.join(data, "pr7tv.json"), "w") as handle:
        json.dump(sources, handle)
    station = Station(data, player, clock=clock)
    assert station.scan() == 7
    shutil.rmtree(music)
    assert station.scan() == 7


def test_a_folder_that_cant_be_listed_keeps_its_shows(tmp_path, monkeypatch):
    station, player, clock, data = _station(tmp_path)
    station.scan()
    before = _files(station)
    real_scandir = os.scandir

    def flaky_scandir(path="."):              # Show 4's folder can't be listed this time
        if "Show 4" in str(path):
            raise OSError(5, "Input/output error")
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", flaky_scandir)
    assert station.scan() == 6 and _files(station) == before


def test_an_older_library_file_is_read_again(tmp_path):
    station, player, clock, data = _station(tmp_path)
    assert station.scan() == 6
    path = os.path.join(data, "library.json")
    saved = json.load(open(path))
    assert saved["version"] == 3
    del saved["version"]                               # as 0.0.15 and before wrote it
    json.dump(saved, open(path, "w"))
    assert Station(data, player, clock=clock).library.items == []


def test_reading_one_kind_keeps_the_other(tmp_path):
    from pr7tv.engine.library import LibraryItem
    station, player, clock, data = _station(tmp_path)
    station.sources["music"] = []
    song = LibraryItem(kind="songs", file="nfs://10.0.0.39/mnt/user/AUDIO/a.mp3", title="A")
    station.library.items[:] = [song]
    assert station.scan(("video",)) == 6               # no music share listed: the song goes
    station.sources["music"] = [type(station.sources["video"][0])(str(tmp_path / "audio"), "nfs://10.0.0.39/mnt/user/AUDIO")]
    station.library.items.append(song)
    assert station.scan(("video",)) == 7 and song in station.library.items


def test_maintenance_runs_the_renamers_first(tmp_path):
    station, player, clock, data = _station(tmp_path)
    station.config.set_addon("NFOTelevisionPath", "nfs://10.0.0.39/mnt/user/TELEVISION/")
    said = []
    station.maintenance(("NFOTelevision", "VideoLibrary", "CleanVideo", "ForceReset"),
                        notify=lambda message, heading="PTV Scheduler", seconds=5.0: said.append((heading, message)))
    assert said == [("PTV Scheduler", "Renaming TV Show files..."), ("NFO Renamer", "TV Shows complete"),
                    ("PTV Scheduler", "Updating video library..."), ("PTV Scheduler", "Cleaning video library..."),
                    ("PTV Scheduler", "Channel reset scheduled for next startup"),
                    ("PTV Scheduler", "Maintenance completed: TV Shows Renamed, Video Library Updated, Video Library Cleaned...")]
    assert len(station.library.items) == 6 and station.config.get("ForceChannelReset") == "true"
    assert station.local_path("nfs://10.0.0.39/mnt/user/TELEVISION/") == str(tmp_path / "media")


def test_settings_are_read_afresh_when_it_comes_on(tmp_path):
    """A satellite's settings2.xml is replaced by the master's push while it's off; Paragon TV read it
    again each time it started."""
    station, player, clock, data = _station(tmp_path)
    station.scan()
    assert station.turn_on() and station.turn_off()
    write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Drama",
                                                              "Pushed": "yes"})
    assert station.turn_on()
    assert station.config.get("Pushed") == "yes" and station.builder.config is station.config


def test_a_satellite_takes_the_masters_library_list(tmp_path):
    """The master pushes library.json (the owner's choice, 2026-12-08: the browse screens the same in every
    room): a running satellite takes it once it has come, and its own scan doesn't count as one."""
    master, _, _, master_data = _station(tmp_path / "master")
    assert master.scan() == 6
    satellite, _, _, satellite_data = _station(tmp_path / "satellite", channels=("Comedy",))
    library = satellite.library
    assert library.items == [] and not satellite.reload_library()       # nothing pushed yet
    satellite.scan()
    assert not satellite.reload_library()                               # its own saving isn't the master's
    with open(os.path.join(master_data, "library.json")) as handle:
        pushed = json.load(handle)
    pushed["items"] = pushed["items"][:2]                               # the master's list differs
    with open(os.path.join(satellite_data, "library.json.new"), "w") as handle:
        json.dump(pushed, handle)
    os.replace(os.path.join(satellite_data, "library.json.new"), os.path.join(satellite_data, "library.json"))
    assert satellite.reload_library() and len(satellite.library.items) == 2
    assert satellite.library is library                                 # the same list everything holds
    assert not satellite.reload_library()                               # once


def test_a_playlist_channel_is_found_in_kodis_userdata(tmp_path):
    """special://profile/ is Kodi's userdata, two up from Paragon TV's folder (the boxes'
    /storage/.kodi/userdata/playlists/video/<name>.xsp); until 0.0.82 PR7-TV looked in Paragon TV's own folder."""
    from pr7tv.engine.builder import kodi_userdata
    data = tmp_path / "userdata" / "addon_data" / "script.paragontv"
    data.mkdir(parents=True)
    assert kodi_userdata(str(data)) == str(tmp_path / "userdata")
    assert kodi_userdata(str(tmp_path / "tryout")) == str(tmp_path / "tryout")        # laid out otherwise: itself
    (data / "settings2.xml").write_text("<settings/>")
    station = Station(str(data), None)
    assert station.builder.resolve("special://profile/playlists/video/Christmas TV.xsp") == \
        str(tmp_path / "userdata" / "playlists" / "video" / "Christmas TV.xsp")
