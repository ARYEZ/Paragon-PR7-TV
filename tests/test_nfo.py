"""The library read from NFO files gives the entries Paragon TV wrote.

The NFOs here are laid out like the owner's (the renamers' file names, Kodi's
NFO fields); the expected lines are in the form of a real channel_5.m3u.
"""

import os

from pr7tv.engine.entries import make_entry
from pr7tv.engine.library import EPISODES, MOVIES, Library
from pr7tv.engine.nfo import Mount, scan

SERVER = "nfs://10.0.0.39/mnt/user/TELEVISION"

EPISODE = """<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>
<episodedetails>
    <title>{title}</title>
    <showtitle>{show}</showtitle>
    <season>{season}</season>
    <episode>{episode}</episode>
    <displayseason>-1</displayseason>
    <plot>{plot}</plot>
    <runtime>{runtime}</runtime>
    <playcount>{playcount}</playcount>
    <genre>{genre}</genre>
    <fileinfo>
        <streamdetails>
            <video>
                <codec>x264</codec>
                <durationinseconds>{seconds}</durationinseconds>
            </video>
            <audio><codec>eac3</codec><channels>6</channels></audio>
        </streamdetails>
    </fileinfo>
    <actor><name>Someone</name><role>Somebody</role></actor>
</episodedetails>
"""

MOVIE = """<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>
<movie>
    <title>{title}</title>
    <plot>{plot}</plot>
    <runtime>{runtime}</runtime>
    <playcount>0</playcount>
    <genre>{genre}</genre>
    <set><name>A Collection</name></set>
    <fileinfo><streamdetails><video><durationinseconds>{seconds}</durationinseconds></video></streamdetails></fileinfo>
</movie>
"""


def _put(root, relative, text):
    path = os.path.join(root, relative)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def _episode(root, show, season, episode, title, seconds=1309, runtime=22, genre="Animation Elite",
             plot="The family plans a party.", folder=True, playcount=0):
    name = "%02dx%02d - %s - %s - %s - 1080 - 6 - EAC3 - None" % (season, episode, title, show, genre)
    base = os.path.join(show, "Season %d" % season, name) if folder else os.path.join(show, name)
    _put(root, base + ".mkv", "")
    _put(root, base + ".nfo", EPISODE.format(title=title, show=show, season=season, episode=episode,
                                             plot=plot, runtime=runtime, genre=genre, seconds=seconds,
                                             playcount=playcount))
    return base


def test_an_episode_is_written_as_paragon_tv_wrote_it(tmp_path):
    root = str(tmp_path)
    base = _episode(root, "Some Show!", 5, 1, "1600 Candles", plot="It&apos;s the Smiths&apos; big day.")
    items = scan(Mount(root, SERVER))
    assert len(items) == 1
    entry = make_entry(items[0], show_season_episode=True)
    assert entry.text == ("1309,Some Show!//5x01. 1600 Candles (S05E01)//It's the Smiths' big day.\n"
                          + SERVER + "/" + base.replace(os.sep, "/") + ".mkv")
    item = items[0]
    assert (item.kind, item.title, item.season, item.episode, item.genres, item.runtime) == \
        (EPISODES, "1600 Candles", 5, 1, ("Animation Elite",), 22 * 60)


def test_three_digit_episodes_and_no_season_folder(tmp_path):
    root = str(tmp_path)
    _episode(root, "THE BEE", 1, 126, "Woke", seconds=300, genre="Bumpers", plot="", folder=False)
    entry = make_entry(scan(Mount(root, SERVER))[0], show_season_episode=True)
    assert entry.info == "300,THE BEE//1x126. Woke (S01E126)//"


def test_no_stream_details_falls_back_to_the_runtime(tmp_path):
    root = str(tmp_path)
    _episode(root, "Show", 2, 3, "Ep", seconds="", runtime=30)
    assert make_entry(scan(Mount(root, SERVER))[0]).info.startswith("1800,Show//2x03. Ep//")


