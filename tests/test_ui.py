"""The overlay draws: the QML loads without errors and renders the info bar over the picture."""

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
    for name in ("2-picture-with-channel-bug", "3-coming-up-next", "4-paused", "5-music-channel"):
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
write_settings_file(os.path.join(data, "settings.xml"), {"InfoOnChange": "true"}, sort=True)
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
clock[0] += 3
assert app.key(Qt.Key.Key_Up, "")
assert app.station.tv.current != start
clock[0] += 3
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
