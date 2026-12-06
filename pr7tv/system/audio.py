"""The standalone box's sound output, for mpv (PR7-TV's --audio-device).

    python -m pr7tv.system.audio DATA      prints it ("" = mpv's own choice)

The box plays through ALSA directly, as Kodi did on LibreELEC (no sound server: PR7-TV runs as root). The
device: the one Kodi used, carried over into DATA/pr7tv.json's "audio_device" (carry.read_audio_device); else
the HDMI output a screen is plugged into (ALSA's "hdmi:CARD=<card>,DEV=<n>", n counting the card's HDMI
outputs, found by their ELD's monitor_present); else mpv's default.
"""

import glob
import json
import os
import re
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


def device(data, asound="/proc/asound"):
    try:
        with open(os.path.join(data, "pr7tv.json"), encoding="utf-8") as handle:
            carried = json.load(handle).get("audio_device")
    except (OSError, ValueError, AttributeError):
        carried = None
    if carried:
        return carried
    for card_id, number, connected in hdmi_outputs(asound):
        if connected:
            return "alsa/hdmi:CARD=%s,DEV=%d" % (card_id, number)
    return ""


if __name__ == "__main__":
    print(device(sys.argv[1] if len(sys.argv) > 1 else "."))
