# Changelog

## 0.1.3

- **Paragon Home's settings buttons work** (owner): Open the control panel, Search for lights now, the playback
  scenes' Choose... (what's picked shows in the settings still open), Copy from the master now, Show the address
  and PIN. They run its control panel with those arguments, as Kodi's RunScript did.
- **The web remote's playback row and slider** (TV tab), as Paragon TV treats a channel: Next / Previous change
  channel, Rewind goes back by the "Seek backward" setting, Fast forward says "Cannot skip forward on live TV", and
  the position slider goes anywhere in a show from On Demand or the speed dial, only back on a channel.
- **Satellite alignment** (Paragon TV's Utility Tools, and the web remote's Maintenance): Paragon TV pushed its
  add-on and skin to the satellites and restarted them; on PR7-TV each satellite is brought to the newest PR7-TV
  and restarted into it. It still follows "Enable Satellite Alignment", and says so when that's off.
- A background progress bar ("Searching for lights...") no longer stays on screen after its search: its close is
  tried again if it doesn't get through, and each program's bars are its own (Paragon Home's panel, its service
  and Paragon Transit all counted from 1).

## 0.1.2

- **Paragon Home 2.85.0: three warnings, then one an hour** (owner). Once a beacon, the NAS or anything else the
  network watch looks at goes offline: the offline notice and two reminders five minutes apart, then one an hour
  until it's back. Paragon Home's settings -> Network watch sets the pace, how many come at it, and the hourly one.

## 0.1.1

- **Nothing waits on the NAS while it's down** (owner: Paragon Home stopped working with the NAS off). Every box
  knocks on the server its shares are on every 10 seconds (its NFS port); missed twice (once at the box's start,
  before anything uses them), its shares are unmounted and their automounts stopped, so a look at a file there
  fails at once instead of waiting up to a minute -- and the screen, and Paragon Home behind it, keep going. The
  library keeps the shows it had from them, channels skip what they can't play, and a notice says the server
  isn't answering. When it answers again the shares come back and a notice says so.

## 0.1.0

- **Paragon Home 2.84.0: a network watch for the whole house** (owner). On the master, once a minute and inside out:
  the router, the internet, DNS, the NAS, the TV boxes (Paragon Transit's box list), the beacons and up to three
  named devices; only the first failed link is reported. Lights and plugs alert only when the last command
  Paragon Home sent turned them on and they now read off or don't answer ("Hall Lamp should be on but is off
  (turned on by Rising, Alpha, 5:00 am)"), checked on its 10-minute sweep. Offline / still offline / back online
  notices, History and a CSV a day, a Network tab on the web remote, and Network in its menus. Settings -> Network
  watch.
- Paragon Home sees Paragon Transit's settings and box list on a PR7-TV box (the stand-in's add-on list).

## 0.0.99

- **Paragon Home 2.83.0: beacon alerts** (owner). The master asks every beacon once a minute whether it's still
  there; one that misses two answers in a row puts "Beacon1 is offline" on the television for 30 seconds, a
  reminder every 5 minutes while it stays gone ("still offline: Current Downtime 6 minutes"), and "back online:
  Total Downtime 13 minutes" when it returns, as Paragon Transit words it for a box. Paragon Home's settings ->
  Beacons switches it off and sets the reminder; satellites stay quiet.

## 0.0.98

- **Paragon Transit is in PR7-TV** (owner: all of it), run from its own unchanged code (pr7tv/transit/addon, pinned)
  as Paragon Home is. Home menu -> Paragon Transit opens its speed dial window (drawn from its own window file) and
  menus; Paragon Add-ons -> Paragon Transit switches its service (network watch, offline alerts, history) on or
  off, and Configure is its settings. A box carried over from LibreELEC keeps its boxes and slots.
- Its copies reach other boxes through SSH where Kodi used their Samba shares: smb://<box>/<share>/... goes to that
  share's folder on the box (LibreELEC's share table; the box's own samba.conf where it has one), a folder in one
  tar. Works with PR7-TV and LibreELEC boxes alike.
- Every PR7-TV box answers what Transit's Box status, Reboot and Reload the skin ask: Kodi's version, uptime, free
  space, what's playing (show, season, episode), System.Reboot (the box restarts), GUI.ShowNotification, and
  Kodi's EventServer (port 9777; a skin reload has nothing to reload here).

## 0.0.97

- **Scrolling text boxes glide** (owner: Channel 99's scrolling was stiff). A scrolling text box (Channel 99's
  plots and articles, the guide's and the episode screens' plots, the yes/no boxes) used to lay all its lines out
  again on every frame (its curve-drawn letters made anew each time); now the text is laid out once and slides.
  The same picture, 1/255 apart at most; here, the moving part of a frame took 60% less.

## 0.0.96

- **Paragon Home on / off for each box** (owner): Paragon Add-ons -> Paragon Home. Off, Paragon Home stops on
  that box at once (its schedules, sequences, playback lighting and web remote) and isn't started again; its
  settings are kept, and switching it back on runs it again.
- **A new box no longer runs a second copy of the master's Paragon Home** (the owner's Pi: every action happened
  twice). The first setup copied Paragon Home along with Paragon TV, master's role and all; now, unless the box
  takes the other's place, its Paragon Home is a satellite of the box it was copied from (schedules stay there,
  playback lighting off), as the Paragon Home setup tool makes it.

## 0.0.95

- **Paragon Sentry: "Boot into Paragon Sentry"** (owner: Sentry was up with PR7-TV running underneath). On, the box
  shows Sentry only: it starts with the television off and Sentry up, the day plan does nothing (no startups, no
  maintenance, no push), Paragon TV won't start (a notice says how to change it), and Back leaves Sentry for the
  home screen (to reach its settings), where it comes back after 30 s. Turned on with the television on, the
  television goes off. In Paragon Sentry's settings (Display Settings).

## 0.0.94

- **A Raspberry Pi 5 version** (owner): a card image (`PR7-TV-<version>-pi.img.xz`, Pi 5 and Pi 4), built on
  GitHub's ARM machines (live/pi/build.sh): Debian 13 for ARM with Raspberry Pi's kernels and boot firmware, the PC
  image's packages and files, the same setup. Its first start fills the card and makes the box's own SSH keys;
  then the first setup copies Paragon TV from another box. Updates are the same files as the PCs' (PR7-TV's
  Python packages come for the Pi's processor).
- The Pi's sound goes to the HDMI port the TV is on (its ports have no jack or ELD to ask: the kernel's
  connector says), and its own power button shuts it down as a PC's does.

## 0.0.93

- **Paragon Sentry is in PR7-TV** (the owner: it runs on a PR7-TV box, watching another). Its portrait "third screen"
  (every control turned 90°, as its window file has them) with its four channels: what the other box is playing
  (poster, genre and channel-number art, quality flags from the file name, the title), the system (processor,
  temperature, speed, cache), the network and memory, and the recently added episodes. Up / Down change channel,
  Back closes it, its number keys as the add-on had them (0 -> channel 1, 1 -> channel 2). Its connection check,
  notices, reconnects, picture cache and change checks as the add-on did them; the network is never waited for on
  the screen's thread. Its pictures come with PR7-TV (pr7tv/ui/media/sentry, the station art as JPEGs: 46 MB).
- Paragon Add-ons -> Paragon Sentry: its switch turns it on (it opens, and again at each start and 90 s after it's
  closed, while the television is off, as its service ran it) or off; Configure is its settings (the other box's
  address and port, a user name and password).
- **Every PR7-TV box answers Sentry as Kodi did** (port 8080: POST /jsonrpc and /image/): what's playing (the file,
  its library title, where it's at), the box's processor, temperature, speed, memory and address, the recently
  added episodes (Channel 99's dates added), and the pictures (from the box's media only).

## 0.0.92

- The settings window's on/off buttons a size smaller still (the owner: another 10-15 %): 52 x 52 instead of
  Kodi's 60 x 60, on the same centre.

## 0.0.91

