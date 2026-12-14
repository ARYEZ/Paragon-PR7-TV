"""The line between Paragon Home (its own process, pr7tv.paragonhome.runner) and the PR7-TV app: JSON lines over a
Unix socket.

Paragon Home asks ({"id": n, "op": ..., ...} -> {"id": n, "result": ...} or {"id": n, "error": "..."}):

    rpc       {"method", "params"}   Kodi JSON-RPC, the methods Paragon Home calls (Input.*, Player.*, Application.*)
    builtin   {"command"}            Kodi builtins: Action(...), SetVolume(...), Reboot, RunScript(...), ...
    property  {"window", "name"}     a window property (Paragon TV's PTV.* on the home window)
    cond      {"condition"}          getCondVisibility
    infolabel {"label"}              getInfoLabel
    player    {"what"}               isPlaying / getPlayingFile / getTime / getTotalTime / title
    window    {"which": "window" | "dialog"}   Kodi's id of the window / dialog showing
    notify    {"heading", "message", "seconds"}
    dialog    {"kind", ...}          one of Kodi's dialogs on the television (select, yesno, ok, keyboard...),
                                     answered when it's answered: no time limit (its own connection, Client(timeout=None))
    progress  {"action", "id", ...}  Kodi's progress dialogs (create / update / close / state)
    events    {}                     this connection then receives the app's events, one line each:
                                     {"event": "playback", "what": "started" | "paused" | "resumed" | "stopped" | "ended"}

The app answers on its own (Qt) thread: Server queues each request and the app calls Server.serve_pending(), so nothing
Paragon Home asks reaches the television from another thread. `wake` (from the bridge's thread) has the app do that at
once: waiting for its 200 ms timer made each of the ~17 questions behind one web remote update wait its turn, and a
channel change took 10-30 s to reach the phone (the owner, 2026-12-09; instant in Kodi).
"""

import itertools
import json
import logging
import os
import queue
import socket
import threading
import time

log = logging.getLogger("pr7tv.paragonhome")

TIMEOUT = 10.0
SLOW = 0.5                   # a request that takes this long is written to the log (finding the owner's freezes)
DEFERRED = ("dialog",)       # answered when the person has answered, by the app calling reply()


class KeyGaps:
    """Notes when the web remote's keys arrive; a gap of a second or more in the middle of a held button (keys coming
    several a second before and after) is written to the log, saying where it was seen. For the owner's freezes
    (2026-12-10): a gap seen in Paragon Home as well as PR7-TV means the keys were late reaching the box."""

    def __init__(self, where, clock=time.monotonic):
        self.where, self.clock = where, clock
        self.times = []

    def note(self):
        now = self.clock()
        self.times = [t for t in self.times if now - t < 10.0] + [now]
        times = self.times
        if len(times) >= 4:
            gap = times[-2] - times[-3]
            before = times[-3] - times[-4]
            after = times[-1] - times[-2]
            if 1.0 <= gap <= 8.0 and before < 0.4 and after < 0.4:
                log.warning("web remote: no keys reached %s for %.1f s in the middle of a held button", self.where, gap)


