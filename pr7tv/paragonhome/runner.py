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
import time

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


# Added to the web remote's page as it's served (the add-on's file stays as it was): what the browser saw while a key
# was held, sent to /pr7/report and written to the log. For the owner's freezes (2026-12-11: no presses reached the
# box for 2.1 s every ~12 s while Down was held on the PC's keyboard in Chrome, and none waited inside the box).
PAGE_PROBE = """<script>
(function () {
  var send = window.fetch, longs = [], waiting = 0, lastKey = 0, lastSend = 0, held = false, said = 0;
  function report(what) {
    if (said++ > 40) { return; }
    try {
      send('/pr7/report', {method: 'POST', credentials: 'same-origin', body: JSON.stringify(what),
                           headers: {'X-Paragon-Remote': '1', 'Content-Type': 'application/json'}});
    } catch (e) {}
  }
  try {
    new PerformanceObserver(function (list) {
      list.getEntries().forEach(function (e) { longs.push([Math.round(e.startTime), Math.round(e.duration)]); });
      if (longs.length > 50) { longs.splice(0, longs.length - 50); }
    }).observe({entryTypes: ['longtask']});
  } catch (e) {}
  function busy(since) {
    return longs.filter(function (l) { return l[0] + l[1] >= since; });
  }
  document.addEventListener('keydown', function (event) {
    var now = performance.now();
    if (event.repeat && held && now - lastKey > 1000) {
      report({what: 'keys', gap: Math.round(now - lastKey), late: Math.round(now - event.timeStamp), waiting: waiting,
              busy: busy(lastKey), hidden: document.hidden, focus: (document.activeElement || {}).tagName || ''});
    }
    held = true;
    lastKey = now;
  }, true);
  document.addEventListener('keyup', function () { held = false; }, true);
  window.fetch = function (url) {
    var answer = send.apply(this, arguments);
    if (String(url).indexOf('/api/action') >= 0) {
      var at = performance.now();
      if (held && lastSend && at - lastSend > 1000) {
        report({what: 'sends', gap: Math.round(at - lastSend), waiting: waiting, busy: busy(lastSend)});
      }
      lastSend = at;
      waiting++;
      answer.then(function () {
        waiting--;
        var took = performance.now() - at;
        if (took > 1000) { report({what: 'answer', took: Math.round(took), waiting: waiting}); }
      }, function () { waiting--; report({what: 'failed', after: Math.round(performance.now() - at)}); });
    }
    return answer;
  };
})();
</script>
"""


def probe_page(remote):
    """The web remote's page (remote.PAGE) with PAGE_PROBE in it, and /pr7/report on its server: each report is
    written to the log as "web remote (the browser's side): {...}"."""
    import json
    log = logging.getLogger("pr7tv.paragonhome")
    if "/pr7/report" in remote.PAGE:
        return
    remote.PAGE = remote.PAGE.replace("</body>", PAGE_PROBE + "</body>", 1)
    handler = remote._Handler
    post = handler._post

    def _post(self, path):
        if path != "/pr7/report":
            return post(self, path)
        if not self._custom_header():
            return self._send_json(403, {"ok": False, "message": "Missing header"})
        report = self._body() or {}
        log.warning("web remote (the browser's side): %s", json.dumps(report, sort_keys=True)[:800])
        return self._send(204, "", "text/plain")
    handler._post = _post


def fresh_tv_half(remote, tv_module, every=1.0):
    """The web remote's television half (what's on, the channel, the picture) made when the page asks for it, at most
    once every `every` seconds, rather than only by Paragon Home's loop: that loop also reads and drives the lights,
    and while it's busy (11 s on the owner's master, 2026-12-12) the page kept the old show's picture for up to a
    minute. tv.snapshot only asks PR7-TV and reads files (the add-on runs the same half on request threads)."""
    log = logging.getLogger("pr7tv.paragonhome")
    server = remote.RemoteServer
    original = server.current_snapshot
    if getattr(original, "fresh_tv", False):
        return
    made = {"at": None, "tv": None}
    lock = threading.Lock()

    def current_snapshot(self):
        snapshot = original(self)
        if not isinstance(snapshot, dict) or "tv" not in snapshot:
            return snapshot
        now = time.monotonic()
        if (made["at"] is None or now - made["at"] >= every) and lock.acquire(blocking=False):
            try:
                made["tv"], made["at"] = tv_module.snapshot(), time.monotonic()
            except Exception as error:                  # noqa: BLE001 - the loop's own half still serves
                log.warning("web remote: the television half: %s", error)
            finally:
                lock.release()
        return dict(snapshot, tv=made["tv"]) if made["tv"] is not None else snapshot
    current_snapshot.fresh_tv = True
    server.current_snapshot = current_snapshot


def watch_service_loop(loop, slow=3.0, clock=time.monotonic, report=None):
    """Paragon Home's service loop busy for `slow` seconds or more between its waits (reading the lights, a sequence,
    copying from the master...) is written to the log with how long and what it was doing. Everything the web remote
    asks of the house waits for that loop (the owner's master: an 11 s wait, 2026-12-12)."""
    import sys
    import traceback
    log = logging.getLogger("pr7tv.paragonhome")
    report = report or (lambda seconds, where: log.warning("Paragon Home's loop was busy %.1f s in:\n%s",
                                                           seconds, where))
    main_id = threading.main_thread().ident

    def run():
        caught = None
        while True:
            time.sleep(0.25)
            since = loop.get("busy_since")
            if since is not None and clock() - since >= slow:
                if caught is None or caught[0] != since:
                    frame = sys._current_frames().get(main_id)
                    caught = (since, "".join(traceback.format_stack(frame)[-10:]) if frame else "?")
            elif caught is not None:
                report(clock() - caught[0] if since is None else since - caught[0], caught[1])
                caught = None
    thread = threading.Thread(target=run, name="service loop watchdog", daemon=True)
    thread.start()
    return thread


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
    if args.script == "service.py":
        try:
            import remote
            import tv as tv_module
            probe_page(remote)
            fresh_tv_half(remote, tv_module)
        except Exception as error:      # noqa: BLE001 - neither is worth the web remote
            logging.getLogger("pr7tv.paragonhome").warning("web remote: not patched: %s", error)
        watch_service_loop(kodi.LOOP)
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
