"""Master and satellites (engine/satellites.py) as Paragon TV's push script and satellite look-up."""

import os
import subprocess

import pytest

from pr7tv.engine.config import PtvConfig
from pr7tv.engine.satellites import master_preset_reader, push


def _data(tmp_path, logos=True, genres=False):
    tmp_path = __import__("pathlib").Path(tmp_path)
    (tmp_path / "settings2.xml").write_text("<settings/>")
    (tmp_path / "cache").mkdir(exist_ok=True)
    if logos:
        (tmp_path / "logos").mkdir(exist_ok=True)
    if genres:
        (tmp_path / "excluded_recommendation_genres.json").write_text("[]")
    (tmp_path / "library.json").write_text('{"version": 3, "items": []}')
    return str(tmp_path)


def _push(tmp_path, settings, failing=(), rsync=True, **data):
    calls, said = [], []

    def call(command):
        calls.append(command)
        return 1 if any(part in " ".join(command) for part in failing) else 0

    def quiet(command):
        calls.append(command)
        if command[0] == "which":
            return 0 if rsync else 1
        return 1 if any(part in " ".join(command) for part in failing) else 0

    result = push(PtvConfig({}, settings), _data(tmp_path, **data), notify=lambda m, heading="PTV Push": said.append((heading, m)),
                  call=call, quiet=quiet)
    return result, calls, said


def test_the_push_to_two_satellites(tmp_path):
    ok, calls, said = _push(tmp_path, {"EnableMasterPush": "true", "SlaveIP1": "10.0.0.11", "SlaveIP3": "10.0.0.13"},
                            genres=True)
    assert ok and said == [("PTV Push", "Pushing to 2 satellite(s)"), ("Push Complete", "Updated 2 satellite(s)")]
    data = "/storage/.kodi/userdata/addon_data/script.paragontv/"
    first = [c for c in calls if "root@10.0.0.11" in " ".join(c)]
    assert first[0] == ["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", "root@10.0.0.11", 'echo "connected"']
    assert first[1] == ["ssh", "root@10.0.0.11", "mkdir -p " + data + "cache"]
    assert first[2] == ["scp", "-o", "ConnectTimeout=10", str(tmp_path / "settings2.xml"), "root@10.0.0.11:" + data]
    assert first[3][-1] == "root@10.0.0.11:" + data and first[3][-2].endswith("excluded_recommendation_genres.json")
    assert first[4] == ["scp", "-r", "-o", "ConnectTimeout=10", str(tmp_path / "cache") + "/", "root@10.0.0.11:" + data]
    assert first[6] == ["scp", "-r", "-o", "ConnectTimeout=10", str(tmp_path / "logos") + "/",
                        "root@10.0.0.11:/storage/.kodi/addons/script.paragontv/resources/logos/"]
    # the library list, last, put in place in one step
    assert first[7] == ["scp", "-o", "ConnectTimeout=10", str(tmp_path / "library.json"),
                        "root@10.0.0.11:" + data + "library.json.new"]
    assert first[8] == ["ssh", "root@10.0.0.11", "mv -f %slibrary.json.new %slibrary.json" % (data, data)]
    # never rsync, even where this machine has it: Paragon TV's rsync line empties a satellite's data folder
    assert not any(c[0] in ("rsync", "which") for c in calls)


def test_a_satellite_that_doesnt_answer(tmp_path):
    ok, calls, said = _push(tmp_path, {"EnableMasterPush": "true", "SlaveIP1": "10.0.0.11", "SlaveIP2": "10.0.0.12"},
                            failing=("10.0.0.12 echo",), rsync=False)
    assert said[-1] == ("Push Complete", "Updated 1 satellite(s)")
    assert ["scp", "-r", "-o", "ConnectTimeout=10", str(tmp_path / "cache") + "/",
            "root@10.0.0.11:/storage/.kodi/userdata/addon_data/script.paragontv/"] in calls
    assert not any("10.0.0.12:" in " ".join(c) for c in calls)


