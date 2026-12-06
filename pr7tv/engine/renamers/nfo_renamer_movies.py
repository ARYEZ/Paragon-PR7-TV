#!/usr/bin/env python
# -*- coding: utf-8 -*-
from __future__ import print_function, unicode_literals

import sys

# Python 2/3 compatibility for Unicode handling
if sys.version_info[0] == 2:
    # Python 2: Set default encoding to UTF-8
    if sys.getdefaultencoding() != 'utf-8':
        reload(sys)
        sys.setdefaultencoding('utf-8')

# Try to import Kodi modules, but provide fallbacks for CLI usage
try:
    import xbmc
    import xbmcgui
    import xbmcaddon
    IN_KODI = True
except ImportError:
    IN_KODI = False

"""
NFO Renamer Movies

This script reads TV show and movie NFO files and renames associated video files to the extended format:

TV Show format:
SSxEE - Episode Title - Show Title - Genre - Resolution - Audio Channels - Audio Codec - Holiday.ext

Movie format:
Title - Mpaa Rating - Genre - Resolution - Audio Channels - Audio Codec - Holiday.ext

It preserves the original NFO file content but renames both the NFO and video files.
Genre, show title, and other information are obtained from parent folder NFO files if not available in episode NFO.
Holiday detection (Christmas/Thanksgiving/Halloween/None) is based on plot text analysis.

IMPROVED: 
- Now handles both TV shows and movies
- Auto-detects content type (movie or TV show)
- Skips files that are already in the correct format
- Sanitizes filenames to remove invalid Windows characters
- Handles colons and other special characters in filenames
"""

import argparse
import logging
import os
import re
import time
import shutil
import xml.etree.ElementTree as ET

import xbmcvfs
# Kodi 19 moved these three from xbmc to xbmcvfs. This add-on targets
# Krypton, where they are still on xbmc and xbmcvfs has no such names -- so
# call sites written the Kodi 19 way raise AttributeError there. Named once
# here, they work on both, and the whole set is done at once rather than
# waiting for each to surface on the television in turn.
for _moved in ("translatePath", "makeLegalFilename", "validatePath"):
    if not hasattr(xbmcvfs, _moved) and hasattr(xbmc, _moved):
        setattr(xbmcvfs, _moved, getattr(xbmc, _moved))
del _moved

# Configure logging - console only
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

# Video file extensions to process
VIDEO_EXTENSIONS = [".mkv", ".mp4", ".avi", ".m4v", ".ts", ".mov"]
# Resolution mapping
RESOLUTION_MAP = {
    "2160p": "2160",
    "4k": "2160",
    "4K": "2160",
    "1080p": "1080",
    "1080P": "1080",
    "720p": "720",
    "720P": "720",
    "480p": "480",
    "480P": "480",
    "SD": "480",
}

# Common audio codec mappings (abbreviations to standardized forms)
AUDIO_CODEC_MAP = {
    "ac3": "AC3",
    "eac3": "EAC3",
    "dts": "DTS",
    "dtshd": "DTS-HD",
    "dtshd_ma": "DTS-HD",  # Added for DTS-HD Master Audio
    "truehd": "TrueHD",
    "aac": "AAC",
    "mp3": "MP3",
    "flac": "FLAC",
    "pcm": "PCM",
    "dca": "DTS",  # DCA is often used for DTS
    "opus": "OPUS",
}

# Holiday keywords to search for in plot text
HOLIDAY_KEYWORDS = {
    "Christmas": ["christmas", "xmas", "santa", "december 25", "noel", "yule"],
    "Thanksgiving": ["thanksgiving", "turkey day", "pilgrim"],
    "Halloween": [
        "halloween",
        "trick or treat",
        "trick-or-treat",
        "spooky",
        "october 31",
        "all hallows",
    ],
}

# Invalid characters for Windows filenames
INVALID_FILENAME_CHARS = ["<", ">", ":", '"', "/", "\\", "|", "?", "*"]

# Cache for tvshow.nfo metadata to avoid re-parsing the same file multiple times
tvshow_metadata_cache = {}

# Parsed XML root of the NFO that detect_content_type() just read, keyed by
# path, so the parse_*_nfo_file() call that follows for the same NFO does not
# open and read it again over the network. One entry at most: detect resets it
# and the parse step consumes it. Only a successful parse is stored; on any
# failure the parse step reads the file itself, exactly as before.
_nfo_root_cache = {}

# xbmcvfs.exists() results for tvshow.nfo paths. The renamer never creates,
# renames or deletes a tvshow.nfo, so within a run the answer cannot change;
# remembering it saves a network stat per lookup.
_tvshow_nfo_exists_cache = {}


def _read_nfo_root(nfo_path):
    """Read an NFO via xbmcvfs and return its parsed XML root (raises on error)"""
    # Read the file content using xbmcvfs
    f = xbmcvfs.File(nfo_path, "r")
    content = f.read()
    f.close()

    # Decode content if it's bytes (Python 2/3 compatible)
    if isinstance(content, bytes):
        content = content.decode("utf-8")

    # Parse XML from string content
    return ET.fromstring(content.encode("utf-8") if isinstance(content, str) else content)


def _take_nfo_root(nfo_path):
    """Parsed root for nfo_path: the one detect_content_type() kept, or a fresh read"""
    root = _nfo_root_cache.pop(nfo_path, None)
    if root is None:
        root = _read_nfo_root(nfo_path)
    return root


def _tvshow_nfo_exists(path):
    """file_exists() for a tvshow.nfo path, remembered for the run"""
    try:
        return _tvshow_nfo_exists_cache[path]
    except KeyError:
        result = file_exists(path)
        _tvshow_nfo_exists_cache[path] = result
        return result


