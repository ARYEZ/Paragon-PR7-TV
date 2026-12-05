"""Smart distribution: how a TV genre channel picks and orders its episodes.

Ported from Paragon TV's ChannelList (applySmartDistribution, spaceEpisodes,
calculateDistributionStats and the Show Cap Editor's caps). The random draws
are the same ones in the same order, so with the same random state and the
same candidates PR7-TV builds the same channel Paragon TV would
(tests/test_parity.py checks that against Paragon TV's own code).

- Every show gets at least one episode.
- With 10 or more shows, no show gets more than 5% of the channel.
- A cap from the Show Cap Editor ("N per 100") replaces that for its show, on
  any channel.
- The rest are drawn at random, smaller shows weighted up.
- Then the order is spread out so a show comes back at most every 4th slot
  where that's possible.
"""

import logging
import random as _random
from collections import deque

from .entries import group_of, path_of

log = logging.getLogger("pr7tv.distribution")

MINIMUM_SPACING = 3


def cap_key(name):
    return name.strip().lower()


def parse_show_caps(text):
    """The Show Cap Editor's "Show Name:N,Other Show:M" as {cap_key(name): N (1-100)}."""
    caps = {}
    for part in (text or "").split(","):
        part = part.strip()
        if ":" in part:
            name, value = part.rsplit(":", 1)
            try:
                caps[cap_key(name)] = min(100, max(1, int(value.strip())))
            except ValueError:
                continue
    return caps


def scaled_cap(limit, per_hundred):
    return max(1, (limit * per_hundred) // 100)


def distribute(entries, limit, show_caps=None, history=None, watch_based=False, rng=_random):
    """Pick and order up to `limit` of a TV genre channel's entries (entry texts)."""
    if not entries:
        return []
    show_caps = show_caps or {}

    by_show = {}
    for entry in entries:
        if len(entry.split("\n")) < 2:
            continue
        show = group_of(entry)
        if show is None:
            continue
        by_show.setdefault(show, []).append(entry)

    totals = {show: len(eps) for show, eps in by_show.items()}
    if history is not None:
        for show in list(by_show):
            by_show[show] = history.available(show, by_show[show])

    hard_cap = max(1, int(limit * 0.05)) if len(by_show) >= 10 else limit

    for show in by_show:
        rng.shuffle(by_show[show])

    chosen = []
    taken = {}
    for show in by_show:
        if len(chosen) >= limit:
            break
        if by_show[show]:
            chosen.append(by_show[show][0])
            taken[show] = 1
        else:
            taken[show] = 0

    order = list(by_show)
    available = [len(by_show[s]) for s in order]
    counts = [taken.get(s, 0) for s in order]
    caps = []
    for show in order:
        per_hundred = show_caps.get(cap_key(show))
        caps.append(hard_cap if per_hundred is None else scaled_cap(limit, per_hundred))

    def weight(i):
        if counts[i] >= caps[i] or counts[i] >= available[i]:
            return 0
        return max(1, 100.0 / max(1, available[i]) - counts[i] * 10)

    weights = [weight(i) for i in range(len(order))]
    eligible = len([w for w in weights if w])

    for _ in range(limit - len(chosen)):
        if eligible == 0:
            break
        r = rng.uniform(0, sum(weights))
        upto = 0
        pick = last = -1
        for i, w in enumerate(weights):
            if not w:
                continue
            last = i
            if upto + w >= r:
                pick = i
                break
            upto += w
        if pick == -1:
            pick = last

        if counts[pick] < available[pick]:
            chosen.append(by_show[order[pick]][counts[pick]])
            counts[pick] += 1

        new = weight(pick)
        if weights[pick] and not new:
            eligible -= 1
        weights[pick] = new

    chosen = space(chosen)

    if history is not None:
        if not watch_based:
            history.mark_played(chosen, totals)
        history.save()
    return chosen


def space(entries, minimum_spacing=MINIMUM_SPACING):
    """Spread a list out so each show's episodes are as far apart as possible.

    Every show once, the biggest first, then round the shows in turn. Where
    that can't keep minimum_spacing (too few shows) it's counted and logged.
    """
    if len(entries) <= 1:
        return entries

    by_show = {}
    for entry in entries:
        show = group_of(entry)
        if show is not None:
            by_show.setdefault(show, []).append(entry)

    if len(by_show) <= 1:
        return entries

    rotation = deque(sorted(by_show, key=lambda s: len(by_show[s]), reverse=True))
    next_index = dict.fromkeys(by_show, 0)
    last_at = {}
    spaced = []
    violations = 0

    while rotation:
        show = rotation.popleft()
        if show in last_at and len(spaced) - last_at[show] - 1 < minimum_spacing:
            violations += 1
        spaced.append(by_show[show][next_index[show]])
        next_index[show] += 1
        last_at[show] = len(spaced) - 1
        if next_index[show] < len(by_show[show]):
            rotation.append(show)

    if violations:
        log.warning("spacing: %d violations (%.1f%%)", violations, 100.0 * violations / len(spaced))
    return spaced


def stats(entries, limit, show_caps=None, minimum_spacing=MINIMUM_SPACING):
    """How a built channel came out: shows, cap and spacing violations, average gap."""
    if not entries:
        return {"cap_violations": 0, "spacing_violations": 0, "average_spacing": 0,
                "num_shows": 0, "show_counts": {}}
    show_caps = show_caps or {}
    counts = {}
    positions = {}
    for index, entry in enumerate(entries):
        show = group_of(entry)
        if show is not None:
            counts[show] = counts.get(show, 0) + 1
            positions.setdefault(show, []).append(index)

    hard_cap = max(1, int(limit * 0.05))
    cap_violations = 0
    for show, count in counts.items():
        per_hundred = show_caps.get(cap_key(show))
        if per_hundred is not None:
            cap_violations += count > scaled_cap(limit, per_hundred)
        elif count > hard_cap and len(counts) >= 10:
            cap_violations += 1

    gaps = [b - a - 1 for pos in positions.values() for a, b in zip(pos, pos[1:])]
    return {
        "cap_violations": cap_violations,
        "spacing_violations": sum(1 for g in gaps if g < minimum_spacing),
        "average_spacing": sum(gaps) / len(gaps) if gaps else 0,
        "num_shows": len(counts),
        "show_counts": counts,
        "hard_cap": hard_cap,
        "minimum_spacing": minimum_spacing,
    }


__all__ = ["distribute", "space", "stats", "parse_show_caps", "scaled_cap", "cap_key", "path_of"]