def test_nothing_to_push(tmp_path):
    assert _push(tmp_path, {"EnableMasterPush": "false", "SlaveIP1": "x"})[2] == []
    assert _push(tmp_path, {"EnableMasterPush": "true"})[2] == [("PTV Push", "No satellites configured")]
    ok, calls, said = _push(tmp_path, {"EnableMasterPush": "true", "SlaveIP1": "x"}, failing=("-r",))
    assert not ok and said[-1] == ("Push Failed", "Failed to update satellites")


def test_the_masters_preset(tmp_path):
    config = PtvConfig({}, {"SatelliteMasterIP": "10.0.0.10"})
    asked = []

    def answer(output):
        def check_output(command, stderr=None):
            asked.append(command)
            if isinstance(output, Exception):
                raise output
            return output
        return check_output

    read = master_preset_reader(config, check_output=answer(b'<settings><setting id="MondayPreset">3</setting></settings>'))
    assert read("MondayPreset") == 3 and read("TuesdayPreset") is None
    assert asked[0][-2:] == ["root@10.0.0.10", "cat /storage/.kodi/userdata/addon_data/script.paragontv/settings.xml"]
    read = master_preset_reader(config, {"settings": "/home/pr7/data/settings.xml"},
                                check_output=answer(b'<setting id="FridayPreset" value="2" />'))
    assert read("FridayPreset") == 2 and asked[-1][-1] == "cat /home/pr7/data/settings.xml"
    read = master_preset_reader(config, check_output=answer(subprocess.CalledProcessError(255, "ssh")))
    with pytest.raises(OSError):
        read("MondayPreset")
    assert master_preset_reader(PtvConfig({}, {}), check_output=answer(b""))("MondayPreset") is None


# -- update all boxes now (PR7-TV's own, the owner 2026-12-09) ----------------------------------------------

def _boxes_config(**values):
    from pr7tv.engine.config import PtvConfig
    return PtvConfig({}, dict({"SlaveIP1": "10.0.0.35", "SlaveIP2": "10.0.0.97", "SlaveIP3": "10.0.0.95"}, **values))


def test_update_all_boxes_does_each_satellite_then_this_box():
    import subprocess as sp
    from pr7tv.engine import satellites
    answers = {"10.0.0.35": "UPDATING 0.0.61\n", "10.0.0.97": "NOTPR7\n", None: "UPDATING 0.0.61\n"}
    ran, notes, slept = [], [], []

    def run(command, **kw):
        ran.append(command)
        if command[0] == "systemctl":
            return sp.CompletedProcess(command, 0, "", "")
        host = command[-2][5:] if command[0] == "ssh" else None
        if host == "10.0.0.95":
            return sp.CompletedProcess(command, 255, "", "ssh: connect to host 10.0.0.95: No route to host")
        return sp.CompletedProcess(command, 0, answers[host], "")

    found = satellites.update_all(_boxes_config(), notify=notes.append, run=run, sleep=slept.append)
    assert found == [("10.0.0.35", "updating", "0.0.61"), ("10.0.0.97", "not PR7-TV", ""),
                     ("10.0.0.95", "no answer", ""), ("this box", "updating", "0.0.61")]
    assert notes == ["10.0.0.35: restarting into 0.0.61", "10.0.0.97: still LibreELEC, not updated",
                     "10.0.0.95: didn't answer", "This box: restarting into 0.0.61"]
    assert ran[0][:5] == ["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes"] and ran[0][5] == "root@10.0.0.35"
    assert "systemctl restart pr7tv" in ran[0][6]
    assert ran[3][:2] == ["sh", "-c"] and "systemctl restart pr7tv" not in ran[3][2]   # this box restarts last
    assert ran[4] == ["systemctl", "--no-block", "restart", "pr7tv"] and slept == [4]


