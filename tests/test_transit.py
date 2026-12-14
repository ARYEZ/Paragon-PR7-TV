"""Paragon Transit on PR7-TV (pr7tv/transit, ui/transit.py, ui/addonwindow.py): the owner's add-on, unchanged, outside
Kodi: its files on other boxes over SSH, its speed dial window, the Kodi web API it asks of the boxes."""

import hashlib
import json
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pr7tv.transit import ADDON, TRANSIT_ID
from pr7tv.transit import vfs as vfs_lib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# -- the add-on, as it was at its pin ------------------------------------------------------------------------------

def test_the_add_on_is_carried_unchanged():
    """Every file of the add-on at PIN (MANIFEST, made by tools/vendor_transit.sh) is there, unchanged, and nothing
    else is (its tests aren't carried; Python's caches don't count)."""
    pin = open(os.path.join(ROOT, "pr7tv", "transit", "PIN")).read().strip()
    assert len(pin) == 40 and pin.startswith("62760764")
    manifest = {}
    for line in open(os.path.join(ROOT, "pr7tv", "transit", "MANIFEST"), encoding="utf-8"):
        digest, name = line.rstrip("\n").split("  ", 1)
        manifest[name] = digest
    found = set()
    for folder, dirs, files in os.walk(ADDON):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            found.add(os.path.relpath(os.path.join(folder, name), ADDON))
    assert found == set(manifest)
    for name, digest in manifest.items():
        assert hashlib.sha256(open(os.path.join(ADDON, name), "rb").read()).hexdigest() == digest, name
    assert "service.py" in manifest and "resources/lib/speed_dial.py" in manifest
    assert not any(name.startswith("tests/") for name in manifest)


# -- xbmcvfs: this box, and the other boxes over SSH -----------------------------------------------------------------

class FakeSsh(vfs_lib.Ssh):
    """ssh to a box, as `sh -c` here with the box's /storage under a folder of its own; a box in `down` is off."""

    def __init__(self, boxes, down=()):
        self.boxes, self.down, self.calls = boxes, set(down), []

    def argv(self, target, command):
        self.calls.append((target.host, command))
        if target.host in self.down:
            return ["sh", "-c", "echo 'ssh: connect to host %s port 22: No route to host' >&2; exit 255" % target.host]
        return ["sh", "-c", command.replace("/storage", self.boxes[target.host] + "/storage")]


def _box(tmp_path, name, samba=None):
    root = tmp_path / name
    (root / "storage" / ".kodi" / "addons").mkdir(parents=True)
    (root / "storage" / ".kodi" / "temp").mkdir()
    (root / "storage" / ".kodi" / "userdata").mkdir()
    if samba is not None:
        (root / "storage" / ".config").mkdir()
        (root / "storage" / ".config" / "samba.conf").write_text(samba)
    return str(root)


def _vfs(tmp_path, **boxes):
    here = tmp_path / "here" / "storage"
    (here / ".kodi" / "addons").mkdir(parents=True)
    ssh = FakeSsh(boxes, down={"10.0.0.250"})

    def translate(path):
        if path.startswith("special://home/"):
            return str(here / ".kodi") + "/" + path[len("special://home/"):]
        return path
    return vfs_lib.Vfs(translate, storage=str(here), ssh=ssh, local_names={"10.0.0.93"}, mounts=lambda: {}), ssh, here


def test_libreelecs_shares_and_a_boxs_own():
    """LibreELEC's shares (its samba.conf v4) and the owner's Home; a box's own samba.conf wins."""
    table = dict(vfs_lib.share_table())
    assert table["Userdata"] == "/storage/.kodi/userdata" and table["Configfiles"] == "/storage/.config"
    assert table["TV Shows"] == "/storage/tvshows" and table["Logfiles"] == "/storage/logfiles"
    assert table["Home"] == "/storage/.kodi"
    own = vfs_lib.share_table("[global]\n  server string = LibreELEC\n[Kodi]\n  path = /storage/.kodi\n"
                              "  writeable = yes\n; a comment\n[Videos]\n  path = /storage/videos\n")
    assert own[:2] == [("Kodi", "/storage/.kodi"), ("Videos", "/storage/videos")]
    assert ("Home", "/storage/.kodi") in own and all(name != "global" for name, _path in own)
    assert vfs_lib.split_url("sftp://root:p%40ss@10.0.0.5:2222/storage/x y") == \
        ("sftp", vfs_lib.Target("10.0.0.5", "root", "p@ss", 2222), "storage/x y")


