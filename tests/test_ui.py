"""The screens draw: the QML loads without errors, the info bar over the picture, the guide; the app runs."""

import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def test_screenshots_render(tmp_path):
    pytest.importorskip("PySide6.QtQuick")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")
    run = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "screenshots.py"), str(tmp_path)],
                         capture_output=True, text=True, env=env, timeout=120)
    assert run.returncode == 0, run.stderr
    assert "QML" not in run.stderr and "Error" not in run.stderr, run.stderr
    from PySide6.QtGui import QImage
    info = QImage(str(tmp_path / "1-info-bar.png"))
    assert (info.width(), info.height()) == (1920, 1080)
    # the info bar's background is drawn over the picture at the top
    top = info.pixelColor(300, 120)
    assert top.red() < 40 and top.green() < 40 and top.blue() < 40
    for name in ("2-picture-with-channel-bug", "3-coming-up-next", "4-paused", "5-music-channel", "6-guide", "7-tune-in-later", "8-sidebar", "9-speed-dial", "10-select", "11-seasons", "12-episodes", "13-video-info", "14-favorite-show", "15-yes-no", "16-on-demand", "17-playback", "18-audio-settings", "19-slider"):
        assert os.path.getsize(str(tmp_path / (name + ".png"))) > 10000


def test_the_app_runs(tmp_path):
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, json
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from test_nfo import _episode
from pr7tv.ui.app import App

tmp = TMP
media = os.path.join(tmp, "media")
for n in range(1, 5):
    _episode(media, "Show %d" % n, 1, n, "Ep %d" % n, seconds=600, genre="Comedy" if n % 2 else "Drama")
data = os.path.join(tmp, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Comedy",
                                                          "Channel_2_type": "3", "Channel_2_1": "Drama"})
