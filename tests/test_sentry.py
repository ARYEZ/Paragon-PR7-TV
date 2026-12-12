"""Paragon Sentry (pr7tv/sentry/viewer.py, qml/Sentry.qml) against script.paragonsentry's paragon_sentry.py.

The formats and parsers by themselves; the four channels against a real HTTP server on 127.0.0.1 answering as
Kodi's JSON-RPC does (canned answers) with a small /image/ (HEAD and GET); channel switching and the keys; the
change detection with its delayed looks and the every-15th refresh; standby; the connection check's dialog; the
reconnect notifications; the image cache; and the window drawn off-screen (screenshots in SHOTS).
"""

import base64
import hashlib
import json
import os
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from pr7tv.sentry import viewer
from pr7tv.sentry.viewer import (MEDIA, Sentry, apply_extended_filename_metadata, cpu_label, date_added_label,
                                 fahrenheit, folder_jpg_path, image_url, kodi_version_with_codename,
                                 memory_percent_label, memory_total_label, parse_extended_filename,
                                 season_episode_label, speed_label, temperature_label)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SHOTS = "/tmp/claude-0/-home-user-script-paragontv/df1314c7-92a8-53f2-a267-e056a59d6ca3/scratchpad"

SHOW = "nfs://10.0.0.39/mnt/user/TELEVISION/Bob's Burgers"
EPISODE = SHOW + "/Season 1/1x01 - Human Flesh - Bob's Burgers - Comedy - 1080 - 6 - DTS - None.mkv"
MOVIE = "nfs://10.0.0.39/mnt/user/MOVIES/Elf (2003)/Elf - PG - Comedy - 720 - 2 - AC3 - Christmas.mkv"
SONG = ("nfs://10.0.0.39/mnt/user/AUDIO/Metal/Ember/Breaking Benjamin - Tourniquet - Ember - Metal - 2018 - MP3 - "
        "192.mp3")


def png(width=200, height=300):
    """A poster: red top third, white middle, blue bottom (so its way up shows on a screenshot)."""
    rows = []
    for y in range(height):
        colour = b"\xd0\x20\x20" if y < height // 3 else b"\xf0\xf0\xf0" if y < 2 * height // 3 else b"\x20\x40\xd0"
        rows.append(b"\x00" + colour * width)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))


POSTER = png()


class FakeKodi:
    """Kodi's web server as Sentry uses it: POST /jsonrpc (canned answers), HEAD / GET /image/<image://...>."""

    def __init__(self, auth=None):
        self.playing = None                 # (type, item) or None
        self.images = {}                    # path inside image:// -> bytes
        self.calls = []                     # (method, params)
        self.image_requests = []            # (HTTP method, path)
        self.auth = auth
        self.headers = []
        self.labels = {"System.CPUUsage": "CPU0: 10.5% CPU1: 21.0% CPU2: 3.0% CPU3: 5.5%",
                       "System.CpuFrequency": "1600.00 MHz", "System.Memory(used)": "1518MB",
                       "System.Memory(total)": "3797MB", "Network.IPAddress": "10.0.0.99",
                       "System.FriendlyName": "Alpha", "System.BuildVersion": "17.6 Git:20171114-a9a7a20",
                       "System.CPUTemperature": "52.0 °C", "Player.CacheLevel": "98", "Player.Progress": "41"}
        self.episodes = []
        self.fail = None                    # a JSON-RPC method that answers an error
        kodi = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _authorised(self):
                kodi.headers.append(self.headers.get("Authorization"))
                if kodi.auth and self.headers.get("Authorization") != kodi.auth:
                    self.send_response(401)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return False
                return True

            def do_POST(self):
                if not self._authorised():
                    return
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                kodi.calls.append((body["method"], body.get("params", {})))
                answer = kodi.answer(body["method"], body.get("params", {}))
                data = json.dumps(dict(answer, id=body["id"], jsonrpc="2.0")).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _image(self, send_body):
                if not self._authorised():
                    return
                inner = urllib.parse.unquote(self.path[len("/image/"):])
                path = urllib.parse.unquote(inner[len("image://"):]) if inner.startswith("image://") else None
                kodi.image_requests.append((self.command, path))
                data = kodi.images.get(path)
                self.send_response(200 if data else 404)
                self.send_header("Content-Length", str(len(data) if data else 0))
                self.end_headers()
                if data and send_body:
                    self.wfile.write(data)

            def do_HEAD(self):
                self._image(False)

            def do_GET(self):
                self._image(True)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def answer(self, method, params):
        if method == self.fail:
            return {"error": {"code": -32100, "message": "Failed to execute method."}}
        if method == "JSONRPC.Ping":
            return {"result": "pong"}
        if method == "Player.GetActivePlayers":
            if not self.playing:
                return {"result": []}
            return {"result": [{"playerid": 0 if self.playing[0] == "audio" else 1, "type": self.playing[0]}]}
        if method == "Player.GetProperties":
            return {"result": {"speed": 1, "percentage": 41.0, "position": 0}}
        if method == "Player.GetItem":
            return {"result": {"item": dict(self.playing[1])}}
        if method == "XBMC.GetInfoLabels":
            return {"result": {label: self.labels.get(label, "") for label in params["labels"]}}
        if method == "VideoLibrary.GetRecentlyAddedEpisodes":
            return {"result": {"episodes": self.episodes, "limits": {"start": 0, "end": len(self.episodes),
                                                                     "total": len(self.episodes)}}}
        return {"error": {"code": -32601, "message": "Method not found."}}

    def methods(self):
        return [method for method, _ in self.calls]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def kodi():
    server = FakeKodi()
    yield server
    server.close()


