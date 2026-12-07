"""PR7-TV's scheduler does what Paragon TV's preset timer did, when it did it.

Paragon TV's own timer (tests/reference: ptv_preset_timer.py) and PR7-TV's
Scheduler tick through the same simulated days, every 10 s as Paragon TV did,
on generated settings: weekday presets (masters and satellites, none,
invalid), every phase option, the preset system on or off, satellite mode
with the master answering, saying nothing or unreachable, and maintenance
taking from no time to two hours (Paragon TV's timer waited for it, missing
what came due meanwhile, except First Startup).

Both must do the same steps at the same moments: the shutdowns with their
action, maintenance with its tasks, the push, and each startup with the same
channel typed in (or none) and the same volume. The old timer's work is
watched where it reaches Kodi (the RunScript and key presses it sends);
only maintenance, which runs Kodi's library jobs, is stood in for.
"""

import importlib
import os
import random
import sys
from datetime import datetime, timedelta

import pytest

from pr7tv.engine.config import PtvConfig
from pr7tv.engine.schedule import MAINTENANCE_TASKS, PRESETS, Scheduler
from reference_ptv import LIB, STUBS

for _path in (STUBS, LIB):
    if _path not in sys.path:
        sys.path.insert(0, _path)

DAYS = 3
SCENARIOS = 60


class Clock:
    now = datetime(2026, 12, 7)


def _old_module():
    for path in (STUBS, LIB):
        if path not in sys.path:
            sys.path.insert(0, path)
    sys.modules.pop("ptv_preset_timer", None)
    module = importlib.import_module("ptv_preset_timer")

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return Clock.now

    class FrozenTime:
        @staticmethod
        def time():
            return Clock.now.timestamp()

    module.datetime = FrozenDatetime
    module.time = FrozenTime
    module.notify = lambda *args, **kwargs: None
    module.log = lambda *args, **kwargs: None
    return module


def _settings(rng):
    settings = {"EnablePresetSystem": rng.choice(["true", "true", "false"])}
    for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"):
        settings[day + "Preset"] = str(rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]))
    for preset in PRESETS:
        settings[preset + "ShutdownAction"] = rng.choice(["0", "1", ""])
        for task in MAINTENANCE_TASKS:
            settings["%sPhase1%s" % (preset, task)] = rng.choice(["true", "false"])
        settings[preset + "Phase4Enable"] = rng.choice(["true", "false"])
        for phase in (2, 5, 7, 9):
            prefix = "%sPhase%d" % (preset, phase)
            settings[prefix + "EnableChannel"] = rng.choice(["true", "true", "false"])
            settings[prefix + "StartChannel"] = rng.choice(["1", "5", "70", "19", "", " 3"])
            settings[prefix + "VolumeLevel"] = rng.choice(["50", "70", "", "x"])
        for phase in (3, 6, 8):
            settings["%sPhase%dAction" % (preset, phase)] = rng.choice(["0", "1"])
    if rng.random() < 0.3:
        settings["SatelliteMode"] = "true"
        settings["SatelliteMasterIP"] = rng.choice(["10.0.0.39", ""])
    return settings


class Master:
    """The master's settings.xml, as a satellite reads it over SSH."""

    def __init__(self, rng):
        self.values = {d: rng.choice([1, 2, 3, 4, 5, 6, 0]) for d in range(7)}
        self.down_until = Clock.now + timedelta(minutes=rng.choice([0, 0, 5, 45, 600]))

    def answer(self):
        if Clock.now < self.down_until:
            raise OSError("ssh: connect timed out")
        return self.values[Clock.now.weekday()]

    def settings_xml(self):
        value = self.answer()
        days = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
        return '<settings>\n    <setting id="%sPreset" value="%d" />\n</settings>\n' % (
            days[Clock.now.weekday()], value)


