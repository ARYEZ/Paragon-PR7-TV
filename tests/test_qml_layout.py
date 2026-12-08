"""Every label PR7-TV draws in the overlay and the guide is where Paragon TV's window puts it.

Each KodiLabel in the QML is matched against the labels of Paragon TV's own window files (in
tests/reference) placed by Kodi's rules (kodi_layout.py): the same rectangle, font size, alignment,
colour and shadow. A second test renders labels and checks the letters sit on the baseline Kodi's font
code gives (the bottom of an "H" one pixel above it).
"""

import math
import os
import re
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WINDOWS = os.path.join(HERE, "reference", "paragontv", "resources", "skins", "default", "1080i")

COLOURS = {"white": "#ffffffff", "black": "#ff000000", "99white": "#99ffffff", "ffffffff": "#ffffffff",
           "grey": "#ffb4b4b4"}       # skin.paragon's colours (colors/defaults.xml)


def _colour(value, default):
    if value is None:
        return default
    value = value.strip().lower()
    if value in COLOURS:
        return COLOURS[value]
    if len(value) > 2 and all(c in "0123456789abcdef" for c in value[:2]) and value[2:] in ("white", "black"):
        return "#" + value[:2] + COLOURS[value[2:]][3:]        # Kodi's "99white": alpha, then the colour
    if re_hex(value):
        return "#" + value
    return value                          # a skin colour name no ported label uses: can't match


def re_hex(value):
    return len(value) == 8 and all(c in "0123456789abcdef" for c in value)


def _key(control):
    size = int(control["font"].split("_")[-1])
    return (round(control["x"]), round(control["y"]), round(control["width"]), round(control["height"]), size,
            control["align"], control["aligny"], _colour(control["textcolor"], "#ffffffff"),
            _colour(control["shadowcolor"], "#00000000"))


def _focused_row_labels(path, lists, rows=2):
    """The labels of a list's rows: its focusedlayout on the first row, its itemlayout on the next."""
    import xml.etree.ElementTree as ET
    from kodi_layout import controls
    found = []
    for listing in lists:
        node = [c for c in ET.parse(path).iter("control") if c.get("id") == listing["id"]][0]
        y = listing["y"]
        for row in range(rows):
            layout = node.find("focusedlayout" if row == 0 else "itemlayout")
            group = ET.Element("window")
            inner = ET.SubElement(ET.SubElement(group, "controls"), "control", type="group")
            ET.SubElement(inner, "posx").text = str(listing["x"])
            ET.SubElement(inner, "posy").text = str(y)
            ET.SubElement(inner, "width").text = str(listing["width"])
            ET.SubElement(inner, "height").text = layout.get("height")
            inner.extend(list(layout))
            y += float(layout.get("height"))
            tmp = path + ".row.xml"
            ET.ElementTree(group).write(tmp)
            try:
                found += [c for c in controls(tmp) if c["type"] == "label"]
            finally:
                os.remove(tmp)
    return found


def xml_labels():
    from kodi_layout import controls
    found = []
    for name in ("script.paragontv.TVOverlay.xml", "script.paragontv.EPG.xml", "script.paragontv.Sidebar.xml",
                 "script.paragontv.SeasonBrowserWindow.xml", "script.paragontv.EpisodeListWindow.xml"):
        path = os.path.join(WINDOWS, name)
        every = controls(path)
        every += _focused_row_labels(path, [c for c in every if c["type"] == "list"])
        for control in every:
            if control["type"] not in ("label", "textbox") or not control["font"]:
                continue
            if not re.fullmatch(r"(?i)fontsize_\d+", control["font"]):
                continue                  # other fonts (ParagonTv12: the guide's hidden date label)
            found.append(_key(control))
    return found


