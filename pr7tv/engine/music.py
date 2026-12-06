"""Songs for the music genre channels, read from the files' own tags.

Kodi read these into its music library; PR7-TV reads the same tags with
mutagen (ID3 for MP3, Vorbis comments for FLAC / OGG / Opus, MP4 atoms):
title, genre(s), artist, album, track, and the length in whole seconds
(Kodi dropped the fraction: a 218.53 s song is "218,This Calling////" in a
real channel 95). A file without a title is listed by its file name, as
Kodi listed it.
"""

import logging
import os

from .library import SONGS, LibraryItem

log = logging.getLogger("pr7tv.music")

AUDIO_EXTS = {".mp3", ".flac", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".wma", ".wav", ".ape", ".wv", ".mpc"}
GENRE_SEPARATOR = " / "


def _first(tags, key):
    values = tags.get(key) if tags else None
    if not values:
        return ""
    return str(values[0]).strip()


def _genres(tags):
    found = []
    for value in (tags.get("genre") or []) if tags else []:
        for genre in str(value).split(GENRE_SEPARATOR):
            genre = genre.strip()
            if genre and genre not in found:
                found.append(genre)
    return tuple(found)


def _track(text):
    try:
        return int(text.split("/")[0])
    except ValueError:
        return 0


def read_song(path, recorded_file, errors=None):
    """The LibraryItem for one audio file, or None if it can't be read. If the file itself couldn't be
    opened (not just broken tags), the error goes into `errors` if given."""
    import mutagen

    try:
        audio = mutagen.File(path, easy=True)
    except Exception as error:  # mutagen raises its own errors for broken files
        log.warning("can't read %s (%s)", path, error)
        if errors is not None:
            try:
                with open(path, "rb") as handle:
                    handle.read(1)
            except OSError as io_error:
                errors.append(io_error)
        return None
    if audio is None:
        return None
    tags = audio.tags
    title = _first(tags, "title") or os.path.splitext(os.path.basename(path))[0]
    length = getattr(audio.info, "length", 0) or 0
    return LibraryItem(kind=SONGS, file=recorded_file, label=title, title=title,
                       duration=int(length), genres=_genres(tags),
                       artist=_first(tags, "artist"), album=_first(tags, "album"),
                       track=_track(_first(tags, "tracknumber")))


def scan_music(mount, errors=None):
    """Every audio file under a mount that can be read. Folders and files that couldn't be read go into
    `errors` if given."""
    items = []
    for folder, dirs, files in os.walk(mount.local, onerror=None if errors is None else errors.append):
        dirs.sort()
        for name in sorted(files):
            if os.path.splitext(name)[1].lower() in AUDIO_EXTS:
                path = os.path.join(folder, name)
                item = read_song(path, mount.record(path), errors)
                if item is not None:
                    items.append(item)
    return items
