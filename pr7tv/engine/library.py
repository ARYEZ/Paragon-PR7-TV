"""The media library the channels are built from.

Paragon TV asked Kodi's library (JSON-RPC) for these. PR7-TV keeps its own;
how it fills it (reading the NFO files beside the media) comes next. The
builder only needs what's here: the items of one kind in one genre, chosen
the way Kodi's smart playlists choose them (in random order, at most `limit`).
"""

import random as _random
from dataclasses import dataclass, field

EPISODES = "episodes"
MOVIES = "movies"
SONGS = "songs"
KINDS = (EPISODES, MOVIES, SONGS)


@dataclass
class LibraryItem:
    """One file, with the fields Paragon TV asked Kodi for.

    title: the plain title. label: the title as Kodi's genre listings gave
    it, which for an episode is "<season>x<episode, 2 digits>. <title>"
    ("5x01. 1600 Candles"); folder listings (the bumpers) gave the plain title.
    duration: seconds, from the file's stream details; runtime: seconds, from
    its NFO. Either may be 0. season / episode are -1 when unknown.
    aired: an episode's first aired date ("2009-09-27", the NFO's <aired>; Kodi's firstaired).
    artist / album / track: music only.
    """

    kind: str
    file: str
    label: str = ""
    title: str = ""
    showtitle: str = ""
    season: int = -1
    episode: int = -1
    plot: str = ""
    duration: int = 0
    runtime: int = 0
    genres: tuple = ()
    playcount: int = 0
    aired: str = ""
    artist: str = ""
    album: str = ""
    track: int = 0


@dataclass
class Library:
    items: list = field(default_factory=list)

    def in_genre(self, kind, genre):
        """Every item of a kind in a genre, in library order.

        Genres match whatever their case: Paragon TV's library was on MySQL,
        whose comparisons ignore case.
        """
        wanted = genre.strip().lower()
        return [item for item in self.items
                if item.kind == kind and any(g.strip().lower() == wanted for g in item.genres)]

    def genres(self, kind):
        """The genres of a kind, each once (first spelling), sorted A-Z."""
        seen = {}
        for item in self.items:
            if item.kind == kind:
                for genre in item.genres:
                    seen.setdefault(genre.strip().lower(), genre.strip())
        return sorted(seen.values(), key=str.lower)

    def smart(self, playlist, rng=_random):
        """What a smart playlist (xsp.SmartPlaylist) selects from the library."""
        from .xsp import select
        return select(playlist, self, rng)

    def select(self, kind, genre, limit=0, rng=_random):
        """A genre's items as a smart playlist gives them: random order, at most limit (0: all)."""
        chosen = self.in_genre(kind, genre)
        rng.shuffle(chosen)
        return chosen[:limit] if limit > 0 else chosen
