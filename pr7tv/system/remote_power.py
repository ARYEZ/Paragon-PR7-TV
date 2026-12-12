"""A USB remote's power button goes to PR7-TV, not to the system.

systemd-logind shuts the box down on any power key from an input device udev tags "power-switch" (all of them,
70-power-switch.rules). The owner's USB remotes (a MELE dongle's "System Control") have one, and it turned the
box off; the owner wants it to leave the channel for the home screen, as Kodi's did (2026-12-12). This rule takes
the tag off USB devices (remotes and keyboards), so logind leaves their power keys alone and PR7-TV gets them (X's
XF86PowerOff / XF86Sleep). The box's own power button (ACPI, not USB) still shuts it down.

The image carries the rule from the start (live/config/includes.chroot/etc/udev/rules.d); a box installed before
it gets it from PR7-TV when it starts (ensure()). logind reads the tags when it starts: from the next reboot.
"""

import logging
import os
import subprocess

log = logging.getLogger("pr7tv.system")

RULES_DIR = "/etc/udev/rules.d"
NAME = "71-pr7tv-usb-power.rules"
RULE = """\
# Paragon PR7-TV: a USB remote's (or keyboard's) power key goes to PR7-TV (the home screen), not to
# systemd-logind, which shut the box down. The box's own power button (ACPI, not USB) still does.
# After 70-power-switch.rules, which tags every key device "power-switch" for logind.
ACTION=="remove", GOTO="pr7tv_usb_power_end"
SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_BUS}=="usb", TAG-="power-switch"
LABEL="pr7tv_usb_power_end"
"""


def ensure(rules_dir=RULES_DIR, run=subprocess.run):
    """The rule in place (written when missing or different); udev told. True if it was written now (logind
    follows it from the next reboot)."""
    path = os.path.join(rules_dir, NAME)
    try:
        with open(path, encoding="utf-8") as handle:
            if handle.read() == RULE:
                return False
    except OSError:
        pass
    try:
        os.makedirs(rules_dir, exist_ok=True)
        with open(path + ".new", "w", encoding="utf-8") as handle:
            handle.write(RULE)
        os.replace(path + ".new", path)
    except OSError as error:
        log.warning("couldn't put the USB power key rule in place: %s", error)
        return False
    try:
        run(["udevadm", "control", "--reload-rules"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        pass
    log.info("a USB remote's power button now comes to PR7-TV (from the next reboot)")
    return True
