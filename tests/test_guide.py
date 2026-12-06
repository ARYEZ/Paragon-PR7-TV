"""The guide: PR7-TV's against Paragon TV's own EPGWindow, on generated line-ups.

Each scenario makes channels (TV, movies, bumpers, music; some paused, some
not shown), art and NFO files for some items, a channel being watched and a
moment, opens both guides, presses the same random keys on both and compares
after every key: every cell's x, width and label, the focus, the times, the
channel names, numbers and logos, the time bar and the selected show's info.
It ends with Select (tune, or "Tune in at ...") and compares what that did.
"""

import os
import random

import pytest

from pr7tv.engine.channel import Channel
from pr7tv.engine.config import PtvConfig
from pr7tv.engine.playlist import Playlist, PlaylistItem, m3u_text
from pr7tv.engine.tv import Player, Television
from pr7tv.ui.guide import Guide, clean_display_text
from reference_epg import OldGuide, load_epg
from reference_ptv import ReferencePTV

VIDEO_NAMES = ["Animation Elite", "Comedy TV", "Drama", "Sci-Fi Movies", "Bumpers", "Café Classics", "Cartoons",
               "Adult Swim", "Kids", "Action"]
MUSIC_NAMES = ["Music - Rock", "Eighties Radio", "Jazz Lounge", "Metal Genre", "Hip Hop"]
PLAIN_NAMES = ["Chill", "Lounge"]          # music only by Channel_N_type (which Paragon TV read from settings.xml)
SHOWS = ["Archer", "The Simpsons", "Rick and Morty", "Pokémon", "Tom &amp; Jerry", "Bob’s Burgers",
         "Family Guy", "Futurama"]
ARTISTS = ["All That Remains", "Metallica", "Björk", "AC/DC"]


class StandPlayer(Player):
    def __init__(self, position):
        self.at = position

    def is_playing(self):
        return True

    def is_paused(self):
        return False

    def position(self):
        return self.at


def make_media(root, rng):
    """Files for some items: show folders with art, movies with NFOs, songs with NFO plots."""
    files = {"episodes": [], "movies": [], "songs": []}
    for s, show in enumerate(SHOWS[:4]):
        folder = os.path.join(root, "TV", "show%d" % s)
        season = os.path.join(folder, rng.choice(["Season 1", "S01", "Specials"]))
        os.makedirs(season)
        art = rng.choice([None, "landscape.jpg", "fanart.png", "art.png"])
        if art:
            open(os.path.join(folder if rng.random() < 0.8 else season, art), "w").close()
        for e in range(3):
            path = os.path.join(season, "ep%d.mkv" % e)
            open(path, "w").close()
            files["episodes"].append(path)
    for m in range(4):
        folder = os.path.join(root, "Movies", "movie%d" % m)
        os.makedirs(folder)
        path = os.path.join(folder, "movie%d.mkv" % m)
        open(path, "w").close()
        kind = m % 4
        if kind == 0:
            nfo = "<movie><tagline>Every hero has a beginning — café</tagline></movie>"
        elif kind == 1:
            nfo = "<movie><outline>%s</outline></movie>" % ("A long outline " * 10)
        elif kind == 2:
            nfo = "<movie><outline>Short.</outline></movie>"
        else:
            nfo = "<movie><title>no tagline</title></movie>"
        name = "movie.nfo" if m == 2 else "movie%d.nfo" % m
        with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
            handle.write(nfo)
        files["movies"].append(path)
    folder = os.path.join(root, "Music")
    os.makedirs(folder)
    for a, artist in enumerate(ARTISTS):
        for name in ("%s - Song %d - Album - Rock - 1999" % (artist, a), "%s - Song %d" % (artist, a),
                     "track%d" % a, "%s - Single -  - Metal" % artist):
            path = os.path.join(folder, name.replace("/", "_") + ".mp3")
            open(path, "w").close()
            if rng.random() < 0.3:
                with open(os.path.splitext(path)[0] + ".nfo", "w", encoding="utf-8") as handle:
                    handle.write("<episodedetails><plot>An audio drama, part %d</plot></episodedetails>" % a
                                 if rng.random() < 0.7 else "<episodedetails><outline>Outline only</outline>"
                                 "</episodedetails>")
            files["songs"].append(path)
    return files


