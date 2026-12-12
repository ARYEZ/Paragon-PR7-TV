"""The power keys while PR7-TV runs: a remote's goes back to the home screen; the box's own shuts it down.

systemd-logind shuts the box down on a power key from any device it watches. The owner's USB remote has one (its
"System Control" device sends KEY_POWER), and it turned the box off; the owner wants it to leave the channel for the
home screen, as Kodi's did (2026-12-12). Taking logind's "power-switch" tag off USB devices (remote_power, 0.0.89)
didn't stop it on the master (the device came up tagged before the rule could apply), so instead:

- hold(): PR7-TV holds logind's handle-power-key inhibitor (mode block) for as long as it runs: logind leaves every
  power key alone, and the remote's reaches PR7-TV through X (XF86PowerOff: App's POWER_KEYS, the home screen);
- watch(): the box's own power button (the ACPI "Power Button", not USB) is read here straight from the kernel, and
  pressing it shuts the box down, as before.
"""

import glob
import logging
import os
import select
import subprocess
import threading

from .keys import EV_KEY, EVENT

log = logging.getLogger("pr7tv.system")

KEY_POWER = 116


def hold(pid=None, popen=subprocess.Popen):
    """logind's handle-power-key inhibitor, held until process `pid` (PR7-TV) ends. The process holding it, or None."""
    pid = os.getpid() if pid is None else pid
    try:
        return popen(["systemd-inhibit", "--what=handle-power-key", "--who=Paragon PR7-TV", "--mode=block",
                      "--why=a remote's power button goes back to the home screen",
                      "tail", "--pid=%d" % pid, "-f", "/dev/null"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as error:
        log.warning("couldn't take the power key from logind: %s", error)
        return None


def box_buttons(sysfs="/sys/class/input", dev="/dev/input"):
    """The box's own power buttons: input devices named "Power Button" that aren't on USB (ACPI: their phys is
    LNXPWRBN/... or PNP0C0C/...), and a Raspberry Pi 5's button ("pwr_button"). [/dev/input/eventN]"""
    found = []
    for folder in sorted(glob.glob(os.path.join(sysfs, "event*"))):
        def read(name):
            try:
                with open(os.path.join(folder, "device", name), encoding="utf-8", errors="replace") as handle:
                    return handle.read().strip()
            except OSError:
                return ""
        if read("name") in ("Power Button", "pwr_button") and not read("phys").lower().startswith("usb"):
            found.append(os.path.join(dev, os.path.basename(folder)))
    return found


def watch(paths, on_press, opener=os.open):
    """A thread reading `paths` (box_buttons): on_press() when one's power key goes down. The thread, or None."""
    fds = []
    for path in paths:
        try:
            fds.append(opener(path, os.O_RDONLY))
        except OSError as error:
            log.warning("can't read the box's power button %s: %s", path, error)
    if not fds:
        return None

    def run():
        while True:
            ready, _, _ = select.select(fds, [], [])
            for fd in ready:
                data = os.read(fd, EVENT.size * 16)
                if not data:
                    fds.remove(fd)
                    if not fds:
                        return
                    continue
                for offset in range(0, len(data) - EVENT.size + 1, EVENT.size):
                    _sec, _usec, kind, code, value = EVENT.unpack_from(data, offset)
                    if kind == EV_KEY and code == KEY_POWER and value == 1:
                        log.info("the box's power button: shutting down")
                        on_press()
    thread = threading.Thread(target=run, name="box power button", daemon=True)
    thread.start()
    return thread


def take_over():
    """On the box: hold the power key from logind and watch the box's own button (it shuts the box down)."""
    holder = hold()
    buttons = box_buttons()
    watcher = watch(buttons, lambda: subprocess.Popen(["systemctl", "poweroff"]))
    log.info("power keys: logind leaves them to PR7-TV; the box's own button (%s) shuts it down",
             ", ".join(buttons) or "none found")
    return holder, watcher
