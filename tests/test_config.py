"""PR7-TV's defaults are Paragon TV's, and settings are looked up where Paragon TV looked."""

import os
import re

from pr7tv.engine.config import PtvConfig
from pr7tv.engine.defaults import DEFAULTS

HERE = os.path.dirname(os.path.abspath(__file__))


def test_defaults_are_paragon_tvs():
    with open(os.path.join(HERE, "reference", "paragontv", "resources", "settings.xml"), encoding="utf-8") as f:
        raw = f.read()
    found = {}
    for match in re.finditer(r"<setting\b([^>]*)>", raw):
        name = re.search(r'\bid="([^"]*)"', match.group(1))
        default = re.search(r'\bdefault="([^"]*)"', match.group(1))
        if name and default:
            found.setdefault(name.group(1), default.group(1))
    assert DEFAULTS == found


def test_lookup_order():
    config = PtvConfig({"EpisodeHistory_Enabled": "false", "MediaLimit": "7"},
                       {"MediaLimit": "3", "GlobalRules_Enabled": "true"})
    assert config.get("EpisodeHistory_Enabled") == "false"   # settings2.xml first
    assert config.get("MediaLimit") == "3"                    # read from settings.xml alone
    assert config.media_limit() == 100
    assert config.get("GlobalRules_Enabled") == "true"
    assert config.get("GlobalRules_TVGenre") == "true"        # Paragon TV's default
    assert config.get("NoSuchSetting") == ""