- **Paragon TV's settings switch pages without sticking** (the owner: a full second between Paragon Rerack, Rerack
  Presets and Utility Tools): each page's rows were all made on screen at every visit, 375 of them for Rerack
  Presets (0.65 s here, about a second on the boxes). Now only the rows in sight, and a list's height either side for
  the glide, are sent and drawn: 24 ms here for that page.
- **The settings window's on/off buttons are the right size** (the owner: too tall and a bit too wide): the skin
  gives them a 60 x 82 box, and Kodi draws the square picture kept square in it (60 x 60, centred); PR7-TV stretched
  it to fill the box.

## 0.0.90

- **The remote's power button really goes to the home screen now** (the owner: 0.0.89's rule didn't stop it shutting
  the master down). While PR7-TV runs it holds logind's handle-power-key inhibitor, so logind leaves every power key
  alone and the remote's (KEY_POWER from its "System Control" device) reaches PR7-TV, which turns the TV off to the
  home screen. The box's own power button (the ACPI "Power Button") is read by PR7-TV directly and still shuts the
  box down. No reboot needed: it takes effect when PR7-TV starts.

## 0.0.89

- **A remote's power button goes back to the home screen** (the owner: it turned the box off): PR7-TV takes the
  power / sleep keys to mean "leave the channel" (the TV off, as Paragon TV's exit). systemd-logind no longer shuts
  the box down on a USB device's power key: a udev rule takes its "power-switch" tag off USB devices (remotes,
  keyboards); the box's own power button still shuts it down. PR7-TV puts the rule in place when it starts; logind
  follows it from the next reboot. New installs have it from the start.
- **Reboot on the home menu**, right after Settings; it asks first.

## 0.0.88

The owner's USB remotes (a MELE dongle: arrows and OK as keyboard keys, Back as KEY_BACK):

- **Back works**: a remote's Back button (Qt's Back key) is Kodi's Back everywhere, as Backspace is (the TV off,
  the guide and menus closed, a folder up in On Demand); in the on-screen keyboard it closes it, as in Kodi.
- **Left while a show plays skips back** by Paragon TV's "Seek backward" setting (30 s unless set), as
  Overlay.handleLeftAction did; with the info up it still opens the sidebar.
- **Right while a show plays** says "Cannot skip forward on live TV", as Paragon TV did; with the info up it still
  shows what's next.

## 0.0.87

- **The web remote's "On Now" keeps up with the television** (the owner: the old show's picture stayed up for as much
  as a minute): its television half (the channel, what's on, the picture) is made when the page asks, at most once a
  second, instead of only by Paragon Home's loop, which also reads and drives the lights and was busy for 11 s at a
  time on the master. (Paragon Home's own files are unchanged; PR7-TV's runner adds this as it starts it.)
- Paragon Home's loop busy for 3 s or more is written to the log with what it was doing ("Paragon Home's loop was
  busy N s in: ..."): everything the web remote asks of the lights waits for it.

## 0.0.86

- **The speed dial opens without a pause** (the owner: "an odd pause"): opening it looked up each show slot's
  picture afresh (a library search and several file checks on the share per show) and decoded up to seven full-size
  pictures, all before drawing. Now a show's picture, once found, is used again for ten minutes (one gone since is
  looked for again); the pictures are decoded in the background at the size they're drawn, and kept while the
  window is closed, so opening it again has nothing to load.

## 0.0.85

- **One Paragon logo everywhere** (the owner's choice): skin.paragon's media/icon.png replaces Paragon TV's older
  icon.png on every notice (PR7-TV's, the preset timer's, the push's, Paragon Home's) and as the fallback picture (the
  coming-up box, the speed dial, Channel 99) where a show has no art of its own.

## 0.0.84

- **The sidebar's "Paragon Home" works** (the owner): as Paragon TV's did (RunScript(script.paragon.home,
  action=speeddial)), it opens Paragon Home's speed dial as a launcher: its filled slots in a list over the channel,
  which plays on; picking one runs it (a scene, a sequence, a light...). Back leaves it. It said "isn't in PR7-TV yet".

## 0.0.83

- **The pause screen shows the show actually playing** (the owner): during Special Programming (a show picked from
  the speed dial or On Demand) it showed the art of the channel's own show it stands in for. Paragon TV took the
  picture from the file playing (updateNowPlayingArt: Player.getPlayingFile()); so does PR7-TV now.

## 0.0.82

- **Smart playlist channels (type 0) are found** (the owner: channels 46-48 "Unnamed channel type"): their playlist,
  special://profile/playlists/video/<name>.xsp, is in Kodi's userdata (/storage/.kodi/userdata/playlists/video on
  the boxes); PR7-TV looked for it in Paragon TV's own folder, so those channels were never there.
- Setting a box up from another one (and the USB stick's install) now copies Kodi's playlists folder too.
- The master's push sends each playlist channel's .xsp to the satellites' userdata (PR7-TV's addition: Paragon TV
  left them to be copied by hand, and the satellites carried over from LibreELEC before this have none).

## 0.0.81

- **The video is drawn only when mpv has a new picture** (mpv_render_context_update's "new frame" flag); frames in
  between reuse it. A menu moving at 60 frames a second over a 24 a second show had mpv draw the same picture two or
  three times over (the owner's master, 2026-12-12: often only 30 frames a second while something moved, 3-60 %
  of frames late). mpv is told when its picture reaches the screen (report_swap), for its own timing.
- The smoothness line says where late frames spent their time, on average: PR7-TV's own work between frames,
  preparing the scene, drawing it (of which the video), waiting for the screen. And once at start, which OpenGL
  driver draws the screen ("screen: drawn by ...": llvmpipe would mean the processor, not the graphics chip).

## 0.0.80

The skin's animations that PR7-TV was missing (the owner: "not as fluid as LibreELEC"; each checked against
skin.paragon and Paragon TV's window files, and Kodi 17's source where it decides):

- **The guide** fades in and out over 200 ms (EPG.xml), showing what it showed as it goes; its cells are kept from one
  key press to the next instead of all being made again; the focused show's title and cell scroll along when too
  long, and the plot scrolls up (4 s a line, after 6 s).
- **Notices** slide up 35 and fade in, and slide down and out (NotificationsAnimations); long ones scroll along.
- **The select lists' highlight** comes in from the way the focus moved, fading up with a little overshoot, 250 ms
  (ListFocusAnimation: Kodi 17 keeps the first of its two definitions); the focused row scrolls when too long.
- **The settings window and Paragon Add-ons** glide their lists (200 ms) instead of jumping, and keep their rows.
- **The playback panel** slides and fades in and out, and away while the slider pop-up is up (CommonDialogsAnimation).
- **The paused screen** fades in and out (200 ms).
- **The home menu** slides down as well as fading when it goes.
- **Scrolling text** on the focused rows of On Demand, the season and episode lists, the yes/no box, and the
  coming-up, favorite and music titles; plots and long messages scroll up. Scrolling text is clipped as Kodi clips
  it (to the text's height, not the label's box), so a big font in a short label isn't cut off.

## 0.0.79

