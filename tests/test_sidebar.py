"""The sidebar and the speed dial (ui/sidebar.py, ui/speeddial.py) do what SidebarWindow / SpeedDialWindow do."""

import json
import os

from pr7tv.engine.config import PtvConfig
from pr7tv.engine.library import EPISODES, LibraryItem
from pr7tv.ui.sidebar import MENU, Sidebar, hh_mm_ss, kodi_time
from pr7tv.ui.speeddial import SpeedDial, find_channel_art, find_show_art, load


class Chan:
    def __init__(self, name):
        self.name, self.isValid = name, True


class TV:
    def __init__(self, names):
        self.channels = [Chan(name) for name in names]
        self.max_channels = len(names)


def test_the_menu_is_paragon_tvs():
    assert [label for label, _ in MENU] == ["EPG Guide", "Speed Dial", "Favorites", "On Demand", "Playback",
                                            "Paragon Home", "Silence", "Blackout", "Video Info"]


def test_the_sidebar_wraps_and_starts_on_the_first_row():
    sidebar = Sidebar()
    sidebar.show()
    sidebar.up()
    assert sidebar.selected == 8                     # no <onup>: Kodi's list wraps
    sidebar.down()
    sidebar.down()
    assert sidebar.selected == 1 and sidebar.select() == "speeddial" and not sidebar.open
    sidebar.show()
    assert sidebar.selected == 0                     # populateMenu selects the first row on every open


def test_kodis_times():
    assert hh_mm_ss(3725.9) == "01:02:05" and hh_mm_ss(-4) == "00:00:00"
    assert kodi_time(1_800_000_000).endswith(("AM", "PM")) and not kodi_time(1_800_000_000).startswith("0")
    view = Sidebar().view(1_800_000_000, None)
    assert view["time_left"] == "" and not view["open"]


def _config(**settings):
    return PtvConfig({}, {name: str(value) for name, value in settings.items()})


def test_speed_dial_reads_the_json_then_the_settings_win(tmp_path):
    json.dump({"channels": {"1": 12, "2": 0, "3": "7"}, "shows": {"2": {"title": "Futurama", "path": "", "channel": 0}}},
              open(str(tmp_path / "speeddial.json"), "w"))
    channels, shows = load(str(tmp_path), _config(SpeedDialChannel3="9", SpeedDialShow1="Bob|4|/x"))
    assert channels == {1: 12, 3: 9}
    assert shows == {"1": {"title": "Bob", "channel": 4, "path": "/x"},
                     "2": {"title": "Futurama", "path": "", "channel": 0}}
    # no JSON file: the settings alone (a show saved as a dict by str())
    channels, shows = load(str(tmp_path / "none"), _config(SpeedDialChannel4="5",
                                                           SpeedDialShow3=str({"title": "Archer", "path": "", "channel": 0})))
    assert channels == {4: 5} and shows == {"3": {"title": "Archer", "path": "", "channel": 0}}


def test_channel_and_show_pictures(tmp_path):
    logos = tmp_path / "logos"
    logos.mkdir()
    for name in ("Comedy TV.png", "Comedy TV_landscape.png", "genre_drama tv_landscape.png", "Drama TV.png", "News.png"):
        (logos / name).write_bytes(b"x")
    assert find_channel_art(str(logos), "Comedy TV").endswith("Comedy TV_landscape.png")
    assert find_channel_art(str(logos), "Drama TV").endswith("genre_drama tv_landscape.png")
    assert find_channel_art(str(logos), "News").endswith("News.png")
    assert find_channel_art(str(logos), "Movies") == ""

    show = tmp_path / "TELEVISION" / "Bob's Burgers"
    (show / "Season 1").mkdir(parents=True)
    (show / "tvshow.nfo").write_text("<tvshow/>")
    (show / "fanart.jpg").write_bytes(b"x")
    items = [LibraryItem(kind=EPISODES, file="nfs://h/TELEVISION/Bob's Burgers/Season 1/e.mkv", showtitle="Bob's Burgers")]
    local = lambda recorded: str(tmp_path / recorded[len("nfs://h/"):])
    assert find_show_art("bob's", "videodb://tvshows/titles/3/", items, local) == str(show / "fanart.jpg")
    (show / "landscape.png").write_bytes(b"x")
    assert find_show_art("Bob's Burgers", "", items, local) == str(show / "landscape.png")
    assert find_show_art("Archer", "", items, local) == ""


def test_speed_dial_keys_and_select(tmp_path):
    tv = TV(["A", "B", "C"])
    dial = SpeedDial(tv, _config(SpeedDialChannel2="3", SpeedDialShow1="Bob|0|/x"), str(tmp_path), str(tmp_path))
    dial.show()
    assert dial.focus == 9201 and dial.view()["focus"] == 0
    dial.move("up")
    assert dial.focus == 9201                        # no <onup>: stays
    dial.move("right")
    dial.move("down")
    assert dial.focus == 9302
    assert dial.select() == ("channel", 3) and not dial.open
    dial.show()
    assert dial.focus == 9302                        # Kodi focuses the button it closed on
    dial.move("down")
    assert dial.select() == ("assign channel", 3) and dial.open
    dial.move("left")
    assert dial.focus == 9203 and dial.select() == ("assign show", 3)
    dial.move("up")
    dial.move("up")
    assert dial.select() == ("playshow", {"title": "Bob", "channel": 0, "path": "/x"})
    menu = SpeedDial(tv, _config(SpeedDialChannel1="2", SpeedDialDefaultAction="1"), str(tmp_path), str(tmp_path))
    menu.show()
    menu.move("right")
    assert menu.select() == ("channel menu", 1) and menu.open


def test_a_channel_past_the_last_has_no_picture(tmp_path):
    (tmp_path / "A.png").write_bytes(b"x")
    dial = SpeedDial(TV(["A"]), _config(SpeedDialChannel1="1", SpeedDialChannel2="40"), str(tmp_path), str(tmp_path))
    dial.show()
    assert dial.channel_images == [str(tmp_path / "A.png"), "", "", ""]
