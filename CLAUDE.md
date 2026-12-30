# Paragon PR7-TV: notes for Claude

**Paragon PR7-TV** is Paragon TV (the owner's Kodi 17.6 add-on, `ARYEZ/script.paragontv`, PseudoTV-style
channels) rebuilt outside Kodi as a Paragon PR7 family app. The owner's goal: **it works exactly the same as
Paragon TV**, without Kodi. The owner writes Python; explain the why of changes.

## Decisions (the owner's)

- **Python + PySide6**, like every family app (PR7-OS ships one venv at /opt/paragon/venv; Debian 13's Python
  3.13). Not Rust.
- **Two ways to install, one code base**: standalone (a minimal Debian 13 image that boots straight into PR7-TV
  full screen, LibreELEC-style; built in this repository, borrowing PR7-OS's live-build and look tools) and as a
  PR7-OS app (menu entry, optional "TV" session at the login screen). So: **nothing may depend on KDE Plasma**;
  only Python, Qt and the video engine. Settings, channels and history live in the same places either way.
- Runs on the owner's boxes (Alpha ... Epsilon, today on LibreELEC + Kodi 17.6, VAAPI video, media over NFS
  from 10.0.0.39). Master / satellite roles carry over.
- **The standalone box** (2026-12-06): installed from a USB stick over the box's disk (LibreELEC-style), keeping
  the Paragon TV that was on it ("copy from the old box"; a box without it copies from another box over SSH at
  first start); **updates itself daily from the GitHub releases**.

## How it's built

- `pr7tv/engine/` (no Qt): the channel engine, ported from Paragon TV's ChannelList / Channel / Playlist /
  EpisodeHistory.
  - `playlist.py`: channel_N.m3u, parsed exactly as Paragon TV's Playlist.load (split on "\n" only, header
    anywhere, float durations, at most 16385 items).
  - `channel.py`: start modes (Resume / Real Time / Random) and the walk to the saved offset.
  - `library.py`: `LibraryItem` (the fields Paragon TV asked Kodi for; `label` as genre listings gave it,
    `title` plain) and `Library.select` (a genre's items in random order, at most N: Kodi's smart playlist).
  - `music.py`: songs from their tags (mutagen, easy tags; length in whole seconds, as Kodi: the owner's
    218.53 s MP3 is "218,This Calling////" in the real channel 95; no title -> file name).
  - `nfo.py`: the library from NFOs (episodedetails / movie / movie.nfo; tvshow.nfo genres for episodes),
    `Mount(local, recorded)` so files keep Paragon TV's addresses (history and satellites key on them).
  - `entries.py`: an item as an entry "<seconds>,<a>//<b>//<c>\n<file>"; the first part is the group (show).
  - `distribution.py`: smart distribution, spacing, statistics, Show Cap Editor caps.
  - `history.py`: episode history, same JSON files as Paragon TV.
  - `config.py`: Paragon TV's settings2.xml / settings.xml as Paragon TV reads them (ADDON_ONLY: the ones it
    read from settings.xml alone).
  - `rules.py`: channel + global rules (5 hidden, 6 interleave from a source channel, 26 plot filter);
    other ids raise UnportedRule. `xsp.py`: type 0 smart playlists (plot/title/genre/tvshow/filename/path,
    contains/is/..., match all/one, order random or none, limit). `defaults.py`: every Paragon TV default.
  - `schedule.py`: Paragon TV's preset timer (ptv_preset_timer.py): PRESETS order = the weekday setting's
    values 1-10, fixed ANCHORS / OFFSETS / INITIAL_SHUTDOWN (not read from settings), satellites follow the
    master's preset (MASTER_TO_SATELLITE; master_preset() raising OSError = retry in 10 min, else cached for
    the day), +-30 s window once a day, maintenance blocks due() until maintenance_done() (First Startup
    caught up then), rebuild_pending: set by maintenance with ForceReset, taken by First Startup (no tuning),
    cleared at First Wake. Steps only; the app carries them out. Shutdown actions 0 / 1 were the same key
    presses in Paragon TV: both mean stop the TV.
  - `lineup.py`: ChannelList.setupList / setupChannel / clearPlaylistHistory / readConfig (ForceChannelReset
    -> Channel_N_changed for all, then "False" in settings.xml, then "false" after a foreground build).
  - `tv.py`: Overlay's live-channel model (setChannel catch-up by now - lastAccessTime, outgoing channel saved,
    paused / always-pause), fixChannel, channelUp/Down, number keys + speed dial (keys 1-4 from
    SpeedDialChannelN; jumps only with nothing typed), 2 s lock after a change, 5 s label, next item on end
    (Kodi's RepeatAll), what_to_do_with_nothing_playing, end()'s saved times. `Player` = the engine interface.
    `tune()` = direct (the scheduler); Paragon TV's preset timer typed digits, so with speed dial 1-4 set a start
    channel like 19 landed on the speed dial's channel (told the owner).
  - `station.py`: data folder (Paragon TV layout + pr7tv.json mounts + library.json), turn_on / turn_off
    (no off while busy = 2.5.55), tick() -> Scheduler steps -> do(): maintenance (scan, ForceReset; renamers /
    organizer / reloader not ported), startup (on, tune, volume, phase 5 clears the flag), push (not ported).
    scan(): a mount that can't be listed or is empty (not mounted) keeps the items the library had under its
    recorded prefix; read errors mid-scan (os.walk onerror, NFO / song files that can't be opened: nfo.scan /
    scan_music `errors`) = found + the old items not found; a clean read replaces. The owner's choice, after
    Kodi's Clean Library (on in every preset, shared MySQL library) emptied channels 44 and 70-77 (BUMPERS share).
  - `builder.py`: channels end to end in the order asked, writes <data>/cache/channel_N.m3u, `hidden`.
- Not yet: the other rules (1 rename, 2 no show, 4 / 11 watched,
  12 play in order, 17 limit duration; none used on the owner's boxes), mixed playlists, append, carrying out the
  scheduler's steps (maintenance's renamers / library scans / rebuild, the push, TV on / off, volume), satellites, web remote, the rest of the screens
  (the sidebar's Paragon Home, Playback's transport buttons and other Kodi settings, Kodi's keyboard (Favorites' Add Show Manually); the overlay, guide, sidebar, speed dial and Kodi's select dialog are done), CEC input, the images. Kodi's
  zip:// items (songs inside zip files, a few in channel 95) don't play in mpv yet: they die and are skipped.

## The screens (pr7tv/ui)

- Qt Quick, drawn at Paragon TV's 1920x1080 coordinates (its window XMLs in script.paragontv
  resources/skins/default/1080i, copies in tests/reference) and scaled (`qml/Main.qml`). **Positions come from
  the XML by Kodi's rules** (tests/kodi_layout.py ports CGUIControlFactory::GetDimensions / Create: a
  right-aligned label's <posx> is its right edge; no width / height = to the end of the parent group; "r" =
  from the parent's far edge, and a group with no width reaches past the screen edge if it's shifted left;
  an empty <font/> = no font = Kodi draws nothing). tests/test_qml_layout.py checks every KodiLabel against
  the window files. **The Paragon skin's defaults apply first** (skin.paragon 720p/defaults.xml, appended to
  each control by CGUIIncludes; the first tag of a name wins, so an empty <font/> still means no font):
  a label with no height / aligny / font / textcolor gets 30 / center / FontSize_30 / 77white
  (kodi_layout.SKIN_DEFAULTS). Checked against the owner's Kodi screenshots (Epsilon, 2026-12-06): the
  guide's labels within 1 px, the pause screen's 1-2.5 px (unexplained; maybe the box's skin differs).
  Text box lines step by FreeType's line height (hhea ascender - descender + line gap, rounded: 42 px for
  the plot on the boxes), whole lines only. `KodiLabel.qml` puts text on Kodi's baseline (GUILabel / GUIFontTTF: cell ascender =
  max(bbox yMax, ascender), descender = min(bbox yMin, descender), rounded outwards at the pixel size; top:
  baseline = top + ascender; center: + (height - cell) / 2; textbox lines a cell apart) using the font
  file's numbers (`ui/fonts.py`, context property kodiFont); default aligny top, no shadow (Kodi's).