def test_ssh_is_asked_as_the_boxes_need():
    ssh = vfs_lib.Ssh()
    line = ssh.argv(vfs_lib.Target("10.0.0.99", "root", None, None), "test -e /storage")
    assert line[0] == "ssh" and line[-2:] == ["root@10.0.0.99", "test -e /storage"]
    for option in ("BatchMode=yes", "ConnectTimeout=5", "StrictHostKeyChecking=accept-new", "ControlMaster=auto"):
        assert option in line
    target = vfs_lib.Target("10.0.0.5", "pi", "secret", 2222)
    line = ssh.argv(target, "true")
    assert line[:3] == ["sshpass", "-e", "ssh"] and "secret" not in " ".join(line) and "BatchMode=yes" not in line
    assert line[line.index("-p") + 1] == "2222" and "pi@10.0.0.5" in line
    assert ssh.env(target)["SSHPASS"] == "secret"


def test_files_here_and_on_another_box(tmp_path):
    office = _box(tmp_path, "office", samba="[Home]\n path = /storage/.kodi\n[Userdata]\n path = /storage/.kodi/userdata\n")
    files, ssh, here = _vfs(tmp_path, **{"10.0.0.99": office})
    # this box: special:// and plain paths
    (here / ".kodi" / "addons" / "skin.paragon").mkdir()
    (here / ".kodi" / "addons" / "skin.paragon" / "addon.xml").write_text('<addon name="Paragon"/>')
    assert files.exists("special://home/addons/skin.paragon/")
    assert files.listdir("special://home/addons/") == (["skin.paragon"], [])
    # another box: its shares, then a share's folder over ssh
    assert files.listdir("smb://10.0.0.99/") == (["Home", "Userdata"], [])
    assert files.exists("smb://10.0.0.99/Home/addons/") and not files.exists("smb://10.0.0.99/Home/nothing/")
    assert files.mkdir("smb://10.0.0.99/Home/addons/skin.paragon/")
    assert os.path.isdir(office + "/storage/.kodi/addons/skin.paragon")
    assert not files.mkdir("smb://10.0.0.99/Nope/x/")                          # no such share: nothing made
    assert files.copy(str(here / ".kodi/addons/skin.paragon/addon.xml"),
                      "smb://10.0.0.99/Home/addons/skin.paragon/addon.xml")
    assert open(office + "/storage/.kodi/addons/skin.paragon/addon.xml").read() == '<addon name="Paragon"/>'
    assert files.listdir("smb://10.0.0.99/Home/addons/skin.paragon/") == ([], ["addon.xml"])
    assert files.stat("smb://10.0.0.99/Home/addons/skin.paragon/addon.xml")[0] == len('<addon name="Paragon"/>')
    (tmp_path / "office/storage/.kodi/temp/kodi.log").write_text("ERROR: something\n")
    assert files.copy("smb://10.0.0.99/Home/temp/kodi.log", str(here / "kodi.log"))
    assert (here / "kodi.log").read_text() == "ERROR: something\n"
    assert not files.copy("smb://10.0.0.99/Home/temp/missing.log", str(here / "kodi.log"))
    assert (here / "kodi.log").read_text() == "ERROR: something\n"                # left as it was
    assert files.delete("smb://10.0.0.99/Home/addons/skin.paragon/addon.xml")
    assert not files.delete("smb://10.0.0.99/Home/addons/skin.paragon/")        # never a folder
    assert files.listdir("smb://10.0.0.99/Home/addons/skin.paragon/") == ([], [])
    # sftp:// as given; nfs:// through this box's mount; this box's own address is here
    assert files.exists("sftp://root@10.0.0.99/storage/.kodi/temp/kodi.log")
    assert files.place("smb://10.0.0.93/Userdata/x").kind == "local"
    assert files.place("smb://10.0.0.93/Userdata/x").path == str(here / ".kodi/userdata/x")
    files.mounts = lambda: {("10.0.0.39", "/mnt/user"): "/mnt/pr7tv/user"}
    assert files.place("nfs://10.0.0.39/mnt/user/TELEVISION/a.mkv").path == "/mnt/pr7tv/user/TELEVISION/a.mkv"
    assert files.place("ftp://10.0.0.99/x").kind is None
    # a box that's off: nothing there, nothing made, no error
    assert not files.exists("smb://10.0.0.250/") and files.listdir("smb://10.0.0.250/Home/") == ([], [])
    assert not files.mkdir("smb://10.0.0.250/Home/addons/x/")


