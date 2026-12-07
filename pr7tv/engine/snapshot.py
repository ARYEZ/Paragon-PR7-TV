"""What is on every channel, written down for Paragon Home's web remote: Paragon TV's WebRemoteSnapshot.py.

Every 10 s (WEB_REMOTE_EVERY) while the television is on, DATA/webremote_now.json:

    {"at": <unix time>, "channels": [{"number", "title", "episode", "elapsed", "duration", "paused"}, ...]}

Each channel walked from the point it was last known at (playlistPosition / showTimeOffset at lastAccessTime) to
now, as EPGWindow does; the tuned channel from the player instead (it may have been paused or sought). Channels
never tuned since the television came on (no lastAccessTime) are left out. Titles cut at 200 characters; the episode
title as Paragon TV's getItemEpisodeTitle gives it ("1x01. Pilot" -> "Pilot"). Written to a temporary name and moved
into place. Never raises.

Not ported: the walk's resume cache (_ANCHORS), there for Kodi's Playlist semaphore round trips; PR7-TV's playlist
lookups are plain list reads.
"""

import json
import logging
import os
import time

log = logging.getLogger("pr7tv.snapshot")

SNAPSHOT_FILE = "webremote_now.json"
WEB_REMOTE_EVERY = 10.0
MAX_STEPS = 4000
MAX_TEXT = 200


def _walk(channel, position, start, target):
    steps = 0
    while start > target and steps < MAX_STEPS:
        position -= 1
        start -= channel.itemDuration(position)
        steps += 1
    while steps < MAX_STEPS:
        duration = channel.itemDuration(position)
        if duration <= 0:
            break
        if start + duration > target:
            break
        start += duration
        position += 1
        steps += 1
    return position, start


def _one(tv, number, channel, now):
    if number == tv.current and tv.player.path is not None:
        position, offset, reference = channel.playlistPosition, tv.player.position() or 0, now
    else:
        position, offset, reference = channel.playlistPosition, channel.showTimeOffset, channel.lastAccessTime
    if not reference:
        return None
    position, start = _walk(channel, position, reference - offset, now)
    item = channel.playlist.item(position)
    if item is None:
        return None
    return {"number": number, "title": (item.title or "")[:MAX_TEXT],
            "episode": (item.shown_episode_title or "")[:MAX_TEXT],
            "elapsed": max(0, int(now - start)), "duration": int(item.duration),
            "paused": bool(getattr(channel, "isPaused", False))}


def collect(tv, now):
    found = []
    for index, channel in enumerate(tv.channels):
        if channel is None or not channel.isValid:
            continue
        try:
            entry = _one(tv, index + 1, channel, now)
        except Exception:                       # noqa: BLE001 - one bad channel isn't the other thirty
            continue
        if entry is not None:
            found.append(entry)
    return found


def write(tv, folder, now=None):
    """The snapshot beside the channel settings. True if it was written."""
    now = time.time() if now is None else now
    path = os.path.join(folder, SNAPSHOT_FILE)
    temporary = path + ".tmp"
    try:
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump({"at": int(now), "channels": collect(tv, now)}, handle)
        os.replace(temporary, path)
        return True
    except OSError as error:
        log.error("web remote: couldn't write %s: %s", path, error)
        try:
            os.remove(temporary)
        except OSError:
            pass
        return False