class Server:
    """The app's end. handler(request) -> result (raise to answer with an error); called by serve_pending()."""

    def __init__(self, path, handler, dialog_handler=None, wake=None):
        self.path = path
        self.handler = handler
        self.wake = wake                          # called (on the bridge's thread) when a request is waiting
        self.dialog_handler = dialog_handler      # (request, reply) for DEFERRED ops: reply(result) or reply(error=)
        self.pending = queue.Queue()
        self.listeners = []
        self.lock = threading.Lock()
        if os.path.exists(path):
            os.remove(path)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(path)
        os.chmod(path, 0o600)
        self.sock.listen(8)
        self.closed = False
        threading.Thread(target=self._accept, name="paragon home bridge", daemon=True).start()

    def _accept(self):
        while not self.closed:
            try:
                connection, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection):
        reader = connection.makefile("r", encoding="utf-8")
        try:
            for line in reader:
                try:
                    request = json.loads(line)
                except ValueError:
                    continue
                if request.get("op") == "events":
                    with self.lock:
                        self.listeners.append(connection)
                    continue
                done = threading.Event()
                slot = {"_queued": time.monotonic()}
                self.pending.put((request, slot, done))
                if self.wake is not None:
                    try:
                        self.wake()
                    except Exception:               # noqa: BLE001 - the app's timer still serves it
                        log.exception("waking the app")
                if not done.wait(None if request.get("op") in DEFERRED else TIMEOUT):
                    slot = {"error": "the television didn't answer"}
                slot.pop("_queued", None)
                answer = dict(slot, id=request.get("id"))
                connection.sendall((json.dumps(answer) + "\n").encode("utf-8"))
        except OSError:
            pass
        finally:
            with self.lock:
                if connection in self.listeners:
                    self.listeners.remove(connection)
            connection.close()

    def serve_pending(self):
        """On the app's thread: answer what's waiting."""
        while True:
            try:
                request, slot, done = self.pending.get_nowait()
            except queue.Empty:
                return
            if request.get("op") in DEFERRED:
                self._defer(request, slot, done)
                continue
            started = time.monotonic()
            waited = started - slot.get("_queued", started)
            try:
                slot["result"] = self.handler(request)
            except Exception as error:              # noqa: BLE001 - told to the asker, not raised here
                slot["error"] = str(error) or error.__class__.__name__
            took = time.monotonic() - started
            if waited + took > SLOW:
                log.warning("bridge: %s %s waited %.1f s for the app, answered in %.1f s", request.get("op"),
                            request.get("method") or request.get("name") or request.get("what") or "", waited, took)
            done.set()

    def _defer(self, request, slot, done):
        def reply(result=None, error=None):
            if done.is_set():
                return
            if error is not None:
                slot["error"] = str(error)
            else:
                slot["result"] = result
            done.set()
        if self.dialog_handler is None:
            reply(error="no dialogs here")
            return
        try:
            self.dialog_handler(request, reply)
        except Exception as error:                  # noqa: BLE001 - told to the asker
            reply(error=str(error) or error.__class__.__name__)

    def send_event(self, event):
        line = (json.dumps(event) + "\n").encode("utf-8")
        with self.lock:
            listeners = list(self.listeners)
        for connection in listeners:
            try:
                connection.sendall(line)
            except OSError:
                pass

    def close(self):
        self.closed = True
        try:
            self.sock.close()
        finally:
            if os.path.exists(self.path):
                os.remove(self.path)


class Client:
    """Paragon Home's end (in the runner): call(op, **fields) -> result; raises OSError when the app can't be
    reached or answers with an error."""

    def __init__(self, path, timeout=TIMEOUT + 5):
        self.path = path
        self.timeout = timeout                     # None: wait as long as it takes (the dialogs)
        self.lock = threading.Lock()
        self.ids = itertools.count(1)
        self.sock = None
        self.reader = None

    def _connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)
        self.reader = self.sock.makefile("r", encoding="utf-8")

    def call(self, op, **fields):
        asked = time.monotonic()
        with self.lock:
            got_it = time.monotonic()
            self.busy_with = op
            request = dict(fields, op=op, id=next(self.ids))
            for attempt in (1, 2):                 # the app may have restarted: connect again once
                try:
                    if self.sock is None:
                        self._connect()
                    self.sock.sendall((json.dumps(request) + "\n").encode("utf-8"))
                    line = self.reader.readline()
                    if not line:
                        raise OSError("the app closed the connection")
                    answer = json.loads(line)
                    break
                except (OSError, ValueError) as error:
                    self._drop()
                    if attempt == 2:
                        raise OSError("PR7-TV can't be reached: %s" % error) from error
            self.busy_with = None
        done = time.monotonic()
        if done - asked > SLOW and op not in DEFERRED:      # (a dialog waits for the person: not slow)
            log.warning("bridge (Paragon Home's side): %s %s took %.1f s: %.1f s waiting its turn, %.1f s for PR7-TV's "
                        "answer", op, fields.get("method") or fields.get("name") or fields.get("what") or "",
                        done - asked, got_it - asked, done - got_it)
        if "error" in answer:
            raise OSError(answer["error"])
        return answer.get("result")

    def events(self, on_event, stop):
        """Until stop is set: on_event(event) for each of the app's events (reconnecting as needed)."""
        while not stop.is_set():
            try:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.connect(self.path)
                sock.sendall(b'{"op": "events"}\n')
                for line in sock.makefile("r", encoding="utf-8"):
                    if stop.is_set():
                        break
                    try:
                        on_event(json.loads(line))
                    except Exception as error:      # noqa: BLE001 - one bad event isn't the rest
                        log.warning("event %r: %s", line, error)
            except OSError:
                pass
            stop.wait(2)

    def _drop(self):
        try:
            if self.sock is not None:
                self.sock.close()
        except OSError:
            pass
        self.sock = self.reader = None
