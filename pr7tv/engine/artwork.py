"""Paragon Paradex's artwork downloading, for PR7-TV (the owner's choice, 2026-12-08: posters, fanart and
landscapes; the local artwork first, then fanart.tv, then TMDB; every movie and TV show to have a poster and a
landscape by default).

Paradex is the owner's copy of Kodi's Artwork Downloader (Martijn Kaijser, GPL): Python 2 on Kodi's library. This is
its behaviour in Python 3 on PR7-TV's library (library.json), no Kodi:

- What: each TV show (its folder: where its tvshow.nfo is) and each movie (its file's folder) in the library.
- Which: poster, fanart and landscape (art_list.py: poster.jpg, fanart.jpg, landscape.jpg; Paradex's defaults all
  on). Settings can turn fanart off; poster and landscape are always wanted.
- Local first: a picture that's already there is kept (files_overwrite off, Paradex's default): <art>.jpg / .png in
  the folder, and for a movie also <file name>-<art>.jpg / .png (Kodi reads both).
- Then fanart.tv (v3: a show by its TVDB id, a movie by its TMDB or IMDb id: tvposter / showbackground / tvthumb,
  movieposter / moviebackground / moviethumb), then TMDB (v3 images: posters and backdrops; TMDB has no landscapes).
  The ids come from the show's / movie's NFO (<uniqueid type="tvdb|tmdb|imdb">, <tvdbid>, <tmdbid>, <imdbid>, <id>).
- Which picture: English first, then one without text ("" / "00": what Paradex's limit_notext preferred for
  fanart and landscapes), then any; the most liked (fanart.tv) or best rated (TMDB) of those.
- Written as <folder>/<art>.jpg (Paradex's names), through a .part file renamed into place.

The keys: Artwork Downloader's own public project keys, as Paradex has them; a key in pr7tv.json's "artwork" block
({"fanarttv_key": ..., "tmdb_key": ...}) is used instead.
"""

import json
import logging
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .library import EPISODES, MOVIES

log = logging.getLogger("pr7tv.artwork")

FANARTTV_KEY = "586118be1ac673f74963cc284d46bd8e"         # Artwork Downloader's (lib/provider/fanarttv.py)
TMDB_KEY = "4be68d7eab1fbd1b6fd8a3b80a65a95e"             # Artwork Downloader's (lib/provider/tmdb.py)
FANARTTV = "https://webservice.fanart.tv/v3/%s/%s?api_key=%s"
TMDB = "https://api.themoviedb.org/3/%s?api_key=%s"
TMDB_IMAGES = "https://image.tmdb.org/t/p/original"
ALWAYS = ("poster", "landscape")                          # every movie and TV show (the owner, 2026-12-08)
FANARTTV_TYPES = {"tvshow": {"poster": "tvposter", "fanart": "showbackground", "landscape": "tvthumb"},
                  "movie": {"poster": "movieposter", "fanart": "moviebackground", "landscape": "moviethumb"}}
TMDB_TYPES = {"poster": "posters", "fanart": "backdrops"}
LANGUAGE = "en"
TIMEOUT = 20


class Target:
    """A TV show or a movie: its folder, its file (a movie's), its title and its ids."""

    def __init__(self, kind, title, folder, file="", ids=None):
        self.kind, self.title, self.folder, self.file, self.ids = kind, title, folder, file, ids or {}

    def __repr__(self):
        return "Target(%s, %r)" % (self.kind, self.title)


def read_ids(nfo):
    """{"tvdb" / "tmdb" / "imdb": id} from a Kodi NFO."""
    try:
        root = ET.parse(nfo).getroot()
    except (OSError, ET.ParseError):
        return {}
    ids = {}
    for node in root.findall("uniqueid"):
        kind, value = (node.get("type") or "").lower(), (node.text or "").strip()
        if kind in ("tvdb", "tmdb", "imdb") and value:
            ids.setdefault(kind, value)
    for tag, kind in (("tvdbid", "tvdb"), ("tmdbid", "tmdb"), ("imdbid", "imdb"), ("imdb_id", "imdb")):
        value = (root.findtext(tag) or "").strip()
        if value:
            ids.setdefault(kind, value)
    plain = (root.findtext("id") or "").strip()
    if plain.startswith("tt"):
        ids.setdefault("imdb", plain)
    elif plain.isdigit():
        ids.setdefault("tvdb" if root.tag == "tvshow" else "tmdb", plain)
    return ids


def targets(items, local_path):
    """The library's TV shows and movies as Targets (each once)."""
    found, seen = [], set()
    for item in items:
        if item.kind not in (EPISODES, MOVIES):
            continue
        local = local_path(item.file)
        if not local:
            continue
        folder = os.path.dirname(local)
        if item.kind == EPISODES:
            for show in (folder, os.path.dirname(folder)):
                if os.path.exists(os.path.join(show, "tvshow.nfo")):
                    break
            else:
                continue                                 # no tvshow.nfo: no ids to look it up by
            if show in seen:
                continue
            seen.add(show)
            found.append(Target("tvshow", item.showtitle or os.path.basename(show), show,
                                ids=read_ids(os.path.join(show, "tvshow.nfo"))))
        else:
            if local in seen:
                continue
            seen.add(local)
            stem = os.path.splitext(local)[0]
            ids = {}
            for nfo in (stem + ".nfo", os.path.join(folder, "movie.nfo")):
                if os.path.exists(nfo):
                    ids = read_ids(nfo)
                    break
            found.append(Target("movie", item.title or os.path.basename(stem), folder, local, ids))
    return found