def _first_found(root, *paths):
    """The first element any of paths finds, tried in order.

    Not `root.find(a) or root.find(b)`: an element with no children is
    falsy, so a found leaf like <audiocodec>dts</audiocodec> was passed over
    for the next path -- and the audio codec came from the video's <codec>.
    """
    for path in paths:
        elem = root.find(path)
        if elem is not None:
            return elem
    return None


def _listed_names(directory, files):
    """Names from this directory's listing that may stand in for an exists()
    probe on nfs:// paths (positive answers only; a name not listed is still
    probed). None where the shortcut is not used."""
    try:
        if IN_KODI and directory.startswith("nfs://"):
            return set(files)
    except Exception:
        pass
    return None


def _is_kodi_nfs(path):
    """True for an nfs:// path under Kodi, where each stat is a round trip"""
    try:
        return IN_KODI and path.startswith("nfs://")
    except Exception:
        return False

# Pattern to detect if a file is already in the extended TV format
# Format: SSxEE - Episode Title - Show Title - Genre - Resolution - Audio Channels - Audio Codec - Holiday.ext
EXTENDED_TV_FORMAT_PATTERN = re.compile(
    r"^\d+x\d+ - .+ - .+ - .+ - \d+ - \d+ - [A-Za-z0-9-]+ - [A-Za-z]+"
)

# Pattern to detect if a file is already in the extended movie format
# Format: Title - Mpaa Rating - Genre - Resolution - Audio Channels - Audio Codec - Holiday.ext
EXTENDED_MOVIE_FORMAT_PATTERN = re.compile(
    r"^.+ - [A-Za-z0-9-]+ - .+ - \d+ - \d+ - [A-Za-z0-9-]+ - [A-Za-z]+"
)


def ensure_unicode(text):
    """Ensure text is a Unicode string (Python 2/3 compatible)"""
    if text is None:
        return u""
    if sys.version_info[0] == 2:
        if isinstance(text, unicode):
            return text
        try:
            return text.decode("utf-8")
        except (UnicodeDecodeError, AttributeError):
            try:
                return text.decode("utf-8", "replace")
            except AttributeError:
                return unicode(text)
    else:
        if isinstance(text, str):
            return text
        if isinstance(text, bytes):
            return text.decode("utf-8", "replace")
        return str(text)


def listdir(directory):
    """List directory contents - uses xbmcvfs when in Kodi for NFS support"""
    if IN_KODI:
        dirs, files = xbmcvfs.listdir(directory)
        dirs = [ensure_unicode(d) for d in dirs]
        files = [ensure_unicode(f) for f in files]
        return dirs, files
    else:
        dirs = []
        files = []
        try:
            for item in os.listdir(directory):
                item = ensure_unicode(item)
                item_path = os.path.join(directory, item)
                if os.path.isdir(item_path):
                    dirs.append(item)
                else:
                    files.append(item)
        except OSError as e:
            logger.error("Error listing directory {}: {}".format(directory, e))
        return dirs, files


def file_exists(path):
    """Check if file exists - uses xbmcvfs when in Kodi for NFS support"""
    if IN_KODI:
        return xbmcvfs.exists(path)
    else:
        return os.path.exists(path)


def rename_file(src, dst):
    """Rename a file - uses xbmcvfs when in Kodi for NFS support"""
    if IN_KODI:
        return xbmcvfs.rename(src, dst)
    else:
        try:
            shutil.move(src, dst)
            return True
        except Exception as e:
            logger.error("Error renaming {} to {}: {}".format(src, dst, e))
            return False


# Function to sanitize filenames for Windows compatibility
def sanitize_filename(filename):
    """
    Remove or replace characters that are invalid in Windows filenames
    """
    # Ensure filename is unicode (Python 2/3 compatible)
    if isinstance(filename, bytes):
        filename = filename.decode("utf-8")

    # Replace colons with a safe alternative
    sanitized = filename.replace(":", ".")

    # Replace other invalid characters
    for char in INVALID_FILENAME_CHARS:
        if char in sanitized:
            sanitized = sanitized.replace(char, "_")

    # Replace multiple periods with a single period
    sanitized = re.sub(r"\.+", ".", sanitized)

    # Check if the filename is valid after sanitization
    if sanitized != filename:
        logger.info("Sanitized filename: '{}' -> '{}'".format(filename, sanitized))

    return sanitized


# Function to check if a file is already in the extended format
def is_already_extended_format(filename, content_type="tvshow"):
    """
    Check if the filename is already in the extended format
    Returns True if it matches the pattern, False otherwise

    Args:
        filename: The filename to check
        content_type: Either 'tvshow' or 'movie'
    """
    # Strip extension
    base_name = os.path.splitext(filename)[0]

    if content_type == "tvshow":
        # Check if it matches the TV show pattern
        if EXTENDED_TV_FORMAT_PATTERN.match(base_name):
            return True

        # More detailed analysis: check format parts
        parts = base_name.split(" - ")

        # Check if we have at least 7 hyphens (for 8 parts)
        if len(parts) < 8:
            return False

        # Check if first part matches SSxEE format
        if not re.match(r"^\d+x\d+$", parts[0]):
            return False

        # If resolution part exists and is numeric
        if not parts[4].isdigit():
            return False

        # If audio channels part exists and is numeric
        if not parts[5].isdigit():
            return False

        # If holiday part exists and is valid
        if parts[7] not in ["Christmas", "Thanksgiving", "Halloween", "None"]:
            return False

        # If we got here, it's likely already in the extended format
        return True

    elif content_type == "movie":
        # Check if it matches the movie pattern
        if EXTENDED_MOVIE_FORMAT_PATTERN.match(base_name):
            return True

        # More detailed analysis: check format parts
        parts = base_name.split(" - ")

        # Check if we have at least 6 hyphens (for 7 parts)
        if len(parts) < 7:
            return False

        # Check if MPAA rating looks valid (second part)
        valid_ratings = [
            "G",
            "PG",
            "PG-13",
            "R",
            "NC-17",
            "NR",
            "TV-Y",
            "TV-Y7",
            "TV-G",
            "TV-PG",
            "TV-14",
            "TV-MA",
        ]
        if parts[1] not in valid_ratings:
            return False

        # If resolution part exists and is numeric
        if not parts[3].isdigit():
            return False

        # If audio channels part exists and is numeric
        if not parts[4].isdigit():
            return False

        # If holiday part exists and is valid
        if parts[6] not in ["Christmas", "Thanksgiving", "Halloween", "None"]:
            return False

        # If we got here, it's likely already in the extended format
        return True

    # Unrecognized content type
    return False


