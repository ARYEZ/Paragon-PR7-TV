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
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pr7tv.engine.config import read_settings_file, write_settings_file  # noqa: E402
from pr7tv.system.shares import shares, write_sources  # noqa: E402,F401


def setup(data, mount_root="/mnt/pr7tv"):
    cache = os.path.join(data, "cache")
    if not os.path.isfile(os.path.join(data, "settings2.xml")) or not os.path.isdir(cache):
        raise SystemExit("%s isn't a Paragon TV data folder (settings2.xml and cache/ are missing)" % data)
    if os.path.exists(os.path.join(data, "pr7tv.json")):
        os.remove(os.path.join(data, "pr7tv.json"))         # a fresh copy's: only the shares
    mounts = ["%s %s" % mount for mount in write_sources(data, mount_root)]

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
