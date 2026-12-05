"""The video test picks a spread of the owner's kinds of file (it can't play here: no screen)."""

import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("video_test", os.path.join(HERE, "..", "tools", "video_test.py"))
video_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(video_test)


def test_kind_comes_from_the_renamers_tags():
    name = "/tv/Futurama/Season 4/04x08 - Godfellas - Futurama - Animation Elite - 1080 - 2 - EAC3 - None.mkv"
    assert video_test.kind_of(name) == "1080 2 EAC3"
    assert video_test.kind_of("/tv/odd name.mp4") == ".mp4"


def test_pick_spreads_over_kinds(tmp_path):
    files = []
    for kind, count in (("1080 - 6 - EAC3", 50), ("1080 - 8 - DTS-HD", 3), ("720 - 2 - AAC", 2)):
        for n in range(count):
            files.append("/tv/S/%02dx01 - T - S - G - %s - None.mkv" % (n, kind))
    chosen = video_test.pick(files, 6, seed=1)
    assert len(chosen) == 6 and len(set(chosen)) == 6
    assert {video_test.kind_of(f) for f in chosen} == {"1080 6 EAC3", "1080 8 DTS-HD", "720 2 AAC"}
    assert video_test.pick(files, 6, seed=1) == chosen


def test_find_files(tmp_path):
    for name in ("a.mkv", "b.MP4", "c.nfo", "d/e.ts"):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
    found = [os.path.relpath(p, str(tmp_path)) for p in video_test.find_files([str(tmp_path)])]
    assert sorted(found) == ["a.mkv", "b.MP4", "d/e.ts"]
