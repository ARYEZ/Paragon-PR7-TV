"""Page 6, the box: "CLIENT NAME" and "SYSTEM INFO" (Overlay.fetchKodiBoxStats, displayKodiBoxStats).

Paragon TV ran /storage/kodi-box-monitor.sh on the master (root@10.0.0.99) over SSH, from every box, and showed
its JSON. PR7-TV gathers the same itself: on the master, here; on a satellite, over SSH from the master
(SatelliteMasterIP), running this module there (`python -m pr7tv.channel99.boxstats` prints the JSON). The
page's lines are Paragon TV's, with Kodi's and LibreELEC's in PR7-TV's and Debian's place:

    PR7-TV-MASTER / Uptime: 2 days, 4:05 / CPU Temp: 52C / PR7-TV: Running (7% CPU) / Memory: 31%
    Network: RX 1234MB TX 56MB      Debian: 13.2 / IP: 10.0.0.99 / Root: 9.1G / 58G (16%) / Core 0: 12% ...
"""

import json
import os
import socket
import subprocess
import sys
import time

from .server import ssh_command

REMOTE = "cd /opt/pr7tv/current && PYTHONPATH=. ./venv/bin/python -m pr7tv.channel99.boxstats"


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def uptime_text(seconds):
    """`uptime`'s way: "2 days, 4:05", "4:05", "12 min"."""
    seconds = int(seconds)
    days, rest = divmod(seconds, 86400)
    hours, minutes = rest // 3600, rest % 3600 // 60
    clock = "%d:%02d" % (hours, minutes) if hours else "%d min" % minutes
    if days:
        return "%d day%s, %s" % (days, "" if days == 1 else "s", clock)
    return clock


def _cpu_times():
    cores = {}
    for line in _read("/proc/stat").splitlines():
        parts = line.split()
        if parts and parts[0].startswith("cpu") and parts[0] != "cpu":
            values = [int(v) for v in parts[1:]]
            cores[int(parts[0][3:])] = (sum(values), values[3] + (values[4] if len(values) > 4 else 0))
    return cores


def _process_ticks(pid):
    parts = _read("/proc/%d/stat" % pid).rsplit(")", 1)[-1].split()
    try:
        return int(parts[11]) + int(parts[12])
    except (IndexError, ValueError):
        return None


def pr7tv_pid():
    """The PR7-TV app's process (python -m pr7tv), else None."""
    for name in os.listdir("/proc"):
        if not name.isdigit() or int(name) == os.getpid():
            continue
        args = _read("/proc/%s/cmdline" % name).split("\0")
        if any(args[i] == "-m" and args[i + 1] == "pr7tv" for i in range(len(args) - 1)):
            return int(name)
    return None