write_settings_file(os.path.join(data, "settings.xml"), {"InfoOnChange": "true", "SpeedDialChannel2": "1"}, sort=True)
json.dump({"video": [{"local": media, "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}]},
          open(os.path.join(data, "pr7tv.json"), "w"))
clock = [1_800_000_000.0]
qt = QGuiApplication([])
app = App(data, windowed=True, clock=lambda: clock[0])
app.station.scan()
assert app.turn_on()
app.redraw()
view = app.view.rootObject().property("view")
assert view["on"] and view["info"] and view["channel"] in (1, 2), view
start = app.station.tv.current

def open_guide():                                  # the sidebar's first row, once it has slid out
    assert app.key(Qt.Key.Key_C, "") and app.sidebar.open
    app.redraw()
    sidebar = app.view.rootObject().property("sidebar")
    assert sidebar["open"] and sidebar["label"] == "EPG Guide" and sidebar["clock"], sidebar
    assert sidebar["time_left"].count(":") == 2, sidebar
    assert app.key(Qt.Key.Key_Return, "") and not app.sidebar.open and not app.guide.open
    clock[0] += 0.3
    app.redraw()
    return app.guide.open
clock[0] += 3
assert app.key(Qt.Key.Key_Up, "")
assert app.station.tv.current != start
clock[0] += 3
assert open_guide()
app.redraw()
guide = app.view.rootObject().property("guide")
assert guide["open"] and len(guide["rows"]) == 5 and guide["rows"][2]["number"] == app.station.tv.current, guide
assert app.key(Qt.Key.Key_Right, "") and app.key(Qt.Key.Key_Return, "") and not app.guide.open
app.redraw()
note = app.view.rootObject().property("note")
assert note and note["message"].startswith("Tune in at "), note    # the next show isn't on yet
assert open_guide() and app.key(Qt.Key.Key_Escape, "") and not app.guide.open and app.station.on
clock[0] += 8
app.redraw()
assert app.view.rootObject().property("note") is None
# the sidebar: Down to Speed Dial; channel slot 2 holds channel 1
for key in (Qt.Key.Key_M, Qt.Key.Key_Down, Qt.Key.Key_Return):
    assert app.key(key, "")
clock[0] += 0.3
app.redraw()
assert app.speed_dial.open
dial = app.view.rootObject().property("speedDial")
assert dial["open"] and dial["focus"] == 0 and dial["channels"] == ["", "", "", ""], dial
for key in (Qt.Key.Key_Right, Qt.Key.Key_Down, Qt.Key.Key_Return):
    assert app.key(key, "")
assert not app.speed_dial.open and app.station.tv.current == 1
# slot 3 is empty: assigned the current channel through Kodi's select dialog
clock[0] += 3
for key in (Qt.Key.Key_M, Qt.Key.Key_Down, Qt.Key.Key_Return):
    assert app.key(key, "")
clock[0] += 0.3
app.redraw()
assert app.speed_dial.open and app.speed_dial.focus == 9302           # where it was closed
assert app.key(Qt.Key.Key_Down, "") and app.key(Qt.Key.Key_Return, "") and app.dialog
app.redraw()
select = app.view.rootObject().property("select")
rows = app.view.rootObject().property("selectRows")
assert select["open"] and select["heading"] == "Assign Channel" and rows[0] == "Current Channel (1)", (select, rows)
assert app.key(Qt.Key.Key_Return, "") and app.key(Qt.Key.Key_Down, "")   # fading out: swallowed
clock[0] += 0.2
app.redraw()
assert app.dialog is None and app.speed_dial.channels == {2: 1, 3: 1} and app.speed_dial.open
assert app.key(Qt.Key.Key_Escape, "") and not app.speed_dial.open
assert app.key(Qt.Key.Key_3, "3") and app.station.tv.current == 1      # the number key goes by it at once
app.redraw()
assert app.view.rootObject().property("note")["heading"] == "Speed Dial 3"
# show slot 3: assigned from the library's shows, then its seasons and episodes
clock[0] += 3
for key in (Qt.Key.Key_M, Qt.Key.Key_Down, Qt.Key.Key_Return):
    assert app.key(key, "")
clock[0] += 0.3
app.redraw()
assert app.key(Qt.Key.Key_Left, "") and app.speed_dial.focus == 9203 and app.key(Qt.Key.Key_Return, "")
assert app.dialog.heading == "Select Show for Slot 3" and app.dialog.labels == ["Show 1", "Show 2", "Show 3", "Show 4"]
assert app.key(Qt.Key.Key_Down, "") and app.key(Qt.Key.Key_Return, "")
clock[0] += 0.2
app.redraw()
assert app.speed_dial.shows["3"]["title"] == "Show 2"
assert app.key(Qt.Key.Key_Return, "") and not app.speed_dial.open and app.episodes
app.redraw()
episodes = app.view.rootObject().property("episodes")
assert episodes["open"] and episodes["seasons"] == [{"label": "Season 1", "label2": "(1 episodes)"}], episodes
assert app.key(Qt.Key.Key_Return, "")
app.redraw()
episodes = app.view.rootObject().property("episodes")
assert episodes["window"] == "episodes" and episodes["episodes"][0]["label"] == "02. EP 2", episodes
# Special Programming: the episode plays in place of the channel, then back to the channel, live
tv = app.station.tv
before = (tv.current, tv.playing_index)
assert app.key(Qt.Key.Key_Return, "") and app.episodes is None
app.redraw()
assert app.view.rootObject().property("note")["message"] == "Special Programming"
assert tv.preempting and app.player.path.endswith(".mkv") and "Show 2" in app.player.path
clock[0] += 601                                   # the episode (600 s) plays out
app.redraw()
assert app.view.rootObject().property("note")["message"].startswith("Returning to live programming")
assert tv.preempting
clock[0] += 1
app.redraw()
assert not tv.preempting and tv.current == before[0] and app.player.path != tv.on_demand
# and X goes back at once from a second one
assert app.key(Qt.Key.Key_X, "") is True and app.station.on is False
app.station.turn_on()
app.redraw()
tv = app.station.tv
tv.last_action = 0
app.special_programming(app.station.library.items[0].file)
assert tv.preempting and app.key(Qt.Key.Key_X, "")
clock[0] += 1
app.redraw()
assert not tv.preempting and app.station.on
# Silence and Blackout (rows 7 and 8, going up from the first round the end)
clock[0] += 3
for key in (Qt.Key.Key_S, Qt.Key.Key_Up, Qt.Key.Key_Up, Qt.Key.Key_Up, Qt.Key.Key_Return):
    assert app.key(key, "")
assert app.key(Qt.Key.Key_Up, "") and app.after_sidebar   # sliding out: keys are swallowed
clock[0] += 0.3
app.redraw()
def note_shown(message, within=15.0):
    """Kodi's toasts queue: wait (on the test clock) until this one is on screen."""
    waited = 0.0
    while waited <= within:
        note = app.view.rootObject().property("note")
        if note and note["message"] == message:
            return True
        clock[0] += 0.5
        waited += 0.5
        app.redraw()
    return False

assert app.player.muted and note_shown("Muted")
for key in (Qt.Key.Key_S, Qt.Key.Key_Up, Qt.Key.Key_Up, Qt.Key.Key_Return):
    assert app.key(key, "")
clock[0] += 0.3
app.redraw()
assert app.view.rootObject().property("blackout") and note_shown("Blackout Activated")
# Favorites (the third row): add a show from the library with Kodi's multiselect, then clear with yes / no
def press(*keys, wait=0.0):
    for key in keys:
        assert app.key(key, "")
    clock[0] += wait
    app.redraw()

press(Qt.Key.Key_S, Qt.Key.Key_Down, Qt.Key.Key_Down, Qt.Key.Key_Return, wait=0.3)
assert app.dialog.heading == "Favorite Shows (0 shows)"
press(Qt.Key.Key_Return, wait=0.2)                                       # Manage Favorite Shows
press(Qt.Key.Key_Return, wait=0.2)                                       # Add Show from Library
assert app.dialog.multi and app.dialog.labels[0] == "Show 1 (1 episodes)"
press(Qt.Key.Key_Return, Qt.Key.Key_Right)                              # tick Show 1, over to OK
assert app.view.rootObject().property("select")["on_button"]
press(Qt.Key.Key_Return, wait=0.2)
assert app.favorites.shows == ["Show 1"]
assert note_shown("Added 1 shows to favorites")
assert app.dialog.heading == "Manage Favorite Shows" and app.dialog.labels[5] == "Clear All"
for _ in range(5):
    press(Qt.Key.Key_Down)
press(Qt.Key.Key_Return, wait=0.2)
confirm = app.view.rootObject().property("confirm")
assert confirm["open"] and confirm["heading"] == "Clear All" and confirm["text"] == "Remove all favorite shows?"
press(Qt.Key.Key_Return, wait=0.3)                                       # Yes has the focus
assert app.favorites.shows == [] and app.dialog.heading == "Manage Favorite Shows"
press(Qt.Key.Key_Escape, wait=0.2)
press(Qt.Key.Key_Escape, wait=0.2)
assert app.dialog is None and app.flow is None
# a favorite's pop-up: Select jumps to its channel
app.favorites.show_popup("Show 1", 2, 120, "show 1")
app.redraw()
assert app.view.rootObject().property("favorite")["channel"] == 2
tv = app.station.tv
tv.last_action = 0
press(Qt.Key.Key_Return)
assert tv.current == 2 and app.favorites.popup is None
clock[0] += 3
# On Demand (the fourth row): Kodi's file browser over the video shares; a file plays as Special Programming
press(Qt.Key.Key_S, Qt.Key.Key_Down, Qt.Key.Key_Down, Qt.Key.Key_Down, Qt.Key.Key_Return, wait=0.3)
browser = app.view.rootObject().property("browser")
assert app.browser and browser["open"] and app.view.rootObject().property("browserRows") == ["TELEVISION"], browser
press(Qt.Key.Key_Return)
assert app.browser.view()["labels"] == ["..", "Show 1", "Show 2", "Show 3", "Show 4"]
for key in (Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Down):
    press(key)
assert app.browser.view()["labels"][1].endswith(".mkv")
press(Qt.Key.Key_Return, wait=0.3)
assert app.browser is None and app.station.tv.preempting and "Show 1" in app.player.path
press(Qt.Key.Key_X, wait=1.0)
assert not app.station.tv.preempting
clock[0] += 3
# Playback (the fifth row): the panel, Video settings' zoom through Kodi's slider pop-up, then the audio page
press(Qt.Key.Key_S, Qt.Key.Key_Down, Qt.Key.Key_Down, Qt.Key.Key_Down, Qt.Key.Key_Down, Qt.Key.Key_Return, wait=0.3)
playback = app.view.rootObject().property("playback")
assert playback["open"] and playback["focus"] == "video" and not playback["page"]["open"], playback
press(Qt.Key.Key_Return)                                                  # Video
assert app.playback.page.heading == "Video settings"
press(Qt.Key.Key_Return)                                                  # Zoom amount: the pop-up
for _ in range(5):
    press(Qt.Key.Key_Right)
assert app.player.settings["zoom"] == 1.05                               # applied as it slides
assert app.view.rootObject().property("playback")["popup"]["text"] == "1.05"
press(Qt.Key.Key_Return, wait=0.35)
assert app.playback.popup is None and app.playback.page.rows[0]["value"] == "1.05"
press(Qt.Key.Key_Backspace, Qt.Key.Key_Down, Qt.Key.Key_Return)          # back to the panel, Audio
assert app.playback.page.heading == "Audio and subtitle settings"
press(Qt.Key.Key_Right, Qt.Key.Key_Right)                                # amplification, in place
assert app.player.settings["amplification"] == 2.0
press(Qt.Key.Key_Down, Qt.Key.Key_Down, Qt.Key.Key_Return)               # Audio stream: a select dialog
assert app.dialog.heading == "Audio stream" and app.dialog.labels == ["None"]
press(Qt.Key.Key_Escape, wait=0.2)
press(Qt.Key.Key_Down, Qt.Key.Key_Down, Qt.Key.Key_Return)               # Enable subtitles: off
assert app.player.settings["subtitles"] is False
press(Qt.Key.Key_Escape, Qt.Key.Key_Escape)
assert not app.playback.open
clock[0] += 3
# Video Info (the last row, Up from the first): opens, and any arrow closes it
for key in (Qt.Key.Key_S, Qt.Key.Key_Up, Qt.Key.Key_Return):
    assert app.key(key, "")
clock[0] += 0.3
app.redraw()
assert app.video_info.open and app.view.rootObject().property("videoInfo")["open"]
assert app.key(Qt.Key.Key_5, "5") and app.video_info.open        # other keys do nothing
assert app.key(Qt.Key.Key_Left, "") and not app.video_info.open
clock[0] += 3
app.redraw()
assert app.key(Qt.Key.Key_P, "") and app.player.is_paused()
app.redraw()
assert app.view.rootObject().property("view")["paused"]
assert app.key(Qt.Key.Key_P, "") and not app.player.is_paused()
clock[0] += 650                                   # past the item's end: the stand-in moves on
app.tv_tick()
assert app.player.is_playing()
assert app.key(Qt.Key.Key_Escape, "") and not app.station.on
app.redraw()
print("APP OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "APP OK" in run.stdout, run.stdout + run.stderr


def test_the_day_plan_runs_maintenance_in_the_background(tmp_path):
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, json, time
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from pr7tv.engine.schedule import Step
from test_nfo import _episode
from pr7tv.ui.app import App

tmp = TMP
media = os.path.join(tmp, "media")
for n in range(1, 3):
    _episode(media, "Show %d" % n, 1, n, "Ep %d" % n, seconds=600, genre="Comedy")
data = os.path.join(tmp, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Comedy"})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
json.dump({"video": [{"local": media, "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}]},
          open(os.path.join(data, "pr7tv.json"), "w"))
clock = [1_800_000_000.0]
qt = QGuiApplication([])
app = App(data, windowed=True, clock=lambda: clock[0], schedule=False)

class Scheduler:          # today's plan: maintenance, then First Startup (due while maintenance ran)
    def __init__(self):
        self.steps = [Step("Alpha", 1, "04:00", tasks=("VideoLibrary", "ForceReset"))]
    def due(self, now):
        steps, self.steps = self.steps, []
        return steps
    def maintenance_done(self, now):
        return [Step("Alpha", 2, "05:00", channel="1", tune=True)]
app.station.scheduler = Scheduler()
app.schedule_tick()
assert app.maintaining is not None
app.schedule_tick()                       # nothing more while it runs
app.maintaining.join(30)
app.redraw()
assert app.station.on and len(app.station.library.items) == 2
assert app.station.config.get("ForceChannelReset") == "false"   # set by maintenance, used up by the rebuild
seen = []
for _ in range(80):
    note = app.view.rootObject().property("note")
    if note and (not seen or seen[-1] != note["message"]):
        seen.append(note["message"])
    clock[0] += 1
    app.redraw()
assert seen == ["Phase 2: Maintenance - Alpha", "Updating video library...", "Channel reset scheduled for next startup",
                "Maintenance completed: Video Library Updated, Channel Reset Flag Set",
                "Phase 3: First Startup - Alpha"], seen
# the standalone box's update: PR7-TV restarts into it once the television is off, not before
flag = os.path.join(tmp, "next")
open(flag, "w").close()
app.restart_when = flag
codes = []
app.quit = lambda code=0: codes.append(code)
app.tv_tick()
assert codes == []
app.station.turn_off()
app.tv_tick()
assert codes == [75], codes
print("PLAN OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "PLAN OK" in run.stdout, run.stdout + run.stderr


def test_no_channel_to_show_says_so(tmp_path):
    """Overlay.validateChannels: Kodi's OK dialog with Paragon TV's 30038, not a black screen."""
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys
sys.path[:0] = [ROOT]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from pr7tv.ui.app import App
data = os.path.join(TMP, "data"); os.makedirs(os.path.join(data, "cache"))
write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Comedy"})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
clock = [1_800_000_000.0]
qt = QGuiApplication([])
app = App(data, windowed=True, clock=lambda: clock[0], schedule=False)
assert app.turn_on() is False
app.redraw()
confirm = app.view.rootObject().property("confirm")
assert app.dialog is not None and "Unable to populate channels" in str(app.dialog.view())
app.key(Qt.Key.Key_Return, "")
for _ in range(10):
    clock[0] += 0.1
    app.redraw()
assert app.dialog is None and app.flow is None
print("ERROR OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "ERROR OK" in run.stdout, run.stdout + run.stderr


def test_starting_up_follows_the_day_plan(tmp_path):
    """A box started while the day plan has the television off stays off (a power cut during the working day)."""
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, datetime
sys.path[:0] = [ROOT]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from pr7tv.ui.app import App
data = os.path.join(TMP, "data"); os.makedirs(os.path.join(data, "cache"))
write_settings_file(os.path.join(data, "settings2.xml"), {})
write_settings_file(os.path.join(data, "settings.xml"), {"EnablePresetSystem": "true", "MondayPreset": "1"}, sort=True)
noon = datetime.datetime(2026, 12, 7, 12, 0).timestamp()          # a Monday, Alpha: off 07:15-16:15
evening = datetime.datetime(2026, 12, 7, 20, 0).timestamp()
qt = QGuiApplication([])
assert App(data, windowed=True, clock=lambda: noon).plan_has_it_on() is False
assert App(data, windowed=True, clock=lambda: evening).plan_has_it_on() is True
assert App(data, windowed=True, clock=lambda: noon, schedule=False).plan_has_it_on() is True
print("PLAN START OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "PLAN START OK" in run.stdout, run.stdout + run.stderr


def test_the_home_screen_while_the_television_is_off(tmp_path):
    """skin.paragon's home screen: up while the television is off; Paragon TV starts it."""
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, json
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from test_nfo import _episode
from pr7tv.ui.app import App
media = os.path.join(TMP, "media")
for n in range(1, 3):
    _episode(media, "Show %d" % n, 1, n, "Ep %d" % n, seconds=600, genre="Comedy")
data = os.path.join(TMP, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Comedy"})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
json.dump({"video": [{"local": media, "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}]},
          open(os.path.join(data, "pr7tv.json"), "w"))
clock = [1_800_000_000.0]
qt = QGuiApplication([])
app = App(data, windowed=True, clock=lambda: clock[0], schedule=False)
app.station.scan()
app.redraw()
home = lambda: app.view.rootObject().property("home")
assert home()["open"] and home()["key"] == "paragontv" and home()["label"] == ""    # the mark says it
app.key(Qt.Key.Key_Down, ""); app.redraw()
assert home()["label"] == "Paragon Home"
app.key(Qt.Key.Key_Down, ""); app.redraw()
assert home()["label"] == "Paragon Transit"                # skin.paragon's "Transit" (tests/test_transit.py opens it)
app.key(Qt.Key.Key_Down, ""); app.key(Qt.Key.Key_Return, ""); app.redraw()
assert app.dialog is not None and app.dialog.heading == "Paragon Paradex"     # its menu
app.key(Qt.Key.Key_Escape, "")
for _ in range(5):
    clock[0] += 0.1
    app.redraw()
assert app.dialog is None and app.artwork is None
app.key(Qt.Key.Key_Down, ""); app.redraw()
assert home()["label"] == "Paragon Add-ons"
app.key(Qt.Key.Key_Down, ""); app.redraw()
assert home()["label"] == "Settings"                       # round the menu (no LibreELEC item since 0.0.75)
app.key(Qt.Key.Key_Return, ""); app.redraw()
assert app.dialog is not None and app.dialog.view()["heading"] == "Settings"
app.key(Qt.Key.Key_Escape, "")
for _ in range(5):
    clock[0] += 0.1
    app.redraw()
assert app.dialog is None and not app.off_dialog
app.key(Qt.Key.Key_Down, ""); app.redraw()
assert home()["label"] == "Reboot"                         # right after Settings (the owner, 2026-12-12)
app.key(Qt.Key.Key_Return, ""); app.redraw()
assert app.dialog is not None and app.dialog.view()["heading"] == "Reboot"    # asked first (a try-out: only says so)
app.key(Qt.Key.Key_Escape, "")
for _ in range(5):
    clock[0] += 0.1
    app.redraw()
app.key(Qt.Key.Key_Down, ""); app.redraw()
assert home()["key"] == "paragontv"
app.key(Qt.Key.Key_Return, ""); app.redraw()
assert app.station.on and not home()["open"]
app.station.turn_off(); app.redraw()
assert home()["open"] and home()["key"] == "paragontv"
print("HOME OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "HOME OK" in run.stdout, run.stdout + run.stderr


def test_the_volume_keys(tmp_path):
    """Kodi's volume keys, which Paragon TV left to Kodi: a remote's volume buttons, + / -, F10 / F9 / F8, on the
    home screen and over the television, a 1/90 step a press, unmuted on the way, skin.paragon's volume bar
    (Player.Volume in dB, "Muted" at -60.0 dB, "passed" while passed through) for 1 s."""
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, json
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from test_nfo import _episode
from pr7tv.ui.app import App
media = os.path.join(TMP, "media")
_episode(media, "Show 1", 1, 1, "Ep 1", seconds=600, genre="Comedy")
data = os.path.join(TMP, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Comedy"})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
json.dump({"video": [{"local": media, "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}]},
          open(os.path.join(data, "pr7tv.json"), "w"))
clock = [1_800_000_000.0]
qt = QGuiApplication([])
app = App(data, windowed=True, clock=lambda: clock[0], schedule=False)
app.station.scan()
bar = lambda: (app.redraw(), app.view.rootObject().property("volumeBar"))[1]
player = app.player
assert not bar()["open"]
assert player.kodi_volume == 55.0                                  # it starts at -27 dB (the owner's choice)
app.show_volume_bar()
assert bar()["label"] == "-27.0 dB"
clock[0] += 1.01
app.set_volume(100)
# on the home screen (the television off): the remote's volume down, twice
assert app.key(Qt.Key.Key_VolumeDown, "") and app.key(Qt.Key.Key_Minus, "-")
assert abs(player.kodi_volume - (100 - 200 / 90)) < 1e-9, player.kodi_volume
assert bar() == {"open": True, "label": "-1.3 dB"}, bar()
clock[0] += 1.01
assert not bar()["open"]                                          # 1 s after the last press
assert app.turn_on()
assert app.key(Qt.Key.Key_F10, "") and abs(player.kodi_volume - (100 - 100 / 90)) < 1e-9
assert bar()["label"] == "-0.7 dB" and app.station.tv.current == 1   # the television didn't see the key
for _ in range(3):
    app.key(Qt.Key.Key_VolumeUp, "")
assert player.kodi_volume == 100 and bar()["label"] == "0.0 dB"
# a held key: X's repeats step at most every 0.11 s (LibreELEC's remote pace), a fresh press always
app.set_volume(50)
import time as _t
_t.sleep(0.12)                                                     # (the presses above were just now)
for _ in range(10):
    app.key(Qt.Key.Key_VolumeUp, "", repeat=True)                  # ten repeats in a blink
assert abs(player.kodi_volume - (50 + 100 / 90)) < 1e-9, player.kodi_volume
_t.sleep(0.12)
app.key(Qt.Key.Key_VolumeUp, "", repeat=True)
app.key(Qt.Key.Key_VolumeUp, "")                                   # a new press isn't held back
assert abs(player.kodi_volume - (50 + 300 / 90)) < 1e-9, player.kodi_volume
# Mute toggles (the bar shows the level, as Kodi's Player.Volume); a volume key unmutes
assert app.key(Qt.Key.Key_VolumeMute, "") and app.muted and player.muted
assert app.key(Qt.Key.Key_Plus, "+") and not app.muted and not player.muted
app.set_volume(0)
assert bar()["label"] == "Muted"                                   # the skin's -60.0 dB
player.playing_passthrough = lambda: True
assert app.key(Qt.Key.Key_VolumeUp, "") and player.kodi_volume == 0 and bar()["label"] == "passed"
print("VOLUME OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "VOLUME OK" in run.stdout, run.stdout + run.stderr


def test_paragon_tvs_settings_from_the_home_screen(tmp_path):
    """Home -> Paragon Add-ons (window 1115) -> Configure: Kodi's add-on settings dialog on Paragon TV's settings.xml;
    a change typed on the keyboard and one toggled, saved with OK into the data folder's settings.xml and taken up."""
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, json
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file, read_settings_file
from test_nfo import _episode
from pr7tv.ui.app import App
from pr7tv.ui.keyboard import Keyboard
media = os.path.join(TMP, "media")
_episode(media, "Show 1", 1, 1, "Ep 1", seconds=600, genre="Comedy")
data = os.path.join(TMP, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Comedy"})
write_settings_file(os.path.join(data, "settings.xml"), {"SonarrAPIKey": "kept", "EnableMasterPush": "true"}, sort=True)
json.dump({"video": [{"local": media, "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}]},
          open(os.path.join(data, "pr7tv.json"), "w"))
clock = [1_800_000_000.0]
qt = QGuiApplication([])
app = App(data, windowed=True, clock=lambda: clock[0], schedule=False)
key = lambda k, t="": app.key(getattr(Qt.Key, "Key_" + k), t)
def settle():
    for _ in range(5):
        clock[0] += 0.1
        app.redraw()
app.redraw()
while app.home.selected != "paragonaddons":
    key("Down")
key("Return")
app.redraw()
assert app.view.rootObject().property("paragonAddons")["open"]
key("Down"); key("Return")                             # Configure (Paragon TV)
app.redraw()
settings = app.view.rootObject().property("addonSettings")
assert settings["open"] and settings["heading"] == "Settings - Paragon TV", settings["heading"]
assert not app.view.rootObject().property("paragonAddons")["open"] or app.view.rootObject().property("paragonAddons")["covered"]
for _ in range(11):                                    # down the categories to Multi-Room Sync
    key("Down")
assert app.settings_window.definition.categories[app.settings_window.section][0] == "Multi-Room Sync"
key("Right")                                           # Enable Push to Satellites (on)
key("Down"); key("Return")                             # Satellite 1 IP Address: the keyboard
settle()
assert isinstance(app.dialog, Keyboard) and app.dialog.heading == "Satellite 1 IP Address"
app.redraw()
assert app.view.rootObject().property("addonSettings")["covered"]
for c in "10.0.0.95":
    app.key(0, c)
key("Return")                                          # Done
settle()
assert app.dialog is None and app.settings_window.values["SlaveIP1"] == "10.0.0.95"
key("Up"); key("Return")                               # push off
assert app.settings_window.values["EnableMasterPush"] == "false"
key("Left"); key("Left"); key("Return")                # the categories, then OK
assert app.settings_window is None
saved = read_settings_file(os.path.join(data, "settings.xml"))
assert saved["SlaveIP1"] == "10.0.0.95" and saved["EnableMasterPush"] == "false" and saved["SonarrAPIKey"] == "kept"
assert app.station.config.get("SlaveIP1") == "10.0.0.95"          # taken up at once
assert app.view.rootObject().property("paragonAddons")["open"]    # back in Paragon Add-ons
key("Escape")
assert app.addons_window is None
print("SETTINGS OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "SETTINGS OK" in run.stdout, run.stdout + run.stderr[-4000:]


def test_paragon_paradex_from_the_home_screen(tmp_path):
    """Home -> Paragon Paradex: its artwork for the library, in the background with Kodi's background bar, then
    the report (fanart.tv stood in for)."""
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, json, time
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine import artwork
from pr7tv.engine.config import write_settings_file
from test_nfo import _episode
from pr7tv.ui.app import App
media = os.path.join(TMP, "media")
_episode(media, "Show 1", 1, 1, "Ep 1", seconds=600, genre="Comedy")
open(os.path.join(media, "Show 1", "tvshow.nfo"), "w").write(
    '<tvshow><title>Show 1</title><uniqueid type="tvdb">81189</uniqueid></tvshow>')
data = os.path.join(TMP, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Comedy"})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
json.dump({"video": [{"local": media, "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}]},
          open(os.path.join(data, "pr7tv.json"), "w"))
answers = {"tvposter": [{"url": "https://fan/p.jpg", "lang": "en"}], "tvthumb": [{"url": "https://fan/l.jpg", "lang": "en"}],
           "showbackground": [{"url": "https://fan/f.jpg", "lang": ""}]}
def get(url):
    time.sleep(0.2)
    if "fanart.tv" in url:
        return json.dumps(answers).encode()
    if url.startswith("https://fan/"):
        return b"picture"
    raise OSError("no")
artwork._get = get
qt = QGuiApplication([])
app = App(data, windowed=True, schedule=False)
app.station.scan()
while app.home.selected != "paradex":
    app.key(Qt.Key.Key_Down, "")
app.key(Qt.Key.Key_Return, "")
assert app.dialog.heading == "Paragon Paradex", app.dialog
app.key(Qt.Key.Key_Return, "")                         # Download missing artwork
end = time.time() + 2
while time.time() < end and app.dialog is not None:
    app.redraw(); qt.processEvents(); time.sleep(0.05)
bar_seen = False
end = time.time() + 20
while time.time() < end and app.artwork is not None:
    app.redraw(); qt.processEvents(); time.sleep(0.05)
    bar_seen = bar_seen or app.view.rootObject().property("progressBar")["open"]
assert bar_seen and app.artwork is None
show = os.path.join(media, "Show 1")
assert sorted(f for f in os.listdir(show) if f.endswith(".jpg")) == ["fanart.jpg", "landscape.jpg", "poster.jpg"]
app.redraw()
note = app.view.rootObject().property("note")
assert note and note["message"] == "3 downloaded, 0 already there, 0 not found", note
print("PARADEX OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "PARADEX OK" in run.stdout, run.stdout + run.stderr[-4000:]


def test_channel_99s_pages_over_the_channel(tmp_path):
    """Channel 99 (pr7tv/channel99): its pages come up half a second after tuning, LOADING BG under them, and
    leaving the channel takes them down; the overlay draws them (Channel99.qml)."""
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, json
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickItem
from pr7tv.engine.config import write_settings_file
from test_nfo import _episode
from test_channel99 import stand_in_pages, StandInWeather, at_once
from pr7tv.channel99 import hub
from pr7tv.ui.app import App
media = os.path.join(TMP, "media")
_episode(media, "Show 1", 1, 1, "Ep 1", seconds=600, genre="Comedy")
_episode(media, "Show 2", 1, 1, "Ep 1", seconds=600, genre="Drama")
data = os.path.join(TMP, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Comedy",
                                                          "Channel_2_type": "3", "Channel_2_1": "Drama"})
write_settings_file(os.path.join(data, "settings.xml"), {"CurrentChannel": "1"}, sort=True)
json.dump({"video": [{"local": media, "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}]},
          open(os.path.join(data, "pr7tv.json"), "w"))
hub.CHANNEL = 1                    # a line-up of 99 channels is a lot to build: channel 1 plays the part
clock = [1_800_000_000.0]
qt = QGuiApplication([])
app = App(data, windowed=True, clock=lambda: clock[0], schedule=False)
app.station.scan()
assert app.turn_on()
assert app.channel99 is not None
app.channel99.pages, app.channel99.weather, app.channel99.run = stand_in_pages(), StandInWeather(), at_once
tv = app.station.tv
view = lambda: (app.redraw(), app.view.rootObject().property("view"))[1]
assert tv.current == 1
first = view()
assert first["channel99"]["props"]["PTV.Channel99"] == "true"
assert first["channel99"]["props"].get("PTV.Calendar", "") != "true"       # half a second first
clock[0] += 0.6
shown = view()["channel99"]
assert shown["props"]["PTV.Calendar"] == "true" and shown["props"]["PTV.Weather"] == "true"
assert shown["props"]["PTV.Calendar.Today.Title"] == "item 0"
assert shown["time"] and shown["date"].endswith(", 2027")
pages = [item for item in app.view.rootObject().findChildren(QQuickItem) if item.metaObject().className().startswith("Channel99")]
assert pages and pages[0].property("props")["PTV.Calendar"] == "true"
tv.set_channel(2)
gone = view()
assert "channel99" not in gone, gone
assert app.channel99.get("PTV.Weather") == "false"
print("C99 OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "C99 OK" in run.stdout, run.stdout + run.stderr


def test_update_all_boxes_from_paragon_tvs_settings(tmp_path):
    """Settings -> Timer Services -> Update All Boxes Now (PR7-TV's own): asks first, then each satellite and this box
    in the background, a note for each."""
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, json, time
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from pr7tv.engine import satellites
from pr7tv.ui.addonsettings import Definition, read_strings
from pr7tv.ui.app import App
from pr7tv.ui.confirm import Confirm
base = os.path.join(ROOT, "pr7tv", "ui", "addons", "script.paragontv", "resources")
text = open(os.path.join(base, "settings.xml"), encoding="utf-8").read()
assert 'label="Update All Boxes Now (PR7-TV)" action="RunScript(pr7tv_update_all_boxes)"' in text
assert text.index("Push to Satellites (Manual)") < text.index("Update All Boxes Now")
data = os.path.join(TMP, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {})
write_settings_file(os.path.join(data, "settings.xml"), {"SlaveIP1": "10.0.0.35"}, sort=True)
asked = []
satellites.update_all = lambda config, notify: (asked.append(config.get("SlaveIP1")), notify("10.0.0.35: up to date (0.0.61)"))
qt = QGuiApplication([])
app = App(data, windowed=True, schedule=False)
app.settings_action("RunScript(pr7tv_update_all_boxes)")
app.redraw(); app.redraw()                  # the television is off: the question stays up (it was dropped till 0.0.78)
assert isinstance(app.dialog, Confirm) and app.dialog.view()["heading"] == "Update all boxes", app.dialog.view()
app.dialog = None
app.resume_flow(False)                      # No: nothing happens
time.sleep(0.2)
assert asked == []
app.settings_action("RunScript(pr7tv_update_all_boxes)")
app.dialog = None
app.resume_flow(True)
for _ in range(50):
    if app.notes_from_thread:
        break
    time.sleep(0.05)
assert asked == ["10.0.0.35"] and list(app.notes_from_thread) == ["10.0.0.35: up to date (0.0.61)"]
print("UPDATE ALL OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "UPDATE ALL OK" in run.stdout, run.stdout + run.stderr


def test_a_key_is_drawn_at_once_not_on_the_next_tick(tmp_path):
    """A key redraws the screen as soon as it's handled (the web remote's held keys come every 125 ms; on the 200 ms
    tick a list moved a row or two between frames and seemed to jump: the owner, 2026-12-10)."""
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, json
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from pr7tv.ui.app import App
data = os.path.join(TMP, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
qt = QGuiApplication([])
app = App(data, windowed=True, schedule=False)
for timer in app.timers:
    timer.stop()                                   # no ticks: only the key's own redraw
home = lambda: app.view.rootObject().property("home")
app.redraw(); qt.processEvents()
before = home()
app.key(Qt.Key.Key_Down, "")
qt.processEvents()
after = home()
assert after != before, (before, after)
# unchanged properties aren't set again, and a list's names only go to the screen when they change
shown = dict(app._shown)
app.redraw()
assert all(app._shown[name] is shown[name] for name in shown)
rows = ["Movie %04d" % n for n in range(1200)]
app.show("browserRows", rows)
kept = app._shown["browserRows"]
app.show("browserRows", list(rows))                 # the same names, a new list (as every redraw makes): not sent
assert app._shown["browserRows"] is kept
assert app.view.rootObject().property("browserRows")[1199] == "Movie 1199"
print("AT ONCE OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "AT ONCE OK" in run.stdout, run.stdout + run.stderr


def test_the_watchdog_says_where_the_screen_was_held_up(tmp_path):
    """watch_screen_thread: the screen's thread held up (here 1.2 s in a function of ours) is reported with how long
    and where (the owner's freezes, 2026-12-10)."""
    pytest.importorskip("PySide6.QtCore")
    code = r'''
import os, sys, time
sys.path.insert(0, ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QCoreApplication, QObject, QTimer, Signal
from pr7tv.ui.app import watch_screen_thread
qt = QCoreApplication([])
seen = []
class View(QObject):                         # with a window, as on the box (its thread stopped there, 0.0.67-0.0.78)
    frameSwapped = Signal()
view = View()
keep = watch_screen_thread(report=lambda seconds, where: seen.append((seconds, where)), view=view)
def hold_the_screen_up():
    time.sleep(1.2)
QTimer.singleShot(300, hold_the_screen_up)
QTimer.singleShot(2500, qt.quit)
qt.exec()
assert len(seen) == 1, seen
assert 1.0 < seen[0][0] < 1.6 and "hold_the_screen_up" in seen[0][1], seen
print("WATCHDOG OK")
'''.replace("ROOT", repr(ROOT))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert "WATCHDOG OK" in run.stdout, run.stdout + run.stderr


def test_the_preset_notices_at_launch(tmp_path):
    """Paragon TV's preset timer at Kodi's start: "10-Phase preset system started", then "Today's preset: <name>"
    (PTV Preset Timer, 3 s each), when the preset system is on (the owner, 2026-12-10)."""
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, time, datetime
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from pr7tv.ui.app import App
data = os.path.join(TMP, "data"); os.makedirs(data)
day = ["MondayPreset", "TuesdayPreset", "WednesdayPreset", "ThursdayPreset", "FridayPreset", "SaturdayPreset",
       "SundayPreset"][datetime.datetime.now().weekday()]
write_settings_file(os.path.join(data, "settings2.xml"), {})
write_settings_file(os.path.join(data, "settings.xml"), {"EnablePresetSystem": "true", day: "1"}, sort=True)
qt = QGuiApplication([])
app = App(data, windowed=True, schedule=True)
app.announce_presets()
first = app.note
assert first["heading"] == "PTV Preset Timer" and first["message"] == "10-Phase preset system started", first
for _ in range(100):
    if app.notes:
        break
    time.sleep(0.05)
note, seconds = app.notes[0]
assert note["message"] == "Today's preset: Alpha" and seconds == 3.0, note
off = os.path.join(TMP, "off"); os.makedirs(off)
write_settings_file(os.path.join(off, "settings2.xml"), {})
write_settings_file(os.path.join(off, "settings.xml"), {"EnablePresetSystem": "false"}, sort=True)
quiet = App(off, windowed=True, schedule=True)
quiet.announce_presets()
assert quiet.note is None
print("PRESETS OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "PRESETS OK" in run.stdout, run.stdout + run.stderr


def test_frame_pacing_counts_late_frames_while_moving():
    """FramePacing: frames at the screen's full rate are movement; one more than half a refresh late is a hitch;
    video alone (24 a second) isn't counted; once a minute with movement, a line for the log."""
    from pr7tv.ui.app import FramePacing
    now = [0.0]
    said = []
    pacing = FramePacing(60.0, clock=lambda: now[0], report=said.append)

    def frames(count, gap):
        for _ in range(count):
            now[0] += gap
            pacing.frame()
    frames(240, 1 / 24.0)                                   # video only: not movement
    assert pacing.frames == 0
    frames(120, 1 / 60.0)                                   # a list scrolling smoothly
    for _ in range(5):                                      # five frames 50 ms late
        frames(1, 0.05)
        frames(10, 1 / 60.0)
    now[0] = 61.0
    pacing.frame()
    assert said and "5 late" in said[0] and "the worst 50 ms" in said[0], said
    assert pacing.frames == 0


def test_frame_pacing_says_where_late_frames_spent_their_time():
    """The smoothness line splits a late frame's time: PR7-TV's work between frames, preparing, drawing (the video),
    waiting for the screen (the owner's box, 2026-12-12: often 30 frames a second while something moved)."""
    from pr7tv.ui.app import FramePacing
    now = [0.0]
    said = []
    pacing = FramePacing(60.0, clock=lambda: now[0], report=said.append, video_draw=lambda: 0.012)

    def frame(gui, sync, render, swap):
        now[0] += gui; pacing.before_sync()
        now[0] += sync; pacing.after_sync()
        pacing.before_render()
        now[0] += render; pacing.after_render()
        now[0] += swap; pacing.frame()
    for _ in range(100):
        frame(0.002, 0.001, 0.010, 0.0037)                  # on time: 16.7 ms
    for _ in range(30):
        frame(0.002, 0.001, 0.010, 0.0037)
        frame(0.004, 0.001, 0.025, 0.0033)                  # late: 33 ms, most of it drawing
    now[0] = 61.0
    pacing.frame()
    assert said and "30 late" in said[0], said
    assert "drawing 25 ms (video 12 ms)" in said[0] and "PR7-TV 4 ms" in said[0], said


def test_the_paragon_logo_is_the_skins():
    """Every notice's picture and the fallback art: the owner's chosen logo, skin.paragon's media/icon.png (1000 x
    563), not Paragon TV's older icon.png (1920 x 1080; the owner, 2026-12-12)."""
    pytest.importorskip("PySide6.QtGui")
    from PySide6.QtGui import QImage
    from pr7tv.ui.app import MEDIA
    image = QImage(os.path.join(MEDIA, "icon.png"))
    assert (image.width(), image.height()) == (1000, 563)


def test_a_remotes_back_left_and_right_while_a_channel_plays(tmp_path):
    """The owner's MELE remote (2026-12-12): Back (KEY_BACK, Qt's Key_Back) is Kodi's Back, as Backspace; Left with
    the info hidden skips back by Paragon TV's "Seek backward" (30 s); Right with it hidden says it can't skip
    forward on live TV (Overlay.handleLeftAction / handleRightAction); Back in the keyboard closes it."""
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, json
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from pr7tv.engine.config import write_settings_file
from test_nfo import _episode
from pr7tv.ui.app import App
from pr7tv.ui.keyboard import Keyboard
media = os.path.join(TMP, "media")
_episode(media, "Show 1", 1, 1, "Ep 1", seconds=1800, genre="Comedy")
data = os.path.join(TMP, "data"); os.makedirs(data)
write_settings_file(os.path.join(data, "settings2.xml"), {"Channel_1_type": "3", "Channel_1_1": "Comedy"})
write_settings_file(os.path.join(data, "settings.xml"), {}, sort=True)
json.dump({"video": [{"local": media, "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}]},
          open(os.path.join(data, "pr7tv.json"), "w"))
clock = [1_800_000_000.0]
qt = QGuiApplication([])
app = App(data, windowed=True, clock=lambda: clock[0], schedule=False)
app.player.clock = lambda: clock[0]
app.station.scan(); app.turn_on(); app.redraw()
clock[0] += 10; app.state.hide_info()
app.player.start, app.player.since = 600.0, clock[0]
app.key(Qt.Key.Key_Left, "")
assert abs(app.player.position() - 570.0) < 0.01, app.player.position()           # back 30 s
app.key(Qt.Key.Key_Right, "")
assert app.note and app.note["message"] == "Cannot skip forward on live TV", app.note
app.dialog = Keyboard("Name", "")
app.key(Qt.Key.Key_Back, "")
assert not app.dialog.open                                                          # Back closes the keyboard
app.dialog = None
clock[0] += 5
app.key(Qt.Key.Key_Back, "")
assert app.station.tv.stopped                                                       # Back: the television off
app.turn_on(); app.redraw()
app.open_guide()
app.key(Qt.Key.Key_PowerOff, "")                                                   # the remote's power button
app.redraw()
assert app.station.tv.stopped and not app.guide.open and app.home.selected == "paragontv"   # to the home screen
app.key(Qt.Key.Key_PowerOff, "")                                                   # there: nothing more
assert app.station.tv.stopped
print("REMOTE KEYS OK")
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert "REMOTE KEYS OK" in run.stdout, run.stdout[-2000:] + run.stderr[-4000:]


def test_a_usb_remotes_power_key_is_left_to_pr7tv(tmp_path):
    """system.remote_power: the udev rule that takes logind's "power-switch" tag off USB devices (the owner's
    remote's power button shut the box down, 2026-12-12), written once, the same as the image's."""
    from pr7tv.system import remote_power
    ran = []
    assert remote_power.ensure(str(tmp_path), run=lambda *a, **k: ran.append(a[0]))
    text = (tmp_path / remote_power.NAME).read_text()
    assert 'ENV{ID_BUS}=="usb", TAG-="power-switch"' in text and ran == [["udevadm", "control", "--reload-rules"]]
    assert not remote_power.ensure(str(tmp_path), run=lambda *a, **k: ran.append(a[0]))      # once
    image = os.path.join(ROOT, "live", "config", "includes.chroot", "etc", "udev", "rules.d", remote_power.NAME)
    assert open(image).read() == remote_power.RULE
