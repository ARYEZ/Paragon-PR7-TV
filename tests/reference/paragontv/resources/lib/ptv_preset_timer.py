#!/usr/bin/python
# -*- coding: utf-8 -*-
"""
Paragon Rerack Timer - 10-Phase Macro System
Consolidated system with built-in maintenance and startup functionality
Phase 1: Initial Shutdown
Phase 2: Maintenance
Phase 5: Push to Satellites
Phase 10: Evening Startup (Final Phase)
"""

import os
import re
import subprocess
import time
import traceback
from datetime import datetime, timedelta

import xbmc
# xbmc.abortRequested global was removed in Kodi 19; use one reused Monitor.
_abort_monitor = xbmc.Monitor()
import xbmcaddon
import xbmcgui

# Plugin Info
ADDON_ID = "script.paragontv"
REAL_SETTINGS = xbmcaddon.Addon(id=ADDON_ID)
ADDON_NAME = REAL_SETTINGS.getAddonInfo("name")
ADDON_PATH = REAL_SETTINGS.getAddonInfo("path")
if isinstance(ADDON_PATH, bytes):
    ADDON_PATH = ADDON_PATH.decode("utf-8")


def log(msg, level=xbmc.LOGINFO):
    """Unified logging"""
    xbmc.log("[PTV Preset Timer] {}".format(msg), level)


def notify(message, heading="PTV Scheduler", icon="", time=5000, sound=True):
    """Display a notification with custom icon"""
    if icon == "":
        icon = os.path.join(ADDON_PATH, "scheduler_icon.png")
        if not os.path.exists(icon):
            icon = os.path.join(ADDON_PATH, "resources", "images", "icon.png")
        if not os.path.exists(icon):
            icon = xbmcgui.NOTIFICATION_INFO

    xbmcgui.Dialog().notification(heading, message, icon, time, sound)