def detect_holiday(plot_text):
    """
    Detect holiday references in the plot text
    Returns 'Christmas', 'Thanksgiving', 'Halloween', or 'None' based on keywords found
    """
    if not plot_text:
        return "None"

    # Convert to lowercase for case-insensitive matching
    plot_lower = plot_text.lower()

    # Check for each holiday's keywords
    for holiday, keywords in HOLIDAY_KEYWORDS.items():
        for keyword in keywords:
            if keyword in plot_lower:
                logger.info(
                    "Detected {} episode/movie based on keyword '{}'".format(
                        holiday, keyword
                    )
                )
                return holiday

    # No holiday keywords found
    return "None"


def detect_content_type(nfo_path):
    """
    Detect if the NFO file is for a TV show or movie
    Returns 'tvshow', 'movie', or None if unable to determine
    """
    _nfo_root_cache.clear()
    try:
        root = _read_nfo_root(nfo_path)
        _nfo_root_cache[nfo_path] = root

        # Check for TV show specific elements
        season_elem = root.find(".//season")
        episode_elem = root.find(".//episode")
        showtitle_elem = root.find(".//showtitle")

        # Check for movie specific elements
        mpaa_elem = root.find(".//mpaa")
        movie_set_elem = root.find(".//set")

        # Logic to determine content type
        if (
            season_elem is not None
            or episode_elem is not None
            or showtitle_elem is not None
        ):
            return "tvshow"
        elif mpaa_elem is not None or movie_set_elem is not None:
            return "movie"

        # Check file and directory name patterns
        filename = os.path.basename(nfo_path)
        if "movie" in filename.lower():
            return "movie"

        # Check if in a season folder
        parent_dir = os.path.basename(os.path.dirname(nfo_path))
        if re.match(r"[Ss]eason\s*\d+", parent_dir, re.IGNORECASE):
            return "tvshow"

        # Check if there's a tvshow.nfo in the parent directory
        parent_dir_path = os.path.dirname(nfo_path)
        tvshow_nfo_path = os.path.join(parent_dir_path, "tvshow.nfo")
        if _tvshow_nfo_exists(tvshow_nfo_path):
            return "tvshow"

        # If no clear indicators, check for season/episode in filename
        base_name = os.path.splitext(filename)[0]
        if re.search(
            r"[sS]\d+[eE]\d+|[sS]eason\s*\d+|[eE]pisode\s*\d+|\d+x\d+", base_name
        ):
            return "tvshow"

        # If all else fails, assume it's a movie
        return "movie"

    except Exception as e:
        logger.error("Error detecting content type for {}: {}".format(nfo_path, e))
        return "movie"


def parse_tv_nfo_file(nfo_path):
    """
    Parse TV show NFO file to extract metadata
    Returns a dictionary with season, episode, title, show name, genre, etc.
    """
    try:
        root = _take_nfo_root(nfo_path)

        # Initialize metadata with defaults
        metadata = {
            "content_type": "tvshow",
            "season": None,
            "episode": None,
            "title": None,
            "showtitle": None,
            "genre": None,
            "resolution": None,
            "audio_channels": None,
            "audio_codec": None,
            "holiday": "None",  # Default to 'None' for holiday
        }

        # Extract season and episode
        season_elem = root.find(".//season")
        episode_elem = root.find(".//episode")

        if season_elem is not None and season_elem.text:
            metadata["season"] = int(season_elem.text)
        if episode_elem is not None and episode_elem.text:
            metadata["episode"] = int(episode_elem.text)

        # Extract title
        title_elem = root.find(".//title")
        if title_elem is not None and title_elem.text:
            metadata["title"] = title_elem.text.strip()

        # Extract show title
        showtitle_elem = root.find(".//showtitle")
        if showtitle_elem is not None and showtitle_elem.text:
            metadata["showtitle"] = showtitle_elem.text.strip()

        # Extract genre - take the first one if multiple are present
        genre_elem = root.find(".//genre")
        if genre_elem is not None and genre_elem.text:
            metadata["genre"] = genre_elem.text.strip()

        # Extract plot for holiday detection
        plot_elem = root.find(".//plot")
        if plot_elem is not None and plot_elem.text:
            plot_text = plot_elem.text.strip()
            # Detect holiday based on plot text
            metadata["holiday"] = detect_holiday(plot_text)

        # Try to determine resolution from various sources
        # First check if there's a videoinfo/resolution element
        resolution_elem = _first_found(root, ".//videoinfo/resolution", ".//resolution")
        if resolution_elem is not None and resolution_elem.text:
            res_text = resolution_elem.text.strip()
            # Map resolution text to our format
            for key, value in RESOLUTION_MAP.items():
                if key in res_text:
                    metadata["resolution"] = value
                    break

        # Extract audio information
        # First try the standard location
        audio_elem = root.findall(".//streamdetails/audio")
        if audio_elem:
            # Use the first audio stream for channels and codec
            channels_elem = audio_elem[0].find("./channels")
            if channels_elem is not None and channels_elem.text:
                metadata["audio_channels"] = channels_elem.text.strip()

            codec_elem = audio_elem[0].find("./codec")
            if codec_elem is not None and codec_elem.text:
                codec = codec_elem.text.strip().lower()
                # Map to standardized codec name if possible
                metadata["audio_codec"] = AUDIO_CODEC_MAP.get(codec, codec.upper())

        # Alternative locations for older NFO formats
        if metadata["audio_channels"] is None:
            channels_elem = _first_found(root, ".//channels", ".//audiochannels")
            if channels_elem is not None and channels_elem.text:
                metadata["audio_channels"] = channels_elem.text.strip()

        if metadata["audio_codec"] is None:
            codec_elem = _first_found(root, ".//audiocodec", ".//codec")
            if codec_elem is not None and codec_elem.text:
                codec = codec_elem.text.strip().lower()
                metadata["audio_codec"] = AUDIO_CODEC_MAP.get(codec, codec.upper())

        return metadata

    except ET.ParseError as e:
        logger.error("Error parsing XML in {}: {}".format(nfo_path, e))
        return None
    except Exception as e:
        logger.error("Error processing {}: {}".format(nfo_path, e))
        return None