def make_entries(rng, kind, files):
    entries = []
    for _ in range(rng.randint(1, 30)):
        roll = rng.random()
        if kind == "music":
            artist = rng.choice(ARTISTS)
            title = rng.choice(["Song", "%s - Song" % artist, "Café &amp; Bar", ""])
            path = rng.choice(files["songs"]) if rng.random() < 0.7 else "nfs://10.0.0.39/music/x%d.flac" % rng.randint(1, 9)
            info = "%s////" % title
            duration = rng.randint(30, 600)
        elif roll < 0.25:
            info = "%s//%s//%s" % (rng.choice(["TELEVISION", "Bumper"]), "", "")
            path = "nfs://10.0.0.39/mnt/user/BUMPERS/b%d.mp4" % rng.randint(1, 50)
            duration = rng.randint(5, 59)
        elif roll < 0.4:
            info = "%s////%s" % (rng.choice(["Avengers", "Amélie", "Movie – Two"]), "A plot.")
            path = rng.choice(files["movies"]) if rng.random() < 0.8 else "nfs://10.0.0.39/movies/m.mkv"
            duration = rng.choice([rng.randint(60, 200), rng.randint(4800, 9000)])
        else:
            show = rng.choice(SHOWS)
            label = "%dx%02d. %s" % (rng.randint(1, 9), rng.randint(1, 20), rng.choice(["Pilot", "Mole Hunt",
                                                                                         "Café “night”"]))
            if rng.random() < 0.2:
                label = rng.choice(["Plain title", ""])
            info = "%s//%s//%s" % (show, label, rng.choice(["", "Sterling goes\ton a mission.", "A&amp;B"]))
            path = rng.choice(files["episodes"]) if rng.random() < 0.7 else "nfs://10.0.0.39/tv/e%d.mkv" % rng.randint(1, 9)
            duration = rng.choice([rng.randint(60, 179), rng.randint(180, 900), rng.randint(1200, 2700)])
        entries.append("%d,%s\n%s" % (duration, info, path))
    return entries


def scenario(seed, tmp_path):
    rng = random.Random(seed)
    root = tmp_path / ("s%d" % seed)
    media = root / "media"
    logos = root / "logos"
    os.makedirs(logos)
    files = make_media(str(media), rng)

    count = rng.randint(3, 12)
    now = 1_700_000_000 + rng.randint(0, 86400 * 30)
    names, kinds, m3us = [], [], []
    settings2, settings = {}, {}
    for number in range(1, count + 1):
        roll = rng.random()
        if roll < 0.2:
            name, kind = rng.choice(MUSIC_NAMES), "music"
        elif roll < 0.3:
            name, kind = rng.choice(PLAIN_NAMES), "music"
            settings["Channel_%d_type" % number] = "12"
        else:
            name, kind = rng.choice(VIDEO_NAMES), "video"
            if rng.random() < 0.2:
                settings["Channel_%d_type" % number] = rng.choice(["12", "1"])
        if kind == "music" and rng.random() < 0.5:
            settings2["Channel_%d_tagline" % number] = rng.choice(["  The best of rock  ", "Café — tunes", " "])
        names.append(name)
        kinds.append(kind)
        m3us.append(m3u_text(make_entries(rng, kind, files)))
        if rng.random() < 0.5:
            open(logos / (name.encode("ascii", "ignore").decode() + "_c.png"), "w").close()
        if rng.random() < 0.5:
            open(logos / (name.encode("ascii", "ignore").decode() + ".png"), "w").close()

    settings["ClockMode"] = rng.choice(["0", "1"])
    settings["ShowEpgLogo"] = rng.choice(["true", "false"])
    settings["HideClips"] = rng.choice(["true", "false"])
    settings["ClipLength"] = str(rng.randint(0, 8))

    states = []
    valid = [rng.random() > 0.15 for _ in range(count)]
    current = rng.randint(1, count)
    valid[current - 1] = True
    for number in range(1, count + 1):
        states.append(dict(valid=valid[number - 1], paused=number != current and rng.random() < 0.1,
                           position=rng.randint(0, 40), offset=rng.randint(0, 3000),
                           access=now - rng.randint(0, 86400 * 3)))
    for number, text in enumerate(m3us, 1):
        with open(root / ("channel_%d.m3u" % number), "w", encoding="utf-8") as handle:
            handle.write(text)
    return dict(rng=rng, root=str(root), logos=str(logos) + "/", now=now, names=names, m3us=m3us,
                settings2=settings2, settings=settings, states=states, current=current)