def test_a_box_still_on_libreelec_shares_are_its_default(tmp_path):
    kitchen = _box(tmp_path, "kitchen")                       # no samba.conf of its own: LibreELEC's and Home
    files, _ssh, _here = _vfs(tmp_path, **{"10.0.0.35": kitchen})
    dirs, _files = files.listdir("smb://10.0.0.35/")
    assert "Userdata" in dirs and "Home" in dirs and "TV Shows" in dirs
    assert files.exists("smb://10.0.0.35/Userdata/") and files.exists("smb://10.0.0.35/Home/temp")


TRANSIT_HERE = r'''
import os, sys, json, threading
sys.path.insert(0, ROOT)
from pr7tv.transit import ADDON, kodi, vfs as vfs_lib
from pr7tv.transit.runner import batch_copies
TMP = TMPDIR
storage = os.path.join(TMP, "here", "storage")
os.makedirs(os.path.join(storage, ".kodi", "addons"), exist_ok=True)

class FakeSsh(vfs_lib.Ssh):
    def __init__(self, boxes, broken=()):
        self.boxes, self.broken, self.calls = boxes, set(broken), []
    def argv(self, target, command):
        self.calls.append((target.host, command))
        if any(command.startswith(word) for word in self.broken):
            return ["sh", "-c", "exit 2"]
        return ["sh", "-c", command.replace("/storage", self.boxes[target.host] + "/storage")]

asked = []
class Bridge:
    properties = {}
    def call(self, op, **fields):
        asked.append((op, fields))
        if op == "setproperty":
            Bridge.properties[fields["name"]] = fields["value"]
        if op == "property":
            return Bridge.properties.get(fields["name"], "")
        return None

ssh = FakeSsh(BOXES)
stop = threading.Event()
modules, deliver = kodi.build(Bridge(), storage, ADDON, os.path.join(TMP, "ptv"), stop, ssh=ssh,
                              local_names={"10.0.0.93"})
kodi.base.install(modules)
sys.path.insert(0, os.path.join(ADDON, "resources", "lib"))
sys.dont_write_bytecode = True
'''


def _run(code, tmp_path, boxes, marker):
    script = (TRANSIT_HERE + code).replace("ROOT", repr(ROOT)).replace("TMPDIR", repr(str(tmp_path))) \
        .replace("BOXES", repr(boxes))
    run = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=120)
    assert marker in run.stdout, run.stdout[-3000:] + run.stderr[-5000:]
    return run.stdout


