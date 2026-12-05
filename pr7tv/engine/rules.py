"""Channel rules, and the global rules that add them to many channels at once.

Ported from Paragon TV's Rules.py, Channel.loadRules and GlobalRulesHandler.
A channel's rules are its own (settings2.xml: Channel_N_rulecount,
Channel_N_rule_I_id, Channel_N_rule_I_opt_J) followed by the global ones
(GlobalRules_Enabled, the channel type's GlobalRules_TVGenre / ...,
GlobalRule_ID_Enabled, GlobalRule_ID_opt_J; channels in
GlobalRules_ExcludeChannels get none), in Paragon TV's order.

Each rule acts at one or more points of a build:
- ITEM: each library item, before it becomes an entry (drop it or keep it);
- LIST: the channel's finished list of entries;
- FINAL: the built channel.

Ported so far, the rules the owner's boxes use: 5 Don't Play This Channel,
6 Interleave Another Channel (the bumpers between episodes) and 26 Plot
Keyword Filter. A channel with any other rule raises NotBuiltYet rather than
being built differently.
"""

import logging
import re

log = logging.getLogger("pr7tv.rules")

ITEM, LIST, FINAL = "item", "list", "final"

# Paragon TV's ids, and the channel types each may be used on globally.
DONT_ADD_CHANNEL = 5
INTERLEAVE = 6
PLOT_FILTER = 26
GLOBAL_TYPES = {1: (0, 3, 4, 12), 2: (3, 4, 12), 4: (3, 4), 5: (0, 3, 4, 12), 6: (0, 3, 4, 12),
                11: (3, 4), 12: (3,), 17: (0, 3, 4, 12), 26: (0, 3, 4, 12)}
NAMES = {1: "Set Channel Name", 2: "Don't Include a Show/Artist", 4: "Only Play Watched Items",
         5: "Don't Play This Channel", 6: "Interleave Another Channel", 11: "Only Play Unwatched Items",
         12: "Play TV Shows In Order", 17: "Limit Media Duration", 26: "Plot Keyword Filter"}
GLOBAL_TYPE_SETTING = {0: "GlobalRules_CustomPlaylist", 3: "GlobalRules_TVGenre",
                       4: "GlobalRules_MovieGenre", 12: "GlobalRules_MusicGenre"}


class UnportedRule(Exception):
    def __init__(self, rule_id, channel):
        super().__init__("channel %d uses rule %d (%s), not ported yet"
                         % (channel, rule_id, NAMES.get(rule_id, "unknown")))
        self.rule_id = rule_id


class Rule:
    rule_id = 0
    stages = ()
    defaults = ()

    def __init__(self):
        self.options = list(self.defaults)


class DontAddChannel(Rule):
    """The channel is built (others can draw from it) but never shown."""

    rule_id = DONT_ADD_CHANNEL
    stages = (FINAL,)


class PlotFilter(Rule):
    """Leave out items whose plot has one of the words (whole words, any case)."""

    rule_id = PLOT_FILTER
    stages = (ITEM,)
    defaults = ("Christmas,Santa,Thanksgiving,Pilgrims,Halloween",)

    def patterns(self):
        words = [w.strip() for w in self.options[0].lower().split(",")]
        return [re.compile(r"\b" + re.escape(w) + r"\b") for w in words if w]

    def keeps(self, item, patterns):
        plot = item.plot.lower()
        return not any(p.search(plot) for p in patterns)


class Interleave(Rule):
    """After every min-max entries, put the next entry of another channel.

    Options: channel number, min count, max count. Starts at a random place
    in the other channel and walks through it in order, round and round.
    Paragon TV preferred a shuffled pool of the Bumpers Directory and used the
    other channel only when that pool was empty; on the owner's boxes it was
    (channel 5's bumpers come from TELEVISION as well as BUMPERS, in channel
    1's order), so this is what runs, and the owner chose to keep it that
    way: the pool is not ported.
    """

    rule_id = INTERLEAVE
    stages = (LIST,)
    defaults = ("0", "1", "1")

    def validate(self):
        for index, low, high, default in ((0, 1, 1000, 0), (1, 1, 100, 1), (2, 1, 100, 1)):
            value = self.options[index]
            if not value:
                continue
            try:
                number = int(value)
            except ValueError:
                self.options[index] = str(default)
                continue
            if low <= number <= high:
                self.options[index] = str(number)

    def numbers(self):
        """(channel, min, max); zeros where an option isn't a number, as Paragon TV read them."""
        self.validate()
        values = [0, 0, 0]
        try:
            for index in range(3):
                values[index] = int(self.options[index])
        except ValueError:
            pass
        return values

    def apply(self, entries, source, channel_count, rng):
        """source(number) -> the other channel's PlaylistItems, or None."""
        chan, low, high = self.numbers()
        if low < 1 or high < 1:
            return entries
        if low > high:
            low, high = high, low
        if chan > channel_count or chan < 1:
            return entries

        items = source(chan)
        if not items:
            log.info("interleave: channel %d is empty", chan)
            return entries

        position = rng.randint(1, len(items))
        at = rng.randint(low, high)
        start = 0
        out = []
        while at < len(entries):
            out.extend(entries[start:at])
            start = at
            item = items[(position - 1) % len(items)]
            out.append("%d,%s//%s//%s\n%s" % (item.duration, item.title, item.shown_episode_title,
                                              item.description, item.filename))
            position += 1
            at += rng.randint(low, high)
        out.extend(entries[start:])
        return out


PORTED = {cls.rule_id: cls for cls in (DontAddChannel, PlotFilter, Interleave)}


def _make(rule_id, channel):
    if rule_id not in PORTED:
        raise UnportedRule(rule_id, channel)
    return PORTED[rule_id]()


def channel_rules(config, number):
    """The channel's own rules; none at all if any rule id can't be read (as Paragon TV)."""
    get = config.get
    try:
        count = int(get("Channel_%d_rulecount" % number))
        ids = [int(get("Channel_%d_rule_%d_id" % (number, i))) for i in range(1, count + 1)]
    except ValueError:
        return []

    rules = []
    for i, rule_id in enumerate(ids, 1):
        if rule_id == 0 or rule_id not in GLOBAL_TYPES:
            continue  # 0 does nothing; other ids aren't rules Paragon TV knows
        rule = _make(rule_id, number)
        for j in range(len(rule.options)):
            rule.options[j] = get("Channel_%d_rule_%d_opt_%d" % (number, i, j + 1))
        rules.append(rule)
    return rules


def excluded(config, number):
    text = config.get("GlobalRules_ExcludeChannels")
    if not text:
        return False
    try:
        return number in [int(part.strip()) for part in text.split(",") if part.strip()]
    except ValueError:
        return False


def global_rules(config, number, kind_type):
    if config.get("GlobalRules_Enabled") != "true":
        return []
    setting = GLOBAL_TYPE_SETTING.get(kind_type)
    if setting is None or config.get(setting) != "true" or excluded(config, number):
        return []
    rules = []
    for rule_id, types in GLOBAL_TYPES.items():
        if kind_type in types and config.get("GlobalRule_%d_Enabled" % rule_id) == "true":
            rule = _make(rule_id, number)
            for j in range(len(rule.options)):
                value = config.get("GlobalRule_%d_opt_%d" % (rule_id, j + 1))
                if value:
                    rule.options[j] = value
            rules.append(rule)
    return rules


def rules_for(config, number, kind_type):
    return channel_rules(config, number) + global_rules(config, number, kind_type)