def parse_movie_nfo_file(nfo_path):
    """
    Parse movie NFO file to extract metadata
    Returns a dictionary with title, mpaa rating, genre, etc.
    """
    try:
        root = _take_nfo_root(nfo_path)

        # Initialize metadata with defaults
        metadata = {
            "content_type": "movie",
            "title": None,
            "mpaa": "NR",  # Default to Not Rated
            "genre": None,
            "resolution": None,
            "audio_channels": None,
            "audio_codec": None,
            "holiday": "None",  # Default to 'None' for holiday
        }

        # Extract title
        title_elem = root.find(".//title")
        if title_elem is not None and title_elem.text:
            metadata["title"] = title_elem.text.strip()

        # Extract MPAA rating
        mpaa_elem = root.find(".//mpaa")
        if mpaa_elem is not None and mpaa_elem.text:
            mpaa_text = mpaa_elem.text.strip()
            # Extract just the rating part (e.g. "Rated R" -> "R")
            rating_match = re.search(r"(?:Rated\s+)?([A-Za-z0-9-]+)", mpaa_text)
            if rating_match:
                metadata["mpaa"] = rating_match.group(1)
            else:
                metadata["mpaa"] = mpaa_text

        # Extract genre - take the first one if multiple are present
        genre_elem = root.find(".//genre")
        if genre_elem is not None and genre_elem.text:
            metadata["genre"] = genre_elem.text.strip()

        # Extract plot for holiday detection
        plot_elem = root.find(".//plot")
        if plot_elem is not None and plot_elem.text:
            plot_text = plot_elem.text.strip()
            # Detect holiday based on plot text
            metadata["holiday"] = detect_holiday(plot_text)

        # Try to determine resolution from various sources
        # First check if there's a videoinfo/resolution element
        resolution_elem = _first_found(root, ".//videoinfo/resolution", ".//resolution")
        if resolution_elem is not None and resolution_elem.text:
            res_text = resolution_elem.text.strip()
            # Map resolution text to our format
            for key, value in RESOLUTION_MAP.items():
                if key in res_text:
                    metadata["resolution"] = value
                    break

        # Extract audio information
        # First try the standard location
        audio_elem = root.findall(".//streamdetails/audio")
        if audio_elem:
            # Use the first audio stream for channels and codec
            channels_elem = audio_elem[0].find("./channels")
            if channels_elem is not None and channels_elem.text:
                metadata["audio_channels"] = channels_elem.text.strip()

            codec_elem = audio_elem[0].find("./codec")
            if codec_elem is not None and codec_elem.text:
                codec = codec_elem.text.strip().lower()
                # Map to standardized codec name if possible
                metadata["audio_codec"] = AUDIO_CODEC_MAP.get(codec, codec.upper())

        # Alternative locations for older NFO formats
        if metadata["audio_channels"] is None:
            channels_elem = _first_found(root, ".//channels", ".//audiochannels")
            if channels_elem is not None and channels_elem.text:
                metadata["audio_channels"] = channels_elem.text.strip()

        if metadata["audio_codec"] is None:
            codec_elem = _first_found(root, ".//audiocodec", ".//codec")
            if codec_elem is not None and codec_elem.text:
                codec = codec_elem.text.strip().lower()
                metadata["audio_codec"] = AUDIO_CODEC_MAP.get(codec, codec.upper())

        return metadata

    except ET.ParseError as e:
        logger.error("Error parsing XML in {}: {}".format(nfo_path, e))
        return None
    except Exception as e:
        logger.error("Error processing {}: {}".format(nfo_path, e))
        return None


