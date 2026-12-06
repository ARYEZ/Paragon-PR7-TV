"""Video Info: Paragon TV's VideoInfoWindow and script.paragontv.VideoInfo.xml (no Qt).

Opened from the sidebar. Over VID INFO BG.png: what's playing's landscape picture (PTV.NowPlaying.Landscape:
the show folder's landscape / fanart / banner) and four badges from ptv_flags: the resolution (Kodi's
VideoPlayer.VideoResolution, read live: CStreamDetails::VideoDimsToResolutionDescription), the audio codec,
the audio channels and the video codec (read when the window opens, as VideoInfoWindow.populateVideoInfo
did, with its icon names and aliases). A badge with no icon draws nothing; the window has no text.
Any arrow, Select or Back closes it (its hidden button 999 and onAction); it fades in and out in 0.2 s.

The player's report (MpvPlayer.media_info): FFmpeg's codec names, as Kodi's are, but for DTS, which Kodi 17
named "dca" (or "dtshd_ma" / "dtshd_hra" by the stream's profile).
"""

import os

VIDEO_ALIASES = {
    "h264": ["avc1", "avc", "x264"],
    "hevc": ["h265", "x265", "hev1", "hvc1"],
    "mpeg2video": ["mpeg2"],
    "mpeg1video": ["mpeg1"],
    "vc1": ["vc-1", "wvc1"],
    "vp9": ["vp09"],
    "vp8": ["vp08"],
}
AUDIO_ALIASES = {
    "ac3": ["dolbydigital", "a52"],
    "eac3": ["dolbydigitalplus", "ec3"],
    "dts": ["dca"],
    "truehd": ["mlp"],
    "aac": ["aac_latm"],
    "flac": ["fla"],
    "vorbis": ["ogg"],
    "pcm": ["lpcm", "pcm_s16le", "pcm_s24le", "pcm_bluray"],
}


def resolution(width, height):
    """Kodi 17's CStreamDetails::VideoDimsToResolutionDescription."""
    if not width or not height:
        return ""
    if width <= 720 and height <= 480:
        return "480"
    if width <= 768 and height <= 576:
        return "576"
    if width <= 960 and height <= 544:
        return "540"
    if width <= 1280 and height <= 720:
        return "720"
    if width <= 1920 and height <= 1080:
        return "1080"
    if width * height >= 6000000:
        return "4K"
    return ""


def kodi_audio_codec(name, profile=""):
    """FFmpeg's audio codec name as Kodi 17 reported it (DTS by its profile)."""
    if name == "dts":
        profile = (profile or "").lower()
        if "ma" in profile.split() or profile.endswith("hd ma"):
            return "dtshd_ma"
        if "hra" in profile.split() or profile.endswith("hd hra"):
            return "dtshd_hra"
        return "dca"
    return name or ""


def _icon(flags, kind, name):
    path = os.path.join(flags, kind, name + ".png")
    return path if os.path.exists(path) else ""


def video_codec_icon(flags, codec):
    """getVideoCodecIcon: the name, an alias's canonical name, or a canonical name's aliases."""
    if not codec:
        return ""
    codec = codec.lower()
    found = _icon(flags, "videocodec", codec)
    if found:
        return found
    for canonical, names in VIDEO_ALIASES.items():
        if codec in names:
            found = _icon(flags, "videocodec", canonical)
            if found:
                return found
    for canonical, names in VIDEO_ALIASES.items():
        if codec == canonical:
            for name in names:
                found = _icon(flags, "videocodec", name)
                if found:
                    return found
    return ""


def audio_codec_icon(flags, codec):
    """getAudioCodecIcon: the name, else an alias's canonical name."""
    if not codec:
        return ""
    codec = codec.lower()
    found = _icon(flags, "audiocodec", codec)
    if found:
        return found
    for canonical, names in AUDIO_ALIASES.items():
        if codec in names:
            found = _icon(flags, "audiocodec", canonical)
            if found:
                return found
    return ""


def channels_icon(flags, channels):
    try:
        return _icon(flags, "audiochannel", "%d" % int(channels))
    except (TypeError, ValueError):
        return ""


class VideoInfo:
    def __init__(self, flags):
        """flags: the ptv_flags folder (ui/media/ptv_flags)."""
        self.flags = flags
        self.open = False
        self.icons = {}
        self.landscape = ""

    def show(self, info, landscape):
        """info: the player's media_info() (or {}); landscape: what's playing's picture, or ""."""
        self.icons = {"audio_codec": audio_codec_icon(self.flags, info.get("audio_codec")),
                      "channels": channels_icon(self.flags, info.get("audio_channels")),
                      "video_codec": video_codec_icon(self.flags, info.get("video_codec"))}
        self.landscape = landscape
        self.open = True

    def close(self):
        self.open = False

    def view(self, info):
        """info: the player's media_info() now (the resolution badge is live)."""
        name = resolution(info.get("width") or 0, info.get("height") or 0)
        view = {"open": self.open, "landscape": self.landscape,
                "resolution": _icon(self.flags, "videoresolution", name) if name else ""}
        view.update(self.icons)
        return view