def test_a_folder_sent_and_fetched_a_folder_at_a_time(tmp_path):
    """Transit's own copy (transfer.copy_tree, its survey and its rules) through the stand-in: overwrite, never delete,
    .git / .pyc left behind, the files only the far end has reported (extras); the files of a folder go in one tar
    over ssh rather than a connection each, and a tar that fails falls back to a file at a time."""
    office = _box(tmp_path, "office", samba="[Home]\n path = /storage/.kodi\n")
    code = r'''
import transfer
batch_copies(transfer, modules["xbmcvfs"].vfs)
skin = os.path.join(storage, ".kodi", "addons", "skin.paragon")
for rel, text in [("addon.xml", "<addon/>"), ("720p/Home.xml", "<window/>"), ("720p/Font.xml", "<fonts/>"),
                  ("media/a.png", "A" * 1000), ("media/b.png", "B" * 2000), ("media/menu/c.png", "C"),
                  (".git/HEAD", "ref"), ("service.pyc", "x")]:
    os.makedirs(os.path.dirname(os.path.join(skin, rel)), exist_ok=True)
    open(os.path.join(skin, rel), "w").write(text)
far = os.path.join(BOXES["10.0.0.99"], "storage", ".kodi", "addons", "skin.paragon")
os.makedirs(os.path.join(far, "720p"))
open(os.path.join(far, "720p", "Home.xml"), "w").write("old")
open(os.path.join(far, "720p", "Old.xml"), "w").write("only there")
source, dest = "special://home/addons/skin.paragon/", "smb://10.0.0.99/Home/addons/skin.paragon/"
plan = transfer.survey(source)
assert plan.count == 6 and plan.skipped == 2, (plan.count, plan.skipped)
before = len(ssh.calls)
result = transfer.copy_tree(source, dest, plan=plan)
assert result.ok and result.done == 6, (result.status, result.done, result.failed)
assert open(os.path.join(far, "720p", "Home.xml")).read() == "<window/>"       # overwritten
assert open(os.path.join(far, "720p", "Old.xml")).read() == "only there"       # never deleted
assert not os.path.exists(os.path.join(far, ".git")) and not os.path.exists(os.path.join(far, "service.pyc"))
assert open(os.path.join(far, "media", "b.png")).read() == "B" * 2000
tars = [c for h, c in ssh.calls[before:] if c.startswith("tar ")]
cats = [c for h, c in ssh.calls[before:] if c.startswith("cat > ")]
assert len(tars) == 2 and len(cats) == 2, ssh.calls[before:]    # 720p/ and media/ in one each; the two alone singly
assert len(ssh.calls) - before <= 16, ssh.calls[before:]         # not a connection or more per file
assert transfer.extras(source, dest) == ["720p/Old.xml"]
# fetched back the other way, onto this box (Get from Office)
open(os.path.join(far, "media", "a.png"), "w").write("new from the office")
mine = os.path.join(storage, "copy")
result = transfer.copy_tree(dest, mine)
assert result.ok and open(os.path.join(mine, "media", "a.png")).read() == "new from the office"
assert sorted(os.listdir(os.path.join(mine, "720p"))) == ["Font.xml", "Home.xml", "Old.xml"]
# a box whose tar fails: a file at a time, and still all of it
ssh.broken = {"tar "}
open(os.path.join(skin, "media", "b.png"), "w").write("changed")
result = transfer.copy_tree(source, dest)
assert result.ok and result.done == 6 and open(os.path.join(far, "media", "b.png")).read() == "changed"
print("COPIED OK")
'''
    _run(code, tmp_path, {"10.0.0.99": office}, "COPIED OK")


def test_a_slot_named_after_the_add_on_on_another_box(tmp_path):
    """transfer.addon_name reads the far box's addon.xml through xbmcvfs.File; folders() lists a box's shares."""
    office = _box(tmp_path, "office", samba="[Home]\n path = /storage/.kodi\n[Userdata]\n path = /storage/.kodi/userdata\n")
    folder = os.path.join(office, "storage", ".kodi", "addons", "script.paragon.transit")
    os.makedirs(folder)
    open(os.path.join(folder, "addon.xml"), "w").write('<addon id="x" name="[B]Paragon[/B] Transit"/>')
    code = r'''
import transfer
assert transfer.addon_name("smb://10.0.0.99/Home/addons/script.paragon.transit/") == "Paragon Transit"
assert transfer.folders("smb://10.0.0.99/") == ["Home", "Userdata"]
assert transfer.folders("smb://10.0.0.99/Home/addons/") == ["script.paragon.transit"]
assert transfer.make_folder("smb://10.0.0.99/Home/addons/new.addon/deep/")
assert transfer.folder_exists("smb://10.0.0.99/Home/addons/new.addon/deep")
print("NAMED OK")
'''
    _run(code, tmp_path, {"10.0.0.99": office}, "NAMED OK")


