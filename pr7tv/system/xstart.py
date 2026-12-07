"""The standalone box's screen, set up by PR7-TV itself as it starts (app.main, when its data folder is the box's),
before its window opens. Part of PR7-TV's code, so it changes with the updates (no image needed).

The resolution is locked to 1920x1080 at 60 Hz (the owner's choice, 2026-12-07). X alone would take the TV's best
mode, 3840x2160 on a 4K TV: too much for the owner's ASUS CN60 boxes (Haswell).
"""

import re
import subprocess
import sys

MODE = (1920, 1080, 60.0)       # locked: the owner's choice


def outputs(xrandr_text):
    """{output: {"current": (w, h) or None, "modes": {(w, h): [rates]}}} for the connected outputs."""
    found, current = {}, None
    for line in xrandr_text.splitlines():
        head = re.match(r"^(\S+) connected(?: primary)?(?: (\d+)x(\d+)\+\d+\+\d+)?", line)
        if head:
            current = head.group(1)
            found[current] = {"current": (int(head.group(2)), int(head.group(3))) if head.group(2) else None, "modes": {}}
            continue
        if re.match(r"^\S", line):
            current = None
            continue
        mode = re.match(r"^\s+(\d+)x(\d+)i?\s+(.*)$", line)
        if current and mode:
            rates = [float(rate) for rate in re.findall(r"(\d+\.\d+)", mode.group(3))]
            found[current]["modes"].setdefault((int(mode.group(1)), int(mode.group(2))), []).extend(rates)
    return found


def choose(xrandr_text, wanted=None):
    """xrandr's arguments for the wanted mode on the first connected output, or None (already right, or not offered)."""
    width, height, rate = wanted or MODE
    for name, output in outputs(xrandr_text).items():
        rates = output["modes"].get((width, height))
        if not rates:
            return None
        best = min(rates, key=lambda offered: abs(offered - rate))
        return ["--output", name, "--mode", "%dx%d" % (width, height), "--rate", "%.2f" % best]
    return None


def main(run=subprocess.run):
    try:
        text = run(["xrandr", "--query"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode()
    except OSError as error:
        print("xstart: no xrandr (%s)" % error, file=sys.stderr)
        return 0
    wanted = MODE
    arguments = choose(text, wanted)
    if arguments:
        result = run(["xrandr"] + arguments)
        print("xstart: screen %s (%s)" % (" ".join(arguments), "ok" if result.returncode == 0 else "failed"),
              file=sys.stderr)
    else:
        print("xstart: %dx%d isn't offered; the screen stays as X set it" % wanted[:2], file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