def get_tvshow_metadata(episode_nfo_path):
    """
    Get show metadata from tvshow.nfo in the parent directory
    Returns dictionary with genre and show title information
    """
    # Get parent directory
    parent_dir = os.path.dirname(episode_nfo_path)

    # Check cache first
    if parent_dir in tvshow_metadata_cache:
        logger.debug("Using cached tvshow metadata for {}".format(parent_dir))
        return tvshow_metadata_cache[parent_dir]

    # Path to tvshow.nfo
    tvshow_nfo_path = os.path.join(parent_dir, "tvshow.nfo")

    # If we're already in a season subfolder, go up one level
    if not _tvshow_nfo_exists(tvshow_nfo_path):
        # Check if current folder name matches season pattern (Season X, season X, etc.)
        current_folder = os.path.basename(parent_dir)
        if re.match(r"[Ss]eason\s*\d+", current_folder, re.IGNORECASE):
            # Go up one level
            show_dir = os.path.dirname(parent_dir)
            tvshow_nfo_path = os.path.join(show_dir, "tvshow.nfo")

    # Check if tvshow.nfo exists
    if not _tvshow_nfo_exists(tvshow_nfo_path):
        logger.warning("tvshow.nfo not found for {}".format(episode_nfo_path))
        return {"genre": None, "showtitle": None}

    # Initialize metadata with defaults
    tvshow_metadata = {"genre": None, "showtitle": None}

    # Parse tvshow.nfo
    try:
        # Read the file content using xbmcvfs
        f = xbmcvfs.File(tvshow_nfo_path, "r")
        content = f.read()
        f.close()

        # Decode content if it's bytes (Python 2/3 compatible)
        if isinstance(content, bytes):
            content = content.decode("utf-8")

        # Parse XML from string content
        root = ET.fromstring(content.encode("utf-8") if isinstance(content, str) else content)

        # Extract genre
        genre_elem = root.find(".//genre")
        if genre_elem is not None and genre_elem.text:
            tvshow_metadata["genre"] = genre_elem.text.strip()
            logger.info(
                "Found genre '{}' in tvshow.nfo for {}".format(
                    tvshow_metadata["genre"], parent_dir
                )
            )

        # Extract show title - check multiple possible tags
        # First check originaltitle (as in the American Dad! example)
        originaltitle_elem = root.find(".//originaltitle")
        if originaltitle_elem is not None and originaltitle_elem.text:
            tvshow_metadata["showtitle"] = originaltitle_elem.text.strip()
            logger.info(
                "Found show title '{}' from originaltitle tag in tvshow.nfo".format(
                    tvshow_metadata["showtitle"]
                )
            )
        else:
            # If not found, try title tag
            title_elem = root.find(".//title")
            if title_elem is not None and title_elem.text:
                tvshow_metadata["showtitle"] = title_elem.text.strip()
                logger.info(
                    "Found show title '{}' from title tag in tvshow.nfo".format(
                        tvshow_metadata["showtitle"]
                    )
                )

        # Cache the result
        tvshow_metadata_cache[parent_dir] = tvshow_metadata

        return tvshow_metadata

    except ET.ParseError as e:
        logger.error("Error parsing XML in tvshow.nfo: {}".format(e))
        return {"genre": None, "showtitle": None}
    except Exception as e:
        logger.error("Error processing tvshow.nfo: {}".format(e))
        return {"genre": None, "showtitle": None}


def get_resolution_from_filename(filename):
    """Extract resolution from filename if present"""
    for key in RESOLUTION_MAP:
        if key in filename:
            return RESOLUTION_MAP[key]
    return "1080"  # Default to 1080p if not found


def create_extended_tv_filename(metadata, original_ext):
    """
    Create new TV show filename based on metadata and original extension
    Sanitizes the filename to ensure Windows compatibility
    """
    # Use detected metadata, setting defaults if items are missing
    season = metadata.get("season", 1)
    episode = metadata.get("episode", 1)
    title = metadata.get("title", "Unknown Title")
    showtitle = metadata.get("showtitle", "Unknown Show")
    genre = metadata.get("genre", "Unknown")
    resolution = metadata.get("resolution", "1080")
    audio_channels = metadata.get("audio_channels", "2")  # Default to stereo
    audio_codec = metadata.get("audio_codec", "AAC")  # Default to AAC
    holiday = metadata.get("holiday", "None")  # Default to 'None'

    # Format the new filename
    filename = "{:02d}x{:02d} - {} - {} - {} - {} - {} - {} - {}{}".format(
        season,
        episode,
        title,
        showtitle,
        genre,
        resolution,
        audio_channels,
        audio_codec,
        holiday,
        original_ext,
    )

    # Sanitize the filename for Windows compatibility
    return sanitize_filename(filename)


def create_extended_movie_filename(metadata, original_ext):
    """
    Create new movie filename based on metadata and original extension
    Sanitizes the filename to ensure Windows compatibility
    """
    # Use detected metadata, setting defaults if items are missing
    title = metadata.get("title", "Unknown Title")
    mpaa = metadata.get("mpaa", "NR")  # Default to Not Rated
    genre = metadata.get("genre", "Unknown")
    resolution = metadata.get("resolution", "1080")
    audio_channels = metadata.get("audio_channels", "2")  # Default to stereo
    audio_codec = metadata.get("audio_codec", "AAC")  # Default to AAC
    holiday = metadata.get("holiday", "None")  # Default to 'None'

    # Format the new filename
    filename = "{} - {} - {} - {} - {} - {} - {}{}".format(
        title,
        mpaa,
        genre,
        resolution,
        audio_channels,
        audio_codec,
        holiday,
        original_ext,
    )

    # Sanitize the filename for Windows compatibility
    return sanitize_filename(filename)


# The preset timer waits on this script's lock and gives up on a run whose
# lock has gone 10 minutes untouched; touching it as work goes on (at most
# every 30 s) is what tells a long run over NFS from a stalled one. A no-op
# when there is no lock (run by hand, or from the settings menu).
_HEARTBEAT_LOCK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nfo_renamer_movies.lock")
_heartbeat_last = [0.0]


def _heartbeat():
    now = time.time()
    if now - _heartbeat_last[0] < 30:
        return
    _heartbeat_last[0] = now
    try:
        if os.path.exists(_HEARTBEAT_LOCK):
            os.utime(_HEARTBEAT_LOCK, None)
    except Exception:
        pass


