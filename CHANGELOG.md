# Changelog

## 0.0.1

- The channel engine, ported from Paragon TV (no screen yet): channel_N.m3u read and written as Paragon TV does;
  TV, movie and music genre channels built as Paragon TV builds them (MediaLimit, smart distribution with the
  5% cap, the Show Cap Editor's caps and spacing, episode history, distribution statistics); Resume / Real Time
  / Random start and the walk to the saved time; a box's Paragon TV settings read as they are.
- `tests/test_parity.py`: Paragon TV's own builder and PR7-TV's build the same channels, history and
  statistics from the same library, settings and random state.