- **How smoothly the screen moves, in the log** (the owner: "not as fluid as LibreELEC"): once a minute with
  movement on screen (lists, slides, fades: frames at the screen's full rate), "screen smoothness: N frames while
  moving, M late (x %), the worst y ms". A frame more than half a refresh late is late. Video on its own isn't counted.
  The screen's refresh rate is logged at start ("screen: 60.00 Hz").
- The screen watchdog (0.0.66, 0.0.67) works again: with a window, its thread stopped at its first look (one name used
  twice), so "screen held up" and "picture held up" have said nothing since 0.0.67.

## 0.0.78

- **Update All Boxes Now works** (the owner: "nothing happened"): with the television off, as it is in the settings,
  its yes/no question was taken down by the next redraw before it could be seen (since 0.0.61). It now stays up.

## 0.0.77

- `python -m pr7tv.system.setting NAME=VALUE ...`: changes Paragon TV settings on a box from the command line, with
  PR7-TV stopped while the file changes (it writes the file back from memory) and started again. A name Paragon TV
  doesn't have changes nothing. For the owner's satellites: every wake but the first on channel 99.

## 0.0.76

- **The channel bug uses Paragon TV's ChannelBug folder** (cache/ChannelBug, carried over with the rest of Paragon
  TV's data): a channel's picture there, made by Paragon TV or put there by hand, is drawn at the skin's 25 %, as
  Overlay.updateChannelBug did. A channel with nothing there still shows its logo faintly (the same look), and a
  channel with no logo shows no bug, as before.

## 0.0.75

- **The LibreELEC item is off the home menu** (the owner): Settings still opens the box's own settings, which is all
  it did. The menu is now Settings, Paragon TV, Paragon Home, Paragon Paradex, Paragon Add-ons.

## 0.0.74

- **On Demand's scrollbar turns a page a press**, as Kodi's does (GUIScrollBarControl::Move: offset += steps x page
  size): Right on a long list goes to the scrollbar, and Up / Down there now move five rows at a time instead of one.
  The selection keeps its row, so Left back to the list lands on the new page.
- The web remote freezes (2.1 s every ~12 s) were the master's Wi-Fi: a ping from the PC showed the same 2 s gaps, and
  on a cable the whole list scrolls without a pause. The 0.0.71-0.0.73 logging stays (it only writes when something
  is slow).

## 0.0.73

- The web remote's page, as PR7-TV serves it, measures what the browser saw while a key is held and reports it to
  the box's log ("web remote (the browser's side): ..."): a gap in the key presses, how late the page was in handling
  the key after the gap (the page busy), requests still waiting for an answer, and the page's long tasks. The owner's
  0.0.72 log: presses stopped for 2.1 s every 6-15 s while Down was held on the PC's keyboard in Chrome, and none
  waited inside the box. (Paragon Home's own page file is unchanged; the probe is added as it's served.)

## 0.0.72

- The web remote's request timing (0.0.71) counts from the request's arrival: on a kept-open connection 0.0.71 also
  counted the wait for the browser's next request. (The owner's 0.0.70 log: for 2.1-2.2 s every 12 s, no presses
  reached Paragon Home's web server at all, while PR7-TV and Paragon Home were free.)

## 0.0.71

- Paragon Home's web server (the web remote) writes to the log each request that takes half a second or more on the
  box, with its path ("web remote: POST /api/action took 2.4 s on the box"): for the owner's web remote freezes
  (every ~12 s for 2-3 s while scrolling On Demand; the physical remote scrolls smoothly).

## 0.0.70

- `python -m pr7tv.system.keys [SECONDS]`: lists the box's input devices and prints every button press as the kernel
  sees it (before X), for mapping a remote's buttons as LibreELEC's Kodi did (the owner's bedroom USB remote: only its
  volume works).

## 0.0.69

- **The preset notices at launch are back** (the owner: "so I know everything's running"): 30 seconds after
  PR7-TV starts, as Paragon TV's preset timer did after Kodi started, "10-Phase preset system started" and then
  "Today's preset: Alpha" (PTV Preset Timer, 3 seconds each), when the preset system or Satellite Mode is on. A
  satellite shows the preset it follows from the master.

## 0.0.68

- Finding the freezes, next step: 0.0.67 showed the box answering every request in time while it froze. Now the log
  says when the web remote's keys stop arriving for a second or more in the middle of a held button, both where
  Paragon Home's web server receives them and where PR7-TV does, to tell the phone and network apart from the box.

## 0.0.67

- On Demand opens a big folder at once: it took a look at each entry over the share to tell folders from files
  (1.6 s for the owner's 1,200-folder share); the folder's own listing says which are folders.
- Finding the freezes: the watchdog showed PR7-TV's screen thread wasn't the one held up, so now the log also says
  when the picture's drawing stops while something plays, when a request between the web remote (Paragon Home)
  and PR7-TV is slow and on which side, and when Paragon Home's own process is held up (with all its threads'
  stacks).

## 0.0.66

- Freezes while using the boxes (the owner: "every 12 seconds for 2-3 seconds"):
  - the web remote's "what's on every channel" list (every 10 s) walked each channel's playlist from where it was
    last tuned, up to 4,000 items per channel for one not tuned in days, on the thread that draws the screen. It's
    now written on a thread of its own and each walk carries on from where the last one settled, as Paragon TV's
    did (a tenth of a second the first time here, a thousandth after);
  - a watchdog writes to the log whenever the screen's thread is held up for half a second or more, with what it
    was doing, so anything else that freezes it can be found on the box.

## 0.0.65

- **English audio always**: when a file has an English audio track, it's the one played, whatever track the file
  marks as its default (the owner: some played a foreign-language track). A file with no English track plays its
  default as before; the Playback panel can still pick another.
- **The volume's 90 steps feel like LibreELEC's again**: a press already moved one of Kodi's 90 steps (0.7 dB, the
  same curve as Kodi 17's), but a held button repeated 25 times a second (the X server's pace), sweeping the range
  nearly three times faster than the remote did on LibreELEC (about 9 a second). A held volume button now steps at
  that pace; single presses are unchanged.

## 0.0.64

- Scrolling no longer freezes every 15 seconds or so (the owner, after 0.0.63). Since every key is drawn at once,
  each press handed the screen the whole folder again (all 1,200 names of a movie folder, eight times a second with
  a held key), and the screen's script engine had to stop now and then to clear up after it. Now the folder's names
  go to the screen only when the folder changes, and nothing is sent that hasn't changed since the last redraw: a
  key press in a 1,200-name folder costs a sixteenth of what it did.

## 0.0.63

- Scrolling a list with a held key (the web remote's arrows, or the remote's) moves smoothly row by row (the owner:
  scrolling the video library "glitches and jumps every few lines"). The screen was only redrawn five times a
  second, so between frames a list moved one or two rows; now every key is drawn as soon as it's handled.
- The file browser, Kodi's select dialog and the seasons / episodes lists only make the rows on screen and keep
  them while the list is the same (they were rebuilt, every row of the folder, on every redraw).

## 0.0.62

- The web remote keeps up with the television again (the owner: a channel change took about 30 s to show on the
  phone; instant with Paragon TV). Paragon Home asks PR7-TV about 17 small questions for each update of the
  remote (the channel, what's playing, the volume, the picture...), and PR7-TV answered them only on its screen
  timer, one at a time, five times a second at best and slower while it was busy drawing. Now each is answered
  as it arrives (still on PR7-TV's own thread), so the remote refreshes every 2 s as Paragon Home means it to.

## 0.0.61

- **Update All Boxes Now** (Paragon TV's settings -> Advanced, Timer Services, under Push to Satellites; PR7-TV's
  own): after a yes / no, each satellite (Satellite 1-5 IP Address) gets the newest PR7-TV ready and restarts into
  it if it had a newer one, then the master does the same. A note for each box: restarting into the new version,
  up to date, still LibreELEC (left alone) or didn't answer. Boxes already on the newest aren't restarted.

## 0.0.60

- Channel 99's five hourly weather pictures look as smooth as the big one (the owner, on the master): they are
  1000x563 pictures in 253x160 boxes, and the graphics card shrinking them four times over as it drew them made
  them grainy. They are now shrunk once, smoothly, as they load (the big picture too).

## 0.0.59

- Channel 99's pictures as sharp as Paragon TV's (the owner: "the resolution of the images looks low"): the
  weather pictures are Paragon TV's own PNG files again (0.0.58 had made JPEG copies, smaller to download but
  visibly softer), and the posters and the article's picture are drawn from a copy made to fit 1280x720, as Kodi
  draws its texture cache's copy, rather than squeezed straight from a big file.

## 0.0.58

- **Channel 99, Paragon TV's info channel**: while channel 99 plays, its seven pages take turns over the music,
  as Paragon TV's window draws them (every label where TVOverlay.xml puts it), with the weather across the
  bottom of each: the calendar from Sonarr and Radarr (25 s), recently added (25 s), the spotlight from the
  channels' line-ups (5 minutes), the Unraid server (25 s), the library (25 s), the box (25 s) and the Paragon
  Professor's article from the Kiwix server (2 minutes). LOADING BG between them; their last values are kept
  (channel99_cache.json) and shown at once the next time.
- The weather is Open-Meteo's for the new setting **Weather location** (Advanced Channel Behavior, Weather
  (Channel 99)): a ZIP code or "latitude,longitude"; a satellite with none takes the master's. Paragon TV's own
  weather pictures, sunset ones near sunset.
