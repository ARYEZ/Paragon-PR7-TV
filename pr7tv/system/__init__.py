"""The standalone box's own parts (the image built from live/): install from the USB stick, the first
setup, the daily update, the sound output. Not used when PR7-TV runs as a PR7-OS app or a try-out.

The box is laid out as a LibreELEC box running Paragon TV, so the master and satellites (LibreELEC or
PR7-TV) find each other's files where they always have: everything lives in /storage, root's home,

    /storage/.kodi/userdata/addon_data/script.paragontv     PR7-TV's data folder (Paragon TV's)
    /storage/.kodi/addons/script.paragontv/resources/logos  the channel logos (DATA/logos points here)
    /storage/.ssh                                           root's SSH keys (the master's push)

and PR7-TV runs as root, as Kodi does on LibreELEC.
"""

STORAGE = "/storage"
DATA_REL = ".kodi/userdata/addon_data/script.paragontv"
LOGOS_REL = ".kodi/addons/script.paragontv/resources/logos"
DATA = STORAGE + "/" + DATA_REL
LOGOS = STORAGE + "/" + LOGOS_REL
MOUNT_ROOT = "/mnt/pr7tv"
