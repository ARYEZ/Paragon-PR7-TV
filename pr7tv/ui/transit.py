"""The app's side of Paragon Transit (pr7tv/transit): the owner's add-on for moving folders between the boxes, run from
its own code in processes of its own, as Paragon Home is (ui/paragon_home.py, whose Link this is built on):

- its service (service.py: the network watch once a minute, the offline alerts, the network history CSVs) for as
  long as Transit is switched on here (Paragon Add-ons' "Paragon Transit"; remembered as pr7tv_enabled in its
  settings.xml, and on by itself on a box that has Transit's data, as Kodi started it at every login there), started
  again 30 s after it stops;
- its speed dial and menus (default.py, Kodi's RunAddOn(script.paragon.transit): the home menu's Paragon Transit, as
  skin.paragon's home menu had it) and RunScript(script.paragon.transit,...) from its settings' buttons, in a process
  that ends when you back out;
- what they ask: Kodi's dialogs (Link's), the speed dial window (an AddonWindow over the add-on's own XML: "dialog"
  kind "window"), the home window's properties (both processes share them, as in Kodi), notifications (with
  Transit's logo, the add-on's icon.png, as Kodi showed them).

Transit's data stays where Kodi kept it: /storage/.kodi/userdata/addon_data/script.paragon.transit.
"""

import collections
import logging
import os
import subprocess
import sys
import tempfile

from PySide6.QtCore import Qt

from ..paragonhome.kodi import defaults_of, read_settings, write_settings
from ..transit import ADDON, ICON, NAME, profile
from .addonwindow import (ACTION_CONTEXT_MENU, ACTION_MOVE_DOWN, ACTION_MOVE_LEFT, ACTION_MOVE_RIGHT,
                          ACTION_MOVE_UP, ACTION_NAV_BACK, ACTION_PREVIOUS_MENU, AddonWindow)
from .paragon_home import RESTART_AFTER, Link

log = logging.getLogger("pr7tv.transit")

HERE = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(HERE, "media")
RUNNING = "paragontransit.running"         # Window(Home).Property(ParagonTransit.Running): Transit is on screen
SWITCH = "pr7tv_enabled"                   # Paragon Add-ons' switch, kept in Transit's settings.xml
KEY_ACTIONS = {Qt.Key.Key_Left: ACTION_MOVE_LEFT, Qt.Key.Key_Right: ACTION_MOVE_RIGHT, Qt.Key.Key_Up: ACTION_MOVE_UP,
               Qt.Key.Key_Down: ACTION_MOVE_DOWN, Qt.Key.Key_Backspace: ACTION_NAV_BACK,
               Qt.Key.Key_Escape: ACTION_PREVIOUS_MENU, Qt.Key.Key_C: ACTION_CONTEXT_MENU,
               Qt.Key.Key_Menu: ACTION_CONTEXT_MENU}
SELECT_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Select)


def settings_file(storage):
    return os.path.join(profile(storage), "settings.xml")


def settings(storage):
    """Transit's settings as the add-on reads them: its defaults, then the box's."""
    values = defaults_of(ADDON)
    values.update(read_settings(settings_file(storage)))
    return values


def switched_on(storage):
    """Paragon Add-ons' Paragon Transit switch. Set: as set. Never set: on when this box has Transit's data (it was
    installed here under Kodi, which ran its service at every login), else off."""
    value = read_settings(settings_file(storage)).get(SWITCH)
    if value in ("true", "false"):
        return value == "true"
    folder = profile(storage)
    return os.path.isfile(os.path.join(folder, "places.json")) or os.path.isfile(os.path.join(folder, "settings.xml"))


def switch(storage, on):
    values = read_settings(settings_file(storage))
    values[SWITCH] = "true" if on else "false"
    write_settings(settings_file(storage), values)


