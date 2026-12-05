"""PR7-TV builds the same channels Paragon TV does.

Paragon TV's own builder (tests/reference) and PR7-TV's engine build the same
channels from the same library and settings, from the same random state, and
must write the same m3u files, hide the same channels and leave the same
episode history and statistics. Each scenario builds its channels three times,
so the history each build leaves (what the next one avoids) is compared too.

The libraries are generated: up to 30 shows of 1-60 episodes across a few
genres, bumper shows (genre Bumpers), movies, songs (listed with the artist as
an array, as Kodi 17 does), items with no length (both skip them) or only a
runtime, plots with the holiday words in them. The settings are the ones that
change a build: MediaLimit, ShowSeEp, smart distribution, episode history and
watch-based history, Show Cap Editor caps in any case and spacing, channels
inside and outside 70-99; a channel 1 "Bumpers" with Don't Play This Channel;
channel rules and global rules (interleave from channel 1 with any counts,
plot filter, the types they're on, excluded channels, options broken or
missing); a smart-playlist channel (a plot search, shuffled or not).

Not compared: titles holding " or \\ (Paragon TV cut them short; see
entries.py), plots with { } (they broke its reading of Kodi's replies) and a
holiday word straight after a line break in a plot (its filter saw "\\n" there).
"""

import json
import os
import random
import string

import pytest

from pr7tv.engine.builder import ChannelBuilder
from pr7tv.engine.config import PtvConfig
from pr7tv.engine.library import Library, LibraryItem
from pr7tv.engine.xsp import matches
from reference_ptv import ReferencePTV, _hash_order, kodi_choice

SCENARIOS = 120
BUILDS_EACH = 3
GENRES = ["Comedy", "Drama", "Sci-Fi", "Action & Adventure"]
WORDS = ["the", "night", "Café", "Ō", "of", "case", "city", "blue", "file", "line,", "one.", "hour",
         "Christmas", "christmastime", "Santa's", "HALLOWEEN", "pilgrims,"]
HOLIDAY_WORDS = ["Christmas", "Santa", "halloween", "Pilgrims", "Christmas,Santa,Thanksgiving,Pilgrims,Halloween",
                 " christmas , santa ", ""]


class ParityLibrary(Library):
    """A Library that chooses the way the reference's stand-in Kodi chooses."""

    salt = ""

    def select(self, kind, genre, limit=0, rng=None):
        return kodi_choice(self.items, kind, genre, limit, self.salt)

    def smart(self, playlist, rng=None):
        chosen = [item for item in self.items if matches(playlist, item)]
        if playlist.random:
            chosen = _hash_order(chosen, self.salt)
        return chosen[:playlist.limit] if playlist.limit > 0 else chosen


def _words(rng, low, high):
    return " ".join(rng.choice(WORDS) for _ in range(rng.randint(low, high)))


