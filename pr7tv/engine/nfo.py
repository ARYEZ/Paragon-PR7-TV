"""The library from the NFO files beside the media, in place of Kodi's.

Each video has an NFO with its name (".../05x01 - 1600 Candles - ....mkv" ->
"....nfo"), as the owner's renamers write them: <episodedetails> for an
episode, <movie> for a film (a folder's movie.nfo works too). From each:

- title, plot, playcount, genre(s) (several <genre>, or one "A / B" as Kodi
  splits it);
- showtitle, season, episode for an episode, and its label as Kodi's genre
  listings gave it, "<season>x<episode, 2 digits>. <title>" ("5x01. 1600 Candles");
- duration: <fileinfo><streamdetails><video><durationinseconds>; runtime:
  <runtime> (minutes) in seconds.

An episode's genres and show title are its show's (tvshow.nfo in the show's
folder) when there is one: Kodi filtered episodes by their show's genre, and an
episode's showtitle in Kodi's library is its show's <title> (the episode NFO's
own <showtitle> only when there's no tvshow.nfo).

File names are recorded the way Paragon TV's channels, history and satellites
know them: a Mount maps the folder scanned here to the address Kodi used,
e.g. /mnt/media/TELEVISION -> nfs://10.0.0.39/mnt/user/TELEVISION.
"""

import logging
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from .library import EPISODES, MOVIES, LibraryItem

log = logging.getLogger("pr7tv.nfo")

VIDEO_EXTS = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".wmv", ".mpg", ".mpeg", ".ts", ".m2ts",
              ".webm", ".flv", ".divx", ".vob", ".ogv", ".3gp"}

GENRE_SEPARATOR = " / "


@dataclass(frozen=True)
class Mount:
    """A folder to scan, and the address its files are recorded under."""

    local: str
    recorded: str

    def record(self, path):
        relative = os.path.relpath(path, self.local).replace(os.sep, "/")
        return self.recorded.rstrip("/") + "/" + relative


def read_xml(path, errors=None):
    """An NFO's root element, or None. Text after the XML (a URL line) is ignored.
    A file that can't be read (not one that's broken) goes into `errors` if given."""
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as error:
        if errors is not None:
            errors.append(error)
        return None
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        pass
    match = re.search(rb"</(episodedetails|movie|tvshow)\s*>", data)
    if match:
        try:
            return ET.fromstring(data[:match.end()])
        except ET.ParseError:
            pass
    log.warning("can't read %s", path)
    return None


def _text(root, path, default=""):
    node = root.find(path)
    if node is None or node.text is None:
        return default
    return node.text.strip()


def _number(root, path, default=0):
    try:
        return int(float(_text(root, path)))
    except ValueError:
        return default


def genres_of(root):
    found = []
    for node in root.findall("genre"):
        for genre in (node.text or "").split(GENRE_SEPARATOR):
            genre = genre.strip()
            if genre and genre not in found:
                found.append(genre)
    return tuple(found)


HEVC_CODECS = {"hevc", "h265", "h.265", "x265", "hev1", "hvc1"}      # Paragon TV's VideoInfoWindow aliases
HEVC_IN_NAME = re.compile(r"(?:^|[\s._\-\[\(])(?:x265|h\.?265|hevc)(?:$|[\s._\-\]\)])", re.I)


def is_hevc(root, file_name):
    """H.265 by the NFO's <fileinfo><streamdetails><video><codec>, or by its file name ("...x265...", "HEVC")."""
    return (_text(root, "fileinfo/streamdetails/video/codec").strip().lower() in HEVC_CODECS
            or bool(HEVC_IN_NAME.search(os.path.splitext(file_name)[0])))


def item_from_nfo(root, recorded_file, show_genres=None, show_title=""):
    """The LibraryItem an NFO describes, or None when it's neither an episode nor a movie."""
    title = _text(root, "title")
    common = dict(
        file=recorded_file,
        title=title,
        plot=_text(root, "plot"),
        playcount=_number(root, "playcount"),
        duration=_number(root, "fileinfo/streamdetails/video/durationinseconds"),
        runtime=_number(root, "runtime") * 60,
        genres=genres_of(root),
    )

    if root.tag == "episodedetails":
        season = _number(root, "season", -1)
        episode = _number(root, "episode", -1)
        label = title
        if season >= 0 and episode >= 0:
            label = "%dx%02d. %s" % (season, episode, title)
        if show_genres:
            common["genres"] = tuple(show_genres)
        return LibraryItem(kind=EPISODES, label=label, showtitle=show_title or _text(root, "showtitle"),
                           season=season, episode=episode, aired=_text(root, "aired"), **common)

    if root.tag == "movie":
        return LibraryItem(kind=MOVIES, label=title, **common)

    return None


def _show(folder, cache, errors=None):
    """(genres, title) from the tvshow.nfo of an episode's show (its folder or the one above), or (None, "")."""
    for candidate in (folder, os.path.dirname(folder)):
        if candidate not in cache:
            nfo = os.path.join(candidate, "tvshow.nfo")
            root = read_xml(nfo, errors) if os.path.exists(nfo) else None
            cache[candidate] = (genres_of(root), _text(root, "title")) \
                if root is not None and root.tag == "tvshow" else None
        if cache[candidate]:
            return cache[candidate]
    return None, ""


def scan(mount, errors=None):
    """Every episode and movie under a mount that has an NFO. Folders and files that couldn't be read
    (the share going away mid-scan, say) go into `errors` if given."""
    items = []
    show_cache = {}
    for folder, dirs, files in os.walk(mount.local, onerror=None if errors is None else errors.append):
        dirs.sort()
        names = set(files)
        for name in sorted(files):
            stem, ext = os.path.splitext(name)
            if ext.lower() not in VIDEO_EXTS:
                continue
            nfo = stem + ".nfo"
            if nfo not in names and "movie.nfo" in names:
                nfo = "movie.nfo"
            if nfo not in names:
                continue
            root = read_xml(os.path.join(folder, nfo), errors)
            if root is None:
                continue
            show_genres, show_title = _show(folder, show_cache, errors) if root.tag == "episodedetails" else (None, "")
            if is_hevc(root, name):
                continue        # never in a channel: the owner's boxes can't play H.265 (2026-12-07)
            item = item_from_nfo(root, mount.record(os.path.join(folder, name)), show_genres or None, show_title)
            if item is not None:
                items.append(item)
    return items
