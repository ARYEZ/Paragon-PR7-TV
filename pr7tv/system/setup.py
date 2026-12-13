"""The standalone box's first setup: with no Paragon TV data yet (a box that had no LibreELEC Paragon TV on
it, or PR7-TV run from the stick), copy it from another box over SSH (carry.fetch) and settle it in.

    python -m pr7tv.system.setup        (the session runs it before PR7-TV; 0 = there's data now)
"""

import re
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


def identity(dialog, host, storage):
    """Does this box take the other one's place (its name and fixed address too)? Copying from a box that stays on,
    it mustn't: two boxes on one address (the owner's first standalone box took 10.0.0.37 from the box it copied
    from). (takes_place, this box's own address or None for automatic, the router's address if it had to be asked)."""
    takes_place, address = _place(dialog, host, storage)
    network = carry.read_network(storage, host)
    if not network or network.get("gateway") or (not takes_place and not address):
        return takes_place, address, None
    # a fixed address with no way out saved (the owner's 10.0.0.x boxes): the router's, for the updates
    mine = address or network["address"].split("/")[0]
    suggested = ".".join(mine.split(".")[:3] + ["1"])
    while True:
        gateway = dialog.ask("Your router",
                             "Your router's address, this box's way to the internet (for its updates); empty = "
                             "none:", suggested)
        if not gateway or re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", gateway.strip()):
            return takes_place, address, (gateway or "").strip() or None
        dialog.message("Your router", "%s isn't an address." % gateway)


def _place(dialog, host, storage):
    name = carry.read_hostname(storage) or host
    network = carry.read_network(storage, host)
    if not network:
        return False, None
    fixed = network["address"].split("/")[0]
    if dialog.yesno("Copied from %s" % host,
                    "%s has a fixed network address, %s.\n\nIs this box replacing %s? Then it takes its name and "
                    "address (switch %s off for good first).\n\nNo: this box keeps its own name and gets an "
                    "address of its own." % (name, fixed, name, name), yes="Replacing it", no="No"):
        return True, None
    while True:
        address = dialog.ask("This box's address",
                             "A free fixed address for this box, like %s's (%s); empty = automatic:" % (name, fixed),
                             "")
        if not address:
            return False, None
        if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", address.strip()) and address.strip() != fixed:
            return False, address.strip()
        dialog.message("This box's address", "%s isn't an address this box can have." % address)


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
        takes_place, address, gateway = identity(dialog, host, storage)
        done = settle(root="/", storage=storage, takes_place=takes_place, address=address, gateway=gateway, host=host)
        if not takes_place:
            from .paragonhome_setup import make_satellite
            line = make_satellite(host, storage)
            done = list(done) + ([line] if line else [])
        apply()
        report("PR7TV-SETUP-COPIED %s %s" % (host, " ".join(copied)))
        dialog.message("Copied from %s" % host, "\n".join(done))
    return 0


if __name__ == "__main__":
    sys.exit(main())
