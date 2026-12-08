"""Master and satellites (engine/satellites.py) as Paragon TV's push script and satellite look-up."""

import subprocess

import pytest

from pr7tv.engine.config import PtvConfig
from pr7tv.engine.satellites import master_preset_reader, push


def _data(tmp_path, logos=True, genres=False):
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
