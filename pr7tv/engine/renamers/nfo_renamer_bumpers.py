#!/usr/bin/env python
# -*- coding: utf-8 -*-
from __future__ import print_function, unicode_literals

"""
NFO Renamer Bumpers

This script reads TV show NFO files and renames associated video files to the extended format:
SSxEE - Episode Title - Show Title - Genre - Resolution - Audio Channels - Audio Codec - Holiday.ext

It preserves the original NFO file content but renames both the NFO and video files.
Genre and show title information are obtained from tvshow.nfo if not available in episode NFO.
Holiday detection (Christmas/Thanksgiving/Halloween/None) is based on plot text analysis.

IMPROVED:
- Now skips files that are already in the correct format
- Sanitizes filenames to remove invalid Windows characters
- Handles colons and other special characters in filenames
- Properly handles Unicode characters in filenames and content
"""

import argparse
import logging
import os
import re
import sys
import xml.etree.ElementTree as ET

import xbmcvfs  # Add this import

# Kodi modules, with a fallback for running outside Kodi (CLI). Imported here,
# before the shim below, because that shim references xbmc -- previously xbmc
# was imported further down, so the shim raised NameError the moment it ran.
try:
    import xbmc
    import xbmcgui
    import xbmcaddon
    IN_KODI = True
except ImportError:
    IN_KODI = False
    xbmc = None

# Kodi 19 moved these three from xbmc to xbmcvfs. This add-on targets
# Krypton, where they are still on xbmc and xbmcvfs has no such names -- so
# call sites written the Kodi 19 way raise AttributeError there. Named once
# here, they work on both, and the whole set is done at once rather than
# waiting for each to surface on the television in turn.
if IN_KODI:
    for _moved in ("translatePath", "makeLegalFilename", "validatePath"):
        if not hasattr(xbmcvfs, _moved) and hasattr(xbmc, _moved):
            setattr(xbmcvfs, _moved, getattr(xbmc, _moved))
    del _moved

# Python 2/3 compatibility for Unicode handling
if sys.version_info[0] == 2:
    # Python 2: Set default encoding to UTF-8
    if sys.getdefaultencoding() != 'utf-8':
        reload(sys)
        sys.setdefaultencoding('utf-8')

# (Kodi modules are imported above, before the xbmcvfs shim that needs xbmc.)

# Configure logging - console only with DEBUG level for troubleshooting
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

# Import time for debugging timing
import time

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

# xbmcvfs.exists() results for tvshow.nfo paths. The renamer never creates,
# renames or deletes a tvshow.nfo, so within a run the answer cannot change;
# remembering it saves a network stat per lookup (cleared by run_renamer).
_tvshow_nfo_exists_cache = {}


def _tvshow_nfo_exists(path):
    """xbmcvfs.exists() for a tvshow.nfo path, remembered for the run"""
    try:
        return _tvshow_nfo_exists_cache[path]
    except KeyError:
        result = xbmcvfs.exists(path)
        _tvshow_nfo_exists_cache[path] = result
        return result


# Directory listings taken by the NFO-counting pass, kept so the renaming pass
# that follows does not list every directory over the network a second time.
# A directory's entries can only change through renames made inside that same
# directory, and those happen after the renaming pass has listed it, so the
# kept listing is the one the second listdir() would have returned. Each entry
# is used once and dropped.
_listing_cache = {}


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


def _listing_proves_exists(directory):
    """True if the counting pass already listed this nfs:// directory and got
    entries back. A non-empty listing means the directory was there, and the
    renamer never deletes a directory, so the xbmcvfs.exists() stat that would
    otherwise be made for it can only answer True. An empty or missing
    listing proves nothing; the directory is then checked as before."""
    try:
        if IN_KODI and directory.startswith("nfs://"):
            cached = _listing_cache.get(directory)
            return cached is not None and bool(cached[0] or cached[1])
    except Exception:
        pass
    return False

# Pattern to detect if a file is already in the extended format
# Format: SSxEE - Episode Title - Show Title - Genre - Resolution - Audio Channels - Audio Codec - Holiday.ext
EXTENDED_FORMAT_PATTERN = re.compile(
    r"^\d+x\d+ - .+ - .+ - .+ - \d+ - \d+ - [A-Za-z0-9-]+ - [A-Za-z]+"
)


