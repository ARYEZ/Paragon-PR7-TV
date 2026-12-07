"""The day plan: Paragon TV's presets (Alpha ... Zeta) and their ten phases.

Ported from Paragon TV's ptv_preset_timer.py. Which preset runs is chosen
per weekday (MondayPreset ... SundayPreset: 0 none, 1 Alpha, 2 Omega, 3 Delta,
4 Epsilon, 5 Gamma, 6 Sigma, 7 Omicron, 8 Theta, 9 Lambda, 10 Zeta); a
satellite (SatelliteMode) runs the partner of the master's preset for today
(Alpha -> Sigma, Omega -> Omicron, Delta -> Theta, Epsilon -> Lambda,
Gamma -> Zeta). The times are Paragon TV's fixed ones: a master's phases
start from its maintenance time, a satellite's from its first startup, at
fixed offsets, plus a fixed initial (overnight) shutdown.

    phase 0  Initial Shutdown   stop the TV (overnight)
    phase 1  Maintenance        masters: renamers, library scans, rebuild flag
    phase 2  First Startup      start the TV (rebuilding when maintenance asked)
    phase 3  First Shutdown
    phase 4  Push               masters: channels to the satellites
    phase 5  First Wake         start the TV on a channel
    phase 6  Second Shutdown
    phase 7  Second Startup
    phase 8  Third Shutdown
    phase 9  Evening Startup

A phase is due within 30 s either side of its time (Paragon TV checked every
10 s), once a day. The scheduler only says what's due; the app does it, and
none of it means restarting or killing anything. Paragon TV's shutdown
"actions" (0 Blackout, 1 Normal) ran the same key presses: both stop the TV.

Maintenance kept Paragon TV's timer busy until it finished, so phases due in
the meantime were missed, except First Startup, which ran as soon as
maintenance was done. The app reports maintenance finished with
maintenance_done(); the same holds here.
"""

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta

log = logging.getLogger("pr7tv.schedule")

PRESETS = ("Alpha", "Omega", "Delta", "Epsilon", "Gamma", "Sigma", "Omicron", "Theta", "Lambda", "Zeta")
SATELLITE_PRESETS = ("Sigma", "Omicron", "Theta", "Lambda", "Zeta")
MASTER_TO_SATELLITE = {"Alpha": "Sigma", "Omega": "Omicron", "Delta": "Theta",
                       "Epsilon": "Lambda", "Gamma": "Zeta"}
DAY_SETTINGS = ("MondayPreset", "TuesdayPreset", "WednesdayPreset", "ThursdayPreset",
                "FridayPreset", "SaturdayPreset", "SundayPreset")
SATELLITE_PHASES = (3, 5, 6, 7, 8, 9)

# Minutes from the anchor: a master's phases 2-9, a satellite's 3 and 5-9.
OFFSETS = {
    "Alpha": (40, 60, 65, 105, 255, 795, 855, 885),
    "Omega": (40, 60, 65, 105, 315, 855, 885, 930),
    "Delta": (40, 60, 65, 105, 435, 525, 735, 765),
    "Epsilon": (40, 60, 65, 105, 315, 435, 675, 705),
    "Gamma": (30, 50, 60, 65, 385, 475, 685, 725),
    "Sigma": (10, 20, 170, 710, 770, 800),
    "Omicron": (10, 30, 240, 780, 810, 855),
    "Theta": (10, 30, 360, 450, 660, 690),
    "Lambda": (10, 30, 240, 360, 600, 630),
    "Zeta": (20, 35, 355, 445, 655, 695),
}
# Masters anchor at maintenance (phase 1), satellites at First Startup (phase 2).
ANCHORS = {"Alpha": "03:00", "Omega": "05:00", "Delta": "05:00", "Epsilon": "05:00", "Gamma": "05:50",
           "Sigma": "04:25", "Omicron": "06:15", "Theta": "06:15", "Lambda": "06:15", "Zeta": "06:20"}
INITIAL_SHUTDOWN = {"Alpha": "00:30", "Omega": "01:30", "Delta": "03:30", "Epsilon": "03:30",
                    "Gamma": "03:30", "Sigma": "01:30", "Omicron": "03:30", "Theta": "04:30",
                    "Lambda": "04:30", "Zeta": "03:30"}

