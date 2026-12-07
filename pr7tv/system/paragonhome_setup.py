"""Make this box a Paragon Home satellite of the master, for trying Paragon Home on PR7-TV beside the master
(the owner, 2026-12-07: on the spare box first, then the master):

    python -m pr7tv.system.paragonhome_setup MASTER_ADDRESS

Copies the master's Paragon Home folder (.kodi/userdata/addon_data/script.paragon.home: settings, devices,
scenes, sequences, the web remote's PIN) over SSH as root (its password asked once; the master is only read),
then in this box's copy turns on Paragon Home's own satellite mode (satellite_mode, master_ip: the schedules and
reracks run on the master only, and Paragon Home keeps its device lists in step with the master's itself) and
playback lighting off (playback_sync: watching this box doesn't dim the house's lights), and restarts PR7-TV,
which then runs Paragon Home (its web remote at this box's address, the master's PIN).
"""

import os
import shutil
import subprocess
import sys
import tempfile

from . import STORAGE
from ..paragonhome.kodi import HOME_ID, read_settings, write_settings

FOLDER = ".kodi/userdata/addon_data/" + HOME_ID
SATELLITE = {"satellite_mode": "true", "playback_sync": "false"}


def setup(master, storage=STORAGE, run=subprocess.run):
    """The master's folder copied here and made a satellite's. What was done, as lines."""
    target = os.path.join(storage, FOLDER)
    with tempfile.TemporaryDirectory() as work:
        result = run(["scp", "-r", "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=10",
                      "root@%s:/storage/%s" % (master, FOLDER), work])
        copied = os.path.join(work, HOME_ID)
        if result.returncode != 0 or not os.path.isfile(os.path.join(copied, "settings.xml")):
            raise OSError("couldn't copy Paragon Home from %s (is it there, and SSH on?)" % master)
        if os.path.isdir(target):
            shutil.rmtree(target)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copytree(copied, target)
    settings_path = os.path.join(target, "settings.xml")
    settings = read_settings(settings_path)
    settings.update(SATELLITE, master_ip=master)
    write_settings(settings_path, settings)
    return ["Copied Paragon Home from %s" % master, "Satellite of %s (its schedules stay on the master)" % master,
            "Playback lighting off on this box",
            "Web remote: %s" % ("on, port %s, the master's PIN" % (settings.get("remote_port") or "8778")
                                if settings.get("remote_enabled") == "true" else "off (as on the master)")]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python -m pr7tv.system.paragonhome_setup MASTER_ADDRESS", file=sys.stderr)
        return 2
    try:
        done = setup(argv[0])
    except OSError as error:
        print("Stopped: %s" % error, file=sys.stderr)
        return 1
    print("\n".join(done))
    subprocess.run(["systemctl", "restart", "pr7tv"])
    print("PR7-TV restarted with Paragon Home.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