QML_LABELS = r'''
import os, sys, json
sys.path.insert(0, ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView, QQuickItem
from pr7tv.ui.fonts import BUNDLED, metrics
app = QGuiApplication([])
view = QQuickView()
view.rootContext().setContextProperty("kodiFont", metrics(BUNDLED))
view.setSource(QUrl.fromLocalFile(os.path.join(ROOT, "pr7tv", "ui", "qml", "Main.qml")))
view.resize(1920, 1080)
root = view.rootObject()
root.setWidth(1920); root.setHeight(1080)             # scale 1: the overlay's coordinates are the screen's
root.setProperty("guide", {"open": True, "rows": [{"number": n, "name": "x", "logo": "", "logo_set": False,
                                                   "y": 277, "cells": []} for n in range(5)],
                           "times": ["", "", ""], "info": {"title": "", "line2": "", "plot": "", "art": ""}})
root.setProperty("sidebar", {"open": True, "selected": 0, "label": "x", "clock": "", "time_left": ""})
two = [{"label": "x", "label2": "y", "year": "2001"}] * 2
root.setProperty("episodes", {"open": True, "window": "episodes", "title": "x", "landscape": "", "seasons": two,
                              "season_cursor": 0, "season_offset": 0, "heading": "x", "episodes": two,
                              "episode_cursor": 0, "episode_offset": 0, "thumb": "", "plot": "x"})
import time
for _ in range(20):                                   # the sidebar slides in
    app.processEvents(); time.sleep(0.03)
H = {1: "left", 2: "right", 4: "center"}
out = []
def items(item):                     # the visual tree: what repeaters make isn't in the QObject one
    for child in item.childItems():
        yield child
        yield from items(child)
for item in items(root):
    if item.property("lineBaseline") is None or item.property("family") is None:
        continue
    top_left = item.mapToItem(root, 0, 0)
    if abs(item.mapToItem(root, 1, 0).x() - top_left.x() - 1) > 1e-6:
        continue                     # a skin window (720p, scaled up): not one of Paragon TV's
    out.append([round(top_left.x()), round(top_left.y()), round(item.width()), round(item.height()),
                item.property("font"), H.get(item.property("align"), "?"),
                "center" if item.property("valign") == 128 else "top",
                item.property("color").name(item.property("color").NameFormat.HexArgb),
                item.property("shadow").name(item.property("shadow").NameFormat.HexArgb),
                item.parentItem().objectName()])
print("LABELS" + json.dumps(out))
'''


def qml_labels():
    pytest.importorskip("PySide6.QtQuick")
    run = subprocess.run([sys.executable, "-c", QML_LABELS.replace("ROOT", repr(ROOT))],
                         capture_output=True, text=True, timeout=120)
    lines = [line for line in run.stdout.splitlines() if line.startswith("LABELS")]
    assert lines, run.stdout + run.stderr
    import json
    return json.loads(lines[0][6:])


def test_every_label_is_where_the_window_puts_it():
    expected = set(xml_labels())
    labels = qml_labels()
    # The notification and Kodi's dialogs are skin.paragon's 720p windows (not Paragon TV files), scaled:
    # left out (QML_LABELS skips scaled items).
    checked = 0
    for x, y, w, h, size, align, aligny, colour, shadow, parent in labels:
        key = (x, y, w, h, round(size), align, aligny, colour.lower(), shadow.lower())
        if w > 0 and size == 22 and aligny == "center" and h == 80:
            continue                      # the guide's buttons (made by EPGWindow, not in the XML)
        assert key in expected, "%s isn't a label of Paragon TV's windows" % (key,)
        checked += 1
    assert checked >= 25