def _old_run(module, settings, master, durations):
    import subprocess
    import xbmc
    import xbmcaddon

    xbmcaddon.SETTINGS.clear()
    xbmcaddon.SETTINGS.update(settings)
    done = []

    def ssh(cmd, stderr=None):
        try:
            return master.settings_xml().encode()
        except OSError:
            raise subprocess.CalledProcessError(255, cmd)

    module.subprocess.check_output = ssh
    xbmc.sleep = lambda ms: None
    timer = module.PresetRefreshTimer()
    timer.wait_for_ptv_ready = lambda max_wait: True

    def maintenance(config):
        done.append((Clock.now, "maintenance", tuple(
            task for task in MAINTENANCE_TASKS if config["phase1"][_KEYS[task]])))
        if config["phase1"]["force_reset"]:
            module.REAL_SETTINGS.setSetting("ForceChannelReset", "true")
        Clock.now += durations.pop(0)

    def push(config):
        done.append((Clock.now, "push", config["phase4"]["enable"] and config["name"] not in timer.satellite_presets))

    timer.execute_phase1_maintenance = maintenance
    timer.execute_phase4_push = push
    return timer, done


_KEYS = {"NFOBumpers": "nfo_bumpers", "NFOMovies": "nfo_movies", "NFOTelevision": "nfo_television",
         "VideoLibrary": "video_library", "CleanVideo": "clean_video", "MusicLibrary": "music_library",
         "CleanMusic": "clean_music", "ForceReset": "force_reset", "OrganizeChannels": "organize_channels",
         "ReloadConfig": "reload_config"}


def _read_builtins(xbmc, when, done):
    """What the old timer sent Kodi in one tick, as steps."""
    typed = ""
    volume = None
    started = False
    for command in xbmc.BUILTINS:
        if command == "RunScript(script.paragontv)":
            started = True
        elif command.startswith("RunScript(") and "ptv_shutdown_action.py" in command:
            done.append((when, "shutdown", int(command.rsplit(",", 1)[1].strip(" )"))))
        elif command.startswith("Action(Number"):
            typed += command[len("Action(Number"):-1]
        elif command.startswith("SetVolume("):
            volume = int(command[len("SetVolume("):-1])
    if started:
        done.append((when, "startup", typed, volume))
    del xbmc.BUILTINS[:]


def _new_step(step, when):
    if step.kind == "shutdown":
        return (when, "shutdown", step.action)
    if step.kind == "maintenance":
        return (when, "maintenance", step.tasks)
    if step.kind == "push":
        return (when, "push", step.push)
    try:
        volume = int(step.volume) if step.volume else None
    except ValueError:
        volume = None
    return (when, "startup", step.channel.strip() if step.tune else "", volume)


@pytest.mark.parametrize("scenario", range(SCENARIOS))
def test_same_day_as_paragon_tv(scenario):
    import xbmc

    rng = random.Random(scenario)
    start = datetime(2026, 12, 7) + timedelta(days=rng.randint(0, 6), seconds=rng.randint(0, 9))
    if rng.random() < 0.5:
        start += timedelta(minutes=rng.randint(0, 24 * 60 - 1))
    Clock.now = start
    settings = _settings(rng)
    master = Master(rng)
    durations = [timedelta(minutes=rng.choice([0, 1, 20, 39, 41, 59, 61, 120])) for _ in range(DAYS + 1)]

    module = _old_module()
    old, old_done = _old_run(module, settings, master, list(durations))
    del xbmc.BUILTINS[:]

    config = PtvConfig({}, settings)
    new = Scheduler(config, master_preset=lambda day: master.answer(), wall_clock=lambda: Clock.now.timestamp())
    new_done = []
    new_durations = list(durations)

    # Both tick on the same clock: the old one first, then the new one at the same moment.
    end = start + timedelta(days=DAYS)
    while Clock.now < end:
        tick = Clock.now
        if settings["EnablePresetSystem"] == "true" or settings.get("SatelliteMode") == "true":
            old.check_phases()
        after_old = Clock.now
        # Everything the old timer did in this tick is stamped with the tick
        # (a First Startup caught up after maintenance included).
        _read_builtins(xbmc, tick, old_done)

        # The new scheduler keeps ticking while maintenance runs (in PR7-TV it
        # runs in the background) and must hold everything back meanwhile.
        Clock.now = tick
        for step in new.due(tick):
            new_done.append(_new_step(step, tick))
            if step.kind == "maintenance":
                finished = tick + new_durations.pop(0)
                while Clock.now + timedelta(seconds=10) < finished:
                    Clock.now += timedelta(seconds=10)
                    assert new.due(Clock.now) == [], "scenario %d: a step while maintenance ran" % scenario
                Clock.now = finished
                for late in new.maintenance_done(Clock.now):
                    new_done.append(_new_step(late, tick))
        assert Clock.now == after_old
        Clock.now += timedelta(seconds=10)

    assert new_done == old_done, "scenario %d" % scenario