- The boxes' font is skin.paragon's Bebas Neue 1.002 (2010, "may not redistribute": **never commit it**);
  DATA/fonts/BebasNeue.ttf is used when present (try_pr7tv.sh copies it from the box), else the bundled
  2.000 (OFL). Their metrics differ (ascender 1060 vs 912). Fonts: every FontSize_N in skin.paragon's Font.xml (720p) is Bebas Neue at N px **of the
  skin's 720p**: Kodi makes fonts for the skin's resolution and doesn't scale them at render time
  (GUIFontManager::RescaleFontSizeAndAspect), so in a 1080i window FontSize_N is 1.5 x N (`KodiLabel.qml`:
  `font: N`). A skin window (DialogNotification.xml, 720p) is drawn at 1280x720 scaled up instead.
- Art: `ui/media`. Kodi finds a texture in the skin (skin.paragon media / Textures.xbt) before the add-on's
  media (TextureManager: skin paths first, the add-on's media path added after), so a name both have is the
  **skin's** copy (EPG / MUSIC VIZ / SIDEBAR / SPEED DIAL / LOADING BG, fanart.jpg, CHANNEL PAUSED BG.png).
- `ui/state.py` (no Qt) decides what shows when (Overlay's showChannelLabel / showInfo / setShowInfo /
  updateChannelBug / notificationAction / showComingUpOverlay); `qml/Overlay.qml` draws `view`.
- The info bar's 502-505 (status, title, episode, plot) have an empty <font/>: Kodi draws nothing for them,
  so neither does PR7-TV (ScreenState still works them out). A typed number is shown as typed (Paragon TV's
  showInfo wrote the current channel over it). The pause screen's labels have no height, so Kodi centres
  them by the skin's default height 30 (no overlap; the box's photo confirmed it, with the channel number). resources/images/Default.png is named by Paragon TV but doesn't exist:
  nothing is drawn there, as on the boxes.
