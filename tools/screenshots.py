#!/usr/bin/env python3
"""Draw PR7-TV's screens to PNG files, to compare with Paragon TV on the television.

    QT_QPA_PLATFORM=offscreen python tools/screenshots.py OUT [--logos FOLDER] [--picture IMAGE]

Each state is drawn by the real ScreenState and QML over a still standing in
for the video: the info bar, coming up next, paused, the music screen, the
plain picture with the channel bug, the guide, a "Tune in at" notification, the sidebar, the speed dial and
Kodi's select dialog (assigning a channel), a show's seasons and episodes, Video Info,
a favorite show's pop-up, Kodi's yes / no dialog, On Demand's file browser and Playback. --logos: a folder of channel logos named
as Paragon TV names them ("Animation Elite TV.png").
"""

import argparse
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickView  # noqa: E402

from pr7tv.engine.channel import Channel  # noqa: E402
from pr7tv.engine.config import PtvConfig  # noqa: E402
from pr7tv.engine.playlist import Playlist, PlaylistItem  # noqa: E402
from pr7tv.engine.tv import Television  # noqa: E402
from pr7tv.ui.app import MEDIA, StandInPlayer  # noqa: E402
from pr7tv.ui.guide import Guide, tune_in_note  # noqa: E402
from pr7tv.engine.library import EPISODES as LIBRARY_EPISODES, LibraryItem  # noqa: E402
from pr7tv.ui.episodes import EpisodeBrowser  # noqa: E402
from pr7tv.ui.select import Select  # noqa: E402
from pr7tv.ui.videoinfo import VideoInfo  # noqa: E402
from pr7tv.ui.confirm import Confirm  # noqa: E402
from pr7tv.ui.filebrowser import FileBrowser  # noqa: E402
from pr7tv.ui.playback import Playback, Store  # noqa: E402
from pr7tv.ui.sidebar import Sidebar  # noqa: E402
from pr7tv.ui.speeddial import SpeedDial  # noqa: E402
from pr7tv.ui.fonts import load_font, metrics  # noqa: E402
from pr7tv.ui.state import ScreenState  # noqa: E402

UI = os.path.join(os.path.dirname(HERE), "pr7tv", "ui")

EPISODES = [
    PlaylistItem(1309, "nfs://x/TELEVISION/American Dad!/Season 5/a.mkv",
                 "The Smiths' plans to celebrate Roger's 1,600th birthday are sidetracked when Steve announces "
                 "that he's finally going through puberty.", "American Dad!", "5x01. 1600 Candles (S05E01)"),
    PlaylistItem(371, "nfs://x/BUMPERS/Cartoon Conspiracy/b.mkv", "Welcome to Cartoon Conspiracy!",
                 "Cartoon Conspiracy", "The Calvin And Hobbes Theory (S07E09)"),
    PlaylistItem(1292, "nfs://x/TELEVISION/Bob's Burgers/Season 15/c.mkv",
                 "Louise trains Tina to be the last student standing during an all-out cheese throwing battle.",
                 "Bob's Burgers", "15x05. Don't Stop Be-Cheesin (S15E05)"),
]
SONGS = [PlaylistItem(218, "nfs://x/AUDIO/All That Remains/THE FALL OF IDEALS/This Calling.mp3", "", "This Calling", ""),
         PlaylistItem(249, "nfs://x/AUDIO/Breaking Benjamin/Ember/Tourniquet.mp3", "", "Tourniquet", "")]