PLACES = [
    {"id": "local", "name": "This box", "base": "special://home/addons/",
     "slots": [{"rel": "script.paragon.home", "name": "Paragon Home"}, {"rel": "script.paragontv", "name": "Paragon TV"},
               {"rel": "skin.paragon", "name": "The Skin"}, {"rel": "", "name": "Logs", "base": "special://home/temp/"},
               {"rel": "", "name": "Userdata", "base": "special://home/userdata/"}]},
    {"id": "office", "name": "Office", "base": "smb://10.0.0.99/Home/addons/",
     "slots": [{"rel": "script.paragon.home", "name": "Paragon Home"}, None, {"rel": "skin.paragon", "name": "The Skin"},
               None, None]},
    {"id": "bedroom", "name": "Bedroom", "base": "smb://10.0.0.35/Home/addons/", "slots": [None] * 5},
]


def _places(storage):
    folder = os.path.join(storage, ".kodi", "userdata", "addon_data", TRANSIT_ID)
    os.makedirs(folder, exist_ok=True)
    json.dump(PLACES, open(os.path.join(folder, "places.json"), "w"))
    return folder


def test_the_speed_dial_window_round_trip(tmp_path):
    """Transit's own speed dial (speed_dial.run, its Board, its SpeedDialWindow) on the WindowXMLDialog stand-in: what
    it shows goes out as window properties, and the remote comes back as Kodi tells a script: the focus moved first,
    then onAction (Kodi 17 WindowXML::OnAction), so arriving on the bottom card by Down already scrolls to slot 5 (the
    card's getFocusId is in speed_dial.SCROLL_AT), Down there goes to the box name (setFocusId), a click on it shows the
    next box, and Back closes the window for good."""
    _places(str(tmp_path / "here" / "storage"))
    code = r'''
sent = []
answers = [{"event": "action", "id": 4, "focus": 9202}, {"event": "action", "id": 4, "focus": 9203},
           {"event": "action", "id": 4, "focus": 9204}, {"event": "action", "id": 4, "focus": 9204},
           {"event": "click", "control": 9400, "focus": 9400}, {"event": "action", "id": 92, "focus": 9201}]
class Dialogs:
    def call(self, op, **fields):
        assert op == "dialog" and fields["kind"] == "window", (op, fields)
        sent.append(fields)
        return answers.pop(0) if fields["open"] else {"event": "closed"}
modules, deliver = kodi.build(Bridge(), storage, ADDON, os.path.join(TMP, "ptv"), stop, dialogs=Dialogs(), ssh=ssh)
kodi.base.install(modules)
import gui, speed_dial
from transit import ParagonTransit
app = ParagonTransit()
speed_dial.run(app, gui.ControlPanel(app))
shown = [s for s in sent if s["open"]]
assert shown[0]["xml"].endswith("1080i/script.paragon.transit.SpeedDial.xml")
assert shown[0]["properties"]["transit.box.name"] == "<  Office  >" and "focus" not in shown[0]
assert shown[0]["properties"]["transit.left1.name"] == "Paragon Home"
assert shown[0]["properties"]["transit.right2.name"] == "(not set)"
assert [s["properties"]["transit.number4"] for s in shown[:5]] == ["4", "4", "4", "5", "5"]   # scrolled on arrival
assert shown[3]["properties"]["transit.left4.name"] == "Userdata"
assert shown[4].get("focus") == 9400                                                      # down at the bottom
assert shown[5]["properties"]["transit.box.name"] == "<  Bedroom  >" and shown[5]["window"] != shown[4]["window"]
assert [s["open"] for s in sent] == [True] * 5 + [False, True, False]                      # closed, reopened, closed
print("WINDOW OK")
'''
    _run(code, tmp_path, {}, "WINDOW OK")