def new_guide(s):
    channels = []
    for number, text in enumerate(s["m3us"], 1):
        path = os.path.join(s["root"], "channel_%d.m3u" % number)
        playlist = Playlist()
        assert playlist.load(path)
        c = Channel(number, playlist)
        state = s["states"][number - 1]
        c.name, c.isValid, c.isPaused = s["names"][number - 1], state["valid"], state["paused"]
        c.playlistPosition = state["position"] % playlist.size()
        c.showTimeOffset = state["offset"]
        c.lastAccessTime = state["access"]
        channels.append(c)
    config = PtvConfig(s["settings2"], s["settings"])
    tv = Television(channels, StandPlayer(s["player_at"]), config, lambda: s["now"])
    tv.current = s["current"]
    tv.playing_index = s["playing"]
    guide = Guide(tv, config, s["logos"].rstrip("/"), clock=lambda: s["now"], local_path=lambda path: path,
                  default_logo=s["default_logo"])
    return guide, tv


def old_guide(reference, module, s):
    channels = []
    for number, text in enumerate(s["m3us"], 1):
        path = os.path.join(s["root"], "channel_%d.m3u" % number)
        c = reference.Channel()
        assert c.setPlaylist(path)
        state = s["states"][number - 1]
        c.name, c.isValid, c.isPaused = s["names"][number - 1], state["valid"], state["paused"]
        c.playlistPosition = state["position"] % c.Playlist.size()
        c.showTimeOffset = state["offset"]
        c.lastAccessTime = state["access"]
        channels.append(c)
    from reference_ptv import write_settings
    write_settings(os.path.join(reference.profile, "settings2.xml"), s["settings2"])
    old = OldGuide(module, reference, channels, s["current"], s["playing"], s["player_at"], s["now"],
                   s["settings"], s["logos"])
    reference.Globals.ADDON_SETTINGS.loadSettings()
    old.overlay.hideShortItems = s["settings"]["HideClips"] == "true"
    old.overlay.shortItemLength = [15, 30, 60, 90, 120, 180, 240, 300, 360][int(s["settings"]["ClipLength"])]
    return old


def new_state(guide):
    view = guide.view()
    return {
        "rows": [[(c["x"], c["width"], c["label"]) for c in row["cells"]] for row in view["rows"]],
        "focus": (guide.focus_row, guide.focus_index), "focus_time": guide.focus_time,
        "shown": guide.shown_time, "times": guide.time_labels,
        "names": [row["name"] for row in view["rows"]], "numbers": [str(row["number"]) for row in view["rows"]],
        "logos": [guide.logo(row["number"]) if guide.show_logos else "" for row in view["rows"]], "bar": guide.time_bar_x,
        "info": (guide.info["title"], guide.info["line2"], guide.info["plot"], guide.info["art"]),
        "drawn": [(row["logo"], row["logo_set"]) for row in view["rows"]],
    }


def old_state(old, show_logos):
    state = old.state()
    if not show_logos:
        state["logos"] = [""] * 5   # Paragon TV leaves the logo images as they were: none drawn here
    # what Kodi draws: the logo if its file is there; the name only while the image has no file name
    state["drawn"] = [(path if path and os.path.exists(path) else "", bool(path)) for path in state["logos"]]
    return state


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    ref = ReferencePTV(str(tmp_path_factory.mktemp("profile")))
    return ref, load_epg(ref)


