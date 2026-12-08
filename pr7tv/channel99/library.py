"""Page 5, the library: "SERVER NAME" and "LIBRARY TOTALS" (Overlay.fetchMySQLStats / updateMySQLStatsData's page).

Paragon TV showed the shared MySQL library's container here (a script on the master, over SSH). PR7-TV has no
MySQL: its library is library.json, read by the master and pushed to the satellites. So the page shows
PR7-TV's library in the same places (the owner's choice, 2026-12-08):

    PR7-TV / Uptime (PR7-TV's, on this box) / CPU and Memory (PR7-TV's) / Network (the box's, in and
    out) / Active Connections (the other boxes answering)
    Movies / TV Shows / Episodes / Files, and the other boxes, Connected or Offline (the window has three rows):
    the master's satellites (SlaveIP1-5) on the master, the master on a satellite.
"""

import os
import subprocess
import time

from ..engine.library import EPISODES, MOVIES
from . import boxstats
from .server import ssh_command

NAME = "PR7-TV"


def _bytes_text(n):
    for unit in ("B", "kB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return ("%.1f%s" % (n, unit)) if unit != "B" else "%dB" % n
        n /= 1000.0
    return ""


def _mib_text(kib):
    mib = kib / 1024.0
    return "%.1fGiB" % (mib / 1024.0) if mib >= 1024 else "%.1fMiB" % mib


def _process_memory_kib(pid):
    for line in boxstats._read("/proc/%d/status" % pid).splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1])
    return 0


def totals(items):
    movies = sum(1 for item in items if item.kind == MOVIES)
    episodes = [item for item in items if item.kind == EPISODES]
    shows = len({item.showtitle.lower() for item in episodes if item.showtitle})
    return {"PTV.MySQLStats.Movies": str(movies), "PTV.MySQLStats.TVShows": str(shows),
            "PTV.MySQLStats.Episodes": str(len(episodes)), "PTV.MySQLStats.Files": str(len(items))}


def ssh_hostname(address):
    """(it answers, its name) over SSH (5 s to connect, never asks)."""
    try:
        done = subprocess.run(ssh_command(address) + ["hostname"], capture_output=True, timeout=15, text=True)
    except (OSError, subprocess.SubprocessError):
        return False, ""
    return done.returncode == 0, (done.stdout or "").strip()


class LibraryStats:
    gate = "PTV.MySQLStats"
    seconds = 25
    flag_after_fetch = True
    hidden = ""

    def __init__(self, library_items, setting, started, clock=time.time, answers=None, sample=1.0):
        self.library_items = library_items
        self.setting = setting
        self.started = started
        self.clock = clock
        self.answers = answers or ssh_hostname
        self.sample = sample
        self.names = {}

    def clients(self):
        """[(address, label)]: the boxes this one works with."""
        if self.setting("SatelliteMode") == "true":
            master = self.setting("SatelliteMasterIP")
            return [(master, "MASTER")] if master else []
        return [(ip, "") for ip in (self.setting("SlaveIP%d" % i) for i in range(1, 6)) if ip]

    def fetch(self):
        pid = os.getpid()
        times_before = boxstats._process_ticks(pid)
        started = time.time()
        time.sleep(self.sample)
        times_after = boxstats._process_ticks(pid)
        hz = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
        cpu = ""
        if times_before is not None and times_after is not None:
            cpu = "%.2f%%" % (100.0 * (times_after - times_before) / hz / max(time.time() - started, 0.001))
        total_kib = 0
        for line in boxstats._read("/proc/meminfo").splitlines():
            if line.startswith("MemTotal:"):
                total_kib = int(line.split()[1])
        rx, tx = 0, 0
        for line in boxstats._read("/proc/net/dev").splitlines()[2:]:
            name, _, rest = line.partition(":")
            values = rest.split()
            if name.strip() != "lo" and len(values) >= 9:
                rx, tx = rx + int(values[0]), tx + int(values[8])
        rows = []
        for address, label in self.clients()[:5]:
            online, name = self.answers(address)
            if online and name:
                self.names[address] = name.upper()
            rows.append((label or self.names.get(address, address), online))
        out = {"PTV.MySQLStats.Name": NAME, "PTV.MySQLStats.Status": "Running",
               "PTV.MySQLStats.Uptime": boxstats.uptime_text(self.clock() - self.started),
               "PTV.MySQLStats.CPUUsage": cpu,
               "PTV.MySQLStats.MemoryUsage": "%s / %s" % (_mib_text(_process_memory_kib(pid)), _mib_text(total_kib)),
               "PTV.MySQLStats.NetworkIO": "%s / %s" % (_bytes_text(rx), _bytes_text(tx)),
               "PTV.MySQLStats.ActiveConnections": str(sum(1 for _, online in rows if online))}
        out.update(totals(self.library_items()))
        for i in range(5):
            if i < len(rows):
                name, online = rows[i]
                out.update({"PTV.MySQLStats.Client.%d.Name" % (i + 1): name,
                            "PTV.MySQLStats.Client.%d.Status" % (i + 1): "Connected" if online else "Offline",
                            "PTV.MySQLStats.Client.%d.Online" % (i + 1): "true" if online else "false"})
            else:
                out.update({"PTV.MySQLStats.Client.%d.Name" % (i + 1): "",
                            "PTV.MySQLStats.Client.%d.Status" % (i + 1): "",
                            "PTV.MySQLStats.Client.%d.Online" % (i + 1): ""})
        return out

    def props(self, data):
        return data or {}
