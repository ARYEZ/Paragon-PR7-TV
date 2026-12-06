"""Maintenance's NFO renamers: Paragon TV's own scripts, unchanged, run on the master's mounts."""

import hashlib
import os
import sys

from pr7tv.engine.config import PtvConfig
from pr7tv.engine.renamers import TASKS, run

HERE = os.path.dirname(os.path.abspath(__file__))
RENAMERS = os.path.join(os.path.dirname(HERE), "pr7tv", "engine", "renamers")

# script.paragontv resources/lib at fce184d (the owner's 2.5.55): the same bytes, or this isn't Paragon TV's.
PARAGON_TV = {
    "nfo_renamer_bumpers.py": "851a855443698a953094d88c90b3deb798615352e57fa370c083d3ba659920d3",
    "nfo_renamer_movies.py": "841dc5c882c8a66d947e738b46d03cb1ca86093f00bd1172043fb71ebaa501eb",
    "nfo_renamer_television.py": "b491862dac4230198b6acd95715281ff718075e84bfbb5946bd339223a7b5196",
}

EPISODE = """<?xml version="1.0" encoding="UTF-8"?>
<episodedetails><title>{title}</title><showtitle>{show}</showtitle><season>{season}</season>
<episode>{episode}</episode><plot>{plot}</plot><fileinfo><streamdetails><video><height>1080</height></video>
<audio><codec>eac3</codec><channels>6</channels></audio></streamdetails></fileinfo></episodedetails>"""


def test_the_scripts_are_paragon_tvs():
    for name, digest in PARAGON_TV.items():
        with open(os.path.join(RENAMERS, name), "rb") as handle:
            assert hashlib.sha256(handle.read()).hexdigest() == digest, name


def _write(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def test_television_renamed_as_paragon_tv_names_them(tmp_path):
    show = tmp_path / "TELEVISION" / "Bob's Burgers"
    _write(str(show / "tvshow.nfo"), "<tvshow><title>Bob's Burgers</title><genre>Animation Elite</genre></tvshow>")
    _write(str(show / "Season 5" / "bob.s05e01.nfo"),
           EPISODE.format(title="Dawn of the Peck", show="Bob's Burgers", season=5, episode=1, plot="Thanksgiving dinner."))
    _write(str(show / "Season 5" / "bob.s05e01.mkv"))
    _write(str(show / "Season 5" / "05x02 - Kept - Bob's Burgers - Animation Elite - 1080 - 6 - EAC3 - None.mkv"))
    config = PtvConfig({}, {"NFOTelevisionPath": "nfs://10.0.0.39/mnt/user/TELEVISION/"})
    local = lambda address: str(tmp_path / "TELEVISION") if address.rstrip("/").endswith("TELEVISION") else None
    before = {name: sys.modules.get(name) for name in ("xbmc", "xbmcvfs", "xbmcgui", "xbmcaddon")}
    assert run("NFOTelevision", config, local) == "TV Shows complete"
    names = sorted(os.listdir(str(show / "Season 5")))
    assert names == ["05x01 - Dawn of the Peck - Bob's Burgers - Animation Elite - 1080 - 6 - EAC3 - Thanksgiving.mkv",
                     "05x01 - Dawn of the Peck - Bob's Burgers - Animation Elite - 1080 - 6 - EAC3 - Thanksgiving.nfo",
                     "05x02 - Kept - Bob's Burgers - Animation Elite - 1080 - 6 - EAC3 - None.mkv"]
    assert {name: sys.modules.get(name) for name in before} == before   # the stand-ins don't leak


def test_no_share_set_or_not_mounted(tmp_path):
    assert run("NFOBumpers", PtvConfig({}, {}), lambda a: None) is None               # skipped, no toast
    config = PtvConfig({}, {"NFOMoviesPath": "nfs://h/MOVIES/"})
    assert run("NFOMovies", config, lambda a: None) == "Movies failed"
    assert set(TASKS) == {"NFOBumpers", "NFOMovies", "NFOTelevision"}
