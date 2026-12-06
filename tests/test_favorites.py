"""Favorite shows (ui/favorites.py) as Paragon TV's Overlay does them: the scan, the pop-up, the menus."""

import json
import os

from pr7tv.engine.channel import Channel
from pr7tv.engine.config import PtvConfig
from pr7tv.engine.library import EPISODES, LibraryItem
from pr7tv.engine.playlist import Playlist, PlaylistItem
from pr7tv.ui.favorites import Favorites, load_shows, scan
from pr7tv.ui.select import Select


class TV:
    def __init__(self, channels, current=0):
        self.channels = channels
        self.max_channels = len(channels)
        self.current = current


def _channel(number, shows, now, name="Ch"):
    """A channel of (show, seconds) items, anchored at its first item's start, now."""
    c = Channel(number, Playlist([PlaylistItem(d, "f%d-%d" % (number, i), "", show, "") for i, (show, d) in enumerate(shows)]))
    c.isValid, c.name, c.lastAccessTime = True, name, now
    return c


def test_the_scan_finds_the_next_half_hour():
    now = 10_000.0
    tv = TV([_channel(1, [("Archer", 600), ("Futurama", 600), ("Archer", 600), ("Bob", 6000)], now - 300),
             _channel(2, [("FUTURAMA", 1500), ("Simpsons", 1500)], now - 1400)])
    found = scan(tv, ["Futurama", "Archer", "Simpsons"], now)
    # channel 1: Archer on since 300 s ago, Futurama in 300 s; channel 2: Futurama on, Simpsons in 100 s
    assert found["Archer"] == (1, now - 300, now + 300, "archer")
    assert found["Futurama"] == (2, now - 1400, now + 100, "futurama")     # the earliest airing
    assert found["Simpsons"] == (2, now + 100, now + 1600, "simpsons")
    assert scan(tv, [], now) == {}


def _favorites(tmp_path, tv, shows=(), settings=None, clock=None, items=()):
    config = PtvConfig({}, dict({"EnableFavoriteShows": "true", "FavoriteShowAdvance": "5",
                                 "FavoriteShowsCooldown": "30"}, **(settings or {})))
    if shows:
        json.dump({"shows": list(shows)}, open(str(tmp_path / "favorite_shows.json"), "w"))
    return Favorites(tv, config, str(tmp_path), str(tmp_path), "icon.png", library_items=lambda: list(items),
                     clock=clock or (lambda: 10_000.0)), config


def test_the_popup_and_its_cooldown(tmp_path):
    now = [10_000.0]
    tv = TV([_channel(1, [("Bob", 200), ("Archer", 600)], now[0], name="Comedy")])
    (tmp_path / "Comedy.png").write_bytes(b"x")
    fav, _ = _favorites(tmp_path, tv, ["Archer"], clock=lambda: now[0])
    assert fav.next_scan == now[0] + 10                    # 10 s after coming on
    now[0] += 10
    fav.tick()
    assert fav.popup is None and "Archer" in fav.next_airing       # starts in 190 s: not yet
    now[0] += 129
    fav.tick()
    assert fav.popup is None                               # 61 s before
    now[0] += 1
    fav.tick()                                             # 60 s before, between scans
    assert fav.popup == {"title": "archer", "channel": 1, "image": str(tmp_path / "Comedy.png"),
                         "logo": str(tmp_path / "Comedy.png"), "time": "Starting Now"}
    assert fav.pending_channel() == 1
    assert "Show: archer" in open(str(tmp_path / "favorite_shows_schedule.txt")).read()
    now[0] += 16
    fav.tick()
    assert fav.popup is None                               # 15 s, then gone
    now[0] += 60
    fav.tick()
    assert fav.popup is None                               # within the cooldown: not again


def test_no_scans_without_favorites_at_the_start(tmp_path):
    fav, _ = _favorites(tmp_path, TV([_channel(1, [("Archer", 600)], 9_000.0)]))
    assert fav.next_scan is None and fav.shows == []


def test_the_list_comes_from_the_json_file(tmp_path):
    config = PtvConfig({}, {"FavoriteShowsList": "A, B"})
    assert load_shows(str(tmp_path), config) == []        # no file: empty (the setting only if it can't be read)
    (tmp_path / "favorite_shows.json").write_text("{nope")
    assert load_shows(str(tmp_path), config) == ["A", "B"]


