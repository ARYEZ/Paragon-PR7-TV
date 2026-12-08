"""Master and satellites: Paragon TV's ptv_push_to_satellites.py and the preset timer's satellite look-up.

- **The push** (the master's Phase 5, when the preset has it on and EnableMasterPush is set): to each
  SlaveIP1..5, over SSH as root, settings2.xml, excluded_recommendation_genres.json (if there), the cache
  folder and then the logos folder (scp -r), in Paragon TV's order and with its checks (a satellite that doesn't answer a 5 s BatchMode ssh is skipped;
  one whose settings2.xml or cache didn't go isn't counted) and toasts ("PTV Push": "Pushing to 2
  satellite(s)", then "Push Complete: Updated 2 satellite(s)" or "Push Failed: Failed to update satellites").
  PR7-TV adds the master's library list (library.json, the owner's choice 2026-12-08), last, put in place in one
  step (library.json.new, then mv): a PR7-TV satellite's browse screens (Episodes, Add from library, the speed
  dial's shows) then list what the master's do. A LibreELEC satellite has no use for it and isn't harmed.
- **The look-up** (a satellite, SatelliteMode): the master's settings.xml read over SSH (cat, 5 s, BatchMode)
  and today's "<Weekday>Preset" taken from it, either way Kodi stores a setting; a master that can't be
  reached raises OSError (the scheduler retries in 10 minutes).

Where things are on the other boxes: Paragon TV's LibreELEC places by default (the satellites and the
master as they are today); pr7tv.json can say otherwise for PR7-TV boxes: {"satellites": {"data": ...,
"logos": ...}, "master": {"settings": ...}}. This machine's own: the data folder, its cache/ and logos/.

**Always scp, never rsync** (2026-12-06): Paragon TV used rsync when the master had it, as
`rsync -az --delete <data>/cache/ root@SAT:<data>/` - the trailing slash copies the cache's *contents* into the
data folder and --delete then removes everything else there (settings.xml, settings2.xml, the cache folder).
The LibreELEC masters have no rsync, so they have always taken the scp route, which puts the cache in
<data>/cache as meant; a Debian master (PR7-TV) would have rsync. So PR7-TV takes the route the masters take.
"""

import logging
import os
import re
import subprocess

log = logging.getLogger("pr7tv.satellites")

LIBREELEC_DATA = "/storage/.kodi/userdata/addon_data/script.paragontv/"
LIBREELEC_LOGOS = "/storage/.kodi/addons/script.paragontv/resources/logos/"
LIBREELEC_SETTINGS = LIBREELEC_DATA + "settings.xml"


def _quiet(command):
    return subprocess.call(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def push(config, data_dir, paths=None, notify=lambda message, heading="PTV Push": None, call=subprocess.call,
         quiet=_quiet):
    """ptv_push_to_satellites.push_to_satellites. call / quiet: run a command (its exit code), quiet without
    its output (the tests stand in for both). True if at least one satellite was updated."""
    paths = paths or {}
    remote_data = paths.get("data", LIBREELEC_DATA).rstrip("/") + "/"
    remote_logos = paths.get("logos", LIBREELEC_LOGOS).rstrip("/") + "/"
    if config.get("EnableMasterPush") != "true":
        log.info("master push disabled")
        return False
    satellites = [ip for ip in (config.get("SlaveIP%d" % i) for i in range(1, 6)) if ip]
    if not satellites:
        notify("No satellites configured")
        return False
    settings2 = os.path.join(data_dir, "settings2.xml")
    cache = os.path.join(data_dir, "cache") + "/"
    genres = os.path.join(data_dir, "excluded_recommendation_genres.json")
    logos = os.path.join(data_dir, "logos") + "/"
    if not os.path.exists(settings2):
        notify("settings2.xml not found", "Error")
        return False
    if not os.path.exists(cache):
        notify("cache folder not found", "Error")
        return False
    notify("Pushing to {} satellite(s)".format(len(satellites)))
    done = 0
    for ip in satellites:
        host = "root@%s" % ip
        try:
            if quiet(["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", host, 'echo "connected"']) != 0:
                log.warning("can't reach satellite %s", ip)
                continue
            call(["ssh", host, "mkdir -p " + remote_data + "cache"])
            if call(["scp", "-o", "ConnectTimeout=10", settings2, "%s:%s" % (host, remote_data)]) != 0:
                log.error("couldn't push settings2.xml to %s", ip)
                continue
            if os.path.exists(genres):
                if call(["scp", "-o", "ConnectTimeout=10", genres, "%s:%s" % (host, remote_data)]) != 0:
                    log.warning("couldn't push the excluded genres to %s", ip)
            result = call(["scp", "-r", "-o", "ConnectTimeout=10", cache, "%s:%s" % (host, remote_data)])
            if result != 0:
                log.error("couldn't push the cache to %s", ip)
                continue
            if os.path.exists(logos):
                call(["ssh", host, "mkdir -p " + remote_logos.rstrip("/")])
                logos_result = call(["scp", "-r", "-o", "ConnectTimeout=10", logos, "%s:%s" % (host, remote_logos)])
                if logos_result != 0:
                    log.warning("couldn't push the logos to %s", ip)
            else:
                log.warning("no logos folder: %s", logos)
            library = os.path.join(data_dir, "library.json")
            if os.path.exists(library):
                pushed = call(["scp", "-o", "ConnectTimeout=10", library, "%s:%slibrary.json.new" % (host, remote_data)])
                if pushed != 0 or call(["ssh", host, "mv -f %slibrary.json.new %slibrary.json" % (remote_data,
                                                                                               remote_data)]) != 0:
                    log.warning("couldn't push the library list to %s", ip)
            done += 1
        except Exception as error:                      # noqa: BLE001 - as Paragon TV: on to the next
            log.error("pushing to %s: %s", ip, error)
    log.info("push: %d of %d satellites updated", done, len(satellites))
    if done:
        notify("Updated {} satellite(s)".format(done), "Push Complete")
    else:
        notify("Failed to update satellites", "Push Failed")
    return done > 0


def master_preset_reader(config, paths=None, check_output=subprocess.check_output):
    """For the scheduler: day_setting -> the master's value for it (an int) or None; OSError if the master
    can't be read (get_master_preset_today)."""
    remote = (paths or {}).get("settings", LIBREELEC_SETTINGS)

    def read(day_setting):
        master = config.get("SatelliteMasterIP")
        if not master:
            return None
        try:
            output = check_output(["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", "root@%s" % master,
                                   "cat %s" % remote], stderr=subprocess.STDOUT)
        except (subprocess.CalledProcessError, OSError) as error:
            raise OSError("can't read the master's settings: %s" % error) from error
        if isinstance(output, bytes):
            output = output.decode("utf-8", "ignore")
        match = re.search(r'<setting id="{}"[^>]*?(?:value="(\d+)"|>\s*(\d+)\s*<)'.format(re.escape(day_setting)), output)
        if not match:
            log.warning("no %s in the master's settings", day_setting)
            return None
        return int(match.group(1) or match.group(2))

    return read