def cpu_temperature():
    """The package's temperature in C (coretemp / x86_pkg_temp / the first thermal zone), or ""."""
    best = None
    base = "/sys/class/thermal"
    for zone in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        kind = _read(os.path.join(base, zone, "type")).strip()
        value = _read(os.path.join(base, zone, "temp")).strip()
        if not value.lstrip("-").isdigit():
            continue
        if kind == "x86_pkg_temp":
            return str(int(value) // 1000)
        if best is None:
            best = str(int(value) // 1000)
    return best or ""


def network():
    rx = tx = 0
    for line in _read("/proc/net/dev").splitlines()[2:]:
        name, _, rest = line.partition(":")
        if name.strip() == "lo":
            continue
        values = rest.split()
        if len(values) >= 9:
            rx += int(values[0])
            tx += int(values[8])
    return rx // (1024 * 1024), tx // (1024 * 1024)


def ip_address():
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("10.0.0.1", 9))            # no packet is sent: it only picks the way out
        return probe.getsockname()[0]
    except OSError:
        return ""
    finally:
        probe.close()


def size_text(n):
    """df -h's way: "9.1G", "58G", "512M"."""
    for unit in "BKMGT":
        if n < 1024 or unit == "T":
            return ("%.1f%s" % (n, unit)) if n < 10 and unit != "B" else "%d%s" % (round(n), unit)
        n /= 1024.0
    return ""


def debian_version():
    return _read("/etc/debian_version").strip()


def collect(pid=None, sample=1.0):
    """The box's figures, as kodi-box-monitor.sh's JSON."""
    pid = pid or pr7tv_pid()
    before, ticks_before, started = _cpu_times(), _process_ticks(pid) if pid else None, time.time()
    time.sleep(sample)
    after, ticks_after = _cpu_times(), _process_ticks(pid) if pid else None
    elapsed = max(time.time() - started, 0.001)
    cores = []
    for core in sorted(after):
        total = after[core][0] - before.get(core, (0, 0))[0]
        idle = after[core][1] - before.get(core, (0, 0))[1]
        cores.append(round(100.0 * (total - idle) / total) if total > 0 else 0)
    hz = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
    process = ""
    if ticks_before is not None and ticks_after is not None:
        process = round(100.0 * (ticks_after - ticks_before) / hz / elapsed)
    memory = {}
    for line in _read("/proc/meminfo").splitlines():
        key, _, value = line.partition(":")
        memory[key] = int(value.split()[0]) if value.split() else 0
    total = memory.get("MemTotal", 0)
    used_percent = round(100.0 * (total - memory.get("MemAvailable", total)) / total) if total else 0
    rx, tx = network()
    disk = os.statvfs("/")
    root_total = disk.f_blocks * disk.f_frsize
    root_used = root_total - disk.f_bfree * disk.f_frsize
    uptime = float((_read("/proc/uptime").split() or ["0"])[0])
    return {"hostname": socket.gethostname(), "uptime": uptime_text(uptime),
            "cpu": {"temperature": cpu_temperature(), "core_usage": cores},
            "kodi": {"status": "Running" if pid else "Not running", "cpu_percent": process},
            "memory": {"percent": used_percent},
            "network": {"rx_mb": rx, "tx_mb": tx, "ip_address": ip_address()},
            "libreelec_version": debian_version(),
            "storage": {"root": {"used": size_text(root_used), "total": size_text(root_total),
                                 "percent": round(100.0 * root_used / root_total) if root_total else 0}}}


def fetch_remote(host, run=subprocess.check_output):
    output = run(ssh_command(host) + [REMOTE], timeout=30)
    if isinstance(output, bytes):
        output = output.decode("utf-8", "replace")
    return json.loads(output.strip().splitlines()[-1])


def props(stats):
    """displayKodiBoxStats's lines."""
    cpu, kodi, net = stats.get("cpu", {}), stats.get("kodi", {}), stats.get("network", {})
    root = stats.get("storage", {}).get("root", {})
    out = {"PTV.KodiBoxStats.Name": (stats.get("hostname") or "UNKNOWN").upper(),
           "PTV.KodiBoxStats.Uptime": "Uptime: %s" % stats.get("uptime", "N/A"),
           "PTV.KodiBoxStats.CPUTemp": "CPU Temp: %sC" % cpu.get("temperature", "N/A"),
           "PTV.KodiBoxStats.KodiStatus": "PR7-TV: %s (%s%% CPU)" % (kodi.get("status", "Unknown"),
                                                                    kodi.get("cpu_percent", "0")),
           "PTV.KodiBoxStats.MemoryUsage": "Memory: %s%%" % stats.get("memory", {}).get("percent", "N/A"),
           "PTV.KodiBoxStats.NetworkIO": "Network: RX %sMB TX %sMB" % (net.get("rx_mb", 0), net.get("tx_mb", 0)),
           "PTV.KodiBoxStats.LibreELECVersion": "Debian: %s" % stats.get("libreelec_version", "N/A"),
           "PTV.KodiBoxStats.IPAddress": "IP: %s" % net.get("ip_address", "N/A"),
           "PTV.KodiBoxStats.RootUsage": "Root: %s / %s (%s%%)" % (root.get("used", "N/A"), root.get("total", "N/A"),
                                                                 root.get("percent", "N/A"))}
    cores = cpu.get("core_usage", []) or []
    for i in range(8):
        out["PTV.KodiBoxStats.Core%d" % i] = "Core %d: %s%%" % (i, cores[i]) if i < len(cores) else ""
    return out


BLANK = ("Name", "Uptime", "CPUTemp", "KodiStatus", "MemoryUsage", "NetworkIO", "LibreELECVersion", "IPAddress",
         "RootUsage") + tuple("Core%d" % i for i in range(8))


class BoxStats:
    gate = "PTV.KodiBoxStats"
    seconds = 25
    flag_after_fetch = True
    hidden = "false"

    def __init__(self, master_ip, run=subprocess.check_output, local=collect):
        """master_ip() -> the master's address on a satellite, "" on the master (its own figures)."""
        self.master_ip = master_ip
        self.run = run
        self.local = local

    def fetch(self):
        master = self.master_ip()
        try:
            return fetch_remote(master, self.run) if master else self.local(pid=os.getpid())
        except Exception as error:                 # noqa: BLE001 - nothing new: as Paragon TV
            import logging
            logging.getLogger("pr7tv.channel99").warning("box stats: %s", error)
            return None

    def props(self, data):
        return props(data) if data else {}

    @staticmethod
    def blank():
        return {"PTV.KodiBoxStats.%s" % name: "" for name in BLANK}


if __name__ == "__main__":
    json.dump(collect(), sys.stdout)
    sys.stdout.write("\n")
