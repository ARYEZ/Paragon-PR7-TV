"""The screens' font: the box's Bebas Neue when the data folder has a readable one, else PR7-TV's own."""

import os
import shutil
import subprocess
import sys

import pytest

from pr7tv.ui.fonts import BUNDLED, metrics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(data):
    pytest.importorskip("PySide6.QtGui")
    code = ("import sys, os; sys.path.insert(0, %r); os.environ['QT_QPA_PLATFORM'] = 'offscreen'\n"
            "from PySide6.QtGui import QGuiApplication\n"
            "app = QGuiApplication([])\n"
            "from pr7tv.ui.fonts import load_font\n"
            "print('LOADED', *load_font(%r), sep='|')\n" % (ROOT, data))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    line = [line for line in run.stdout.splitlines() if line.startswith("LOADED")]
    assert line, run.stdout + run.stderr
    return line[0].split("|")[1:]


def test_the_boxes_font_when_its_there(tmp_path):
    os.makedirs(tmp_path / "fonts")
    shutil.copy(BUNDLED, tmp_path / "fonts" / "BebasNeue.ttf")       # stands in for the box's copy
    path, family = _load(str(tmp_path))
    assert path == str(tmp_path / "fonts" / "BebasNeue.ttf") and family == "Bebas Neue"


def test_a_box_font_qt_cant_read_falls_back_to_ours(tmp_path):
    os.makedirs(tmp_path / "fonts")
    (tmp_path / "fonts" / "BebasNeue.ttf").write_bytes(b"<html>not a font</html>")
    path, family = _load(str(tmp_path))
    assert path == BUNDLED and family == "Bebas Neue"


def test_no_box_font(tmp_path):
    assert _load(str(tmp_path))[0] == BUNDLED


def test_metrics_of_the_bundled_font():
    assert metrics(BUNDLED) == {"upm": 1000, "ascender": 912, "descender": -300, "height": 1200}
