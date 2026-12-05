"""A channel gets the same rules, in the same order, with the same options, as in Paragon TV.

Paragon TV's own loading (Channel.loadRules, then GlobalRulesHandler) runs on
generated settings next to PR7-TV's rules_for, and the two lists must match:
ids, order and options.
"""

import importlib
import os
import random

import pytest

from pr7tv.engine.config import PtvConfig
from pr7tv.engine.rules import UnportedRule, rules_for
from reference_ptv import ReferencePTV, write_settings

IDS = ["5", "6", "26", "5", "6", "26", "0", "3", "y", "", "2", "12"]
VALUES = ["1", "01", "2", "0", "", "x", "150", "Christmas,Santa", " a , b "]


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    return ReferencePTV(str(tmp_path_factory.mktemp("ptv-profile")))


def _settings(rng, number):
    settings2 = {"Channel_%d_type" % number: str(rng.choice([0, 3, 4, 12]))}
    if rng.random() < 0.8:
        count = rng.randint(0, 3)
        settings2["Channel_%d_rulecount" % number] = str(count) if rng.random() < 0.9 else "z"
        for i in range(1, count + 1):
            settings2["Channel_%d_rule_%d_id" % (number, i)] = rng.choice(IDS)
            for j in range(1, 4):
                if rng.random() < 0.8:
                    settings2["Channel_%d_rule_%d_opt_%d" % (number, i, j)] = rng.choice(VALUES)
    settings = {}
    if rng.random() < 0.8:
        settings["GlobalRules_Enabled"] = rng.choice(["true", "true", "false"])
        for name in ("GlobalRules_TVGenre", "GlobalRules_MovieGenre", "GlobalRules_MusicGenre",
                     "GlobalRules_CustomPlaylist"):
            if rng.random() < 0.5:
                settings[name] = rng.choice(["true", "false"])
        for rule_id in (5, 6, 26):
            if rng.random() < 0.6:
                settings["GlobalRule_%d_Enabled" % rule_id] = "true"
            for j in range(1, 4):
                if rng.random() < 0.5:
                    settings["GlobalRule_%d_opt_%d" % (rule_id, j)] = rng.choice(VALUES)
        settings["GlobalRules_ExcludeChannels"] = rng.choice(["", "01, 70", "%d" % number, "4,%d" % number, "a, b"])
    return settings2, settings


def _theirs(reference, number, settings2, settings):
    write_settings(os.path.join(reference.profile, "settings2.xml"), settings2)
    reference.xbmcaddon.SETTINGS.clear()
    reference.xbmcaddon.SETTINGS.update(settings)
    reference.Globals.ADDON_SETTINGS.loadSettings()
    channel = reference.Channel()
    channel.loadRules(number)
    handler = importlib.import_module("GlobalRulesHandler").GlobalRulesHandler()
    kind = int(settings2["Channel_%d_type" % number])
    if handler.isChannelTypeEnabled(kind):
        handler.applyGlobalRules(channel, kind)
    # BaseRule (id 0) is a rule that does nothing; PR7-TV leaves it out.
    return [(r.getId(), list(r.optionValues)) for r in channel.ruleList if r.getId() != 0]


@pytest.mark.parametrize("seed", range(400))
def test_same_rules_as_paragon_tv(reference, seed):
    rng = random.Random(seed)
    number = rng.choice([2, 4, 70])
    settings2, settings = _settings(rng, number)
    theirs = _theirs(reference, number, settings2, settings)
    try:
        ours = [(r.rule_id, list(r.options)) for r in rules_for(PtvConfig(settings2, settings), number,
                                                               int(settings2["Channel_%d_type" % number]))]
    except UnportedRule as error:
        assert error.rule_id in [rule_id for rule_id, _ in theirs]
        return
    assert ours == theirs