# Function to sanitize filenames for Windows compatibility
def sanitize_filename(filename):
    """
    Remove or replace characters that are invalid in Windows filenames
    Properly handles Unicode characters
    """
    # Ensure we're working with Unicode
    if isinstance(filename, bytes):
        try:
            filename = filename.decode("utf-8")
        except UnicodeDecodeError:
            # If UTF-8 decoding fails, try with error replacement
            filename = filename.decode("utf-8", "replace")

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
        logger.info(
            "Sanitized filename: '{}' -> '{}'".format(
                filename.encode("utf-8", "replace"),
                sanitized.encode("utf-8", "replace"),
            )
        )

    return sanitized


# Function to check if a file is already in the extended format
def is_already_extended_format(filename):
    """
    Check if the filename is already in the extended format
    Returns True if it matches the pattern, False otherwise
    """
    # Ensure we're working with Unicode
    if isinstance(filename, bytes):
        try:
            filename = filename.decode("utf-8")
        except UnicodeDecodeError:
            # If UTF-8 decoding fails, try with error replacement
            filename = filename.decode("utf-8", "replace")

    # Strip extension
    base_name = os.path.splitext(filename)[0]

    # Check if we have at least 7 hyphens (for 8 parts)
    if base_name.count(" - ") < 7:
        return False

    # Check if it matches the pattern
    if EXTENDED_FORMAT_PATTERN.match(base_name):
        return True

    # More detailed analysis: check format parts
    parts = base_name.split(" - ")

    # Check if first part matches SSxEE format
    if not re.match(r"^\d+x\d+$", parts[0]):
        return False

    # Check if we have the correct number of parts
    if len(parts) < 8:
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


def detect_holiday(plot_text):
    """
    Detect holiday references in the plot text
    Returns 'Christmas', 'Thanksgiving', 'Halloween', or 'None' based on keywords found
    """
    if not plot_text:
        return "None"

    # Ensure we're working with Unicode
    if isinstance(plot_text, bytes):
        try:
            plot_text = plot_text.decode("utf-8")
        except UnicodeDecodeError:
            # If UTF-8 decoding fails, try with error replacement
            plot_text = plot_text.decode("utf-8", "replace")

    # Convert to lowercase for case-insensitive matching
    plot_lower = plot_text.lower()

    # Check for each holiday's keywords
    for holiday, keywords in HOLIDAY_KEYWORDS.items():
        for keyword in keywords:
            if keyword in plot_lower:
                logger.info(
                    "Detected {} episode based on keyword '{}'".format(holiday, keyword)
                )
                return holiday

    # No holiday keywords found
    return "None"


