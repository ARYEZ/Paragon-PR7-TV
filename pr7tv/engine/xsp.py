"""Kodi smart playlists (.xsp), for channels of type 0.

The owner's three are plot searches over episodes, e.g.

    <smartplaylist type="episodes">
        <name>Christmas TV</name>
        <match>all</match>
        <rule field="plot" operator="contains"><value>christmas</value></rule>
        <order direction="ascending">random</order>
    </smartplaylist>

What's read: type (episodes, movies, songs), name, match (all / one), rules
on plot, title, genre, tvshow, filename and path with contains,
doesnotcontain, is, isnot, startswith, endswith (case doesn't matter, as in
Kodi's MySQL), several <value>s (any of them), order random or none, limit.
Anything else (mixed playlists, other fields, other orders) raises
UnsupportedPlaylist rather than giving a different channel.

With no order, Kodi gave the items in the order its database had them,
roughly the order they were added; here that's the library's order (the
NFO scan's, folder by folder).
"""

import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from .library import KINDS


class UnsupportedPlaylist(Exception):
    pass


FIELDS = {
    "plot": lambda item: [item.plot],
    "title": lambda item: [item.title or item.label],
    "genre": lambda item: list(item.genres),
    "tvshow": lambda item: [item.showtitle],
    "filename": lambda item: [item.file.replace("\\", "/").rsplit("/", 1)[-1]],
    "path": lambda item: [item.file.replace("\\", "/").rsplit("/", 1)[0] + "/"],
}

OPERATORS = {
    "contains": lambda text, value: value in text,
    "doesnotcontain": lambda text, value: value not in text,
    "is": lambda text, value: text == value,
    "isnot": lambda text, value: text != value,
    "startswith": lambda text, value: text.startswith(value),
    "endswith": lambda text, value: text.endswith(value),
}
NEGATED = {"doesnotcontain", "isnot"}


@dataclass
class SmartPlaylist:
    kind: str
    name: str = ""
    match: str = "all"
    rules: list = field(default_factory=list)
    order: str = ""
    limit: int = 0

    @property
    def random(self):
        return self.order.lower() == "random"


def read_xsp(path):
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as error:
        raise UnsupportedPlaylist("can't read %s (%s)" % (path, error))
    if root.tag != "smartplaylist":
        raise UnsupportedPlaylist("%s isn't a smart playlist" % path)

    kind = root.get("type", "")
    if kind not in KINDS:
        raise UnsupportedPlaylist("%s: playlists of type %r aren't supported yet" % (path, kind))

    playlist = SmartPlaylist(kind=kind, name=(root.findtext("name") or "").strip(),
                             match=(root.findtext("match") or "all").strip().lower(),
                             order=(root.findtext("order") or "").strip())
    for rule in root.findall("rule"):
        name, operator = rule.get("field", ""), rule.get("operator", "")
        if name not in FIELDS or operator not in OPERATORS:
            raise UnsupportedPlaylist("%s: rule %s %s isn't supported yet" % (path, name, operator))
        values = [v.text or "" for v in rule.findall("value")]
        if not values and rule.text and rule.text.strip():
            values = [rule.text.strip()]
        playlist.rules.append((name, operator, values))
    if playlist.order and not playlist.random:
        raise UnsupportedPlaylist("%s: order %r isn't supported yet" % (path, playlist.order))
    try:
        playlist.limit = int(root.findtext("limit") or 0)
    except ValueError:
        playlist.limit = 0
    return playlist


def _rule_matches(item, name, operator, values):
    texts = [t.lower() for t in FIELDS[name](item)] or [""]
    test = OPERATORS[operator]
    wanted = [v.lower() for v in values]
    if operator in NEGATED:
        return all(test(text, value) for text in texts for value in wanted)
    return any(test(text, value) for text in texts for value in wanted)


def matches(playlist, item):
    if item.kind != playlist.kind:
        return False
    if not playlist.rules:
        return True
    results = (_rule_matches(item, *rule) for rule in playlist.rules)
    return any(results) if playlist.match == "one" else all(results)


def select(playlist, library, rng):
    chosen = [item for item in library.items if matches(playlist, item)]
    if playlist.random:
        rng.shuffle(chosen)
    return chosen[:playlist.limit] if playlist.limit > 0 else chosen


def playlist_name(path):
    try:
        return read_xsp(path).name
    except UnsupportedPlaylist:
        return os.path.splitext(os.path.basename(path))[0]