def test_a_movie_and_its_genres(tmp_path):
    root = str(tmp_path)
    _put(root, "Films/Big Film - PG-13 - Superhero - 1080/Big Film.mkv", "")
    _put(root, "Films/Big Film - PG-13 - Superhero - 1080/Big Film.nfo",
         MOVIE.format(title="Big Film: Part One", plot="Heroes &amp; villains.", runtime=149,
                      genre="Superhero / Action", seconds=8961) + "https://example.org/movie/1\n")
    _put(root, "Other/Second.mp4", "")
    _put(root, "Other/movie.nfo", MOVIE.format(title="Second", plot="", runtime=90, genre="Drama", seconds=0))
    items = sorted(scan(Mount(root, "nfs://10.0.0.39/mnt/user/MOVIES")), key=lambda i: i.title)
    assert [(i.kind, i.title, i.genres) for i in items] == [
        (MOVIES, "Big Film: Part One", ("Superhero", "Action")), (MOVIES, "Second", ("Drama",))]
    assert make_entry(items[0]).text == ("8961,Big Film: Part One////Heroes & villains.\n"
                                         "nfs://10.0.0.39/mnt/user/MOVIES/Films/"
                                         "Big Film - PG-13 - Superhero - 1080/Big Film.mkv")
    assert make_entry(items[1]).info == "5400,Second////"
    assert Library(items).in_genre(MOVIES, "superhero") == [items[0]]


def test_episodes_take_their_shows_genres(tmp_path):
    root = str(tmp_path)
    _episode(root, "Show", 1, 1, "Ep", genre="Comedy")
    _put(root, "Show/tvshow.nfo", "<tvshow><title>Show</title><genre>Animation Elite</genre></tvshow>")
    assert scan(Mount(root, SERVER))[0].genres == ("Animation Elite",)


def test_files_without_an_nfo_or_with_a_broken_one_are_left_out(tmp_path):
    root = str(tmp_path)
    _put(root, "Show/Season 1/01x01 - A.mkv", "")
    _put(root, "Show/Season 1/01x02 - B.mkv", "")
    _put(root, "Show/Season 1/01x02 - B.nfo", "<episodedetails><title>B")
    _put(root, "Show/Season 1/notes.txt", "")
    assert scan(Mount(root, SERVER)) == []


def test_the_show_title_is_the_tvshow_nfos(tmp_path):
    """Kodi's showtitle is the show's <title> (tvshow.nfo); the episode's own <showtitle> only without one."""
    root = str(tmp_path)
    _put(root, "Bobs/Season 1/01x01 - Pilot.mkv", "")
    _put(root, "Bobs/Season 1/01x01 - Pilot.nfo",
         "<episodedetails><title>Pilot</title><season>1</season><episode>1</episode></episodedetails>")
    _put(root, "Bobs/tvshow.nfo", "<tvshow><title>Bob's Burgers</title><genre>Comedy</genre></tvshow>")
    _put(root, "Lone/01x01 - A.mkv", "")
    _put(root, "Lone/01x01 - A.nfo", "<episodedetails><title>A</title><showtitle>Lone Show</showtitle></episodedetails>")
    shows = {item.title: item.showtitle for item in scan(Mount(root, SERVER))}
    assert shows == {"Pilot": "Bob's Burgers", "A": "Lone Show"}


def test_h265_files_are_left_out(tmp_path):
    """The owner's rule: H.265 never goes in a channel (by the NFO's codec, or x265 / HEVC in the file name)."""
    from pr7tv.engine.nfo import Mount, scan
    folder = tmp_path / "Show" / "Season 1"
    folder.mkdir(parents=True)
    for stem, codec in (("01 - a", "h264"), ("02 - b", "hevc"), ("03 - c.x265", ""), ("04 - d", "")):
        (folder / (stem + ".mkv")).write_bytes(b"")
        (folder / (stem + ".nfo")).write_text(
            "<episodedetails><title>%s</title><season>1</season><episode>1</episode><fileinfo><streamdetails><video>"
            "<codec>%s</codec></video></streamdetails></fileinfo></episodedetails>" % (stem, codec))
    titles = sorted(item.title for item in scan(Mount(str(tmp_path), "nfs://s/mnt/user/TV")))
    assert titles == ["01 - a", "04 - d"]
