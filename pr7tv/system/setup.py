"""The standalone box's first setup: with no Paragon TV data yet (a box that had no LibreELEC Paragon TV on
it, or PR7-TV run from the stick), copy it from another box over SSH (carry.fetch) and settle it in.

    python -m pr7tv.system.setup        (the session runs it before PR7-TV; 0 = there's data now)
"""

import subprocess
import sys

from . import STORAGE
from . import carry
from .dialog import Dialog, report


def apply_now(run=subprocess.run):
    """What settle() wrote, taken into use without a restart."""
    for command in (["hostname", "-F", "/etc/hostname"], ["systemctl", "restart", "systemd-networkd"],
                    ["systemctl", "daemon-reload"], ["systemctl", "restart", "remote-fs.target"]):
        run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main(dialog=None, fetch=carry.fetch, settle=carry.settle, apply=apply_now, storage=STORAGE,
         poweroff=lambda: subprocess.run(["systemctl", "poweroff"])):
    dialog = dialog or Dialog()
    host = ""
    while not carry.has_paragon(storage):
        choice = dialog.menu("Paragon PR7-TV", "There are no channels on this box yet.", [
            ("copy", "Copy Paragon TV from another box"),
            ("off", "Shut down")])
        if choice != "copy":
            poweroff()
            return 1
        host = dialog.ask("Copy from another box", "The other box's name or address (e.g. 10.0.0.11):", host)
        if not host:
            continue
        password = dialog.ask("Copy from another box", "Its root password (LibreELEC's is \"libreelec\" "
                              "unless it was changed):", password=True)
        if password is None:
            continue
        try:
            copied = dialog.progress("Copying from %s" % host,
                                     lambda progress: (progress(10, "Copying channels, logos and settings"),
                                                       fetch(host, password, storage))[1])
        except OSError as error:
            dialog.message("Couldn't copy", str(error))
            continue
        done = settle(root="/", storage=storage)
        apply()
        report("PR7TV-SETUP-COPIED %s %s" % (host, " ".join(copied)))
        dialog.message("Copied from %s" % host, "\n".join(done))
    return 0


if __name__ == "__main__":
    sys.exit(main())
