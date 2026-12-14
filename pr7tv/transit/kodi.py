"""Kodi's modules for Paragon Transit outside Kodi: Paragon Home's stand-ins (paragonhome/kodi.py, built for Transit's
id, name and folder), with what Transit needs besides:

- xbmcvfs: the files on the other boxes (vfs.py: smb:// and sftp:// over SSH, nfs:// through this box's mounts);
- xbmcgui.Window(10000)'s properties kept by the app, so the two halves see each other's as in Kodi, where both run
  in one program: the speed dial's ParagonTransit.Rebooting.<box> (a box rebooted on purpose) reaches the service's
  alerts, and ParagonTransit.Running (Transit is on screen) gives the app's dialogs Transit's background, as
  skin.paragon's did;
- xbmcgui.WindowXMLDialog: the speed dial window. The window is the app's (it draws the add-on's own XML and moves
  the focus by it); this side keeps what Kodi keeps for a script (its properties, the focus) and calls the
  add-on's onInit / onFocus / onClick / onAction as Kodi does, in Kodi's order: a key's focus move first, then the
  script's onAction with the focus already moved (Kodi 17 WindowXML::OnAction: the window's own handling, then the
  Python callback);
- xbmcgui.Dialog().browse for a folder: Kodi's file browser, here a walk down this box's folders in the select
  dialog (from its home folder, /storage, or the root).
"""

import itertools
import logging
import os
import xml.etree.ElementTree as ET

from ..paragonhome import kodi as base
from . import NAME, TRANSIT_ID
from . import vfs as vfs_lib

log = logging.getLogger("pr7tv.transit")

HOME_WINDOW = 10000
ACTION_SELECT_ITEM = 7


def find_xml(script_path, skin, resolution, name):
    """Where Kodi finds a script's window: resources/skins/<skin>/<resolution>/<name>, any of its resolutions."""
    skins = os.path.join(script_path, "resources", "skins")
    for folder in (skin, "Default", "default"):
        for res in (resolution, "1080i", "720p", "1080p", "PAL", "NTSC"):
            path = os.path.join(skins, folder, res, name)
            if os.path.isfile(path):
                return path
    return None


def default_control(path):
    try:
        found = ET.parse(path).getroot().findtext("defaultcontrol")
        return int(found) if found and found.strip().isdigit() else None
    except (OSError, ET.ParseError):
        return None


