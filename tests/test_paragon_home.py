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
    # Paragon Transit, as Paragon Home's network watch (2.84.0) reads it: its box list in its profile, its settings
    transit = xbmcaddon.Addon("script.paragon.transit")
    assert transit.getAddonInfo("profile") == str(storage / ".kodi/userdata/addon_data/script.paragon.transit") + "/"
    assert transit.getSetting("rpc_port") == "8080"                         # Transit's own default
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


def test_questions_are_answered_at_once_not_on_the_apps_timer(tmp_path):
    """The web remote's ~17 questions per update each waited for the app's 200 ms timer, and a channel change took
    10-30 s to reach the phone (the owner, 2026-12-09). Now the bridge wakes the app's thread as one arrives: answered
    with only the event loop running (no tick), still on the app's thread, a run of them in well under a second."""
    pytest.importorskip("PySide6.QtCore")
    code = r'''
import os, sys, time, threading
sys.path.insert(0, ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QCoreApplication
from pr7tv.paragonhome.bridge import Client
from pr7tv.ui import paragon_home
qt = QCoreApplication([])

class App:
    class station:
        tv = None
        data_dir = TMP
    episodes = browser = None

threads = []
link = paragon_home.Link(App(), storage=TMP, socket_path=os.path.join(TMP, "b.sock"), spawn=False)
original = link.handle
link.handle = lambda request: (threads.append(threading.current_thread() is threading.main_thread()), original(request))[1]
link.server.handler = link.handle
answers = []
def ask():
    client = Client(link.socket_path)
    started = time.monotonic()
    for _ in range(20):
        answers.append(client.call("property", window=10000, name="PTV.Remote.Channel"))
    answers.append(time.monotonic() - started)
worker = threading.Thread(target=ask); worker.start()
end = time.monotonic() + 10
while worker.is_alive() and time.monotonic() < end:
    qt.processEvents(); time.sleep(0.001)              # the event loop only: link.tick() is never called
worker.join(1)
link.server.close()
assert answers[:20] == [""] * 20, answers
assert all(threads) and len(threads) == 20
assert answers[20] < 1.0, answers[20]                  # 20 questions; on the timer it was 20 x up to 0.2 s
print("AT ONCE OK %.3f" % answers[20])
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert "AT ONCE OK" in run.stdout, run.stdout + run.stderr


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
    assert abs(app.player.kodi_volume - (55 - 100 / 90)) < 1e-6, app.player.kodi_volume    # from -27 dB, Kodi's one step
    assert app.view.rootObject().property("volumeBar")["open"]      # and its volume bar
    pump(0.3)
    assert link.property("PTV.Remote.Channel") == str(tv.current)
    link.snapshot_at = 0                         # due again (every 10 s)
    pump(0.1)
    if link.snapshotting:
        link.snapshotting.join(10)               # (written on a thread of its own)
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

    def scp_again():
        import shutil
        def run(command, **kwargs):
            shutil.rmtree(os.path.join(command[-1], "script.paragon.home"), ignore_errors=True)
            return scp(command)
        return run
    folder = tmp_path / ".kodi/userdata/addon_data/script.paragon.home"
    settings = kodi.read_settings(str(folder / "settings.xml"))
    assert settings["satellite_mode"] == "true" and settings["master_ip"] == "10.0.0.50"
    assert settings["playback_sync"] == "false" and settings["remote_pin"] == "418302"
    assert (folder / "scenes.json").exists() and "Web remote: on, port 8778, the master's PIN" in done
    paragonhome_setup.setup("10.0.0.50", storage=str(tmp_path), run=scp_again(), lighting=True)
    assert kodi.read_settings(str(folder / "settings.xml"))["playback_sync"] == "true"     # the master's
    with pytest.raises(OSError):
        paragonhome_setup.setup("10.0.0.51", storage=str(tmp_path), run=lambda c, **k: sp.CompletedProcess(c, 1))


def test_lights_scenes_and_sequences_outside_kodi(tmp_path):
    """Paragon Home's own device code, run by PR7-TV: a Govee light (a stand-in listening on its LAN port) switched
    from the web remote, by a scene and by a sequence."""
    received = []
    light = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        light.bind(("127.0.0.1", 4003))
    except OSError:
        pytest.skip("Govee's LAN port is in use here")
    light.settimeout(0.5)

    def listen():
        while not stop.is_set():
            try:
                data, _ = light.recvfrom(4096)
                received.append(json.loads(data.decode()))
            except (socket.timeout, ValueError):
                pass
            except OSError:
                return                       # closed: the test is over

    stop = threading.Event()
    threading.Thread(target=listen, daemon=True).start()
    port = _free_port()
    storage, ptv = tmp_path / "storage", tmp_path / "ptv"
    profile = storage / ".kodi/userdata/addon_data/script.paragon.home"
    profile.mkdir(parents=True)
    ptv.mkdir()
    (profile / "settings.xml").write_text(
        '<settings><setting id="remote_enabled" value="true" /><setting id="remote_port" value="%d" />'
        '<setting id="remote_pin" value="418302" /><setting id="startup_delay" value="0" />'
        '<setting id="transport_mode" value="0" /><setting id="playback_sync" value="true" />'
        '<setting id="scene_playing" value="Movie Night" /><setting id="scene_stopped" value="Lights Up" />'
        '</settings>' % port)
    (profile / "devices.json").write_text(json.dumps([{
        "driver": "govee", "device_id": "AA:BB:CC:DD:EE:FF:00:11", "name": "Test Light", "model": "H6159",
        "ip": "127.0.0.1", "lan": True, "cloud": False, "enabled": True}]))
    (profile / "scenes.json").write_text(json.dumps([
        {"name": "Movie Night", "power": "on", "brightness": 40, "mode": "none", "targets": [], "devices": {}},
        {"name": "Lights Up", "power": "on", "brightness": 90, "mode": "none", "targets": [], "devices": {}}]))
    (profile / "sequences.json").write_text(json.dumps([{"name": "Lights Out", "steps": [
        {"kind": "power", "target": "Test Light", "action": "off"}]}]))
    socket_path = str(tmp_path / "ph.sock")
    playing = {"isPlaying": False, "isPlayingVideo": False}

    def answer_app(request):
        if request["op"] == "player":
            return playing.get(request["what"])
        if request["op"] == "cond":
            return request["condition"] == "VideoPlayer.IsFullscreen"
        return "" if request["op"] in ("property", "infolabel") else None

    server = Server(socket_path, answer_app)
    runner = subprocess.Popen([sys.executable, "-m", "pr7tv.paragonhome.runner", "--socket", socket_path,
                               "--storage", str(storage), "--ptv-data", str(ptv)],
                              env=dict(os.environ, PYTHONPATH=ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    serving = threading.Event()

    def serve():
        while not serving.is_set():
            server.serve_pending()
            time.sleep(0.02)

    threading.Thread(target=serve, daemon=True).start()

    def post(path, body, cookie=None):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        headers = {"X-Paragon-Remote": "1", "Content-Type": "application/json"}
        if cookie:
            headers["Cookie"] = cookie
        connection.request("POST", path, json.dumps(body), headers)
        response = connection.getresponse()
        return json.loads(response.read().decode()), response.getheader("Set-Cookie")

    try:
        for _ in range(200):
            try:
                http.client.HTTPConnection("127.0.0.1", port, timeout=1).request("GET", "/")
                break
            except OSError:
                time.sleep(0.05)
        answer, cookie = post("/api/login", {"pin": "418302"})
        cookie = cookie.split(";")[0]
        sent = lambda: [m["msg"]["cmd"] + ":" + json.dumps(m["msg"]["data"], sort_keys=True) for m in received]

        def wait_for(text):
            for _ in range(100):
                if any(text in line for line in sent()):
                    return True
                time.sleep(0.05)
            return False

        answer, _ = post("/api/action", {"action": "on", "target": "Test Light"}, cookie)
        assert answer["ok"] and wait_for('turn:{"value": 1}'), (answer, sent())
        answer, _ = post("/api/action", {"action": "scene", "name": "Movie Night"}, cookie)
        assert answer["ok"] and wait_for('brightness:{"value": 40}'), (answer, sent())
        answer, _ = post("/api/action", {"action": "sequence", "name": "Lights Out"}, cookie)
        assert answer["ok"] and wait_for('turn:{"value": 0}'), (answer, sent())
        # playback lighting: the television's events, as Kodi's player sent them
        del received[:]
        playing.update(isPlaying=True, isPlayingVideo=True)
        server.send_event({"event": "playback", "what": "started"})
        assert wait_for('brightness:{"value": 40}'), sent()               # Movie Night while playing
        playing.update(isPlaying=False, isPlayingVideo=False)
        server.send_event({"event": "playback", "what": "stopped"})
        assert wait_for('brightness:{"value": 90}'), sent()               # Lights Up once it stops
    finally:
        runner.terminate()
        output = runner.communicate(timeout=20)[0].decode(errors="replace")
        serving.set()
        stop.set()
        server.close()
        light.close()
    assert "Traceback" not in output, output[-3000:]


def test_the_televisions_playback_events(tmp_path):
    """What Paragon Home's player hears: started / paused / resumed as the picture does, started again for the next
    file (a channel change, the next show), stopped when the television goes off."""
    from types import SimpleNamespace
    from pr7tv.ui.paragon_home import Link
    player = SimpleNamespace(path=None, paused=False)
    player.is_paused = lambda: player.paused
    app = SimpleNamespace(player=player, station=SimpleNamespace(tv=None, data_dir=str(tmp_path)))
    link = Link(app, storage=str(tmp_path), socket_path=str(tmp_path / "s.sock"), spawn=False)
    sent = []
    link.server.send_event = lambda event: sent.append(event["what"])
    for path, paused in ((None, False), ("/a.mkv", False), ("/a.mkv", True), ("/a.mkv", False), ("/b.mkv", False),
                         ("/b.mkv", False), (None, False)):
        player.path, player.paused = path, paused
        link.tick()
    assert sent == ["started", "paused", "resumed", "started", "stopped"]
    link.stop()


def test_the_control_panel_from_the_home_screen(tmp_path):
    """The home screen's Paragon Home opens Paragon Home's own control panel (its default.py, as Kodi's RunAddOn
    did); its menus are the app's select dialogs and its typing Kodi's keyboard, answered with the remote: a new
    sequence, named on the keyboard, lands in its sequences.json."""
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, json, time
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from test_nfo import _episode
from pr7tv.ui.app import App
from pr7tv.ui.keyboard import Keyboard
from pr7tv.ui.paragon_home import Link
from pr7tv.ui.select import Select
media = os.path.join(TMP, "media")
_episode(media, "Show 1", 1, 1, "Ep 1", seconds=600, genre="Comedy")
data = os.path.join(TMP, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Comedy"})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
json.dump({"video": [{"local": media, "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}]},
          open(os.path.join(data, "pr7tv.json"), "w"))
storage = os.path.join(TMP, "storage")
profile = os.path.join(storage, ".kodi/userdata/addon_data/script.paragon.home"); os.makedirs(profile)
open(os.path.join(profile, "settings.xml"), "w").write('<settings><setting id="startup_delay" value="0" /></settings>')
json.dump([{"driver": "govee", "device_id": "AA:BB:CC:DD:EE:FF:00:11", "name": "Test Light", "model": "H6159",
            "ip": "127.0.0.1", "lan": True, "cloud": False, "enabled": True}],
          open(os.path.join(profile, "devices.json"), "w"))
json.dump([], open(os.path.join(profile, "sequences.json"), "w"))
qt = QGuiApplication([])
app = App(data, windowed=True, schedule=False)
link = Link(app, storage=storage, socket_path=os.path.join(TMP, "ph.sock"), spawn=False)
app.paragon_home = link

def pump(seconds, until=lambda: False):
    end = time.time() + seconds
    while time.time() < end and not until():
        app.redraw(); qt.processEvents(); time.sleep(0.02)

def shown(kind, heading=None):
    return lambda: isinstance(app.dialog, kind) and app.dialog.open and (heading is None or
                                                                        app.dialog.heading.startswith(heading))

def choose(label):
    dialog = app.dialog
    row = next(i for i, text in enumerate(dialog.labels) if text.startswith(label))
    for _ in range(row):
        app.key(Qt.Key.Key_Down, "")
    app.key(Qt.Key.Key_Return, "")

try:
    app.redraw()
    app.key(Qt.Key.Key_Down, "")
    assert app.home.selected == "paragonhome"
    app.key(Qt.Key.Key_Return, "")
    pump(30, shown(Select, "Paragon Home"))
    assert shown(Select, "Paragon Home")(), app.dialog
    assert any(label.startswith("Sequences...") for label in app.dialog.labels), app.dialog.labels
    choose("Settings")                                  # its own settings: Kodi's add-on settings dialog
    pump(10, lambda: app.settings_window is not None)
    assert app.settings_window.heading == "Settings - Paragon Home"
    app.key(Qt.Key.Key_Escape, "")                      # closed unsaved: the panel carries on
    pump(10, shown(Select, "Paragon Home"))
    assert app.settings_window is None and shown(Select, "Paragon Home")()
    choose("Sequences...")
    pump(10, shown(Select, "Sequences"))
    choose("New sequence...")
    pump(10, shown(Keyboard))
    assert app.dialog.heading == "Name for the new sequence"
    app.redraw()
    assert app.view.rootObject().property("keyboard")["open"]
    for letter in "Bedtime":
        app.key(getattr(Qt.Key, "Key_" + letter.upper()), letter)
    assert app.dialog.text == "Bedtime" and app.dialog.focus == 300
    app.key(Qt.Key.Key_Return, "")                     # Done
    pump(10, lambda: any(s.get("name") == "Bedtime" for s in json.load(open(os.path.join(profile, "sequences.json")))))
    assert [s["name"] for s in json.load(open(os.path.join(profile, "sequences.json")))] == ["Bedtime"]
    for _ in range(12):                                # Back out of every menu: the panel ends
        pump(5, lambda: app.dialog is not None and app.dialog.open or link.panel is None)
        if link.panel is None:
            break
        app.key(Qt.Key.Key_Escape, "")
    pump(10, lambda: link.panel is None)
    assert link.panel is None and app.dialog is None or not app.dialog.open
    print("PANEL OK")
finally:
    if link.panel is not None:
        link.panel.kill()
    link.stop()
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180)
    assert "PANEL OK" in run.stdout, run.stdout[-3000:] + run.stderr[-6000:]


def test_the_snapshot_walk_carries_on_where_it_settled():
    """Paragon TV's _ANCHORS: the next snapshot resumes each channel's walk (a channel untuned for a month was up to
    4000 items, every channel, every 10 s) and gets the same answer as walking afresh."""
    from pr7tv.engine import snapshot
    from pr7tv.engine.channel import Channel
    from pr7tv.engine.playlist import Playlist, PlaylistItem

    class TV:
        current = 1

        class player:
            path = None

    now = 1_800_000_000.0
    channels = []
    for n in range(5):
        channel = Channel(n + 1, Playlist([PlaylistItem(200 + n, "f%d" % i, "", "Show %d" % i, "") for i in range(500)]))
        channel.isValid, channel.lastAccessTime = True, now - 2 * 86400
        channels.append(channel)
    TV.channels = channels
    snapshot._ANCHORS.clear()
    snapshot.collect(TV, now)
    calls = []
    original = Channel.itemDuration
    Channel.itemDuration = lambda self, index: calls.append(index) or original(self, index)
    try:
        later = snapshot.collect(TV, now + 600)
    finally:
        Channel.itemDuration = original
    assert len(calls) < 50                                     # a few items each, not hundreds
    snapshot._ANCHORS.clear()
    assert later == snapshot.collect(TV, now + 600)


def test_paragon_homes_process_watchdog(tmp_path):
    """runner.watch_process: no Python thread able to run (here one C call holding on) has every thread's stack written
    by faulthandler and the hold-up's length logged (the owner's freezes, 2026-12-10)."""
    code = r'''
