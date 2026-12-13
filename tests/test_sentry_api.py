"""The Kodi web API a PR7-TV box serves for Paragon Sentry on another box (pr7tv/sentry/api.py)."""

import json
import os
import urllib.error
import urllib.parse
import urllib.request

from pr7tv.engine.library import EPISODES, MOVIES, LibraryItem
from pr7tv.sentry import api as sentry_api


def _rpc(port, method, params=None):
    body = json.dumps({"jsonrpc": "2.0", "method": method, "params": params or {}, "id": 1}).encode()
    request = urllib.request.Request("http://127.0.0.1:%d/jsonrpc" % port, data=body,
                                     headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(request, timeout=5).read().decode())


def _kodi_image_url(port, path, twice=False):
    """As Sentry makes them: /image/ + quote("image://" + quote(path)), and again for ch4's art."""
    inner = "image://" + urllib.parse.quote(path, safe="")
    if twice:
        inner = "image://" + urllib.parse.quote(inner + "/", safe="")
    return "http://127.0.0.1:%d/image/%s" % (port, urllib.parse.quote(inner, safe=""))


def _setup(tmp_path):
    media = tmp_path / "media"
    show = media / "TELEVISION" / "Show One"
    (show / "Season 1").mkdir(parents=True)
    episode = show / "Season 1" / "1x01 - Pilot - Show One - Comedy - 1080 - 6 - DTS - None.mkv"
    episode.write_bytes(b"")
    (show / "folder.jpg").write_bytes(b"\xff\xd8poster")
    (show / "poster.jpg").write_bytes(b"\xff\xd8poster")
    (show / "tvshow.nfo").write_text("<tvshow/>")
    secret = tmp_path / "elsewhere" / "secret.jpg"
    secret.parent.mkdir()
    secret.write_bytes(b"no")
    recorded = "nfs://10.0.0.39/mnt/user/TELEVISION/Show One/Season 1/" + episode.name
    items = [LibraryItem(kind=EPISODES, file=recorded, title="Pilot", showtitle="Show One", season=1, episode=1,
                         plot="It begins."),
             LibraryItem(kind=MOVIES, file="nfs://10.0.0.39/mnt/user/MOVIES/Alien.mkv", title="Alien")]
    local = lambda path: str(media / path.split("/mnt/user/", 1)[1]) if "/mnt/user/" in path else None  # noqa: E731
    api = sentry_api.KodiApi(library_items=lambda: items, local_path=local,
                             added=lambda: {recorded: "2026-12-10 20:15:00"}, roots=[str(media)],
                             version="PR7-TV-0.0.93", name="office", cpu=lambda: "CPU0: 12% CPU1: 8%")
    return api, recorded, show, secret


def test_sentrys_questions_answered_as_kodi_did(tmp_path):
    api, recorded, show, secret = _setup(tmp_path)
    server = sentry_api.serve(api, port=0, host="127.0.0.1")
    port = server.server_address[1]
    try:
        assert _rpc(port, "JSONRPC.Ping")["result"] == "pong"
        assert _rpc(port, "Player.GetActivePlayers")["result"] == []                 # nothing playing
        api.set_playing({"type": "video", "file": recorded, "title": "Pilot", "position": 600, "duration": 1300,
                         "cache": 87})
        assert _rpc(port, "Player.GetActivePlayers")["result"] == [
            {"playerid": 1, "playertype": "internal", "type": "video"}]
        item = _rpc(port, "Player.GetItem", {"playerid": 1, "properties": ["title", "file", "streamdetails"]})
        assert item["result"]["item"]["file"] == recorded and item["result"]["item"]["title"] == "Pilot"
        properties = _rpc(port, "Player.GetProperties", {"playerid": 1, "properties": ["speed", "time", "totaltime",
                                                                                         "percentage"]})["result"]
        assert properties["speed"] == 1 and properties["time"]["minutes"] == 10 and properties["percentage"] == 46.15
        labels = _rpc(port, "XBMC.GetInfoLabels", {"labels": [
            "System.CPUUsage", "System.CoreUsage(0)", "System.Memory(used)", "System.Memory(total)",
            "System.FriendlyName", "System.BuildVersion", "Player.CacheLevel", "System.ScreenResolution"]})["result"]
        assert labels["System.CPUUsage"] == "CPU0: 12% CPU1: 8%" and labels["System.CoreUsage(0)"] == "12"
        assert labels["System.Memory(total)"].endswith("MB") and labels["System.FriendlyName"] == "office"
        assert labels["System.BuildVersion"] == "PR7-TV-0.0.93" and labels["Player.CacheLevel"] == "87"
        recent = _rpc(port, "VideoLibrary.GetRecentlyAddedEpisodes", {"limits": {"end": 5}, "properties": [
            "title", "showtitle", "season", "episode", "dateadded", "art"]})["result"]
        episode = recent["episodes"][0]
        assert (episode["showtitle"], episode["season"], episode["episode"], episode["dateadded"]) == \
            ("Show One", 1, 1, "2026-12-10 20:15:00")
        assert episode["art"]["tvshow.poster"].startswith("image://")
        assert _rpc(port, "VideoLibrary.GetMovies", {"limits": {"end": 0}})["result"]["limits"]["total"] == 1
        assert _rpc(port, "Nope.Nothing")["error"]["message"] == "Method not found."
        # pictures: the recorded show folder's folder.jpg, as Sentry asks (HEAD, then GET); ch4's art wrapped twice
        folder = recorded.rsplit("/", 2)[0] + "/folder.jpg"
        head = urllib.request.urlopen(urllib.request.Request(_kodi_image_url(port, folder), method="HEAD"), timeout=5)
        assert head.status == 200 and head.headers["Content-Type"] == "image/jpeg"
        assert urllib.request.urlopen(_kodi_image_url(port, folder), timeout=5).read() == b"\xff\xd8poster"
        nested = episode["art"]["tvshow.poster"]
        assert urllib.request.urlopen(_kodi_image_url(port, nested), timeout=5).read() == b"\xff\xd8poster"
        for refused in (str(secret), recorded):                                     # outside the media / not a picture
            try:
                urllib.request.urlopen(_kodi_image_url(port, refused), timeout=5)
                raise AssertionError("served %s" % refused)
            except urllib.error.HTTPError as error:
                assert error.code == 404
    finally:
        server.shutdown()
        server.server_close()


