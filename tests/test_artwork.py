"""Paragon Paradex's artwork (engine/artwork.py): local pictures kept, then fanart.tv, then TMDB, Paradex's names."""

import json
import os

from pr7tv.engine import artwork
from pr7tv.engine.library import EPISODES, MOVIES, LibraryItem

FANART_TV_SHOW = {
    "tvposter": [{"url": "https://fan/tv-poster-de.jpg", "lang": "de", "likes": "9"},
                 {"url": "https://fan/tv-poster-en.jpg", "lang": "en", "likes": "2"},
                 {"url": "https://fan/tv-poster-en-best.jpg", "lang": "en", "likes": "5"}],
    "showbackground": [{"url": "https://fan/tv-fanart.jpg", "lang": "", "likes": "1"}],
    "tvthumb": [{"url": "https://fan/tv-landscape-00.jpg", "lang": "00", "likes": "3"}]}
FANART_MOVIE = {"movieposter": [{"url": "https://fan/movie-poster.jpg", "lang": "en", "likes": "1"}]}
TMDB_MOVIE = {"posters": [{"file_path": "/p.jpg", "iso_639_1": "en", "vote_average": 5}],
              "backdrops": [{"file_path": "/b-en.jpg", "iso_639_1": "en", "vote_average": 1},
                            {"file_path": "/b-best.jpg", "iso_639_1": "en", "vote_average": 9}]}


def library(tmp_path):
    shows, movies = tmp_path / "TELEVISION", tmp_path / "MOVIES"
    for name, tvdb, art in (("Show One", "81189", []), ("Show Two", "", ["poster.jpg", "landscape.png"])):
        season = shows / name / "Season 1"
        season.mkdir(parents=True)
        (season / "S01E01.mkv").write_bytes(b"")
        ids = '<uniqueid type="tvdb" default="true">%s</uniqueid>' % tvdb if tvdb else ""
        (shows / name / "tvshow.nfo").write_text("<tvshow><title>%s</title>%s</tvshow>" % (name, ids))
        for picture in art:
            (shows / name / picture).write_bytes(b"mine")
    (movies / "The Matrix (1999)").mkdir(parents=True)
    (movies / "The Matrix (1999)" / "The Matrix (1999).mkv").write_bytes(b"")
    (movies / "The Matrix (1999)" / "The Matrix (1999).nfo").write_text(
        "<movie><title>The Matrix</title><uniqueid type=\"tmdb\">603</uniqueid><id>tt0133093</id></movie>")
    (movies / "The Matrix (1999)" / "The Matrix (1999)-landscape.jpg").write_bytes(b"mine")
    items = [LibraryItem(kind=EPISODES, file="nfs://s/TELEVISION/%s/Season 1/S01E01.mkv" % name, showtitle=name)
             for name in ("Show One", "Show Two")]
    items.append(LibraryItem(kind=MOVIES, file="nfs://s/MOVIES/The Matrix (1999)/The Matrix (1999).mkv",
                             title="The Matrix"))
    local = lambda recorded: str(tmp_path / recorded[len("nfs://s/"):])
    return items, local, shows, movies


def test_local_first_then_fanart_tv_then_tmdb(tmp_path):
    items, local, shows, movies = library(tmp_path)
    asked = []

    def get(url):
        asked.append(url)
        if "fanart.tv/v3/tv/81189" in url:
            return json.dumps(FANART_TV_SHOW).encode()
        if "fanart.tv/v3/movies/603" in url:
            return json.dumps(FANART_MOVIE).encode()
        if "themoviedb.org/3/movie/603/images" in url:
            return json.dumps(TMDB_MOVIE).encode()
        if url.startswith("https://fan/") or url.startswith(artwork.TMDB_IMAGES):
            return url.encode()                           # the picture: its own address, to check which
        raise OSError("not found")

    targets = artwork.targets(items, local)
    assert [(t.kind, t.title, t.ids) for t in targets] == [
        ("tvshow", "Show One", {"tvdb": "81189"}), ("tvshow", "Show Two", {}),
        ("movie", "The Matrix", {"tmdb": "603", "imdb": "tt0133093"})]
    seen = []
    report = artwork.download(targets, artwork.Sources(get=get), progress=lambda d, t, title: seen.append((d, t)))
    one, two, matrix = shows / "Show One", shows / "Show Two", movies / "The Matrix (1999)"
    assert (one / "poster.jpg").read_bytes() == b"https://fan/tv-poster-en-best.jpg"   # English, most liked
    assert (one / "fanart.jpg").read_bytes() == b"https://fan/tv-fanart.jpg"
    assert (one / "landscape.jpg").read_bytes() == b"https://fan/tv-landscape-00.jpg"
    assert (two / "poster.jpg").read_bytes() == b"mine" and not (two / "landscape.jpg").exists()   # .png kept
    assert (matrix / "poster.jpg").read_bytes() == b"https://fan/movie-poster.jpg"     # fanart.tv first
    assert (matrix / "fanart.jpg").read_bytes() == (artwork.TMDB_IMAGES + "/b-best.jpg").encode()   # then TMDB
    assert not (matrix / "landscape.jpg").exists()                                     # its own kept
    assert report == {"downloaded": 5, "local": 3, "missing": 1, "failed": 0}           # Show Two's fanart: no ids
    assert seen == [(1, 3), (2, 3), (3, 3)]
    assert not list(tmp_path.rglob("*.part"))
    again = artwork.download(targets, artwork.Sources(get=get))
    assert again["downloaded"] == 0 and again["local"] == 8                            # nothing twice


def test_the_ids_in_kodis_nfos(tmp_path):
    nfo = tmp_path / "tvshow.nfo"
    nfo.write_text("<tvshow><id>12345</id><imdb_id>tt9</imdb_id></tvshow>")
    assert artwork.read_ids(str(nfo)) == {"imdb": "tt9", "tvdb": "12345"}
    nfo.write_text("<movie><tmdbid>603</tmdbid><id>tt0133093</id></movie>")
    assert artwork.read_ids(str(nfo)) == {"tmdb": "603", "imdb": "tt0133093"}
    assert artwork.read_ids(str(tmp_path / "missing.nfo")) == {}