def run(flow, *answers):
    answers, asked = list(answers), []
    try:
        request = next(flow)
        while True:
            asked.append(request)
            request = flow.send(answers.pop(0) if answers else -1)
    except StopIteration as end:
        return end.value, asked


def test_adding_from_the_library_and_removing(tmp_path):
    items = [LibraryItem(kind=EPISODES, file="f%d" % n, showtitle=t) for n, t in
             enumerate(["Futurama", "Archer", "Futurama", "Bob's Burgers"])]
    tv = TV([_channel(1, [("Futurama", 600)], 10_000.0)])
    fav, config = _favorites(tmp_path, tv, ["Archer"], items=items)
    end, asked = run(fav.menu(), 0, 0, [0, 2], 6, -1)
    assert asked[0] == ("select", "Favorite Shows (1 shows)", ["Manage Favorite Shows", "View Upcoming Airings", "Exit"])
    assert asked[1][1] == "Manage Favorite Shows" and asked[1][2][:2] == ["Add Show from Library", "Add Show Manually"]
    assert asked[2] == ("multiselect", "Select Shows to Add to Favorites",
                        ["Archer (1 episodes)", "Bob's Burgers (1 episodes)", "Futurama (2 episodes)"], [0])
    assert asked[3] == ("note", "Added 1 shows to favorites", "Paragon TV", 3.0)
    assert fav.shows == ["Archer", "Futurama"] and config.get("FavoriteShowsList") == "Archer, Futurama"
    assert json.load(open(str(tmp_path / "favorite_shows.json")))["shows"] == ["Archer", "Futurama"]
    assert fav.next_airing["Futurama"][0] == 1             # scanned again after adding
    manage = asked[4][2]
    assert manage == ["Add Show from Library", "Add Show Manually", "-" * 30, "Archer", "Futurama", "-" * 30,
                      "Clear All", "Done"]
    # removing one: a yes / no first
    end, asked = run(fav.manage(), 3, True, -1)
    assert asked[1] == ("yesno", "Remove Show", 'Remove "Archer" from favorites?') and fav.shows == ["Futurama"]


def test_upcoming_airings_and_the_jump(tmp_path):
    now = 10_000.0
    tv = TV([_channel(1, [("Bob", 200), ("Archer", 600)], now, name="Comedy")])
    fav, _ = _favorites(tmp_path, tv, ["Archer"], clock=lambda: now)
    end, asked = run(fav.upcoming())
    assert asked == [("ok", "Upcoming Shows", "No favorite shows found in the next 30 minutes")]
    fav.rescan()
    end, asked = run(fav.upcoming(), 0, True)
    assert asked == [("select", "Upcoming Favorite Shows", ["archer - Ch 1: Comedy (in 3 min)"]),
                     ("yesno", "Jump to Channel", "Switch to channel 1 now?"), ("tune", 1)]


def test_the_multiselect_dialog():
    select = Select("H", ["a", "b", "c", "d", "e"], multi=True, preselect=[3])
    assert select.selected == 3 and (select.offset, select.cursor) == (1, 2)   # on the page, at its end
    assert select.choose() is None and select.ticked == set() and select.open   # unticked, still up
    select.up()
    select.choose()
    select.right()
    select.up()                                           # on OK: the arrows go nowhere
    assert select.on_button and select.choose() == [2] and not select.open
    assert Select("H", ["a"], multi=True).cancel() is None


def test_no_popup_for_the_channel_being_watched(tmp_path):
    now = [10_000.0]
    tv = TV([_channel(1, [("Bob", 600), ("Archer", 600)], now[0] - 570), _channel(2, [("Bob", 600)], now[0])],
            current=1)
    fav, _ = _favorites(tmp_path, tv, ["Archer"], clock=lambda: now[0])
    now[0] += 10
    fav.tick()                                             # Archer again on channel 1 in 20 s: watching it
    assert fav.popup is None and "Archer" not in fav.last_notified
    tv.current = 2                                         # switched away before it starts
    now[0] += 1
    fav.tick()
    assert fav.popup["channel"] == 1


def test_a_show_taken_off_the_list_doesnt_pop_up(tmp_path):
    now = [10_000.0]
    tv = TV([_channel(1, [("Bob", 200), ("Archer", 600)], now[0])], current=0)
    fav, _ = _favorites(tmp_path, tv, ["Archer"], clock=lambda: now[0])
    now[0] += 10
    fav.tick()
    fav.shows = []                                         # Clear All, between scans
    now[0] += 140
    fav.tick()
    assert fav.popup is None
