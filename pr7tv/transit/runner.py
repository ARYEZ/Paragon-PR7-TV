"""Paragon Transit run outside Kodi, as Paragon Home is (paragonhome/runner.py):

    python -m pr7tv.transit.runner --socket PATH --storage /storage --ptv-data DATA
        its service (the network watch, the offline alerts, the network history), for as long as Transit is on
    python -m pr7tv.transit.runner ... --script default.py [ARGUMENT...]
        its speed dial and menus (Kodi's RunAddon), or RunScript(script.paragon.transit,<arguments>)

Kodi's modules are stood in for (kodi.py), the app reached over the bridge, and the add-on's script run as Kodi runs
it (as __main__). SIGTERM stops it the way Kodi's shutdown does (abortRequested).

One addition around the add-on, which stays as it is: its folder copy (transfer.copy_tree) hands its plan to the
file stand-in first (vfs.Vfs.start_batch), so the files of a folder on another box travel in one tar over ssh rather
than a connection each. Transit's loop still asks for every file and hears about every file, as before.
"""

import argparse
import functools
import logging
import os
import runpy
import signal
import sys
import threading

from ..paragonhome.bridge import Client
from . import ADDON, TRANSIT_ID
from . import kodi

log = logging.getLogger("pr7tv.transit")


def batch_copies(transfer, files):
    """transfer.copy_tree with its plan handed to `files` (a vfs.Vfs) first, and taken back after."""
    original = transfer.copy_tree
    if getattr(original, "batched", False):
        return

    @functools.wraps(original)
    def copy_tree(source, dest, plan=None, on_progress=None, should_cancel=None):
        if plan is None:
            plan = transfer.survey(source, should_cancel=should_cancel)
            if plan.stopped:
                return original(source, dest, plan=None, on_progress=on_progress, should_cancel=should_cancel)
        files.start_batch(source, dest, plan.files)
        try:
            return original(source, dest, plan=plan, on_progress=on_progress, should_cancel=should_cancel)
        finally:
            files.end_batch()
    copy_tree.batched = True
    transfer.copy_tree = copy_tree


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pr7tv.transit.runner")
    parser.add_argument("--socket", required=True)
    parser.add_argument("--storage", default="/storage")
    parser.add_argument("--ptv-data", required=True)
    parser.add_argument("--addon", default=ADDON)
    parser.add_argument("--script", default="service.py", help="the add-on's script to run (default: its service)")
    parser.add_argument("arguments", nargs="*", help="the script's arguments (RunScript's)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    sys.dont_write_bytecode = True        # nothing written into the add-on's folder (it's checked against its pin)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    client = Client(args.socket)
    # the service's dialogs answer "cancelled" (nothing may hold it up); a script's are shown and waited for
    dialogs = Client(args.socket, timeout=None) if args.script != "service.py" else None
    modules, deliver = kodi.build(client, args.storage, args.addon, args.ptv_data, stop, dialogs=dialogs)
    kodi.base.install(modules)
    threading.Thread(target=client.events, args=(deliver, stop), name="app events", daemon=True).start()
    sys.path.insert(0, os.path.join(args.addon, "resources", "lib"))
    if args.script != "service.py":
        try:
            import transfer
            batch_copies(transfer, modules["xbmcvfs"].vfs)
        except Exception as error:      # noqa: BLE001 - copies still work, a file at a time
            log.warning("folder copies: not batched: %s", error)
    os.makedirs(os.path.join(args.storage, ".kodi", "userdata", "addon_data", TRANSIT_ID), exist_ok=True)
    script = os.path.join(args.addon, args.script)
    sys.argv = [script] + list(args.arguments)
    runpy.run_path(script, run_name="__main__")
    # The script has ended; threads of its own may still be running (Kodi ends the interpreter here): so does this.
    logging.shutdown()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