def make_library(rng):
    items = []
    for s in range(rng.randint(1, 30)):
        show = "Show %d %s" % (s, _words(rng, 0, 2))
        genres = rng.sample(GENRES, rng.randint(1, 2)) if rng.random() < 0.75 else ["Bumpers"]
        if rng.random() < 0.2:
            genres = [g.upper() if rng.random() < 0.5 else g.lower() for g in genres]
        for e in range(rng.randint(1, 60)):
            duration = rng.choice([0, rng.randint(600, 3600)])
            runtime = rng.choice([0, 0, rng.randint(600, 3600)])
            plot = _words(rng, 0, 30)
            if rng.random() < 0.1:
                plot += "\nSecond line.\r\nThird."
            items.append(LibraryItem(
                kind="episodes", file="nfs://10.0.0.39/tv/%s/S%02dE%02d.mkv" % (show, e // 20 + 1, e % 20 + 1),
                label="%s %d" % (_words(rng, 1, 4), e), showtitle=show,
                season=e // 20 + 1, episode=e % 20 + 1, plot=plot,
                duration=duration, runtime=runtime, genres=tuple(genres)))
    for m in range(rng.randint(0, 40)):
        items.append(LibraryItem(
            kind="movies", file="nfs://10.0.0.39/movies/Movie %d.mkv" % m,
            label="Movie %d %s" % (m, _words(rng, 0, 3)), plot=_words(rng, 0, 40),
            duration=rng.choice([0, rng.randint(4000, 9000)]), runtime=rng.randint(0, 9000),
            genres=tuple(rng.sample(GENRES, rng.randint(1, 3)))))
    for n in range(rng.randint(0, 60)):
        artist = "Artist %d" % rng.randint(0, 8)
        items.append(LibraryItem(
            kind="songs", file="nfs://10.0.0.39/audio/%s/Song %d.mp3" % (artist, n),
            label="Song %d %s" % (n, _words(rng, 0, 3)), artist=artist, album="Album %d" % rng.randint(0, 5),
            track=rng.randint(0, 14), duration=rng.choice([0, rng.randint(120, 420)]),
            genres=tuple(rng.sample(GENRES, rng.randint(1, 2)))))
    return items


XSP = """<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>
<smartplaylist type="{kind}">
    <name>Holiday TV</name>
    <match>all</match>
    <rule field="plot" operator="contains">
        <value>{word}</value>
    </rule>
{order}</smartplaylist>
"""


def make_settings(rng, number, items, profile):
    """(channel numbers in build order, settings2, settings)."""
    kind = rng.choice([3, 3, 3, 4, 12])
    genre = rng.choice(GENRES)
    if rng.random() < 0.2:
        genre = genre.lower()
    settings2 = {"Channel_%d_type" % number: str(kind), "Channel_%d_1" % number: genre}
    numbers = [number]
    if rng.random() < 0.3:
        settings2["Channel_%d_smartdist" % number] = rng.choice(["false", "true"])
    for name in ("EpisodeHistory_Enabled", "WatchBasedHistory", "DistributionStats_Enabled"):
        if rng.random() < 0.5:
            settings2[name] = rng.choice(["true", "false"])

    bumpers = rng.random() < 0.6
    if bumpers:
        numbers.insert(0, 1)
        settings2.update({"Channel_1_type": "3", "Channel_1_1": "Bumpers"})
        if rng.random() < 0.8:
            settings2.update({"Channel_1_rulecount": "1", "Channel_1_rule_1_id": "5"})

    if rng.random() < 0.3:
        playlist = os.path.join(profile, "playlists", "video", "Holiday TV.xsp")
        os.makedirs(os.path.dirname(playlist), exist_ok=True)
        order = '    <order direction="ascending">random</order>\n' if rng.random() < 0.5 else ""
        with open(playlist, "w", encoding="utf-8") as handle:
            handle.write(XSP.format(kind=rng.choice(["episodes", "episodes", "movies"]),
                                    word=rng.choice(["christmas", "thaNKSGIVING", "Halloween", "night"]),
                                    order=order))
        settings2.update({"Channel_46_type": "0",
                          "Channel_46_1": "special://profile/playlists/video/Holiday TV.xsp"})
        numbers = sorted(numbers + [46])

    source = "1" if bumpers else rng.choice(["0", "2000", "x"])
    count = lambda: rng.choice(["1", "1", "2", "3", "1", "2", "0", "", "x", "150"])  # noqa: E731
    if rng.random() < 0.4:
        rules = []
        if rng.random() < 0.6:
            rules.append(("6", [source, count(), count()]))
        if rng.random() < 0.5:
            rules.append(("26", [rng.choice(HOLIDAY_WORDS)]))
        if rng.random() < 0.2:
            rules.append(("5", []))
        settings2["Channel_%d_rulecount" % number] = str(len(rules)) if rng.random() < 0.9 else "x"
        for i, (rule_id, options) in enumerate(rules, 1):
            settings2["Channel_%d_rule_%d_id" % (number, i)] = rule_id if rng.random() < 0.95 else "y"
            for j, value in enumerate(options, 1):
                settings2["Channel_%d_rule_%d_opt_%d" % (number, i, j)] = value

    settings = {"MediaLimit": str(rng.randint(0, 7)), "ShowSeEp": rng.choice(["true", "false"])}
    if rng.random() < 0.7:
        settings["GlobalRules_Enabled"] = "true"
        for name in ("GlobalRules_TVGenre", "GlobalRules_MovieGenre", "GlobalRules_MusicGenre",
                     "GlobalRules_CustomPlaylist"):
            settings[name] = rng.choice(["true", "true", "false"])
        if rng.random() < 0.8:
            settings["GlobalRule_6_Enabled"] = "true"
            settings["GlobalRule_6_opt_1"] = source
            settings["GlobalRule_6_opt_2"] = count()
            settings["GlobalRule_6_opt_3"] = count()
        if rng.random() < 0.7:
            settings["GlobalRule_26_Enabled"] = "true"
            settings["GlobalRule_26_opt_1"] = rng.choice(HOLIDAY_WORDS)
        if rng.random() < 0.3:
            settings["GlobalRule_5_Enabled"] = "true"
        # Channel 1 is always kept out of the global rules here: interleaving
        # it with itself would send Paragon TV round its whole set-up again.
        exclude = ["01"] + [str(number)] * (rng.random() < 0.3) + ["70", "71"]
        settings["GlobalRules_ExcludeChannels"] = ", ".join(exclude)

    shows = sorted({i.showtitle for i in items if i.showtitle})
    if shows and rng.random() < 0.5:
        caps = []
        for show in rng.sample(shows, rng.randint(1, min(4, len(shows)))):
            name = show.upper() if rng.random() < 0.3 else show
            caps.append(" %s : %d " % (name, rng.randint(-5, 120)))
        if rng.random() < 0.3:
            caps.append("broken:%s" % rng.choice(string.ascii_letters))
        settings["ShowCapOverrides"] = ",".join(caps)
    return numbers, settings2, settings


def _without_times(path):
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    data.pop("timestamp", None)
    data.pop("last_updated", None)
    for show in data.get("shows", {}).values():
        show.pop("current_cycle_start", None)
    return data


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    return ReferencePTV(str(tmp_path_factory.mktemp("ptv-profile")))


@pytest.mark.parametrize("scenario", range(SCENARIOS))
def test_same_channels_as_paragon_tv(reference, tmp_path, scenario):
    rng = random.Random(scenario)
    number = rng.choice([2, 5, 70, 85, 99, 100])
    items = make_library(rng)
    for name in ("history", "distribution_stats", "../playlists/video"):
        folder = os.path.join(reference.profile, "cache", name)
        if os.path.isdir(folder):
            for leftover in os.listdir(folder):
                os.remove(os.path.join(folder, leftover))
    numbers, settings2, settings = make_settings(rng, number, items, reference.profile)

    library = ParityLibrary(items)
    builder = ChannelBuilder(PtvConfig(settings2, settings), library, str(tmp_path),
                             kodi_profile=reference.profile)
    ours_cache = os.path.join(str(tmp_path), "cache")
    theirs_cache = os.path.join(reference.profile, "cache")

    for build in range(BUILDS_EACH):
        seed = rng.randint(0, 2 ** 32)
        salt = "%d-%d" % (scenario, build)
        library.salt = salt

        theirs = reference.build(numbers, settings2, settings, items, salt, seed)
        builder.rng = random.Random(seed)
        for n in numbers:
            builder.build(n)

        for n in numbers:
            where = "scenario %d, build %d, channel %d" % (scenario, build, n)
            with open(builder.m3u_path(n), "r", encoding="utf-8") as handle:
                assert handle.read() == theirs[n][0], where + ": the channels differ"
            assert (n not in builder.hidden) == theirs[n][1], where + ": shown / hidden differs"
            for relative in ("history/channel_%d_history.json" % n,
                             "distribution_stats/channel_%d_stats.json" % n):
                assert _without_times(os.path.join(ours_cache, relative)) == \
                    _without_times(os.path.join(theirs_cache, relative)), where + ": %s differs" % relative
