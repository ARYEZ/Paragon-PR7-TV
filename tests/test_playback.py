"""Playback's settings (ui/playback.py): Kodi's formats, the pages' keys, and what's remembered per file."""

import json

from pr7tv.ui.playback import DEFAULTS, Playback, Store, format_delay, mpv_zoom, stream_label


def test_kodis_formats():
    assert format_delay(0.0) == "0.000s" and format_delay(0.01) == "0.000s"
    assert format_delay(-0.025) == "Delayed by: 0.025s" and format_delay(0.5) == "Ahead by: 0.500s"
    assert stream_label("eng", "", 0, 2) == "English (1/2)"
    assert stream_label("", "Commentary", 1, 2) == "Unknown - Commentary (2/2)"
    assert mpv_zoom(1.0) == 0.0 and abs(mpv_zoom(2.0) - 1.0) < 1e-9


def test_settings_are_remembered_per_file_and_made_default(tmp_path):
    store = Store(str(tmp_path))
    pb = Playback(store)
    assert pb.file_started("a.mkv") == DEFAULTS
    pb.settings["zoom"] = 1.25
    pb.file_started("b.mkv")                                   # a's zoom kept for a
    assert pb.settings["zoom"] == 1.0
    assert pb.file_started("a.mkv")["zoom"] == 1.25
    assert json.load(open(str(tmp_path / "video_settings.json")))["files"]["a.mkv"]["zoom"] == 1.25
    pb.settings["audio_delay"], pb.settings["audio_stream"] = 0.1, 1
    store.make_default(pb.settings)                            # every file's forgotten, these the defaults
    assert store.files == {} and store.defaults["zoom"] == 1.25 and store.defaults["audio_stream"] == -1
    assert Store(str(tmp_path)).for_file("c.mkv")["audio_delay"] == 0.1


def test_the_audio_page_and_its_keys(tmp_path):
    pb = Playback(Store(str(tmp_path)))
    page = pb.audio_page([("eng", ""), ("spa", "")], passthrough_playing=False)
    assert [r["label"] for r in page.rows] == ["Volume amplification", "Audio offset", "Audio stream",
                                               "Allow passthrough", "Enable subtitles", "Set as default for all media"]
    assert page.rows[0]["value"] == "0.0 dB" and page.rows[2]["value"] == "English (1/2)"
    page.up()                                                  # round to the last
    assert page.focus == 5 and page.scroll > 0                 # scrolled down to show it
    page.down()
    assert page.focus == 0 and page.scroll == 0
    page.to_close()
    page.up()
    assert page.focus == 0
    pb.amplify(3)
    pb.amplify(100)
    assert pb.settings["amplification"] == 60.0
    # with passthrough on and playing it, the volume can't be changed: Kodi disables it
    pb.store.passthrough = True
    assert not pb.audio_page([], passthrough_playing=True).rows[0]["enabled"]
    assert pb.audio_page([], passthrough_playing=True).rows[2]["value"] == "None"


def test_the_slider_popup(tmp_path):
    pb = Playback(Store(str(tmp_path)))
    popup = pb.popup_for("audio_delay")
    popup.slide(-2)
    assert popup.view()["text"] == "Delayed by: 0.050s"
    zoom = pb.popup_for("zoom")
    zoom.slide(-1000)
    assert zoom.value == 0.5 and zoom.view()["text"] == "0.50"
