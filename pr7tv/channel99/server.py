"""Page 4, the server: "SERVER NAME" and "CAPACITY" (Overlay.fetchServerStats, _sshBatch, updateServerStatsData).

Over one SSH connection as root to the Unraid server (10.0.0.39, with the box's own key, as Paragon TV):
df -h of its disks, cache and array, sensors (CPU and NVMe temperatures, shown in Fahrenheit), uptime, CPU
and RAM use. Its name on the page is Paragon TV's: DIVINITY. When it can't be reached nothing changes: the
page shows what it showed last.
"""

import logging
import os
import subprocess

log = logging.getLogger("pr7tv.channel99.server")

HOST = "10.0.0.39"
NAME = "DIVINITY"
COMMANDS = (
    "df -h | grep '/mnt/disk\\|/mnt/cache\\|/mnt/user'",
    "sensors",
    "uptime",
    "grep 'cpu ' /proc/stat | awk '{usage=($2+$4)*100/($2+$4+$5)} END {printf \"%.0f\", usage}'",
    "free | grep Mem | awk '{printf \"%.0f\", $3/$2 * 100.0}'",
)
MARK = "__PTV_SSH_BATCH_RC_7f3e91c2__"


def ssh_command(host, user="root"):
    """Paragon TV's ssh: never asks, never hangs (ConnectTimeout, BatchMode, ServerAlive)."""
    command = ["ssh"]
    key = os.path.expanduser("~/.ssh/id_rsa")
    if os.path.exists(key):
        command += ["-i", key]
    return command + ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
                      "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=5",
                      "-o", "ServerAliveCountMax=3", "%s@%s" % (user, host)]


def ssh_batch(ssh, commands, run=subprocess.check_output):
    """_sshBatch: each command's output over one connection; CalledProcessError for the first that failed."""
    script = "; ".join("%s; __ptv_rc=$?; echo; echo %s$__ptv_rc" % (command, MARK) for command in commands)
    try:
        raw = run(ssh + [script], timeout=60)
        status = 0
    except subprocess.CalledProcessError as error:
        raw, status = error.output or b"", error.returncode
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", "replace")
    outputs, rest, separator = [], raw, "\n" + MARK
    for command in commands:
        at = rest.find(separator)
        if at < 0:
            raise subprocess.CalledProcessError(status or 255, ssh + [command], output=rest)
        output, rest = rest[:at], rest[at + len(separator):]
        newline = rest.find("\n")
        code, rest = (rest, "") if newline < 0 else (rest[:newline], rest[newline + 1:])
        if int(code) != 0:
            raise subprocess.CalledProcessError(int(code), ssh + [command], output=output)
        outputs.append(output)
    return outputs


def _fahrenheit(line):
    if "+" not in line:
        return ""
    value = line.split("+")[1].split("C")[0].replace(u"°", "").strip()
    return u"%d°F" % int(float(value) * 9 / 5 + 32) if value else ""


def parse(df, sensors, uptime, cpu, ram):
    disks, cache, array = [], {}, {}
    for line in df.split("\n"):
        parts = line.split()
        if len(parts) < 5:
            continue
        row = {"total": parts[1], "used": parts[2], "avail": parts[3], "percent": parts[4].rstrip("%")}
        if "/mnt/disk" in line and "tmpfs" not in line:
            device, number = parts[0], "?"
            if "md" in device and "p" in device:
                number = device.split("md")[1].split("p")[0]
            elif "sd" in device:
                number = device.split("sd")[1][:1]
            disks.append(dict(row, name="Disk %s" % number))
        elif "/mnt/cache" in line:
            cache = row
        elif "/mnt/user" in line and "user0" not in line:
            array = row
    cpu_temp = cache_temp = ""
    for line in sensors.split("\n"):
        try:
            if "CPU Temp:" in line or "Tctl:" in line:
                cpu_temp = _fahrenheit(line) or cpu_temp
            elif "Composite:" in line:
                cache_temp = _fahrenheit(line) or cache_temp
        except ValueError:
            continue
    uptime = uptime.strip()
    up = ""
    if "up" in uptime:
        parts = uptime.split("up")[1].split(",")
        up = parts[0].strip() + (", " + parts[1].strip() if len(parts) > 1 else "")
    load = uptime.split("load average:")[1].strip() if "load average:" in uptime else ""
    out = {"PTV.ServerStats.Name": NAME, "PTV.ServerStats.Uptime": up, "PTV.ServerStats.CPUTemp": cpu_temp,
           "PTV.ServerStats.LoadAvg": load, "PTV.ServerStats.CPUUsage": cpu.strip() + "%",
           "PTV.ServerStats.RAMUsage": ram.strip() + "%",
           "PTV.ServerStats.Array.Total": array.get("total", ""), "PTV.ServerStats.Array.Used": array.get("used", ""),
           "PTV.ServerStats.Array.Percent": array.get("percent", ""),
           "PTV.ServerStats.Cache.Total": cache.get("total", ""), "PTV.ServerStats.Cache.Used": cache.get("used", ""),
           "PTV.ServerStats.Cache.Percent": cache.get("percent", ""), "PTV.ServerStats.Cache.Temp": cache_temp}
    for i, disk in enumerate(disks[:5], 1):          # (slots past the disks aren't cleared: Paragon TV's)
        out.update({"PTV.ServerStats.Disk.%d.Name" % i: disk["name"], "PTV.ServerStats.Disk.%d.Used" % i: disk["used"],
                    "PTV.ServerStats.Disk.%d.Total" % i: disk["total"],
                    "PTV.ServerStats.Disk.%d.Percent" % i: disk["percent"]})
    return out


class ServerStats:
    gate = "PTV.ServerStats"
    seconds = 25

    def __init__(self, run=subprocess.check_output, host=HOST):
        self.run = run
        self.host = host

    def fetch(self):
        try:
            return parse(*ssh_batch(ssh_command(self.host), COMMANDS, run=self.run))
        except (subprocess.SubprocessError, OSError, ValueError, IndexError) as error:
            log.warning("server stats from %s: %s", self.host, error)
            return {}

    def props(self, data):
        return data or {}