def rename_files(directory, dry_run=False, recursive=False, progress_callback=None, depth=0, progress_state=None):
    """
    Process directory and rename files according to extended format for both TV shows and movies

    Args:
        directory: The directory to process
        dry_run: If True, don't actually rename files, just show what would happen
        recursive: If True, process subdirectories recursively
        progress_callback: Optional callback function(current, total, message) for progress updates
        depth: Current recursion depth (for tracking subdirectories)
        progress_state: Shared dict for tracking progress across recursive calls
    """
    print("Starting rename_files with directory: {}".format(directory))
    logger.info("Starting rename_files with directory: {}".format(directory))

    if depth > 0 and _is_kodi_nfs(directory):
        # A subdirectory, named moments ago by its parent's listing. List it
        # first: entries coming back prove it exists (the renamer never
        # deletes a directory), so the exists() stat could only say True and
        # is skipped. With nothing listed, or a listing error, exists() is
        # asked exactly as below, and the outcome is the same as there. (A
        # directory deleted after its parent was listed costs one listdir
        # that the old order did not make; the result is unchanged.)
        try:
            dirs, files = listdir(directory)
            list_error = None
        except Exception as e:
            list_error = e
        if list_error is not None or not (dirs or files):
            if not file_exists(directory):
                logger.error("Directory not found: {}".format(directory))
                return None
        if list_error is not None:
            logger.error("Failed to list directory contents: {}".format(list_error))
            return None
    else:
        # Check if directory exists
        if not file_exists(directory):
            logger.error("Directory not found: {}".format(directory))
            return None

        # List directory contents
        try:
            dirs, files = listdir(directory)
        except Exception as e:
            logger.error("Failed to list directory contents: {}".format(e))
            return None

    if IN_KODI:
        xbmc.log("[NFO Renamer Movies] [depth={}] {} - {} dirs, {} files".format(
            depth, directory, len(dirs), len(files)), xbmc.LOGERROR)

    # A video named in the listing exists, so no network stat is needed to
    # find it; anything not listed is still checked with file_exists().
    listed = _listed_names(directory, files)

    # Track statistics
    stats = {
        "processed": 0,
        "renamed": 0,
        "errors": 0,
        "skipped": 0,
        "already_extended": 0,
        "genre_from_tvshow": 0,
        "showtitle_from_tvshow": 0,
        "christmas_episodes": 0,
        "thanksgiving_episodes": 0,
        "halloween_episodes": 0,
        "tv_shows": 0,
        "movies": 0,
    }

    # Initialize progress state at root level (depth 0)
    if depth == 0 and progress_callback and progress_state is None:
        progress_state = {"current_nfo": 0}

    # Process directories first if recursive
    if recursive:
        for dirname in dirs:
            dir_path = os.path.join(directory, dirname)
            sub_stats = rename_files(dir_path, dry_run, recursive, progress_callback, depth + 1, progress_state)
            if sub_stats:
                for key in stats:
                    if key in sub_stats:
                        stats[key] += sub_stats[key]

    # Process files in the current directory
    nfo_count = 0
    for filename in files:
        if filename.lower().endswith(".nfo") and filename.lower() != "tvshow.nfo":
            nfo_count += 1
    if IN_KODI and nfo_count > 0:
        xbmc.log("[NFO Renamer Movies] Found {} NFO files in {}".format(nfo_count, directory), xbmc.LOGERROR)

    for filename in files:
        _heartbeat()
        file_path = os.path.join(directory, filename)

        # Check if this is an NFO file (not tvshow.nfo)
        if filename.lower().endswith(".nfo") and filename.lower() != "tvshow.nfo":
            stats["processed"] += 1

            if IN_KODI:
                xbmc.log("[NFO Renamer Movies] Processing NFO: {}".format(filename), xbmc.LOGERROR)

            # Update progress if callback provided
            if progress_callback and progress_state:
                progress_state["current_nfo"] += 1
                display_name = filename if len(filename) <= 40 else filename[:37] + "..."
                progress_callback(0, "Processing #{}: {}".format(
                    progress_state["current_nfo"], display_name
                ))

            # Get base name without extension
            base_name = os.path.splitext(filename)[0]

            # Look for associated video file
            video_file = None
            video_ext = None

            if base_name.lower() == "movie":
                # movie.nfo convention — find any video file in the directory
                for f in files:
                    f_lower = f.lower()
                    for ext in VIDEO_EXTENSIONS:
                        if f_lower.endswith(ext):
                            video_file = f
                            video_ext = ext
                            break
                    if video_file:
                        base_name = os.path.splitext(video_file)[0]
                        break
            else:
                # Standard matching — NFO and video share the same base name
                for ext in VIDEO_EXTENSIONS:
                    potential_video = base_name + ext
                    if listed is not None and potential_video in listed:
                        found = True
                    else:
                        potential_path = os.path.join(directory, potential_video)
                        found = file_exists(potential_path)
                    if found:
                        video_file = potential_video
                        video_ext = ext
                        break

            if not video_file:
                if IN_KODI:
                    xbmc.log("[NFO Renamer Movies] NO VIDEO found for: {} (checked: {})".format(filename, base_name), xbmc.LOGERROR)
                stats["skipped"] += 1
                continue

            if IN_KODI:
                xbmc.log("[NFO Renamer Movies] Found video: {} for NFO: {}".format(video_file, filename), xbmc.LOGERROR)

            # Detect content type (tv show or movie)
            full_nfo_path = os.path.join(directory, filename)
            content_type = detect_content_type(full_nfo_path)

            if content_type is None:
                if IN_KODI:
                    xbmc.log("[NFO Renamer Movies] UNKNOWN content type: {}".format(filename), xbmc.LOGERROR)
                stats["errors"] += 1
                continue

            # Check if video file is already in extended format
            if is_already_extended_format(video_file, content_type):
                if IN_KODI:
                    xbmc.log("[NFO Renamer Movies] ALREADY EXTENDED: {}".format(video_file), xbmc.LOGERROR)
                stats["already_extended"] += 1
                stats["skipped"] += 1
                continue

            # Parse NFO file based on content type
            if content_type == "tvshow":
                metadata = parse_tv_nfo_file(full_nfo_path)
                stats["tv_shows"] += 1
            else:  # movie
                metadata = parse_movie_nfo_file(full_nfo_path)
                stats["movies"] += 1

            if not metadata:
                logger.error("Failed to parse NFO: {}".format(filename))
                stats["errors"] += 1
                continue

            # TV Show specific processing
            if content_type == "tvshow":
                # If we're missing critical metadata, try to extract from filename
                if metadata["season"] is None or metadata["episode"] is None:
                    # Try to extract season and episode from filename
                    season_ep_match = re.search(r"[sS](\d+)[eE](\d+)", base_name)
                    if season_ep_match:
                        metadata["season"] = int(season_ep_match.group(1))
                        metadata["episode"] = int(season_ep_match.group(2))
                    else:
                        # Try NxNN format
                        season_ep_match = re.search(r"(\d+)x(\d+)", base_name)
                        if season_ep_match:
                            metadata["season"] = int(season_ep_match.group(1))
                            metadata["episode"] = int(season_ep_match.group(2))

                # Get missing TV show metadata from tvshow.nfo
                need_tvshow_metadata = False
                if not metadata["genre"] or not metadata["showtitle"]:
                    need_tvshow_metadata = True

                if need_tvshow_metadata:
                    tvshow_metadata = get_tvshow_metadata(full_nfo_path)

                    # If genre is missing, get it from tvshow.nfo
                    if not metadata["genre"] and tvshow_metadata["genre"]:
                        metadata["genre"] = tvshow_metadata["genre"]
                        stats["genre_from_tvshow"] += 1
                        logger.info(
                            "Using genre from tvshow.nfo: {}".format(
                                tvshow_metadata["genre"]
                            )
                        )

                    # If show title is missing, get it from tvshow.nfo
                    if not metadata["showtitle"] and tvshow_metadata["showtitle"]:
                        metadata["showtitle"] = tvshow_metadata["showtitle"]
                        stats["showtitle_from_tvshow"] += 1
                        logger.info(
                            "Using show title from tvshow.nfo: {}".format(
                                tvshow_metadata["showtitle"]
                            )
                        )

            # Common processing for both TV shows and movies

            # Update holiday statistics
            if metadata["holiday"] == "Christmas":
                stats["christmas_episodes"] += 1
            elif metadata["holiday"] == "Thanksgiving":
                stats["thanksgiving_episodes"] += 1
            elif metadata["holiday"] == "Halloween":
                stats["halloween_episodes"] += 1

            # If resolution not in NFO, try to get from filename
            if not metadata["resolution"]:
                metadata["resolution"] = get_resolution_from_filename(base_name)

            # Try to extract audio information from filename if not in NFO
            if not metadata["audio_channels"] or not metadata["audio_codec"]:
                # Look for patterns like "5.1" or "7.1" for channels
                channels_match = re.search(
                    r"(\d+\.\d+)ch|(\d+)ch|(\d+\.\d+)|(\d+)channels", base_name.lower()
                )
                if channels_match:
                    # Use the first non-None group
                    for group in channels_match.groups():
                        if group:
                            metadata["audio_channels"] = group
                            break

                # Look for audio codec indicators
                for codec, standardized in AUDIO_CODEC_MAP.items():
                    if codec.lower() in base_name.lower():
                        metadata["audio_codec"] = standardized
                        break

            # Create new filenames based on content type
            if content_type == "tvshow":
                new_base_name = create_extended_tv_filename(metadata, "")
            else:  # movie
                new_base_name = create_extended_movie_filename(metadata, "")

            new_video_name = new_base_name + video_ext
            new_nfo_name = new_base_name + ".nfo"

            # Check if rename is actually needed (names might already match)
            if new_video_name == video_file and new_nfo_name == filename:
                logger.info("Files already have correct naming: {}".format(filename))
                stats["skipped"] += 1
                continue

            # Log the rename operation
            logger.info(
                "Renaming ({}):\n  {} -> {}\n  {} -> {}".format(
                    content_type, filename, new_nfo_name, video_file, new_video_name
                )
            )

            if not dry_run:
                if listed is not None:
                    # These names may be gone after the renames below; from
                    # here on they are probed again like any unlisted name.
                    listed.discard(video_file)
                    listed.discard(filename)
                try:
                    # Rename video file
                    video_src = os.path.join(directory, video_file)
                    video_dst = os.path.join(directory, new_video_name)
                    if not rename_file(video_src, video_dst):
                        logger.error("Failed to rename video file: {}".format(video_file))
                        stats["errors"] += 1
                        continue

                    # Rename NFO file. If that fails, put the video back so
                    # the pair keeps matching names (Kodi pairs them by name).
                    nfo_src = os.path.join(directory, filename)
                    nfo_dst = os.path.join(directory, new_nfo_name)
                    if not rename_file(nfo_src, nfo_dst):
                        logger.error("Failed to rename NFO file: {}".format(filename))
                        if not rename_file(video_dst, video_src):
                            logger.error(
                                "Could not restore video name {} -> {}".format(
                                    new_video_name, video_file
                                )
                            )
                        stats["errors"] += 1
                        continue

                    stats["renamed"] += 1
                except Exception as e:
                    logger.error("Error renaming files: {}".format(e))
                    stats["errors"] += 1

    # Log summary for this directory
    logger.info(
        "Directory {} - Processed: {}, Renamed: {}, Errors: {}, Skipped: {}, "
        "Already Extended: {}, TV Shows: {}, Movies: {}, "
        "Genre from tvshow.nfo: {}, Show title from tvshow.nfo: {}, "
        "Holiday episodes/movies - Christmas: {}, Thanksgiving: {}, "
        "Halloween: {}".format(
            directory,
            stats["processed"],
            stats["renamed"],
            stats["errors"],
            stats["skipped"],
            stats["already_extended"],
            stats["tv_shows"],
            stats["movies"],
            stats["genre_from_tvshow"],
            stats["showtitle_from_tvshow"],
            stats["christmas_episodes"],
            stats["thanksgiving_episodes"],
            stats["halloween_episodes"],
        )
    )

    return stats