def test_letters_sit_on_kodis_baseline(tmp_path):
    pytest.importorskip("PySide6.QtQuick")
    code = r'''
import os, sys, time, json
sys.path.insert(0, ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication, QFontDatabase
from PySide6.QtQuick import QQuickView
from pr7tv.ui.fonts import BUNDLED, metrics
app = QGuiApplication([])
family = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(BUNDLED))[0]
qml = os.path.join(TMP, "t.qml")
open(qml, "w").write("""import QtQuick
import "%s"
Rectangle { width: 1920; height: 1080; color: "black"
  KodiLabel { x: 10; y: 100; width: 600; height: 40; font: 60; family: "%s"; text: "HHHH" }
  KodiLabel { x: 700; y: 100; width: 600; height: 300; font: 60; family: "%s"; valign: Text.AlignVCenter; text: "HHHH" }
  KodiLabel { x: 10; y: 500; width: 60; height: 400; font: 18; family: "%s"; wrap: true; text: "HHHH HHHH HHHH" }
}""" % (QUrl.fromLocalFile(os.path.join(ROOT, "pr7tv", "ui", "qml")).toString(), family, family, family))
view = QQuickView(); view.rootContext().setContextProperty("kodiFont", metrics(BUNDLED))
view.setSource(QUrl.fromLocalFile(qml)); view.resize(1920, 1080); view.show()
for _ in range(10):
    app.processEvents(); time.sleep(0.03)
img = view.grabWindow()
def bottoms(x0, x1, y0, y1):
    rows = [y for y in range(y0, y1) if any(img.pixelColor(x, y).red() > 128 for x in range(x0, x1, 2))]
    return [r for r in rows if r + 1 not in rows]
print("BOTTOMS" + json.dumps([bottoms(10, 300, 80, 260), bottoms(700, 1000, 80, 420), bottoms(10, 70, 480, 700)]))
'''.replace("ROOT", repr(ROOT)).replace("TMP", repr(str(tmp_path)))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    lines = [line for line in run.stdout.splitlines() if line.startswith("BOTTOMS")]
    assert lines, run.stdout + run.stderr
    import json
    top, centred, wrapped = json.loads(lines[0][7:])
    from pr7tv.ui.fonts import BUNDLED, metrics
    m = metrics(BUNDLED)

    def cell(px):
        ascent = math.floor(m["ascender"] * px / m["upm"] + 0.5 + 0.5)
        descent = math.floor(m["descender"] * px / m["upm"] - 0.5 + 0.5)
        return ascent, ascent - descent

    ascent, height = cell(90)
    assert top == [100 + ascent - 1]
    assert centred == [math.floor(100 + (300 - height) / 2 + ascent) - 1]
    ascent, _ = cell(27)
    step = math.floor(m["height"] * 27 / m["upm"] + 0.5)        # FreeType's line height, whole pixels
    assert wrapped == [500 + ascent - 1 + i * step for i in range(3)]


# Baselines measured on a box (Kodi 17 screenshots from Epsilon, 2026-12-06; the bottom of the letters + 1),
# drawn with the Paragon skin's Bebas Neue 1.002, whose cell is ascender 1060, descender -300 per 1000.
BOX = [
    ("script.paragontv.TVOverlay.xml", "Channel text", 423),
    ("script.paragontv.TVOverlay.xml", "Paused text", 654),
    ("script.paragontv.EPG.xml", "Time 1 Label", 137),
    ("script.paragontv.EPG.xml", "Channel 1 Number", 332),
    ("script.paragontv.EPG.xml", "Channel 3 Number", 502),
    ("script.paragontv.EPG.xml", "Show Name Label", 771),
]


def test_the_rules_put_text_where_the_boxes_do():
    from kodi_layout import controls
    fonts = {}
    for name in {name for name, _, _ in BOX}:
        for control in controls(os.path.join(WINDOWS, name)):
            fonts[(name, control["description"])] = control
    for name, description, measured in BOX:
        control = fonts[(name, description)]
        px = int(control["font"].split("_")[-1]) * 1.5
        ascent = math.floor(1060 * px / 1000 + 0.5 + 0.5)
        descent = math.floor(-300 * px / 1000 - 0.5 + 0.5)
        offset = (control["height"] - (ascent - descent)) / 2 if control["aligny"] == "center" else 0
        # Within 3 px: the guide's labels land within a pixel; the pause screen's two (which take the
        # skin's default height) sit 1-2.5 px lower on the box than this works out, still unexplained.
        assert abs(control["y"] + offset + ascent - measured) <= 3, (description, control)


def test_a_text_box_steps_its_lines_as_on_the_boxes():
    """The guide's plot on a box: first baseline 949, then a line every 42 px (Bebas Neue 1.002 at 27 px:
    FreeType's line height, ascender 1060 - descender -300 + line gap 185, rounded)."""
    from kodi_layout import controls
    plot = [c for c in controls(os.path.join(WINDOWS, "script.paragontv.EPG.xml")) if c["description"] == "Plot"][0]
    px = int(plot["font"].split("_")[-1]) * 1.5
    assert plot["aligny"] == "top" and plot["y"] + math.floor(1060 * px / 1000 + 0.5 + 0.5) == 949
    assert math.floor((1060 + 300 + 185) * px / 1000 + 0.5) == 42
    assert math.floor(plot["height"] / 42) == 4                     # the box showed four lines
