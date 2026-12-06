"""Maintenance's NFO renamers: Paragon TV's own nfo_renamer_bumpers / _movies / _television, unchanged.

The three scripts (script.paragontv resources/lib, commit fce184d; tests/test_renamers.py checks they are the
same bytes) rename a share's videos and NFOs to Paragon TV's extended names from their NFOs. They run here
the way Kodi ran them (their IN_KODI paths: the movies one can't run any other way, it imports xbmcvfs
unconditionally), with stand-ins for the few Kodi calls they make (kodi.py: xbmcvfs's File / exists /
listdir / rename over the master's mount of the share, xbmc.log into the log). The share is the one named
by NFOBumpersPath / NFOMoviesPath / NFOTelevisionPath (Paragon TV's settings, which the scripts read in
Kodi), recursively and for real, as the preset timer ran them (RunScript(..., --silent)).

Like Paragon TV, they run only where the day plan has a maintenance phase: the master's presets.
"""

import importlib
import logging
import os

log = logging.getLogger("pr7tv.renamers")

TASKS = {
    # task: (module, setting with the share, Paragon TV's name for it in its "complete" toast)
    "NFOBumpers": ("nfo_renamer_bumpers", "NFOBumpersPath", "Bumpers"),
    "NFOMovies": ("nfo_renamer_movies", "NFOMoviesPath", "Movies"),
    "NFOTelevision": ("nfo_renamer_television", "NFOTelevisionPath", "TV Shows"),
}


def _load(module_name):
    """Import a renamer with the Kodi stand-ins as its xbmc modules (only while it imports: they stay
    bound in it, and nothing else sees them)."""
    import sys
    from . import kodi
    saved = {name: sys.modules.get(name) for name in kodi.MODULES}
    sys.modules.update(kodi.MODULES)
    try:
        return importlib.import_module("." + module_name, __name__)
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


def run(task, config, local_path):
    """Run one renamer. local_path(Kodi address) -> the folder here, or None. Returns Paragon TV's toast
    ("NFO Renamer", "<what> complete" / "<what> failed"), or None when it didn't run (no share set: Paragon
    TV skipped it then too, with no toast)."""
    module_name, setting, what = TASKS[task]
    address = (config.get(setting) or "").strip()
    if not address:
        log.warning("%s: %s isn't set", task, setting)
        return None
    folder = local_path(address)
    if not folder or not os.path.isdir(folder):
        log.error("%s: %s isn't mounted here", task, address)
        return "%s failed" % what
    module = _load(module_name)
    import contextlib
    import io
    printed = io.StringIO()
    try:
        with contextlib.redirect_stdout(printed):        # its report (Kodi's log) into ours
            result = module.run_renamer(folder, dry_run=False, recursive=True)
    except Exception:                                   # noqa: BLE001 - as the script's own guard
        log.exception("%s failed", task)
        result = 1
    for line in printed.getvalue().splitlines():
        if line.strip():
            log.info("%s: %s", task, line)
    return "%s %s" % (what, "complete" if result == 0 else "failed")
