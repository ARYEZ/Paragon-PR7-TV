"""The standalone box's updates from PR7-TV's GitHub releases.

    python -m pr7tv.system.update check     (daily, pr7tv-update.timer: fetch a newer version and get it ready)
    python -m pr7tv.system.update apply     (the session, before PR7-TV starts: switch to the version got ready)

/opt/pr7tv holds the versions side by side:

    releases/<version>/      PR7-TV's code (pr7tv/, requirements.txt) and venv -> ../../venvs/<requirements' sha256>
    venvs/<sha256>/          a Python environment with those requirements (made only when they change)
    current, previous, next  links to releases/<version>: what runs, what ran before, what's ready

A check reads the latest release's pr7tv-update.json ({"version", "file", "sha256", "requirements"}), and with
a newer version downloads its file, checks its sha256, unpacks it, makes the venv if needed and points `next` at
it. Nothing running is touched: PR7-TV restarts into it the next time the television is off (App's
restart_when, exit code 75) or the box starts. The session goes back to `previous` if the new version keeps
failing to start (pr7tv.system.session).
"""

import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

log = logging.getLogger("pr7tv.update")

ROOT = "/opt/pr7tv"
REPOSITORY = "ARYEZ/Paragon-PR7-TV"
MANIFEST_URL = "https://github.com/%s/releases/latest/download/pr7tv-update.json" % REPOSITORY
FILE_URL = "https://github.com/%s/releases/download/v{version}/{file}" % REPOSITORY
COMPLETE = ".complete"


def version_key(version):
    return tuple(int(part) if part.isdigit() else 0 for part in str(version).lstrip("v").split("."))


def _link(root, name):
    path = os.path.join(root, name)
    return os.path.realpath(path) if os.path.islink(path) else None


def _point(root, name, release):
    """root/name -> release (replaced in one step)."""
    link = os.path.join(root, name)
    temporary = link + ".new"
    if os.path.lexists(temporary):
        os.remove(temporary)
    os.symlink(os.path.relpath(release, root), temporary)
    os.replace(temporary, link)


def running_version(root=ROOT):
    current = _link(root, "current")
    return os.path.basename(current) if current else None


def _fetch_json(url, opener):
    with opener(url, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def _download(url, path, opener):
    with opener(url, timeout=600) as response, open(path, "wb") as handle:
        shutil.copyfileobj(response, handle)


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def make_venv(path, requirements, python="python3", run=subprocess.run):
    """A Python environment at `path` with the requirements; marked complete (COMPLETE) only once it's all in."""
    shutil.rmtree(path, ignore_errors=True)
    for command in ([python, "-m", "venv", path],
                    [os.path.join(path, "bin", "pip"), "install", "-q", "--no-cache-dir", "-r", requirements]):
        if run(command).returncode != 0:
            shutil.rmtree(path, ignore_errors=True)
            raise OSError("%s failed" % " ".join(command[:3]))
    open(os.path.join(path, COMPLETE), "w").close()


def check(root=ROOT, opener=urllib.request.urlopen, venv=make_venv):
    """A newer release, if there is one, made ready as `next`. Its version, or None."""
    manifest = _fetch_json(MANIFEST_URL, opener)
    version, name, sha = manifest["version"], manifest["file"], manifest["sha256"]
    running = running_version(root)
    if running and version_key(version) <= version_key(running):
        log.info("up to date (%s)", running)
        return None
    if os.path.basename(_link(root, "next") or "") == version:
        log.info("%s is already ready", version)
        return version
    releases = os.path.join(root, "releases")
    os.makedirs(releases, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as work:
        archive = os.path.join(work, name)
        _download(FILE_URL.format(version=version, file=name), archive, opener)
        if _sha256(archive) != sha:
            raise OSError("the download of %s doesn't match its sha256" % version)
        unpacked = os.path.join(work, "release")
        with tarfile.open(archive) as tar:
            tar.extractall(unpacked, filter="data")
        top = os.listdir(unpacked)
        source = os.path.join(unpacked, top[0]) if len(top) == 1 and os.path.isdir(os.path.join(unpacked, top[0])) \
            else unpacked
        if not os.path.isfile(os.path.join(source, "pr7tv", "__init__.py")):
            raise OSError("%s isn't PR7-TV" % name)
        requirements = os.path.join(source, "requirements.txt")
        environment = os.path.join(root, "venvs", _sha256(requirements))
        if not os.path.isfile(os.path.join(environment, COMPLETE)):
            os.makedirs(os.path.dirname(environment), exist_ok=True)
            venv(environment, requirements)
        os.symlink(os.path.relpath(environment, os.path.join(releases, version)), os.path.join(source, "venv"))
        release = os.path.join(releases, version)
        shutil.rmtree(release, ignore_errors=True)
        shutil.move(source, release)
    _point(root, "next", release)
    tidy(root)
    log.info("%s is ready (running %s)", version, running)
    return version


def apply(root=ROOT):
    """`next` becomes `current` (and `current` `previous`). The version now current."""
    ready = _link(root, "next")
    if ready and os.path.isdir(ready):
        current = _link(root, "current")
        if current and current != ready:
            _point(root, "previous", current)
        _point(root, "current", ready)
        log.info("now running %s", os.path.basename(ready))
    if os.path.lexists(os.path.join(root, "next")):
        os.remove(os.path.join(root, "next"))
    return running_version(root)


def roll_back(root=ROOT):
    """Back to `previous` (the new version failed). The version now current, or None if there's none to go to."""
    previous = _link(root, "previous")
    if not previous or not os.path.isdir(previous):
        return None
    _point(root, "current", previous)
    os.remove(os.path.join(root, "previous"))
    log.warning("went back to %s", os.path.basename(previous))
    return os.path.basename(previous)


def tidy(root=ROOT):
    """Releases and venvs nothing points at any more."""
    kept = {path for path in (_link(root, name) for name in ("current", "previous", "next")) if path}
    releases = os.path.join(root, "releases")
    for name in os.listdir(releases):
        path = os.path.join(releases, name)
        if os.path.realpath(path) not in kept:
            shutil.rmtree(path, ignore_errors=True)
    used = {os.path.realpath(os.path.join(path, "venv")) for path in kept}
    venvs = os.path.join(root, "venvs")
    for name in os.listdir(venvs) if os.path.isdir(venvs) else []:
        path = os.path.join(venvs, name)
        if os.path.realpath(path) not in used:
            shutil.rmtree(path, ignore_errors=True)


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(name)s %(levelname)s %(message)s")
    what = (argv if argv is not None else sys.argv[1:]) or ["check"]
    if what[0] == "check":
        try:
            check()
        except (OSError, ValueError, KeyError, tarfile.TarError) as error:
            log.error("update check failed: %s", error)
            return 1
    elif what[0] == "apply":
        apply()
    elif what[0] == "rollback":
        return 0 if roll_back() else 1
    else:
        print("usage: python -m pr7tv.system.update check|apply|rollback", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
