"""What the box's remotes and keyboards send, read straight from the kernel (no X in between):

    python -m pr7tv.system.keys [SECONDS]

Lists the input devices, then prints each button press and release for SECONDS (default 20) as the device's name,
the kernel's key code and its name. For mapping a remote's buttons as LibreELEC's Kodi did (the owner's bedroom
remote, 2026-12-10: only its volume worked). Run as root.
"""

import glob
import os
import select
import struct
import sys
import time

EVENT = struct.Struct("llHHi")          # struct input_event: time (2 longs), type, code, value
EV_KEY = 1
NAMES = {
    1: "KEY_ESC", 14: "KEY_BACKSPACE", 28: "KEY_ENTER", 57: "KEY_SPACE", 102: "KEY_HOME", 103: "KEY_UP",
    104: "KEY_PAGEUP", 105: "KEY_LEFT", 106: "KEY_RIGHT", 107: "KEY_END", 108: "KEY_DOWN", 109: "KEY_PAGEDOWN",
    113: "KEY_MUTE", 114: "KEY_VOLUMEDOWN", 115: "KEY_VOLUMEUP", 116: "KEY_POWER", 119: "KEY_PAUSE",
    127: "KEY_COMPOSE", 128: "KEY_STOP", 139: "KEY_MENU", 142: "KEY_SLEEP", 150: "KEY_WWW", 158: "KEY_BACK",
    159: "KEY_FORWARD", 163: "KEY_NEXTSONG", 164: "KEY_PLAYPAUSE", 165: "KEY_PREVIOUSSONG", 166: "KEY_STOPCD",
    167: "KEY_RECORD", 168: "KEY_REWIND", 172: "KEY_HOMEPAGE", 174: "KEY_EXIT", 207: "KEY_PLAY", 208: "KEY_FASTFORWARD",
    217: "KEY_SEARCH", 226: "KEY_MEDIA", 272: "BTN_LEFT", 273: "BTN_RIGHT", 274: "BTN_MIDDLE", 352: "KEY_OK",
    353: "KEY_SELECT", 354: "KEY_GOTO", 357: "KEY_OPTION", 358: "KEY_INFO", 362: "KEY_PROGRAM", 365: "KEY_EPG",
    366: "KEY_PVR", 370: "KEY_SUBTITLE", 377: "KEY_TV", 385: "KEY_RADIO", 388: "KEY_TEXT", 392: "KEY_AUDIO",
    393: "KEY_VIDEO", 398: "KEY_RED", 399: "KEY_GREEN", 400: "KEY_YELLOW", 401: "KEY_BLUE", 402: "KEY_CHANNELUP",
    403: "KEY_CHANNELDOWN", 407: "KEY_NEXT", 412: "KEY_PREVIOUS", 438: "KEY_CONTEXT_MENU", 512: "KEY_NUMERIC_0",
}
NAMES.update({2 + i: "KEY_%d" % ((i + 1) % 10) for i in range(10)})
NAMES.update({513 + i: "KEY_NUMERIC_%d" % (i + 1) for i in range(9)})


def devices():
    """[(event file, name)] of every input device."""
    found = []
    for path in sorted(glob.glob("/dev/input/event*"), key=lambda p: int(p.rsplit("event", 1)[1])):
        number = path.rsplit("event", 1)[1]
        try:
            with open("/sys/class/input/event%s/device/name" % number) as handle:
                name = handle.read().strip()
        except OSError:
            name = "?"
        found.append((path, name))
    return found


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    seconds = float(argv[0]) if argv else 20.0
    listed = devices()
    print("input devices:")
    for path, name in listed:
        print("  %s  %s" % (path, name))
    files = {}
    for path, name in listed:
        try:
            files[os.open(path, os.O_RDONLY | os.O_NONBLOCK)] = (path, name)
        except OSError as error:
            print("  (can't read %s: %s)" % (path, error))
    print("press the remote's buttons now (%d s)..." % seconds, flush=True)
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        ready, _, _ = select.select(list(files), [], [], max(0.0, end - time.monotonic()))
        for fd in ready:
            try:
                data = os.read(fd, EVENT.size * 64)
            except OSError:
                continue
            for offset in range(0, len(data) - EVENT.size + 1, EVENT.size):
                _, _, kind, code, value = EVENT.unpack_from(data, offset)
                if kind == EV_KEY and value in (0, 1):
                    print("%-32s %-18s code %3d %s" % (files[fd][1][:32], NAMES.get(code, "?"), code,
                                                      "down" if value else "up"), flush=True)
    for fd in files:
        os.close(fd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