class Clock:
    def __init__(self, now=1_800_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def make(kodi, tmp_path, clock=None, **kwargs):
    sleeps = []
    sentry = Sentry("127.0.0.1", kodi.port, data_dir=str(tmp_path / "data"), clock=clock or Clock(),
                    sleep=sleeps.append, **kwargs)
    sentry.sleeps = sleeps
    return sentry


def opened(kodi, tmp_path, **kwargs):
    sentry = make(kodi, tmp_path, **kwargs)
    assert sentry.connect()
    sentry.open_window()
    return sentry


def m(*parts):
    return os.path.join(MEDIA, *parts)


# -- formats and parsers --------------------------------------------------------------------------------------

def test_the_extended_file_name_of_an_episode_a_movie_and_a_song():
    tv = parse_extended_filename("1x01 - Human Flesh - Bob's Burgers - Comedy - 1080 - 6 - DTS - None.mkv")
    assert tv == {"content_type": "tvshow", "season": 1, "episode": 1, "episode_title": "Human Flesh",
                  "show_title": "Bob's Burgers", "genre": "Comedy", "resolution": "1080", "audio_channels": "6",
                  "audio_codec": "DTS", "holiday": "None"}
    movie = parse_extended_filename("Alien - R - Science Fiction - 1080 - 6 - DTS-HD - None.mkv")
    assert movie == {"content_type": "movie", "title": "Alien", "mpaa": "R", "genre": "Science Fiction",
                     "resolution": "1080", "audio_channels": "6", "audio_codec": "DTS-HD", "holiday": "None"}
    song = parse_extended_filename(os.path.basename(SONG))
    assert song == {"content_type": "audio", "artist": "Breaking Benjamin", "title": "Tourniquet", "album": "Ember",
                    "genre": "Metal", "year": "2018", "audio_codec": "MP3", "bitrate": "192"}
    # fewer parts: what there is; one part: nothing
    assert parse_extended_filename("2x10 - Title - Show.mkv")["genre"] is None
    assert parse_extended_filename("Just a movie.mkv")["title"] is None


def test_the_title_and_info_text_come_from_the_file_name():
    state = {"item": {"file": EPISODE, "title": "Kodi's title"}, "player_type": "video"}
    meta = apply_extended_filename_metadata(state, {"title": "Kodi's title"})
    assert (meta["title"], meta["custom_info_text"], meta["genre"]) == ("Human Flesh", "Season 1 - Episode 1", "Comedy")
    assert state["item"]["streamdetails"] == {"video": [{"width": 1920, "height": 1080}],
                                              "audio": [{"channels": 6, "codec": "DTS"}]}
    meta = apply_extended_filename_metadata({"item": {"file": MOVIE}, "player_type": "video"}, {"title": "x"})
    assert (meta["title"], meta["custom_info_text"], meta["holiday"]) == ("Elf", "Rating: PG", "Christmas")
    # under two " - ": Kodi's title stays, no info
    assert apply_extended_filename_metadata({"item": {"file": "/a/Elf - 2003.mkv"}}, {"title": "Elf"}) == {"title": "Elf"}


def test_the_label_formats():
    assert cpu_label("CPU0: 10.5% CPU1: 21.0% CPU2: 3.0% CPU3: 5.5%") == "10%"       # 40 / 4, whole
    assert cpu_label("12%") == "0%"                                                    # no "CPUn:" -> 0
    assert fahrenheit("52.0 °C") == 125                                               # 52 * 9/5 + 32 = 125.6
    assert fahrenheit("85 °C") == 85                                                  # 80 and over: taken as F
    assert fahrenheit("113°F") == 113 and fahrenheit("52") == 52                       # no °C: as it is
    assert fahrenheit("") is None and fahrenheit("n/a") is None
    assert temperature_label(125) == "125°F" and temperature_label(None) == "N/A"
    assert speed_label(" 1600.00 MHz ") == "1600.00 MHz" and speed_label("busy") == "BUSY"
    assert speed_label("Unknown") == "Unknown"
    assert memory_percent_label("1518MB", "3797MB") == "39%" and memory_percent_label("1", "0MB") == "0%"
    assert memory_total_label("3797MB") == "3.7 GB" and memory_total_label("512MB") == "512 MB"
    assert date_added_label("2025-10-09 15:30:00") == "Oct 09, 2025"
    assert date_added_label("2025-10-09") == "2025-10-09" and date_added_label("") == "Unknown"
    assert season_episode_label(1, 2) == "S01E02" and season_episode_label(12, 105) == "S12E105"
    assert kodi_version_with_codename("17.6 Git:20171114-a9a7a20") == "17.6 Krypton"
    assert kodi_version_with_codename("21.1 (21.1.0) Git:x") == "21.1 Omega"
    assert kodi_version_with_codename("9.0") == "9.0" and kodi_version_with_codename("") == "Unknown"


def test_image_addresses_are_kodis_image_proxy_quoted_twice():
    base = "http://10.0.0.99:8080/image/"
    assert image_url(base, "nfs://10.0.0.39/a b/folder.jpg") == (
        base + "image%3A%2F%2Fnfs%253A%252F%252F10.0.0.39%252Fa%2520b%252Ffolder.jpg")
    # a season folder's poster is the show folder's folder.jpg; anything else: the file's own folder
    assert folder_jpg_path(EPISODE) == SHOW + "/folder.jpg"
    assert folder_jpg_path("nfs://x/Show/S02/2x01 - a.mkv") == "nfs://x/Show/folder.jpg"
    assert folder_jpg_path(MOVIE) == "nfs://10.0.0.39/mnt/user/MOVIES/Elf (2003)/folder.jpg"


# -- channels and keys ----------------------------------------------------------------------------------------

def test_up_and_down_wrap_back_closes_and_the_number_keys_are_one_off(kodi, tmp_path):
    sentry = opened(kodi, tmp_path)
    assert sentry.view()["channel"] == 1
    for expected in (2, 3, 4, 1):
        assert sentry.key("up") is False
        assert sentry.view()["channel"] == expected
    assert not sentry.key("down") and sentry.view()["channel"] == 4
    assert sentry.view()["CurrentChannel"] == "4" and sentry.view()["channel4"]
    sentry.key("digit1")                    # REMOTE_1 = action 59 -> 59 - 57 = channel 2
    assert sentry.view()["channel"] == 2
    sentry.key("digit0")                    # REMOTE_0 -> channel 1
    assert sentry.view()["channel"] == 1 and sentry.view()["CurrentChannel"] == ""
    sentry.key("digit2")                    # channel 3: "only channels 1 and 2 exist": nothing
    sentry.key("digit9")
    assert sentry.view()["channel"] == 1
    assert sentry.key("back") is True
    assert not sentry.view()["open"]


def test_a_key_never_waits_for_the_network(kodi, tmp_path):
    """The add-on's force_update fetched on Kodi's GUI thread; here the poller does it, woken at once."""
    gate = threading.Event()

    def slow(request, timeout):
        if getattr(request, "data", None) and b"GetInfoLabels" in request.data:
            gate.wait(10)
        import urllib.request
        return urllib.request.urlopen(request, timeout=timeout)

    sentry = Sentry("127.0.0.1", kodi.port, data_dir=str(tmp_path / "data"), opener=slow)
    sentry.start()
    try:
        deadline = time.time() + 10
        while not sentry.view()["open"] and time.time() < deadline:
            time.sleep(0.02)
        assert sentry.view()["open"]
        started = time.time()
        sentry.key("up")                    # channel 2: its fetch is held up at the gate
        assert time.time() - started < 0.2
        assert sentry.view()["channel"] == 2 and sentry.view()["channel2"]
        gate.set()
        deadline = time.time() + 5
        while sentry.view()["cpu"] != "10%" and time.time() < deadline:
            time.sleep(0.02)
        assert sentry.view()["cpu"] == "10%"     # fetched well before channel 1's 2 s or channel 2's 10 s poll
        assert sentry.view()["title"] == "Alpha"
    finally:
        sentry.stop(wait=5)
    assert not sentry.running


def test_a_switch_to_channel_1_clears_the_poster_at_once(kodi, tmp_path):
    kodi.playing = ("video", {"file": EPISODE, "title": "Human Flesh", "label": "Human Flesh"})
    sentry = opened(kodi, tmp_path)
    sentry.key("up")
    sentry._forced()
    assert sentry.view()["poster"] == m("channel2_stats_bg.png")
    sentry.key("down")
    assert sentry.view()["poster"] == ""                     # before the fetch
    sentry._forced()
    assert sentry.view()["poster"] == m("fallback_tvshow.jpg")   # no folder.jpg on the box


# -- channel 1 ------------------------------------------------------------------------------------------------

def test_nothing_playing_is_the_standby_screen(kodi, tmp_path):
    sentry = opened(kodi, tmp_path)
    assert sentry.view()["background"] == m("VIDEO 3RD SCREEN INFO BG.png")    # the XML's texture
    assert sentry.check_for_updates()
    view = sentry.view()
    assert view["background"] == m("STANDBY 3RD SCREEN BG.png")
    assert (view["genre"], view["poster"]) == (m("standby_genre.png"), m("standby_poster.jpg"))
    assert view["number"] == "" and view["album"] == ""                       # standby_channel.png: none
    assert view["title"] == view["info"] == "" and not view["IsMusic"]
    assert view["CurrentChannel"] == "" and not (view["channel2"] or view["channel3"] or view["channel4"])
    assert not view["has_audio"] and not view["status_visible"]


def test_an_episode_playing(kodi, tmp_path):
    kodi.playing = ("video", {"file": EPISODE, "title": "Kodi's title", "label": "Human Flesh"})
    kodi.images[SHOW + "/folder.jpg"] = POSTER
    sentry = opened(kodi, tmp_path)
    assert sentry.check_for_updates()
    view = sentry.view()
    assert view["background"] == m("VIDEO 3RD SCREEN INFO BG.png")
    assert (view["title"], view["info"]) == ("Human Flesh", "Season 1 - Episode 1")
    assert view["genre"] == m("flags", "stations", "television", "Comedy.jpg")   # the .png's JPEG copy
    assert view["number"] == m("flags", "numbers", "television", "Comedy.png")
    assert view["flag_resolution"] == m("flags", "res", "1080.png")
    assert view["flag_channels"] == m("flags", "audio", "6.png")                # no 6ch.png: 6.png
    assert view["flag_codec"] == m("flags", "audio", "dts.png")                 # DTS.png, then lower case
    url = image_url("http://127.0.0.1:%d/image/" % kodi.port, SHOW + "/folder.jpg")
    cached = os.path.join(str(tmp_path / "data"), "cache", "artwork_%s.jpg" % hashlib.md5(url.encode()).hexdigest())
    assert view["poster"] == cached and open(cached, "rb").read() == POSTER
    assert ("HEAD", SHOW + "/folder.jpg") in kodi.image_requests
    assert ("GET", SHOW + "/folder.jpg") in kodi.image_requests
    # Kodi's requests, as the add-on made them
    assert kodi.calls[-3:] == [
        ("Player.GetActivePlayers", {}),
        ("Player.GetProperties", {"playerid": 1, "properties": ["speed", "time", "totaltime", "position",
                                                               "percentage", "currentaudiostream", "subtitleenabled"]}),
        ("Player.GetItem", {"playerid": 1, "properties": ["title", "file", "streamdetails"]})]
    # the cached picture is used as it is: no second download
    requests = len(kodi.image_requests)
    sentry.update_display(sentry.get_current_player_state())
    assert [r for r in kodi.image_requests[requests:] if r[0] == "GET"] == []


def test_a_christmas_movie_and_the_pictures_it_cannot_find(kodi, tmp_path):
    sentry = opened(kodi, tmp_path)
    sentry.key("digit1")
    sentry._forced()                                       # channel 2's pictures first
    kodi.playing = ("video", {"file": MOVIE, "title": "Elf"})
    sentry.key("digit0")
    sentry._forced()
    view = sentry.view()
    assert (view["title"], view["info"]) == ("Elf", "Rating: PG")
    assert view["genre"] == m("flags", "stations", "holiday", "christmas.jpg")
    assert view["number"] == m("flags", "numbers", "holiday", "christmas.png")
    assert view["flag_resolution"] == m("flags", "res", "720.png")
    assert view["flag_channels"] == m("flags", "audio", "2ch.png")
    assert view["flag_codec"] == m("flags", "audio", "ac3.png")
    assert view["poster"] == m("fallback_tvshow.jpg")
    # a movie whose genre has no channel-number picture (and movies have no Bumpers.png): the old one stays
    kodi.playing = ("video", {"file": "nfs://x/MOVIES/Up/Up - PG - Comedy - 4K - 6 - None - None.mkv"})
    sentry.key("digit0")
    sentry._forced()
    view = sentry.view()
    assert view["genre"] == m("flags", "stations", "movies", "Comedy.jpg")
    assert view["number"] == m("flags", "numbers", "movies", "Comedy.png")
    assert view["flag_resolution"] == m("flags", "res", "4k.png") and view["flag_codec"] == ""
    kodi.playing = ("video", {"file": "nfs://x/MOVIES/Odd/Odd - R - Noir - 1080 - 6 - DTS - None.mkv"})
    sentry.key("digit0")
    sentry._forced()
    view = sentry.view()
    assert view["genre"] == ""                                      # no Noir, no movies Bumpers: ''
    assert view["number"] == m("flags", "numbers", "movies", "Comedy.png")   # unchanged
    # no " - " at all: no genre; both pictures stay; the resolution flag defaults to 1080
    kodi.playing = ("video", {"file": "nfs://x/Home Movies/birthday.mkv", "title": "birthday"})
    sentry.key("digit0")
    sentry._forced()
    view = sentry.view()
    assert view["number"] == m("flags", "numbers", "movies", "Comedy.png") and view["genre"] == ""
    assert (view["title"], view["info"]) == ("birthday", "")
    assert view["flag_resolution"] == m("flags", "res", "1080.png")


def test_a_song_with_an_extended_name(kodi, tmp_path):
    kodi.playing = ("audio", {"file": SONG, "title": "Tourniquet"})
    folder = os.path.dirname(SONG)
    kodi.images[folder + "/folder.jpg"] = POSTER
    sentry = opened(kodi, tmp_path)
    sentry.check_for_updates()
    view = sentry.view()
    assert view["IsMusic"] and view["IsExtendedAudio"]
    assert view["background"] == m("MUSIC VIZ 3RD SCREEN BG.png")
    assert view["title"] == view["info"] == "" and view["poster"] == ""
    assert view["album"].startswith(os.path.join(str(tmp_path / "data"), "cache", "artwork_"))
    assert view["genre"] == m("flags", "stations", "music", "Metal.jpg")
    assert view["number"] == m("flags", "numbers", "music", "Metal.png")
    assert view["flag_resolution"] == m("flags", "audio", "192k.png")        # bitrate in the left slot
    assert view["flag_channels"] == m("flags", "audio", "2ch.png")           # no channels: "2"
    assert view["flag_codec"] == m("flags", "audio", "mp3.png")
    # a genre with no picture: the first "common music genre" there is (Pop)
    kodi.playing = ("audio", {"file": SONG.replace(" - Metal - ", " - Polka - ")})
    sentry.update_display(sentry.get_current_player_state())
    assert sentry.view()["genre"] == m("flags", "stations", "music", "Pop.jpg")


def test_change_detection_delayed_looks_and_every_fifteenth_refresh(kodi, tmp_path):
    clock = Clock()
    kodi.playing = ("video", {"file": EPISODE})
    sentry = opened(kodi, tmp_path, clock=clock)
    displays = []
    real = sentry.update_display
    sentry.update_display = lambda state: (displays.append(state and state["item"]["file"]), real(state))

    def check(seconds=2):
        clock.now += seconds
        return sentry.check_for_updates()

    assert check() is True                    # the first look always updates
    assert check() is True                    # and the second: previous_item_id is set only from here on
    assert check() is False
    assert len(displays) == 2
    assert check(0.5) is False                # under channel 1's 2 s: not even asked
    # the looks count from the last change seen (the 2nd check)
    assert check(8) is False and len(displays) == 3           # 10.5 s: the 10 s look
    assert check(14) is False and len(displays) == 3          # 24.5 s
    assert check(6) is False and len(displays) == 4           # 30.5 s: the 30 s look, once
    assert check(2) is False and len(displays) == 4
    # a new file is a change, and looks again 10 s and 30 s later
    kodi.playing = ("video", {"file": MOVIE})
    assert check() is True and len(displays) == 5
    # nothing playing: a change (standby)
    kodi.playing = None
    assert check() is True and displays[-1] is None
    # the 15th check: a full refresh whatever happened
    while sentry.update_counter < 14:
        check()
    count = len(displays)
    assert check() is True and len(displays) == count + 1 and sentry.update_counter == 0
    saved = json.load(open(os.path.join(str(tmp_path / "data"), "viewer_state.json")))
    assert saved["item_id"] == ["file", MOVIE]


def test_a_restored_item_still_counts_as_changed(kodi, tmp_path):
    """viewer_state.json keeps item_id as a JSON list, which never equals the tuple it's compared with."""
    os.makedirs(str(tmp_path / "data"))
    json.dump({"player_id": 1, "player_type": "video", "item_id": ["file", EPISODE]},
              open(os.path.join(str(tmp_path / "data"), "viewer_state.json"), "w"))
    clock = Clock()
    kodi.playing = ("video", {"file": EPISODE})
    sentry = opened(kodi, tmp_path, clock=clock)
    assert sentry.previous_item_id == ["file", EPISODE]
    clock.now += 2
    assert sentry.check_for_updates()
    clock.now += 2
    assert sentry.check_for_updates()
    clock.now += 2
    assert not sentry.check_for_updates()


# -- channels 2, 3, 4 -----------------------------------------------------------------------------------------

def test_channel_2_system(kodi, tmp_path):
    kodi.playing = ("video", {"file": EPISODE})
    sentry = opened(kodi, tmp_path)
    sentry.key("up")
    sentry._forced()
    view = sentry.view()
    assert view["channel2"] and view["CurrentChannel"] == "2"
    assert (view["cpu"], view["temperature"], view["speed"], view["cache"]) == ("10%", "125°F", "1600.00 MHz", "98%")
    assert (view["title"], view["info"]) == ("Alpha", "17.6 Krypton")
    assert (view["poster"], view["genre"], view["number"]) == (
        m("channel2_stats_bg.png"), m("channel2_system.png"), m("channel_2.png"))
    assert view["flag_resolution"] == view["flag_channels"] == view["flag_codec"] == ""   # no flags/system/cpu.png
    asked = [params["labels"] for method, params in kodi.calls if method == "XBMC.GetInfoLabels"]
    assert asked == [viewer.SYSTEM_LABELS, ["System.CPUTemperature"], ["Player.CacheLevel", "Player.Progress"]]
    # nothing playing: no cache level
    kodi.playing = None
    sentry.update_channel_2()
    assert sentry.view()["cache"] == "N/A"
    # no answer: only the property changes
    kodi.fail = "XBMC.GetInfoLabels"
    sentry.update_channel_2()
    assert sentry.view()["cpu"] == "10%" and sentry.sleeps[-3:] == [2, 4, 6]


def test_channel_3_network_and_memory(kodi, tmp_path):
    sentry = opened(kodi, tmp_path)
    sentry.key("up")
    sentry.key("up")
    sentry._forced()
    view = sentry.view()
    assert view["channel3"] and not view["channel2"]
    assert (view["network"], view["ip"], view["memory"], view["memory_total"]) == ("ONLINE", "10.0.0.99", "39%", "3.7 GB")
    assert (view["poster"], view["genre"], view["number"]) == (
        m("channel3_stats_bg.png"), m("channel3_network.png"), m("channel_3.png"))
    kodi.labels["Network.IPAddress"] = ""
    kodi.labels["System.Memory(total)"] = "900MB"
    sentry.update_channel_3()
    view = sentry.view()
    assert (view["network"], view["ip"], view["memory_total"]) == ("OFFLINE", "0.0.0.0", "900 MB")


def test_channel_4_recent_episodes_every_30_seconds(kodi, tmp_path):
    clock = Clock()
    episode = {"title": "Human Flesh", "showtitle": "Bob's Burgers", "season": 1, "episode": 1,
               "dateadded": "2025-10-09 15:30:00", "plot": "Bob...", "file": EPISODE,
               "art": {"tvshow.poster": "image://nfs%3a%2f%2fx%2fposter.jpg/"}, "thumbnail": ""}
    kodi.episodes = [episode, dict(episode, title="Crawl Space", episode=2, file="/x/Other - Show.mkv", art={},
                                   thumbnail="http://127.0.0.1:%d/image/thumb" % kodi.port)]
    sentry = opened(kodi, tmp_path, clock=clock)
    sentry.key("down")
    sentry._forced()
    view = sentry.view()
    assert view["channel4"]
    assert (view["date_added"], view["season_episode"], view["episode_title"], view["plot"]) == (
        "Oct 09, 2025", "S01E01", "Human Flesh", "Bob...")
    assert (view["title"], view["info"]) == ("Bob's Burgers", "Episode 1 of 2")
    assert view["genre"] == m("flags", "stations", "television", "Comedy.jpg")
    assert view["number"] == "" and view["stats"] == m("channel4_stats_bg.png")
    # Kodi's art address wrapped once more (image://image%3A...): the box has no such picture: the fallback
    assert ("GET", "image://nfs%3a%2f%2fx%2fposter.jpg/") in kodi.image_requests
    assert view["poster"] == m("fallback_tvshow.jpg")
    asked = [p for method, p in kodi.calls if method == "VideoLibrary.GetRecentlyAddedEpisodes"]
    assert asked == [{"limits": {"end": 5}, "properties": ["title", "showtitle", "season", "episode", "dateadded",
                                                           "thumbnail", "art", "plot", "file"]}]
    clock.now += 29
    sentry.update_channel_4()
    assert sentry.view()["episode_title"] == "Human Flesh"
    clock.now += 1
    sentry.update_channel_4()
    view = sentry.view()
    assert (view["episode_title"], view["info"], view["season_episode"]) == ("Crawl Space", "Episode 2 of 2", "S01E02")
    assert view["genre"] == ""                              # no genre in the name; channel4_recent.png: none
    clock.now += 30
    sentry.update_channel_4()
    assert sentry.view()["info"] == "Episode 1 of 2"
    # the list is fetched once
    assert len([1 for method, _ in kodi.calls if method == "VideoLibrary.GetRecentlyAddedEpisodes"]) == 1


def test_channel_4_with_no_episodes(kodi, tmp_path):
    sentry = opened(kodi, tmp_path)
    sentry.key("down")
    sentry._forced()
    view = sentry.view()
    assert (view["date_added"], view["season_episode"], view["episode_title"]) == ("NO RECENT", "EPISODES", "FOUND")
    assert view["poster"] == ""


# -- connecting, reconnecting, auth ---------------------------------------------------------------------------

def test_the_connection_check_and_its_dialog(tmp_path):
    import socket
    spare = socket.socket()
    spare.bind(("127.0.0.1", 0))
    port = spare.getsockname()[1]
    spare.close()                                    # nothing listens there: connection refused
    sleeps = []
    sentry = Sentry("127.0.0.1", port, data_dir=str(tmp_path), sleep=sleeps.append)
    assert not sentry.connect()
    assert sleeps == [2, 4, 6, 2] * 3                # each try's three retries, then 2 s before the next try
    heading, message = sentry.dialog()
    assert heading == "Connection Error"
    assert message == ("Could not connect to remote Kodi.\n\nTroubleshooting tips:\n1. Check network connectivity\n"
                       "2. Ensure JSON-RPC is enabled on remote Kodi\n3. Verify IP and port settings")
    assert sentry.dialog() is None
    assert sentry.notifications() == [("Paragon Sentry", "Connecting to remote Kodi...", 3)]
    assert sentry.view()["state"] == "failed" and not sentry.view()["open"]


def test_no_address_is_a_notification(tmp_path):
    sentry = Sentry("", 8080, data_dir=str(tmp_path))
    sentry.start()
    sentry._thread.join(5)
    assert sentry.notifications() == [("Paragon Sentry", "Remote Kodi IP not configured. Please check settings.", 5)]
    assert not sentry.view()["open"]


def test_basic_auth_only_with_both_name_and_password(tmp_path):
    kodi = FakeKodi(auth="Basic " + base64.b64encode(b"kodi:secret").decode())
    try:
        assert not make(kodi, tmp_path, username="kodi").connect()
        assert set(kodi.headers) == {None}
        sentry = make(kodi, tmp_path, username="kodi", password="secret")
        assert sentry.connect()
        assert kodi.headers[-1] == "Basic a29kaTpzZWNyZXQ="
    finally:
        kodi.close()


def test_errors_bring_reconnect_notifications(kodi, tmp_path):
    broken = [True]

    def opener(request, timeout):
        if broken[0]:
            raise ConnectionResetError("reset by peer")     # not a URLError: execute_json_rpc lets it through
        import urllib.request
        return urllib.request.urlopen(request, timeout=timeout)

    sentry = make(kodi, tmp_path, opener=opener)
    sentry.open_window()
    for _ in range(4):
        assert sentry.poll_once() == 2                       # an error a turn: counted, the usual pause
    assert sentry.notifications() == []
    # the 5th: a notification, a minute, a ping; the box is back by then
    sentry._sleep_fn = lambda seconds: (sentry.sleeps.append(seconds), broken.__setitem__(0, False))
    assert sentry.poll_once() == 0                           # reconnected: round again at once
    assert sentry.sleeps == [60]
    assert sentry.notifications() == [("Paragon Sentry", "Reconnecting to remote Kodi... Attempt 1", 3),
                                      ("Paragon Sentry", "Reconnected to remote Kodi", 3)]

    # never back: ten reconnects (a minute more each time, at most five), then the standby screen and 5 min
    broken[0] = True
    sentry = make(kodi, tmp_path / "again", opener=opener)
    sentry.open_window()
    for _ in range(5 * 11):
        sentry.poll_once()
    assert sentry.sleeps == [min(60 * n, 300) for n in range(1, 11)] + [300]
    notes = sentry.notifications()
    assert len(notes) == 11
    assert notes[-2] == ("Paragon Sentry", "Reconnecting to remote Kodi... Attempt 10", 3)
    assert notes[-1] == ("Paragon Sentry", "Connection failed. Displaying standby screen.", 5)
    assert sentry.view()["background"] == m("STANDBY 3RD SCREEN BG.png")
    assert sentry._reconnect_attempts == 0


# -- the image cache ------------------------------------------------------------------------------------------

def test_the_image_cache_keeps_100_files_and_50_mb(kodi, tmp_path):
    sentry = make(kodi, tmp_path)
    cache = sentry.cache_dir
    for n in range(103):
        path = os.path.join(cache, "artwork_%03d.jpg" % n)
        open(path, "wb").write(b"x")
        os.utime(path, (1000 + n, 1000 + n))
    sentry.cleanup_cache()
    names = sorted(os.listdir(cache))
    assert len(names) == 100 and names[0] == "artwork_003.jpg"
    for name in names:
        os.remove(os.path.join(cache, name))
    for n, size in enumerate((30, 15, 10, 1)):
        with open(os.path.join(cache, "big_%d.jpg" % n), "wb") as handle:
            handle.truncate(size * 1024 * 1024)
    sentry.cleanup_cache()                               # 56 MB: the largest goes (26 MB left)
    assert sorted(os.listdir(cache)) == ["big_1.jpg", "big_2.jpg", "big_3.jpg"]


# -- the window, drawn ----------------------------------------------------------------------------------------

RENDER = r'''
import json, os, sys, time
sys.path.insert(0, ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import QUrl, QEventLoop, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView, QQuickItem
from pr7tv.ui.fonts import load_font, metrics

app = QGuiApplication([])
font_file, family = load_font()
view = QQuickView()
view.rootContext().setContextProperty("kodiFont", metrics(font_file))
view.setSource(QUrl.fromLocalFile(os.path.join(ROOT, "pr7tv", "ui", "qml", "Sentry.qml")))
if view.status() != QQuickView.Status.Ready:
    print("QML ERRORS", [e.toString() for e in view.errors()]); sys.exit(1)
view.resize(1920, 1080)
view.show()
root = view.rootObject()
root.setProperty("fontFamily", family)
root.setProperty("media", QUrl.fromLocalFile(os.path.join(ROOT, "pr7tv", "ui", "media") + "/").toString())

def settle(seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)

def loading():                     # Image.Loading (the enum doesn't convert to Python: asked in QML)
    from PySide6.QtQml import QQmlExpression
    return [i.objectName() for i in root.findChildren(QQuickItem) if i.metaObject().indexOfProperty("sourceSize") >= 0
            and QQmlExpression(view.rootContext(), i, "status === Image.Loading").evaluate()[0]]

out = {}
for name, state in json.load(open(VIEWS)).items():
    root.setProperty("view", state)
    settle()
    end = time.time() + 20
    while loading() and time.time() < end:
        settle(0.1)
    settle(0.2)
    image = view.grabWindow()
    image.save(os.path.join(SHOTS, "sentry-%s.png" % name))
    boxes = {}
    for item in root.findChildren(QQuickItem):
        if item.objectName() and item.isVisible():
            rect = item.mapRectToScene(item.boundingRect())
            boxes[item.objectName()] = [round(rect.x()), round(rect.y()), round(rect.width()), round(rect.height())]
    out[name] = boxes
print("BOXES" + json.dumps(out))
'''


def test_the_window_draws_channel_1_playing_and_channel_2(kodi, tmp_path):
    pytest.importorskip("PySide6.QtQuick")
    kodi.playing = ("video", {"file": EPISODE, "title": "Human Flesh"})
    kodi.images[SHOW + "/folder.jpg"] = POSTER
    sentry = opened(kodi, tmp_path)
    sentry.check_for_updates()
    views = {"channel-1": sentry.view()}
    sentry.key("up")
    sentry._forced()
    views["channel-2"] = sentry.view()
    sentry.key("up")
    sentry._forced()
    views["channel-3"] = sentry.view()
    kodi.playing = None
    sentry.key("digit0")
    sentry._forced()
    views["standby"] = sentry.view()
    path = str(tmp_path / "views.json")
    json.dump(views, open(path, "w"))
    os.makedirs(SHOTS, exist_ok=True)
    code = RENDER.replace("ROOT", repr(ROOT)).replace("VIEWS", repr(path)).replace("SHOTS", repr(SHOTS))
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180, env=env)
    assert run.returncode == 0, run.stdout + run.stderr
    assert ".qml" not in run.stderr, run.stderr            # no QML warnings
    boxes = json.loads(run.stdout.split("BOXES", 1)[1])

    def near(box, x, y, width, height):         # 720p numbers, on the 1920x1080 screen within a pixel
        return all(abs(a - b * 1.5) <= 1 for a, b in zip(box, (x, y, width, height)))

    one, two = boxes["channel-1"], boxes["channel-2"]
    # turned controls lie on their side about their own centre: the poster (584, -21) 517 x 776, centre
    # (842.5, 367), becomes 776 x 517 at (454.5, 108.5); the genre art (-102, 200) 590 x 332 -> (27, 71) 332 x 590
    assert near(one["poster"], 454.5, 108.5, 776, 517), one["poster"]
    assert near(one["genre"], 27, 71, 332, 590), one["genre"]
    assert near(one["flagCodec"], 355 + 60 - 152.5, 97 + 152.5 - 60, 305, 120), one["flagCodec"]
    # the title / info group turns about (556, 491): the title's centre (676.5, 1046) goes to (1111, 370.5),
    # in the frame's column right of the poster
    assert near(one["title"], 1111 - 15, 370.5 - 247.5, 30, 495), one["title"]
    assert near(one["info"], 1171.5 - 7.5, 364 - 525, 15, 1050), one["info"]
    assert "cpu" not in one and "channel2" not in one and "album" not in one
    assert near(two["cpu"], 505, 150, 50, 300) and "dateAdded" not in two, two["cpu"]

    from PySide6.QtGui import QImage
    shot = QImage(os.path.join(SHOTS, "sentry-channel-1.png"))
    assert (shot.width(), shot.height()) == (1920, 1080)
    # the test poster (red top, blue bottom) turned anticlockwise: red on the left, blue on the right (both a
    # little darker through the frame's window)
    middle = int(367 * 1.5)
    left, right = shot.pixelColor(int(560 * 1.5), middle), shot.pixelColor(int(1000 * 1.5), middle)
    assert left.red() > 120 and left.red() > 3 * left.blue(), left.name()
    assert right.blue() > 120 and right.blue() > 3 * right.red(), right.name()
    for name in ("channel-2", "channel-3", "standby"):
        assert os.path.getsize(os.path.join(SHOTS, "sentry-%s.png" % name)) > 50000
