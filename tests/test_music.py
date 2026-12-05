"""Songs read from their tags give the entries Paragon TV wrote ("218,This Calling////")."""

import os

from mutagen.id3 import ID3, TALB, TCON, TIT2, TPE1, TRCK

from pr7tv.engine.entries import make_entry
from pr7tv.engine.library import SONGS, Library
from pr7tv.engine.music import scan_music
from pr7tv.engine.nfo import Mount

# One silent MPEG-1 Layer III frame: 128 kbit/s, 44.1 kHz, 417 bytes, 1152 samples.
FRAME = b"\xff\xfb\x90\x00" + b"\x00" * 413
FRAME_SECONDS = 1152 / 44100.0


def _mp3(path, seconds, **tags):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(FRAME * int(seconds / FRAME_SECONDS + 1))
    if tags:
        id3 = ID3()
        for frame in tags.values():
            id3.add(frame)
        id3.save(path)


def test_a_song_is_written_as_paragon_tv_wrote_it(tmp_path):
    root = str(tmp_path)
    name = "All That Remains/THE FALL OF IDEALS/All That Remains - This Calling - The Fall Of Ideals - Metal.mp3"
    _mp3(os.path.join(root, name), 10.6, title=TIT2(encoding=3, text="This Calling"),
         artist=TPE1(encoding=3, text="All That Remains"), album=TALB(encoding=3, text="The Fall Of Ideals"),
         genre=TCON(encoding=3, text="Metal"), track=TRCK(encoding=3, text="1/12"))
    items = scan_music(Mount(root, "nfs://10.0.0.39/mnt/user/AUDIO"))
    assert len(items) == 1
    song = items[0]
    assert (song.kind, song.title, song.genres, song.artist, song.album, song.track, song.duration) == \
        (SONGS, "This Calling", ("Metal",), "All That Remains", "The Fall Of Ideals", 1, 10)
    assert make_entry(song).text == "10,This Calling////\nnfs://10.0.0.39/mnt/user/AUDIO/" + name
    assert Library(items).in_genre(SONGS, "metal") == [song]


def test_several_genres_and_no_title(tmp_path):
    root = str(tmp_path)
    _mp3(os.path.join(root, "a", "Untitled Thing.mp3"), 3, genre=TCON(encoding=3, text=["Metal", "Rock / Pop"]))
    _mp3(os.path.join(root, "a", "notes.txt"), 1)
    (song,) = scan_music(Mount(root, "nfs://x"))
    assert (song.title, song.genres) == ("Untitled Thing", ("Metal", "Rock", "Pop"))


def test_unreadable_files_are_left_out(tmp_path):
    root = str(tmp_path)
    with open(os.path.join(root, "broken.mp3"), "wb") as handle:
        handle.write(b"not audio at all")
    assert scan_music(Mount(root, "nfs://x")) == []
