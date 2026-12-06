#!/usr/bin/env python3
"""Get a copy of a Paragon TV box's data folder ready for trying PR7-TV on a computer (try_pr7tv.sh).

    python tools/try_setup.py DATA [--mount-root /mnt/pr7tv]

- Writes DATA/pr7tv.json: the server shares the channels play from, found in
  the channel files themselves (nfs://SERVER/mnt/user/SHARE/...), each to be
  mounted at MOUNT_ROOT/SHARE; a share whose files are mostly songs is music.
- Keeps the box's channels as they are: no rebuild for a try-out (PR7-TV reads
  the library in the background for the speed dial's shows, but the channels
  stay the box's). ForceChannelReset (settings.xml) and every Channel_N_changed
  (settings2.xml) are set to false in the copy.
- Prints the mounts to make, one per line: "SERVER:/mnt/user/SHARE MOUNT_ROOT/SHARE".

Only the copy in DATA is changed; the box is never touched.
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pr7tv.engine.config import read_settings_file, write_settings_file  # noqa: E402
from pr7tv.engine.music import AUDIO_EXTS  # noqa: E402

SHARE = re.compile(r"^nfs://([^/]+)(/mnt/user/[^/]+)/")


def shares(cache):
    """{(server, export): [songs, others]} from the channel files' item lines."""
    found = {}
    for name in sorted(os.listdir(cache)):
        if not (name.startswith("channel_") and name.endswith(".m3u")):
            continue
        with open(os.path.join(cache, name), encoding="utf-8", errors="replace", newline="") as handle:
            for line in handle.read().split("\n"):
                match = SHARE.match(line.strip())
                if not match:
                    continue
                counts = found.setdefault(match.groups(), [0, 0])
                counts[0 if os.path.splitext(line.strip())[1].lower() in AUDIO_EXTS else 1] += 1
    return found


def setup(data, mount_root="/mnt/pr7tv"):
    cache = os.path.join(data, "cache")
    if not os.path.isfile(os.path.join(data, "settings2.xml")) or not os.path.isdir(cache):
        raise SystemExit("%s isn't a Paragon TV data folder (settings2.xml and cache/ are missing)" % data)
    mounts, sources = [], {"video": [], "music": []}
    for (server, export), (songs, others) in sorted(shares(cache).items()):
        local = os.path.join(mount_root, os.path.basename(export))
        kind = "music" if songs > others else "video"
        sources[kind].append({"local": local, "recorded": "nfs://%s%s" % (server, export)})
        mounts.append("%s:%s %s" % (server, export, local))
    with open(os.path.join(data, "pr7tv.json"), "w", encoding="utf-8") as handle:
        json.dump(sources, handle, indent=1)

    settings_path = os.path.join(data, "settings.xml")
    if os.path.isfile(settings_path):
        settings = read_settings_file(settings_path)
        if settings.get("ForceChannelReset", "false") != "false":
            settings["ForceChannelReset"] = "false"
            write_settings_file(settings_path, settings, sort=True)
    settings2_path = os.path.join(data, "settings2.xml")
    settings2 = read_settings_file(settings2_path)
    changed = [name for name in settings2 if re.fullmatch(r"Channel_\d+_changed", name) and settings2[name] != "false"]
    if changed:
        for name in changed:
            settings2[name] = "false"
        write_settings_file(settings2_path, settings2)
    return mounts


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("data")
    parser.add_argument("--mount-root", default="/mnt/pr7tv")
    args = parser.parse_args()
    for line in setup(args.data, args.mount_root):
        print(line)


if __name__ == "__main__":
    main()
