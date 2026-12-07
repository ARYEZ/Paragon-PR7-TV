"""Paragon Home on PR7-TV (pr7tv/paragonhome, ui/paragon_home.py): the owner's add-on, unchanged, outside Kodi."""

import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import time

import pytest

from pr7tv.paragonhome import ADDON, kodi
from pr7tv.paragonhome.bridge import Client, Server
from pr7tv.ui.paragon_home import kodi_volume_to_mpv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_add_on_is_carried_unchanged():
    assert os.path.isfile(os.path.join(ADDON, "service.py"))
    assert os.path.isfile(os.path.join(ADDON, "resources", "lib", "remote.py"))
    assert not os.path.exists(os.path.join(ADDON, "tests"))
    pin = open(os.path.join(ROOT, "pr7tv", "paragonhome", "PIN")).read().strip()
    assert len(pin) == 40


def test_kodis_modules_stood_in(tmp_path):
    storage, ptv = tmp_path / "storage", tmp_path / "ptv"
    profile = storage / ".kodi/userdata/addon_data/script.paragon.home"
    profile.mkdir(parents=True)
    ptv.mkdir()
    (profile / "settings.xml").write_text('<settings version="2"><setting id="remote_port">9000</setting></settings>')
    (ptv / "settings.xml").write_text('<settings><setting id="ChannelLogoFolder" value="/x" /></settings>')
    asked = []

    class Bridge:
        def call(self, op, **fields):
            asked.append((op, fields))
            if op == "rpc" and fields["method"] == "Nope":
                raise OSError("Nope isn't available")
            return {"property": "7", "player": None}.get(op, "OK")

    stop = threading.Event()
    modules, deliver = kodi.build(Bridge(), str(storage), ADDON, str(ptv), stop)
    xbmc, xbmcaddon, xbmcgui = modules["xbmc"], modules["xbmcaddon"], modules["xbmcgui"]
    addon = xbmcaddon.Addon()
    assert addon.getSetting("remote_port") == "9000"                       # the box's
    assert addon.getSetting("remote_enabled") == "false"                   # the add-on's default
    addon.setSetting("remote_pin", "418302")
    assert xbmcaddon.Addon().getSetting("remote_pin") == "418302"
    assert xbmcaddon.Addon("script.paragontv").getSetting("ChannelLogoFolder") == "/x"
    with pytest.raises(RuntimeError):
        xbmcaddon.Addon("script.not.here")
    assert xbmc.translatePath("special://profile/addon_data/script.paragon.home/x.json") == str(profile / "x.json")
    assert xbmc.translatePath("special://profile/addon_data/script.paragontv/settings2.xml") == str(ptv / "settings2.xml")
    assert xbmc.translatePath("special://home/addons/script.paragon.home/resources") == ADDON + "/resources"
    assert xbmcgui.Window(10000).getProperty("PTV.Remote.Channel") == "7"
    assert json.loads(xbmc.executeJSONRPC('{"jsonrpc":"2.0","id":3,"method":"Nope"}'))["error"]["message"] == \
        "Nope isn't available"
    assert json.loads(xbmc.executeJSONRPC('{"jsonrpc":"2.0","id":3,"method":"Input.Up"}'))["result"] == "OK"
    with pytest.raises(RuntimeError):
        xbmc.Player().getPlayingFile()                                     # nothing playing, as Kodi raises
    heard = []

    class Lights(xbmc.Player):
        def onPlayBackPaused(self):
            heard.append("paused")

    lights = Lights()
    deliver({"event": "playback", "what": "paused"})
    assert heard == ["paused"] and lights
    monitor = xbmc.Monitor()
    assert not monitor.waitForAbort(0.01)
    stop.set()
    assert monitor.abortRequested()


def test_the_bridge_answers_on_the_apps_thread(tmp_path):
    path = str(tmp_path / "b.sock")
    server = Server(path, lambda request: {"echo": request["op"]} if request["op"] != "bad" else 1 / 0)
    client = Client(path)
    answers = []
    worker = threading.Thread(target=lambda: answers.append(client.call("hello")))
    worker.start()
    for _ in range(50):
        server.serve_pending()
        if answers:
            break
        time.sleep(0.05)
    worker.join(5)
    assert answers == [{"echo": "hello"}]
    failed = []

    def bad():
        try:
            client.call("bad")
        except OSError as error:
            failed.append(str(error))

    worker = threading.Thread(target=bad)
    worker.start()
    for _ in range(50):
        server.serve_pending()
        if failed:
            break
        time.sleep(0.05)
    assert failed == ["division by zero"]
    server.close()