class PresetRefreshTimer:
    def __init__(self):
        self.running = True
        self.last_phase_trigger = {}
        self.preset_names = ["Alpha", "Omega", "Delta", "Epsilon", "Gamma", "Sigma", "Omicron", "Theta", "Lambda", "Zeta"]

        # Satellite presets have no maintenance phase; they anchor at Phase 2.
        self.satellite_presets = ["Sigma", "Omicron", "Theta", "Lambda", "Zeta"]

        # Satellite Mode: on a satellite, the day's satellite preset is derived
        # from whatever master preset is scheduled on the master box.
        self.master_to_satellite = {
            "Alpha":   "Sigma",
            "Omega":   "Omicron",
            "Delta":   "Theta",
            "Epsilon": "Lambda",
            "Gamma":   "Zeta",
        }

        # Cache of the satellite preset resolved from the master (per calendar day)
        # so we don't SSH to the master on every 10s loop iteration.
        self._sat_cache_date = None
        self._sat_cache_preset = None

        # Cache of the fully-built preset config, per calendar day. The phase
        # times are hardcoded and the per-phase settings change rarely, so
        # rebuilding this from ~28 settings reads on every 10s tick is waste;
        # build it once per preset per day instead. Cleared when the day rolls
        # over (and on any Kodi restart, which picks up settings changes).
        self._config_cache = {}
        self._config_cache_date = None

        # Which phases a satellite's offsets fill. A satellite has neither
        # the maintenance phase nor the push: the first is the master's work,
        # done once for everyone, and the second is by definition the thing a
        # master does TO a satellite. Both are left without a time rather than
        # given one that does nothing, so that a phase with no time is the
        # single way of saying "this box does not do that".
        self.satellite_phases = (3, 5, 6, 7, 8, 9)

        # Hardcoded phase offsets in minutes from anchor phase
        # Master presets: anchor = Phase 1, offsets for Phases 2-9
        # Satellite presets: anchor = Phase 2, offsets for Phases 3 and 5-9
        # Zeta mirrors Gamma's clock times. Sigma keeps Alpha's from the first
        # wake onward but starts up later, so that it comes up after Alpha has
        # pushed rather than before it. Its push offset is negative because a
        # satellite never pushes -- the phase is inert there, and the time is
        # only carried so the phase has one.
        self.phase_offsets = {
            "Alpha":   [40, 60, 65, 105, 255, 795, 855, 885],
            "Omega":   [40, 60, 65, 105, 315, 855, 885, 930],
            "Delta":   [40, 60, 65, 105, 435, 525, 735, 765],
            "Epsilon": [40, 60, 65, 105, 315, 435, 675, 705],
            "Gamma":   [30, 50, 60, 65, 385, 475, 685, 725],
            "Sigma":   [10, 20, 170, 710, 770, 800],
            "Omicron": [10, 30, 240, 780, 810, 855],
            "Theta":   [10, 30, 360, 450, 660, 690],
            "Lambda":  [10, 30, 240, 360, 600, 630],
            "Zeta":    [20, 35, 355, 445, 655, 695],
        }

        # Enforced phase anchor times - the single source of truth for timing.
        # These are hardcoded (NOT read from settings) so the master/satellite
        # schedule can never drift. Masters anchor at Maintenance (Phase 1 time);
        # satellites anchor at First Startup (Phase 2 time). All other phase
        # times derive from anchor + the offsets above.
        # The matching settings.xml time fields are disabled and exist only as
        # a read-only reference - keep them in sync with these values.
        self.anchor_times = {
            "Alpha":   "03:00",
            "Omega":   "05:00",
            "Delta":   "05:00",
            "Epsilon": "05:00",
            "Gamma":   "05:50",
            "Sigma":   "04:25",
            "Omicron": "06:15",
            "Theta":   "06:15",
            "Lambda":  "06:15",
            "Zeta":    "06:20",
        }
        # Enforced Initial Shutdown (Phase 1) times, likewise hardcoded.
        self.shutdown_times = {
            "Alpha":   "00:30",
            "Omega":   "01:30",
            "Delta":   "03:30",
            "Epsilon": "03:30",
            "Gamma":   "03:30",
            "Sigma":   "01:30",
            "Omicron": "03:30",
            "Theta":   "04:30",
            "Lambda":  "04:30",
            "Zeta":    "03:30",
        }

        log("PTV Paragon Rerack Timer (10-Phase Consolidated System) initialized", xbmc.LOGINFO)

    def get_todays_preset(self):
        """Get which preset should run today"""
        weekday = datetime.now().weekday()  # 0=Monday, 6=Sunday

        # Satellite Mode: ignore the local weekly schedule and follow the master.
        if REAL_SETTINGS.getSetting("SatelliteMode") == "true":
            return self.resolve_satellite_preset()

        day_map = {
            0: "MondayPreset",
            1: "TuesdayPreset",
            2: "WednesdayPreset",
            3: "ThursdayPreset",
            4: "FridayPreset",
            5: "SaturdayPreset",
            6: "SundayPreset",
        }

        day_names = [
            "Monday", "Tuesday", "Wednesday", "Thursday", 
            "Friday", "Saturday", "Sunday"
        ]

        setting_name = day_map[weekday]
        preset_value_str = REAL_SETTINGS.getSetting(setting_name) or "0"
        preset_value = int(preset_value_str)

        if preset_value == 0:
            log("No preset scheduled for {}".format(day_names[weekday]))
            return None
        elif preset_value <= len(self.preset_names):
            preset_name = self.preset_names[preset_value - 1]
            log("Today's preset for {}: {} (index={})".format(day_names[weekday], preset_name, preset_value - 1), xbmc.LOGINFO)
            return preset_name
        else:
            log("Invalid preset value {} for {}".format(preset_value, day_names[weekday]), xbmc.LOGERROR)
            return None

    def get_master_preset_today(self):
        """Read today's scheduled preset from the master box over SSH.

        Returns the master preset NAME (e.g. "Alpha") or None on any failure.
        Sets self._master_unreachable when the SSH read itself failed (worth
        retrying), as opposed to an answer of "nothing today".
        """
        self._master_unreachable = False
        master_ip = REAL_SETTINGS.getSetting("SatelliteMasterIP")
        if not master_ip:
            log("Satellite Mode: no Master IP configured", xbmc.LOGWARNING)
            return None

        day_settings = [
            "MondayPreset", "TuesdayPreset", "WednesdayPreset", "ThursdayPreset",
            "FridayPreset", "SaturdayPreset", "SundayPreset",
        ]
        setting_name = day_settings[datetime.now().weekday()]
        # Kodi stores addon settings (MondayPreset, etc.) in settings.xml -
        # NOT the addon's custom settings2.xml channel-config file.
        remote_settings = "/storage/.kodi/userdata/addon_data/script.paragontv/settings.xml"

        try:
            cmd = ["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes",
                   "root@{}".format(master_ip), "cat {}".format(remote_settings)]
            output = subprocess.check_output(cmd, stderr=subprocess.STDOUT)
            if isinstance(output, bytes):
                output = output.decode("utf-8", "ignore")
        except Exception as e:
            log("Satellite Mode: failed to read master settings from {}: {}".format(master_ip, e), xbmc.LOGERROR)
            self._master_unreachable = True
            return None

        # Handle both Kodi storage formats:
        #   <setting id="MondayPreset">1</setting>   and
        #   <setting id="MondayPreset" value="1" />
        match = re.search(
            r'<setting id="{}"[^>]*?(?:value="(\d+)"|>\s*(\d+)\s*<)'.format(re.escape(setting_name)),
            output)
        if not match:
            log("Satellite Mode: could not find {} in master settings".format(setting_name), xbmc.LOGWARNING)
            return None

        preset_value = int(match.group(1) or match.group(2))
        if preset_value < 1 or preset_value > len(self.preset_names):
            log("Satellite Mode: master has no preset scheduled today (value={})".format(preset_value), xbmc.LOGINFO)
            return None

        master_preset = self.preset_names[preset_value - 1]
        log("Satellite Mode: master preset for today is {}".format(master_preset), xbmc.LOGINFO)
        return master_preset

    def resolve_satellite_preset(self):
        """Map the master's scheduled preset to this satellite's preset.

        Result is cached per calendar day to avoid an SSH round-trip on every
        timer loop iteration.
        """
        today = datetime.now().strftime("%Y-%m-%d")
        if self._sat_cache_date == today:
            return self._sat_cache_preset

        # A failed lookup is retried every 10 minutes rather than cached for
        # the day: the first one comes ~30 s after Kodi starts, often before
        # the network is up, and one failure used to idle the satellite until
        # midnight. A real answer (including "nothing paired") is still cached.
        retry_at = getattr(self, "_sat_retry_at", None)
        if retry_at is not None and time.time() < retry_at:
            return None

        master_preset = self.get_master_preset_today()
        satellite_preset = self.master_to_satellite.get(master_preset) if master_preset else None

        if satellite_preset:
            log("Satellite Mode: running {} (paired with master {})".format(satellite_preset, master_preset), xbmc.LOGINFO)
        elif master_preset:
            log("Satellite Mode: no satellite preset paired with master {} - idle today".format(master_preset), xbmc.LOGINFO)
        elif getattr(self, "_master_unreachable", False):
            log("Satellite Mode: master unreachable - retrying in 10 minutes", xbmc.LOGWARNING)
            self._sat_retry_at = time.time() + 600
            return None
        else:
            log("Satellite Mode: master preset unavailable - idle today", xbmc.LOGWARNING)

        # Cache the outcome (including "nothing paired") for the rest of the day.
        self._sat_retry_at = None
        self._sat_cache_date = today
        self._sat_cache_preset = satellite_preset
        return satellite_preset

    def compute_phase_times(self, preset_name, anchor_time):
        """Compute all phase times from anchor time using hardcoded offsets"""
        if not anchor_time:
            return None

        hour, minute = anchor_time.split(":")
        anchor_dt = datetime.now().replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)
        offsets = self.phase_offsets[preset_name]
        is_satellite = preset_name in self.satellite_presets

        times = {}
        if is_satellite:
            # Satellite: anchor is Phase 2, offsets are for Phases 3 and 5-9.
            # Phase 4 is the push, which a satellite does not do, so it is
            # left out entirely rather than given a time nothing acts on.
            times[2] = anchor_time
            for i, offset in enumerate(offsets):
                phase_dt = anchor_dt + timedelta(minutes=offset)
                times[self.satellite_phases[i]] = phase_dt.strftime("%H:%M")
        else:
            # Master: anchor is Phase 1, offsets are for Phases 2-9
            times[1] = anchor_time
            for i, offset in enumerate(offsets):
                phase_dt = anchor_dt + timedelta(minutes=offset)
                times[2 + i] = phase_dt.strftime("%H:%M")

        return times

    def get_preset_config(self, preset_name):
        """Get configuration for all phases of a named preset"""
        if preset_name not in self.preset_names:
            return None

        # Serve today's already-built config if we have it (see __init__).
        today = datetime.now().date()
        if self._config_cache_date != today:
            self._config_cache = {}
            self._config_cache_date = today
        cached = self._config_cache.get(preset_name)
        if cached is not None:
            return cached

        config = {
            "name": preset_name,
            "description": REAL_SETTINGS.getSetting("{}Description".format(preset_name)) or preset_name,
        }

        is_satellite = preset_name in self.satellite_presets

        # Anchor time is hardcoded (enforced) - not read from settings.
        anchor_time = self.anchor_times.get(preset_name)

        phase_times = self.compute_phase_times(preset_name, anchor_time)
        if not phase_times:
            log("No anchor time configured for preset {}".format(preset_name), xbmc.LOGERROR)
            return None

        log("Computed phase times for {}: {}".format(preset_name, phase_times), xbmc.LOGINFO)

        # Shutdown phase (Phase 1) - all presets. Time is hardcoded (enforced).
        shutdown_time = self.shutdown_times.get(preset_name, "")
        config["shutdown"] = {
            "time": shutdown_time if shutdown_time else "",
            "action": int(REAL_SETTINGS.getSetting("{}ShutdownAction".format(preset_name)) or "0"),
        }

        # Maintenance phase (Phase 2) - only for master presets
        if not is_satellite:
            config["phase1"] = {
                "time": phase_times[1],
                "nfo_bumpers": REAL_SETTINGS.getSetting("{}Phase1NFOBumpers".format(preset_name)) == "true",
                "nfo_movies": REAL_SETTINGS.getSetting("{}Phase1NFOMovies".format(preset_name)) == "true",
                "nfo_television": REAL_SETTINGS.getSetting("{}Phase1NFOTelevision".format(preset_name)) == "true",
                "video_library": REAL_SETTINGS.getSetting("{}Phase1VideoLibrary".format(preset_name)) == "true",
                "clean_video": REAL_SETTINGS.getSetting("{}Phase1CleanVideo".format(preset_name)) == "true",
                "music_library": REAL_SETTINGS.getSetting("{}Phase1MusicLibrary".format(preset_name)) == "true",
                "clean_music": REAL_SETTINGS.getSetting("{}Phase1CleanMusic".format(preset_name)) == "true",
                "force_reset": REAL_SETTINGS.getSetting("{}Phase1ForceReset".format(preset_name)) == "true",
                "organize_channels": REAL_SETTINGS.getSetting("{}Phase1OrganizeChannels".format(preset_name)) == "true",
                "reload_config": REAL_SETTINGS.getSetting("{}Phase1ReloadConfig".format(preset_name)) == "true",
            }

        # Phases 2-9 - times computed from offsets, other settings from user config
        config["phase2"] = {
            "time": phase_times[2],
            "enable_channel": REAL_SETTINGS.getSetting("{}Phase2EnableChannel".format(preset_name)) == "true",
            "start_channel": REAL_SETTINGS.getSetting("{}Phase2StartChannel".format(preset_name)),
            "volume_level": REAL_SETTINGS.getSetting("{}Phase2VolumeLevel".format(preset_name)),
        }
        config["phase3"] = {
            "time": phase_times[3],
            "action": int(REAL_SETTINGS.getSetting("{}Phase3Action".format(preset_name)) or "0"),
        }
        config["phase4"] = {
            "time": phase_times.get(4, ""),
            "enable": REAL_SETTINGS.getSetting("{}Phase4Enable".format(preset_name)) == "true",
        }
        config["phase5"] = {
            "time": phase_times[5],
            "enable_channel": REAL_SETTINGS.getSetting("{}Phase5EnableChannel".format(preset_name)) == "true",
            "start_channel": REAL_SETTINGS.getSetting("{}Phase5StartChannel".format(preset_name)),
            "volume_level": REAL_SETTINGS.getSetting("{}Phase5VolumeLevel".format(preset_name)),
        }
        config["phase6"] = {
            "time": phase_times[6],
            "action": int(REAL_SETTINGS.getSetting("{}Phase6Action".format(preset_name)) or "0"),
        }
        config["phase7"] = {
            "time": phase_times[7],
            "enable_channel": REAL_SETTINGS.getSetting("{}Phase7EnableChannel".format(preset_name)) == "true",
            "start_channel": REAL_SETTINGS.getSetting("{}Phase7StartChannel".format(preset_name)),
            "volume_level": REAL_SETTINGS.getSetting("{}Phase7VolumeLevel".format(preset_name)),
        }
        config["phase8"] = {
            "time": phase_times[8],
            "action": int(REAL_SETTINGS.getSetting("{}Phase8Action".format(preset_name)) or "0"),
        }
        config["phase9"] = {
            "time": phase_times[9],
            "enable_channel": REAL_SETTINGS.getSetting("{}Phase9EnableChannel".format(preset_name)) == "true",
            "start_channel": REAL_SETTINGS.getSetting("{}Phase9StartChannel".format(preset_name)),
            "volume_level": REAL_SETTINGS.getSetting("{}Phase9VolumeLevel".format(preset_name)),
        }

        self._config_cache[preset_name] = config
        return config

    def check_phase_trigger(self, preset_name, phase_num, phase_time):
        """Check if a specific phase should trigger"""
        if not phase_time:
            return False

        now = datetime.now()
        hour, minute = phase_time.split(":")
        phase_dt = now.replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)

        # Check if within 30 second window
        time_diff = abs((now - phase_dt).total_seconds())
        if time_diff <= 30:
            # Check cooldown
            phase_key = "{}_phase{}_{}_{}".format(
                preset_name, phase_num, now.strftime("%Y%m%d"), phase_time.replace(":", "")
            )

            if phase_key in self.last_phase_trigger:
                last_trigger = self.last_phase_trigger[phase_key]
                if (now - last_trigger).total_seconds() < 120:  # 2 minute cooldown
                    return False

            self.last_phase_trigger[phase_key] = now
            return True

        return False

    def phase_passed_since(self, phase_time, since):
        """True if phase_time's next occurrence after `since` is already past
        its 30 s trigger window. Measured from `since` (not today's date), so
        a startup just after midnight following a late maintenance counts."""
        if not phase_time:
            return False
        try:
            hour, minute = phase_time.split(":")
            phase_dt = since.replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)
        except Exception:
            return False
        if phase_dt < since:
            phase_dt += timedelta(days=1)
        return datetime.now() > phase_dt + timedelta(seconds=30)

    def execute_initial_shutdown(self, config):
        """Execute Phase 1 - Initial Shutdown before maintenance"""
        log("Executing Phase 1 (Initial Shutdown) for preset: {}".format(config["name"]), xbmc.LOGERROR)

        notify("Phase 1: Shutdown - {}".format(config["name"]), "PTV Preset Timer")

        action = config["shutdown"]["action"]
        shutdown_script = os.path.join(ADDON_PATH, "resources", "lib", "ptv_shutdown_action.py")
        xbmc.executebuiltin("RunScript({}, {})".format(shutdown_script, action))

        log("Phase 1 initial shutdown triggered (action: {})".format(action), xbmc.LOGERROR)

    def script_lock_path(self, script_name):
        return os.path.join(ADDON_PATH, "resources", "lib", "{}.lock".format(script_name))

    def arm_script_lock(self, script_name):
        """Create the script's lock as "pending" just before its RunScript.

        The script overwrites it with "running" when it starts and removes it
        when it ends, so wait_for_script waits on a file that exists from the
        start. It used to wait a fixed 3 s for the script to create the lock
        itself and check once: a renamer slow to start (a busy box) had no
        lock yet, was taken as finished, and the next one ran alongside it.
        """
        try:
            with open(self.script_lock_path(script_name), "w") as f:
                f.write("pending")
        except Exception as e:
            log("Could not create lock for {}: {}".format(script_name, e), xbmc.LOGERROR)

    def wait_for_script(self, script_name, start_wait=60, stall_wait=600):
        """Wait for a RunScript (armed with arm_script_lock) to finish.

        Done when the script removes its lock. Gives up -- and removes the
        lock -- if the script hasn't started within start_wait seconds (the
        lock still says "pending"), or once a running script's lock has gone
        stall_wait seconds without its heartbeat (the renamers touch it as
        they work). There is no cap on a script that is still making progress:
        a fixed 600 s used to cut off a large NFS library mid-run.
        """
        lock_file = self.script_lock_path(script_name)

        waited = 0
        while os.path.exists(lock_file) and not _abort_monitor.abortRequested():
            try:
                with open(lock_file, "r") as f:
                    state = f.read().strip()
                idle = time.time() - os.path.getmtime(lock_file)
            except Exception:
                # Removed between the exists() and the read: finished
                break

            if state == "pending" and waited >= start_wait:
                log("{} did not start within {} seconds; moving on".format(script_name, start_wait), xbmc.LOGERROR)
                break

            if state != "pending" and idle >= stall_wait:
                log("{} made no progress for {} seconds; moving on".format(script_name, int(idle)), xbmc.LOGERROR)
                break

            if _abort_monitor.waitForAbort(5):
                return
            waited += 5
            if waited % 30 == 0:
                log("Waiting for {} to finish ({} sec elapsed)".format(script_name, waited), xbmc.LOGERROR)
        else:
            return

        try:
            os.remove(lock_file)
        except Exception:
            pass

    def execute_phase1_maintenance(self, config):
        """Execute Phase 2 - Maintenance with built-in functionality"""
        log("Executing Phase 2 (Maintenance) for preset: {}".format(config["name"]), xbmc.LOGERROR)

        notify("Phase 2: Maintenance - {}".format(config["name"]), "PTV Preset Timer")
        
        phase1 = config["phase1"]
        tasks_completed = []
        show_notification = True  # Always show notifications for preset maintenance

        # 1. NFO Rename - Bumpers
        if phase1["nfo_bumpers"]:
            log("Running NFO renamer for Bumpers", xbmc.LOGERROR)
            if show_notification:
                notify("Renaming Bumper files...")

            bumpers_dir = REAL_SETTINGS.getSetting("NFOBumpersPath")
            if bumpers_dir:
                nfo_script = os.path.join(ADDON_PATH, "resources", "lib", "nfo_renamer_bumpers.py")
                if os.path.exists(nfo_script):
                    self.arm_script_lock("nfo_renamer_bumpers")
                    xbmc.executebuiltin("RunScript({}, {}, --silent)".format(nfo_script, bumpers_dir))
                    self.wait_for_script("nfo_renamer_bumpers")
                    tasks_completed.append("Bumpers Renamed")
                else:
                    log("NFO renamer bumpers script not found: {}".format(nfo_script))
            else:
                log("Bumpers directory not configured")

        # 2. NFO Rename - Movies
        if phase1["nfo_movies"]:
            log("Running NFO renamer for Movies", xbmc.LOGERROR)
            if show_notification:
                notify("Renaming Movie files...")

            movies_dir = REAL_SETTINGS.getSetting("NFOMoviesPath")
            if movies_dir:
                nfo_script = os.path.join(ADDON_PATH, "resources", "lib", "nfo_renamer_movies.py")
                if os.path.exists(nfo_script):
                    self.arm_script_lock("nfo_renamer_movies")
                    xbmc.executebuiltin("RunScript({}, {}, --recursive, --silent)".format(nfo_script, movies_dir))
                    self.wait_for_script("nfo_renamer_movies")
                    tasks_completed.append("Movies Renamed")
                else:
                    log("NFO renamer movies script not found: {}".format(nfo_script))
            else:
                log("Movies directory not configured")

        # 3. NFO Rename - Television
        if phase1["nfo_television"]:
            log("Running NFO renamer for Television", xbmc.LOGERROR)
            if show_notification:
                notify("Renaming TV Show files...")

            tv_dir = REAL_SETTINGS.getSetting("NFOTelevisionPath")
            if tv_dir:
                nfo_script = os.path.join(ADDON_PATH, "resources", "lib", "nfo_renamer_television.py")
                if os.path.exists(nfo_script):
                    self.arm_script_lock("nfo_renamer_television")
                    xbmc.executebuiltin("RunScript({}, {}, --recursive, --silent)".format(nfo_script, tv_dir))
                    self.wait_for_script("nfo_renamer_television")
                    tasks_completed.append("TV Shows Renamed")
                else:
                    log("NFO renamer television script not found: {}".format(nfo_script))
            else:
                log("Television directory not configured")

        # 4. Update Video Library
        if phase1["video_library"]:
            log("Updating video library", xbmc.LOGERROR)
            if show_notification:
                notify("Updating video library...")
            
            xbmc.executebuiltin("UpdateLibrary(video)")
            xbmc.sleep(5000)
            
            max_wait = 300
            waited = 0
            # waitForAbort, not xbmc.sleep: returns at once when Kodi is
            # shutting down instead of holding it up for up to 300 s
            while xbmc.getCondVisibility("Library.IsScanningVideo") and waited < max_wait:
                if _abort_monitor.waitForAbort(1):
                    break
                waited += 1
            
            tasks_completed.append("Video Library Updated")

            # Clean video library if enabled
            if phase1["clean_video"]:
                log("Cleaning video library", xbmc.LOGERROR)
                if show_notification:
                    notify("Cleaning video library...")
                
                xbmc.executebuiltin("CleanLibrary(video)")
                xbmc.sleep(5000)
                
                waited = 0
                while xbmc.getCondVisibility("Library.IsScanningVideo") and waited < max_wait:
                    if _abort_monitor.waitForAbort(1):
                        break
                    waited += 1
                
                tasks_completed.append("Video Library Cleaned")

        # 5. Update Music Library
        if phase1["music_library"]:
            log("Updating music library", xbmc.LOGERROR)
            if show_notification:
                notify("Updating music library...")
            
            xbmc.executebuiltin("UpdateLibrary(music)")
            xbmc.sleep(5000)
            
            max_wait = 300
            waited = 0
            # waitForAbort, not xbmc.sleep: returns at once when Kodi is
            # shutting down instead of holding it up for up to 300 s
            while xbmc.getCondVisibility("Library.IsScanningMusic") and waited < max_wait:
                if _abort_monitor.waitForAbort(1):
                    break
                waited += 1
            
            tasks_completed.append("Music Library Updated")

            # Clean music library if enabled
            if phase1["clean_music"]:
                log("Cleaning music library", xbmc.LOGERROR)
                if show_notification:
                    notify("Cleaning music library...")
                
                xbmc.executebuiltin("CleanLibrary(music)")
                xbmc.sleep(5000)
                
                waited = 0
                while xbmc.getCondVisibility("Library.IsScanningMusic") and waited < max_wait:
                    if _abort_monitor.waitForAbort(1):
                        break
                    waited += 1
                
                tasks_completed.append("Music Library Cleaned")

        # 6. Organize Channels
        if phase1["organize_channels"]:
            log("Running channel organizer", xbmc.LOGERROR)
            if show_notification:
                notify("Organizing channels...")
            
            # It lives in utilities/ (always has); resources/lib/ never had it,
            # so this step was skipped, logged only at LOGINFO.
            organizer_script = os.path.join(ADDON_PATH, "utilities", "channel_organizer.py")
            if os.path.exists(organizer_script):
                xbmc.executebuiltin("RunScript({}, --silent)".format(organizer_script))
                xbmc.sleep(2000)
                tasks_completed.append("Channels Organized")
            else:
                log("Channel organizer script not found: {}".format(organizer_script))

        # 7. Reload Configuration
        if phase1["reload_config"]:
            log("Running config reloader", xbmc.LOGERROR)
            if show_notification:
                notify("Reloading configuration...")
            
            # It lives in utilities/ (always has); resources/lib/ never had it,
            # so this step was skipped, logged only at LOGINFO.
            reloader_script = os.path.join(ADDON_PATH, "utilities", "config_reloader.py")
            if os.path.exists(reloader_script):
                xbmc.executebuiltin("RunScript({}, --silent)".format(reloader_script))
                xbmc.sleep(2000)
                tasks_completed.append("Config Reloaded")
            else:
                log("Config reloader script not found: {}".format(reloader_script))

        # 8. Force Channel Reset (Last)
        if phase1["force_reset"]:
            log("Setting force channel reset", xbmc.LOGERROR)
            REAL_SETTINGS.setSetting("ForceChannelReset", "true")
            tasks_completed.append("Channel Reset Flag Set")
            
            if show_notification:
                notify("Channel reset scheduled for next startup")

        # Log completion
        if tasks_completed:
            log("Maintenance completed. Tasks run: {}".format(", ".join(tasks_completed)))
            if show_notification:
                task_summary = ", ".join(tasks_completed[:3])
                if len(tasks_completed) > 3:
                    task_summary += "..."
                notify("Maintenance completed: {}".format(task_summary))
        else:
            log("No maintenance tasks were enabled for preset {}".format(config["name"]))

        # Update last run time
        now = datetime.now()
        REAL_SETTINGS.setSetting("LastMaintenanceRun", now.strftime("%Y-%m-%d %H:%M"))
        
        log("Phase 2 maintenance completed for preset {}".format(config["name"]), xbmc.LOGERROR)

    def execute_phase4_push(self, config):
        """Execute Phase 5 - Push to Satellites"""
        log("Executing Phase 5 (Push to Satellites) for preset: {}".format(config["name"]), xbmc.LOGERROR)

        # Satellite presets always skip push (they're for satellite systems only)
        if config["name"] in self.satellite_presets:
            log("Push skipped for {} preset (satellite-only preset)".format(config["name"]), xbmc.LOGINFO)
            return

        if not config["phase4"]["enable"]:
            log("Push disabled for preset {}".format(config["name"]))
            return

        icon_path = os.path.join(ADDON_PATH, "icon.png")
        notify("Phase 5: Pushing to satellites - {}".format(config["name"]), "PTV Preset Timer", icon_path)
        
        push_script = os.path.join(ADDON_PATH, "resources", "lib", "ptv_push_to_satellites.py")
        
        if os.path.exists(push_script):
            try:
                xbmc.executebuiltin("RunScript({})".format(push_script))
                log("Launched push to satellites script", xbmc.LOGERROR)
            except Exception as e:
                log("Error launching push script: {}".format(e), xbmc.LOGERROR)
                notify("Failed to launch push script", "PTV Preset Timer")
        else:
            log("Push script not found: {}".format(push_script), xbmc.LOGERROR)
            notify("Push script not found", "PTV Preset Timer")

    def wait_for_ptv_ready(self, max_wait):
        """Wait up to max_wait seconds for PTV to finish starting (PTV.Ready).
        Already set when PTV was running before this launch (the new launch
        just exits as a second instance), so that case returns at once."""
        home = xbmcgui.Window(10000)
        if _abort_monitor.waitForAbort(3):
            return False
        waited = 3
        while waited < max_wait:
            if home.getProperty("PTV.Ready") == "true":
                log("PTV ready after {} seconds".format(waited), xbmc.LOGERROR)
                return True
            if _abort_monitor.waitForAbort(2):
                return False
            waited += 2
        return home.getProperty("PTV.Ready") == "true"

    def execute_startup_phase(self, config, phase_num, phase_data, phase_name):
        """Generic startup phase execution for phases 2, 5, 7, 9"""
        display_num = phase_num + 1
        log("Executing Phase {} ({}) for preset: {}".format(display_num, phase_name, config["name"]), xbmc.LOGERROR)

        notify("Phase {}: {} - {}".format(display_num, phase_name, config["name"]), "PTV Preset Timer")

        # Check if ForceChannelReset is enabled (from maintenance phase)
        # For satellite presets, since there's no maintenance, ForceChannelReset won't be set
        force_reset = REAL_SETTINGS.getSetting("ForceChannelReset") == "true" if phase_num == 2 else False

        if force_reset:
            log("Channel rebuild in progress - launching PTV without channel tuning", xbmc.LOGERROR)
            REAL_SETTINGS.setSetting("PresetRebuildMode", "true")

        tune = bool(not force_reset and phase_data["enable_channel"] and phase_data["start_channel"])

        # Launch PTV
        log("Launching PTV...", xbmc.LOGERROR)
        xbmc.executebuiltin("RunScript(script.paragontv)")

        if tune:
            # Wait until PTV takes keys (it sets PTV.Ready at the end of its
            # startup). A fixed 15 s used to be the wait: a cold start loading
            # every channel takes longer, the digits were dropped, and PTV
            # stayed on the channel it opened on.
            ready = self.wait_for_ptv_ready(900)
            if not ready:
                log("PTV not ready after 15 minutes - not tuning", xbmc.LOGERROR)
                tune = False
            else:
                xbmc.sleep(1000)
        else:
            # Wait for PTV to initialize
            xbmc.sleep(15000)  # 15 seconds

        # Handle channel tuning if not in rebuild mode
        if tune:
            channel_num = phase_data["start_channel"].strip()
            log("Tuning to channel: {}".format(channel_num), xbmc.LOGERROR)

            # Send channel digits
            for digit in channel_num:
                xbmc.executebuiltin("Action(Number{})".format(digit))
                log("Sent digit: {}".format(digit), xbmc.LOGERROR)
                xbmc.sleep(1000)

            # Confirm channel
            xbmc.sleep(2000)
            xbmc.executebuiltin("Action(Select)")

        # Set volume if specified
        if phase_data["volume_level"]:
            try:
                vol_percent = int(phase_data["volume_level"])
                xbmc.executebuiltin("SetVolume({})".format(vol_percent))
                log("Set volume to {}%".format(vol_percent), xbmc.LOGERROR)
            except:
                pass

        # Clear force reset flag after phase 5 (first wake)
        if phase_num == 5:
            REAL_SETTINGS.setSetting("ForceChannelReset", "false")

        # Show completion for final phase (phase 9/10)
        if phase_num == 9:
            notify("Final startup complete: {}".format(config["name"]), "PTV Preset Timer")
            log("Phase {} final startup completed - {} preset sequence finished".format(display_num, config["name"]), xbmc.LOGERROR)

        log("Phase {} startup completed".format(display_num), xbmc.LOGERROR)

    def execute_shutdown_phase(self, config, phase_num, phase_data, phase_name):
        """Generic shutdown phase execution for phases 3, 6, 8"""
        display_num = phase_num + 1
        log("Executing Phase {} ({}) for preset: {}".format(display_num, phase_name, config["name"]), xbmc.LOGERROR)

        notify("Phase {}: {} - {}".format(display_num, phase_name, config["name"]), "PTV Preset Timer")

        action = phase_data["action"]  # 0=Blackout, 1=Normal

        # Execute shutdown action script
        shutdown_script = os.path.join(ADDON_PATH, "resources", "lib", "ptv_shutdown_action.py")
        xbmc.executebuiltin("RunScript({}, {})".format(shutdown_script, action))

        # Clear rebuild mode flag on first shutdown after maintenance
        if phase_num == 3:
            REAL_SETTINGS.setSetting("PresetRebuildMode", "false")

        log("Phase {} shutdown triggered (action: {})".format(display_num, action), xbmc.LOGERROR)

    def check_phases(self):
        """Check all phases for today's preset"""
        try:
            preset_name = self.get_todays_preset()
            if not preset_name:
                return

            config = self.get_preset_config(preset_name)
            if not config:
                log("Failed to get config for preset: {}".format(preset_name))
                return

            # Phase 1: Initial Shutdown (all presets)
            if "shutdown" in config and config["shutdown"]["time"]:
                if self.check_phase_trigger(preset_name, 0, config["shutdown"]["time"]):
                    self.execute_initial_shutdown(config)

            # Phase 2: Maintenance (master presets only)
            if "phase1" in config and self.check_phase_trigger(preset_name, 1, config["phase1"]["time"]):
                maintenance_start = datetime.now()
                self.execute_phase1_maintenance(config)

                # Maintenance blocks this loop, and a phase only fires within
                # 30 s of its time -- so a maintenance run that outlasted First
                # Startup's time used to skip that day's startup. Start it now.
                if self.phase_passed_since(config["phase2"]["time"], maintenance_start):
                    log("Maintenance ran past First Startup ({}); starting now".format(
                        config["phase2"]["time"]), xbmc.LOGERROR)
                    self.execute_startup_phase(config, 2, config["phase2"], "First Startup")
                    return

            # Phases 3-10 (master) / Phases 2-9 (satellite)
            if self.check_phase_trigger(preset_name, 2, config["phase2"]["time"]):
                self.execute_startup_phase(config, 2, config["phase2"], "First Startup")

            elif self.check_phase_trigger(preset_name, 3, config["phase3"]["time"]):
                self.execute_shutdown_phase(config, 3, config["phase3"], "First Shutdown")

            elif self.check_phase_trigger(preset_name, 4, config["phase4"]["time"]):
                self.execute_phase4_push(config)

            elif self.check_phase_trigger(preset_name, 5, config["phase5"]["time"]):
                self.execute_startup_phase(config, 5, config["phase5"], "First Wake")

            elif self.check_phase_trigger(preset_name, 6, config["phase6"]["time"]):
                self.execute_shutdown_phase(config, 6, config["phase6"], "Second Shutdown")

            elif self.check_phase_trigger(preset_name, 7, config["phase7"]["time"]):
                self.execute_startup_phase(config, 7, config["phase7"], "Second Startup")

            elif self.check_phase_trigger(preset_name, 8, config["phase8"]["time"]):
                self.execute_shutdown_phase(config, 8, config["phase8"], "Third Shutdown")

            elif self.check_phase_trigger(preset_name, 9, config["phase9"]["time"]):
                self.execute_startup_phase(config, 9, config["phase9"], "Evening Startup")

        except Exception as e:
            log("Error checking phases: {}".format(str(e)), xbmc.LOGERROR)
            log(traceback.format_exc(), xbmc.LOGERROR)

    def run(self):
        """Main timer loop"""
        # Let Kodi finish loading add-ons before this thread does any work.
        # At startup the main thread holds the Python 2 import lock while it
        # imports every add-on; if this thread triggers a lazy stdlib import
        # in that window (e.g. time, pulled in by subprocess during
        # check_phases) Python 2 raises "Failed to import time because the
        # import lock is held by another thread" and the timer dies. Waiting
        # past the startup import phase avoids the race. Phases are checked on
        # a clock, so a short delay costs nothing.
        if _abort_monitor.waitForAbort(30):
            return

        log("Starting PTV Paragon Rerack Timer (10-Phase Consolidated System)", xbmc.LOGINFO)

        notify("10-Phase preset system started", "PTV Preset Timer", time=3000)

        preset_name = self.get_todays_preset()
        if preset_name:
            xbmc.sleep(3000)
            notify("Today's preset: {}".format(preset_name), "PTV Preset Timer", time=3000)

        while self.running and not _abort_monitor.abortRequested():
            try:
                if (REAL_SETTINGS.getSetting("EnablePresetSystem") == "true"
                        or REAL_SETTINGS.getSetting("SatelliteMode") == "true"):
                    self.check_phases()

                if _abort_monitor.waitForAbort(10):
                    break

            except Exception as e:
                log("Error in timer loop: {}".format(str(e)), xbmc.LOGERROR)
                if _abort_monitor.waitForAbort(30):
                    break

        log("PTV Paragon Rerack Timer stopped", xbmc.LOGINFO)

    def stop(self):
        """Stop the timer"""
        self.running = False


# Main execution
if __name__ == "__main__":
    preset_timer = PresetRefreshTimer()

    try:
        preset_timer.run()
    except Exception as e:
        log("Fatal error in preset timer: {}".format(str(e)), xbmc.LOGERROR)
        notify("Error: {}".format(str(e)), "PTV Preset Timer", time=5000)
    finally:
        preset_timer.stop()