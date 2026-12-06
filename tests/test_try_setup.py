"""tools/try_setup.py: a box's copied data folder, ready to try PR7-TV with on a computer."""

import json
import os
import subprocess
import sys

import pytest

from pr7tv.engine.config import read_settings_file, write_settings_file

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "tools", "try_setup.py")

CHANNEL_5 = ("#EXTM3U\n"
             "#EXTINF:1309,American Dad!//5x01. 1600 Candles//The Smiths.\n"
             "nfs://10.0.0.39/mnt/user/TELEVISION/American Dad!/Season 5/a.mkv\n"
             "#EXTINF:30,Cartoon Conspiracy//Theory//\n"
             "nfs://10.0.0.39/mnt/user/BUMPERS/Cartoon Conspiracy/b.mkv\n")
CHANNEL_95 = ("#EXTM3U\n"
              "#EXTINF:218,This Calling////\n"
              "nfs://10.0.0.39/mnt/user/AUDIO/All That Remains/This Calling.mp3\n"
              "#EXTINF:249,Tourniquet////\n"
              "nfs://10.0.0.39/mnt/user/AUDIO/Breaking Benjamin/Tourniquet.flac\n"
              "#EXTINF:200,FALLEN////\n"
              "zip://nfs%3a%2f%2f10.0.0.39%2fmnt%2fuser%2fAUDIO%2fx.zip/x/FALLEN.mp3\n")


def data_folder(tmp_path):
    data = tmp_path / "data"
    (data / "cache").mkdir(parents=True)
    (data / "cache" / "channel_5.m3u").write_text(CHANNEL_5, encoding="utf-8")
    (data / "cache" / "channel_95.m3u").write_text(CHANNEL_95, encoding="utf-8")
    (data / "cache" / "notes.txt").write_text("nfs://10.0.0.39/mnt/user/PRIVATE/x.mkv\n", encoding="utf-8")
    write_settings_file(str(data / "settings2.xml"), {"Channel_5_type": "3", "Channel_5_changed": "True",
                                                      "Channel_95_changed": "false", "Channel_5_1": "Comedy"})
    write_settings_file(str(data / "settings.xml"), {"ForceChannelReset": "true", "MediaLimit": "3"}, sort=True)
    return data


def test_shares_mounts_and_no_rebuild(tmp_path):
    data = data_folder(tmp_path)
    run = subprocess.run([sys.executable, TOOL, str(data), "--mount-root", "/mnt/try"],
                         capture_output=True, text=True, check=True)
    assert run.stdout.splitlines() == [
        "10.0.0.39:/mnt/user/AUDIO /mnt/try/AUDIO",
        "10.0.0.39:/mnt/user/BUMPERS /mnt/try/BUMPERS",
        "10.0.0.39:/mnt/user/TELEVISION /mnt/try/TELEVISION",
    ]
    sources = json.loads((data / "pr7tv.json").read_text())
    assert sources == {
        "video": [{"local": "/mnt/try/BUMPERS", "recorded": "nfs://10.0.0.39/mnt/user/BUMPERS"},
                  {"local": "/mnt/try/TELEVISION", "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}],
        "music": [{"local": "/mnt/try/AUDIO", "recorded": "nfs://10.0.0.39/mnt/user/AUDIO"}],
    }
    settings2 = read_settings_file(str(data / "settings2.xml"))
    assert settings2 == {"Channel_5_type": "3", "Channel_5_changed": "false",
                         "Channel_95_changed": "false", "Channel_5_1": "Comedy"}
    settings = read_settings_file(str(data / "settings.xml"))
    assert settings == {"ForceChannelReset": "false", "MediaLimit": "3"}


def test_not_a_data_folder(tmp_path):
    run = subprocess.run([sys.executable, TOOL, str(tmp_path)], capture_output=True, text=True)
    assert run.returncode != 0 and "isn't a Paragon TV data folder" in run.stderr


def test_the_script_parses():
    if not os.path.exists("/bin/bash"):
        pytest.skip("no bash")
    script = os.path.join(os.path.dirname(HERE), "tools", "try_pr7tv.sh")
    assert subprocess.run(["bash", "-n", script]).returncode == 0
