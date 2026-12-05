"""Smart playlists (type 0 channels) select what Kodi selected for the owner's three."""

import random

import pytest

from pr7tv.engine.library import Library, LibraryItem
from pr7tv.engine.xsp import UnsupportedPlaylist, playlist_name, read_xsp

HOLIDAY = """<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>
<smartplaylist type="episodes">
    <name>Thanksgiving TV</name>
    <match>{match}</match>
    <rule field="plot" operator="contains">
        <value>thaNKSGIVING</value>
    </rule>
{extra}</smartplaylist>
"""


def _episode(n, plot, show="Show", genres=("Comedy",)):
    return LibraryItem(kind="episodes", file="f%d" % n, label="L%d" % n, title="T%d" % n,
                       showtitle=show, plot=plot, genres=genres)


LIBRARY = Library([
    _episode(0, "A Thanksgiving dinner."),
    _episode(1, "Nothing much."),
    _episode(2, "THANKSGIVING again", show="Other"),
    _episode(3, "pre-thanksgivingish", genres=("Drama",)),
    LibraryItem(kind="movies", file="m", label="M", plot="Thanksgiving film"),
])


def _write(tmp_path, match="all", extra=""):
    path = tmp_path / "Thanksgiving TV.xsp"
    path.write_text(HOLIDAY.format(match=match, extra=extra), encoding="utf-8")
    return str(path)


def test_plot_contains_in_any_case_in_library_order(tmp_path):
    playlist = read_xsp(_write(tmp_path))
    assert (playlist.kind, playlist.name, playlist.random) == ("episodes", "Thanksgiving TV", False)
    assert [i.file for i in LIBRARY.smart(playlist, random.Random(1))] == ["f0", "f2", "f3"]
    assert playlist_name(_write(tmp_path)) == "Thanksgiving TV"


def test_random_order_and_limit(tmp_path):
    extra = '    <order direction="ascending">random</order>\n    <limit>2</limit>\n'
    playlist = read_xsp(_write(tmp_path, extra=extra))
    picks = {tuple(i.file for i in LIBRARY.smart(playlist, random.Random(seed))) for seed in range(40)}
    assert all(len(p) == 2 and set(p) <= {"f0", "f2", "f3"} for p in picks)
    assert len(picks) > 3


def test_match_one_and_other_fields(tmp_path):
    extra = ('    <rule field="tvshow" operator="is"><value>SHOW</value></rule>\n'
             '    <rule field="genre" operator="isnot"><value>Comedy</value></rule>\n')
    files = lambda m: [i.file for i in LIBRARY.smart(read_xsp(_write(tmp_path, m, extra)))]  # noqa: E731
    assert files("all") == ["f3"] and files("one") == ["f0", "f1", "f2", "f3"]


@pytest.mark.parametrize("bad", [
    '<smartplaylist type="mixed"><rule field="playlist" operator="is">a.xsp</rule></smartplaylist>',
    '<smartplaylist type="episodes"><rule field="rating" operator="greaterthan"><value>5</value></rule></smartplaylist>',
    '<smartplaylist type="episodes"><order>title</order></smartplaylist>',
    '<smartplaylist type="episodes"><name>broken',
])
def test_what_isnt_supported_says_so(tmp_path, bad):
    path = tmp_path / "x.xsp"
    path.write_text(bad, encoding="utf-8")
    with pytest.raises(UnsupportedPlaylist):
        read_xsp(str(path))