def test_the_window_as_kodi_places_it():
    """AddonWindow puts every label and button of Transit's XML where Kodi's rules do (tests/kodi_layout.py), with the
    skin's defaults (a button's textoffsetx 40, a label's aligny center) and colours."""
    from kodi_layout import controls
    from pr7tv.ui.addonwindow import AddonWindow
    xml = os.path.join(ADDON, "resources", "skins", "default", "1080i", "script.paragon.transit.SpeedDial.xml")
    media = os.path.join(ADDON, "resources", "skins", "default", "media")
    window = AddonWindow(xml, (media, os.path.join(ROOT, "pr7tv", "ui", "media")))
    expected = [(c["type"], round(c["x"]), round(c["y"]), round(c["width"]), round(c["height"])) for c in controls(xml)]
    found = [(c["type"], round(c["x"]), round(c["y"]), round(c["width"]), round(c["height"])) for c in window.controls]
    assert found == expected and len(found) == 34
    labels = [c for c in window.controls if c["type"] == "label"]
    assert {(c["font"], c["align"], c["aligny"]) for c in labels} == {(70, "center", "center"), (30, "left", "center"),
                                                                     (20, "left", "center")}
    assert {c["color"] for c in labels} == {"#ffe0873c", "#fff1f1f1", "#ff9c9c9c"}
    assert window.controls[0]["texture"].endswith("TRANSIT BG.png")
    box = [c for c in window.controls if c.get("id") == 9400][0]
    assert (box["x"], box["y"], box["width"], box["height"], box["offset_x"]) == (780, 96, 360, 52, 40)
    assert box["focus_texture"] == os.path.join(media, "ptvButtonFocus.png") and box["nofocus_texture"] == ""
    assert window.focus == 9201
    assert window.move(4) == 9202 and window.move(2) == 9302 and window.move(3) == 9301 and window.move(3) == 9400
    assert window.move(1) == 9201 and window.move(3) == 9201                     # its <onup> is itself
    window.properties = {"transit.number1": "2", "transit.left1.name": "The Skin"}
    texts = [c["text"] for c in window.view()["controls"] if c["type"] == "label"][:3]
    assert texts == ["2", "The Skin", ""]


def test_every_box_answers_what_transit_asks(tmp_path):
    """Transit's own reboot.py / status.py against a PR7-TV box's Kodi API (sentry/api.py on 8080) and its EventServer
    (UDP 9777): Box status (up, which Kodi, what's playing, free space, uptime, memory), Reboot (the box's callback,
    after the answer), the "Skin reloaded" notice (the box's screen) and Reload the skin (the builtin arrives)."""
    code = r'''
import time
from pr7tv.engine.library import EPISODES, LibraryItem
from pr7tv.sentry import api as sentry_api
import reboot, status
rebooted, notices, builtins = [], [], []
api = sentry_api.KodiApi(version="PR7-TV-0.0.98", name="office", cpu=lambda: "CPU0: 1%",
                         reboot=lambda: rebooted.append(time.monotonic()),
                         notify=lambda *args: notices.append(args), volume=lambda: (55.0, False))
api.set_playing({"type": "video", "file": "nfs://10.0.0.39/mnt/user/TELEVISION/Show One/1x01.mkv", "title": "Pilot",
                 "kind": "episode", "showtitle": "Show One", "season": 1, "episode": 1, "position": 60, "duration": 1300})
server = sentry_api.serve(api, port=0, host="127.0.0.1")
events = sentry_api.serve_events(builtins.append, port=0, host="127.0.0.1")
port, event_port = server.server_address[1], events.getsockname()[1]
office = {"id": "office", "name": "Office", "base": "smb://127.0.0.1/Home/addons/", "slots": [None] * 5}
found = status.check(office, port, "kodi", "")
assert found.online and found.version == "17.6", (found.why, found.version)
assert found.summary() == "Online - Playing Show One S01E01 Pilot", found.summary()
info = dict(found.info)
assert info["Free space"].endswith(" MB Free") and info["Free memory"].endswith("MB"), info
assert info["Up for"].endswith("Minutes"), info
assert reboot.send(office, "JSONRPC.Ping", port) == (True, "")
assert reboot.announce_reload(office, port) == (True, "")
assert notices == [("Paragon Transit", "Skin reloaded", "special://skin/media/menu/script.paragon.transit.png", 5.0)]
assert reboot.reload_skin(office, port, event_port=event_port) == (True, "")
asked = time.monotonic()
assert reboot.reboot(office, port) == (True, "")
for _ in range(50):
    if builtins and rebooted:
        break
    time.sleep(0.1)
assert builtins == ["ReloadSkin()"] and rebooted and rebooted[0] - asked >= 0.9     # after the answer went out
ok, why = reboot.send(office, "Nope.Nothing", port)
assert not ok and "Method not found" in why
nothing = sentry_api.KodiApi()
assert nothing.call("System.Reboot", {})[1] is not None                              # not a box: refused
print("ANSWERS OK")
'''
    _run(code, tmp_path, {}, "ANSWERS OK")