@pytest.mark.parametrize("seed", range(150))
def test_guide_moves_like_paragon_tv(reference, tmp_path, seed):
    ref, module = reference
    s = scenario(seed, tmp_path)
    rng = s["rng"]
    s["default_logo"] = ref.Globals.IMAGES_LOC + "Default.png"
    sizes = [len(text.split("#EXTINF:")) - 1 for text in s["m3us"]]
    s["playing"] = rng.randint(0, sizes[s["current"] - 1] - 1)
    s["player_at"] = rng.uniform(0, 1500)

    import xbmc
    old = old_guide(ref, module, s)
    del xbmc.LOG_LINES[:]
    old.window.onInit()

    def no_errors():
        errors = [line for level, line in xbmc.LOG_LINES if level >= xbmc.LOGERROR]
        assert not errors and not old.window.closed, "Paragon TV's guide failed:\n" + "\n".join(errors)

    no_errors()
    guide, tv = new_guide(s)
    guide.show(s["now"])
    show_logos = s["settings"]["ShowEpgLogo"] == "true"

    keys = []
    assert new_state(guide) == old_state(old, show_logos), "on opening"
    for _ in range(rng.randint(0, 25)):
        key = rng.choice(["up", "down", "left", "right", "right", "down"])
        keys.append(key)
        {"up": old.window.GoUp, "down": old.window.GoDown, "left": old.window.GoLeft,
         "right": old.window.GoRight}[key]()
        getattr(guide, key)()
        no_errors()
        assert new_state(guide) == old_state(old, show_logos), "after %s" % keys

    old.window.selectShow()
    result = guide.select()
    if old.notifications:
        message, art = old.notifications[0]
        assert result == ("later", message, art)
    elif old.overlay.newChannel:
        assert result == ("tune", old.overlay.newChannel)
    else:
        assert result is None
    for mine, theirs in zip(tv.channels, old.overlay.channels):
        assert (mine.playlistPosition, mine.showTimeOffset, mine.lastAccessTime) == \
            (theirs.playlistPosition, theirs.showTimeOffset, theirs.lastAccessTime)


def test_clean_display_text():
    assert clean_display_text("Café “night” — Tom &amp; Jerry…") == \
        'Cafe "night" -- Tom & Jerry...'
    assert clean_display_text("CafÃ©") == "Cafe"
    assert clean_display_text("a\tb\n\nc") == "a b c"
    assert clean_display_text("") == ""


def simple_guide(durations=(1800,) * 6, now=1_800_000_000 + 600):
    clock = [float(now)]
    channels = []
    for number in (1, 2, 3):
        c = Channel(number, Playlist([PlaylistItem(d, "ch%d-%d.mkv" % (number, i), "", "Show %d" % i, "1x0%d. Ep" % i)
                                      for i, d in enumerate(durations)]))
        c.isValid, c.name = True, "Channel %d" % number
        c.lastAccessTime = 1_800_000_000 - 1800 * 3       # started 3 items ago, at a half hour
        channels.append(c)
    config = PtvConfig({}, {"HideClips": "false"})
    player = StandPlayer(0)
    tv = Television(channels, player, config, lambda: clock[0])
    tv.current, tv.playing_index = 1, 3
    player.at = clock[0] - 1_800_000_000
    return Guide(tv, config, "/nonexistent", clock=lambda: clock[0]), tv, clock


def test_select_on_the_last_second_of_a_show_still_tunes():
    guide, tv, clock = simple_guide()
    guide.show()
    guide.down()                                   # channel 2: the same times, not the one being watched
    start, end = guide.cell_times(guide.focus_row, guide.focus_index)
    assert start <= clock[0] <= end
    clock[0] = end                                 # Paragon TV: start <= now <= end is "on now"
    assert guide.select() == ("tune", 2)
    clock[0] = end + 1
    assert guide.select()[0] == "later"


def test_select_waits_two_seconds_after_the_last_one():
    guide, tv, clock = simple_guide()
    guide.show()
    assert guide.press_select() == (False, None) and guide.open    # the guide was made under 2 s ago
    clock[0] += 2
    guide.down()
    closed, result = guide.press_select()
    assert closed and result == ("tune", 2) and not guide.open
    guide.show()
    clock[0] += 1
    assert guide.press_select() == (False, None) and guide.open
    clock[0] += 1
    assert guide.press_select()[0] and not guide.open


def test_no_guide_with_nothing_playing():
    guide, tv, clock = simple_guide()
    tv.player.is_playing = lambda: False
    assert guide.show() is False and not guide.open