def test_the_times_on_the_boxes():
    from pr7tv.engine.schedule import phase_times
    # Epsilon on the owner's box: maintenance 05:00, First Shutdown fired 05:59:34 (within 30 s
    # of 06:00), First Wake 06:45; Delta likewise, with its evening shifted.
    assert phase_times("Epsilon") == {0: "03:30", 1: "05:00", 2: "05:40", 3: "06:00", 4: "06:05",
                                      5: "06:45", 6: "10:15", 7: "12:15", 8: "16:15", 9: "16:45"}
    assert phase_times("Delta")[9] == "17:45"
    assert phase_times("Sigma") == {0: "01:30", 2: "04:25", 3: "04:35", 5: "04:45", 6: "07:15",
                                    7: "16:15", 8: "17:15", 9: "17:45"}


def test_an_unreachable_master_is_asked_again_after_ten_minutes():
    clock = [datetime(2026, 12, 7, 4, 0)]
    answers = []

    def master(day):
        answers.append(clock[0])
        if clock[0] < datetime(2026, 12, 7, 4, 3):
            raise OSError("ssh: connect timed out")
        return 1  # Alpha -> Sigma

    config = PtvConfig({}, {"SatelliteMode": "true", "SatelliteMasterIP": "10.0.0.39"})
    scheduler = Scheduler(config, master_preset=master, wall_clock=lambda: clock[0].timestamp())
    assert scheduler.preset_for(clock[0]) is None
    clock[0] += timedelta(minutes=9, seconds=50)
    assert scheduler.preset_for(clock[0]) is None and len(answers) == 1
    clock[0] += timedelta(seconds=20)
    assert scheduler.preset_for(clock[0]) == "Sigma" and len(answers) == 2
    clock[0] += timedelta(hours=5)
    assert scheduler.preset_for(clock[0]) == "Sigma" and len(answers) == 2  # once a day


def test_the_television_starts_the_way_the_plan_has_it_now():
    """A box started mid-day (power cut, update, crash) comes up on or off as today's preset has it then."""
    config = PtvConfig({}, {"EnablePresetSystem": "true", "MondayPreset": "1", "SundayPreset": "2"})
    scheduler = Scheduler(config)
    monday = datetime(2026, 12, 7)                       # a Monday: Alpha
    at = lambda hhmm: monday.replace(hour=int(hhmm[:2]), minute=int(hhmm[3:]))
    assert scheduler.television_should_be_on(at("12:00")) is False      # at work: First Wake 04:45, off 07:15
    assert scheduler.television_should_be_on(at("05:00")) is True
    assert scheduler.television_should_be_on(at("16:30")) is True       # Second Startup 16:15
    assert scheduler.television_should_be_on(at("17:20")) is False      # Third Shutdown 17:15
    assert scheduler.television_should_be_on(at("23:00")) is True       # Evening Startup 17:45
    assert scheduler.television_should_be_on(at("00:45")) is False      # Alpha's Initial Shutdown 00:30
    # before Monday's first phase: Sunday's (Omega) last, its Evening Startup 20:30
    assert scheduler.television_should_be_on(at("00:10")) is True
    assert Scheduler(PtvConfig({}, {"MondayPreset": "1"})).television_should_be_on(at("12:00")) is None
    assert Scheduler(PtvConfig({}, {"EnablePresetSystem": "true", "MondayPreset": "0"})).television_should_be_on(
        at("12:00")) is None
