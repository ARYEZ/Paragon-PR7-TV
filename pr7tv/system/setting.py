"""Change Paragon TV settings on this box from the command line:

    python -m pr7tv.system.setting NAME=VALUE [NAME=VALUE ...]

Each NAME is a Paragon TV setting (settings.xml in the data folder: one Paragon TV has, or one already in the
file; anything else is refused, so a typo changes nothing). PR7-TV writes that file back from what it has in
memory, so it's stopped while the file changes and started again afterwards (when it was running). Prints each
change as "NAME: old -> new". Run as root. For the owner's satellites (2026-12-11): every wake but the first on
channel 99, e.g.

    python -m pr7tv.system.setting {Sigma,Omicron,Theta,Lambda,Zeta}Phase{5,7,9}EnableChannel=true \\
        {Sigma,Omicron,Theta,Lambda,Zeta}Phase{5,7,9}StartChannel=99
"""

import os
import subprocess
import sys

from ..engine.config import read_settings_file, write_settings_file
from ..engine.defaults import DEFAULTS
from . import DATA

SERVICE = "pr7tv"


def parse(arguments):
    """[(name, value)] from NAME=VALUE arguments; ValueError naming the first one that isn't."""
    pairs = []
    for argument in arguments:
        name, equals, value = argument.partition("=")
        if not equals or not name.strip():
            raise ValueError("%r isn't NAME=VALUE" % argument)
        pairs.append((name.strip(), value.strip()))
    return pairs


def change(path, pairs):
    """Set each (name, value) in the settings file at `path`. [(name, old, new)] of what changed; ValueError
    (and nothing written) when a name isn't a Paragon TV setting."""
    values = read_settings_file(path)
    unknown = [name for name, _ in pairs if name not in values and name not in DEFAULTS]
    if unknown:
        raise ValueError("not a Paragon TV setting: %s" % ", ".join(unknown))
    changed = []
    for name, value in pairs:
        old = values.get(name, DEFAULTS.get(name, ""))
        if old != value:
            changed.append((name, old, value))
        values[name] = value
    if changed:
        write_settings_file(path, values, sort=True)
    return changed


def _running(run):
    return run(["systemctl", "is-active", "--quiet", SERVICE]).returncode == 0


def main(argv=None, data=DATA, run=subprocess.run):
    arguments = sys.argv[1:] if argv is None else argv
    if not arguments:
        print(__doc__.strip())
        return 2
    try:
        pairs = parse(arguments)
    except ValueError as error:
        print("Nothing changed: %s" % error)
        return 2
    path = os.path.join(data, "settings.xml")
    was_running = _running(run)
    if was_running:
        run(["systemctl", "stop", SERVICE])
    try:
        changed = change(path, pairs)
    except ValueError as error:
        print("Nothing changed: %s" % error)
        changed = None
    finally:
        if was_running:
            run(["systemctl", "start", SERVICE])
    if changed is None:
        return 1
    for name, old, new in changed:
        print("%s: %s -> %s" % (name, old or "(empty)", new or "(empty)"))
    print("%d setting(s) changed%s." % (len(changed), "; PR7-TV started again" if was_running and changed else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
