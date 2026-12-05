# Changelog

## 0.0.2

- **The library from the NFO files** (`pr7tv/engine/nfo.py`): episodes and movies with their NFO beside them, titles,
  plots, genres (several, or "A / B"), season / episode, length from the stream details (else the runtime), and
  episode labels as Kodi's genre listings gave them ("5x01. 1600 Candles"). An episode takes its show's genres
  from tvshow.nfo when there is one. Files are recorded under the addresses Paragon TV used
  (nfs://10.0.0.39/...), so a box's channels and history carry over.
- **Songs are written as Paragon TV really wrote them**: "249,Tourniquet////". Its artist / album form never ran,
  because Kodi lists a song's artist as an array; a real channel 95 shows it. The parity tests now build music
  channels too.

## 0.0.1

- The channel engine, ported from Paragon TV (no screen yet): channel_N.m3u read and written as Paragon TV does;
  TV, movie and music genre channels built as Paragon TV builds them (MediaLimit, smart distribution with the
  5% cap, the Show Cap Editor's caps and spacing, episode history, distribution statistics); Resume / Real Time
  / Random start and the walk to the saved time; a box's Paragon TV settings read as they are.
- `tests/test_parity.py`: Paragon TV's own builder and PR7-TV's build the same channels, history and
  statistics from the same library, settings and random state.
