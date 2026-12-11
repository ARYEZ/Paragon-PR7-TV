"""Paragon Home's service, run outside Kodi:

    python -m pr7tv.paragonhome.runner --socket PATH --storage /storage --ptv-data DATA
    python -m pr7tv.paragonhome.runner ... --script default.py [ARGUMENT...]    its control panel (Kodi's RunAddon)

Kodi's modules are stood in for (kodi.py), the app reached over the bridge (bridge.Client), and the add-on's own
service.py run as Kodi would run it (as __main__). SIGTERM stops it the way Kodi's shutdown does (abortRequested).
"""

import argparse
import logging
import os
import runpy
import signal
import sys
import threading

from . import ADDON
from . import kodi
from .bridge import Client


def time_requests(slow=0.5):
    """Each request to Paragon Home's web server (the web remote) that takes `slow` seconds or more, from its first
    line having arrived to its answer sent (not the wait for it on a kept-open connection), is written to the log
    with its path: for the owner's web remote freezes (2026-12-11: no keys reached Paragon Home's web server for 2.1 s
    every 12 s). Around the add-on's handler, which stays as it was."""
    import http.server
    import time
    log = logging.getLogger("pr7tv.paragonhome")
    handler = http.server.BaseHTTPRequestHandler
    handle, parse = handler.handle_one_request, handler.parse_request
    if getattr(handle, "timed", False):
        return

    def parse_request(self):
        self._pr7_arrived = time.monotonic()
        return parse(self)

    def timed(self):
        self._pr7_arrived = None
        try:
            return handle(self)
        finally:
            arrived = getattr(self, "_pr7_arrived", None)
            took = time.monotonic() - arrived if arrived is not None else 0
            if took >= slow:
                log.warning("web remote: %s %s took %.1f s on the box", getattr(self, "command", "?"),
                            getattr(self, "path", "?"), took)
    timed.timed = True
    handler.parse_request = parse_request
    handler.handle_one_request = timed


def watch_process(seconds=1.0):
    """Paragon Home's process held up (no Python thread able to run for `seconds`: one holding on, or the process
    stopped) has every thread's stack written to the log by faulthandler, which doesn't need Python to be free; and
    a line says how long it lasted. For the owner's freezes (2026-12-10)."""
    import faulthandler
    import sys
    import threading
    import time
    log = logging.getLogger("pr7tv.paragonhome")

    def run():
        last = time.monotonic()
        while True:
            faulthandler.dump_traceback_later(seconds, exit=False, file=sys.stderr)
            time.sleep(0.1)
            now = time.monotonic()
            if now - last > seconds:
                log.warning("Paragon Home's process was held up %.1f s (its threads' stacks are above)", now - last - 0.1)
            last = now
    threading.Thread(target=run, name="process watchdog", daemon=True).start()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pr7tv.paragonhome.runner")
    parser.add_argument("--socket", required=True)
    parser.add_argument("--storage", default="/storage")
    parser.add_argument("--ptv-data", required=True)
    parser.add_argument("--addon", default=ADDON)
    parser.add_argument("--script", default="service.py", help="the add-on's script to run (default: its service)")
    parser.add_argument("arguments", nargs="*", help="the script's arguments (RunScript's)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    try:                                 # kill -USR1: every thread's stack in the log (finding a stall)
        import faulthandler
        import signal
        faulthandler.register(signal.SIGUSR1, all_threads=True)
    except (AttributeError, ValueError, RuntimeError):
        pass
    watch_process()
    time_requests()

    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    client = Client(args.socket)
    # the service's dialogs answer "cancelled" (nothing may hold it up); a script's are shown and waited for
    dialogs = Client(args.socket, timeout=None) if args.script != "service.py" else None
    modules, deliver = kodi.build(client, args.storage, args.addon, args.ptv_data, stop, dialogs=dialogs)
    kodi.install(modules)
    threading.Thread(target=client.events, args=(deliver, stop), name="app events", daemon=True).start()
    sys.path.insert(0, os.path.join(args.addon, "resources", "lib"))
    os.makedirs(os.path.join(args.storage, ".kodi", "userdata", "addon_data", kodi.HOME_ID), exist_ok=True)
    script = os.path.join(args.addon, args.script)
    sys.argv = [script] + list(args.arguments)
    runpy.run_path(script, run_name="__main__")
    # The service has stopped; threads of its own may still be running (Kodi ends the interpreter at this
    # point, whatever is left): so does this.
    logging.shutdown()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