def parse_nfo_file(nfo_path):
    """
    Parse NFO file to extract TV show metadata
    Returns a dictionary with season, episode, title, show name, genre, etc.
    """
    try:
        # Read the file content using xbmcvfs
        f = xbmcvfs.File(nfo_path, "r")
        content = f.read()
        f.close()

        # Handle Unicode content
        if isinstance(content, bytes):
            try:
                # First try UTF-8
                content = content.decode("utf-8")
            except UnicodeDecodeError:
                # If that fails, use replace mode
                content = content.decode("utf-8", "replace")

        # Parse XML from string content
        root = ET.fromstring(content.encode("utf-8"))

        # Initialize metadata with defaults
        metadata = {
            "season": None,
            "episode": None,
            "title": None,
            "showtitle": None,
            "genre": None,
            "resolution": None,
            "audio_channels": "2",  # Default to '2' for audio channels
            "audio_codec": "AAC",  # Default to 'AAC' for audio codec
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


def get_tvshow_metadata(episode_nfo_path):
    """
    Get show metadata from tvshow.nfo in the parent directory
    Returns dictionary with genre and show title information
    """
    # Get parent directory
    parent_dir = os.path.dirname(episode_nfo_path)

    # Check cache first
    if parent_dir in tvshow_metadata_cache:
        return tvshow_metadata_cache[parent_dir]

    # Path to tvshow.nfo
    tvshow_nfo_path = os.path.join(parent_dir, "tvshow.nfo")

    # If we're already in a season subfolder, go up one level
    exists_check = _tvshow_nfo_exists(tvshow_nfo_path)
    if not exists_check:
        # Check if current folder name matches season pattern
        current_folder = os.path.basename(parent_dir)
        if re.match(r"[Ss]eason\s*\d+", current_folder, re.IGNORECASE):
            # Go up one level
            show_dir = os.path.dirname(parent_dir)
            tvshow_nfo_path = os.path.join(show_dir, "tvshow.nfo")

    # Check if tvshow.nfo exists
    exists_check2 = _tvshow_nfo_exists(tvshow_nfo_path)
    if not exists_check2:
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

        # Handle Unicode content
        if isinstance(content, bytes):
            try:
                # First try UTF-8
                content = content.decode("utf-8")
            except UnicodeDecodeError:
                # If that fails, use replace mode
                content = content.decode("utf-8", "replace")

        # Parse XML from string content
        root = ET.fromstring(content.encode("utf-8"))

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
    # Ensure we're working with Unicode
    if isinstance(filename, bytes):
        try:
            filename = filename.decode("utf-8")
        except UnicodeDecodeError:
            # If UTF-8 decoding fails, try with error replacement
            filename = filename.decode("utf-8", "replace")

    for key in RESOLUTION_MAP:
        if key in filename:
            return RESOLUTION_MAP[key]
    return "1080"  # Default to 1080p if not found


def create_extended_filename(metadata, original_ext):
    """
    Create new filename based on metadata and original extension
    Sanitizes the filename to ensure Windows compatibility
    """
    # Use detected metadata, setting defaults if items are missing
    season = metadata.get("season", 1)
    episode = metadata.get("episode", 1)
    title = metadata.get("title", "Unknown Title")
    showtitle = metadata.get("showtitle", "Unknown Show")
    genre = metadata.get("genre", "Unknown")
    resolution = metadata.get("resolution", "1080")

    # Explicitly handle None values for audio fields
    audio_channels = "2"  # Default to stereo
    if metadata.get("audio_channels") not in (None, "None"):
        audio_channels = metadata.get("audio_channels")

    audio_codec = "AAC"  # Default to AAC
    if metadata.get("audio_codec") not in (None, "None"):
        audio_codec = metadata.get("audio_codec")

    holiday = metadata.get("holiday", "None")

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


# The preset timer waits on this script's lock and gives up on a run whose
# lock has gone 10 minutes untouched; touching it as work goes on (at most
# every 30 s) is what tells a long run over NFS from a stalled one. A no-op
# when there is no lock (run by hand, or from the settings menu).
_HEARTBEAT_LOCK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nfo_renamer_bumpers.lock")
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
    Process directory and rename files according to extended format

    Args:
        directory: The directory to process
        dry_run: If True, don't actually rename files, just show what would happen
        recursive: If True, process subdirectories recursively
    """
    print("Starting rename_files with directory: {}".format(directory))
    logger.info("Starting rename_files with directory: {}".format(directory))

    # Check if directory exists using xbmcvfs (no network stat when the
    # counting pass's listing of it already shows that it does)
    if not _listing_proves_exists(directory) and not xbmcvfs.exists(directory):
        logger.error("Directory not found: {}".format(directory))
        print("ERROR: Directory not found: {}".format(directory))
        return

    # List directory contents using xbmcvfs
    try:
        start_time = time.time()
        cached = _listing_cache.pop(directory, None)
        if cached is not None:
            dirs, files = cached
        else:
            dirs, files = xbmcvfs.listdir(directory)
        elapsed = time.time() - start_time
        all_items = dirs + files
        logger.info("Directory contents: {} files/folders found in {:.2f}s".format(len(all_items), elapsed))
        print("Directory contents: {} files/folders found in {:.2f}s".format(len(all_items), elapsed))
        if elapsed > 5.0:
            logger.warning("DEBUG: SLOW directory listing took {:.2f}s for {}".format(elapsed, directory))
    except Exception as e:
        logger.error("Failed to list directory contents: {}".format(e))
        print("ERROR: Failed to list directory contents: {}".format(e))
        return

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
    }

    # Initialize progress state at root level (depth 0)
    if depth == 0 and progress_callback and progress_state is None:
        progress_state = {"total_nfos": 0, "current_nfo": 0}
        # Count total NFO files recursively
        count_start = time.time()
        _listing_cache.clear()

        def count_nfos(dir_path, depth_level=0):
            count = 0
            try:
                if dir_path == directory:
                    # Listed just above; no need to ask the server again.
                    subdirs, subfiles = dirs, files
                else:
                    start_time = time.time()
                    subdirs, subfiles = xbmcvfs.listdir(dir_path)
                    elapsed = time.time() - start_time
                    _listing_cache[dir_path] = (subdirs, subfiles)
                    if elapsed > 2.0:
                        logger.warning("DEBUG: SLOW listdir in count_nfos took {:.2f}s for {}".format(elapsed, dir_path))
                for f in subfiles:
                    if f.lower().endswith(".nfo") and f.lower() != "tvshow.nfo":
                        count += 1
                if recursive:
                    for d in subdirs:
                        count += count_nfos(os.path.join(dir_path, d), depth_level + 1)
            except Exception as e:
                logger.debug("DEBUG: Error counting NFOs in {}: {}".format(dir_path, e))
            return count
        progress_state["total_nfos"] = count_nfos(directory)
        logger.info("DEBUG: NFO counting complete. Found {} NFOs in {:.2f}s".format(
            progress_state["total_nfos"], time.time() - count_start))

    # Process directories first if recursive
    if recursive:
        for dirname in dirs:
            dir_path = os.path.join(directory, dirname)
            sub_stats = rename_files(dir_path, dry_run, recursive, progress_callback, depth + 1, progress_state)
            if sub_stats:
                for key in stats:
                    if key in sub_stats:
                        stats[key] += sub_stats[key]

    # A video named in the listing exists, so no network stat is needed to
    # find it; anything not listed is still checked with xbmcvfs.exists().
    listed = _listed_names(directory, files)

    # Process files in the current directory
    for filename in files:
        _heartbeat()
        file_path = os.path.join(directory, filename)

        # Check if this is an NFO file for an episode (not tvshow.nfo)
        if filename.lower().endswith(".nfo") and filename.lower() != "tvshow.nfo":
            stats["processed"] += 1

            # Update progress if callback provided (use shared progress_state)
            if progress_callback and progress_state:
                progress_state["current_nfo"] += 1
                percent = int((progress_state["current_nfo"] * 100) / progress_state["total_nfos"]) if progress_state["total_nfos"] > 0 else 0
                # Get shortened filename for display
                display_name = filename if len(filename) <= 40 else filename[:37] + "..."
                try:
                    progress_callback(percent, "Processing: {} ({}/{})".format(
                        display_name, progress_state["current_nfo"], progress_state["total_nfos"]
                    ))
                except Exception as e:
                    logger.error("DEBUG: Progress callback failed: {}".format(e))

            # Get base name without extension
            base_name = os.path.splitext(filename)[0]

            # Look for associated video file with matching base name
            video_file = None
            video_ext = None

            for ext in VIDEO_EXTENSIONS:
                potential_video = base_name + ext
                if listed is not None and potential_video in listed:
                    video_file = potential_video
                    video_ext = ext
                    break
                potential_path = os.path.join(directory, potential_video)
                start_time = time.time()
                if xbmcvfs.exists(potential_path):
                    video_file = potential_video
                    video_ext = ext
                    break
                else:
                    elapsed = time.time() - start_time
                    if elapsed > 1.0:
                        logger.warning("DEBUG: SLOW xbmcvfs.exists() took {:.2f}s for {}".format(elapsed, potential_path))

            if not video_file:
                logger.warning(
                    "No matching video file found for NFO: {}".format(filename)
                )
                stats["skipped"] += 1
                continue

            # Check if video file is already in extended format
            if is_already_extended_format(video_file):
                logger.info("File already in extended format: {}".format(video_file))
                stats["already_extended"] += 1
                stats["skipped"] += 1
                continue

            # Parse NFO file
            full_nfo_path = os.path.join(directory, filename)
            metadata = parse_nfo_file(full_nfo_path)
            if not metadata:
                logger.error("Failed to parse NFO: {}".format(filename))
                stats["errors"] += 1
                continue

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

            # Get missing metadata from tvshow.nfo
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
            if not metadata["audio_channels"] or metadata["audio_channels"] == "None":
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

            if not metadata["audio_codec"] or metadata["audio_codec"] == "None":
                # Look for audio codec indicators
                for codec, standardized in AUDIO_CODEC_MAP.items():
                    if codec.lower() in base_name.lower():
                        metadata["audio_codec"] = standardized
                        break

            # Create new filenames
            new_base_name = create_extended_filename(metadata, "")
            new_video_name = new_base_name + video_ext
            new_nfo_name = new_base_name + ".nfo"

            # Check if rename is actually needed (names might already match)
            if new_video_name == video_file and new_nfo_name == filename:
                logger.info("Files already have correct naming: {}".format(filename))
                stats["skipped"] += 1
                continue

            # Log the rename operation
            logger.info(
                "Renaming:\n  {} -> {}\n  {} -> {}".format(
                    filename, new_nfo_name, video_file, new_video_name
                )
            )

            # When renaming files, use xbmcvfs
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
                    if not xbmcvfs.rename(video_src, video_dst):
                        logger.error("Failed to rename video file: {}".format(video_file))
                        stats["errors"] += 1
                        continue

                    # Rename NFO file. If that fails, put the video back so
                    # the pair keeps matching names (Kodi pairs them by name).
                    nfo_src = os.path.join(directory, filename)
                    nfo_dst = os.path.join(directory, new_nfo_name)
                    if not xbmcvfs.rename(nfo_src, nfo_dst):
                        logger.error("Failed to rename NFO file: {}".format(filename))
                        if not xbmcvfs.rename(video_dst, video_src):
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

    return stats


def run_renamer(directory, dry_run=False, recursive=False, progress_callback=None):
    """Run the renamer with specified parameters"""
    _tvshow_nfo_exists_cache.clear()
    _listing_cache.clear()
    print("nfo renamer bumpers")
    print("Processing directory: {}".format(directory))
    print("Recursive mode: {}".format("Yes" if recursive else "No"))
    print("Dry run mode: {}".format("Yes" if dry_run else "No"))
    print("")

    if dry_run:
        print("*** DRY RUN MODE - NO FILES WILL BE MODIFIED ***")

    try:
        stats = rename_files(directory, dry_run, recursive, progress_callback)
        if stats:
            print("\nOperation completed successfully.")
            print("Files processed: {}".format(stats["processed"]))
            print("Files renamed: {}".format(stats["renamed"]))
            print("Files skipped: {}".format(stats["skipped"]))
            print(
                "Files already in extended format: {}".format(stats["already_extended"])
            )
            print("Errors encountered: {}".format(stats["errors"]))
            print("Genre from tvshow.nfo: {}".format(stats["genre_from_tvshow"]))
            print(
                "Show title from tvshow.nfo: {}".format(stats["showtitle_from_tvshow"])
            )
            print("\nHoliday episodes found:")
            print("  Christmas: {}".format(stats["christmas_episodes"]))
            print("  Thanksgiving: {}".format(stats["thanksgiving_episodes"]))
            print("  Halloween: {}".format(stats["halloween_episodes"]))
    except Exception as e:
        logger.error("An error occurred: {}".format(e))
        print("\nOperation failed with error: {}".format(e))
        return 1

    return 0


def main():
    """Main function to parse arguments and initiate renaming"""
    # Check if running in Kodi
    if IN_KODI:
        # Check if launched in silent mode (from preset timer / manual rerack)
        silent = "--silent" in sys.argv

        dialog = xbmcgui.Dialog()
        addon = xbmcaddon.Addon(id="script.paragontv")

        # Get the configured Bumpers directory from settings
        directory = addon.getSetting("NFOBumpersPath")

        # Translate Kodi special:// paths and handle Unicode properly
        if directory:
            directory = xbmcvfs.translatePath(directory)

        if not directory:
            if not silent:
                dialog.ok("NFO Renamer - Bumpers", "\n".join(["Bumpers Directory is not configured.", "Please configure the 'Bumpers Directory' setting", "in Paragon TV Settings > Paragon Rerack Configuration."]))
            return 1

        # Always process recursively (standard behavior)
        recursive = True

        # Always run in live mode (no dry-run)
        dry_run = False

        # Show progress dialog
        progress = xbmcgui.DialogProgress()
        progress.create("NFO Renamer - Bumpers", "Scanning files...")

        # Create progress callback that updates the dialog
        def progress_callback(percent, message):
            progress.update(percent, message)

        try:
            result = run_renamer(directory, dry_run, recursive, progress_callback)
            progress.update(100, "Complete!")
            xbmc.sleep(500)  # Brief pause to show completion
            progress.close()

            if silent:
                if result == 0:
                    xbmc.executebuiltin("Notification(NFO Renamer, Bumpers complete, 3000)")
                else:
                    xbmc.executebuiltin("Notification(NFO Renamer, Bumpers failed, 3000)")
            else:
                if result == 0:
                    dialog.ok("NFO Renamer Complete", "\n".join(["Bumper files have been processed successfully!", "Check the Kodi log for details."]))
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
    lock_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nfo_renamer_bumpers.lock")
    try:
        with open(lock_file, "w") as f:
            f.write("running")
        sys.exit(main())
    finally:
        try:
            os.remove(lock_file)
        except:
            pass