class TransitLink(Link):
    def __init__(self, app, storage="/storage", socket_path=None, spawn=True, service=None):
        self.service_on = switched_on(storage) if service is None else service
        self.home_properties = {}
        self.window = None            # the speed dial window (AddonWindow) while it's up
        self.window_reply = None      # the add-on waiting for what the remote does in it
        self.window_events = collections.deque()   # what the remote did while the add-on was busy
        self.after_panel = None       # RunScript arguments to open once the running panel has gone
        directory = "/run" if os.access("/run", os.W_OK) else tempfile.gettempdir()
        super().__init__(app, storage=storage, spawn=spawn,
                         socket_path=socket_path or os.path.join(directory, "pr7tv-transit.sock"))

    # -- the processes -------------------------------------------------------------------------------------------

    def _command(self, *extra):
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        env = dict(os.environ, PYTHONPATH=root + os.pathsep + os.environ.get("PYTHONPATH", ""))
        return [sys.executable, "-m", "pr7tv.transit.runner", "--socket", self.socket_path, "--storage", self.storage,
                "--ptv-data", self.app.station.data_dir, *extra], env

    def start_process(self):
        """Transit's service, while it's switched on."""
        if not self.service_on:
            return
        command, env = self._command()
        self.process = subprocess.Popen(command, env=env)
        log.info("Paragon Transit's service started (%s)", ADDON)

    def set_service(self, on):
        self.service_on = on
        if on and (self.process is None or self.process.poll() is not None):
            self.stopped_at = None
            self.start_process()
        elif not on and self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
            self.process = None

    def open_panel(self, arguments=()):
        """Kodi's RunAddOn(script.paragon.transit) (no arguments: the speed dial, or the menus if its settings say
        so) or RunScript(script.paragon.transit,<arguments>). A RunScript while it's open (its settings' buttons:
        "Add a box by its address...", "Box status", "Network") takes its place. False if it can't be started."""
        if self.panel is not None and self.panel.poll() is None:
            if not arguments:
                return False
            self.panel.kill()                # it's waiting on its settings dialog: it can't hear a SIGTERM
            self.after_panel = tuple(arguments)
            return True
        command, env = self._command("--script", "default.py", "--", *arguments)
        self.panel = subprocess.Popen(command, env=env)
        log.info("Paragon Transit's %s opened", " ".join(arguments) or "speed dial")
        return True

    def stop(self):
        self.close_window()
        super().stop()

    def tick(self):
        """From the app's timer: answer Transit, keep its service going while it's on, follow its panel."""
        self.server.serve_pending()
        if self.waiting is not None and self.app.flow is not self.waiting[0]:
            _flow, reply, cancelled = self.waiting
            self.waiting = None
            reply(cancelled)
        if self.panel is not None and self.panel.poll() is not None:
            self.panel = None
            self._panel_closed()
            if self.after_panel is not None:
                arguments, self.after_panel = self.after_panel, None
                self.open_panel(arguments)
        if self.spawn and self.service_on and self.process is not None and self.process.poll() is not None:
            now = self.app.clock()
            if self.stopped_at is None:
                self.stopped_at = now
                log.error("Paragon Transit's service stopped (exit %s); starting it again in %d s",
                          self.process.returncode, RESTART_AFTER)
            elif now - self.stopped_at >= RESTART_AFTER:
                self.stopped_at = None
                self.start_process()

    def _panel_closed(self):
        super()._panel_closed()
        self.close_window()
        # the panel clears this as it ends (main()'s finally), unless it was ended for it
        self.home_properties.pop(RUNNING, None)

    @property
    def on_screen(self):
        """Transit is on screen (its ParagonTransit.Running): Kodi's dialogs take its background."""
        return bool(self.home_properties.get(RUNNING))

    # -- what Transit asks -------------------------------------------------------------------------------------

    def handle(self, request):
        op = request.get("op")
        if op == "property":
            name = str(request.get("name") or "").lower()
            if name.startswith("ptv."):
                return super().handle(request)
            return self.home_properties.get(name, "")
        if op == "setproperty":
            name, value = str(request.get("name") or "").lower(), str(request.get("value") or "")
            if value:
                self.home_properties[name] = value
            else:
                self.home_properties.pop(name, None)
            return None
        if op == "notify":
            self.app.notify(str(request.get("message") or ""), seconds=float(request.get("seconds") or 5),
                            heading=str(request.get("heading") or NAME), image=self.icon(request.get("icon")))
            return None
        if op in ("rpc", "builtin", "player"):
            raise ValueError("Paragon Transit doesn't ask PR7-TV for %s" % op)
        return super().handle(request)

    @staticmethod
    def icon(path, default=ICON):
        """A notification's picture: the one named, if it's here (special://skin/media/... from PR7-TV's copy of the
        skin's art), else `default` (Transit's logo)."""
        path = str(path or "")
        if path.startswith("special://skin/media/"):
            path = os.path.join(MEDIA, path[len("special://skin/media/"):])
        return path if path and os.path.isfile(path) else default

    def dialog(self, request, reply):
        if request.get("kind") == "window":
            return self.window_request(request, reply)
        return super().dialog(request, reply)

    # -- the speed dial window ---------------------------------------------------------------------------------

    def window_request(self, request, reply):
        """The add-on's window says what it shows; answered with the next thing the remote does in it."""
        if not request.get("open"):
            self.close_window(answer=False)
            reply({"event": "closed"})
            return
        window = self.window
        if window is None or window.window_id != request.get("window") or window.xml != request.get("xml"):
            # the add-on's media first: Kodi looked in the skin first, but skin.paragon has neither texture this
            # window names, and PR7-TV's media folder holds Paragon TV's own ptvButtonFocus.png, not Transit's
            window = AddonWindow(request.get("xml"), (request.get("media"), MEDIA), request.get("window"))
            self.window = window
            self.window_events.clear()
        window.properties = dict(request.get("properties") or {})
        if request.get("focus") is not None:
            window.set_focus(int(request["focus"]))
        if self.window_reply is not None:
            self.window_reply({"event": "closed"})
        self.window_reply = reply
        if self.window_events:
            self._answer(self.window_events.popleft())

    def _answer(self, event):
        reply, self.window_reply = self.window_reply, None
        if reply is None:
            self.window_events.append(event)
        else:
            reply(event)

    def close_window(self, answer=True):
        if self.window_reply is not None and answer:
            self.window_reply({"event": "closed"})
        self.window_reply = None
        self.window = None
        self.window_events.clear()

    def window_key(self, key):
        """A key while the window is up: Kodi's move, then the action for the script; Select clicks."""
        window = self.window
        action = KEY_ACTIONS.get(key)
        if key in SELECT_KEYS:
            self._answer({"event": "click", "control": window.focus, "focus": window.focus})
        elif action in (ACTION_MOVE_LEFT, ACTION_MOVE_RIGHT, ACTION_MOVE_UP, ACTION_MOVE_DOWN):
            self._answer({"event": "action", "id": action, "focus": window.move(action)})
        elif action is not None:
            self._answer({"event": "action", "id": action, "focus": window.focus})
        return True

    def window_view(self):
        if self.window is None:
            return {"open": False}
        return self.window.view()
