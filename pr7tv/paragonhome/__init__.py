"""Paragon Home (ARYEZ/script.paragon.home) on the master box: the owner's smart-home add-on and its web remote,
run from its own code (addon/, pinned in PIN; tools/vendor_paragon_home.sh brings a new version in) in a process of
its own (runner.py), with stand-ins for Kodi's modules (kodi.py) that ask the PR7-TV app what only the television
knows and have it do what only it can (bridge.py; the app's side is App.paragon_home_request).
"""

import os

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.join(HERE, "addon")
HOME_ID = "script.paragon.home"


def pinned():
    try:
        with open(os.path.join(HERE, "PIN"), encoding="utf-8") as handle:
            return handle.read().strip()
    except OSError:
        return ""
