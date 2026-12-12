"""The sidebar and the speed dial (ui/sidebar.py, ui/speeddial.py) do what SidebarWindow / SpeedDialWindow do."""

import json
import os

from pr7tv.engine.config import PtvConfig
from pr7tv.engine.library import EPISODES, LibraryItem
from pr7tv.ui.sidebar import MENU, Sidebar, hh_mm_ss, kodi_time
from pr7tv.ui.select import Select
from pr7tv.ui.speeddial import SpeedDial, all_shows, find_channel_art, find_show_art, load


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


def run(flow, *answers):
    """Run a speed dial flow, answering its dialogs: (what it ends with, the dialogs it asked)."""
    answers, asked = list(answers), []
    try:
        request = next(flow)
        while True:
            asked.append(request)
            request = flow.send(answers.pop(0) if answers else -1)
    except StopIteration as end:
        return end.value, asked


def test_speed_dial_keys_and_select(tmp_path):
    tv = TV(["A", "B", "C"])
    tv.current = 2
    config = _config(SpeedDialChannel2="3", SpeedDialShow1="Bob|0|/x")
    dial = SpeedDial(tv, config, str(tmp_path), str(tmp_path))
    dial.show()
    assert dial.focus == 9201 and dial.view()["focus"] == 0
    dial.move("up")
    assert dial.focus == 9201                        # no <onup>: stays
    dial.move("right")
    dial.move("down")
    assert dial.focus == 9302
    assert run(dial.press()) == (("channel", 3), []) and not dial.open
    dial.show()
    assert dial.focus == 9302                        # Kodi focuses the button it closed on
    dial.move("down")
    # an empty slot: assign it, from the list
    end, asked = run(dial.press(), 1, 1)
    assert end is None and dial.open
    assert asked == [("select", "Assign Channel", ["Current Channel (2)", "Select from List"]),
                     ("select", "Select Channel", ["1 - A", "2 - B", "3 - C"])]
    assert dial.channels == {2: 3, 3: 2} and config.get("SpeedDialChannel3") == "2"
    saved = json.load(open(str(tmp_path / "speeddial.json")))
    assert saved["channels"] == {"2": 3, "3": 2}
    # the long press menu: remove it again
    end, asked = run(dial.context(), 2)
    assert asked == [("select", "Channel 3 Action", ["Jump to Channel 2 (B)", "Change Assignment", "Remove Assignment"])]
    assert dial.channels == {2: 3} and config.get("SpeedDialChannel3") == "0"
    dial.move("left")
    assert dial.focus == 9203
    end, asked = run(dial.press())                   # an empty show slot: no shows in the library
    assert asked == [("ok", "No Shows", "No shows found in your channels.")] and "3" not in dial.shows
    dial.move("up")
    dial.move("up")
    assert run(dial.press())[0] == ("playshow", {"title": "Bob", "channel": 4 - 4, "path": "/x"})
    menu = SpeedDial(tv, _config(SpeedDialChannel1="2", SpeedDialDefaultAction="1"), str(tmp_path / "m"), str(tmp_path))
    menu.show()
    menu.move("right")
    end, asked = run(menu.press(), 0)
    assert asked[0][1] == "Channel 1 Action" and end == ("channel", 2) and not menu.open
    menu.show()
    assert run(menu.press(), -1) == (None, [asked[0]]) and menu.open     # backed out: nothing


def test_assigning_a_show(tmp_path):
    items = [LibraryItem(kind=EPISODES, file="f%d" % n, showtitle=title)
             for n, title in enumerate(["the Simpsons", "Show 10", "Archer", "Show 9", "Archer"])]
    assert [s["name"] for s in all_shows(items)] == ["Archer", "Show 9", "Show 10", "the Simpsons"]
    assert all_shows(items)[0]["path"] == "videodb://tvshows/titles/3/"
    config = _config()
    dial = SpeedDial(TV(["A"]), config, str(tmp_path), str(tmp_path), library_items=lambda: items)
    dial.show()
    end, asked = run(dial.press(), 3)
    assert asked[0][:2] == ("select", "Select Show for Slot 1")
    assert dial.shows == {"1": {"title": "the Simpsons", "path": "videodb://tvshows/titles/1/", "channel": 0}}
    assert load(str(tmp_path), config)[1] == dial.shows
    end, asked = run(dial.press())                   # Direct Jump: plays it
    assert end[0] == "playshow" and not asked


def test_a_channel_past_the_last_has_no_picture(tmp_path):
    (tmp_path / "A.png").write_bytes(b"x")
    dial = SpeedDial(TV(["A"]), _config(SpeedDialChannel1="1", SpeedDialChannel2="40"), str(tmp_path), str(tmp_path))
    dial.show()
    assert dial.channel_images == [str(tmp_path / "A.png"), "", "", ""]


def test_the_select_dialog_moves_as_kodis_list():
    select = Select("Heading", ["a", "b", "c", "d", "e"])
    select.up()
    assert (select.offset, select.cursor, select.selected) == (2, 2, 4)      # wrapped to the last page
    for _ in range(3):
        select.up()
    assert (select.offset, select.cursor) == (1, 0)                         # the list scrolled
    select.down(); select.down(); select.down()
    assert (select.offset, select.cursor) == (2, 2)
    select.down()
    assert (select.offset, select.cursor) == (0, 0)                         # wrapped to the top
    select.down()
    assert select.choose() == 1 and not select.open
    assert Select("H", ["x"]).cancel() == -1


def test_the_speed_dial_remembers_its_pictures_for_a_while(tmp_path):
    """Looking a show's picture up is a library search and file checks on the share (an odd pause opening the speed
    dial on the boxes, the owner, 2026-12-12): what was found is used again for ten minutes, a picture gone since is
    looked for again, and after ten minutes it's all looked up afresh."""
    picture = tmp_path / "landscape.jpg"
    picture.write_bytes(b"")
    looked = []

    def show_art(name, path):
        looked.append(name)
        return str(picture) if name == "Bob" else ""
    tv = TV(["A"])
    dial = SpeedDial(tv, _config(SpeedDialShow1="Bob|0|/x", SpeedDialShow2="Ann|0|/y"), str(tmp_path), str(tmp_path),
                     show_art=show_art)
    dial.show(now=0)
    assert looked == ["Bob", "Ann"] and dial.view()["shows"][0] == str(picture)
    dial.close(); dial.show(now=60)
    assert looked == ["Bob", "Ann"]                               # both remembered, the one with no picture too
    picture.unlink()
    dial.close(); dial.show(now=120)
    assert looked == ["Bob", "Ann", "Bob"]                        # gone: looked for again
    dial.close(); dial.show(now=1000)
    assert looked == ["Bob", "Ann", "Bob", "Bob", "Ann"]          # ten minutes on: all afresh