def channel(number, name, items):
    c = Channel(number, Playlist(items))
    c.isValid, c.name = True, name
    return c


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--logos", default="")
    parser.add_argument("--picture", default=os.path.join(MEDIA, "fanart.jpg"))
    parser.add_argument("--data", default="", help="a data folder: its fonts/BebasNeue.ttf (the boxes') is used")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    app = QGuiApplication(sys.argv[:1])
    font_file, family = load_font(args.data)
    font = [family]
    view = QQuickView()
    view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    view.rootContext().setContextProperty("kodiFont", metrics(font_file))
    view.setSource(QUrl.fromLocalFile(os.path.join(UI, "qml", "Main.qml")))
    view.resize(1920, 1080)
    view.show()
    root = view.rootObject()
    root.setProperty("media", QUrl.fromLocalFile(MEDIA).toString())
    if font:
        root.setProperty("fontFamily", font[0])

    clock = [1_800_000_000.0]
    player = StandInPlayer(lambda: clock[0])
    names = ["Adult Swim", "Comedy Classics", "Cartoon Conspiracy", "Bumpers", "Animation Elite TV"]
    channels = [channel(n, names[n - 1], EPISODES[n % 3:] + EPISODES[:n % 3]) for n in range(1, 6)]
    channels += [channel(n, "Music Genre - Metal", SONGS) for n in range(6, 96)]
    # ShowEpgLogo off: with it on, the guide shows a channel's logo in place of its name, and
    # there are no logos here unless --logos is given.
    config = PtvConfig({}, {"CurrentChannel": "5", "InfoOnChange": "true", "ShowChannelBug": "true",
                            "EnableComingUp": "true", "ShowEpgLogo": "true" if args.logos else "false"})
    tv = Television(channels, player, config, clock=lambda: clock[0])
    tv.start(clock[0], False)
    state = ScreenState(tv, config, args.logos, os.path.join(MEDIA, "icon.png"),
                        artist_of=lambda path: path.split("/")[-3])

    guide = Guide(tv, config, args.logos, clock=lambda: clock[0], local_path=lambda path: None,
                  default_logo=os.path.join(MEDIA, "Default.png"))
    note = [None]
    select = [None]
    browser = [None]
    favorite = [None]
    confirm = [None]
    browse = [None]
    pb = Playback(Store(tempfile.mkdtemp()))
    info = VideoInfo(os.path.join(MEDIA, "ptv_flags"))
    media = {"width": 1920, "height": 1080, "video_codec": "h264", "audio_codec": "eac3", "audio_channels": 6}
    sidebar = Sidebar()
    # speed dial: channel slots 1 and 3 set (their pictures: the logos, when --logos has them)
    config.set_addon("SpeedDialChannel1", "5")
    config.set_addon("SpeedDialChannel3", "3")
    dial = SpeedDial(tv, config, tempfile.mkdtemp(), args.logos)

    def shot(name, picture=True):
        root.setProperty("picture", QUrl.fromLocalFile(args.picture).toString() if picture else "")
        root.setProperty("view", state.view(clock[0]))
        root.setProperty("guide", guide.view() if guide.open else {"open": False})
        root.setProperty("note", note[0])
        root.setProperty("sidebar", sidebar.view(clock[0], 1309 - (player.position() or 0)))
        root.setProperty("speedDial", dial.view() if dial.open else {"open": False})
        root.setProperty("select", select[0].view() if select[0] else {"open": False})
        root.setProperty("selectRows", select[0].view()["labels"] if select[0] else [])
        root.setProperty("episodes", browser[0].view() if browser[0] else {"open": False})
        root.setProperty("videoInfo", info.view(media) if info.open else {"open": False})
        root.setProperty("favorite", favorite[0])
        root.setProperty("confirm", confirm[0].view() if confirm[0] else {"open": False})
        root.setProperty("browser", browse[0].view() if browse[0] else {"open": False})
        root.setProperty("browserRows", browse[0].view()["labels"] if browse[0] else [])
        pbv = {"open": pb.open, "focus": pb.focus, "page": pb.page.view() if pb.page else {"open": False},
               "popup": pb.popup.view() if pb.popup else {"open": False}}
        root.setProperty("playback", pbv)
        for _ in range(5):
            app.processEvents()
            time.sleep(0.05)
        image = view.grabWindow()
        path = os.path.join(args.out, name + ".png")
        image.save(path)
        print(path)

    state.channel_changed(clock[0], typed=True)
    shot("1-info-bar")
    clock[0] += 12
    shot("2-picture-with-channel-bug")
    clock[0] += 1309 - 12 - 60 - 2           # a minute before the episode ends
    state.next_check = 0
    shot("3-coming-up-next")
    clock[0] += 10
    player.pause()
    shot("4-paused")
    player.resume()
    tv.last_action = 0
    tv.tune(95)
    clock[0] += 40
    state.channel_changed(clock[0])
    state.hide_info()
    shot("5-music-channel", picture=False)
    tv.last_action = 0
    tv.tune(5)
    clock[0] += 5
    guide.show()
    guide.right()
    shot("6-guide")
    clock[0] += 5
    guide.right()
    guide.right()
    _, result = guide.press_select()
    note[0] = tune_in_note(result) if result and result[0] == "later" else None
    state.hide_info()
    shot("7-tune-in-later")
    note[0] = None
    guide.close()
    sidebar.show()
    sidebar.down()
    shot("8-sidebar")
    sidebar.close()
    root.setProperty("sidebar", sidebar.view(clock[0]))
    for _ in range(20):               # let it slide out
        app.processEvents()
        time.sleep(0.05)
    dial.show()
    dial.move("right")
    shot("9-speed-dial")
    select[0] = Select("Select Channel", ["%d - %s" % (n, c.name) for n, c in enumerate(channels[:12], 1)])
    select[0].down()
    root.setProperty("select", select[0].view())
    for _ in range(12):               # let it fade in
        app.processEvents()
        time.sleep(0.05)
    shot("10-select")
    select[0].choose()
    root.setProperty("select", select[0].view())
    select[0] = None
    for _ in range(8):
        app.processEvents()
        time.sleep(0.05)
    # a show: its folder's fanart (the picture given) and episodes as Paragon TV lists them
    import shutil
    show = os.path.join(tempfile.mkdtemp(), "Bob's Burgers")
    os.makedirs(show)
    open(os.path.join(show, "tvshow.nfo"), "w").close()
    shutil.copy(args.picture, os.path.join(show, "fanart.jpg"))
    items = [LibraryItem(kind=LIBRARY_EPISODES, file="nfs://x/%d/%d.mkv" % (season, n), title=title, showtitle="Bob's Burgers",
                         season=season, episode=n, aired="%d-01-09" % (2010 + season), plot=EPISODES[2].description)
             for season in (1, 2, 3, 15) for n, title in enumerate(["Human Flesh", "Crawl Space", "Sacred Cow",
                                                                    "Sexy Dance Fighting"], 1)]
    browser[0] = EpisodeBrowser({"title": "Bob's Burgers"}, items, lambda recorded: os.path.join(show, "x.mkv"))
    browser[0].down()
    shot("11-seasons")
    browser[0].select()
    browser[0].down()
    shot("12-episodes")
    browser[0] = None
    dial.close()
    info.show(media, args.picture)
    shot("13-video-info")
    info.close()
    root.setProperty("videoInfo", info.view(media))
    for _ in range(8):
        app.processEvents()
        time.sleep(0.05)
    favorite[0] = {"title": "bob's burgers", "channel": 5, "image": args.picture, "logo": "", "time": "Starts in 4 minutes"}
    shot("14-favorite-show")
    favorite[0] = None
    confirm[0] = Confirm("Remove Show", 'Remove "Bob\'s Burgers" from favorites?')
    root.setProperty("confirm", confirm[0].view())
    for _ in range(12):
        app.processEvents()
        time.sleep(0.05)
    shot("15-yes-no")
    confirm[0].choose()
    root.setProperty("confirm", confirm[0].view())
    confirm[0] = None
    for _ in range(10):
        app.processEvents()
        time.sleep(0.05)
    shows = os.path.join(tempfile.mkdtemp(), "TELEVISION")
    for name in ("American Dad!", "Bob's Burgers", "Cartoon Conspiracy", "Futurama", "King of the Hill",
                 "Rick and Morty", "The Simpsons"):
        os.makedirs(os.path.join(shows, name))
    browse[0] = FileBrowser([("TELEVISION", shows, "nfs://x/TELEVISION")])
    browse[0].choose()
    browse[0].down()
    root.setProperty("browser", browse[0].view())
    for _ in range(12):
        app.processEvents()
        time.sleep(0.05)
    shot("16-on-demand")
    browse[0] = None
    root.setProperty("browser", {"open": False})
    for _ in range(10):
        app.processEvents()
        time.sleep(0.05)
    pb.show()
    shot("17-playback")
    pb.page = pb.audio_page([("eng", ""), ("spa", "Commentary")], False)
    pb.amplify(6)
    pb.page = pb.audio_page([("eng", ""), ("spa", "Commentary")], False)
    pb.page.down()
    shot("18-audio-settings")
    pb.popup = pb.popup_for("audio_delay")
    pb.popup.slide(-4)
    for _ in range(8):
        app.processEvents()
        time.sleep(0.05)
    shot("19-slider")
    pb.popup = None
    pb.close()
    root.setProperty("playback", {"open": False, "page": {"open": False}, "popup": {"open": False}})
    from pr7tv.ui.home import Home
    root.setProperty("view", {"on": False})
    home = Home()
    home.up()                                   # Settings (Paragon TV shows no name under the mark)
    root.setProperty("home", home.view(True, clock[0]))
    for _ in range(12):
        app.processEvents()
        time.sleep(0.05)
    image = view.grabWindow()
    image.save(os.path.join(args.out, "20-home.png"))
    print(os.path.join(args.out, "20-home.png"))
    root.setProperty("home", {"open": False})
    root.setProperty("volumeBar", {"open": True, "label": "-12.0 dB"})   # Kodi's volume bar, a press down
    for _ in range(12):
        app.processEvents()
        time.sleep(0.05)
    shot("21-volume-bar")
    root.setProperty("volumeBar", {"open": False})
    from pr7tv.ui.keyboard import Keyboard
    from pr7tv.ui.progress import Background, Progress
    keyboard = Keyboard("Name for the new sequence", "Bedtime")
    keyboard.down(); keyboard.right(); keyboard.down()          # Esc, then 1, then q
    root.setProperty("keyboard", keyboard.view())
    for _ in range(12):
        app.processEvents()
        time.sleep(0.05)
    shot("22-keyboard")
    root.setProperty("keyboard", {"open": False})
    progress = Progress("Paragon Home", "Running Bedtime\nStep 2 of 5: Living Room off")
    progress.update(40)
    confirm[0] = progress                       # shot() draws confirm[0]'s view
    bar = Background(lambda: 0.0)
    bar.create(1, "Paragon Home", "Searching for lights...")
    bar.update(1, 65)
    root.setProperty("progressBar", bar.view())
    for _ in range(12):
        app.processEvents()
        time.sleep(0.05)
    shot("23-progress")
    confirm[0] = None
    root.setProperty("progressBar", {"open": False})
    from pr7tv.ui.addonsettings import AddonSettings, Definition, read_strings
    from pr7tv.ui.paragonaddons import ParagonAddons
    base = os.path.join(ROOT, "pr7tv", "ui", "addons", "script.paragontv", "resources")
    definition = Definition(os.path.join(base, "settings.xml"),
                            read_strings(os.path.join(base, "language", "resource.language.en_gb", "strings.po")))
    window = AddonSettings("Paragon TV", definition, {"EnableMasterPush": "true", "SlaveIP1": "10.0.0.35",
                                                      "SlaveIP2": "10.0.0.95", "SlaveIP3": "10.0.0.97",
                                                      "SlaveIP4": "10.0.0.93", "AutoOff": "2"})
    window.right(); window.down(); window.down()                 # General: Auto-off focused
    root.setProperty("addonSettings", window.view())
    for _ in range(12):
        app.processEvents()
        time.sleep(0.05)
    shot("24-settings", picture=False)
    window._switch(5)                                            # Paragon Rerack: radios, a heading, spins
    window.right()
    root.setProperty("addonSettings", window.view())
    for _ in range(12):
        app.processEvents()
        time.sleep(0.05)
    shot("25-settings-rerack", picture=False)
    root.setProperty("addonSettings", {"open": False})
    root.setProperty("paragonAddons", ParagonAddons().view())
    for _ in range(12):
        app.processEvents()
        time.sleep(0.05)
    shot("26-paragon-addons", picture=False)
    root.setProperty("paragonAddons", {"open": False})
    paradex = Home()
    paradex.down(); paradex.down()                               # Paragon Paradex
    root.setProperty("home", paradex.view(True, clock[0]))
    bar = Background(lambda: 0.0)
    bar.create(1, "Paragon Paradex", "crazyeightyeight")
    bar.update(1, 2)
    root.setProperty("progressBar", bar.view())
    for _ in range(12):
        app.processEvents()
        time.sleep(0.05)
    image = view.grabWindow()
    image.save(os.path.join(args.out, "27-paradex-running.png"))
    print(os.path.join(args.out, "27-paradex-running.png"))

    # channel 99's pages, over channel 99's music (made-up values; the home screen and progress bar put away)
    root.setProperty("progressBar", {"open": False})
    root.setProperty("home", {"open": False})
    tv.set_channel(6)
    poster = os.path.join(MEDIA, "Paragon Landscape v4.png")
    weather = {"PTV.Weather.Temperature": "84\u00b0F", "PTV.Weather.Conditions": "Partly Cloudy",
               "PTV.Weather.CurrentIcon": "30.png"}
    for i, (hour, temp, icon) in enumerate([("2pm", 86, "30.png"), ("5pm", 84, "34-sunset.png"),
                                            ("8pm", 77, "11.png"), ("11pm", 73, "29.png"), ("2am", 70, "")]):
        weather.update({"PTV.Weather.Hour%d.Time" % i: hour, "PTV.Weather.Hour%d.Temp" % i: "%d\u00b0F" % temp,
                        "PTV.Weather.Hour%d.Icon" % i: icon})
    pages = [
        ("28-c99-calendar", {"PTV.Calendar": "true", "PTV.Calendar.Today.Title": "The Night Shift",
                             "PTV.Calendar.Today.Episode": "Second Wind (S03E07)",
                             "PTV.Calendar.Today.Status": "Airing at 9:00 PM", "PTV.Calendar.Today.Poster": poster,
                             **{"PTV.Calendar.Week.%d" % n: label for n, label in enumerate(
                                 ["Harbor Lights S02E04 - Tomorrow", "Glass City (2026) - Thursday",
                                  "The Night Shift S03E08 - Monday", "Far Fields S01E01 - Tuesday"], 1)},
                             "PTV.Calendar.Week.1.InLibrary": "true", "PTV.Calendar.Week.3.InLibrary": "true"}),
        ("29-c99-recently-added", {"PTV.RecentlyAdded": "true", "PTV.Recent.Featured.Title": "Harbor Lights",
                                   "PTV.Recent.Featured.EpisodeTitle": "Low Tide (S02E03)",
                                   "PTV.Recent.Featured.Poster": poster, "PTV.Recent.Featured.Watched": "False",
                                   "PTV.Recent.Featured.Plot": "A storm cuts the island off from the mainland, and "
                                   "the lighthouse keeper has to choose between the ferry and her brother. " * 3,
                                   "PTV.Recent.List.1": "Glass City (2026)", "PTV.Recent.List.1.Watched": "True",
                                   "PTV.Recent.List.2": "Far Fields - S01E01", "PTV.Recent.List.2.Watched": "False"}),
        ("30-c99-spotlight", {"PTV.Recommendations": "true", "PTV.Recommendations.Featured.Title": "Glass City",
                              "PTV.Recommendations.Featured.Type": "Movie", "PTV.Recommendations.Featured.MPAA": "PG-13",
                              "PTV.Recommendations.Featured.Poster": poster,
                              "PTV.Recommendations.Featured.Plot": "An architect finds her own plans in a stranger's "
                              "pocket.",
                              "PTV.Recommendations.GenreArtwork": os.path.join(MEDIA, "icon.png"),
                              "PTV.Recommendations.AirtimeInfo": "FRIDAY - 7:30 PM - CHANNEL 12"}),
        ("31-c99-server", {"PTV.ServerStats": "", "PTV.ServerStats.Name": "DIVINITY",
                           "PTV.ServerStats.Uptime": "12 days, 3:04", "PTV.ServerStats.CPUTemp": "104\u00b0F",
                           "PTV.ServerStats.CPUUsage": "12%", "PTV.ServerStats.RAMUsage": "43%",
                           "PTV.ServerStats.Array.Used": "14T", "PTV.ServerStats.Array.Total": "22T",
                           "PTV.ServerStats.Array.Percent": "61", "PTV.ServerStats.Disk.1.Name": "Disk 1",
                           "PTV.ServerStats.Disk.1.Percent": "87", "PTV.ServerStats.Disk.1.Used": "9.5T",
                           "PTV.ServerStats.Disk.1.Total": "11T", "PTV.ServerStats.Cache.Percent": "23",
                           "PTV.ServerStats.Cache.Used": "210G", "PTV.ServerStats.Cache.Total": "932G",
                           "PTV.ServerStats.Cache.Temp": "96\u00b0F"}),
        ("32-c99-library", {"PTV.MySQLStats.Name": "PR7-TV", "PTV.MySQLStats.Uptime": "2 days, 4:05",
                            "PTV.MySQLStats.CPUUsage": "3.10%", "PTV.MySQLStats.MemoryUsage": "245.3MiB / 7.6GiB",
                            "PTV.MySQLStats.NetworkIO": "1.2GB / 345.0MB", "PTV.MySQLStats.ActiveConnections": "2",
                            "PTV.MySQLStats.Movies": "1204", "PTV.MySQLStats.TVShows": "311",
                            "PTV.MySQLStats.Episodes": "18833", "PTV.MySQLStats.Files": "26012",
                            "PTV.MySQLStats.Client.1.Name": "BEDROOM", "PTV.MySQLStats.Client.1.Online": "true",
                            "PTV.MySQLStats.Client.2.Name": "DEN", "PTV.MySQLStats.Client.2.Online": "true",
                            "PTV.MySQLStats.Client.3.Name": "10.0.0.97", "PTV.MySQLStats.Client.3.Online": "false"}),
        ("33-c99-box", {"PTV.KodiBoxStats.Name": "PR7TV", "PTV.KodiBoxStats.Uptime": "Uptime: 2 days, 4:05",
                        "PTV.KodiBoxStats.CPUTemp": "CPU Temp: 52C", "PTV.KodiBoxStats.KodiStatus": "PR7-TV: Running (7% CPU)",
                        "PTV.KodiBoxStats.MemoryUsage": "Memory: 31%",
                        "PTV.KodiBoxStats.NetworkIO": "Network: RX 1234MB TX 56MB",
                        "PTV.KodiBoxStats.LibreELECVersion": "Debian: 13.2", "PTV.KodiBoxStats.IPAddress": "IP: 10.0.0.2",
                        "PTV.KodiBoxStats.RootUsage": "Root: 9.1G / 58G (16%)",
                        **{"PTV.KodiBoxStats.Core%d" % n: "Core %d: %d%%" % (n, 4 * n + 3) for n in range(4)}}),
        ("34-c99-knowledge", {"PTV.Wikipedia.Title": "Great Emu War",
                              "PTV.Wikipedia.Text": "The Great Emu War was a nuisance wildlife management military "
                              "operation undertaken in Australia over the later part of 1932. " * 4,
                              "PTV.Wikipedia.Image": os.path.join(MEDIA, "fanart.jpg"),
                              "PTV.Wikipedia.Date": "December 2026"}),
    ]
    gates = {"31-c99-server": "PTV.ServerStats", "32-c99-library": "PTV.MySQLStats", "33-c99-box": "PTV.KodiBoxStats",
             "34-c99-knowledge": "PTV.ShowWikipedia"}
    for name, values in pages:
        props = dict(weather, **values)
        props["PTV.Channel99"] = "true"
        props["PTV.Weather"] = "true"
        if name in gates:
            props[gates[name]] = "true"
        screen = state.view(clock[0])
        screen.update(info=False, label="", coming_up=None)
        screen["channel99"] = {"props": props, "time": "8:15 PM", "date": "Friday, January 15, 2027"}
        root.setProperty("view", screen)
        for _ in range(16):
            app.processEvents()
            time.sleep(0.05)
        view.grabWindow().save(os.path.join(args.out, name + ".png"))
        print(os.path.join(args.out, name + ".png"))


if __name__ == "__main__":
    main()
