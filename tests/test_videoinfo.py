"""Video Info (ui/videoinfo.py) picks Paragon TV's badges as VideoInfoWindow did."""

import os

from pr7tv.ui.videoinfo import (VideoInfo, audio_codec_icon, channels_icon, kodi_audio_codec, resolution,
                                video_codec_icon)

FLAGS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pr7tv", "ui", "media", "ptv_flags")


def test_kodis_resolution_names():
    assert [resolution(w, h) for w, h in [(720, 480), (720, 576), (960, 540), (1280, 720), (1920, 1080),
                                          (1920, 800), (3840, 2160), (2560, 1440), (0, 0)]] == \
        ["480", "576", "540", "720", "1080", "1080", "4K", "", ""]


def test_codec_names_and_icons():
    assert kodi_audio_codec("dts") == "dca" and kodi_audio_codec("dts", "DTS-HD MA") == "dtshd_ma"
    assert kodi_audio_codec("eac3") == "eac3"
    assert audio_codec_icon(FLAGS, "eac3").endswith("audiocodec/eac3.png")
    assert audio_codec_icon(FLAGS, "a52").endswith("audiocodec/ac3.png")          # an alias
    assert video_codec_icon(FLAGS, "h264").endswith("videocodec/h264.png")
    assert video_codec_icon(FLAGS, "avc").endswith("videocodec/h264.png")
    assert video_codec_icon(FLAGS, "nonsense") == "" and audio_codec_icon(FLAGS, "") == ""
    assert channels_icon(FLAGS, 6).endswith("audiochannel/6.png") and channels_icon(FLAGS, None) == ""


def test_the_window():
    info = VideoInfo(FLAGS)
    info.show({"width": 1920, "height": 1080, "video_codec": "hevc", "audio_codec": "ac3", "audio_channels": 2}, "")
    view = info.view({"width": 1280, "height": 720})                 # the resolution is read live
    assert view["open"] and view["resolution"].endswith("videoresolution/720.png")
    assert view["video_codec"].endswith("hevc.png") and view["channels"].endswith("2.png")
    info.close()
    assert not info.view({})["open"]