import sys, time, logging
sys.path.insert(0, ROOT)
logging.basicConfig(level=logging.INFO)
from pr7tv.paragonhome.runner import watch_process
watch_process(seconds=0.5)
time.sleep(0.3)
def hold_on():
    return sum(range(120_000_000))           # one C call: no other Python thread runs meanwhile
started = time.monotonic(); hold_on(); held = time.monotonic() - started
time.sleep(0.5)
print("HELD %.2f" % held)
'''.replace("ROOT", repr(ROOT))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    held = float(run.stdout.split("HELD ")[1])
    if held < 0.8:
        pytest.skip("this machine summed too fast to hold the process up (%.2f s)" % held)
    assert "Timeout (0:00:00.500000)!" in run.stderr and "hold_on" in run.stderr, run.stderr[-3000:]
    assert "Paragon Home's process was held up" in run.stderr, run.stderr[-3000:]


def test_a_gap_in_a_held_buttons_keys_is_logged(caplog):
    from pr7tv.paragonhome.bridge import KeyGaps
    now = [100.0]
    gaps = KeyGaps("PR7-TV", clock=lambda: now[0])
    for step in (0.125, 0.125, 0.125, 2.5, 0.125, 0.125, 0.125, 3.0):    # a held button, 2.5 s of nothing, then a pause
        now[0] += step
        gaps.note()
    held = [r.getMessage() for r in caplog.records if "no keys reached" in r.getMessage()]
    assert held == ["web remote: no keys reached PR7-TV for 2.5 s in the middle of a held button"]


def test_slow_web_remote_requests_are_logged(caplog):
    import http.server
    import io
    import time
    from pr7tv.paragonhome import runner
    original = http.server.BaseHTTPRequestHandler.handle_one_request
    original_parse = http.server.BaseHTTPRequestHandler.parse_request
    try:
        runner.time_requests(slow=0.1)

        class Slow(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                time.sleep(0.15)
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass

        class Conn:
            def __init__(self):
                self.rfile = io.BytesIO(b"POST /api/action HTTP/1.0\r\n\r\n")
                self.out = io.BytesIO()

            def makefile(self, mode, *args, **kwargs):
                return self.rfile if "r" in mode else self.out

            def sendall(self, data):
                self.out.write(data)

        Slow(Conn(), ("10.0.0.199", 5000), None)
        assert any("web remote: POST /api/action took" in r.getMessage() for r in caplog.records), caplog.records
    finally:
        http.server.BaseHTTPRequestHandler.handle_one_request = original
        http.server.BaseHTTPRequestHandler.parse_request = original_parse


def test_waiting_for_the_next_request_isnt_counted(caplog, monkeypatch):
    import http.server
    import io
    import time
    from pr7tv.paragonhome import runner
    monkeypatch.setattr(http.server.BaseHTTPRequestHandler, "handle_one_request",
                        http.server.BaseHTTPRequestHandler.handle_one_request)
    monkeypatch.setattr(http.server.BaseHTTPRequestHandler, "parse_request",
                        http.server.BaseHTTPRequestHandler.parse_request)
    runner.time_requests(slow=0.1)

    class Idle(io.BytesIO):
        def readline(self, *args):
            if not self.tell():
                time.sleep(0.15)                    # the browser taking its time over the next request
            return super().readline(*args)

    class Quick(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    class Conn:
        def makefile(self, mode, *args, **kwargs):
            return Idle(b"GET /api/state HTTP/1.0\r\n\r\n") if "r" in mode else io.BytesIO()

        def sendall(self, data):
            pass

    Quick(Conn(), ("10.0.0.199", 5000), None)
    assert not any("web remote:" in r.getMessage() for r in caplog.records), [r.getMessage() for r in caplog.records]


def test_the_web_remote_page_reports_what_the_browser_saw(caplog):
    """runner.probe_page: the page as served carries the probe, and its reports go to the log."""
    import types
    from pr7tv.paragonhome import runner
    answered = []

    class Handler:
        def _post(self, path):
            answered.append(path)

        def _custom_header(self):
            return True

        def _body(self):
            return {"what": "keys", "gap": 2100, "late": 2080}

        def _send(self, status, body, content_type):
            answered.append(status)

        def _send_json(self, status, payload):
            answered.append(status)

    remote = types.SimpleNamespace(PAGE="<html><body>remote</body></html>", _Handler=Handler)
    runner.probe_page(remote)
    runner.probe_page(remote)                                   # once only
    assert remote.PAGE.count("/pr7/report") == 1 and remote.PAGE.endswith("</script>\n</body></html>")
    Handler()._post("/pr7/report")
    Handler()._post("/api/action")                              # everything else as it was
    assert answered == [204, "/api/action"]
    assert any("web remote (the browser's side):" in r.getMessage() and '"late": 2080' in r.getMessage()
               for r in caplog.records)


def test_the_sidebars_paragon_home_is_its_speed_dial(tmp_path):
    """The sidebar's "Paragon Home" (Paragon TV's homespeeddial: RunScript(script.paragon.home,action=speeddial)):
    Paragon Home's filled speed dial slots in a select over the channel, which plays on; Back leaves it."""
    pytest.importorskip("PySide6.QtQuick")
    code = r"""
import os, sys, json, time
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from test_nfo import _episode
from pr7tv.ui.app import App
from pr7tv.ui.paragon_home import Link
from pr7tv.ui.select import Select
media = os.path.join(TMP, "media")
_episode(media, "Show 1", 1, 1, "Ep 1", seconds=600, genre="Comedy")
data = os.path.join(TMP, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Comedy"})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
json.dump({"video": [{"local": media, "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}]},
          open(os.path.join(data, "pr7tv.json"), "w"))
storage = os.path.join(TMP, "storage")
profile = os.path.join(storage, ".kodi/userdata/addon_data/script.paragon.home"); os.makedirs(profile)
open(os.path.join(profile, "settings.xml"), "w").write('<settings><setting id="startup_delay" value="0" /></settings>')
json.dump([{"driver": "govee", "device_id": "AA:BB:CC:DD:EE:FF:00:11", "name": "Test Light", "model": "H6159",
            "ip": "127.0.0.1", "lan": True, "cloud": False, "enabled": True}],
          open(os.path.join(profile, "devices.json"), "w"))
json.dump([{"name": "Lights Out", "steps": [{"kind": "power", "target": "Test Light", "action": "off"}]}],
          open(os.path.join(profile, "sequences.json"), "w"))
json.dump([{"label": "Bedtime", "step": {"kind": "sequence", "target": "Lights Out"}}],
          open(os.path.join(profile, "speeddial.json"), "w"))
qt = QGuiApplication([])
app = App(data, windowed=True, schedule=False)
link = Link(app, storage=storage, socket_path=os.path.join(TMP, "ph.sock"), spawn=False)
app.paragon_home = link
app.station.scan(); app.turn_on()

def pump(seconds, until=lambda: False):
    end = time.time() + seconds
    while time.time() < end and not until():
        app.redraw(); qt.processEvents(); time.sleep(0.02)

try:
    pump(1)
    channel = app.station.tv.current
    app.sidebar_action("homespeeddial")
    panel = link.panel                       # (the link lets go of it once it has ended)
    pump(30, lambda: isinstance(app.dialog, Select) and app.dialog.open)
    assert isinstance(app.dialog, Select) and app.dialog.heading == "Paragon Home - speed dial", app.dialog
    assert app.dialog.labels == ["Bedtime"], app.dialog.labels
    assert app.station.on and app.station.tv.current == channel          # the channel plays on under it
    app.key(Qt.Key.Key_Escape, "")
    pump(15, lambda: panel.poll() is not None)
    assert panel.poll() is not None and app.station.on
    pump(1, lambda: link.panel is None or link.panel.poll() is not None)
    app.sidebar_action("homespeeddial")                                  # again, and this time pick it
    panel = link.panel
    pump(30, lambda: isinstance(app.dialog, Select) and app.dialog.open)
    app.key(Qt.Key.Key_Return, "")
    pump(20, lambda: panel.poll() is not None)
    assert panel.poll() == 0 and app.station.on, panel.poll()
    print("DIAL OK")
finally:
    if link.panel is not None and link.panel.poll() is None:
        link.panel.kill()
    link.stop()
""".replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180)
    assert "DIAL OK" in run.stdout, run.stdout[-3000:] + run.stderr[-6000:]


def test_the_web_remotes_television_half_is_made_when_asked():
    """runner.fresh_tv_half: the page's state carries a television half made when asked (at most once a second),
    not only what Paragon Home's loop made last: a loop busy with the lights kept the old show's picture up for up
    to a minute (the owner's master, 2026-12-12)."""
    import types
    from pr7tv.paragonhome import runner
    made = []

    class RemoteServer:
        def current_snapshot(self):
            return {"ready": True, "devices": [], "tv": {"channel": 3, "art_key": "old"}}

    tv_module = types.SimpleNamespace(snapshot=lambda: made.append(1) or {"channel": 4, "art_key": "new%d" % len(made)})
    remote = types.SimpleNamespace(RemoteServer=RemoteServer)
    runner.fresh_tv_half(remote, tv_module, every=0.2)
    runner.fresh_tv_half(remote, tv_module, every=0.2)                  # once only
    server = RemoteServer()
    first = server.current_snapshot()
    assert first["tv"] == {"channel": 4, "art_key": "new1"} and first["devices"] == []
    assert server.current_snapshot()["tv"]["art_key"] == "new1"         # within the second: the same
    import time
    time.sleep(0.25)
    assert server.current_snapshot()["tv"]["art_key"] == "new2"


def test_a_busy_paragon_home_loop_is_logged():
    """runner.watch_service_loop: the service's loop busy for `slow` seconds between its waits is reported with how
    long and where."""
    import time
    from pr7tv.paragonhome import runner
    loop = {"busy_since": None}
    said = []
    runner.watch_service_loop(loop, slow=0.3, report=lambda seconds, where: said.append((seconds, where)))
    loop["busy_since"] = time.monotonic()
    time.sleep(0.8)
    loop["busy_since"] = None                                            # waiting again
    time.sleep(0.5)
    assert len(said) == 1 and 0.6 < said[0][0] < 1.2, said


def test_the_web_remotes_playback_row_and_paragon_homes_settings_buttons(tmp_path):
    """2027-01-02: Next / Previous, Fast forward / Rewind and the position slider work as Paragon TV treats a channel
    (channel up / down, back by "Seek backward", no skipping forward on live TV); and Paragon Home's settings buttons
    (Open the control panel, Search for lights now, a scene's Choose...) run its default.py with their arguments."""
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, json
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from pr7tv.paragonhome.kodi import write_settings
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
settings = os.path.join(storage, ".kodi/userdata/addon_data/script.paragon.home/settings.xml")
write_settings(settings, {"scene_playing": "Movie Night"})
qt = QGuiApplication([])
app = App(data, windowed=True, schedule=False, video=False)
app.station.scan()
app.turn_on()
link = Link(app, storage=storage, socket_path=os.path.join(TMP, "ph.sock"), spawn=False)
app.paragon_home = link
notes = []
app.notify = lambda message, **kwargs: notes.append(message)
tv = app.station.tv
assert tv.current == 1
tv.last_action = 0                                          # (past Paragon TV's lockout after a change)
link.rpc("Player.GoTo", {"playerid": 1, "to": "next"})
assert tv.current == 2
tv.last_action = 0
link.rpc("Player.GoTo", {"playerid": 1, "to": "previous"})
assert tv.current == 1
seeks = []
app.player.seek_by = seeks.append
link.rpc("Player.SetSpeed", {"playerid": 1, "speed": "decrement"})
assert seeks == [-30]                                      # Paragon TV's "Seek backward" default
link.rpc("Player.SetSpeed", {"playerid": 1, "speed": "increment"})
assert notes[-1] == "Cannot skip forward on live TV" and seeks == [-30]
app.player.position = lambda: 300.0
app.player.duration = lambda: 600.0
link.rpc("Player.Seek", {"playerid": 1, "value": 25})       # back to a quarter: allowed on a channel
assert seeks[-1] == -150.0
try:
    link.rpc("Player.Seek", {"playerid": 1, "value": {"percentage": 90}})
    raise AssertionError("skipped forward on live TV")
except ValueError:
    pass
tv.on_demand = "/x.mkv"                                     # a show from On Demand: anywhere
assert link.rpc("Player.Seek", {"playerid": 1, "value": 90}) == {"percentage": 90.0} and seeks[-1] == 240.0
tv.on_demand = None

opened = []
link.open_panel = lambda arguments=(): opened.append(tuple(arguments)) or True
app.settings_action("RunScript(script.paragon.home)")
app.settings_action("RunScript(script.paragon.home,action=refresh)")
assert opened == [(), ("action=refresh",)] and link.picking is None
# a scene's Choose...: the window stays open, and what the panel wrote is shown in it when the panel ends
app.open_addon_settings("script.paragon.home")
window = app.settings_window
assert window.values["scene_playing"] == "Movie Night"
app.settings_action("RunScript(script.paragon.home,action=pick_scene&setting=scene_playing)")
assert opened[-1] == ("action=pick_scene&setting=scene_playing",) and link.picking == "scene_playing"
write_settings(settings, {"scene_playing": "Glow"})
class Ended:
    def poll(self):
        return 0
link.panel = Ended()
link.tick()
assert window.values["scene_playing"] == "Glow" and link.picking is None
app.paragon_home = None
app.settings_action("RunScript(script.paragon.home,action=refresh)")
assert "off on this box" in notes[-1]
print("CONTROLS OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180)
    assert "CONTROLS OK" in run.stdout, run.stdout[-3000:] + run.stderr[-5000:]


def test_a_progress_bar_is_closed_even_if_the_first_try_is_lost(tmp_path):
    """A lost close left "Searching for lights... 0%" on the television (2026-12-15): it's tried again; and each
    process's bars are its own (Paragon Home's panel, its service and Paragon Transit each count from 1)."""
    calls = []

    class Bridge:
        lost = 1

        def call(self, op, **fields):
            calls.append((op, fields))
            if op == "progress" and fields.get("action") == "close" and Bridge.lost:
                Bridge.lost -= 1
                raise OSError("timed out")
            return {}

    stop = threading.Event()
    modules, _deliver = kodi.build(Bridge(), str(tmp_path), ADDON, str(tmp_path), stop, dialogs=Bridge())
    stop.set()                                               # (the wait between tries: none)
    bar = modules["xbmcgui"].DialogProgressBG()
    bar.create("Paragon Home", "Searching for lights...")
    bar.close()
    closes = [fields for op, fields in calls if op == "progress" and fields.get("action") == "close"]
    assert len(closes) == 2 and closes[0]["id"] == closes[1]["id"]
    assert str(closes[0]["id"]).startswith("%d-" % os.getpid())
