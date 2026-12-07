"""Paragon Home's service, run outside Kodi:

    python -m pr7tv.paragonhome.runner --socket PATH --storage /storage --ptv-data DATA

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


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pr7tv.paragonhome.runner")
    parser.add_argument("--socket", required=True)
    parser.add_argument("--storage", default="/storage")
    parser.add_argument("--ptv-data", required=True)
    parser.add_argument("--addon", default=ADDON)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    client = Client(args.socket)
    modules, deliver = kodi.build(client, args.storage, args.addon, args.ptv_data, stop)
    kodi.install(modules)
    threading.Thread(target=client.events, args=(deliver, stop), name="app events", daemon=True).start()
    sys.path.insert(0, os.path.join(args.addon, "resources", "lib"))
    os.makedirs(os.path.join(args.storage, ".kodi", "userdata", "addon_data", kodi.HOME_ID), exist_ok=True)
    runpy.run_path(os.path.join(args.addon, "service.py"), run_name="__main__")
    # The service has stopped; threads of its own may still be running (Kodi ends the interpreter at this
    # point, whatever is left): so does this.
    logging.shutdown()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