def test_kodis_volume_in_mpvs_terms():
    assert kodi_volume_to_mpv(100) == 100 and kodi_volume_to_mpv(0) == 0
    assert abs(kodi_volume_to_mpv(50) - 31.62) < 0.1                       # -30 dB


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_the_web_remote_drives_the_television(tmp_path):
    """The owner's web remote, signed in with its PIN, changes the channel, pauses and sets the volume on PR7-TV."""
    pytest.importorskip("PySide6.QtQuick")
    port = _free_port()
    code = r'''
import os, sys, json, time, subprocess, http.client
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from test_nfo import _episode
from pr7tv.ui.app import App
from pr7tv.ui.paragon_home import Link
media = os.path.join(TMP, "media")
for n in range(1, 4):
    _episode(media, "Show %d" % n, 1, n, "Ep %d" % n, seconds=600, genre="Comedy")
data = os.path.join(TMP, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Comedy",
                                                          "Channel_2_type": "3", "Channel_2_1": "Comedy"})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
json.dump({"video": [{"local": media, "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}]},
          open(os.path.join(data, "pr7tv.json"), "w"))
storage = os.path.join(TMP, "storage")
profile = os.path.join(storage, ".kodi/userdata/addon_data/script.paragon.home"); os.makedirs(profile)
open(os.path.join(profile, "settings.xml"), "w").write(
    '<settings><setting id="remote_enabled" value="true" /><setting id="remote_port" value="PORT" />'
    '<setting id="remote_pin" value="418302" /><setting id="startup_delay" value="0" /></settings>')
qt = QGuiApplication([])
app = App(data, windowed=True, schedule=False)
app.station.scan()
app.turn_on()
link = Link(app, storage=storage, socket_path=os.path.join(TMP, "ph.sock"), spawn=False)
app.paragon_home = link
runner = subprocess.Popen([sys.executable, "-m", "pr7tv.paragonhome.runner", "--socket", link.socket_path,
                           "--storage", storage, "--ptv-data", data], env=dict(os.environ, PYTHONPATH=ROOT))

def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.redraw(); qt.processEvents(); time.sleep(0.02)

def post(path, body, cookie=None):
    import threading
    result = {}
    def go():
        c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=20)
        h = {"X-Paragon-Remote": "1", "Content-Type": "application/json"}
        if cookie: h["Cookie"] = cookie
        c.request("POST", path, json.dumps(body), h)
        r = c.getresponse(); result["data"] = json.loads(r.read().decode()); result["cookie"] = r.getheader("Set-Cookie")
    t = threading.Thread(target=go); t.start()
    while t.is_alive():
        pump(0.05)
    return result

try:
    for _ in range(200):
        pump(0.05)
        try:
            http.client.HTTPConnection("127.0.0.1", PORT, timeout=1).request("GET", "/"); break
        except OSError:
            pass
    login = post("/api/login", {"pin": "418302"})
    assert login["data"]["ok"], login
    cookie = login["cookie"].split(";")[0]
    tv = app.station.tv
    start = tv.current
    pump(2.5)                                    # Paragon TV ignores keys for 2 s after the television came on
    answer = post("/api/action", {"action": "tv.channelup"}, cookie)
    pump(2.5)                                    # Paragon TV's 2 s lock after a change
    assert answer["data"]["ok"] and tv.current != start, (answer, tv.current)
    post("/api/action", {"action": "tv.press", "button": "playpause"}, cookie)
    pump(0.3)
    assert app.player.is_paused()
    post("/api/action", {"action": "tv.press", "button": "playpause"}, cookie)
    pump(0.3)
    assert not app.player.is_paused()
    post("/api/action", {"action": "tv.press", "button": "volumedown"}, cookie)
    pump(0.3)
    assert app.player.kodi_volume == 98, app.player.kodi_volume
    pump(0.3)
    assert link.property("PTV.Remote.Channel") == str(tv.current)
    link.snapshot_at = 0                         # due again (every 10 s)
    pump(0.1)
    assert os.path.exists(os.path.join(data, "webremote_now.json"))
    now_on = json.load(open(os.path.join(data, "webremote_now.json")))
    assert {entry["number"] for entry in now_on["channels"]} >= {tv.current}, (now_on, tv.current)
    print("REMOTE OK")
finally:
    runner.terminate(); runner.wait(10); link.stop()
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path))).replace("PORT", str(port))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180)
    assert "REMOTE OK" in run.stdout, run.stdout[-3000:] + run.stderr[-5000:]


def test_a_box_set_up_as_paragon_homes_satellite(tmp_path):
    """The spare box: the master's Paragon Home copied, as a satellite (no schedules here), playback lighting off."""
    import subprocess as sp
    from pr7tv.system import paragonhome_setup

    def scp(command, **kwargs):
        assert command[-2] == "root@10.0.0.50:/storage/.kodi/userdata/addon_data/script.paragon.home"
        copied = os.path.join(command[-1], "script.paragon.home")
        os.makedirs(copied)
        open(os.path.join(copied, "settings.xml"), "w").write(
            '<settings><setting id="remote_enabled" value="true" /><setting id="remote_pin" value="418302" />'
            '<setting id="playback_sync" value="true" /></settings>')
        open(os.path.join(copied, "scenes.json"), "w").write("[]")
        return sp.CompletedProcess(command, 0)

    done = paragonhome_setup.setup("10.0.0.50", storage=str(tmp_path), run=scp)
    folder = tmp_path / ".kodi/userdata/addon_data/script.paragon.home"
    settings = kodi.read_settings(str(folder / "settings.xml"))
    assert settings["satellite_mode"] == "true" and settings["master_ip"] == "10.0.0.50"
    assert settings["playback_sync"] == "false" and settings["remote_pin"] == "418302"
    assert (folder / "scenes.json").exists() and "Web remote: on, port 8778, the master's PIN" in done
    with pytest.raises(OSError):
        paragonhome_setup.setup("10.0.0.51", storage=str(tmp_path), run=lambda c, **k: sp.CompletedProcess(c, 1))
