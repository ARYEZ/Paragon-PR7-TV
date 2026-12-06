"""The standalone box's text screens (installer, first setup), drawn by whiptail on the console as
LibreELEC's installer is, and the boot test's reports (pr7tv.test on the kernel line: lines on the serial
port that tools/boot_test.py waits for)."""

import os
import subprocess
import sys
import threading

COLOURS = ("root=white,black\nborder=red,black\nwindow=white,black\ntitle=brightred,black\n"
           "button=black,red\nactbutton=white,red\ncompactbutton=white,black\ntextbox=white,black\n"
           "acttextbox=black,red\nentry=white,black\nlistbox=white,black\nactlistbox=white,black\n"
           "actsellistbox=black,red\nsellistbox=white,black\nhelpline=white,black\nroottext=red,black\n"
           "emptyscale=black,gray\nfullscale=black,red\nlabel=white,black\n")


def report(line):
    """A line for the boot test (only with pr7tv.test on the kernel line) and the journal."""
    print(line, file=sys.stderr, flush=True)
    try:
        with open("/proc/cmdline", encoding="utf-8") as handle:
            testing = "pr7tv.test" in handle.read().split()
    except OSError:
        testing = False
    if testing:
        try:
            with open("/dev/ttyS0", "w", encoding="utf-8") as serial:
                serial.write(line + "\n")
        except OSError:
            pass


class Dialog:
    def __init__(self, run=subprocess.run):
        self.run = run
        self.env = dict(os.environ, NEWT_COLORS=COLOURS, TERM=os.environ.get("TERM", "linux"))

    def _whiptail(self, args):
        """whiptail's answer (it writes it to stderr) and whether OK / Yes was chosen."""
        result = self.run(["whiptail", "--backtitle", "Paragon PR7-TV"] + args, env=self.env,
                          stderr=subprocess.PIPE)
        answer = result.stderr.decode("utf-8", "replace").strip() if result.stderr else ""
        return answer, result.returncode == 0

    def menu(self, title, text, items):
        args = ["--title", title, "--notags", "--menu", text, "18", "70", str(len(items))]
        for tag, label in items:
            args += [tag, label]
        answer, ok = self._whiptail(args)
        return answer if ok else None

    def yesno(self, title, text, yes="Yes", no="No"):
        return self._whiptail(["--title", title, "--yes-button", yes, "--no-button", no,
                               "--yesno", text, "16", "70"])[1]

    def message(self, title, text):
        self._whiptail(["--title", title, "--msgbox", text, "18", "70"])

    def ask(self, title, text, default="", password=False):
        answer, ok = self._whiptail(["--title", title, "--passwordbox" if password else "--inputbox", text,
                                     "10", "70"] + ([] if password else [default]))
        return answer if ok else None

    def progress(self, title, work):
        """work(progress) run while a bar shows how far it is (progress(percent, text)); its result."""
        gauge = subprocess.Popen(["whiptail", "--backtitle", "Paragon PR7-TV", "--title", title,
                                  "--gauge", "Starting", "8", "70", "0"], stdin=subprocess.PIPE, env=self.env)
        lock = threading.Lock()

        def progress(percent, text):
            with lock:
                try:
                    gauge.stdin.write(("XXX\n%d\n%s\nXXX\n" % (percent, text)).encode())
                    gauge.stdin.flush()
                except (BrokenPipeError, OSError):
                    pass

        try:
            return work(progress)
        finally:
            try:
                gauge.stdin.close()
            except OSError:
                pass
            gauge.wait()