- `ui/guide.py` (no Qt): EPGWindow. Cells are kept as Paragon TV's pixels and their times read back from x /
  width, exactly as it did, so moving lands on the same cells. Its music test also asked for channel type 12
  but read it from settings.xml (EPGWindow's module ADDON_SETTINGS is xbmcaddon.Addon), where types never are:
  kept (only the name keywords decide). Logos: with ShowEpgLogo on, every row's logo image gets a file name
  (the _c.png or the missing Default.png), and the XML shows the channel name only when the image has no file
  name: a channel without a logo shows neither (as on the boxes). Select: ignored within 2 s of the last
  (lastActionTime, set when the window was made); "tune" = Overlay's showEPG -> setChannel(newChannel), even for
  the same channel. Opened from the sidebar. Tests: tests/test_guide.py against
  tests/reference_epg.py (EPGWindow with stand-in window / buttons / player; its slow-info timer runs at once).
- `ui/sidebar.py` (no Qt): SidebarWindow. The menu's words are drawn in SIDEBAR BG.png; only the focused row
  is drawn (ptvButtonFocus + black FontSize_38; the other rows' and 6002-6004's labels have an empty <font/>).
  Up / Down wrap (no <onup> / <ondown>: CGUIBaseContainer::OnUp wraps), Select picks, Back / Right close; first
  row on every open (populateMenu). Slides 0.3 s; the chosen action runs once it has slid out (doModal returns
  after WindowClose): App.after_sidebar, keys swallowed meanwhile. Opened by C / M / S / Menu (Paragon TV:
  actions 117 context menu, 109, 83 / 115) and Left while the info is up. Silence = Kodi's Mute (mpv mute),
  Blackout = black over the overlay (dialogs and notifications above it), each with Paragon TV's 2 s
  notification. System.Time as a 12-hour region (assumed the boxes'), TimeRemaining(hh:mm:ss).
- `ui/speeddial.py` (no Qt): SpeedDialWindow. Assignments: speeddial.json, the settings when it's missing or
  empty, then the settings win where set (the window's own read). Pictures: logos "<name>_landscape.png" /
  "genre_<lower>_landscape.png" / "<name>.png"; shows: the show folder's landscape / fanart / banner (Kodi's
  local art; the library route of findShowLandscape). Buttons navigate by their XML <onup> etc. (no wrap);
  Kodi refocuses the button the window closed on (CGUIWindow::Save/RestoreControlStates, defaultcontrol
  not "always", the window object kept by Overlay). Its flows (press / context and the menus / assigning)
  are generators yielding ("select", heading, labels) and getting the row sent in (App.start_flow /
  resume_flow; the answer arrives 0.2 s after the choice, once the dialog has faded out). Shows to assign:
  the library's show titles in natural, case-blind order, ids by order in the library
  ("videodb://tvshows/titles/<id>/", Paragon TV's path; Kodi's ids differ, only used to find art / episodes).
  Changes are saved at once to speeddial.json and the settings (Paragon TV: the settings at once, the JSON
  when it stopped: same result). The number keys go by the overlay's read (load_overlay: JSON, else the
  settings), and by the window's dict once it has opened (Paragon TV shared it), with Paragon TV's 1 s
  "Speed Dial N / Channel X" notification. Kodi's OK dialog ("No Shows") is a notification for now.
- `ui/episodes.py` (no Qt) + `qml/Episodes.qml`: EpisodeBrowserWindow (Season / EpisodeList windows), opened
  by a speed dial show slot. Seasons / episodes from the library by the show's title (the ids PR7-TV gives
  shows aren't Kodi's), seasons ascending with counts, episodes by number ("%02d. TITLE", year from <aired>,
  LibraryItem.aired). Pictures: show folder landscape / fanart, "<file>-thumb.jpg" / .png / .tbn (Kodi's
  extracted video thumbnails aren't made). DefaultVideo.png (fallback) and the quality icon aren't in the
  skin: nothing drawn. Both lists KodiList (select.py) with 3 rows a page, wrapping. The chosen file goes
  to Special Programming: Television.preempt / return_to_live (Overlay.preemptChannelWithShow /
  returnToLivePosition). **The owner wants only "return to live"** (OnDemandReturnMode's other modes and
  "ask" not ported; the setting isn't read). Return on the episode's end (tv.on_demand_ended, only while the
  on-demand file plays) or X (ACTION_STOP; X otherwise = off, Paragon TV's exit): 4 s note, tune 1 s later.
  A channel change meanwhile clears on_demand but leaves preempting set, as Paragon TV (X then returns to the
  first channel, live).
- With no library.json (a new data folder, a try-out) App reads the library from the shares in a background
  thread after turning on (`_scan_if_empty`; not under station.busy, which would block turning off).
- `ui/videoinfo.py` (no Qt) + `qml/VideoInfo.qml`: VideoInfoWindow / VideoInfo.xml. No text in the window:
  PTV.NowPlaying.Landscape (ScreenState.show_art of the playing file) and four ptv_flags badges. Resolution
  live (Kodi 17 VideoDimsToResolutionDescription), the rest read at open (populateVideoInfo's icons and
  aliases). MpvPlayer.media_info: current-tracks (FFmpeg names = Kodi's, but DTS -> "dca" / "dtshd_ma" /
  "dtshd_hra" by codec-profile). Arrows / Select / Back close (button 999 + onAction); fades 0.2 s.
- `ui/favorites.py` (no Qt): the overlay's favorite shows. **The owner uses the pop-up, Add from library and
  View upcoming** (not Add Show Manually: a note). **The pop-up comes 60 s before the start, on time** (the owner's choice:
  ALERT_BEFORE; none for a show on the channel being watched, not counted for the cooldown; FavoriteShowAdvance not read; the last scan's airings checked every tick). Scan =
  scanEPGForFavorites (titles lower-cased, as Paragon TV kept them), timer only if favorites at start (10 s, then 60 s), rescan after adding; pop-up in
  Overlay.qml (TVOverlay.xml's favorite group), Select / Back handled in App.key before the overlay's keys.
  Menus are flows like the speed dial's; App.resume_flow takes select / multiselect / yesno / ok / note /
  tune requests. Paragon TV quirks kept: removals in the multiselect are saved only with an addition.
- The day plan in the app: App.schedule_tick (10 s) runs the scheduler's due steps; maintenance in a thread
  (Station.maintenance(tasks, notify)), the scheduler holding later phases until App calls
  maintenance_done; toasts = ptv_preset_timer's notify texts (station.step_note), queued as Kodi's
  CGUIDialogKaiToast. **The owner uses the NFO renamers** (master only, in its maintenance), not the organizer / config
  reloader. `engine/renamers/`: Paragon TV's three scripts **unchanged** (sha256 pinned in
  tests/test_renamers.py), run in their IN_KODI mode (the movies one imports xbmcvfs unconditionally) with
  stand-in xbmc / xbmcvfs modules over the local mount (renamers/kodi.py; put in sys.modules only while
  importing), recursive, before the library scan; their stdout goes to the log. Station.local_path maps
  NFO*Path (nfs://...) to the mount. They ran on Python 2 in Kodi, here Python 3.
- `engine/satellites.py`: the master's push (ptv_push_to_satellites.py, Phase 5, background thread in the app)
  and a satellite's master-preset look-up (ssh cat settings.xml, regex for both Kodi formats; OSError =
  retry). Remote places default to LibreELEC's (/storage/.kodi/...), pr7tv.json "satellites" / "master"
  override for PR7-TV boxes. Needs root SSH keys from the master (BatchMode), as the boxes have today.
  Station.turn_on reloads PtvConfig in place (each Paragon TV start read its settings). Satellite
  Alignment (whole add-on copy) not ported.
  **Always scp, never rsync** (deliberate difference, told to the owner 2026-12-06): Paragon TV's rsync line
  (`rsync -az --delete <data>/cache/ root@SAT:<data>/`) empties the satellite's data folder; the LibreELEC
  masters have no rsync, so they always took scp, which is what PR7-TV does.
- `ui/filebrowser.py` (no Qt) + `qml/FileBrowser.qml`: On Demand = Dialog().browse(1, ..., "video", mask) ->
  CGUIDialogFileBrowser (skin FileBrowser.xml): sources = the video mounts (named by share), "..", folders
  then masked files by natural label, hidden left out; Backspace = Kodi's Back (up, closes at the root),
  Escape closes; list Up wraps, Down off the end / Left -> buttons (Save disabled on a folder), Right ->
  scrollbar. Returns the nfs:// address; App plays it as Special Programming if the file is there. Genre
  picture: DATA/skin/flags/genre/<television|movies>/<genres " / ">.png (copied from a box), else the
  window's fallback.
- `ui/playback.py` (no Qt) + `qml/Playback.qml`: the sidebar's Playback = Kodi's videoosd (skin VideoOSD.xml
  default style: "playback settings", Video / Audio) -> CGUIDialogVideoSettings / AudioSubtitleSettings in
  DialogSettings.xml. **Only the owner's settings**: Zoom amount, Volume amplification, Audio offset, Audio
  stream, Allow passthrough, Enable subtitles, Set as default for all media (Kodi's labels, ranges, formats:
  strings.po Krypton). Zoom / Audio offset use DialogSlider (usePopup: the skin has DialogSlider.xml);
  amplification is an inline sliderex. Per-file settings remembered when another file starts (Kodi's video
  DB), defaults via "Set as default" (yes / no 12376 / 12377), passthrough global: DATA/video_settings.json.
  mpv: video-zoom = log2(zoom), volume-gain (max 60; else an af), audio-delay = -Kodi's offset ("Ahead by" is
  positive in Kodi), aid, sub-visibility, audio-spdif.
- `ui/confirm.py` (no Qt) + `qml/ConfirmDialog.qml`: Kodi's yes/no and OK (skin DialogConfirm.xml): the
  grouplist ignores its buttons' posx / posy (no usecontrolcoords): Yes 135, No 315 (OK alone 225), y 628;
  focus Yes (defaultcontrol always beats CGUIDialogYesNo's No); only the first visible label 1 gets the
  heading (CGUIControlGroup::SendControlMessage). Multiselect is Select(multi=True): rows tick, Left /
  Right to OK (button 5), which can't leave (its navigation points at hidden list 6).
- `ui/select.py` (no Qt) + `qml/SelectDialog.qml`: Kodi's select dialog as skin.paragon draws it (720p
  DialogSelect.xml -> DialogSelect include, list 3; drawn at 1280x720 scaled 1.5). CGUIListContainer's
  MoveUp / MoveDown with wrap (3 rows a page, (185 - 51) / 51 + 1; a 4th peeks out, clipped), scroll 0.25 s.
  Background fades 0.4 s, content 0.3 s zooming from 98 %, out 0.2 s. The skin defines ListFocusAnimation
  twice; Kodi keeps the first (IncludesAnimations.xml: CGUIIncludes inserts into a map), a small slide when
  the list scrolls, not drawn here.
- `ui/app.py`: App = Station + QQuickView + keys; `video=True` (python -m pr7tv, unless --no-video or mpv
  can't load) plays with mpv, else StandInPlayer (keeps time, no picture; the tests and screenshots use it).
- `ui/video.py`: **mpv, the owner's choice from the video test** (PR7-OS PC, GTX 1070: picture after a change
  0.18 s vs Qt Multimedia's 0.48, 0.11 s black between shows vs 0.41, start point always right vs Qt once 4 min
  early). `MpvPlayer` = the engine's Player (vo=libmpv, hr-seek, audio-fallback-to-null so a missing sound
  device doesn't make every item "die"); mpv's events are queued on its thread and handed over in check_end()
  on the Qt thread, only for the newest file (start-file / end-file counted; an old file's eof after a channel
  change is dropped). `attach_video` = mpv's OpenGL render API into our own FBO in
  beforeRenderPassRecording, blitted into the window, scene drawn over it (root see-through). Needs
  QSG_RENDER_LOOP=basic (threaded: the Python draw call and the Qt thread deadlocked) and OpenGL
  (prepare_qt(), also xcb_egl for VA-API interop). Files open only once the render context exists (attach()).
  Shutdown: free the render context first (window's GL context made current, else an offscreen surface:
  Qt hides the window before aboutToQuit), then mpv.terminate() (mpv aborts otherwise).
- libmpv needs LC_NUMERIC "C" (else "Non-C locale detected", mpv_create fails, python-mpv segfaults).
  python-mpv sets it on import, QGuiApplication resets it from the system: MpvPlayer sets it right before
  creating mpv. C.UTF-8 is accepted by libmpv, so the test (test_video.py) uses a real en_US locale.
- Tried here under Xvfb + Mesa llvmpipe: playback, channel changes, next show and both ways of quitting work,
  but mpv's GL output came out black or all green (its colour planes empty) in about 1 start in 3 on llvmpipe,
  in rgba16f and rgba8 in-between pictures alike. On software GL, video.py sets mpv's gpu-dumb-mode (one-step
  drawing): 22 of 22 good. Real GPUs keep mpv's default. The boot test checks the picture is in colour.
- `tools/try_pr7tv.sh` + `tools/try_setup.py`: try PR7-TV on a PR7-OS computer with a box's data folder and
  logos (scp from root@PR7TV_BOX: /storage/.kodi/userdata/addon_data/script.paragontv and
  /storage/.kodi/addons/script.paragontv/resources/logos, which is the box's ChannelLogoFolder; the owner's
  script.paragontv repository is private), shares found in the m3u files and mounted ro, ForceChannelReset /
  Channel_N_changed set false in the copy (no library is scanned for a try-out), --no-schedule.
  Tests: tests/test_screen_state.py, tests/test_ui.py (renders off-screen; CI installs Qt's libraries).

## The standalone box (live/, pr7tv/system)

- `live/`: Debian live-build (live/build.sh in a privileged debian:trixie container; CI's iso job). No desktop,
  no live-config, no Debian installer: X (xinit, no window manager) and PR7-TV, root, `pr7tv.service` on tty1
  (session: the stick's installer, the first setup, `update apply`, xinit -> xsession: PR7-TV in a loop; exit 75
  or 0 = start again off, a crash = start again on, 3 quick crashes = `update rollback`). systemd-networkd,
  resolved, timesyncd, sshd (root allowed; password "pr7tv"), plymouth theme pr7tv = ui/media/LOADING BG.png
  (copied in at build time). PR7-TV in /opt/pr7tv/releases/<v> with venv -> /opt/pr7tv/venvs/<requirements
  sha256> (made in the 0100 hook from pip), links current / previous / next.
- **LibreELEC's layout on purpose**: root's home /storage, data folder /storage/.kodi/userdata/addon_data/
  script.paragontv, logos /storage/.kodi/addons/script.paragontv/resources/logos (DATA/logos is a link to it),
  root's keys /storage/.ssh. So the push and the master-preset look-up work between LibreELEC and PR7-TV boxes
  with no settings, and the carry-over is a copy at the same paths.
- `pr7tv/system/` (stdlib only): `carry.py` (CARRIED paths; copy / fetch over sshpass+scp / find_storage;
  settle: hostname, time zone, connman fixed address -> systemd-networkd, ssh modes, shares -> pr7tv.json +
  fstab block (nfs rw, automount), Kodi's audiodevice -> pr7tv.json "audio_device", the logos link),
  `install.py` (whiptail screens; carry from any STORAGE partition into /run first; sgdisk BIOS boot + EFI +
  ext4; unsquashfs the stick's squashfs; live packages purged; initramfs made afresh; grub-install i386-pc and
  x86_64-efi --removable --no-nvram; kernel options pr7tv.autoinstall=/dev/X and pr7tv.test for the boot test),
  `setup.py` (first start without data), `update.py` (releases/latest/download/pr7tv-update.json; sha256;
  venv per requirements, marked .complete; tidy), `audio.py` (carried device, else the HDMI with a screen from
  /proc/asound ELDs), `dialog.py` (whiptail in Paragon colours; `report` = serial lines for the boot test),
  `shares.py` (also used by tools/try_setup.py).
- **Paragon Home** (owner, 2026-12-07: all of it, web remote TV tab first, then devices, then playback lighting;
  runs on the master; satellites are slaved to the master): `pr7tv/paragonhome/addon` = ARYEZ/script.paragon.home
  unchanged at PIN (tools/vendor_paragon_home.sh), run by `paragonhome/runner.py` (own process; os._exit after its
  service returns, as Kodi ends it) with `paragonhome/kodi.py` stand-ins (settings over the add-on's defaults,
  special:// paths, Monitor/Player, dialogs -> notifications) talking to the app over `paragonhome/bridge.py`
  (JSON lines, Unix socket; the app answers on the Qt thread from redraw). App side: `ui/paragon_home.py` Link
  (spawn/restart, PTV.* properties, engine/snapshot.py webremote_now.json, JSON-RPC/builtins -> keys / player /
  volume / systemctl). Kodi volume semantics in MpvPlayer.set_volume (kodi_volume_to_mpv).
  Proven on real hardware 2026-12-08 (owner: "it works"): the spare box (10.0.0.93) on 0.0.46, set up with
  `pr7tv.system.paragonhome_setup 10.0.0.99 --with-lighting` as a satellite of the master (10.0.0.99, still
  LibreELEC + Kodi): web remote, the TV, real lights. Next, the owner's call: PR7-TV on the master itself.
- **Same content in every room** (owner, 2026-12-08: "all boxes share the identical libraries ... like live tv"):
  that's the master's push (cache = built channels, settings2.xml = their places), as in Paragon TV; satellites
  have no maintenance phase, so they never scan or rebuild. PR7-TV's push also sends library.json (scp to
  .new, ssh mv) and Station.reload_library (App.tv_tick, by mtime) takes it on a satellite, for the browse
  screens. The master's network (2026-12-08): connman kept a service per wired card ever seen; read_network
  takes this machine's card's (local_macs), else the copied-from address's, else the last Modified.
- **A screen that comes later** (owner's master, 2026-12-08: X found no output connected, 1024x768, black):
  `xstart.Watch` every 3 s from app.main's timer (standalone only): xrandr --current, a --query every 10th tick
  while there's no picture, needed() = choose() unless the mode is already showing; App.fit_window puts the
  window on the primary screen's geometry. A screen without 1920x1080 and no picture gets --auto.
- **Home screen items** (owner, 2026-12-08): Paragon Home = its full control panel; Paradex = artwork downloading
  only; Paragon Add-ons = Paragon TV's settings dialog (Kodi's add-on settings) first; Sentry built separately.
  The panel: `Link.open_panel` runs `paragonhome.runner --script default.py` (its own process; Kodi's RunAddOn);
  kodi.py's Dialog / DialogProgress(BG) go over the bridge's deferred "dialog" op (Server dialog_handler + reply,
  no timeout, a second Client(timeout=None) so the service isn't held) and "progress" op; the service keeps
  "cancelled" dialogs. Link.dialog starts a one-dialog flow (off_dialog), replies cancelled if the flow is taken
  down. `ui/keyboard.py` + Keyboard.qml (Kodi 17 GUIDialogKeyboardGeneric + english.xml, skin's DialogKeyboard.xml
  nav); `ui/progress.py` (Progress in ConfirmDialog.qml with the busy ring; Background = ProgressBar.qml).
  Roboto-Regular.ttf (Apache-2.0) ships for the keyboard's font14.
  Settings: `ui/addonsettings.py` (Kodi 17 CGUIDialogAddonSettings: categories focus-switch, conditions by control
  offset re-checked after each change, OK saves all) + AddonSettings.qml (DialogAddonSettings.xml); Paragon TV's
  definition + strings ship in `ui/addons/script.paragontv/resources` (same as tests/reference); App.open_addon_settings
  (paragontv -> config.settings + settings.xml + reload; paragon home -> its addon_data settings.xml, also via the
  bridge "dialog" kind "settings" from Addon.openSettings); App.settings_action maps builtins / RunScripts PR7-TV has.
  `ui/paragonaddons.py` + ParagonAddons.qml = Custom_ParagonAddons.xml (window 1115).
  Paradex (owner, 2026-12-08: posters, fanart, landscapes; local first, then fanart.tv, then TMDB; "ALL MOVIES AND
  TV SHOWS NEED TO LOAD POSTER AND LANDSCAPE BY DEFAULT"): `engine/artwork.py` (Paradex = Artwork Downloader,
  Python 2 on Kodi's library: rewritten in Python 3 on library.json; ids from NFOs; ALWAYS poster + landscape),
  App.start_artwork (home's Paradex menu with the background bar; quiet after the master's maintenance). Its
  hosts (fanart.tv, TMDB) are blocked in this sandbox: tests stand in for them, the keys are proven on a box.
- **Remote buttons** (owner, 2026-12-10: bedroom USB remote + dongle, only volume works): `system/keys.py` prints
  raw evdev key codes per device (X drops codes > 247: KEY_OK 352, KEY_CHANNELUP 402, KEY_INFO 358, KEY_EPG 365...).
  Waiting for the owner's output to map them.
- **Web remote freeze** (owner, 2026-12-11; SOLVED: the master's Wi-Fi paused 2 s every ~12 s, ping showed it; on a
  cable it's smooth): the web remote (from a wired PC) freezes every ~12 s for 2-3 s
  while scrolling On Demand; the physical USB remote scrolls smoothly. 0.0.67's watchdogs (screen, picture, bridge,
  Paragon Home's process) logged nothing during freezes. Logs to read next: KeyGaps ("no keys reached ...", 0.0.68)
  and runner.time_requests ("web remote: <method> <path> took N s on the box", 0.0.71; from the request's arrival
  since 0.0.72). The owner's 0.0.70 log: KeyGaps of 2.1-2.2 s every 12 s at Paragon Home's web server itself (so before
  execute_jsonrpc). A headless Chromium holding Down on the real page here (99 channels) shows no such gap. 0.0.72:
  no request "took" time on the box, so the browser stopped sending (owner holds the keyboard's Down in Chrome on the
  PC). 0.0.73: runner.probe_page adds PAGE_PROBE to remote.PAGE as served, reporting to /pr7/report ("late" = the page
  busy; "waiting" = requests queued in the browser).
- **Fluidity** (owner, 2026-12-11: "not as fluid as LibreELEC"): QSG_RENDER_LOOP=basic (needed for mpv) advances
  animations on Qt's 16 ms timer (no animation driver in the basic loop; Qt 6.8 qsgrenderloop.cpp), not per vsync.
  0.0.79: FramePacing logs "screen smoothness: ..." each minute with movement. 0.0.80: the skin-vs-QML audit's gaps
  (guide fade + stable cells, toast, select ListFocusAnimation, grouplist glides, panel, paused, marquees). Still
  0.0.81: owner's master logged 3-60 % late frames (often 30 fps while moving, hitches to 235 ms); mpv now renders
  only on MPV_RENDER_UPDATE_FRAME (Underlay.fbo_drawn), report_swap; FramePacing splits late frames (gui/sync/render/
  video/swap) and logs the GL renderer. Still
  open from the audit: async image decoding (no Image uses asynchronous/sourceSize outside Channel 99), Keyboard grid.
- **Flows started with the television off must set off_dialog** (App.redraw drops dialog/flow otherwise): Update All
  Boxes Now didn't (0.0.61-0.0.77), so its question vanished; tests of such flows should redraw before asserting.
- **Raspberry Pi image** (owner, 2026-12-12: "build a pi 5 version"): live/pi/build.sh (debootstrap trixie arm64 +
  archive.raspberrypi.com for linux-image-rpi-2712/-v8 and raspi-firmware; the PC list less live/pi/exclude.list
  plus live/pi/packages.list; includes.chroot and both chroot hooks; config.txt, cmdline.txt root=PARTUUID;
  pr7tv-firstboot grows the card and makes SSH keys; image without loop devices: mkfs.ext4 -d, mtools). CI job
  `pi` on ubuntu-24.04-arm uploads it to the release. No boot test (QEMU has no Pi 5). audio.py: vc4hdmiN cards
  by /sys/class/drm/card*-HDMI-A-(N+1)/status; power_keys: "pwr_button".
- **NAS watch** (owner, 2026-12-30: Paragon Home dead with the NAS off): system/nas_watch.py, started in main()
  before App on a standalone box; fstab's PR7-TV block -> servers; knock :2049 every 10 s, 2 misses (1 at start) ->
  umount -f -l + systemctl stop <share>.automount/.mount; back -> start the automounts. Notices via notes_from_thread.
- **Paragon Home switch** (owner, 2026-12-13, after the Pi doubled every action): marker addon_data/
  script.paragon.home/pr7tv-off (paragon_home.switched_off/switch; main() skips Link when it's there);
  App.set_paragon_home_on, Paragon Add-ons rows 6-7. setup.py: make_satellite(host) unless takes_place.
- **Sentry-only box** (owner, 2026-12-13): Sentry setting pr7tv_boot -> App.sentry_only: plan_has_it_on False,
  schedule_tick returns, turn_on refuses with a notice, redraw turns a running TV off, Sentry opens without the
  Add-ons switch and reopens SENTRY_ONLY_REOPEN (30 s) after Back; set_sentry_only on saving its settings.
- **Paragon Sentry** (owner, 2026-12-12: runs on a PR7-TV box, watching another): sentry/api.py (KodiApi + serve:
  Kodi JSON-RPC subset + /image/ on 8080, started in main() on a standalone box; App.sentry_playing() fed each
  redraw); sentry/viewer.py (Sentry: the add-on's logic, polling on its own thread, view()/key()/notifications()/
  dialog()); qml/Sentry.qml (rotation -90: Kodi 17 negates rotate angles, VisibleEffect.cpp); media/sentry. App:
  sentry_tick/open_sentry/close_sentry/sentry_key; switch in Paragon Add-ons (addon_data/script.paragonsentry/
  settings.xml pr7tv_enabled); reopens SENTRY_REOPEN 90 s after closing, only with the TV off and nothing else up.
- **Paragon Transit** (the owner's script.paragon.transit, folders between the boxes + network watch): `pr7tv/transit/addon`
  = the add-on unchanged at PIN, every file's sha256 in MANIFEST (tools/vendor_transit.sh; tests/test_transit.py checks
  it), run like Paragon Home: `transit/runner.py` (service.py while switched on; `--script default.py` = RunAddOn /
  RunScript) with `transit/kodi.py` = paragonhome/kodi.build(addon_id=...) plus: home-window properties kept by the app
  (shared by both processes: ParagonTransit.Running -> the select / confirm dialogs over TRANSIT SLOT BG.png, as the
  skin's BackgroundItems33/11; ParagonTransit.Rebooting.<box>), WindowXMLDialog (bridge "dialog" kind "window": state
  out, next remote event back; Kodi 17's order: focus moved, then onAction, so Down onto card 4 already scrolls),
  Dialog().browse (select-dialog walk), and `transit/vfs.py` (xbmcvfs: smb://HOST/<Share>/ = ssh root@HOST into the
  share's folder, LibreELEC's smb.conf v4 table + the owner's Home=/storage/.kodi, the box's own
  /storage/.config/samba.conf wins; sftp:// as given (sshpass for a password); nfs:// via /proc/mounts; ssh BatchMode,
  ConnectTimeout 5, accept-new, ControlMaster; listings cached 10 s, dropped on writes; runner.batch_copies hands
  copy_tree's plan to vfs.Batch: a folder's files in one tar over ssh, a failed tar = file by file). App: `ui/transit.py`
  TransitLink (Link subclass; switch = pr7tv_enabled in Transit's settings.xml, unset = on if its addon_data has
  places.json / settings.xml), `ui/addonwindow.py` + AddonWindow.qml (the add-on's XML placed by Kodi's rules, skin
  defaults/colours, add-on media first). Home menu "Paragon Transit" after Paragon Home (skin: "Transit", RunAddOn);
  Paragon Add-ons rows 8-9. sentry/api.py answers Transit: Application.GetProperties (17.6), System.Reboot (callback,
  1 s after the answer), GUI.ShowNotification, System.Uptime, Kodi's "N MB Free"; serve_events = EventServer UDP 9777
  (ReloadSkin: logged, nothing to reload). carry.CARRIED has its addon_data and .config/samba.conf.
- **Remote power button** (owner, 2026-12-12): POWER_KEYS (PowerOff/PowerDown/Sleep/Suspend/Standby) -> the TV off
  (home screen). system/remote_power.py: /etc/udev/rules.d/71-pr7tv-usb-power.rules (TAG-="power-switch" for
  ENV{ID_BUS}=="usb"), written by main() on a standalone box and in the image; logind from the next reboot.
  0.0.90: the rule didn't stop it on the master (tagged before it applied?): system/power_keys.take_over() holds
  systemd-inhibit --what=handle-power-key (tail --pid=PR7-TV) and watches ACPI "Power Button"s (poweroff).
  Home menu: Settings, Reboot (yes/no), Paragon TV, Paragon Home, Paragon Paradex, Paragon Add-ons.
- **USB remotes** (owner, 2026-12-12: "only do a few things"): MELE RI dongle: arrows/Enter are keyboard keys,
  Back is KEY_BACK (Consumer Control) -> Qt Key_Back, mapped in App.key to Backspace (Escape in the Keyboard).
  Left (info hidden) = seek_by(SeekBackward), Right = live-TV notice. Other buttons: owner to run the key tool again.
- **Web remote On Now lag** (owner, 2026-12-12: old picture up to a minute): RemoteServer.current_snapshot's "tv" is
  remade per request (runner.fresh_tv_half, <= 1/s); kodi.LOOP + runner.watch_service_loop log a busy loop (an
  11 s POST /api/action on the master: an IMMEDIATE job waiting for the loop). Cause of the busy loop: pending logs.
- **The logo** (owner, 2026-12-12): pr7tv/ui/media/icon.png is skin.paragon's media/icon.png (1000x563), not Paragon
  TV's icon.png; it's every notice's picture (Paragon Home's too, via app.notify) and the fallback art.
- **Sidebar Paragon Home** (owner, 2026-12-12): sidebar_action "homespeeddial" -> Link.open_panel(("action=speeddial",))
  (runner --script default.py -- action=speeddial). Dial slot steps name their scene/sequence in "target".
- **Playlist channels** (owner, 2026-12-12: 46-48 "Unnamed channel type"): builder.kodi_userdata(data_dir) is
  special://profile/ (Station passes it; it was data_dir till 0.0.82); carry.CARRIED has .kodi/userdata/playlists;
  satellites._push_playlists sends each type 0 channel's .xsp. The owner's boxes need the .xsp files put back.
- **Satellite wakes on channel 99** (owner, 2026-12-11): all satellite presets' phases 5/7/9 EnableChannel=true,
  StartChannel=99 (phase 2, the rebuild wake, left alone: a rebuild skips the tune anyway), set on each satellite
  with pr7tv.system.setting (0.0.77). Preset times are fixed in Paragon TV (ptv_preset_timer anchor_times /
  shutdown_times; the *Time settings are read-only leftovers), so only channels/volumes/actions are settings.
- **Channel bug** (owner, 2026-12-11): ScreenState.bug: DATA/cache/ChannelBug/<ascii name>.png at 0.25 when there
  (and the channel has a logo), else the logo at 0.1 (view bug_opacity).
- **Home menu** (owner, 2026-12-11): the LibreELEC item removed (home.ITEMS); Settings opens the box's settings.
- **On Demand's scrollbar** (owner, 2026-12-11: "Right should work like page up"): FileBrowser._scroll moves a page a
  press (Kodi 17 GUIScrollBarControl::Move, checked in its source); the scrollbar (60) has no <onup>/<ondown>.
- **Preset notices at launch** (owner, 2026-12-10): App.announce_presets, PRESET_NOTICE_AFTER (30 s) after start
  when scheduling (ptv_preset_timer.run: waitForAbort(30), notify started, sleep 3, notify today's preset); today's
  preset on a thread (a satellite's SSH look-up).
- **Freezes, round 3** (0.0.68): 0.0.67 logged nothing while it froze (box answers in time). bridge.KeyGaps
  ("web remote: no keys reached <where> for N s in the middle of a held button") in kodi.execute_jsonrpc (Input.*,
  Paragon Home's side) and Link.rpc (PR7-TV's side).
- **Freezes, round 2** (0.0.67): the 0.0.66 watchdog logged one stall all day (opening a folder: isdir per entry
  over NFS -> FileBrowser uses os.scandir/entry.is_dir). So the 12 s freezes are elsewhere; added: "picture held up"
  (view.frameSwapped gaps while playing, DirectConnection), bridge.SLOW logs on both ends (Server: queue wait + answer;
  Client: lock wait + round trip), runner.watch_process (faulthandler.dump_traceback_later re-armed every 0.1 s:
  all-thread stacks when no Python thread runs for 1 s). Ask the owner for "held up" / "bridge" / "Timeout" lines.
- **Freezes on the boxes** (owner, 2026-12-10: "every 12 seconds for 2-3 seconds"; not reproducible here):
  engine/snapshot.py has Paragon TV's _ANCHORS back (resumed walks; same answers), written from Link.tick on a
  thread (Link.snapshotting). app.watch_screen_thread (started by main): a 100 ms QTimer heartbeat, a thread that
  logs "screen held up N s in: <stack>" (pr7tv.watchdog) for stalls >= STALL_SECONDS; faulthandler on SIGUSR1 in the
  app and the Paragon Home runner (kill -USR1 for every thread's stack). Ask the owner for those log lines.
- **Volume and audio language** (owner, 2026-12-10: "90 steps like libreelec... feels like 25"; "always choose
  English"): per press already = Kodi 17 (Application.cpp: 1/volumesteps; AEUtil PercentToGain/GainToScale = our
  dB curve; mpv's volume measured cubic). Held keys: Remote passes event.isAutoRepeat(); App.volume_key steps a
  repeat at most every VOLUME_REPEAT (0.11 s, LIRC's pace) instead of X's 25/s. video.AUDIO_LANGUAGES ("en,eng,
  english") is mpv's alang (aid "auto" honours it); tests/test_video makes a German-default two-track file.
- **No periodic freezes** (owner, 2026-12-10, after 0.0.63: "scrolling freezes every 15 seconds"): App.show sets a
  root property only when it differs from the last (deep-copied) value; the file browser's and select dialog's labels
  go separately as browserRows / selectRows (Main.qml aliases to their `rows`), so a press no longer re-sends the
  folder (the QML engine's GC paused for it). Tests read those properties; tools/screenshots.py sets them.
- **Smooth list scrolling** (owner, 2026-12-10: the video library "glitches and jumps every few lines"): App.key
  calls App.redraw_soon (QTimer.singleShot(0), coalesced), so a key is drawn at once, not on the 200 ms tick;
  `qml/KodiList.qml` (a ListView: only visible rows made; rows replaced only when the view's list differs; offset
  slides in the skin's time) in FileBrowser / SelectDialog / Episodes in place of Repeaters over view arrays.
- **The web remote's speed** (owner, 2026-12-09: "30 seconds to update... on paragon tv it was instant"): every
  bridge request waited for App.redraw's Link.tick (200 ms timer, the Qt thread busy with video), x ~17 per Paragon Home
  web-remote snapshot. bridge.Server(wake=) now emits Link.waker (QObject Signal, queued to the Qt thread) per request;
  Link._serve_now serves at once. tick still serves as a backup.
- **Update All Boxes Now** (owner, 2026-12-09): a settings action added after "Push to Satellites (Manual)"
  (RunScript(pr7tv_update_all_boxes)) -> App._update_all_boxes (yes / no, then a thread) -> satellites.update_all:
  SlaveIP1-5 over SSH (BatchMode, 5 s) then this box, satellites.UPDATE_NOW (systemctl start pr7tv-update, restart
  pr7tv only when `next` differs from `current`); this box restarts last with systemctl --no-block.
- **Channel 99** (owner, 2026-12-08: "emulate channel 99 exactly"; weather by ZIP, the MySQL page as library
  totals, three Paragon TV slips fixed, Kiwix fallback addresses): `pr7tv/channel99/` (no Qt). hub.Hub keeps Paragon
  TV's home-window properties by name (PTV.Calendar..., cached in channel99_cache.json by Paragon TV's prefixes),
  turns the pages (ORDER, durations on the page classes, 0.5 s settle, 0.3 s transitions, flags before / after the
  fetch as PAGES says; fetches in a thread, results taken in redraw), follows tv.current / tv.tunes (Television
  counts set_channel). Pages: calendar.py (Sonarr / Radarr), recent.py (dates in channel99_added.json: mtime/ctime
  at first sight, Kodi's dateadded), spotlight.py (fetchRandomRecommendations + _arrangeSpotlight), server.py (one
  SSH batch to 10.0.0.39), library.py (the MySQL page), boxstats.py (also `python -m pr7tv.channel99.boxstats` over
  SSH from a satellite to the master), knowledge.py (+ articles.py, Paragon TV's lists). weather.py: Open-Meteo WMO
  -> Kodi codes; WeatherZip setting (added to the shipped settings.xml), a satellite takes the master's. UI:
  App.channel99_pages / channel99_view (view["channel99"] = {props, time, date}); `qml/Channel99.qml` (the seven
  XML groups, labels checked by test_qml_layout; KodiLabel got scroll / autoscroll); Overlay.qml shows LOADING BG
  and no music labels on 99. Weather pictures are Paragon TV's PNGs, unchanged (0.0.58's JPEG copies looked soft: owner,
  2026-12-08); posters / article picture use Channel99.qml's Cached (sourceSize 1280x720 = Kodi's texture cache);
  the weather pictures are loaded at their box's size (sourceSize: the GPU's 4x minification was grainy, 0.0.60). Open-Meteo is blocked in this sandbox: tests stand in.
- **Volume keys** (owner, 2026-12-08: "I can't turn the volume up or down"): Kodi handled them (keyboard.xml
  global; Paragon TV's keymap only blocks F), so App.volume_key runs before every other key: VolumeUp / + / = /
  F10, VolumeDown / - / F9, VolumeMute / F8. Kodi 17's step (1/90, VOLUME_CONTROL_STEPS), unmute on a volume key,
  no change while passed through, the volume bar (`qml/VolumeBar.qml`, DialogVolumeBar.xml, 1 s from the last
  press). Paragon Home's increment / decrement go through the same App.step_volume; volumes are floats.
  Start level: app.START_DB = -27 dB (55%) every launch (owner, 2026-12-08), not Kodi's last level.
- **The home screen** (owner, 2026-12-07): `ui/home.py` + `qml/Home.qml` from ARYEZ/skin.paragon (720p Home.xml,
  IncludesHome.xml: HomeMenuWraplist label, HomeMenuExtraInfo time/date; background PTVL BG.png), up while the TV is
  off. Items: the skin's main menu as the owner chose (Paragon TV starts the TV; Paragon Home added; Settings /
  LibreELEC = App._box_settings flow; Paradex / Add-ons = not yet; no TV Shows / Movies / Music). Flows started
  with the TV off set App.off_dialog (else the off cleanup closes them).
- **Starting up follows the day plan** (owner, 2026-12-07): App.plan_has_it_on / Scheduler.television_should_be_on;
  a box started during an off phase starts off. Not in Paragon TV.
- **H.265 is never decoded** (owner, 2026-12-07): video.NEVER_DECODED (mpv's current-tracks/video/codec checked per
  file: skipped as failed) and nfo.is_hevc (left out of the library; LIBRARY_VERSION 3). A difference from Paragon TV.
- **The screen is locked to 1920x1080 at 60 Hz** (owner, 2026-12-07; the CN60s can't do 4K): pr7tv.system.xstart,
  run by app.main when the data folder is the box's (so it reaches installed boxes with updates).
- App options for it: `--start-off`, `--audio-device`, `--restart-when FILE` (App.restart_when: ends with
  RESTART_CODE 75 when the television is off, nothing runs in the background and FILE exists).
- CI: `release` (every new version on main: git archive tarball + pr7tv-update.json; "latest" only if newest),
  `iso` (when live/, pr7tv/system/, the version (pr7tv/__init__.py), tools/boot_test.py or the workflow change
  on main, or by hand): build,
  `tools/boot_test.py` in QEMU (installs over an ext4 "STORAGE" stand-in with one channel playing a test
  pattern, boots the result with SeaBIOS and OVMF, the stick through its own menu), screenshots force-pushed to
  the `ci-boot-screens` branch, ISO added to the version's release. tests/test_live.py checks the build files.
- Not yet: Wi-Fi, HDMI-CEC remote, Debian's own security updates on the boxes, a way to change settings
  (address, password) other than SSH.

## The video test (tools/)

- `video_test.sh` (curl | bash on a live stick: apt packages incl. libmpv2 / VA drivers, NFS mounts ro under
  /mnt/pr7tv, venv with PySide6 + mpv from PyPI, runs video_test.py, ~/pr7tv-video-test.txt) and
  `video_test.py` (each engine in its own process: tune at 40 % = picture after / start error (Qt: setPosition
  before play, re-seek measured if it didn't take), 20 s play = fps shown / drops / CPU / longest gap /
  hw decoding (mpv hwdec-current; Qt from its qt.multimedia.ffmpeg log), next show = empty-screen gap, --soak).
- python-mpv: player["x"] is an OPTION; properties via player._get_property; events via register_event_callback
  + as_dict (event_callback names didn't fire); end-file reason "stop" comes with every new loadfile.
- Tried here (this container: libmpv2 from apt, PySide6 from pip) with --offscreen on generated clips and a
  truncated file; the real decision needs the owner's report from a box.

## Same as Paragon TV: the parity tests

- `tests/reference/paragontv`: an unchanged copy of Paragon TV's builder at a known commit (see its README) and
  the Kodi stand-ins from its own tests. `tests/reference_ptv.py` runs it under Python 3, answers its JSON-RPC
  from LibraryItems as Kodi 17 writes replies (alphabetical fields, compact: it reads them with regexes), fixes
  the stand-ins where they differ from Kodi (File.read is text), stops its file-lock timer.
- `kodi_choice` stands in for Kodi's database-side "random order, limit N" on both sides.
- `tests/test_parity.py`: generated libraries + settings, same seed, 3 builds each: m3u, history and stats must
  be identical. `tests/test_playlist.py`: m3u reading against Playlist.load on generated files.
- Deliberate-break checks: run with `PYTHONDONTWRITEBYTECODE=1 python -B` after deleting __pycache__, or a
  same-length edit in the same second runs the stale .pyc and "survives" (it fooled several early checks).
- **Port new parts the same way**: copy the Paragon TV code into the reference if it isn't there, write the
  PR7-TV version, compare on generated input, and check the test fails when the port is broken on purpose.
- Known, intended differences (documented in entries.py): titles with " or \ (Paragon TV's regex reading cut
  them); plots with { } broke its reading. Things that can't change a channel: the "favour small shows" weights
  (every eligible episode is taken up to its cap, so they never decide anything; also true in Paragon TV).
- Checked against the owner's real files (Epsilon, 2.5.55; **not committed: this repository is public**):
  settings2.xml, channel_5.m3u (TV genre "Animation Elite"), channel_95.m3u (music genre), an episode and a movie
  NFO. Episode labels in genre channels are "5x01. Title" (season unpadded, episode 2 digits); bumpers (folder
  listing) carry the plain title; ShowSeEp is on; songs are "<secs>,<title>////" (Paragon TV's music form never
  ran); both real m3u files parse; both NFOs read.
- The owner's set-up (settings2.xml): channels 2-45 TV genre, 46-48 type 0 (special://profile/playlists/video/
  Halloween / Thanksgiving / Christmas TV.xsp), 50-68 movie genre, 70-77 TV genre (music videos), 90-99 music
  genre. Channel 1 "Bumpers" (TV genre) has rule 5 = DontAddChannel (a hidden source channel). Channel 5 has no
  rules but a bumper after every episode: that's the **global rules** (GlobalRulesHandler, GlobalRule_6 =
  interleave), configured in the box's userdata settings.xml, which we don't have yet (the file sent was the
  add-on's own resources/settings.xml). Rule ids: 1 rename, 2 no show, 4 only watched, 5 don't add channel,
  6 interleave, 11 only unwatched, 12 play in order, 17 limit duration, 26 plot filter.
- The owner's saved settings.xml (Epsilon) **holds secrets (Sonarr API key, web remote PIN): never copy it
  anywhere**. What matters here: MediaLimit 3 (100), ShowSeEp, StartMode 1 (Real Time), ChannelResetSetting 4
  (Never), WatchBasedHistory, ShowCapOverrides "Rick and Morty:3,The Cleveland Show:2,The Simpsons:3",
  GlobalRules on for TV genre only, GlobalRule_6 (interleave channel 1, 1-1) and 26 (Christmas, Santa,
  Thanksgiving, Pilgrims, Halloween), excluded "01, 70-79", NFOBumpersPath nfs://10.0.0.39/mnt/user/BUMPERS/.
- **Bumpers come from channel 1, not the Bumpers Directory**: Paragon TV's interleave prefers a pool built from
  NFOBumpersPath (Files.GetDirectory, genre "Bumpers") and falls back to walking the source channel. The real
  channel_5.m3u has bumpers from TELEVISION as well as BUMPERS, cycling show by show in channel 1's distributed
  order, episode numbers stripped (getItemEpisodeTitle): the fallback. So the pool comes up empty on the boxes
  (most likely Kodi's folder listing carries no genre); PR7-TV ports what runs. **The owner's decision: keep
  bumpers from channel 1**; don't port the pool.
- Confirmed by the owner: episodes group by their show's genre (tvshow.nfo). Still assumed: genre / xsp text
  matching ignores case (the library was on MySQL); a type 0 playlist with no order comes in library order.

## Rules

- Behaviour questions: do what Paragon TV does. Fixing a Paragon TV bug is a decision for the owner: say so.
- Tests: `python -m pytest`. Never the real settings or system.
- Releases: bump `__version__` in `pr7tv/__init__.py`, add a `## x.y.z` to CHANGELOG.md. 0.0.x is pre-release,
  but **every new version on main is published and the standalone boxes install it** (CI's release job): only
  put a version on main that the tests pass with.