- The MySQL page shows PR7-TV's library (movies, shows, episodes, files) and the other boxes, Connected or
  Offline; the box page shows PR7-TV's own figures (the master's, as Paragon TV's script did).
- Fixed from Paragon TV (the owner's choice): leaving 99 on the library, box or knowledge page left the weather
  "up" unseen, and the next Back or Select only took it down; Radarr films out on disc long ago but in cinemas
  this week were listed under a weekday; tuning 99 again started over with the old page left drawn. The Kiwix
  article falls back to kiwix-serve's usual addresses.
- Kodi's scrolling labels and auto-scrolling text boxes (plots, articles) on these pages.

## 0.0.57

- The background progress bar's text (Paradex's "Paragon Paradex / the show / 2%") sat too high, over the
  background's bars (the owner's master): its labels have empty heights in the skin, which Kodi takes down to the
  screen's bottom and centres the text in. Now drawn the same way, on the dark band below the bars.

## 0.0.56

- **Paragon Paradex's artwork**: every movie and TV show gets a poster and a landscape (and fanart), as the
  owner's Paradex (Kodi's Artwork Downloader) did: the pictures already in the folder are kept, the missing ones
  come from fanart.tv, then TMDB, by the ids in the show's / movie's NFO, English first, then without text, the
  most liked; saved as poster.jpg / landscape.jpg / fanart.jpg (Paradex's names) on the share, so every box
  sees them.
- Home -> Paragon Paradex: download missing artwork (all, TV shows or movies), in the background with Kodi's
  background progress bar, then what it did. The master also runs it after its daily maintenance (quietly).
- pr7tv.json can hold "artwork": {"fanarttv_key", "tmdb_key", "fanart": false}; the keys default to Artwork
  Downloader's own.

## 0.0.55

- **Paragon TV's settings on the TV**: Home -> Paragon Add-ons (skin.paragon's window 1115) -> Configure opens
  Kodi's add-on settings dialog on Paragon TV's own settings.xml, all 12 categories, as Kodi 17 ran it: switches,
  choice lists, sliders, typed values (Kodi's keyboard), action buttons, settings shown / greyed out by others,
  OK / Cancel / Defaults. OK saves to the data folder's settings.xml and PR7-TV takes the changes at once.
- The action buttons PR7-TV already does: update / clean the video and music library, the three NFO renamers,
  push to satellites, test the master connection. The rest say they aren't in PR7-TV yet.
- **Paragon Home's Settings** (in its control panel) opens the same dialog on its own settings.
- Kodi's label markup ([COLOR], [B], [I], [CR]) is drawn in the settings.
- Paragon Add-ons: Paragon TV is always on (it's PR7-TV); Paradex and Sentry aren't here yet.

## 0.0.54

- **PR7-TV starts at -27 dB**, every launch (a restart, an update, the box starting): it started at 0 dB, full
  volume, where Kodi kept the last level. The day plan's volume steps still set it as before.

## 0.0.53

- **Paragon Home on the home screen opens Paragon Home's control panel**, its own menus unchanged (its default.py,
  as Kodi's RunAddOn(script.paragon.home) ran it, in a process of its own): devices, scenes, sequences, speed dial,
  phrases, reracks, device search. Its dialogs are drawn by PR7-TV and answered with the remote.
- **Kodi's on-screen keyboard** (skin.paragon's DialogKeyboard.xml, Kodi 17's English QWERTY layout, Shift /
  Caps Lock / Symbols, Backspace, Space, the cursor keys). A real keyboard types into it (+ and - too, rather than
  the volume); its Backspace deletes and Escape cancels. Numeric input uses it as well, for now.
- **Kodi's progress dialogs**: the modal one (skin.paragon's confirm window with its busy ring and percentage,
  Cancel or Back to cancel) and the background bar at the bottom right.
- Yes / no dialogs take a script's own Yes and No labels.
- Not yet: Paragon Home's Settings entry (Kodi's add-on settings dialog, coming with Paragon TV's settings).

## 0.0.52

- **A box installed over its LibreELEC keeps its SSH identity** (LibreELEC's /storage/.cache/ssh host keys), so
  the master and the PC still recognise it. A new one stopped the master's push to the two satellites
  installed so far ("REMOTE HOST IDENTIFICATION HAS CHANGED"); the boxes still on LibreELEC won't have that.
  A box copied from another that stays on keeps its own.

## 0.0.51

- **The master pushes its library list too.** Channels were already the same in every room (the master's push of
  its channels and their places, as Paragon TV did); now the master's Phase 5 push also sends its library list
  (library.json) and a PR7-TV satellite takes it within seconds, so Episodes, Add from library and the speed
  dial's shows list the same things everywhere. LibreELEC satellites get the file and ignore it.

## 0.0.50

- **Sound through the HDMI output the TV is on.** The master carried Kodi's "hdmi:CARD=PCH,DEV=1" from
  LibreELEC; on this system the TV's port has the card's first HDMI device, so DEV=1 opened and played to
  nothing. PR7-TV now reads which HDMI device has a screen on it from the sound card's own jack switches (the
  master has 9 ELD entries for its 5 HDMI devices, so those can't be counted) and uses it ahead of Kodi's when
  Kodi's has no screen on it.

## 0.0.49

- **A TV switched on after the box gets its picture.** A TV that was off, on another input or not answering
  when PR7-TV started left X with no screen and a black picture until a restart (the owner's master). PR7-TV
  now looks every 3 seconds, puts 1920x1080 at 60 Hz on the screen that has come, and fits its window to it,
  as Kodi took a TV whenever it came.

## 0.0.48

- **The installer keeps the box's own network address.** LibreELEC remembers every wired card it has seen; the
  owner's master had an old card's 192.168.1.87 saved ahead of its own card's 10.0.0.99, and the installer took
  the first. Now it takes this machine's own card's, else (copying from another box) the one on the address
  copied from, else the last one changed. That old entry is also where the spare's 192.168.1.87 and the CN60's
  192.168.1.254 router came from.

## 0.0.47

- **The volume keys**, which Paragon TV left to Kodi and PR7-TV hadn't taken over: a remote's volume up / down /
  mute buttons, + and - (and =), F10 / F9 / F8, on the home screen and over the television, whatever is up.
  As Kodi 17: 1/90 of the range a press (0.67 dB), unmuted by a volume key, nothing while the sound is passed
  through, and skin.paragon's volume bar ("PARAGON MASTER VOLUME", the level in dB, "Muted" at the bottom,
  "passed" when passed through) for a second after the last press.
- Paragon Home's volume buttons now step as Kodi's did (they went 2% a press) and raise the volume bar, and its
  Quiet / Louder levels keep their fractions (-39.3 dB is 34.5%, not 34%).

## 0.0.46

- The picture on computers without a graphics chip PR7-TV can use (Mesa's software drawing, as in the boot
  test's virtual machine): mpv draws it in one step. Its usual way came out black or all green at about one
  start in three. Real graphics chips are unchanged. The boot test now also checks the picture is in colour.

## 0.0.45

- **Paragon Home's lights, scenes, sequences and playback lighting on PR7-TV**, tested outside Kodi with Paragon
  Home's own code against a stand-in Govee light on its LAN port: on from the web remote, a scene (brightness),
  a sequence (off), and playback lighting (the playing scene when the television's picture starts, the stopped
  scene when it goes off). Every device driver uses only Python's standard library, so Kasa, Tuya, Broadlink,
  SwitchBot and the beacons need nothing more on the box.
- "Start Paragon TV" (the web remote's button, Paragon Home's RunScript(script.paragontv)) turns the television on.
- A music channel's song counts as audio, not video (Paragon Home's "what to react to" setting tells them apart,
  as Kodi did).
- Paragon Home finds Paragon TV's channel logos where LibreELEC kept them (the standalone box keeps that place).
- The spare-box setup takes `--with-lighting` to keep the master's playback lighting on, for trying it there.

## 0.0.44

- Trying Paragon Home on a box beside the master: `python -m pr7tv.system.paragonhome_setup MASTER` copies the
  master's Paragon Home (settings, devices, scenes, sequences, PIN; the master only read, its root password asked
  once), makes this box Paragon Home's own kind of satellite (the schedules and reracks stay on the master, its
  device lists followed), turns playback lighting off here, and restarts PR7-TV with Paragon Home.