NAMES = {0: "Initial Shutdown", 1: "Maintenance", 2: "First Startup", 3: "First Shutdown", 4: "Push",
         5: "First Wake", 6: "Second Shutdown", 7: "Second Startup", 8: "Third Shutdown",
         9: "Evening Startup"}
STARTUPS = (2, 5, 7, 9)
SHUTDOWNS = (3, 6, 8)
MAINTENANCE_TASKS = ("NFOBumpers", "NFOMovies", "NFOTelevision", "VideoLibrary", "CleanVideo",
                     "MusicLibrary", "CleanMusic", "ForceReset", "OrganizeChannels", "ReloadConfig")

WINDOW = 30
RETRY_MASTER = 600


def phase_times(preset):
    """{phase: "HH:MM"} for a preset (no phase 1 or 4 on a satellite)."""
    anchor = ANCHORS[preset]
    hour, minute = anchor.split(":")
    start = datetime(2000, 1, 1, int(hour), int(minute))
    if preset in SATELLITE_PRESETS:
        times = {2: anchor}
        phases = SATELLITE_PHASES
    else:
        times = {1: anchor}
        phases = range(2, 10)
    for phase, offset in zip(phases, OFFSETS[preset]):
        times[phase] = (start + timedelta(minutes=offset)).strftime("%H:%M")
    times[0] = INITIAL_SHUTDOWN[preset]
    return times


@dataclass(frozen=True)
class Step:
    """One phase of today's preset, as the app should do it."""

    preset: str
    phase: int
    time: str
    action: int = 0
    channel: str = ""
    tune: bool = False
    volume: str = ""
    rebuild: bool = False
    push: bool = False
    tasks: tuple = ()

    @property
    def name(self):
        return NAMES[self.phase]

    @property
    def kind(self):
        if self.phase in (0,) + SHUTDOWNS:
            return "shutdown"
        if self.phase == 1:
            return "maintenance"
        if self.phase == 4:
            return "push"
        return "startup"


def preset_plan(config, preset):
    """{phase: Step} for a preset, its options read from the settings (without today's state)."""
    get = config.get
    times = phase_times(preset)
    plan = {}

    def number(name):
        return int(get(name) or "0")

    plan[0] = Step(preset, 0, times[0], action=number(preset + "ShutdownAction"))
    if 1 in times:
        tasks = tuple(task for task in MAINTENANCE_TASKS if get("%sPhase1%s" % (preset, task)) == "true")
        plan[1] = Step(preset, 1, times[1], tasks=tasks)
    for phase in STARTUPS:
        prefix = "%sPhase%d" % (preset, phase)
        channel = get(prefix + "StartChannel")
        plan[phase] = Step(preset, phase, times[phase], channel=channel,
                           tune=get(prefix + "EnableChannel") == "true" and bool(channel),
                           volume=get(prefix + "VolumeLevel"))
    for phase in SHUTDOWNS:
        plan[phase] = Step(preset, phase, times[phase], action=number("%sPhase%dAction" % (preset, phase)))
    if 4 in times:
        plan[4] = Step(preset, 4, times[4],
                       push=preset not in SATELLITE_PRESETS and get(preset + "Phase4Enable") == "true")
    return plan


def _at(now, hhmm):
    hour, minute = hhmm.split(":")
    return now.replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)


def passed_since(hhmm, since, now):
    """True when the next hhmm after `since` is more than 30 s gone by `now`."""
    phase_dt = _at(since, hhmm)
    if phase_dt < since:
        phase_dt += timedelta(days=1)
    return now > phase_dt + timedelta(seconds=WINDOW)