APP = r'''
import os, sys, json, time
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from pr7tv.ui.app import App
from pr7tv.ui.select import Select
from pr7tv.ui.transit import TransitLink
from pr7tv.transit import ICON
TMP = TMPDIR
data = os.path.join(TMP, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
storage = os.path.join(TMP, "here", "storage")
qt = QGuiApplication([])
app = App(data, windowed=True, schedule=False)
app.home_storage = storage
started = []

def pump(seconds, until=lambda: False):
    end = time.time() + seconds
    while time.time() < end and not until():
        app.redraw(); qt.processEvents(); time.sleep(0.02)
'''


def _app(code, tmp_path, marker):
    script = (APP + code).replace("ROOT", repr(ROOT)).replace("TMPDIR", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=180)
    assert marker in run.stdout, run.stdout[-3000:] + run.stderr[-6000:]


def test_transit_from_the_home_menu(tmp_path):
    """The home menu's Paragon Transit (skin.paragon's "Transit": RunAddOn) opens its speed dial in the app; the remote
    moves its focus by the XML and scrolls it as Transit says; holding a slot (C) gives its menu in Kodi's select
    dialog over TRANSIT SLOT BG.png; Back there brings the window back, Back again closes Transit. Its notices show
    its own logo."""
    pytest.importorskip("PySide6.QtQuick")
    _places(str(tmp_path / "here" / "storage"))
    code = r'''
link = TransitLink(app, storage=storage, socket_path=os.path.join(TMP, "t.sock"), spawn=False, service=False)
app.transit = link
try:
    app.redraw()
    while app.home.selected != "transit":
        app.key(Qt.Key.Key_Down, "")
    assert app.home.name == "Paragon Transit"
    app.key(Qt.Key.Key_Return, "")
    pump(30, lambda: link.window is not None and link.window.properties)
    window = app.view.rootObject().property("addonWindow")
    assert window["open"] and link.window.focus == 9201, window
    assert link.on_screen                                          # ParagonTransit.Running, from the add-on
    names = [c.get("text") for c in window["controls"] if c["type"] == "label"]
    assert "Paragon Home" in names and "The Skin" in names
    for _ in range(3):
        app.key(Qt.Key.Key_Down, "")
        pump(2, lambda: link.window_reply is not None)
    pump(1)
    assert link.window.focus == 9204 and link.window.properties["transit.number4"] == "5"
    app.key(Qt.Key.Key_C, "")                                      # held: slot 5's menu, this box's side
    pump(20, lambda: isinstance(app.dialog, Select) and app.dialog.open)
    assert isinstance(app.dialog, Select) and link.window is None, app.dialog
    app.redraw()
    assert app.view.rootObject().property("select")["transit"]      # TRANSIT SLOT BG.png
    app.key(Qt.Key.Key_Escape, "")
    pump(20, lambda: link.window is not None and link.window.properties and app.dialog is None)
    assert link.window is not None and link.window.focus == 9201     # a new window: its default control
    app.key(Qt.Key.Key_Backspace, "")
    pump(20, lambda: link.panel is None)
    assert link.panel is None and link.window is None and not link.on_screen
    assert not app.view.rootObject().property("addonWindow")["open"]
    link.handle({"op": "notify", "heading": "Paragon Transit", "message": "Office is offline", "seconds": 30,
                 "icon": ICON})
    shown = [app.note] + [note for note, _seconds in app.notes]
    assert any(n["message"] == "Office is offline" and n["image"] == ICON for n in shown), shown
    print("HOME MENU OK")
finally:
    if link.panel is not None:
        link.panel.kill()
    link.stop()
'''
    _app(code, tmp_path, "HOME MENU OK")


