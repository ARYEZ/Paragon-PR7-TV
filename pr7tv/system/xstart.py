"""The standalone box's screen, set up by PR7-TV itself as it starts (app.main, when its data folder is the box's),
before its window opens. Part of PR7-TV's code, so it changes with the updates (no image needed).

The resolution is locked to 1920x1080 at 60 Hz (the owner's choice, 2026-12-07). X alone would take the TV's best
mode, 3840x2160 on a 4K TV: too much for the owner's ASUS CN60 boxes (Haswell).

A TV that's off, on another input or not answering when PR7-TV starts leaves X with no screen at all (the owner's
master, 2026-12-08: "No outputs definitely connected ... 1024x768", a black screen). Kodi took the TV as it came;
here Watch (every 3 s, the app's timer) looks again and puts the mode on a screen that has come since.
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
            size = (int(mode.group(1)), int(mode.group(2)))
            for rate, star in re.findall(r"(\d+\.\d+)(\*?)", mode.group(3)):
                found[current]["modes"].setdefault(size, []).append(float(rate))
                if star:
                    found[current]["rate"] = float(rate)      # the one in use
    return found


def choose(xrandr_text, wanted=None):
    """xrandr's arguments for the wanted mode on the first connected output, or None (no screen, or not offered).
    A screen that doesn't offer it but has no picture at all is turned on in its own best mode."""
    width, height, rate = wanted or MODE
    for name, output in outputs(xrandr_text).items():
        rates = output["modes"].get((width, height))
        if not rates:
            return None if output["current"] else ["--output", name, "--auto"]
        best = min(rates, key=lambda offered: abs(offered - rate))
        return ["--output", name, "--mode", "%dx%d" % (width, height), "--rate", "%.2f" % best]
    return None


def needed(xrandr_text, wanted=None):
    """choose(), unless the first connected screen already shows the wanted mode."""
    width, height, rate = wanted or MODE
    for output in outputs(xrandr_text).values():
        if output["current"] == (width, height) and abs(output.get("rate", rate) - rate) < 1:
            return None
        break
    return choose(xrandr_text, wanted)


class Watch:
    """A screen that comes after PR7-TV started (or comes back changed) gets the locked mode. tick() every few
    seconds: xrandr --current (X's own view, kept up to date by the TV's hot-plug signal; no probing, which some
    TVs show as a flicker), and while there's no picture, a real look (--query) every PROBE_EVERY ticks for a TV
    that doesn't signal."""

    PROBE_EVERY = 10

    def __init__(self, run=subprocess.run, wanted=None):
        self.run, self.wanted, self.ticks = run, wanted or MODE, 0

    def _xrandr(self, *arguments):
        return self.run(["xrandr"] + list(arguments), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def tick(self):
        """The xrandr arguments put into use, or None."""
        self.ticks += 1
        try:
            text = self._xrandr("--current").stdout.decode()
            if not any(output["current"] for output in outputs(text).values()) and self.ticks % self.PROBE_EVERY == 0:
                text = self._xrandr("--query").stdout.decode()
            arguments = needed(text, self.wanted)
            if arguments:
                result = self._xrandr(*arguments)
                print("xstart: a screen came: %s (%s)" % (" ".join(arguments), "ok" if result.returncode == 0 else
                                                          "failed"), file=sys.stderr)
                return arguments
        except OSError:
            pass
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
