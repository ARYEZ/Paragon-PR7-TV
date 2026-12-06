"""The server shares a box's channels play from, found in its channel files (nfs://SERVER/mnt/user/SHARE/...),
for pr7tv.json and the mounts. Used by the standalone box's setup and by tools/try_setup.py."""

import json
import os
import re

SHARE = re.compile(r"^nfs://([^/]+)(/mnt/user/[^/]+)/")
from ..engine.music import AUDIO_EXTS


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


def write_sources(data, mount_root):
    """DATA/pr7tv.json's "video" / "music": each share mounted at MOUNT_ROOT/SHARE (a share whose files are
    mostly songs is music); its other keys are kept. The mounts to make: [(SERVER:EXPORT, local)]."""
    mounts, sources = [], {"video": [], "music": []}
    for (server, export), (songs, others) in sorted(shares(os.path.join(data, "cache")).items()):
        local = os.path.join(mount_root, os.path.basename(export))
        kind = "music" if songs > others else "video"
        sources[kind].append({"local": local, "recorded": "nfs://%s%s" % (server, export)})
        mounts.append(("%s:%s" % (server, export), local))
    path = os.path.join(data, "pr7tv.json")
    try:
        with open(path, encoding="utf-8") as handle:
            kept = json.load(handle)
    except (OSError, ValueError):
        kept = {}
    kept.update(sources)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(kept, handle, indent=1)
    return mounts