def local_art(target, art):
    """The picture already there for `art`, or None."""
    names = [art + ext for ext in (".jpg", ".png")]
    if target.kind == "movie" and target.file:
        stem = os.path.basename(os.path.splitext(target.file)[0])
        names += ["%s-%s%s" % (stem, art, ext) for ext in (".jpg", ".png")]
    for name in names:
        path = os.path.join(target.folder, name)
        if os.path.exists(path):
            return path
    return None


def _best(images, language_of, score_of):
    """English, then no text, then any; the best scored of those."""
    for wanted in (lambda lang: lang == LANGUAGE, lambda lang: lang in ("", "00", None), lambda lang: True):
        chosen = [image for image in images if wanted(language_of(image))]
        if chosen:
            return max(chosen, key=score_of)
    return None


def _likes(image):
    try:
        return int(image.get("likes") or 0)
    except ValueError:
        return 0


class Sources:
    """fanart.tv and TMDB. get(url) -> the answer's bytes (raises OSError); keys from pr7tv.json's "artwork"."""

    def __init__(self, get=None, fanarttv_key=FANARTTV_KEY, tmdb_key=TMDB_KEY):
        self.get = get or _get
        self.fanarttv_key, self.tmdb_key = fanarttv_key or FANARTTV_KEY, tmdb_key or TMDB_KEY

    def _json(self, url):
        try:
            return json.loads(self.get(url).decode("utf-8", "replace"))
        except (OSError, ValueError) as error:
            log.info("artwork: %s: %s", re.sub(r"api_key=[^&]+", "api_key=...", url), error)
            return None

    def fanarttv(self, target):
        """{art: url} from fanart.tv."""
        if target.kind == "tvshow":
            key, section = target.ids.get("tvdb"), "tv"
        else:
            key, section = target.ids.get("tmdb") or target.ids.get("imdb"), "movies"
        if not key:
            return {}
        data = self._json(FANARTTV % (section, urllib.parse.quote(str(key)), self.fanarttv_key))
        if not isinstance(data, dict):
            return {}
        found = {}
        for art, name in FANARTTV_TYPES[target.kind].items():
            image = _best(data.get(name) or [], lambda i: i.get("lang"), _likes)
            if image and image.get("url"):
                found[art] = image["url"]
        return found

    def tmdb(self, target):
        """{art: url} from TMDB (posters and backdrops)."""
        if target.kind == "movie":
            key = target.ids.get("tmdb") or target.ids.get("imdb")
            path = "movie/%s/images" % key if key else None
        else:
            path = None
            tvdb = target.ids.get("tvdb")
            tmdb = target.ids.get("tmdb")
            if not tmdb and tvdb:
                found = self._json(TMDB % ("find/%s" % tvdb, self.tmdb_key) + "&external_source=tvdb_id")
                results = (found or {}).get("tv_results") or []
                tmdb = results[0].get("id") if results else None
            path = "tv/%s/images" % tmdb if tmdb else None
        if not path:
            return {}
        data = self._json(TMDB % (path, self.tmdb_key) + "&include_image_language=en,null")
        if not isinstance(data, dict):
            return {}
        found = {}
        for art, name in TMDB_TYPES.items():
            image = _best(data.get(name) or [], lambda i: i.get("iso_639_1"), lambda i: i.get("vote_average") or 0)
            if image and image.get("file_path"):
                found[art] = TMDB_IMAGES + image["file_path"]
        return found


def _get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "PR7-TV"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
        return answer.read()


def download(targets_, sources, wanted=("poster", "fanart", "landscape"), progress=None, stop=None):
    """Each target's missing pictures; {"downloaded", "local", "missing"} counts (and "failed" for write errors).
    progress(done, total, title) after each target; stop() true ends early."""
    wanted = tuple(dict.fromkeys(ALWAYS + tuple(wanted)))
    report = {"downloaded": 0, "local": 0, "missing": 0, "failed": 0}
    for done, target in enumerate(targets_, 1):
        if stop is not None and stop():
            break
        needed = [art for art in wanted if not local_art(target, art)]
        report["local"] += len(wanted) - len(needed)
        if needed:
            urls = sources.fanarttv(target)
            if any(art not in urls for art in needed):
                for art, url in sources.tmdb(target).items():
                    urls.setdefault(art, url)
            for art in needed:
                url = urls.get(art)
                if not url:
                    report["missing"] += 1
                    continue
                path = os.path.join(target.folder, art + ".jpg")
                try:
                    data = sources.get(url)
                    with open(path + ".part", "wb") as handle:
                        handle.write(data)
                    os.replace(path + ".part", path)
                    report["downloaded"] += 1
                    log.info("artwork: %s: %s", target.title, art)
                except OSError as error:
                    report["failed"] += 1
                    log.warning("artwork: %s: %s: %s", target.title, art, error)
        if progress is not None:
            progress(done, len(targets_), target.title)
    return report
