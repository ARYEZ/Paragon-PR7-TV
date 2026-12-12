"""The standalone box's sound output, for mpv (PR7-TV's --audio-device).

    python -m pr7tv.system.audio DATA      prints it ("" = mpv's own choice)

The box plays through ALSA directly, as Kodi did on LibreELEC (no sound server: PR7-TV runs as root). The
device: the one Kodi used, carried over into DATA/pr7tv.json's "audio_device" (carry.read_audio_device); else
the HDMI output a screen is plugged into (ALSA's "hdmi:CARD=<card>,DEV=<n>", n counting the card's HDMI
outputs, found by their ELD's monitor_present); else mpv's default. Each is tried first (opens): one that
ALSA can't open is passed over.

Kodi's HDMI output comes after the one with a screen on it when that isn't it: the owner's master (2026-12-08)
carried "hdmi:CARD=PCH,DEV=1" from LibreELEC 8's kernel, while this kernel gives the TV's port the card's first
HDMI device (Intel's ports take their devices as screens come); DEV=1 opened, and nothing played.
"""

import glob
import json
import os
import re
import subprocess
import sys


JACK = re.compile(r"name='HDMI/DP,pcm=(\d+) Jack'.*?: values=(on|off)", re.S)


def jacks(index, run=subprocess.run):
    """{pcm: connected} from the card's "HDMI/DP,pcm=N Jack" controls (amixer), or {} if it can't say. ALSA's
    hdmi:CARD=..,DEV=n is the card's n-th HDMI PCM in this order (HDA-Intel.conf: 3, 7, 8, 9, 10...)."""
    try:
        text = run(["amixer", "-c", str(index), "contents"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                   timeout=10).stdout.decode(errors="replace")
    except (OSError, subprocess.TimeoutExpired, AttributeError):
        return {}
    found = {}
    for block in re.split(r"\n(?=numid=)", text):
        match = JACK.search(block)
        if match:
            found[int(match.group(1))] = match.group(2) == "on"
    return found


VC4 = re.compile(r"vc4hdmi(\d)$")


def drm_connected(port, drm="/sys/class/drm"):
    """A screen is on the box's HDMI port `port` (1, 2...): the kernel's connector says so."""
    for status in glob.glob(os.path.join(drm, "card*-HDMI-A-%d" % port, "status")):
        try:
            with open(status, encoding="utf-8") as handle:
                if handle.read().strip() == "connected":
                    return True
        except OSError:
            pass
    return False


def hdmi_outputs(asound="/proc/asound", run=subprocess.run, drm="/sys/class/drm"):
    """[(card id, n, connected)] for each card's HDMI / DisplayPort outputs, in order: by the card's jack
    controls; where it has none, by its ELD files (one per output on older systems; the owner's master has 9 ELDs
    for its 5 HDMI devices, so the jacks come first)."""
    found = []
    for card in sorted(glob.glob(os.path.join(asound, "card[0-9]*")), key=lambda p: int(re.sub(r"\D", "", p) or 0)):
        try:
            with open(os.path.join(card, "id"), encoding="utf-8") as handle:
                card_id = handle.read().strip()
        except OSError:
            continue
        index = int(re.sub(r"\D", "", os.path.basename(card)) or 0)
        pi = VC4.match(card_id)
        if pi:              # a Raspberry Pi's HDMI port (vc4hdmi0 = HDMI 0, the kernel's HDMI-A-1): no jack, no ELD
            found.append((card_id, 0, drm_connected(int(pi.group(1)) + 1, drm)))
            continue
        by_jack = jacks(index, run)
        if by_jack:
            found.extend((card_id, n, by_jack[pcm]) for n, pcm in enumerate(sorted(by_jack)))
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


def device(data, asound="/proc/asound", run=subprocess.run, drm="/sys/class/drm"):
    try:
        with open(os.path.join(data, "pr7tv.json"), encoding="utf-8") as handle:
            carried = json.load(handle).get("audio_device")
    except (OSError, ValueError, AttributeError):
        carried = None
    outputs = hdmi_outputs(asound, run, drm)
    screens = ["alsa/hdmi:CARD=%s,DEV=%d" % (card, n) for card, n, connected in outputs if connected]
    others = ["alsa/hdmi:CARD=%s,DEV=%d" % (card, n) for card, n, connected in outputs if not connected]
    if carried and not (carried in others and screens):
        candidates = [carried] + screens + others
    else:                         # Kodi's HDMI output has no screen on it now, another has: that one first
        candidates = screens + ([carried] if carried else []) + others
    seen = set()
    candidates = [c for c in candidates if not (c in seen or seen.add(c))]
    for candidate in candidates:
        if opens(candidate, run):
            return candidate
    return ""                     # mpv's own choice


if __name__ == "__main__":
    print(device(sys.argv[1] if len(sys.argv) > 1 else "."))
