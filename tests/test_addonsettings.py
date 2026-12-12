"""Kodi's add-on settings dialog (ui/addonsettings.py) on Paragon TV's own settings.xml, as Kodi 17's
CGUIDialogAddonSettings runs it."""

import os

from pr7tv.ui.addonsettings import AddonSettings, Definition, kodi_markup, read_strings

BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pr7tv", "ui", "addons",
                    "script.paragontv", "resources")


def paragon_tv(values=None):
    definition = Definition(os.path.join(BASE, "settings.xml"),
                            read_strings(os.path.join(BASE, "language", "resource.language.en_gb", "strings.po")))
    return AddonSettings("Paragon TV", definition, values or {})


def row(window, label):
    return next(r for r in window.view()["rows"] if r["label"].startswith(label))


def test_the_categories_and_their_settings():
    w = paragon_tv({"AutoOff": "2", "ForceChannelReset": "true"})
    view = w.view()
    assert view["heading"] == "Settings - Paragon TV"
    assert [s["label"] for s in view["sections"]][:4] == ["General", "Visuals", "Tweaks", "Global Rules"]
    assert view["sections"][0]["current"] and w.area == "sections"
    assert row(w, "Force channel reset")["on"] is True
    assert row(w, "Auto-off Timer")["value"] == "60 min"                       # enum: the index's label
    assert [b["label"] for b in view["buttons"]] == ["OK", "Cancel", "Defaults"]


def test_moving_changing_and_saving():
    w = paragon_tv()
    w.down()                                                  # Visuals: shown at once
    assert w.view()["rows"][0]["label"] == "Show info when changing channels"
    w.up()
    w.right()                                                 # into the settings: the first one (an action)
    assert w.area == "settings" and w.settings[w.focus]["type"] == "action"
    w.down()                                                  # Force channel reset
    assert w.choose() is None and w.values["ForceChannelReset"] == "true"
    w.down(); w.right(); w.right()                            # Auto-off: two steps on
    assert w.values["AutoOff"] == "2"
    w.left()
    assert w.values["AutoOff"] == "1"
    w.up(); w.up()
    w.up()                                                    # round to the last one (Settings Folder hidden)
    assert w.settings[w.focus]["id"] == "ChannelSharing"
    w.left()                                                  # a radio: Left goes back to the categories
    assert w.area == "sections"
    w.left()                                                  # the categories' onleft: OK
    assert w.area == "buttons" and w.button == 0
    assert w.choose() == ("closed",) and w.saved["ForceChannelReset"] == "true" and w.saved["AutoOff"] == "1"


def test_conditions_follow_the_settings():
    w = paragon_tv()
    w._switch(11)                                             # Multi-Room Sync
    ip = next(i for i, s in enumerate(w.settings) if s.get("id") == "SlaveIP1")
    assert not w.enabled(ip)                                  # enable="eq(-2,true)": push is off
    w.values["EnableMasterPush"] = "true"
    assert w.enabled(ip)
    w._switch(3)                                              # Global Rules: all hidden until enabled
    assert len(w.view()["rows"]) == 2
    w.values["GlobalRulesEnabled" if "GlobalRulesEnabled" in w.values else w.settings[0]["id"]] = "true"
    assert len(w.view()["rows"]) > 2


def test_typing_a_value_and_cancelling():
    w = paragon_tv({"SlaveIP1": "10.0.0.35", "EnableMasterPush": "true"})
    w._switch(11)
    w.area, w.focus = "settings", next(i for i, s in enumerate(w.settings) if s.get("id") == "SlaveIP1")
    asked = w.choose()
    assert asked == ("ask", "Satellite 1 IP Address", "10.0.0.35", False, "SlaveIP1")
    w.answer("SlaveIP1", "10.0.0.95")
    assert row(w, "Satellite 1 IP Address")["value"] == "10.0.0.95"
    w.answer("SlaveIP1", None)                                # the keyboard cancelled: unchanged
    assert w.values["SlaveIP1"] == "10.0.0.95"
    assert w.cancel() == ("closed",) and w.saved is None


def test_defaults_and_kodis_markup():
    w = paragon_tv({"AutoOff": "3"})
    w.area, w.button = "buttons", 2
    w.choose()
    assert w.values["AutoOff"] == "0" and w.open              # Defaults: kept until OK
    assert kodi_markup("[COLOR FFCC5500]Phase[/COLOR] [B]1[/B]") == '<font color="#CC5500">Phase</font> <b>1</b>'


def test_only_the_rows_in_sight_are_drawn():
    """A long page (Rerack Presets: 375 rows) sends only the rows in sight and a list's height either side: making
    them all at each visit held the window up a second on the boxes (the owner, 2026-12-12). Scrolled down past its
    sliders, the focused row is still among them."""
    window = paragon_tv()
    labels = [section["label"] for section in window.view()["sections"]]
    for _ in range(labels.index("Rerack Presets")):
        window.down()
    assert len(window.rows()) > 300
    view = window.view()
    assert len(view["rows"]) < 40 and view["scroll"]["total"] > 10000
    window.right()                                            # into the settings
    for _ in range(40):
        window.down()
    view = window.view()
    focused = [row for row in view["rows"] if row["focused"]]
    assert len(focused) == 1 and 0 <= focused[0]["y"] < 303, focused
    assert len(view["rows"]) > 15                             # past the sliders, the rows below are still there