@dataclass
class Scheduler:
    """What's due when. Call due(now) about every 10 s, as Paragon TV did.

    config: PtvConfig (settings.xml / settings2.xml as Paragon TV read them).
    master_preset(day_setting): a satellite's look-up of the master's
    "<Weekday>Preset" value (an int); raise OSError when the master can't be
    reached (retried every 10 minutes), return None when it has no answer.
    """

    config: object
    master_preset: object = None
    wall_clock: object = time.time
    rebuild_pending: bool = False
    fired: dict = field(default_factory=dict)
    maintenance_running: bool = False
    _sat_day: object = None
    _sat_preset: object = None
    _sat_retry_at: object = None
    _told: object = None

    def enabled(self):
        return self.config.get("EnablePresetSystem") == "true" or self.config.get("SatelliteMode") == "true"

    def preset_for(self, now):
        """Today's preset name, or None."""
        if self.config.get("SatelliteMode") == "true":
            return self._satellite_preset(now)
        value = int(self.config.get(DAY_SETTINGS[now.weekday()]) or "0")
        if 1 <= value <= len(PRESETS):
            return PRESETS[value - 1]
        if value > len(PRESETS) and self._told != (now.date(), value):
            self._told = (now.date(), value)
            log.error("invalid preset %d for %s", value, DAY_SETTINGS[now.weekday()])
        return None

    def _satellite_preset(self, now):
        today = now.date()
        if self._sat_day == today:
            return self._sat_preset
        if self._sat_retry_at is not None and self.wall_clock() < self._sat_retry_at:
            return None
        master = None
        if self.master_preset is not None and self.config.get("SatelliteMasterIP"):
            try:
                value = self.master_preset(DAY_SETTINGS[now.weekday()])
            except OSError as error:
                log.warning("satellite: master unreachable (%s); retrying in 10 minutes", error)
                self._sat_retry_at = self.wall_clock() + RETRY_MASTER
                return None
            if value is not None and 1 <= value <= len(PRESETS):
                master = PRESETS[value - 1]
        self._sat_retry_at = None
        self._sat_day = today
        self._sat_preset = MASTER_TO_SATELLITE.get(master) if master else None
        return self._sat_preset

    def _trigger(self, preset, phase, hhmm, now):
        if not hhmm:
            return False
        if abs((now - _at(now, hhmm)).total_seconds()) > WINDOW:
            return False
        key = (preset, phase, now.strftime("%Y%m%d"), hhmm)
        last = self.fired.get(key)
        if last is not None and (now - last).total_seconds() < 120:
            return False
        self.fired[key] = now
        return True

    def _startup(self, step):
        if step.phase == 2 and self.rebuild_pending:
            # Paragon TV took the rebuild request up as it started (readConfig).
            self.rebuild_pending = False
            return Step(step.preset, step.phase, step.time, channel=step.channel, tune=False,
                        volume=step.volume, rebuild=True)
        return step

    def due(self, now):
        """The steps to do now, in order. Maintenance blocks the rest until maintenance_done()."""
        if self.maintenance_running or not self.enabled():
            return []
        preset = self.preset_for(now)
        if not preset:
            return []
        plan = preset_plan(self.config, preset)
        steps = []

        if self._trigger(preset, 0, plan[0].time, now):
            steps.append(plan[0])

        if 1 in plan and self._trigger(preset, 1, plan[1].time, now):
            steps.append(plan[1])
            if "ForceReset" in plan[1].tasks:
                self.rebuild_pending = True
            self.maintenance_running = True
            self._maintenance = (preset, now)
            return steps

        for phase in range(2, 10):
            step = plan.get(phase)
            if step is not None and self._trigger(preset, phase, step.time, now):
                if phase in STARTUPS:
                    step = self._startup(step)
                    if phase == 5:
                        self.rebuild_pending = False
                steps.append(step)
                break
        return steps

    def television_should_be_on(self, now):
        """By today's preset, whether the television is meant to be on at `now`: the latest startup or shutdown
        phase gone by (before today's first, yesterday's last). None when no preset says (the preset system off,
        no preset today, a satellite that can't reach its master).

        Not in Paragon TV, whose timer only acted as each phase's time came: a box started in the middle of the
        working day (a power cut, an update, a crash) came on and stayed on until the next phase. PR7-TV starts
        the way the plan has it now (the owner, 2026-12-07: "it wouldn't run when I wasn't home")."""
        if not self.enabled():
            return None
        for day in (now, now - timedelta(days=1)):
            preset = self.preset_for(day)
            if not preset:
                return None
            times = phase_times(preset)
            gone = [(times[phase], phase) for phase in (0,) + STARTUPS + SHUTDOWNS
                    if phase in times and (day is not now or _at(now, times[phase]) <= now)]
            if gone:
                return max(gone)[1] in STARTUPS
        return None

    def maintenance_done(self, now):
        """Maintenance finished: First Startup straight away if its time went by meanwhile."""
        self.maintenance_running = False
        preset, started = getattr(self, "_maintenance", (None, None))
        if preset is None:
            return []
        plan = preset_plan(self.config, preset)
        if passed_since(plan[2].time, started, now):
            log.info("maintenance ran past First Startup (%s); starting now", plan[2].time)
            return [self._startup(plan[2])]
        return []
