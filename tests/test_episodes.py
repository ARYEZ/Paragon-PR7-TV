"""A show's seasons and episodes (ui/episodes.py) as Paragon TV's EpisodeBrowserWindow shows them."""

from pr7tv.engine.library import EPISODES, LibraryItem
from pr7tv.ui.episodes import EpisodeBrowser


def _ep(show, season, episode, title, aired="", plot=""):
    return LibraryItem(kind=EPISODES, file="nfs://h/TV/%s/S%d/%d.mkv" % (show, season, episode), title=title,
                       showtitle=show, season=season, episode=episode, aired=aired, plot=plot)


ITEMS = [_ep("Futurama", 2, 3, "Raging Bender", "2000-02-27", "Bender fights."), _ep("Futurama", 1, 1, "Space Pilot 3000"),
         _ep("Futurama", 2, 1, "I Second That Emotion", "1999-11-21"), _ep("Archer", 1, 1, "Mole Hunt"),
         _ep("futurama", 0, 1, "Special"), _ep("Futurama", 1, 2, "The Series Has Landed")]


def test_seasons_then_episodes(tmp_path):
    browser = EpisodeBrowser({"title": "Futurama", "path": "videodb://tvshows/titles/9/", "channel": 0}, ITEMS)
    view = browser.view()
    assert view["window"] == "seasons" and view["title"] == "Futurama"
    assert view["seasons"] == [{"label": "Specials", "label2": "(1 episodes)"},
                               {"label": "Season 1", "label2": "(2 episodes)"},
                               {"label": "Season 2", "label2": "(2 episodes)"}]
    browser.up()                                       # wraps to the last season
    assert browser.select() is None
    view = browser.view()
    assert view["window"] == "episodes" and view["heading"] == "Futurama - Season 2"
    assert view["episodes"] == [{"label": "01. I SECOND THAT EMOTION", "year": "1999"},
                                {"label": "03. RAGING BENDER", "year": "2000"}]
    browser.down()
    assert browser.view()["plot"] == "Bender fights."
    browser.back()
    assert browser.view()["window"] == "seasons" and browser.open
    browser.up()
    browser.up()
    browser.select()
    assert browser.view()["heading"] == "Futurama - Specials"
    assert browser.select() == "nfs://h/TV/futurama/S0/1.mkv" and not browser.open


def test_pictures_are_the_show_folders(tmp_path):
    show = tmp_path / "Futurama"
    (show / "S2").mkdir(parents=True)
    (show / "tvshow.nfo").write_text("<tvshow/>")
    (show / "fanart.jpg").write_bytes(b"x")
    (show / "S2" / "3-thumb.jpg").write_bytes(b"x")
    local = lambda recorded: str(tmp_path / recorded[len("nfs://h/TV/"):])
    browser = EpisodeBrowser({"title": "Futurama"}, ITEMS, local)
    assert browser.view()["landscape"] == str(show / "fanart.jpg")
    browser.down()
    browser.down()
    browser.select()
    assert browser.view()["thumb"] == ""             # episode 1 has no thumbnail
    browser.down()
    assert browser.view()["thumb"] == str(show / "S2" / "3-thumb.jpg")


def test_a_show_the_library_doesnt_have():
    browser = EpisodeBrowser({"title": "Nothing"}, ITEMS)
    assert browser.view()["seasons"] == [] and browser.select() is None
    browser.back()
    assert not browser.open