def test_transit_switched_and_configured_in_paragon_add_ons(tmp_path):
    """Paragon Add-ons' Paragon Transit: its switch starts and stops its service and is remembered (pr7tv_enabled in
    its settings.xml, where Kodi kept them); a box with Transit's data has it on until switched off. Configure is its
    own settings (its resources/settings.xml), saved where Kodi kept them, the switch kept."""
    pytest.importorskip("PySide6.QtQuick")
    _places(str(tmp_path / "here" / "storage"))
    code = r'''
from pr7tv.paragonhome.kodi import read_settings
from pr7tv.ui import transit
from pr7tv.ui.paragonaddons import ParagonAddons
assert transit.switched_on(storage)                                # it has Transit's boxes: on
TransitLink.start_process = lambda self: started.append(self.service_on) if self.service_on else None
link = TransitLink(app, storage=storage, socket_path=os.path.join(TMP, "t.sock"), spawn=True)
app.transit = link
assert started == [True] and link.service_on
app.addons_window = ParagonAddons(app._addons_on())
for _ in range(8):
    app.key(Qt.Key.Key_Down, "")                                   # past Paragon Home to Paragon Transit
rows = app.addons_window.view()["rows"]
assert rows[8]["label"] == "Paragon Transit" and rows[8]["focused"] and rows[8]["on"]
app.key(Qt.Key.Key_Return, "")                                     # off
assert not link.service_on and not app.addons_window.view()["rows"][8]["on"]
assert read_settings(transit.settings_file(storage))["pr7tv_enabled"] == "false" and not transit.switched_on(storage)
app.key(Qt.Key.Key_Return, "")                                     # on again
assert link.service_on and started == [True, True] and transit.switched_on(storage)
app.key(Qt.Key.Key_Down, ""); app.key(Qt.Key.Key_Return, "")      # its Configure
window = app.settings_window
assert window is not None and window.heading.endswith("Paragon Transit"), window and window.heading
assert window.values["router_address"] == "10.0.0.1" and window.values["rpc_user"] == "kodi"   # its defaults
window.saved = dict(window.values, router_address="10.0.0.254")
app._settings_closed()
saved = read_settings(transit.settings_file(storage))
assert saved["router_address"] == "10.0.0.254" and saved["pr7tv_enabled"] == "true"
assert transit.settings(storage)["device1_address"] == "10.0.0.39"
app.settings_action("RunScript(script.paragon.transit,action=status)")
assert link.panel is not None and link.panel.args[-1] == "action=status"
link.panel.kill(); link.panel.wait()
link.stop()
print("SWITCH OK")
'''
    _app(code, tmp_path, "SWITCH OK")


def test_browse_for_a_folder(tmp_path):
    """Dialog().browse(0, ...) ("Browse for it..."): this box's folders walked in the select dialog; Back is Kodi's
    cancel, which hands back the default it was given."""
    code = r'''
os.makedirs(os.path.join(storage, ".kodi", "addons", "skin.paragon"))
rows = []
class Dialogs:
    def __init__(self, answers):
        self.answers = answers
    def call(self, op, kind, **fields):
        rows.append(fields["labels"])
        return self.answers.pop(0)
def browse(answers):
    modules, deliver = kodi.build(Bridge(), storage, ADDON, os.path.join(TMP, "ptv"), stop, dialogs=Dialogs(answers))
    return modules["xbmcgui"].Dialog().browse(0, "Slot 1", "files", "", False, False, "smb://x/")
assert browse([0, 2, 2, 1]) == storage + "/.kodi/addons/"          # Home folder, .kodi, addons, choose
assert rows[0] == ["Home folder", "Root filesystem"] and rows[1][:2] == ["..", "Choose this folder"]
assert rows[3] == ["..", "Choose this folder", "skin.paragon"]
assert browse([0, -1]) == "smb://x/"                                # backed out: the default
print("BROWSE OK")
'''
    _run(code, tmp_path, {}, "BROWSE OK")