def build(bridge, storage, addon_path, ptv_data, stop, dialogs=None, ssh=None, local_names=None):
    modules, deliver = base.build(bridge, storage, addon_path, ptv_data, stop, dialogs=dialogs,
                                  addon_id=TRANSIT_ID, addon_name=NAME)
    xbmc, xbmcgui = modules["xbmc"], modules["xbmcgui"]
    translate = xbmc.translatePath
    files = vfs_lib.Vfs(translate, storage=storage, ssh=ssh, local_names=local_names)
    modules["xbmcvfs"] = vfs_lib.module(files, translate)
    modules["xbmcvfs"].vfs = files

    def quietly(op, default, **fields):
        try:
            return bridge.call(op, **fields)
        except OSError as error:
            log.warning("%s %s: %s", op, fields, error)
            return default

    def ask(kind, cancelled, **fields):
        if dialogs is None:
            return cancelled
        try:
            return dialogs.call("dialog", kind=kind, **fields)
        except OSError as error:
            log.warning("dialog %s: %s", kind, error)
            return cancelled

    class Window:
        """Kodi's windows' properties. The home window's are the app's (shared by Transit's two processes); others'
        are this process's. Kodi lower-cases a property's name."""
        local = {}

        def __init__(self, window_id=HOME_WINDOW):
            self._id = window_id

        def getProperty(self, name):  # noqa: N802
            name = str(name).lower()
            if self._id == HOME_WINDOW:
                return quietly("property", "", window=self._id, name=name) or ""
            return Window.local.get((self._id, name), "")

        def setProperty(self, name, value):  # noqa: N802
            name = str(name).lower()
            if self._id == HOME_WINDOW:
                quietly("setproperty", None, window=self._id, name=name, value=str(value))
            else:
                Window.local[(self._id, name)] = str(value)

        def clearProperty(self, name):  # noqa: N802
            self.setProperty(name, "")
            Window.local.pop((self._id, str(name).lower()), None)

    class Action:
        def __init__(self, action_id, button=0):
            self._id, self._button = int(action_id), int(button)

        def getId(self):  # noqa: N802
            return self._id

        def getButtonCode(self):  # noqa: N802
            return self._button

        def getAmount1(self):  # noqa: N802
            return 0.0

        def getAmount2(self):  # noqa: N802
            return 0.0

    class Control:
        def __init__(self, control_id):
            self._id = control_id

        def getId(self):  # noqa: N802
            return self._id

    window_ids = itertools.count(13000)          # Kodi numbers scripts' windows from WINDOW_PYTHON_START

    class WindowXML:
        """A script's window from its own XML, drawn by the app (bridge "dialog" kind "window"): each request says
        what the window shows (its properties, and the focus when the script set it) and is answered with the next
        thing the remote did there (an action with the focus after Kodi's move, a click, or "closed")."""

        def __init__(self, xmlFilename, scriptPath, defaultSkin="Default", defaultRes="720p",  # noqa: N803
                     isMedia=False):  # noqa: N803
            self._xml = find_xml(scriptPath, defaultSkin, defaultRes, xmlFilename)
            self._media = os.path.join(scriptPath, "resources", "skins", defaultSkin, "media")
            self._properties = {}
            self._focus = default_control(self._xml) if self._xml else None
            self._focus_set = None
            self._open = False
            self._callbacks = []
            self._window_id = next(window_ids)

        # -- what Kodi offers a script -----------------------------------------------------------------------------
        def setProperty(self, key, value):  # noqa: N802
            self._properties[str(key).lower()] = str(value)

        def getProperty(self, key):  # noqa: N802
            return self._properties.get(str(key).lower(), "")

        def clearProperty(self, key):  # noqa: N802
            self._properties.pop(str(key).lower(), None)

        def clearProperties(self):  # noqa: N802
            self._properties.clear()

        def getFocusId(self):  # noqa: N802
            if self._focus is None:
                raise RuntimeError("No control in this window has focus")
            return self._focus

        def setFocusId(self, control_id):  # noqa: N802
            if control_id != self._focus:
                self._callbacks.append(("onFocus", control_id))
            self._focus = self._focus_set = int(control_id)

        def setFocus(self, control):  # noqa: N802
            self.setFocusId(control.getId())

        def getFocus(self):  # noqa: N802
            return Control(self.getFocusId())

        def getControl(self, control_id):  # noqa: N802
            return Control(control_id)

        def getResolution(self):  # noqa: N802
            return 0

        def close(self):
            self._open = False

        def show(self):
            self.doModal()

        def onInit(self):  # noqa: N802
            pass

        def onFocus(self, control_id):  # noqa: N802
            pass

        def onClick(self, control_id):  # noqa: N802
            pass

        def onAction(self, action):  # noqa: N802
            pass

        # -- the window on the television ----------------------------------------------------------------------
        def _state(self, open_=True):
            state = {"xml": self._xml, "media": self._media, "window": self._window_id, "open": open_,
                     "properties": dict(self._properties)}
            if self._focus_set is not None:
                state["focus"] = self._focus_set
            self._focus_set = None
            return state

        def _run_callbacks(self):
            while self._callbacks and self._open:
                name, argument = self._callbacks.pop(0)
                try:
                    getattr(self, name)(*(() if argument is None else (argument,)))
                except Exception:                   # noqa: BLE001 - as Kodi: a callback's error is logged
                    log.exception("%s", name)
            self._callbacks = []

        def doModal(self):  # noqa: N802
            if self._xml is None or dialogs is None:
                log.warning("the window can't be shown here")
                return
            self._open = True
            self._callbacks = [("onInit", None)]
            while True:
                self._run_callbacks()
                if not self._open or stop.is_set():
                    break
                event = ask("window", None, **self._state()) or {"event": "closed"}
                kind = event.get("event")
                if kind == "closed":
                    break
                focus = event.get("focus")
                if focus is not None and focus != self._focus:
                    self._focus = focus
                    self._callbacks.append(("onFocus", focus))
                if kind == "click":
                    self._callbacks.append(("onClick", event.get("control", focus)))
                    self._callbacks.append(("onAction", Action(ACTION_SELECT_ITEM)))
                elif kind == "action":
                    self._callbacks.append(("onAction", Action(event.get("id", 0), event.get("button", 0))))
            self._open = False
            ask("window", None, **self._state(open_=False))

    class WindowXMLDialog(WindowXML):
        pass

    def browse(type, heading, shares, mask="", useThumbs=False, treatAsFolder=False,  # noqa: A002, N803
               defaultt="", enableMultiple=False):  # noqa: N803
        """Dialog().browse for a folder (type 0): walked in the select dialog; defaultt when cancelled, as Kodi."""
        if type != 0:
            return defaultt
        roots = [("Home folder", storage + "/"), ("Root filesystem", "/")]
        path = None
        while True:
            if path is None:
                labels, targets = [name for name, _ in roots], [folder for _, folder in roots]
            else:
                folders, _files = files.listdir(path)
                parent = os.path.dirname(path.rstrip("/"))
                at_root = any(path == folder for _, folder in roots)
                labels = ["..", "Choose this folder"] + folders
                targets = [None if at_root else parent.rstrip("/") + "/", "choose"] + \
                    [path + name + "/" for name in folders]
            row = int(ask("select", -1, heading="%s  %s" % (heading, path or ""),
                          labels=labels, preselect=-1))
            if row < 0:
                return defaultt
            chosen = targets[row]
            if chosen == "choose":
                return path
            path = chosen

    xbmcgui.Window = Window
    xbmcgui.WindowXML, xbmcgui.WindowXMLDialog, xbmcgui.Action, xbmcgui.Control = \
        WindowXML, WindowXMLDialog, Action, Control
    xbmcgui.WindowDialog = WindowXMLDialog
    xbmcgui.Dialog.browse = lambda self, *args, **kwargs: browse(*args, **kwargs)
    return modules, deliver