## 0.0.43

- **Paragon Home runs on PR7-TV** (the master box): the owner's add-on (ARYEZ/script.paragon.home 2.82.0, its own
  code unchanged, pinned in pr7tv/paragonhome/PIN) in a process of its own, with stand-ins for Kodi's modules that
  ask PR7-TV what only the television knows and have it do what only it can. Its **web remote** (PIN, port 8778 as
  set) works as on Kodi; its **TV tab** drives PR7-TV: the arrow / select / back / info keys, channel up / down, a
  channel by number, play / pause, stop, volume up / down, quiet / louder, mute, the OSD (Playback) and codec
  (Video Info) buttons, and Reboot the box.
- PR7-TV publishes what Paragon TV did for it: the channel (PTV.Remote.Channel), the now-playing art
  (PTV.NowPlaying.Landscape), browsing (PTV.Browsing), and what's on every channel (webremote_now.json, every
  10 s: Paragon TV's WebRemoteSnapshot). Playback events reach Paragon Home's player (for its playback
  lighting).
- **Volume is Kodi's**: a percentage over 60 dB as Kodi maps it, turned into mpv's terms, so a preset's volume and
  Paragon Home's quiet / normal levels sound as they did on the boxes (mpv's percentage was taken as-is before).
- It starts on a standalone box when Paragon Home's settings are there (carried over from the box it ran on: the
  installer and the first setup now take .kodi/userdata/addon_data/script.paragon.home too), and is started
  again if it stops.

## 0.0.42

- The home screen shows no name under the PARAGON TV mark while Paragon TV is selected (the mark says it); every
  other item's name shows there as before.

## 0.0.41

- **The home screen** (skin.paragon's Home window, from ARYEZ/skin.paragon), up whenever the television is off,
  as Kodi's was when Paragon TV was closed: PTVL BG.png, the time and the date on the left, the selected menu
  item's name under the PARAGON TV mark, sliding in as the skin's does. Up / Down go round the menu: Settings,
  **Paragon TV** (starts the television, rejoining the programming), Paragon Home, Paragon Paradex, Paragon
  Add-ons, LibreELEC. Settings and LibreELEC open the box's settings in Kodi's select dialog: check for updates
  now, restart or shut down the box (asked first), about this box (version, name, address). Paragon Home,
  Paradex and Add-ons say they aren't in PR7-TV yet. It opens on Paragon TV each time the television goes off.

## 0.0.40

- **A box that starts up follows the day plan**: started while today's preset has the television off (the
  working day, overnight), PR7-TV starts with it off and comes on at the plan's next startup; started while the
  plan has it on, it comes on as before. Paragon TV's timer only acted as each phase's time came, so a box that
  started mid-day (a power cut, an update, a crash) came on and stayed on until the next phase
  (Scheduler.television_should_be_on: the latest startup / shutdown gone by today, else yesterday's last).

## 0.0.39

- **H.265 (HEVC) is never decoded** (the owner's rule: none of the boxes can): a file mpv finds is H.265 counts
  as one that won't play, so the channel moves on to its next item at once, whoever built the channels (a
  LibreELEC master's channel files too). And when PR7-TV reads the library (its channels, the speed dial's
  episodes), files whose NFO says H.265 (hevc / h265 / x265 / hev1 / hvc1), or with x265 / H.265 / HEVC in their
  name, are left out. The library file is read again once (version 3) to drop them.

## 0.0.38

- **Sound on the standalone box**: the sound output carried over from Kodi is tried before it's used; when this
  system's ALSA can't open it (the owner's first CN60: "Playback open error", no sound at all), the HDMI output a
  screen is on is used instead, then any other HDMI output, then mpv's own choice.

## 0.0.37

- A router saved in LibreELEC's settings that isn't on the box's own network (the owner's CN60: 10.0.0.95/24
  with 192.168.1.254) is taken as none: the setup asks for the router, the installer keeps the router's
  automatic address as well. With it, the box had no way to the internet for its updates.

## 0.0.36

- **The standalone box's screen is locked to 1920x1080 at 60 Hz** (the owner's choice; the TV's nearest rate to
  60 when it has no exact 60). X alone took a 4K TV's 3840x2160, too much for the owner's ASUS CN60 boxes.
  PR7-TV sets it as it starts (pr7tv.system.xstart), so installed boxes get it with their update.

## 0.0.35

- **NVIDIA cards draw**: the image has firmware-nvidia-graphics, the firmware the open NVIDIA driver (nouveau)
  needs on GTX 10xx and later (Debian 13 moved it out of firmware-misc-nonfree). The owner's spare box (GP104
  card, Intel HD 630 beside it) hung on a black screen without it. Video is decoded by the processor on such a
  card (nouveau has no hardware decoding for it).
- The network of a box copied from one whose fixed address has no way out (no gateway saved): the setup asks
  for the router's address (suggested: the network's .1), and without one keeps the router's automatic
  address as well, for the updates.
- lspci (pciutils) is in the image.

## 0.0.34

- **No channel to show = Paragon TV's error, not a black screen**: Kodi's OK dialog, "Error" / "Unable to
  populate channels. Please verify that you have scraped media in your library and that you have properly
  configured channels." (Overlay.validateChannels, string 30038). It stays up with the television off; Enter
  closes it, and Enter again tries to turn the television on.
- The image's boot test now also checks on the installed box what failed on the first real one: names are
  looked up (github.com), the update check works, SSH answers.

## 0.0.33

- **The standalone box can look names up** (github.com for its updates): /etc/resolv.conf points at
  systemd-resolved (set in the image and again at every boot), with public fallback servers when the network
  gives none, and a fixed address copied without DNS servers uses its gateway. The first real box's update
  failed with "Temporary failure in name resolution".

## 0.0.32

