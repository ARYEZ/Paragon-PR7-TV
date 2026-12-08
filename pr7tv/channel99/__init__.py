"""Channel 99: Paragon TV's info channel, the pages it draws over channel 99's music.

Paragon TV (Overlay.py, TVOverlay.xml) runs seven full-screen pages in turn while channel 99 plays, each with
the weather across its lower third:

    calendar (25 s) -> recently added (25 s) -> spotlight (300 s) -> server stats (25 s)
    -> library totals (25 s) -> box stats (25 s) -> knowledge (120 s) -> calendar ...

It hands the pages their values as Kodi home-window properties ("PTV.Calendar.Today.Title"), and the window
draws whatever they hold. PR7-TV keeps the same: `hub.Hub` holds the properties under Paragon TV's names, the
pages' modules fill them, and Channel99.qml draws them where TVOverlay.xml does.

What PR7-TV does differently (the owner's choices, 2026-12-08):

- the weather is Open-Meteo's for the WeatherZip setting (Paragon TV read Kodi's weather add-on), in Kodi's
  condition codes so Paragon TV's pictures (resources/weather) show (weather.py);
- the "MySQL" page shows PR7-TV's library totals in its layout (library.py), there being no MySQL;
- the box stats are PR7-TV's own (boxstats.py), not a script on the box;
- three of Paragon TV's slips are fixed: leaving 99 on the last three pages left the weather "up", which ate
  the next Back or Select; Radarr movies whose physical release had passed showed in "This Week"; tuning 99
  again restarted the pages with the one showing left up underneath;
- the Kiwix article address falls back to the usual ones (/A/<title>, /<title>) when Paragon TV's
  (/<first letter>/<title>) isn't found.
"""