def run_renamer(directory, dry_run=False, recursive=False, progress_callback=None):
    """Run the renamer with specified parameters"""
    print("NFO Renamer Movies")
    print("Processing directory: {}".format(directory))
    print("Recursive mode: {}".format("Yes" if recursive else "No"))
    print("Dry run mode: {}".format("Yes" if dry_run else "No"))
    print("")

    if dry_run:
        print("*** DRY RUN MODE - NO FILES WILL BE MODIFIED ***")

    try:
        stats = rename_files(directory, dry_run, recursive, progress_callback)
        if IN_KODI:
            xbmc.log("[NFO Renamer Movies] Stats: {}".format(stats), xbmc.LOGERROR)
        if stats:
            print("\nOperation completed successfully.")
            print("Files processed: {}".format(stats["processed"]))
            print("Files renamed: {}".format(stats["renamed"]))
            print("Files skipped: {}".format(stats["skipped"]))
            print(
                "Files already in extended format: {}".format(stats["already_extended"])
            )
            print("Errors encountered: {}".format(stats["errors"]))
            print("TV Shows processed: {}".format(stats["tv_shows"]))
            print("Movies processed: {}".format(stats["movies"]))
            print("Genre from tvshow.nfo: {}".format(stats["genre_from_tvshow"]))
            print(
                "Show title from tvshow.nfo: {}".format(stats["showtitle_from_tvshow"])
            )
            print("\nHoliday content found:")
            print("  Christmas: {}".format(stats["christmas_episodes"]))
            print("  Thanksgiving: {}".format(stats["thanksgiving_episodes"]))
            print("  Halloween: {}".format(stats["halloween_episodes"]))
            return 0
    except Exception as e:
        logger.error("An error occurred: {}".format(e))
        print("\nOperation failed with error: {}".format(e))
        return 1


