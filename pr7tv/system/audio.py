"""The standalone box's sound output, for mpv (PR7-TV's --audio-device).

    python -m pr7tv.system.audio DATA      prints it ("" = mpv's own choice)

The box plays through ALSA directly, as Kodi did on LibreELEC (no sound server: PR7-TV runs as root). The
device: the one Kodi used, carried over into DATA/pr7tv.json's "audio_device" (carry.read_audio_device); else
the HDMI output a screen is plugged into (ALSA's "hdmi:CARD=<card>,DEV=<n>", n counting the card's HDMI
outputs, found by their ELD's monitor_present); else mpv's default. Each is tried first (opens): one that
ALSA can't open is passed over.
"""

import glob
import json
import os
import re
import subprocess
import sys


def hdmi_outputs(asound="/proc/asound"):
    """[(card id, n, connected)] for each card's HDMI / DisplayPort outputs, in order."""
    found = []
    for card in sorted(glob.glob(os.path.join(asound, "card[0-9]*")), key=lambda p: int(re.sub(r"\D", "", p) or 0)):
        try:
            with open(os.path.join(card, "id"), encoding="utf-8") as handle:
                card_id = handle.read().strip()
        except OSError:
            continue
        elds = sorted(glob.glob(os.path.join(card, "eld#*")),
                      key=lambda p: tuple(int(n) for n in re.findall(r"\d+", os.path.basename(p))))
        for number, eld in enumerate(elds):
            try:
                with open(eld, encoding="utf-8", errors="replace") as handle:
                    connected = bool(re.search(r"^monitor_present\s+1\s*$", handle.read(), re.M))
            except OSError:
                connected = False
            found.append((card_id, number, connected))
    return found


def opens(mpv_device, run=subprocess.run):
    """ALSA can open the device (a second of silence through aplay; PR7-TV isn't running, so it isn't busy). The
    owner's first CN60 carried Kodi's device, which Debian's ALSA didn't have: mpv played with no sound at all."""
    name = mpv_device[len("alsa/"):] if mpv_device.startswith("alsa/") else mpv_device
    try:
        return run(["aplay", "-q", "-D", name, "-d", "1", "-f", "S16_LE", "-c", "2", "-r", "48000", "/dev/zero"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def device(data, asound="/proc/asound", run=subprocess.run):
    try:
        with open(os.path.join(data, "pr7tv.json"), encoding="utf-8") as handle:
            carried = json.load(handle).get("audio_device")
    except (OSError, ValueError, AttributeError):
        carried = None
    outputs = hdmi_outputs(asound)
    candidates = ([carried] if carried else []) + \
        ["alsa/hdmi:CARD=%s,DEV=%d" % (card, n) for card, n, connected in outputs if connected] + \
        ["alsa/hdmi:CARD=%s,DEV=%d" % (card, n) for card, n, connected in outputs if not connected]
    for candidate in candidates:
        if opens(candidate, run):
            return candidate
    return ""                     # mpv's own choice


if __name__ == "__main__":
    print(device(sys.argv[1] if len(sys.argv) > 1 else "."))