- **Copying from another box no longer takes its network address.** The first real standalone box, set up by
  copying from a box with a fixed address (10.0.0.37), took that address too: two boxes on one address. Now the
  first setup asks whether this box is replacing the other one (then its name and address, as when installing
  over the same box) or not: then it keeps its own name and asks for a free fixed address of its own (the old
  box's mask, gateway and DNS), or none for an automatic one.

## 0.0.31

- When the stick check fails, the installer reads the stick a second time, from the stick itself, and says
  which side is at fault: two different answers = this box reads wrong (its memory or USB); the same wrong
  answer twice = the stick holds a different copy (both shown, against PR7-TV's own). The first real box
  failed the check with two sticks on different ports while the ISO on GitHub checks out (its squashfs hashes
  to the value in its own sha256sum.txt).
- The stick's boot menu has a memory test (memtest86+, under Utilities).

## 0.0.30

- **The installer checks the USB stick before it erases anything**: the stick's system file is read in full and
  checked against the ISO's own sha256 list. On the first real box a stick gave "xz uncompress failed" half-way
  through the copy, with the disk already wiped; now a damaged stick stops the install with nothing changed
  ("write the ISO to the stick again").
- If a step fails after the disk was erased, the installer goes back to its first screen instead of ending, and
  says that Paragon TV taken from the box is still in memory: another try puts it back.

## 0.0.29

- PR7-TV sizes its window to the screen itself: with no window manager (the standalone box) Qt's "full
  screen" alone left a 160x160 window.
- The stick's boot menu starts PR7-TV after 5 seconds and shows Paragon TV's logo, not Debian's picture.
- On software OpenGL (Mesa's llvmpipe: virtual machines, a box without a working graphics driver) mpv draws
  through an 8-bit picture: its default 16-bit one came out black on every other start. Real graphics chips
  keep mpv's default.
- The standalone box: PR7-TV starts once the boot splash has gone (it could wait for tty1 for good), and the
  boot test now passes with BIOS and UEFI: installed over the stand-in LibreELEC box, PR7-TV plays its channel
  full screen.

## 0.0.28

- **The standalone image** (live/, built by CI with Debian's live-build, as PR7-OS is): Debian 13 with no
  desktop, X alone and PR7-TV full screen, started at boot as Kodi is on LibreELEC (root, restarted if it ever
  stops), Paragon TV's "NOW LOADING" picture as the boot splash. The USB stick's first screen offers to install
  PR7-TV on the box or to run it from the stick.
- **The installer keeps the box's Paragon TV**: from a LibreELEC disk (its STORAGE partition) it takes Paragon
  TV's data folder, the logos, skin.paragon's font and genre pictures, root's SSH keys, the box's name, time zone,
  fixed address (connman) and Kodi's sound output into memory, erases the disk (GPT: BIOS boot, EFI, system:
  starts with UEFI or BIOS), copies the system on and puts it all back at the same places. A box without
  Paragon TV asks for another box to copy it from over SSH on its first start.
- The box looks like a LibreELEC box from outside (/storage, Paragon TV's paths, root over SSH), so masters and
  satellites of either kind work together during the move. The shares the channels play from are found in the
  channel files and mounted at /mnt/pr7tv (read-write: the master's NFO renamers rename on the server).
- **Updates**: every version on main is published as a release (the code and pr7tv-update.json). Each box checks
  daily, gets a new version ready beside the running one, and switches when the television is off (PR7-TV ends
  with code 75 and comes back off); three quick failures in a row go back to the version before.
- Sound: ALSA straight to the output Kodi used (carried over), else the HDMI output a screen is on (mpv's
  --audio-device; new options `--audio-device`, `--start-off`, `--restart-when`).
- **The push no longer uses rsync, ever.** Paragon TV's rsync line (`rsync -az --delete <data>/cache/
  root@SAT:<data>/`) copies the cache's contents into the satellite's data folder and deletes everything else
  there (settings.xml, settings2.xml, the cache folder). The LibreELEC masters have no rsync and always took
  the scp route, which works; a Debian master would have rsync. PR7-TV now always takes the scp route.
- CI installs the image over a stand-in LibreELEC box in QEMU, starts the installed box with BIOS and UEFI and
  checks PR7-TV plays its channel there (tools/boot_test.py; screenshots on the ci-boot-screens branch).

## 0.0.27

- **Master and satellites.** The master's Phase 5 push, as Paragon TV's ptv_push_to_satellites.py: to each
  satellite (SlaveIP1-5, with EnableMasterPush) over SSH as root, settings2.xml, the excluded genres, the
  channel files (rsync --delete, or scp) and the logos, with its toasts ("Pushing to 2 satellite(s)", "Push
  Complete: Updated 2 satellite(s)" / "Push Failed"). It runs in the background, as Paragon TV's RunScript did.
- A satellite (SatelliteMode) reads the master's settings over SSH to follow today's master preset, as
  Paragon TV did (retrying in 10 minutes when the master doesn't answer).
- The other boxes' places default to Paragon TV's LibreELEC ones, so a PR7-TV master can push to today's
  satellites; pr7tv.json can name others for PR7-TV boxes ("satellites": {"data", "logos"}, "master":
  {"settings"}).
- The settings are read afresh each time the television comes on, as each Paragon TV start did (a
  satellite's settings2.xml is replaced by the push while it's off).
- Not ported: Paragon TV's "Satellite Alignment" (copying the whole add-on and skin to the satellites by hand),
  which is about installing Paragon TV rather than the day's channels.

## 0.0.26

- **The NFO renamers in the morning maintenance** (the master's presets, as in Paragon TV): Paragon TV's own
  nfo_renamer_bumpers / _movies / _television, unchanged (a test pins them to the owner's Paragon TV
  2.5.55), run the way Kodi ran them, on the master's mount of the share their setting names
  (NFOBumpersPath / NFOMoviesPath / NFOTelevisionPath), before the library is read. The same toasts:
  "Renaming TV Show files...", then "NFO Renamer: TV Shows complete" (or "failed"), and "TV Shows Renamed" in
  "Maintenance completed". The master's mounts must be writable; a try-out's are read-only, so nothing on
  the server changes from a PC.
- Kodi ran them on Python 2; here they run on Python 3. They read and write the same names for ordinary
  (UTF-8) file names; worth a look at the first real morning's log on the master.

## 0.0.25

- **The day plan, as Paragon TV's preset timer shows it**: each phase's toast ("Phase 2: Maintenance - Alpha",
  "Phase 3: First Startup - Alpha", "Final startup complete: ..."), and maintenance's own in its order
  ("Updating video library...", "Cleaning video library...", "Channel reset scheduled for next startup",
  "Maintenance completed: ..."). Toasts now wait their turn, as Kodi's do.
- **Maintenance runs in the background**: the screen stays alive while the shares are read; the phases
  after it wait for it (a First Startup it ran past starts as soon as it's done, as in Paragon TV).
- Video and music are read separately, as Kodi's two library updates were.
- The NFO renamers are next (the owner uses them); the organizer and config reloader aren't part of the
  owner's maintenance and stay out.
- Try-out: PR7TV_SCHEDULE=1 runs today's preset on the computer (on its copy of the data).

## 0.0.24

- **Playback** (the sidebar's fifth row): the Paragon skin's "playback settings" panel with Video and Audio,
  and Kodi's two settings pages behind them, with the settings the owner uses, as Kodi shows them:
  - Video settings: **Zoom amount** (Kodi's slider pop-up), **Set as default for all media**.
  - Audio and subtitle settings: **Volume amplification** (slid in place, 0-60 dB), **Audio offset** (the
    pop-up: "Delayed by" / "Ahead by"), **Audio stream** (a list of the file's streams), **Allow
    passthrough**, **Enable subtitles**, **Set as default for all media**.
  - As in Kodi, a file's settings are remembered for that file and come back when it plays again; "Set as
    default for all media" (after a yes / no) makes the current ones everyone's. Kept in the data folder's
    video_settings.json. Changes apply at once.
  - Not ported: the panel's play / pause / skip buttons and Kodi's other settings (the owner doesn't use them).
- The file browser's Save button had a QML warning (a property named like Qt's own); renamed.

## 0.0.23

- **On Demand** (the sidebar's fourth row): Kodi's file browser as the Paragon skin draws it, over the video
  shares (each share PR7-TV mounts is a source: PR7-TV has no sources.xml). Folders first, then the video
  files (.avi .flv .mkv .mp4 .strm .ts), "..", Enter opens or picks, Backspace goes up, Esc closes; Down off
  the list or Left reaches Save / Cancel. A picked file plays as Special Programming (X or its end: back to
  live).
- The browser's picture is the playing show's genre picture from the Paragon skin, which the try-out now
  copies from the box (58 MB, kept out of this repository) when run with PR7TV_BOX; else the Paragon picture.
  A re-copy from the box keeps the library PR7-TV already read.

## 0.0.22

- **No favorite pop-up for the channel you're watching** (the owner's choice). It isn't counted as shown
  either, so switching to another channel before the show starts still brings it up.
- Fixed (from 0.0.21): a show taken off the favorites could still pop up until the next minute's scan.

## 0.0.21

- **A favorite show's pop-up comes 60 seconds before it starts**, on the second (the owner's choice). Paragon
  TV used the "Notification Time" setting (5 minutes) and only checked once a minute, so it could come up to a
  minute late; that setting isn't used now.

## 0.0.20

- **Favorites** (the sidebar's third row), the parts the owner uses:
  - **The pop-up**: with favorites, PR7-TV looks over every channel's next 30 minutes every minute (from 10 s
    after the television comes on, as Paragon TV: only if there were favorites then) and shows Paragon TV's
    "Favorite show alert" for 15 s when one starts within the notice time (FavoriteShowAdvance, 5 min),
    once per cooldown (FavoriteShowsCooldown, 30 min). Enter jumps to its channel, Back dismisses it. Each
    look writes favorite_shows_schedule.txt, as Paragon TV did.
  - **Manage Favorite Shows**: Add Show from Library (Kodi's multiselect: tick shows, Right to OK), remove a
    show or Clear All (a yes / no first).
  - **View Upcoming Airings**: the favorites of the next 30 minutes; one picked offers to switch to its channel.
  - Kept from Paragon TV: unticking shows in "Add Show from Library" without ticking a new one isn't saved
    (it only saves when a show is added), and ticked rows look the same as the others (the skin draws them
    so). "Add Show Manually" (typing a name) isn't ported.
- **Kodi's yes / no and OK dialogs**, as the Paragon skin draws them; the speed dial's "No Shows" uses the
  real OK dialog now.

## 0.0.19

- **Video Info** (the sidebar's last row): Paragon TV's window over the picture, with what's playing's
  landscape picture and its badges: resolution (Blu-ray for 1080...), audio codec, audio channels (5.1...),
  video codec, picked as Paragon TV picked them. An arrow, Enter or Back closes it.
- The music screen's background is looked for as Paragon TV does: the artist's folder (above the album's)
  first, then the album's, fanart.jpg or fanart.png. It took the album's first and only .jpg.

## 0.0.18

- **Special Programming.** Picking an episode in a show's episode list plays it in place of the channel
  ("Special Programming"). When it ends, or on X (Stop), "Returning to live programming...already in
  progress" and a second later the channel, where it would be now had it played on (Paragon TV's "return to
  live position"). Only that way back, as the owner uses it: Paragon TV's other three and "ask each time"
  aren't ported.
- As in Paragon TV, changing channel during Special Programming leaves it "on": X later goes back to the
  channel it started from, live. X with no Special Programming turns the television off (Paragon TV's Stop).

## 0.0.17

- The first library read (no library saved yet) reads the TV and film shares first and saves them, then the
  music: the shows are there for the speed dial without waiting for every song's tags. The terminal says
  which share it's reading ("library: reading /mnt/...") and "library: N items" after each part.
- A library saved by an older PR7-TV is read again (it had show titles from the episode NFOs, not
  tvshow.nfo), so a try-out picks up 0.0.16's show titles without deleting anything.

## 0.0.16

- **A show's seasons and episodes.** A speed dial show slot (or "Play Show" in its menu) opens Paragon TV's
  season list: the show's name, its picture on the right, "Season 2 ... (13 episodes)". Enter opens the
  season's episodes: year and "01. TITLE", with the focused one's thumbnail and plot on the right. Back goes
  back a step. Picking an episode says Special Programming isn't in PR7-TV yet (next).
- They come from the library (your NFO files): the show folder's landscape or fanart, an episode's
  "-thumb.jpg", the year from the NFO's aired date.
- With no library saved yet (as in a try-out), PR7-TV reads it from the shares in the background once it's
  on; the terminal says "library: N items" when it's done. Until then the shows list is empty.
- An episode's show title is its show's (the <title> in tvshow.nfo), as in Kodi's library; the episode
  NFO's own <showtitle> only counts when the show has no tvshow.nfo.

## 0.0.15

- **Kodi's select dialog**, as the Paragon skin draws it (its background, the heading, the list with the lit
  row, three rows to a page and going round), fading in and out as in Kodi.
- **The speed dial is complete but for the episode list**: Enter on an empty slot assigns it (a channel: the
  current one or one from the list; a show: from the library's shows), the slot menu (Enter with "Show Menu"
  as the default action, or a long press: C / Menu) jumps, changes or removes. Changes are saved to the
  data folder's speeddial.json and settings, as Paragon TV saves them.
- The number keys 1-4 go by the speed dial as Paragon TV's did (speeddial.json first), see changes made in
  the speed dial at once, and show Paragon TV's "Speed Dial N / Channel X" notification.

## 0.0.14

- **The sidebar.** C, M, S or the Menu key (or Left while the info is up) slides in Paragon TV's sidebar:
  the time at the top, the time left of what's playing at the bottom, the menu with the focused row lit.
  Up / Down go round, Enter picks, Back or Right closes; what you picked happens once it has slid out.
  Working: **EPG Guide**, **Speed Dial**, **Silence** (mute, "Muted" / "Unmuted") and **Blackout** (a black
  screen over the picture, "Blackout Activated" / "Deactivated"). Favorites, On Demand, Playback, Paragon Home
  and Video Info say they aren't in PR7-TV yet.
- **The speed dial.** Three show slots and four channel slots with their pictures (a channel's landscape
  logo, a show's landscape / fanart / banner) and Paragon TV's frames on the focused slot; arrows move as in
  Paragon TV, Enter on a channel slot jumps there (Direct Jump). It opens on the slot it was closed on, as
  Kodi does. Assignments come from the box's speeddial.json and settings. Not yet: a show slot's episode
  list, assigning a slot and the slot menu (they need Kodi's select dialog, next).
- G no longer opens the guide: the sidebar does, as in Paragon TV.

## 0.0.13

- **Crisp text.** On a graphics card Qt Quick draws text from "distance fields" by default, which rounded
  off Bebas Neue's corners at the screens' sizes and made the letters look hand-drawn (the software
  renderer the screenshots and tests use didn't show it). Labels now draw their glyphs as outlines
  (`Text.CurveRendering`), sharp like Kodi's FreeType text; placement is unchanged.
- The font loads with a check: if Qt can't read the box's Bebas Neue as Bebas Neue, the bundled one is used
  (before, the screens asked for "Bebas Neue" by name and Qt quietly drew another font). The terminal
  says which file: `font: .../BebasNeue.ttf (Bebas Neue)`.

## 0.0.12

- **Checked against the boxes.** Kodi screenshots and a photo from a box showed two things the window files
  alone don't say, now followed:
  - **The Paragon skin's defaults**: Kodi fills in what a control leaves out from the skin's
    `<default type="...">` (for a label: height 30, centred, FontSize_30, colour 77white). So the pause
    screen's "Channel N" and "Paused" (no height in the window) are 30 tall and sit on their lines instead
    of overlapping, the guide's show title and episode line are centred in their rows, "Coming up" and the
    notification's heading and message are centred too. The info bar's texts stay away (their empty
    `<font/>` still wins over the skin's font).
  - **Line spacing in text boxes** (the guide's plot) is FreeType's line height, not the cell: 42 px on the
    boxes; and only whole lines show (four in the guide).
- The pause screen shows the channel number after "Channel", as the box does.
- Measured on the box and kept in the tests (numbers only): the guide's labels land within a pixel of the
  box; the pause screen's two within 2.5 px.

## 0.0.11

- **Text exactly where Paragon TV draws it**, from its window files and Kodi 17's own rules rather than by eye:
  - every label's rectangle as Kodi works it out (a right-aligned `posx` is the right edge, a missing width
    or height reaches the end of its group, positions ending in "r" count from the group's far edge),
    checked against the window files by a test (tests/test_qml_layout.py, tests/kodi_layout.py);
  - text placed on Kodi's baseline: a line's top plus the font's ascender (the larger of its outline box and
    its ascender, rounded outwards), centred by Kodi's "cell" height; checked in pixels;
  - each label's own alignment, colour and shadow from the XML (Kodi draws no shadow unless one is given).
- Fixed by that: the channel number sits 51 px further right (its group is shifted left and stretches past
  the edge); the info bar shows no status / title / episode / plot (those labels have an empty font in
  Paragon TV's window, so Kodi never draws them); "Coming up" is top-aligned; the pause screen's "Paused"
  and "Channel N" are centred in what's left of the screen below them, as Kodi does (they overlap, as the
  window file has it); the info bar's logo is stretched (no aspect ratio in the XML).
- **The boxes' font**: the Paragon skin's Bebas Neue 1.002, which the boxes draw with, is used when it's in
  the data folder (DATA/fonts/BebasNeue.ttf; the try-out script copies it from the box). Its licence doesn't
  allow passing it on, so PR7-TV's own Bebas Neue 2.000 (OFL) is used otherwise.

## 0.0.10

- **A share that can't be read keeps its shows.** If the server or a share is away when the library is
  scanned (maintenance), what the library had from it is kept instead of dropped, so the morning rebuild
  still puts those shows in their channels: they're skipped while the share is away and play again when it's
  back. In Paragon TV, Kodi's Clean Library dropped such shows and their channels stayed empty until a rescan
  and rebuild. A share that went away partway through keeps what couldn't be read; a share that reads fine is
  taken as it is, so deleted or moved shows still go.

## 0.0.9

- **Video: mpv**, the choice from the video test on the PR7-OS PC (faster picture after a channel change,
  less black between shows, always starting at the right moment). `ui/video.py`: the engine's player on mpv
  (files from where the shares are mounted, the next show when one ends, pause, volume, a file that can't play
  skipped as Paragon TV skipped it; no sound device = silent, not "dead", as Kodi), and mpv's picture drawn
  under the overlay and guide. `python -m pr7tv` plays video unless `--no-video` (or mpv isn't installed);
  `--no-schedule` leaves the day plan off.
- **Try it on a computer**: `tools/try_pr7tv.sh` (one line, like the video test) copies a box's Paragon TV data
  and logos, mounts the shares its channels use and starts PR7-TV with that box's channels.
- requirements: python-mpv (needs libmpv2).
- Fixed: on a computer with a normal language setting PR7-TV crashed at start ("Non-C locale detected"):
  python-mpv sets the number format libmpv needs when imported, and Qt set the system's back. Now set
  when the player is made (numbers only).

## 0.0.8

- **The guide (EPG)** (`ui/guide.py`, `qml/Guide.qml`): Paragon TV's EPGWindow and its window. Five channels (the
  one being watched in the middle) by an hour and a half from the half hour, each show a button as wide as its
  time (short leftovers and, with Hide Clips, short items left out), paused channels as one button, music
  channels as 3-hour blocks named by their tagline; up / down / left / right as Paragon TV moves (paging by a
  channel or half an hour); the selected show's title, episode (or a movie's tagline from its NFO), plot and
  art (the show folder's landscape / fanart / ..., else the channel's logo); Select tunes to a show that's on
  (moving the channel to it) or shows "Tune in at 9:30 PM for ..." for a later one, and does nothing within
  2 s of the last Select. The date, clock, half-hour times and the "now" bar as Paragon TV draws them.
  Checked against Paragon TV's own EPGWindow on 150 generated line-ups with random key presses: every button's
  place, width and label, the focus, the times, the channel column and the info after every key, and what Select
  did. G opens it for now; in Paragon TV it opens from the sidebar, which is next.
- **Notifications** as the Paragon skin draws them (`qml/Notification.qml`), 7 s.
- **Font sizes**: Kodi sizes the skin's fonts for the skin (720p), not the window, so FontSize_N is 1.5 x N in
  Paragon TV's 1920x1080 windows. The overlay drew them at N; now at 1.5 x N, like the guide (`KodiLabel.qml`).
- **The skin's art**: Kodi looks in the skin's media before the add-on's, so where the Paragon skin has an image
  of the same name the boxes show the skin's. Now the same: the EPG, music, sidebar, speed dial and loading
  backgrounds and the default fanart, and the pause screen's "CHANNEL PAUSED BG.png" (thought missing: it's the
  skin's).

## 0.0.7

- **The first screen: the TV overlay** (`pr7tv/ui`), Paragon TV's TVOverlay window in Qt Quick, at its 1920x1080
  places, with its own backgrounds and Bebas Neue: the channel number and the info bar (Now Playing / Coming Up
  / Already Seen, show, episode, plot, the channel's logo), the faint channel bug, "Coming up next" (90 to 8 s
  before an item ends, 8 s, once, with the show's art), the pause screen and the music screen (artist fanart,
  time left, title, artist). What shows when is in `ui/state.py` (no Qt), as Paragon TV's Overlay decided it.
- **`python -m pr7tv --data FOLDER`** runs it: the station, the overlay and Paragon TV's keys (up / down, numbers,
  Select, I, right, P / space to pause, Esc). Until the video engine is chosen a stand-in keeps the channels
  moving in time with no picture.
- `tools/screenshots.py` draws the screens to PNGs.
- The artwork is Paragon TV's (`pr7tv/ui/media`); Bebas Neue is the family's copy (SIL OFL, `ui/fonts`).

## 0.0.6

- **The line-up** (`lineup.py`): start-up as Paragon TV's setupList / setupChannel: each channel loaded with its
  time played or rebuilt (changed, Force Channel Reset, the reset settings Automatic to Every Time, thread mode,
  satellites), what's more than 12 hours behind cut from channels that played over two days, then the start
  modes. Settings are written back in Paragon TV's own format. Checked against Paragon TV's own start-up on
  250 generated set-ups.
- **The television** (`tv.py`): channels stay live (each moves on by the time since it was last seen), channel
  up / down skipping hidden channels, typed numbers and speed dial, the two-second lock after a change, the next
  item when one ends, dead items skipped (three, then off), and every channel's time saved when it goes off.
  The video engine plugs in behind a small Player interface.
- **The station** (`station.py`): library (kept in library.json, scanned again at maintenance), line-up,
  television and day plan together; the scheduler's steps carried out without restarting or killing anything.
  Tuning is direct: the scheduler doesn't type digits, so a speed dial key can't get in the way (in Paragon TV a
  start channel beginning with a speed dial digit, like 19 with 1 -> 5, ends on the speed dial's channel).

## 0.0.5

- **The video test** (`tools/video_test.sh`, `tools/video_test.py`), to choose the engine on a real box booted
  from a PR7-OS / Debian 13 live stick: one command installs what it needs in the live session, mounts the
  server's shares read-only and plays the same files with Qt Multimedia and with mpv, full screen. It measures
  channel changes (picture after, starting at the right moment), playing (frames, drops, CPU, hardware decoding,
  codecs), the gap to the next show, and optionally a long run of random changes, and writes a report to send.

## 0.0.4

- **Songs** from their tags for the music channels (`music.py`, mutagen): title, genres, artist, album, track
  and the length in whole seconds, as Kodi read them; the owner's own MP3 gives the line on the box,
  "218,This Calling////".
- **The scheduler** (`schedule.py`): Paragon TV's presets, Alpha to Zeta, with its fixed times, weekday choice,
  satellites following the master's preset (asked again every 10 minutes while the master can't be reached),
  and its ten phases: overnight shutdown, maintenance, startups (with the channel and volume, no tuning while a
  rebuild was asked for), shutdowns, the push. Maintenance holds everything back until it's done, then First
  Startup runs at once if its time went by, as Paragon TV's timer did. It only says what's due: carrying the
  steps out (without restarting or killing anything) is the app's job.
- Tests: Paragon TV's own preset timer and the scheduler tick through the same simulated days (60 generated
  set-ups, three days each, every 10 s) and must do the same steps at the same moments.

## 0.0.3

- **Rules and global rules** (`pr7tv/engine/rules.py`), the ones the owner's boxes use: Interleave Another
  Channel (the bumper after every episode), Plot Keyword Filter (the holiday episodes kept off the everyday
  channels) and Don't Play This Channel (channel 1, the hidden bumper channel). A channel's own rules, then the
  global ones, with Paragon TV's options, types and excluded channels. A channel using a rule not ported yet
  says so instead of being built differently.
- **Smart-playlist channels** (type 0, `pr7tv/engine/xsp.py`): the Halloween, Thanksgiving and Christmas
  channels' plot searches, shuffled when the playlist says random.
- Every Paragon TV default setting (`defaults.py`, checked against its settings.xml).
- Tests: channels 1, N and a holiday channel built together, with rules, against Paragon TV's own builder;
  rule loading against Paragon TV's own loader (400 generated set-ups).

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