def main():
    """Main function to parse arguments and initiate renaming"""
    # Check if running in Kodi
    if IN_KODI:
        # Check if launched in silent mode (from preset timer / manual rerack)
        silent = "--silent" in sys.argv

        dialog = xbmcgui.Dialog()
        addon = xbmcaddon.Addon(id="script.paragontv")

        # Get the configured Movies directory from settings
        directory = addon.getSetting("NFOMoviesPath")
        xbmc.log("[NFO Renamer Movies] Raw directory setting: '{}'".format(directory), xbmc.LOGERROR)

        # Translate Kodi special:// paths and handle Unicode properly
        if directory:
            directory = xbmcvfs.translatePath(directory)
            xbmc.log("[NFO Renamer Movies] Translated directory: '{}'".format(directory), xbmc.LOGERROR)

        if not directory:
            if not silent:
                dialog.ok("NFO Renamer - Movies", "\n".join(["Movies Directory is not configured.", "Please configure the 'Movies Directory' setting", "in Paragon TV Settings > Paragon Rerack Configuration."]))
            return 1

        # Always process recursively (standard behavior)
        recursive = True

        # Always run in live mode (no dry-run)
        dry_run = False

        # Show progress dialog
        progress = xbmcgui.DialogProgress()
        progress.create("NFO Renamer - Movies", "Scanning files...")

        # Create progress callback that updates the dialog
        def progress_callback(percent, message):
            progress.update(percent, message)

        try:
            xbmc.log("[NFO Renamer Movies] Starting run_renamer...", xbmc.LOGERROR)
            result = run_renamer(directory, dry_run, recursive, progress_callback)
            xbmc.log("[NFO Renamer Movies] run_renamer returned: {}".format(result), xbmc.LOGERROR)
            progress.update(100, "Complete!")
            xbmc.sleep(500)  # Brief pause to show completion
            progress.close()

            if silent:
                if result == 0:
                    xbmc.executebuiltin("Notification(NFO Renamer, Movies complete, 3000)")
                else:
                    xbmc.executebuiltin("Notification(NFO Renamer, Movies failed, 3000)")
            else:
                if result == 0:
                    dialog.ok("NFO Renamer Complete", "\n".join(["Movie files have been processed successfully!", "Check the Kodi log for details."]))
                else:
                    dialog.ok("NFO Renamer Error", "\n".join(["An error occurred while processing files.", "Check the Kodi log for details."]))
            return result
        except Exception as e:
            progress.close()
            if not silent:
                dialog.ok("Error", "\n".join(["Failed to process files:", str(e)]))
            return 1
    else:
        # Running from command line - use argparse
        parser = argparse.ArgumentParser(
            description="Rename video files to extended format based on NFO metadata"
        )

        parser.add_argument(
            "directory", help="Directory containing NFO and video files to process"
        )

        parser.add_argument(
            "--recursive",
            "-r",
            action="store_true",
            help="Process subdirectories recursively",
        )

        parser.add_argument(
            "--dry-run",
            "-d",
            action="store_true",
            help="Show what would be renamed without making changes",
        )

        args = parser.parse_args()
        return run_renamer(args.directory, args.dry_run, args.recursive)


if __name__ == "__main__":
    lock_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nfo_renamer_movies.lock")
    try:
        with open(lock_file, "w") as f:
            f.write("running")
        sys.exit(main())
    finally:
        try:
            os.remove(lock_file)
        except:
            pass