def test_a_box_already_on_the_newest_isnt_restarted(tmp_path):
    """The script itself, on a stand-in /opt/pr7tv with a stand-in systemctl."""
    import subprocess as sp
    from pr7tv.engine import satellites
    root = tmp_path / "opt"
    (root / "releases" / "0.0.60").mkdir(parents=True)
    (root / "releases" / "0.0.61").mkdir()
    os.symlink("releases/0.0.60", str(root / "current"))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "systemctl.log"
    (bin_dir / "systemctl").write_text("#!/bin/sh\necho \"$@\" >> %s\n" % log)
    (bin_dir / "systemctl").chmod(0o755)
    env = dict(os.environ, PATH="%s:%s" % (bin_dir, os.environ["PATH"]))

    def run(command, **kw):
        script = command[2].replace("/opt/pr7tv", str(root))
        return sp.run(["sh", "-c", script], env=env, **kw)

    assert satellites.update_now(None, run=run) == ("current", "0.0.60")
    assert log.read_text().split("\n")[0] == "start pr7tv-update"
    os.symlink("releases/0.0.61", str(root / "next"))
    assert satellites.update_now(None, run=run) == ("updating", "0.0.61")
    assert log.read_text().strip().split("\n")[-1] == "restart pr7tv"
    assert satellites.update_now(None, restart=False, run=run) == ("updating", "0.0.61")
    assert log.read_text().strip().split("\n")[-1] == "start pr7tv-update"
    os.rename(str(root), str(tmp_path / "gone"))
    assert satellites.update_now(None, run=run) == ("not PR7-TV", "")


def test_the_push_sends_the_playlist_channels_files(tmp_path):
    """PR7-TV's addition: each type 0 channel's smart playlist goes to the satellite's userdata, where the channel looks
    for it (the owner's 46-48 were missing on the PR7-TV boxes, 2026-12-12)."""
    data = tmp_path / "userdata" / "addon_data" / "script.paragontv"
    data.mkdir(parents=True)
    playlists = tmp_path / "userdata" / "playlists" / "video"
    playlists.mkdir(parents=True)
    (playlists / "Christmas TV.xsp").write_text("<smartplaylist/>")
    settings2 = {"Channel_46_type": "0", "Channel_46_1": "special://profile/playlists/video/Christmas TV.xsp",
                 "Channel_47_type": "0", "Channel_47_1": "special://profile/playlists/video/Gone.xsp",
                 "Channel_1_type": "3", "Channel_1_1": "Comedy"}
    calls = []
    config = PtvConfig(settings2, {"EnableMasterPush": "true", "SlaveIP1": "10.0.0.35"})
    push(config, _data(data), call=lambda c: calls.append(c) or 0, quiet=lambda c: 0)
    assert ["ssh", "root@10.0.0.35", "mkdir -p '/storage/.kodi/userdata/playlists/video/'"] in calls
    assert ["scp", "-o", "ConnectTimeout=10", str(playlists / "Christmas TV.xsp"),
            "root@10.0.0.35:/storage/.kodi/userdata/playlists/video/"] in calls
    assert not any("Gone.xsp" in " ".join(c) for c in calls)      # not on the master: nothing to send


def test_satellite_alignment_brings_each_satellite_to_this_pr7tv():
    """Paragon TV's Satellite Alignment (its add-on and skin pushed to the satellites, which restart): on PR7-TV
    each satellite is brought to the newest PR7-TV and restarted; this box isn't."""
    import subprocess as sp
    from pr7tv.engine import satellites
    answers = {"10.0.0.35": "UPDATING 0.1.3\n", "10.0.0.97": "NOTPR7\n", "10.0.0.95": "CURRENT 0.1.3\n"}
    ran, notes = [], []

    def run(command, **kw):
        ran.append(command)
        return sp.CompletedProcess(command, 0, answers[command[-2][5:]], "")

    assert satellites.align(_boxes_config(), notify=notes.append, run=run) == 0          # off in its settings
    assert notes == ["Satellite alignment is off (Paragon TV's settings: Enable Satellite Alignment)"] and not ran
    notes.clear()
    assert satellites.align(_boxes_config(EnableSatelliteAlignment="true"), notify=notes.append, run=run) == 2
    assert notes == ["Aligning 3 satellite(s)", "10.0.0.97: still LibreELEC, not aligned",
                     "Alignment complete. Updated 2 satellite(s)"]
    assert all(command[0] == "ssh" for command in ran) and len(ran) == 3                # this box left alone
    notes.clear()
    from pr7tv.engine.config import PtvConfig
    assert satellites.align(PtvConfig({}, {"EnableSatelliteAlignment": "true"}), notify=notes.append, run=run) == 0
    assert notes == ["No satellites configured"]