def test_image_paths_unwrapped_however_often_wrapped():
    path = "nfs://10.0.0.39/mnt/user/TELEVISION/A Show/folder.jpg"
    once = urllib.parse.quote("image://" + urllib.parse.quote(path, safe=""), safe="")
    assert sentry_api.unwrap_image(once) == path
    twice = urllib.parse.quote("image://" + urllib.parse.quote("image://" + urllib.parse.quote(path, safe="") + "/",
                                                               safe=""), safe="")
    assert sentry_api.unwrap_image(twice) == path
    assert sentry_api.cpu_usage(sample=0, read=lambda p: "cpu0 1 0 1 8 0\ncpu1 1 1 1 7 0\n" if "stat" in p else "",
                                sleep=lambda s: None) == "CPU0: 0% CPU1: 0%"


def test_what_the_app_says_it_plays(tmp_path):
    """App.sentry_playing: the recorded file playing with its title and length; nothing with the television off."""
    import subprocess
    import sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = r'''
import os, sys, json
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from test_nfo import _episode
from pr7tv.ui.app import App
media = os.path.join(TMP, "media")
_episode(media, "Show 1", 1, 1, "Ep 1", seconds=1300, genre="Comedy")
data = os.path.join(TMP, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Comedy"})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
json.dump({"video": [{"local": media, "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}]},
          open(os.path.join(data, "pr7tv.json"), "w"))
qt = QGuiApplication([])
app = App(data, windowed=True, schedule=False)
app.station.scan()
assert app.sentry_playing() is None
app.turn_on(); app.redraw()
playing = app.sentry_playing()
assert playing["type"] == "video" and playing["file"].startswith("nfs://10.0.0.39/mnt/user/TELEVISION/")
assert playing["title"] == "Ep 1" and playing["duration"] == 1300 and not playing["paused"], playing
app.station.turn_off()
assert app.sentry_playing() is None
print("PLAYING OK")
'''.replace("ROOT", repr(root)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "PLAYING OK" in run.stdout, run.stdout[-2000:] + run.stderr[-4000:]


def test_sentry_on_one_box_watching_another(tmp_path):
    """End to end: a PR7-TV box serves Kodi's API (sentry.api) playing an episode; another, in Paragon Add-ons, switches
    Paragon Sentry on (its settings: the first box's address and port): it connects, opens on channel 1 with the
    episode's title, Down goes round to channel 4, Back closes it; switched on, it isn't opened again at once."""
    import subprocess
    import sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = r'''
import os, sys, json, time
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from pr7tv.engine.library import EPISODES, LibraryItem
from pr7tv.paragonhome.kodi import write_settings
from pr7tv.sentry import api as sentry_api
from pr7tv.ui.app import App
media = os.path.join(TMP, "media", "TELEVISION", "Show One", "Season 1"); os.makedirs(media)
name = "1x01 - Pilot - Show One - Comedy - 1080 - 6 - DTS - None.mkv"
open(os.path.join(media, name), "wb").close()
recorded = "nfs://10.0.0.39/mnt/user/TELEVISION/Show One/Season 1/" + name
watched = sentry_api.KodiApi(library_items=lambda: [LibraryItem(kind=EPISODES, file=recorded, title="Pilot",
                                                                 showtitle="Show One", season=1, episode=1)],
                             version="PR7-TV-0.0.93", name="office", cpu=lambda: "CPU0: 10%")
watched.set_playing({"type": "video", "file": recorded, "title": "Pilot", "position": 60, "duration": 1300})
server = sentry_api.serve(watched, port=0, host="127.0.0.1")
data = os.path.join(TMP, "userdata", "addon_data", "script.paragontv"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
write_settings(os.path.join(TMP, "userdata", "addon_data", "script.paragonsentry", "settings.xml"),
               {"remote_kodi_ip": "127.0.0.1", "remote_kodi_port": str(server.server_address[1])})
clock = [1_800_000_000.0]
qt = QGuiApplication([])
app = App(data, windowed=True, clock=lambda: clock[0], schedule=False)
def pump(seconds, until=lambda: False):
    end = time.time() + seconds
    while time.time() < end and not until():
        app.redraw(); qt.processEvents(); time.sleep(0.02)
pump(0.2)
assert not app.sentry_on and app.sentry is None
app.home_select = app.home_select
app.addons_window = __import__("pr7tv.ui.paragonaddons", fromlist=["x"]).ParagonAddons()
for _ in range(4):
    app.key(Qt.Key.Key_Down, "")                                   # to Paragon Sentry's switch
app.key(Qt.Key.Key_Return, "")
assert app.sentry_on and app.sentry is not None
shown = lambda: app._shown.get("sentry") or {}
pump(20, lambda: shown() and shown().get("open") and shown().get("title"))
view = shown()
assert view["open"] and view["channel"] == 1 and view["title"] == "Pilot", view
app.key(Qt.Key.Key_Down, "")                                       # 1 -> 4 (round)
pump(3, lambda: shown().get("channel") == 4)
assert shown()["channel"] == 4, shown()
app.key(Qt.Key.Key_Back, "")
pump(1)
assert app.sentry is None and not shown().get("open")
assert app.addons_window is not None                              # back in Paragon Add-ons, where it was switched on
app.key(Qt.Key.Key_Back, "")                                      # out to the home screen
clock[0] += 30; pump(0.3)
assert app.sentry is None                                         # not again yet: 90 s after it closed
clock[0] += 61; pump(0.5)
assert app.sentry is not None                                     # and then, as its service did
app.close_sentry()
server.shutdown()
print("SENTRY OK")
'''.replace("ROOT", repr(root)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180)
    assert "SENTRY OK" in run.stdout, run.stdout[-2000:] + run.stderr[-5000:]


def test_a_box_set_to_boot_into_sentry_shows_sentry_only(tmp_path):
    """Sentry's "Boot into Paragon Sentry": the box starts with the television off and Sentry up, the day plan does
    nothing, Paragon TV won't start (a notice says why), Back leaves Sentry for the home screen and it's back 30 s
    later; turned off in its settings, the box is a Paragon TV box again; turned on with the television on, it goes off."""
    import subprocess
    import sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = r'''
import os, sys, time
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from pr7tv.paragonhome.kodi import write_settings
from pr7tv.sentry import api as sentry_api
from pr7tv.ui.app import App
watched = sentry_api.KodiApi(library_items=lambda: [], version="PR7-TV-0.0.95", name="office")
server = sentry_api.serve(watched, port=0, host="127.0.0.1")
data = os.path.join(TMP, "userdata", "addon_data", "script.paragontv"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
sentry_settings = os.path.join(TMP, "userdata", "addon_data", "script.paragonsentry", "settings.xml")
write_settings(sentry_settings, {"remote_kodi_ip": "127.0.0.1", "remote_kodi_port": str(server.server_address[1]),
                                 "pr7tv_boot": "true"})
clock = [1_800_000_000.0]
qt = QGuiApplication([])
app = App(data, windowed=True, clock=lambda: clock[0], schedule=True)
def pump(seconds, until=lambda: False):
    end = time.time() + seconds
    while time.time() < end and not until():
        app.redraw(); qt.processEvents(); time.sleep(0.02)
assert app.sentry_only and not app.plan_has_it_on()              # main() starts it off
due = []
app.station.scheduler.due = lambda now: due.append(now) or []
app.schedule_tick()
assert due == []                                                  # the day plan isn't even asked
pump(0.3)
assert app.sentry is not None                                     # up at the start, though not switched on in Add-ons
notes = []
app.notify = lambda message, **kwargs: notes.append(message)
assert app.turn_on() is False and not app.station.on and "Sentry only" in notes[0]
shown = lambda: app._shown.get("sentry") or {}
pump(10, lambda: shown().get("open"))
app.key(Qt.Key.Key_Back, "")
pump(0.5)
assert app.sentry is None
clock[0] += 31; pump(0.5)
assert app.sentry is not None                                     # back by itself
app.close_sentry()
app.set_sentry_only(False)
clock[0] += 31; pump(0.3)
assert app.sentry is None                                         # an ordinary box again (not switched on)
off = []
type(app.station).on = property(lambda station: True); app.station.turn_off = lambda: off.append(1)
app.set_sentry_only(True)                                         # on while the television's on: off
assert off == [1] and app.sentry_only
server.shutdown()
print("SENTRY ONLY OK")
'''.replace("ROOT", repr(root)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180)
    assert "SENTRY ONLY OK" in run.stdout, run.stdout[-2000:] + run.stderr[-5000:]


def test_paragon_home_switched_off_and_on_in_paragon_add_ons(tmp_path):
    """Paragon Add-ons' Paragon Home switch: off, the running Paragon Home stops and the box won't start it again
    (a marker beside its settings, which stay); its Configure says it's off; on, it runs again."""
    import subprocess
    import sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = r'''
import os, sys
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from pr7tv.paragonhome.kodi import write_settings
from pr7tv.ui import paragon_home
from pr7tv.ui.app import App
from pr7tv.ui.paragonaddons import ParagonAddons
storage = os.path.join(TMP, "storage")
data = os.path.join(TMP, "userdata", "addon_data", "script.paragontv"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
home = os.path.join(storage, ".kodi", "userdata", "addon_data", "script.paragon.home", "settings.xml")
write_settings(home, {"remote_enabled": "true"})
started, stopped = [], []
class FakeLink:
    def __init__(self, app, storage="/storage"):
        started.append(storage)
    def stop(self):
        stopped.append(1)
    def tick(self):
        pass
paragon_home.Link = FakeLink
qt = QGuiApplication([])
app = App(data, windowed=True, schedule=False, paragon_home=True)
app.home_storage = storage
notes = []
app.notify = lambda message, **kwargs: notes.append(message)
assert started == ["/storage"] and paragon_home.configured(storage) and not paragon_home.switched_off(storage)
app.addons_window = ParagonAddons(app._addons_on())
for _ in range(6):
    app.key(Qt.Key.Key_Down, "")                                   # to Paragon Home's switch
assert app.addons_window.view()["rows"][6]["on"] and app.addons_window.view()["rows"][6]["focused"]
app.key(Qt.Key.Key_Return, "")
assert stopped == [1] and app.paragon_home is None and paragon_home.switched_off(storage)
assert not app.addons_window.view()["rows"][6]["on"] and os.path.isfile(home)     # its settings kept
app.key(Qt.Key.Key_Down, ""); app.key(Qt.Key.Key_Return, "")      # its Configure
assert app.settings_window is None and "off on this box" in notes[-1]
app.key(Qt.Key.Key_Up, ""); app.key(Qt.Key.Key_Return, "")        # on again
assert started == ["/storage", storage] and app.paragon_home is not None and not paragon_home.switched_off(storage)
print("HOME SWITCH OK")
'''.replace("ROOT", repr(root)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180)
    assert "HOME SWITCH OK" in run.stdout, run.stdout[-2000:] + run.stderr[-5000:]


def test_a_new_box_copied_from_the_master_runs_paragon_home_as_its_satellite(tmp_path):
    """The owner's Pi (2026-12-13) copied the master's Paragon Home in its first setup and ran its schedules a
    second time. Copied, it's a satellite of the box it came from (or of that box's master), lighting off."""
    from pr7tv.paragonhome.kodi import read_settings, write_settings
    from pr7tv.system.paragonhome_setup import make_satellite
    settings = tmp_path / ".kodi" / "userdata" / "addon_data" / "script.paragon.home" / "settings.xml"
    assert make_satellite("10.0.0.99", str(tmp_path)) is None                 # no Paragon Home copied: nothing
    write_settings(str(settings), {"playback_sync": "true", "remote_enabled": "true", "satellite_mode": "false"})
    assert "10.0.0.99" in make_satellite("10.0.0.99", str(tmp_path))
    values = read_settings(str(settings))
    assert (values["satellite_mode"], values["master_ip"], values["playback_sync"], values["remote_enabled"]) == \
        ("true", "10.0.0.99", "false", "true")
    assert "10.0.0.99" in make_satellite("10.0.0.35", str(tmp_path))           # copied from a satellite: its master
