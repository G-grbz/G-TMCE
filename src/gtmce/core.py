# -*- coding: utf-8 -*-
from __future__ import annotations

import copy
import gzip
import hashlib
import io
import itertools
import json
import math
import mimetypes
import os
import platform
import re
import secrets
import shlex
import ssl
import stat
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import certifi
from . import workspace as _workspace
try:
    from PIL import Image, ImageOps
except ImportError:
    Image = None
    ImageOps = None


def app_runtime_dir() -> Path:
    """Return a writable app folder."""
    if getattr(sys, "frozen", False):
        appimage_path = os.environ.get("APPIMAGE")
        if appimage_path:
            return Path(appimage_path).resolve().parent
        return Path(sys.executable).resolve().parent
    # Source modules live in src/gtmce/, while runtime assets and VERSION stay
    # at the project root. Frozen builds continue to use the executable folder.
    return Path(__file__).resolve().parents[2]


def bundled_resource_path(name: str) -> Path:
    """Prefer a file beside the EXE/script, fall back to PyInstaller bundle data."""
    for external in (APP_DIR / "assets" / name, APP_DIR / name):
        if external.exists():
            return external
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir:
        for bundled in (Path(bundle_dir) / "assets" / name, Path(bundle_dir) / name):
            if bundled.exists():
                return bundled
    return APP_DIR / "assets" / name


APP_DIR = app_runtime_dir()
APP_NAME = "G-TMCE"
APP_ID = "g-tmce"
APP_REPOSITORY_URL = "https://github.com/G-grbz/G-TMCE"
APP_TAG_SIMPLE_TAGS = (
    ("G_TMCE", APP_NAME),
    ("G_TMCE_URL", APP_REPOSITORY_URL),
)
APP_RELEASE_API_URL = "https://api.github.com/repos/G-grbz/G-TMCE/releases/latest"
APP_LATEST_RELEASE_URL = f"{APP_REPOSITORY_URL}/releases/latest"
DEFAULT_APP_VERSION = "source"


def read_app_version() -> str:
    env_version = os.environ.get("G_TMCE_VERSION", "").strip()
    if env_version:
        return env_version
    try:
        version = bundled_resource_path("VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return DEFAULT_APP_VERSION
    return version or DEFAULT_APP_VERSION


def xdg_data_dirs() -> list[Path]:
    data_home = os.environ.get("XDG_DATA_HOME", "").strip()
    candidates = [
        Path(data_home).expanduser()
        if data_home
        else Path.home() / ".local" / "share"
    ]
    for raw_path in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(
        os.pathsep
    ):
        raw_path = raw_path.strip()
        if raw_path:
            candidates.append(Path(raw_path).expanduser())

    unique_candidates: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = os.fspath(candidate)
        if key in seen:
            continue
        seen.add(key)
        unique_candidates.append(candidate)
    return unique_candidates


def installed_icon_paths() -> list[Path]:
    icon_names = (f"{APP_ID}.png", f"{APP_NAME}.png")
    icon_sizes = (
        "1024x1024",
        "512x512",
        "256x256",
        "128x128",
        "64x64",
        "48x48",
        "32x32",
        "24x24",
        "16x16",
    )
    candidates: list[Path] = []
    for data_dir in xdg_data_dirs():
        for size in icon_sizes:
            for icon_name in icon_names:
                candidates.append(data_dir / "icons" / "hicolor" / size / "apps" / icon_name)
        for icon_name in icon_names:
            candidates.append(data_dir / "pixmaps" / icon_name)
    return candidates


def app_logo_path() -> Path:
    bundled = bundled_resource_path("logo.png")
    if bundled.exists():
        return bundled
    for candidate in installed_icon_paths():
        if candidate.exists():
            return candidate
    return bundled


APP_VERSION = read_app_version()
LOGO_PATH = app_logo_path()
# Compact defaults; the Qt window chooses a screen-relative size at runtime.
MAIN_WINDOW_WIDTH = 1180
MAIN_WINDOW_HEIGHT = 620
MAIN_WINDOW_MIN_WIDTH = 900
MAIN_WINDOW_MIN_HEIGHT = 600


def app_config_dir() -> Path:
    """Return the per-user config directory without changing the Linux path layout."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / "g-tmce"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "g-tmce"


SETTINGS_PATH = app_config_dir() / "settings.json"
TMDB_API_BASE = "https://api.themoviedb.org/3"
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/original"
OPENSUBTITLES_API_BASE = "https://api.opensubtitles.com/api/v1"
OPENSUBTITLES_USER_AGENT = f"{APP_NAME} v{APP_VERSION}"
THIRD_PARTY_DIR = app_config_dir() / "3rdParty"
THIRD_PARTY_BIN_DIR = THIRD_PARTY_DIR / "bin"
THIRD_PARTY_DOWNLOADS_DIR = THIRD_PARTY_DIR / ".downloads"
THIRD_PARTY_MKVTOOLNIX_APPDIR = THIRD_PARTY_BIN_DIR / "mkvtoolnix"
THIRD_PARTY_MKVTOOLNIX_STAGING_DIR = THIRD_PARTY_DIR / ".mkvtoolnix-new"
THIRD_PARTY_STATE_PATH = THIRD_PARTY_DIR / "installed.json"
MKVTOOLNIX_APPIMAGE_INDEX_URL = "https://mkvtoolnix.download/appimage/"
MKVTOOLNIX_DOWNLOADS_URL = "https://mkvtoolnix.download/downloads.html"
FFMPEG_RELEASE_API_URL = "https://api.github.com/repos/BtbN/FFmpeg-Builds/releases/latest"
THIRD_PARTY_USER_AGENT = f"{APP_NAME}/{APP_VERSION} Python/{sys.version_info.major}.{sys.version_info.minor}"
THIRD_PARTY_ALLOWED_HOSTS = frozenset({
    "api.github.com",
    "github.com",
    "release-assets.githubusercontent.com",
    "objects.githubusercontent.com",
    "mkvtoolnix.download",
})
OPENSUBTITLES_ALLOWED_HOST_SUFFIX = ".opensubtitles.com"
MAX_JSON_RESPONSE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_RESPONSE_BYTES = 25 * 1024 * 1024
MAX_SUBTITLE_RESPONSE_BYTES = 25 * 1024 * 1024
MAX_THIRD_PARTY_DOWNLOAD_BYTES = 2 * 1024 * 1024 * 1024
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 4 * 1024 * 1024 * 1024

UI_COLORS = {
    "window": "#eef1f7",
    "surface": "#ffffff",
    "surface_alt": "#f4f6fb",
    "surface_hover": "#eef0fd",
    "border": "#dfe3ed",
    "border_strong": "#c7cede",
    "text": "#161b2c",
    "muted": "#66708a",
    "accent": "#4f46e5",
    "accent_hover": "#4338ca",
    "accent_pressed": "#3730a3",
    "accent_soft": "#eeecfc",
    "disabled": "#b7bccb",
    "shadow": "#ccd2e2",
    "success": "#15803d",
    "success_soft": "#dcfce7",
    "danger": "#dc2626",
}

DEFAULT_UI_LANGUAGE = "en"
UI_LANGUAGE_NAMES = {"en": "English", "tr": "Türkçe"}
UI_LANGUAGE_BY_NAME = {name: code for code, name in UI_LANGUAGE_NAMES.items()}
ACTIVE_UI_LANGUAGE = DEFAULT_UI_LANGUAGE

UI_TEXT = {
    "en": {
        "status_ready": "Ready",
        "status_processing": "Processing...",
        "status_completed": "Completed.",
        "status_progress_percent": "Progress: {percent}%",
        "error_prefix": "Error: {message}",
        "error_video_fps_positive": "Video FPS must be greater than zero.",
        "error_video_fps_fraction_positive": "Video FPS fraction must be greater than zero.",
        "error_video_fps_format": "Enter Video FPS as 24, 23.976, or 24000/1001.",
        "error_required": "{label} is required.",
        "error_minutes_numeric": "{label} must be a numeric minute value.",
        "error_minutes_positive": "{label} must be greater than zero.",
        "error_chapter_start_integer": "Chapter start number must be a positive integer.",
        "error_chapter_start_positive": "Chapter start number must be greater than zero.",
        "error_config_not_found": "Config file not found: {path}",
        "error_config_json": "Config file is not valid JSON: {error}",
        "track_type_audio": "audio",
        "track_type_video": "video",
        "track_type_subtitle": "subtitle",
        "track_type_artwork": "artwork",
        "track_type_font": "font",
        "track_type_generic": "track",
        "error_unsupported_track_type": "Unsupported track type: {name}",
        "error_extra_subtitle_template_missing": "No subtitle template is available in the config for extra subtitles.",
        "error_auto_chapter_name_required": "Enter a chapter name for automatic chapters.",
        "field_chapter_interval": "Chapter interval",
        "field_chapter_end": "Chapter end",
        "error_auto_chapter_end_required": "Enter an end minute for automatic chapters, or use a track with a detectable duration.",
        "error_chapter_start_after_end": "Chapter start time is greater than the end minute.",
        "error_mkvmerge_missing": "mkvmerge is not available in 3rdParty.",
        "error_third_party_platform": "Automatic {name} download is not available for this platform: {platform} {arch}.",
        "error_third_party_latest_failed": "Could not check the latest {name} release: {reason}",
        "error_third_party_download_failed": "{name} could not be downloaded: {reason}",
        "error_third_party_install_failed": "{name} could not be prepared: {reason}",
        "error_third_party_missing": "{name} is not available in 3rdParty.",
        "error_mux_no_files": "No files were found to mux.",
        "error_tmdb_request_failed": "TMDB request failed ({code}): {message}",
        "error_tmdb_connection_failed": "Could not connect to TMDB: {reason}",
        "error_image_download_failed": "Image download failed: {reason}",
        "error_subtitle_api_required": "OpenSubtitles API key is required.",
        "error_subtitle_credentials_required": "OpenSubtitles username and password are required to download subtitles.",
        "error_subtitle_request_failed": "OpenSubtitles request failed ({code}): {message}",
        "error_subtitle_connection_failed": "Could not connect to OpenSubtitles: {reason}",
        "error_subtitle_no_results": "No subtitles were found.",
        "error_subtitle_no_selection": "Select at least one subtitle result.",
        "error_subtitle_all_selected_downloaded": "Selected subtitle results are already downloaded.",
        "error_subtitle_download_link_missing": "OpenSubtitles did not return a download link.",
        "error_subtitle_file_empty": "Downloaded subtitle file is empty.",
        "error_subtitle_missing_target": "Subtitle target folder is missing: {path}",
        "error_tmdb_svg_logo": "TMDB returned an SVG for {name}; no PNG logo was available.",
        "error_pillow_image_convert": "Pillow must be installed to convert images.",
        "error_pillow_small_cover": "Pillow must be installed to create small cover artwork.",
        "error_file_prepare_failed": "{name} could not be prepared: {error}",
        "log_file_not_found_skipped": "{name} was not found; skipped.",
        "log_file_prepare_skipped": "{name} could not be prepared; skipped: {error}",
        "log_file_exists_skipped": "{name} already exists; skipped.",
        "log_tags_exists": "Kept existing tags.xml.",
        "log_tags_ready": "tags.xml is ready.",
        "log_tmdb_title": "TMDB title: {title}",
        "log_cover_ready": "cover.jpg is ready.",
        "log_small_cover_ready": "small_cover.jpg is ready.",
        "log_small_cover_skipped": "small_cover.jpg could not be prepared; skipped: {error}",
        "log_cover_land_ready": "cover_land.jpg is ready.",
        "log_small_cover_land_ready": "small_cover_land.jpg is ready.",
        "log_small_cover_land_skipped": "small_cover_land.jpg could not be prepared; skipped: {error}",
        "log_logo_ready": "logo.png is ready.",
        "error_folder_title_missing": "Could not derive a title from the folder name. Select the track folder manually.",
        "error_tmdb_no_result": "No TMDB result found for: {query}{year_text}",
        "error_tmdb_missing_id": "The TMDB result does not include an ID.",
        "error_mkv_source_not_found": "Source MKV not found: {source}",
        "error_mkv_read_failed": "MKV could not be read: {message}",
        "error_mkv_json_parse_failed": "Could not parse mkvmerge JSON output: {error}",
        "error_mkv_not_recognized": "Selected file was not recognized as an MKV.",
        "error_mkvextract_missing": "mkvextract is not available in 3rdParty.",
        "error_extract_none_selected": "No items are selected for extraction.",
        "label_ui_language": "Interface language",
        "app_tagline": "MKV muxing, metadata & subtitle toolkit",
        "tooltip_switch_to_light_theme": "Switch to light theme",
        "tooltip_switch_to_dark_theme": "Switch to dark theme",
        "section_create_mkv": "Create MKV",
        "path_template": "Template config (optional)",
        "path_track_folder": "Track folder",
        "path_output_mkv": "Output MKV",
        "label_output_name_extra": "Output name suffix",
        "option_output_name_year": "Year",
        "button_browse": "Browse",
        "button_show": "Show",
        "button_update_third_party": "Update Tools",
        "button_app_update_available": "Update Available",
        "label_image_language": "Artwork language",
        "label_tag_language": "Tag language",
        "label_tmdb_media_type": "TMDB type",
        "media_type_movie": "Movie",
        "media_type_tv": "TV",
        "button_find_id": "Find ID",
        "window_tmdb_search_title": "Search TMDB",
        "label_tmdb_search_query": "Movie / TV title",
        "button_tmdb_search": "Search",
        "label_tmdb_search_status_ready": "Enter a title to search movies and TV shows.",
        "label_tmdb_season": "Season",
        "label_tmdb_episode": "Episode",
        "option_tmdb_episode_none": "Not specified",
        "label_tmdb_episodes_loading": "Loading seasons and episodes…",
        "error_tmdb_episodes": "Could not load seasons/episodes: {error}",
        "log_episode_not_in_names": "Season/episode could not be read from the names. Choose it in the TMDB search window (⌕).",
        "label_tmdb_search_status_searching": "Searching TMDB...",
        "label_tmdb_search_status_no_results": "No movie or TV results were found.",
        "label_tmdb_search_status_results": "Found {count} movie / TV results.",
        "error_tmdb_search_query_empty": "Enter a movie or TV title.",
        "error_tmdb_search_no_selection": "Select a TMDB result.",
        "heading_tmdb_search_type": "Type",
        "heading_tmdb_search_title": "Title",
        "heading_tmdb_search_original_title": "Original title",
        "heading_tmdb_search_year": "Year",
        "heading_tmdb_search_id": "TMDB ID",
        "button_tmdb_use_selected": "Use Selected",
        "label_mkv_title": "MKV title",
        "label_default_tracks": "Default tracks",
        "label_audio_order": "Audio priority",
        "label_subtitle_order": "Subtitle priority",
        "option_extract_only_listed": "Rest off",
        "tooltip_extract_only_listed": "When extracting, select only languages entered in this priority field. Other tracks (including und) stay available for manual selection.",
        "log_extract_container_mismatch": "File extension differs from content: {name} is {format}. The matching extractor will be used.",
        "option_include_extra_subtitles": "Include additional subtitles",
        "option_add_tracks_before_mux": "Add tracks before muxing",
        "option_download_before_mux": "Prepare artwork and tags before muxing",
        "option_overwrite_tmdb_assets": "Overwrite once",
        "option_enable_extract_context_menu": "Enable Extract right-click menu",
        "tooltip_context_menu_unavailable": "Available in the Windows EXE and Linux AppImage (KDE Dolphin).",
        "option_download_missing_mux_assets": "Fill missing artwork/tags from TMDB",
        "label_auto_chapters": "Automatic chapters",
        "option_create_if_missing": "Create if missing",
        "label_chapter_name": "Name",
        "label_chapter_interval": "Interval (min)",
        "label_chapter_start": "Start #",
        "label_chapter_end": "End (min)",
        "button_scan_tracks": "Adjust Audio",
        "window_audio_adjust_title": "Audio Adjust",
        "window_mux_tracks_title": "Add Tracks",
        "hint_batch_mux_tracks": "Changes apply only to the selected episode. Unedited episodes keep their own tracks and settings.",
        "audio_adjust_hint": "Duration (ms): Enter a value in milliseconds. Positive (+) values delay the audio by adding silence at the beginning; negative (-) values advance it by trimming from the beginning. Apply saves the settings and keeps the first original. Changing only the duration reuses the audio before trimming or silence was added. For a positive duration, the silence and its numbered continuation are saved beside each other and muxed as one track. Restore Original brings back the first file and its codec.\n\nVolume: 1x preserves the original volume level. Values between 1.1x and 5x increase the audio volume. Higher values may introduce distortion/clipping and should be used with caution. Verify final sync after creating the MKV.",
        "mux_tracks_drop_hint": "Drag and drop files to add tracks, chapters, tags, or artwork",
        "button_add_tracks": "Add Files",
        "button_include_track": "Include",
        "button_remove_track": "Remove",
        "button_move_track_up": "Up",
        "button_move_track_down": "Down",
        "label_track_language": "Language",
        "label_track_delay": "Delay (ms)",
        "heading_source_start": "Source start (PTS)",
        "heading_track_file": "Track file",
        "source_timing_inline": "Source PTS: {start}\nPTS vs video: {offset} ms",
        "heading_source_video_offset": "PTS vs video (ms)",
        "source_timing_hint": "Source start is the first packet timestamp; the difference is relative to the first video track. A starting difference alone does not indicate a sync error. Enter only the extra correction: + delays audio, − advances it.",
        "source_timing_unknown": "Source timing is unavailable. Extract again with G-TMCE to save source timestamps; keep the timing companion files together with the tracks.",
        "source_timing_tooltip": "First source packet: {start} ms. Source CodecDelay: {codec_delay} ms. The video difference compares packet timestamps, before CodecDelay. These values describe the original source, before your adjustments.",
        "source_timing_audio_reference": "Original source timing is shown for reference. For a delay that preserves saved timestamps without editing the audio file, use Delay in Add Tracks.",
        "heading_audio_append": "Append",
        "heading_audio_file": "Audio file",
        "heading_track_type": "Type",
        "heading_audio_delta": "Delta (ms)",
        "heading_audio_codec": "Codec",
        "heading_audio_bitrate": "Bitrate",
        "heading_audio_rate": "Sample rate",
        "heading_audio_layout": "Layout",
        "heading_audio_volume": "Volume",
        "heading_audio_speed": "Audio FPS Sync",
        "heading_audio_subtitle": "Subtitle",
        "button_create_subtitle_from_audio": "Create Subtitle",
        "button_recreate_subtitle_from_audio": "Recreate Subtitle",
        "button_ai_translate": "AI Translate",
        "dialog_asr_quality_title": "Create Subtitle",
        "dialog_asr_quality_message": "Choose the Whisper model for this audio track.",
        "dialog_asr_quality_resource_warning": "⚠ large-v3 and large-v3+ can use substantial CPU and RAM, especially when CUDA is unavailable and processing falls back to the CPU. On low-memory Linux systems the process may be terminated by the OOM killer. large-v3+ uses additional decoding resources.",
        "asr_quality_fast": "turbo",
        "asr_quality_medium": "medium",
        "asr_quality_slow": "large-v3",
        "asr_quality_slower": "large-v3+",
        "asr_quality_fast_hint": "Fastest Whisper model",
        "asr_quality_medium_hint": "Balanced Whisper model",
        "asr_quality_slow_hint": "High-accuracy large-v3; can use substantial CPU/RAM",
        "asr_quality_slower_hint": "large-v3 with wider, more patient beam search; highest CPU/RAM use",
        "tooltip_subtitle_language_required": "Set a language for this audio track before creating subtitles.",
        "tooltip_audio_bitrate_lossless": "This codec is lossless/PCM; bitrate does not apply.",
        "tooltip_ai_translation": "Translate the generated subtitle locally with AI. Choose the target language after clicking; if no source subtitle exists, G-TMCE transcribes the audio first.",
        "dialog_ai_translation_language_title": "AI Translation",
        "dialog_ai_translation_language_label": "Translate to:",
        "label_ai_translation_quality": "AI translation quality",
        "ai_translation_quality_fast": "Fast",
        "ai_translation_quality_balanced": "Balanced",
        "ai_translation_quality_maximum": "Maximum quality",
        "ai_translation_quality_hint": "Fast prioritizes speed; Balanced keeps QA/retry with good throughput; Maximum quality uses wider decoding and more neighbour context and is slower.",
        "ai_translation_source_language_suffix": " — source language",
        "dialog_ai_translation_source_title": "AI Translation Source",
        "dialog_ai_translation_source_label": "Choose the subtitle to translate. Existing SRT files in this folder are listed automatically:",
        "ai_translation_source_whisper": "Use generated subtitle / transcribe with Whisper",
        "ai_translation_source_generated_suffix": " — generated",
        "ai_translation_source_browse": "Browse for another SRT...",
        "dialog_overwrite_subtitle_title": "Replace Generated Subtitle",
        "dialog_overwrite_subtitle_message": "{path} already exists. Recreate and replace it?",
        "status_creating_subtitle": "Creating subtitle from audio...",
        "status_creating_subtitle_from_audio": "Creating {language} subtitle from {name}...",
        "status_creating_translated_subtitle": "Creating AI-translated subtitle...",
        "status_creating_translated_subtitle_from_audio": "Transcribing {name} and translating it to {language}...",
        "status_translating_existing_subtitle": "Translating {name} to {language} with local AI...",
        "log_audio_subtitle_ready": "Subtitle created from audio: {path}",
        "log_audio_translation_ready": "AI-translated subtitle created: {path}",
        "error_asr_language_unknown": "Audio track language is unknown. Set a language before creating subtitles.",
        "error_asr_language_unsupported": "Speech-to-text does not support the selected language: {language}",
        "error_asr_dependency_missing": "Local subtitle engine is not installed. Install the G-TMCE ASR dependencies (faster-whisper).",
        "error_asr_audio_missing": "Audio track not found: {path}",
        "error_asr_failed": "Speech-to-text failed: {error}",
        "error_asr_no_speech": "No speech could be transcribed from this audio track.",
        "error_translation_dependency_missing": "Local translation engine is not installed. Install the G-TMCE translation dependency (sentencepiece).",
        "error_translation_target_unsupported": "The selected AI translation target is not available: {language}",
        "error_translation_same_language": "The source and target languages are the same: {language}",
        "error_translation_model_invalid": "The local translation model is incomplete or invalid: {path}",
        "error_translation_failed": "Local AI translation failed: {error}",
        "error_translation_no_output": "The local translator did not produce any subtitle text.",
        "button_apply_audio_adjust": "Apply",
        "button_apply_audio_to_all_episodes": "Apply Selected to All Episodes",
        "button_restore_audio_original": "Restore Original",
        "toast_audio_apply_all_success": "Applied settings to {tracks} matching audio tracks in {episodes} episodes.",
        "toast_audio_apply_all_error": "No matching selected audio settings were found to apply.",
        "toast_audio_restore_success": "Restored the original audio for {count} selected track(s).",
        "error_ffmpeg_missing": "ffmpeg is not available in 3rdParty.",
        "error_audio_adjust_none": "Select at least one audio track and enter milliseconds or change codec/output settings.",
        "error_audio_adjust_empty": "The adjustment leaves no audio in {name}. Use a smaller trim.",
        "error_audio_restore_none": "Select at least one audio track with a retained original to restore.",
        "error_audio_restore_missing": "No retained original audio was found for: {name}",
        "info_audio_adjust_no_changes": "All selected audio tracks already have the requested settings.",
        "error_audio_adjust_numeric": "Milliseconds must be numeric, for example +1 or -967.",
        "error_audio_codec_unsupported": "Unsupported audio codec: {codec}",
        "error_ffmpeg_exit": "ffmpeg exited with error code: {code}",
        "log_audio_adjust_ready": "Audio adjustment ready: {name}",
        "log_audio_gaps_filled": "Source audio has {count} gaps ({seconds} s in total). Filling them with silence to keep it in sync.",
        "log_audio_adjust_skipped_unchanged": "Skipped unchanged audio tracks: {count}.",
        "log_audio_adjust_command": "Audio ffmpeg command:",
        "status_adjusting_audio": "Adjusting audio...",
        "button_download_assets": "Download Artwork/Tags",
        "button_download_subtitles": "Download Subtitles",
        "button_create_subtitle_main": "Create Subtitle",
        "window_subtitle_create_title": "Create Subtitle",
        "label_subtitle_create_source": "Source subtitle",
        "label_subtitle_create_source_language": "Source language",
        "label_subtitle_create_target_language": "Translate to",
        "dialog_subtitle_create_source_title": "Choose source subtitle",
        "subtitle_create_output_hint": "SRT/ASS/SSA/VTT sources are supported. The translated subtitle is written to the selected mux/media folder using its 3-letter language code (for example fr → fre.srt).",
        "button_subtitle_create_start": "Start",
        "button_subtitle_create_pause": "Pause",
        "button_subtitle_create_resume": "Resume",
        "status_standalone_subtitle_translating": "Translating {name} to {language} with local AI...",
        "status_standalone_subtitle_translating_short": "AI subtitle translation is running...",
        "status_subtitle_create_running": "AI subtitle translation is running...",
        "status_subtitle_create_progress": "AI subtitle translation: {done}/{total} cues completed (translation + quality checks).",
        "status_subtitle_create_paused": "AI subtitle translation is paused. You can close this window and resume later.",
        "status_subtitle_create_done": "Translated subtitle is ready: {path}",
        "status_subtitle_translation_qa": "QA: {total} cues / {passed} passed checks / {retried} retried / {review} need review / {context} context-assisted",
        "status_subtitle_translation_layout": "{output} output cues / {split} source cues split / {readability} need readability/timing review",
        "error_subtitle_create_source": "Choose a valid SRT, ASS, SSA or VTT subtitle file.",
        "error_subtitle_create_output_dir": "Select a valid mux/media folder on the main screen first.",
        "button_write_config": "Write Config",
        "button_create_mkv": "Create MKV",
        "button_cancel": "Cancel",
        "button_continue": "Continue",
        "button_close": "Close",
        "button_cancel_job": "Cancel Job",
        "button_show_log": "Show Log",
        "section_extract": "MKV Extract",
        "path_source_mkv": "Source MKV / folder",
        "path_extract_folder": "Extraction folder",
        "path_existing_extract_folder": "Extracted output folder",
        "button_load_existing_extract": "Load Existing",
        "error_workspace_layout": "Cannot use the media folder layout at {path}: {error}",
        "error_existing_extract_missing": "The extracted folder was not found: {path}",
        "log_existing_extract_loaded": "Loaded existing extracted folder: {path}",
        "button_browse_file": "File",
        "button_browse_folder": "Folder",
        "button_extract_folder": "Extract Folder",
        "button_mux_extracted_folder": "Mux Extracted Folder",
        "dialog_template_title": "Select MKVToolNix config",
        "filetype_all": "All files",
        "filetype_video": "Video files",
        "filetype_matroska": "Matroska video",
        "dialog_config_error": "Config error",
        "dialog_track_folder_title": "Select track folder",
        "dialog_add_track_files_title": "Select tracks, fonts or metadata",
        "dialog_add_append_audio_title": "Select audio append files",
        "window_subtitle_download_title": "Download Subtitles",
        "label_subtitle_api_key": "OpenSubtitles API key",
        "label_subtitle_username": "Username",
        "label_subtitle_password": "Password",
        "label_subtitle_language": "Subtitle language",
        "label_subtitle_query": "Search",
        "label_subtitle_target": "Target",
        "label_subtitle_status_ready": "Ready.",
        "label_subtitle_status_no_results": "No subtitles found. You can search again.",
        "button_search_subtitles": "Search",
        "button_download_selected_subtitle": "Download Selected",
        "button_download_best_subtitles": "Download Best",
        "heading_subtitle_status": "Status",
        "heading_subtitle_target": "Target",
        "heading_subtitle_language": "Lang",
        "heading_subtitle_release": "Release",
        "heading_subtitle_fps": "FPS",
        "heading_subtitle_flags": "Flags",
        "heading_subtitle_downloads": "Downloads",
        "heading_subtitle_file": "File",
        "dialog_output_mkv_title": "Select output MKV",
        "dialog_source_mkv_title": "Select source MKV / folder",
        "dialog_extract_folder_title": "Select extraction folder",
        "dialog_missing_info": "Missing information",
        "dialog_overwrite_title": "Overwrite file?",
        "dialog_overwrite_message": "{name} already exists. Overwrite it?",
        "dialog_in_progress_title": "Operation in progress",
        "dialog_in_progress_message": "Wait for the current operation to finish before starting another one.",
        "dialog_error_title": "Error",
        "error_template_missing": "Template config not found: {path}",
        "error_track_folder_not_selected": "Track folder is not selected.",
        "error_track_folder_not_found": "Track folder not found: {path}",
        "error_track_file_not_found": "Track file not found: {path}",
        "error_track_delay_format": "Track delay must be an integer millisecond value, for example 1000 or -1000.",
        "error_append_audio_selected": "Select an audio track first.",
        "error_append_audio_type": "Append files must be audio files with the same extension as {name}.",
        "error_append_audio_self": "A track cannot be appended to itself.",
        "error_unsupported_mux_asset_name": "Unsupported metadata/artwork file: {name}. Use chapters.txt, tags.xml, cover.jpg, small_cover.jpg, cover_land.jpg, small_cover_land.jpg, or logo.png.",
        "log_output_default_used": "Output path was empty; using the default: {path}",
        "error_tmdb_media_type": "TMDB type must be Movie or TV.",
        "error_tmdb_api_empty": "TMDB API key is required.",
        "error_tmdb_artwork_api_required": "To use the artwork/tag creation feature, you must have a valid TMDB API key. If you do not have an API key, clear the checkbox.",
        "error_tmdb_id_empty": "TMDB ID is required.",
        "error_tmdb_id_numeric": "TMDB ID must be numeric.",
        "error_source_mkv_not_selected": "Source MKV is not selected.",
        "error_source_folder_not_selected": "Source folder is not selected.",
        "error_source_folder_not_found": "Source folder not found: {source}",
        "error_batch_no_video_files": "No video files were found in the source folder.",
        "error_episode_number_missing": "Could not read season/episode from the file name: {name}",
        "error_batch_tmdb_tv_required": "Folder batch with TMDB must use TV type.",
        "error_batch_extract_dir_missing": "Extracted track folder not found: {path}",
        "log_tracks_found": "Tracks found: {count}",
        "log_custom_tracks_ready": "Custom mux list ready: {count} items.",
        "log_manual_asset_ready": "{name} was copied to the track folder.",
        "log_extra_subtitle_suffix": " (additional subtitle)",
        "log_default_track_suffix": " | default",
        "log_optional_tracks_missing": "Missing optional items: {items}",
        "log_optional_tracks_clear": "No optional items are missing.",
        "status_scanning_tracks": "Scanning tracks...",
        "log_tmdb_id_auto_failed": "Automatic TMDB ID lookup failed: {error}",
        "log_output_from_artwork_language": "Output name set from artwork language: {name}",
        "log_title_from_tag_language": "MKV title set from tag language: {title}",
        "log_tmdb_id_found": "TMDB ID found: {tmdb_id} - {title}{year_text}",
        "status_finding_tmdb": "Finding TMDB ID...",
        "status_downloading_assets": "Downloading artwork and tags...",
        "status_searching_subtitles": "Searching subtitles...",
        "status_downloading_subtitles": "Downloading subtitles...",
        "subtitle_target_single": "{folder}",
        "subtitle_target_batch": "Batch TV folders: {count} episodes",
        "log_subtitle_results_found": "Subtitle results found: {count}",
        "log_subtitle_no_result_for_target": "No subtitle found for {target}.",
        "log_subtitle_downloaded": "Subtitle downloaded: {path}",
        "log_batch_subtitles_complete": "Folder subtitle download completed: {count} subtitles.",
        "value_subtitle_downloaded": "Downloaded",
        "value_subtitle_flag_hi": "SDH",
        "value_subtitle_flag_forced": "forced",
        "value_subtitle_flag_trusted": "trusted",
        "value_subtitle_flag_machine": "machine",
        "value_subtitle_flag_ai": "AI",
        "log_config_written": "Config written: {path}",
        "status_writing_config": "Writing config...",
        "error_output_exists_choose": "{name} already exists. Choose a different name or move the existing file.",
        "log_skipped_optional_tracks": "Skipped optional items: {items}",
        "log_mkvmerge_command": "mkvmerge command:",
        "error_mkvmerge_exit": "mkvmerge exited with error code: {code}",
        "error_output_delete_failed": "{name} could not be deleted: {error}",
        "log_mkvmerge_warnings": "mkvmerge completed with warnings.",
        "error_mkvpropedit_exit": "Could not restore video frame duration (mkvpropedit exit code {code}).",
        "log_mkvpropedit_warnings": "mkvpropedit completed with warnings.",
        "log_mkv_created": "MKV created: {path}",
        "log_batch_episode": "Batch episode {index}/{count}: {name}",
        "log_batch_extract_dir": "Episode tracks folder: {path}",
        "log_batch_final_folder": "Final season folder: {path}",
        "log_batch_moved": "Moved MKV: {path}",
        "log_batch_extract_complete": "Folder extraction completed: {count} episode folders.",
        "log_batch_assets_complete": "Folder artwork/tag refresh completed: {count} episode folders.",
        "log_batch_mux_complete": "Folder mux completed: {count} MKV files.",
        "status_creating_mkv": "Creating MKV...",
        "status_batch_extract_folder": "Extracting folder...",
        "status_batch_mux_folder": "Muxing extracted folder...",
        "log_detecting_chapter_end": "Detecting chapter end...",
        "status_cancelling": "Cancelling...",
        "log_operation_cancelled": "Operation cancelled.",
        "button_scan_mkv": "Scan MKV",
        "button_toggle_selection": "Toggle Selection",
        "button_select_all": "Select All",
        "button_clear_all": "Clear All",
        "button_extract_selected": "Extract Selected",
        "context_cut": "Cut",
        "context_copy": "Copy",
        "context_paste": "Paste",
        "context_delete": "Delete",
        "context_select_all": "Select All",
        "heading_selected": "Use",
        "heading_track": "Track",
        "heading_output_name": "Output name",
        "extract_und_language_hint": "Tracks with und language: enter a language code for output names, or leave empty to keep und.",
        "heading_extract_language": "Language",
        "value_yes": "Yes",
        "value_no": "No",
        "window_log_title": "{app} Operation Log",
        "log_video_fps_detected": "Video FPS detected: {fps}",
        "log_mkv_items_found": "MKV items found: {count}",
        "error_scan_extract_first": "Scan the MKV first to list available items.",
        "log_mkvextract_command": "mkvextract command:",
        "log_extract_empty_subtitle": "No subtitles found in this track, file not kept: {name}",
        "log_ffmpeg_extract_command": "ffmpeg extract command:",
        "error_mkvextract_exit": "mkvextract exited with error code: {code}",
        "error_ffmpeg_extract_exit": "ffmpeg exited with error code: {code}",
        "error_extract_non_matroska_metadata": "Attachments, chapters, and tags can only be extracted from Matroska/WebM files. Deselect them or use an MKV/WebM source.",
        "log_mkvextract_warnings": "mkvextract completed with warnings.",
        "log_tracks_extracted": "Tracks extracted: {path}",
        "log_folder_set_for_mux": "Track folder updated for muxing.",
        "status_scanning_mkv": "Scanning MKV...",
        "status_extracting_tracks": "Extracting tracks...",
        "status_updating_third_party": "Checking/downloading tools...",
        "log_app_update_available": "Application update available: {version}",
        "log_third_party_checking": "Checking {name}...",
        "log_third_party_current": "{name} is already current: {version}",
        "log_third_party_updated": "{name} updated: {version}",
        "log_third_party_existing_used": "{name} update check failed; using existing 3rdParty version: {version}",
        "log_third_party_complete": "3rdParty tools are ready.",
        "error_unexpected": "Unexpected error: {error}",
        "log_settings_save_failed": "Settings could not be saved: {error}",
        "extract_label_track": "Track {track_id} | {track_type} | {language} | {codec}",
        "extract_label_attachment": "Attachment {attachment_id} | {description}",
        "extract_label_chapters": "Chapters | simple txt",
        "extract_label_tags": "Tags | XML",
        "speed_factor_auto": "Auto (none)",
        "speed_factor_23976_24000": "23.976 → 24",
        "speed_factor_24000_23976": "24 → 23.976",
        "speed_factor_24000_25000": "24 → 25",
        "speed_factor_23976_25000": "23.976 → 25",
        "speed_factor_25000_23976": "25 → 23.976",
        "speed_factor_25000_24000": "25 → 24",
        "speed_factor_30000_23976": "30 → 23.976",
        "speed_factor_30000_24000": "30 → 24",
        "speed_factor_30000_25000": "30 → 25",
    },
    "tr": {
        "status_ready": "Hazır",
        "status_processing": "İşlem sürüyor...",
        "status_completed": "Tamamlandı.",
        "status_progress_percent": "İlerleme: {percent}%",
        "error_prefix": "Hata: {message}",
        "error_video_fps_positive": "Video FPS sıfırdan büyük olmalı.",
        "error_video_fps_fraction_positive": "Video FPS kesri sıfırdan büyük olmalı.",
        "error_video_fps_format": "Video FPS değeri 24, 23.976 veya 24000/1001 gibi olmalı.",
        "error_required": "{label} boş.",
        "error_minutes_numeric": "{label} dakika olarak sayısal girilmeli.",
        "error_minutes_positive": "{label} sıfırdan büyük olmalı.",
        "error_chapter_start_integer": "Chapter başlangıç numarası pozitif tam sayı olmalı.",
        "error_chapter_start_positive": "Chapter başlangıç numarası sıfırdan büyük olmalı.",
        "error_config_not_found": "Config bulunamadı: {path}",
        "error_config_json": "Config JSON olarak okunamadı: {error}",
        "track_type_audio": "ses",
        "track_type_video": "video",
        "track_type_subtitle": "altyazı",
        "track_type_artwork": "görsel",
        "track_type_font": "yazı tipi",
        "track_type_generic": "parça",
        "error_unsupported_track_type": "Desteklenmeyen parça türü: {name}",
        "error_extra_subtitle_template_missing": "Ek altyazı için config içinde kopyalanacak altyazı şablonu yok.",
        "error_auto_chapter_name_required": "Otomatik chapter için chapter adı girilmeli.",
        "field_chapter_interval": "Chapter aralığı",
        "field_chapter_end": "Chapter bitiş",
        "error_auto_chapter_end_required": "Otomatik chapter için bitiş dakikası gir veya süre algılanabilen bir parça kullan.",
        "error_chapter_start_after_end": "Chapter başlangıç zamanı bitiş dakikasından büyük.",
        "error_mkvmerge_missing": "mkvmerge 3rdParty içinde kullanıma hazır değil.",
        "error_third_party_platform": "{name} otomatik indirme bu platformda yok: {platform} {arch}.",
        "error_third_party_latest_failed": "{name} güncel sürüm kontrolü yapılamadı: {reason}",
        "error_third_party_download_failed": "{name} indirilemedi: {reason}",
        "error_third_party_install_failed": "{name} hazırlanamadı: {reason}",
        "error_third_party_missing": "{name} 3rdParty içinde kullanıma hazır değil.",
        "error_mux_no_files": "Mux edilecek dosya bulunamadı.",
        "error_tmdb_request_failed": "TMDB isteği başarısız ({code}): {message}",
        "error_tmdb_connection_failed": "TMDB bağlantısı kurulamadı: {reason}",
        "error_image_download_failed": "Görsel indirilemedi: {reason}",
        "error_subtitle_api_required": "OpenSubtitles API key boş.",
        "error_subtitle_credentials_required": "Altyazı indirmek için OpenSubtitles kullanıcı adı ve şifre gerekli.",
        "error_subtitle_request_failed": "OpenSubtitles isteği başarısız ({code}): {message}",
        "error_subtitle_connection_failed": "OpenSubtitles bağlantısı kurulamadı: {reason}",
        "error_subtitle_no_results": "Altyazı sonucu bulunamadı.",
        "error_subtitle_no_selection": "En az bir altyazı sonucu seç.",
        "error_subtitle_all_selected_downloaded": "Seçilen altyazı sonuçları zaten indirildi.",
        "error_subtitle_download_link_missing": "OpenSubtitles indirme linki döndürmedi.",
        "error_subtitle_file_empty": "İndirilen altyazı dosyası boş.",
        "error_subtitle_missing_target": "Altyazı hedef klasörü yok: {path}",
        "error_tmdb_svg_logo": "{name} için TMDB SVG döndürdü; PNG logo bulunamadı.",
        "error_pillow_image_convert": "Görsel dönüştürme için Pillow kurulu olmalı.",
        "error_pillow_small_cover": "Küçük kapak görseli üretmek için Pillow kurulu olmalı.",
        "error_file_prepare_failed": "{name} hazırlanamadı: {error}",
        "log_file_not_found_skipped": "{name} bulunamadı, atlandı.",
        "log_file_prepare_skipped": "{name} hazırlanamadı, atlandı: {error}",
        "log_file_exists_skipped": "{name} zaten var, atlandı.",
        "log_tags_exists": "Mevcut tags.xml korundu.",
        "log_tags_ready": "tags.xml hazır.",
        "log_tmdb_title": "TMDB içerik: {title}",
        "log_cover_ready": "cover.jpg hazır.",
        "log_small_cover_ready": "small_cover.jpg hazır.",
        "log_small_cover_skipped": "small_cover.jpg hazırlanamadı, atlandı: {error}",
        "log_cover_land_ready": "cover_land.jpg hazır.",
        "log_small_cover_land_ready": "small_cover_land.jpg hazır.",
        "log_small_cover_land_skipped": "small_cover_land.jpg hazırlanamadı, atlandı: {error}",
        "log_logo_ready": "logo.png hazır.",
        "error_folder_title_missing": "Klasör adından başlık çıkarılamadı. Parça klasörünü seç.",
        "error_tmdb_no_result": "TMDB sonucu bulunamadı: {query}{year_text}",
        "error_tmdb_missing_id": "TMDB sonucu ID içermiyor.",
        "error_mkv_source_not_found": "Kaynak MKV bulunamadı: {source}",
        "error_mkv_read_failed": "MKV okunamadı: {message}",
        "error_mkv_json_parse_failed": "mkvmerge JSON çıktısı okunamadı: {error}",
        "error_mkv_not_recognized": "Seçilen dosya MKV olarak tanınmadı.",
        "error_mkvextract_missing": "mkvextract 3rdParty içinde kullanıma hazır değil.",
        "error_extract_none_selected": "Çıkarılacak parça seçilmedi.",
        "label_ui_language": "Arayüz dili",
        "app_tagline": "MKV birleştirme, metadata ve altyazı araç takımı",
        "tooltip_switch_to_light_theme": "Aydınlık temaya geç",
        "tooltip_switch_to_dark_theme": "Karanlık temaya geç",
        "section_create_mkv": "MKV Oluştur",
        "path_template": "Şablon config (opsiyonel)",
        "path_track_folder": "Parça klasörü",
        "path_output_mkv": "Çıktı MKV",
        "label_output_name_extra": "Çıktı adı eki",
        "option_output_name_year": "Yıl",
        "button_browse": "Seç",
        "button_show": "Göster",
        "button_update_third_party": "Araçları Güncelle",
        "button_app_update_available": "Güncelleme Mevcut",
        "label_image_language": "Görsel dili",
        "label_tag_language": "Tag dili",
        "label_tmdb_media_type": "TMDB türü",
        "media_type_movie": "Film",
        "media_type_tv": "Dizi",
        "button_find_id": "ID Bul",
        "window_tmdb_search_title": "TMDB'de Ara",
        "label_tmdb_search_query": "Film / dizi adı",
        "button_tmdb_search": "Ara",
        "label_tmdb_search_status_ready": "Film veya dizi adı girerek arama yap.",
        "label_tmdb_season": "Sezon",
        "label_tmdb_episode": "Bölüm",
        "option_tmdb_episode_none": "Belirtilmedi",
        "label_tmdb_episodes_loading": "Sezonlar ve bölümler yükleniyor…",
        "error_tmdb_episodes": "Sezon/bölüm bilgisi alınamadı: {error}",
        "log_episode_not_in_names": "Sezon/bölüm adlardan okunamadı. TMDB arama penceresinden (⌕) seçebilirsin.",
        "label_tmdb_search_status_searching": "TMDB aranıyor...",
        "label_tmdb_search_status_no_results": "Film veya dizi sonucu bulunamadı.",
        "label_tmdb_search_status_results": "{count} film / dizi sonucu bulundu.",
        "error_tmdb_search_query_empty": "Film veya dizi adı gir.",
        "error_tmdb_search_no_selection": "Bir TMDB sonucu seç.",
        "heading_tmdb_search_type": "Tür",
        "heading_tmdb_search_title": "Başlık",
        "heading_tmdb_search_original_title": "Orijinal başlık",
        "heading_tmdb_search_year": "Yıl",
        "heading_tmdb_search_id": "TMDB ID",
        "button_tmdb_use_selected": "Seçileni Kullan",
        "label_mkv_title": "MKV başlığı",
        "label_default_tracks": "Varsayılan iz",
        "label_audio_order": "Ses sırası",
        "label_subtitle_order": "Altyazı sırası",
        "option_extract_only_listed": "Gerisi pasif",
        "tooltip_extract_only_listed": "Parça çıkarırken yalnızca bu sıraya yazılan dilleri seçer. Diğer izler (und dahil) çıkarıcıdan elle etkinleştirilebilir.",
        "log_extract_container_mismatch": "Dosyanın uzantısı içeriğiyle uyuşmuyor: {name} aslında {format}. Uygun çıkarıcı kullanılacak.",
        "option_include_extra_subtitles": "Fazla altyazıları ekle",
        "option_add_tracks_before_mux": "MKV öncesi parça ekle",
        "option_download_before_mux": "MKV oluşturmadan önce görsel/tag hazırla",
        "option_overwrite_tmdb_assets": "Bir kez üzerine yaz",
        "option_enable_extract_context_menu": "Extract sağ tık menüsünü etkinleştir",
        "tooltip_context_menu_unavailable": "Windows EXE ve Linux AppImage (KDE Dolphin) için kullanılabilir.",
        "option_download_missing_mux_assets": "Eksik görsel/tag TMDB'den tamamla",
        "label_auto_chapters": "Otomatik chapter",
        "option_create_if_missing": "Yoksa oluştur",
        "label_chapter_name": "Ad",
        "label_chapter_interval": "Aralık dk",
        "label_chapter_start": "Başlangıç",
        "label_chapter_end": "Bitiş dk",
        "button_scan_tracks": "Ses Ayarla",
        "window_audio_adjust_title": "Ses Ayarla",
        "window_mux_tracks_title": "Parça Ekle",
        "hint_batch_mux_tracks": "Değişiklikler yalnızca seçili bölüme uygulanır. Düzenlenmeyen bölümler kendi parçaları ve ayarlarıyla devam eder.",
        "audio_adjust_hint": "Süre (ms): Milisaniye cinsinden girilir. Pozitif (+) değerler sesi başına sessizlik ekleyerek geciktirir; negatif (-) değerler ise baştan keserek öne alır. Uygula, ayarları kaydeder ve ilk orijinal dosyayı saklar. Yalnızca süreyi değiştirirsen ses, kesim veya sessizlik eklenmeden önceki haliyle tekrar kullanılır. Pozitif sürede sessizlik ve numaralı devam parçası aynı klasöre yazılır ve MKV'ye tek ses izi olarak eklenir. Orijinali Geri Yükle ilk dosyayı kendi kodeğiyle geri getirir.\n\nSes: 1x orijinal ses düzeyidir. 1.1x ile 5x arasındaki değerler sesi yükseltir. Yüksek değerlerde ses bozulması (distortion/clipping) oluşabileceğinden dikkatli kullanılması önerilir. Son eşitlemeyi MKV oluştuktan sonra kontrol et.",
        "mux_tracks_drop_hint": "Parça, chapter, tag veya görsel eklemek için dosyaları sürükle & bırak",
        "button_add_tracks": "Dosya Ekle",
        "button_include_track": "Ekle",
        "button_remove_track": "Kaldır",
        "button_move_track_up": "Yukarı",
        "button_move_track_down": "Aşağı",
        "label_track_language": "Dil",
        "label_track_delay": "Delay (ms)",
        "heading_source_start": "Kaynak başlangıcı (PTS)",
        "heading_track_file": "Parça dosyası",
        "source_timing_inline": "Kaynak PTS: {start}\nGörüntüye PTS farkı: {offset} ms",
        "heading_source_video_offset": "Görüntüye PTS farkı (ms)",
        "source_timing_hint": "Kaynak başlangıcı ilk paketin zaman damgasıdır; fark ilk görüntü parçasına göredir. Başlangıç farkı tek başına senkron hatası değildir. Yalnızca ek düzeltmeyi gir: + sesi geciktirir, − öne alır.",
        "source_timing_unknown": "Kaynak zaman bilgisi yok. Kaynak zaman damgalarını kaydetmek için G-TMCE ile yeniden ayır; zaman bilgisi dosyalarını parçalarla birlikte tut.",
        "source_timing_tooltip": "İlk kaynak paketi: {start} ms. Kaynak CodecDelay: {codec_delay} ms. Görüntüye fark, CodecDelay uygulanmadan paket zaman damgalarını karşılaştırır. Değerler, senin düzeltmelerinden önceki orijinal kaynağa aittir.",
        "source_timing_audio_reference": "Orijinal kaynak zamanları referans olarak gösterilir. Ses dosyasını değiştirmeden kayıtlı zaman damgalarını koruyan bir gecikme için Parça Ekle ekranındaki Delay alanını kullan.",
        "heading_audio_append": "İlave",
        "heading_audio_file": "Ses dosyası",
        "heading_track_type": "Tür",
        "heading_audio_delta": "Süre (ms)",
        "heading_audio_codec": "Kodek",
        "heading_audio_bitrate": "Bitrate",
        "heading_audio_rate": "Sample rate",
        "heading_audio_layout": "Layout",
        "heading_audio_volume": "Ses",
        "heading_audio_speed": "FPS Eşitle",
        "heading_audio_subtitle": "Altyazı",
        "button_create_subtitle_from_audio": "Altyazı Oluştur",
        "button_recreate_subtitle_from_audio": "Altyazıyı Yenile",
        "button_ai_translate": "AI Çeviri",
        "dialog_asr_quality_title": "Altyazı Oluştur",
        "dialog_asr_quality_message": "Bu ses parçası için Whisper modelini seç.",
        "dialog_asr_quality_resource_warning": "⚠ large-v3 ve large-v3+ yüksek CPU ve RAM kullanabilir; özellikle CUDA kullanılamadığında işlem CPU’ya düştüğü için bellek ihtiyacı artabilir. Belleği düşük Linux sistemlerinde OOM killer işlemi sonlandırabilir. large-v3+ ek çözümleme kaynağı kullanır.",
        "asr_quality_fast": "turbo",
        "asr_quality_medium": "medium",
        "asr_quality_slow": "large-v3",
        "asr_quality_slower": "large-v3+",
        "asr_quality_fast_hint": "En hızlı Whisper modeli",
        "asr_quality_medium_hint": "Hız ve doğruluk dengeli Whisper modeli",
        "asr_quality_slow_hint": "Yüksek doğruluklu large-v3; yüksek CPU/RAM kullanabilir",
        "asr_quality_slower_hint": "Daha geniş beam search kullanan large-v3; en yüksek CPU/RAM kullanımı",
        "tooltip_subtitle_language_required": "Altyazı oluşturmadan önce bu ses parçasına bir dil atanmalı.",
        "tooltip_audio_bitrate_lossless": "Bu kodek kayıpsız/PCM; bitrate ayarı uygulanmaz.",
        "tooltip_ai_translation": "Oluşturulan altyazı metnini yerel AI ile çevirir. Tıklayınca hedef dil seçilir; kaynak altyazı yoksa önce ses yazıya dökülür.",
        "dialog_ai_translation_language_title": "AI Çeviri",
        "dialog_ai_translation_language_label": "Çevrilecek dil:",
        "label_ai_translation_quality": "AI çeviri kalitesi",
        "ai_translation_quality_fast": "Hızlı",
        "ai_translation_quality_balanced": "Dengeli",
        "ai_translation_quality_maximum": "Maksimum Kalite",
        "ai_translation_quality_hint": "Hızlı modu hıza öncelik verir; Dengeli QA/retry ile hız-kalite dengesini korur; Maksimum Kalite daha geniş çözümleme ve daha fazla komşu bağlam kullanır, daha yavaştır.",
        "ai_translation_source_language_suffix": " — kaynak dil",
        "dialog_ai_translation_source_title": "AI Çeviri Kaynağı",
        "dialog_ai_translation_source_label": "Çevrilecek altyazıyı seç. Bu klasördeki mevcut SRT dosyaları otomatik listelenir:",
        "ai_translation_source_whisper": "Oluşturulan altyazıyı kullan / Whisper ile sesten çıkar",
        "ai_translation_source_generated_suffix": " — oluşturulan",
        "ai_translation_source_browse": "Başka bir SRT seç...",
        "dialog_overwrite_subtitle_title": "Oluşturulan Altyazıyı Değiştir",
        "dialog_overwrite_subtitle_message": "{path} zaten var. Yeniden oluşturup üzerine yazılsın mı?",
        "status_creating_subtitle": "Sesten altyazı oluşturuluyor...",
        "status_creating_subtitle_from_audio": "{name} sesinden {language} altyazı oluşturuluyor...",
        "status_creating_translated_subtitle": "AI çeviri altyazısı oluşturuluyor...",
        "status_creating_translated_subtitle_from_audio": "{name} yazıya dökülüp {language} diline çevriliyor...",
        "status_translating_existing_subtitle": "{name} yerel AI ile {language} diline çevriliyor...",
        "log_audio_subtitle_ready": "Sesten altyazı oluşturuldu: {path}",
        "log_audio_translation_ready": "AI çeviri altyazısı oluşturuldu: {path}",
        "error_asr_language_unknown": "Ses parçasının dili bilinmiyor. Altyazı oluşturmadan önce bir dil ata.",
        "error_asr_language_unsupported": "Sesten yazıya motoru seçili dili desteklemiyor: {language}",
        "error_asr_dependency_missing": "Yerel altyazı motoru kurulu değil. G-TMCE ASR bağımlılıklarını (faster-whisper) yükle.",
        "error_asr_audio_missing": "Ses parçası bulunamadı: {path}",
        "error_asr_failed": "Sesten yazıya dönüştürme başarısız: {error}",
        "error_asr_no_speech": "Bu ses parçasından yazıya dönüştürülebilecek konuşma bulunamadı.",
        "error_translation_dependency_missing": "Yerel çeviri motoru kurulu değil. G-TMCE çeviri bağımlılığını (sentencepiece) yükle.",
        "error_translation_target_unsupported": "Seçilen AI çeviri hedef dili kullanılamıyor: {language}",
        "error_translation_same_language": "Kaynak ve hedef dil aynı: {language}",
        "error_translation_model_invalid": "Yerel çeviri modeli eksik veya geçersiz: {path}",
        "error_translation_failed": "Yerel AI çevirisi başarısız: {error}",
        "error_translation_no_output": "Yerel çeviri motoru herhangi bir altyazı metni üretmedi.",
        "button_apply_audio_adjust": "Uygula",
        "button_apply_audio_to_all_episodes": "Seçilenleri Tüm Bölümlere Uygula",
        "button_restore_audio_original": "Orijinali Geri Yükle",
        "toast_audio_apply_all_success": "Ayarlar {episodes} bölümdeki {tracks} eşleşen ses parçasına uygulandı.",
        "toast_audio_apply_all_error": "Uygulanacak eşleşen seçili ses ayarı bulunamadı.",
        "toast_audio_restore_success": "{count} seçili parça için orijinal ses geri yüklendi.",
        "error_ffmpeg_missing": "ffmpeg 3rdParty içinde kullanıma hazır değil.",
        "error_audio_adjust_none": "En az bir ses parçası seç ve milisaniye gir ya da kodek/çıkış ayarını değiştir.",
        "error_audio_adjust_empty": "{name} için kesimden sonra ses kalmadı. Daha kısa bir süre gir.",
        "error_audio_restore_none": "Geri yüklenecek orijinal yedeği olan en az bir ses parçası seç.",
        "error_audio_restore_missing": "Bu parça için saklanmış orijinal ses bulunamadı: {name}",
        "info_audio_adjust_no_changes": "Seçili ses parçalarının tamamı zaten istenen ayarlarda.",
        "error_audio_adjust_numeric": "Milisaniye sayısal olmalı, örnek +1 veya -967.",
        "error_audio_codec_unsupported": "Desteklenmeyen ses kodeki: {codec}",
        "error_ffmpeg_exit": "ffmpeg hata kodu ile bitti: {code}",
        "log_audio_adjust_ready": "Ses ayarı hazır: {name}",
        "log_audio_gaps_filled": "Kaynak seste {count} kopukluk var (toplam {seconds} sn). Eşzaman bozulmasın diye sessizlikle dolduruluyor.",
        "log_audio_adjust_skipped_unchanged": "Aynı ayardaki ses parçaları atlandı: {count}.",
        "log_audio_adjust_command": "Ses ffmpeg komutu:",
        "status_adjusting_audio": "Ses ayarlanıyor...",
        "button_download_assets": "Görsel/Tag İndir",
        "button_download_subtitles": "Altyazı İndir",
        "button_create_subtitle_main": "Altyazı Oluştur",
        "window_subtitle_create_title": "Altyazı Oluştur",
        "label_subtitle_create_source": "Kaynak altyazı",
        "label_subtitle_create_source_language": "Kaynak dil",
        "label_subtitle_create_target_language": "Çevrilecek dil",
        "dialog_subtitle_create_source_title": "Kaynak altyazı seç",
        "subtitle_create_output_hint": "SRT/ASS/SSA/VTT kaynakları desteklenir. AI çevirileri mevcut altyazıların üzerine yazmadan seçili çoklanacak/medya dizinine kaydedilir (ör. tur(ai).srt, tur(ai-2).srt).",
        "button_subtitle_create_start": "Başlat",
        "button_subtitle_create_pause": "Durdur",
        "button_subtitle_create_resume": "Devam",
        "status_standalone_subtitle_translating": "{name}, yerel AI ile {language} diline çevriliyor...",
        "status_standalone_subtitle_translating_short": "AI altyazı çevirisi çalışıyor...",
        "status_subtitle_create_running": "AI altyazı çevirisi çalışıyor...",
        "status_subtitle_create_progress": "AI altyazı çevirisi: {done}/{total} altyazı tamamlandı (çeviri + kalite kontrolü).",
        "status_subtitle_create_paused": "AI altyazı çevirisi durduruldu. Bu pencereyi kapatıp daha sonra devam edebilirsin.",
        "status_subtitle_create_done": "Çevrilen altyazı hazır: {path}",
        "status_subtitle_translation_qa": "QA: {total} blok / {passed} kontrolden geçti / {retried} yeniden denendi / {review} inceleme gerekli / {context} bağlam destekli",
        "status_subtitle_translation_layout": "{output} çıktı bloğu / {split} kaynak blok bölündü / {readability} okunabilirlik/zamanlama incelemesi gerekli",
        "error_subtitle_create_source": "Geçerli bir SRT, ASS, SSA veya VTT altyazı dosyası seç.",
        "error_subtitle_create_output_dir": "Önce ana ekrandan geçerli bir çoklanacak/medya dizini seç.",
        "button_write_config": "Config Yaz",
        "button_create_mkv": "MKV Oluştur",
        "button_cancel": "İptal",
        "button_continue": "Devam",
        "button_close": "Çık",
        "button_cancel_job": "İşi İptal Et",
        "button_show_log": "Günlüğü Göster",
        "section_extract": "MKV Extract",
        "path_source_mkv": "Kaynak MKV / klasör",
        "path_extract_folder": "Çıkarma klasörü",
        "path_existing_extract_folder": "Çıkarılmış çıktı klasörü",
        "button_load_existing_extract": "Mevcut Çıktıyı Yükle",
        "error_workspace_layout": "{path} konumundaki medya klasörü düzeni kullanılamıyor: {error}",
        "error_existing_extract_missing": "Çıkarılmış klasör bulunamadı: {path}",
        "log_existing_extract_loaded": "Mevcut çıkarılmış klasör yüklendi: {path}",
        "button_browse_file": "Dosya",
        "button_browse_folder": "Klasör",
        "button_extract_folder": "Klasörü Çıkar",
        "button_mux_extracted_folder": "Çıkan Klasörleri Birleştir",
        "dialog_template_title": "MKVToolNix config seç",
        "filetype_all": "Tüm dosyalar",
        "filetype_video": "Video dosyaları",
        "filetype_matroska": "Matroska video",
        "dialog_config_error": "Config hatası",
        "dialog_track_folder_title": "Parça klasörü seç",
        "dialog_add_track_files_title": "Parça, yazı tipi veya üstveri seç",
        "dialog_add_append_audio_title": "İlave ses dosyalarını seç",
        "window_subtitle_download_title": "Altyazı İndir",
        "label_subtitle_api_key": "OpenSubtitles API key",
        "label_subtitle_username": "Kullanıcı adı",
        "label_subtitle_password": "Şifre",
        "label_subtitle_language": "Altyazı dili",
        "label_subtitle_query": "Arama",
        "label_subtitle_target": "Hedef",
        "label_subtitle_status_ready": "Hazır.",
        "label_subtitle_status_no_results": "Altyazı sonucu bulunamadı. Yeniden arama yapabilirsin.",
        "button_search_subtitles": "Ara",
        "button_download_selected_subtitle": "Seçileni İndir",
        "button_download_best_subtitles": "En İyiyi İndir",
        "heading_subtitle_status": "Durum",
        "heading_subtitle_target": "Hedef",
        "heading_subtitle_language": "Dil",
        "heading_subtitle_release": "Release",
        "heading_subtitle_fps": "FPS",
        "heading_subtitle_flags": "Bayrak",
        "heading_subtitle_downloads": "İndirme",
        "heading_subtitle_file": "Dosya",
        "dialog_output_mkv_title": "Çıktı MKV seç",
        "dialog_source_mkv_title": "Kaynak MKV / klasör seç",
        "dialog_extract_folder_title": "Çıkarma klasörü seç",
        "dialog_missing_info": "Eksik bilgi",
        "dialog_overwrite_title": "Üzerine yazılsın mı?",
        "dialog_overwrite_message": "{name} zaten var. Üzerine yazılsın mı?",
        "dialog_in_progress_title": "İşlem sürüyor",
        "dialog_in_progress_message": "Mevcut işlem bitmeden yeni işlem başlatılamaz.",
        "dialog_error_title": "Hata",
        "error_template_missing": "Şablon config bulunamadı: {path}",
        "error_track_folder_not_selected": "Parça klasörü seçilmedi.",
        "error_track_folder_not_found": "Parça klasörü bulunamadı: {path}",
        "error_track_file_not_found": "Parça dosyası bulunamadı: {path}",
        "error_track_delay_format": "Parça delay değeri tam sayı milisaniye olmalı, örnek 1000 veya -1000.",
        "error_append_audio_selected": "Önce bir ses parçası seç.",
        "error_append_audio_type": "İlave dosyalar {name} ile aynı uzantıda ses dosyası olmalı.",
        "error_append_audio_self": "Bir parça kendisine ilave edilemez.",
        "error_unsupported_mux_asset_name": "Desteklenmeyen metadata/görsel dosyası: {name}. chapters.txt, tags.xml, cover.jpg, small_cover.jpg, cover_land.jpg, small_cover_land.jpg veya logo.png kullan.",
        "log_output_default_used": "Çıktı yolu boştu, varsayılan kullanılıyor: {path}",
        "error_tmdb_media_type": "TMDB türü Film veya Dizi olmalı.",
        "error_tmdb_api_empty": "TMDB API key boş.",
        "error_tmdb_artwork_api_required": "Görsel/tag oluşturma özelliğini kullanmak için geçerli bir TMDB API anahtarınız olmalıdır. API anahtarınız yoksa onay kutusunun işaretini kaldırın.",
        "error_tmdb_id_empty": "TMDB ID boş.",
        "error_tmdb_id_numeric": "TMDB ID sayısal olmalı.",
        "error_source_mkv_not_selected": "Kaynak MKV seçilmedi.",
        "error_source_folder_not_selected": "Kaynak klasör seçilmedi.",
        "error_source_folder_not_found": "Kaynak klasör bulunamadı: {source}",
        "error_batch_no_video_files": "Kaynak klasörde video dosyası bulunamadı.",
        "error_episode_number_missing": "Dosya adından sezon/bölüm okunamadı: {name}",
        "error_batch_tmdb_tv_required": "TMDB ile klasör toplu işleminde tür Dizi olmalı.",
        "error_batch_extract_dir_missing": "Çıkarılmış parça klasörü bulunamadı: {path}",
        "log_tracks_found": "Bulunan parça sayısı: {count}",
        "log_custom_tracks_ready": "Özel mux listesi hazır: {count} öğe.",
        "log_manual_asset_ready": "{name} parça klasörüne kopyalandı.",
        "log_extra_subtitle_suffix": " (ek altyazı)",
        "log_default_track_suffix": " | varsayılan",
        "log_optional_tracks_missing": "Eksik opsiyonel parçalar: {items}",
        "log_optional_tracks_clear": "Eksik opsiyonel parça yok.",
        "status_scanning_tracks": "Parçalar taranıyor...",
        "log_tmdb_id_auto_failed": "TMDB ID otomatik bulunamadı: {error}",
        "log_output_from_artwork_language": "Çıktı adı görsel dilinden ayarlandı: {name}",
        "log_title_from_tag_language": "MKV başlığı tag dilinden ayarlandı: {title}",
        "log_tmdb_id_found": "TMDB ID bulundu: {tmdb_id} - {title}{year_text}",
        "status_finding_tmdb": "TMDB ID aranıyor...",
        "status_downloading_assets": "Görsel/tag indiriliyor...",
        "status_searching_subtitles": "Altyazı aranıyor...",
        "status_downloading_subtitles": "Altyazı indiriliyor...",
        "subtitle_target_single": "{folder}",
        "subtitle_target_batch": "Toplu dizi klasörleri: {count} bölüm",
        "log_subtitle_results_found": "Altyazı sonucu bulundu: {count}",
        "log_subtitle_no_result_for_target": "{target} için altyazı bulunamadı.",
        "log_subtitle_downloaded": "Altyazı indirildi: {path}",
        "log_batch_subtitles_complete": "Klasör altyazı indirme tamamlandı: {count} altyazı.",
        "value_subtitle_downloaded": "İndi",
        "value_subtitle_flag_hi": "SDH",
        "value_subtitle_flag_forced": "forced",
        "value_subtitle_flag_trusted": "güvenilir",
        "value_subtitle_flag_machine": "makine",
        "value_subtitle_flag_ai": "AI",
        "log_config_written": "Config yazıldı: {path}",
        "status_writing_config": "Config yazılıyor...",
        "error_output_exists_choose": "{name} zaten var. Farklı ad ver veya mevcut dosyayı taşı.",
        "log_skipped_optional_tracks": "Atlanan opsiyonel parçalar: {items}",
        "log_mkvmerge_command": "mkvmerge komutu:",
        "error_mkvmerge_exit": "mkvmerge hata kodu ile bitti: {code}",
        "error_output_delete_failed": "{name} silinemedi: {error}",
        "log_mkvmerge_warnings": "mkvmerge uyarılarla tamamlandı.",
        "error_mkvpropedit_exit": "Video kare süresi geri yüklenemedi (mkvpropedit hata kodu {code}).",
        "log_mkvpropedit_warnings": "mkvpropedit uyarılarla tamamlandı.",
        "log_mkv_created": "MKV oluşturuldu: {path}",
        "log_batch_episode": "Toplu bölüm {index}/{count}: {name}",
        "log_batch_extract_dir": "Bölüm parça klasörü: {path}",
        "log_batch_final_folder": "Final sezon klasörü: {path}",
        "log_batch_moved": "MKV taşındı: {path}",
        "log_batch_extract_complete": "Klasör çıkarma tamamlandı: {count} bölüm klasörü.",
        "log_batch_assets_complete": "Klasör görsel/tag yenileme tamamlandı: {count} bölüm klasörü.",
        "log_batch_mux_complete": "Klasör birleştirme tamamlandı: {count} MKV.",
        "status_creating_mkv": "MKV oluşturuluyor...",
        "status_batch_extract_folder": "Klasör çıkarılıyor...",
        "status_batch_mux_folder": "Çıkan klasörler birleştiriliyor...",
        "log_detecting_chapter_end": "Chapter bitişi algılanıyor...",
        "status_cancelling": "İptal ediliyor...",
        "log_operation_cancelled": "İş iptal edildi.",
        "button_scan_mkv": "MKV Tara",
        "button_toggle_selection": "Seçimi Değiştir",
        "button_select_all": "Tümünü Seç",
        "button_clear_all": "Tümünü Bırak",
        "button_extract_selected": "Seçileni Çıkar",
        "context_cut": "Kes",
        "context_copy": "Kopyala",
        "context_paste": "Yapıştır",
        "context_delete": "Sil",
        "context_select_all": "Tümünü Seç",
        "heading_selected": "Al",
        "heading_track": "Parça",
        "heading_output_name": "Çıktı adı",
        "extract_und_language_hint": "Dili und olan parçalar: çıktı adı için dil kodu gir veya und kalması için boş bırak.",
        "heading_extract_language": "Dil",
        "value_yes": "Evet",
        "value_no": "Hayır",
        "window_log_title": "{app} İşlem Günlüğü",
        "log_video_fps_detected": "Video FPS algılandı: {fps}",
        "log_mkv_items_found": "MKV parça sayısı: {count}",
        "error_scan_extract_first": "Önce MKV Tara ile parçaları listele.",
        "log_mkvextract_command": "mkvextract komutu:",
        "log_extract_empty_subtitle": "Bu izde altyazı bulunamadı, dosya bırakılmadı: {name}",
        "log_ffmpeg_extract_command": "ffmpeg çıkarma komutu:",
        "error_mkvextract_exit": "mkvextract hata kodu ile bitti: {code}",
        "error_ffmpeg_extract_exit": "ffmpeg hata kodu ile bitti: {code}",
        "error_extract_non_matroska_metadata": "Ekler, chapter ve tag yalnızca Matroska/WebM dosyalarından çıkarılabilir. Bunları seçme veya MKV/WebM kaynak kullan.",
        "log_mkvextract_warnings": "mkvextract uyarılarla tamamlandı.",
        "log_tracks_extracted": "Parçalar çıkarıldı: {path}",
        "log_folder_set_for_mux": "Parça klasörü birleştirme için güncellendi.",
        "status_scanning_mkv": "MKV taranıyor...",
        "status_extracting_tracks": "Parçalar çıkarılıyor...",
        "status_updating_third_party": "Araçlar denetleniyor/indiriliyor...",
        "log_app_update_available": "Uygulama güncellemesi mevcut: {version}",
        "log_third_party_checking": "{name} denetleniyor...",
        "log_third_party_current": "{name} zaten güncel: {version}",
        "log_third_party_updated": "{name} güncellendi: {version}",
        "log_third_party_existing_used": "{name} güncelleme denetimi başarısız; mevcut 3rdParty sürümü kullanılıyor: {version}",
        "log_third_party_complete": "3rdParty araçları hazır.",
        "error_unexpected": "Beklenmeyen hata: {error}",
        "log_settings_save_failed": "Ayarlar kaydedilemedi: {error}",
        "extract_label_track": "İz {track_id} | {track_type} | {language} | {codec}",
        "extract_label_attachment": "Ek {attachment_id} | {description}",
        "extract_label_chapters": "Chapter | simple txt",
        "extract_label_tags": "Tag | XML",
        "speed_factor_auto": "Otomatik (yok)",
        "speed_factor_23976_24000": "23.976 → 24",
        "speed_factor_24000_23976": "24 → 23.976",
        "speed_factor_24000_25000": "24 → 25",
        "speed_factor_23976_25000": "23.976 → 25",
        "speed_factor_25000_23976": "25 → 23.976",
        "speed_factor_25000_24000": "25 → 24",
        "speed_factor_30000_23976": "30 → 23.976",
        "speed_factor_30000_24000": "30 → 24",
        "speed_factor_30000_25000": "30 → 25",
    },
}


def normalise_ui_language(value: str | None) -> str:
    raw = str(value or "").strip().lower()
    if raw.startswith("tr") or raw == "türkçe":
        return "tr"
    return DEFAULT_UI_LANGUAGE


def set_active_ui_language(language: str | None) -> None:
    global ACTIVE_UI_LANGUAGE
    ACTIVE_UI_LANGUAGE = normalise_ui_language(language)


def ui_text(key: str, **values: Any) -> str:
    template = UI_TEXT.get(ACTIVE_UI_LANGUAGE, {}).get(key)
    if template is None:
        template = UI_TEXT[DEFAULT_UI_LANGUAGE].get(key, key)
    return template.format(**values) if values else template


TMDB_MEDIA_TYPES = ("movie", "tv")


def normalise_tmdb_media_type(value: str | None) -> str:
    raw = str(value or "").strip().lower()
    if raw in TMDB_MEDIA_TYPES:
        return raw
    return "movie"

def native_file_dialog_available() -> str | None:
    """Return preferred native Linux file dialog command."""
    if os.name != "posix":
        return None

    desktop = (
        os.environ.get("XDG_CURRENT_DESKTOP", "")
        + " "
        + os.environ.get("DESKTOP_SESSION", "")
    ).lower()

    if "kde" in desktop and shutil.which("kdialog"):
        return "kdialog"

    if shutil.which("zenity"):
        return "zenity"

    if shutil.which("kdialog"):
        return "kdialog"

    return None


def dialog_initial_dir(value: str | Path | None) -> str:
    path = Path(value).expanduser() if value else Path.home()
    if path.is_file():
        path = path.parent
    if not path.exists():
        path = Path.home()
    return str(path)


def system_gui_subprocess_env() -> dict[str, str]:
    """Return a host-safe environment for kdialog/zenity from frozen builds."""
    env = os.environ.copy()

    # PyInstaller prepends its extraction directory to LD_LIBRARY_PATH. System
    # GUI programs such as kdialog/zenity must use the host libraries instead
    # of the bundled copies, otherwise they can fail before showing a dialog.
    if os.name == "posix":
        original_ld_path = env.get("LD_LIBRARY_PATH_ORIG")
        if original_ld_path is not None:
            env["LD_LIBRARY_PATH"] = original_ld_path
        else:
            env.pop("LD_LIBRARY_PATH", None)
        env.pop("LD_PRELOAD", None)

    for key in (
        "PYTHONHOME",
        "PYTHONPATH",
        "TMDB_API_KEY",
        "OPENSUBTITLES_API_KEY",
        "OPENSUBTITLES_USERNAME",
        "OPENSUBTITLES_PASSWORD",
        "GITHUB_TOKEN",
        "GH_TOKEN",
    ):
        env.pop(key, None)

    return env


def run_dialog_command(args: list[str]) -> str | None:
    """Run a host file-dialog helper. None means failure; empty means cancel."""
    try:
        process = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            env=system_gui_subprocess_env(),
        )
    except OSError:
        return None

    if process.returncode == 0:
        return (process.stdout or "").strip()
    if process.returncode == 1:
        # kdialog and zenity both use 1 for a normal user cancellation.
        return ""

    # Any other status is an execution failure. Returning None lets callers
    # let the Qt UI fall back to QFileDialog instead of silently doing nothing.
    return None


def kdialog_filter_string(filetypes: tuple[tuple[str, str], ...]) -> str:
    """Return a filter string in the format expected by KDE/kdialog."""
    filters: list[str] = []
    for label, pattern in filetypes:
        clean_pattern = str(pattern or "*").strip() or "*"
        clean_label = str(label or clean_pattern).strip() or clean_pattern
        filters.append(f"{clean_pattern}|{clean_label}")
    return "\n".join(filters)


def native_open_file(
    title: str,
    initialdir: str | Path | None = None,
    filetypes: tuple[tuple[str, str], ...] = (),
) -> str | None:
    tool = native_file_dialog_available()
    if tool is None:
        return None

    initialdir_text = dialog_initial_dir(initialdir)

    if tool == "kdialog":
        args = ["kdialog", "--title", title, "--getopenfilename", initialdir_text]
        if filetypes:
            args.append(kdialog_filter_string(filetypes))
        return run_dialog_command(args)

    if tool == "zenity":
        args = ["zenity", "--file-selection", "--title", title, "--filename", initialdir_text + "/"]
        for label, pattern in filetypes:
            if pattern != "*":
                args.extend(["--file-filter", f"{label} | {pattern}"])
        return run_dialog_command(args)

    return ""


def native_open_files(
    title: str,
    initialdir: str | Path | None = None,
    filetypes: tuple[tuple[str, str], ...] = (),
) -> tuple[str, ...] | None:
    tool = native_file_dialog_available()
    if tool is None:
        return None

    initialdir_text = dialog_initial_dir(initialdir)

    if tool == "kdialog":
        args = [
            "kdialog",
            "--title",
            title,
            "--getopenfilename",
            initialdir_text,
        ]
        if filetypes:
            args.append(kdialog_filter_string(filetypes))
        args.extend(["--multiple", "--separate-output"])
        result = run_dialog_command(args)

    elif tool == "zenity":
        args = [
            "zenity",
            "--file-selection",
            "--multiple",
            "--separator=\n",
            "--title",
            title,
            "--filename",
            initialdir_text + "/",
        ]
        for label, pattern in filetypes:
            if pattern != "*":
                args.extend(["--file-filter", f"{label} | {pattern}"])
        result = run_dialog_command(args)

    else:
        return None

    if result is None:
        return None
    if not result:
        return ()
    return tuple(path for path in result.splitlines() if path)


def native_select_dir(title: str, initialdir: str | Path | None = None) -> str | None:
    tool = native_file_dialog_available()
    if tool is None:
        return None

    initialdir_text = dialog_initial_dir(initialdir)

    if tool == "kdialog":
        return run_dialog_command([
            "kdialog",
            "--title",
            title,
            "--getexistingdirectory",
            initialdir_text,
        ])

    if tool == "zenity":
        return run_dialog_command([
            "zenity",
            "--file-selection",
            "--directory",
            "--title",
            title,
            "--filename",
            initialdir_text + "/",
        ])

    return ""


def native_save_file(
    title: str,
    initialdir: str | Path | None = None,
    defaultextension: str = "",
    filetypes: tuple[tuple[str, str], ...] = (),
) -> str | None:
    tool = native_file_dialog_available()
    if tool is None:
        return None

    initialdir_text = dialog_initial_dir(initialdir)

    if tool == "kdialog":
        args = ["kdialog", "--title", title, "--getsavefilename", initialdir_text]
        if filetypes:
            args.append(kdialog_filter_string(filetypes))
        path = run_dialog_command(args)

    elif tool == "zenity":
        args = [
            "zenity",
            "--file-selection",
            "--save",
            "--confirm-overwrite",
            "--title",
            title,
            "--filename",
            initialdir_text + "/",
        ]
        for label, pattern in filetypes:
            if pattern != "*":
                args.extend(["--file-filter", f"{label} | {pattern}"])
        path = run_dialog_command(args)

    else:
        return None

    if path and defaultextension and not Path(path).suffix:
        path += defaultextension

    return path

SUBTITLE_EXTENSIONS = {".srt", ".ass", ".ssa", ".vtt", ".sup", ".sub", ".mks"}
VIDEO_EXTENSIONS = {
    ".h264",
    ".h265",
    ".hevc",
    ".avc",
    ".m1v",
    ".m2v",
    ".ivf",
}
VIDEO_CONTAINER_EXTENSIONS = {
    ".mkv",
    ".mk3d",
    ".mka",
    ".mks",
    ".webm",
    ".mp4",
    ".m4v",
    ".mov",
    ".qt",
    ".avi",
    ".wmv",
    ".asf",
    ".ts",
    ".m2ts",
    ".mts",
    ".m2t",
    ".mpg",
    ".mpeg",
    ".mpe",
    ".vob",
    ".flv",
    ".f4v",
    ".ogv",
    ".ogg",
    ".rm",
    ".rmvb",
    ".divx",
    ".xvid",
}
VIDEO_FILE_PATTERNS = " ".join(f"*{ext}" for ext in sorted(VIDEO_CONTAINER_EXTENSIONS))
MATROSKA_EXTRACT_EXTENSIONS = {".mkv", ".mk3d", ".mka", ".mks", ".webm"}
MPEGTS_EXTENSIONS = {".ts", ".m2ts", ".mts", ".m2t"}
WINDOWS_CONTEXT_MENU_VERB = "G-TMCEExtract"
WINDOWS_CONTEXT_MENU_LABEL = "Open with G-TMCE Extract"
WINDOWS_CONTEXT_MENU_EXTENSIONS = tuple(sorted(VIDEO_CONTAINER_EXTENSIONS))
LINUX_CONTEXT_MENU_FILE_NAME = "g-tmce-extract.desktop"
LINUX_EXTRACT_MIME_TYPES = (
    "video/*",
    "audio/matroska",
    "audio/x-matroska",
    "audio/ogg",
    "application/ogg",
    "application/x-matroska",
    "application/vnd.ms-asf",
    "application/vnd.rn-realmedia",
    # KDE's name for .ts when it goes by the extension alone (network folders
    # and other places where it does not read the file contents).
    "text/vnd.trolltech.linguist",
)
LINUX_KDE_SERVICE_MENU_DIRS = (
    ("kio", "servicemenus"),
    ("kservices5", "ServiceMenus"),
    ("kservices6", "ServiceMenus"),
)
AUDIO_EXTENSIONS = {
    ".aac",
    ".ac3",
    ".eac3",
    ".ec3",
    ".dts",
    ".dtshd",
    ".flac",
    ".m4a",
    ".mp2",
    ".mp3",
    ".ogg",
    ".opus",
    ".thd",
    ".truehd",
    ".wav",
}
AUDIO_FILE_PATTERNS = " ".join(f"*{ext}" for ext in sorted(AUDIO_EXTENSIONS))
TRACK_EXTENSIONS = VIDEO_EXTENSIONS | AUDIO_EXTENSIONS | SUBTITLE_EXTENSIONS
TRACK_FILE_PATTERNS = " ".join(f"*{ext}" for ext in sorted(TRACK_EXTENSIONS))
SUBTITLE_LANGUAGE_CHOICES = (
    "tr",
    "en",
    "de",
    "fr",
    "es",
    "it",
    "pt",
    "pt-br",
    "ru",
    "ar",
    "nl",
    "pl",
    "sv",
    "da",
    "no",
    "fi",
    "ja",
    "ko",
    "zh-cn",
    "zh-tw",
)
SUBTITLE_FILENAME_LANGUAGE_CODES = {
    "ar": "ara",
    "bg": "bul",
    "cs": "cze",
    "da": "dan",
    "de": "ger",
    "el": "gre",
    "en": "eng",
    "es": "spa",
    "fi": "fin",
    "fr": "fre",
    "he": "heb",
    "hi": "hin",
    "hr": "hrv",
    "hu": "hun",
    "it": "ita",
    "ja": "jpn",
    "ko": "kor",
    "nl": "dut",
    "no": "nor",
    "pl": "pol",
    "pt": "por",
    "pt-br": "por",
    "pt-pt": "por",
    "ro": "rum",
    "ru": "rus",
    "sk": "slo",
    "sv": "swe",
    "tr": "tur",
    "uk": "ukr",
    "zh": "chi",
    "zh-cn": "chi",
    "zh-tw": "chi",
}


def quote_windows_command_arg(value: Path | str) -> str:
    return '"' + str(value).replace('"', r'\"') + '"'


def windows_context_menu_launcher_path() -> Path | None:
    """Return the stable per-user EXE path used by Explorer context menus."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return None
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    base_dir = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base_dir / APP_NAME / f"{APP_NAME}.exe"


def files_have_same_sha256(first: Path, second: Path) -> bool:
    """Compare executable contents without trusting a versioned filename."""
    try:
        if first.stat().st_size != second.stat().st_size:
            return False
        first_hash = hashlib.sha256()
        second_hash = hashlib.sha256()
        with first.open("rb") as first_file, second.open("rb") as second_file:
            while True:
                first_chunk = first_file.read(1024 * 1024)
                second_chunk = second_file.read(1024 * 1024)
                if first_chunk != second_chunk:
                    return False
                if not first_chunk:
                    break
                first_hash.update(first_chunk)
                second_hash.update(second_chunk)
        return first_hash.digest() == second_hash.digest()
    except OSError:
        return False


def sync_stable_launcher(source: Path, destination: Path) -> Path:
    """Atomically update a stable launcher without exposing a partial file."""
    source = source.resolve()
    try:
        if source == destination.resolve():
            return destination
    except OSError:
        pass

    if destination.is_file() and files_have_same_sha256(source, destination):
        return destination

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{secrets.token_hex(8)}.tmp")
    try:
        shutil.copy2(source, temporary)
        # Explorer either sees the complete old launcher or the complete new
        # launcher; it can never see a partially copied EXE.
        os.replace(temporary, destination)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
    return destination


def sync_windows_context_menu_launcher() -> Path | None:
    """Atomically update the stable launcher from a newly opened release EXE."""
    destination = windows_context_menu_launcher_path()
    if destination is None:
        return None
    return sync_stable_launcher(Path(sys.executable), destination)


def windows_context_menu_executable() -> Path:
    """Prefer the stable launcher, preserving a working fallback on I/O errors."""
    source = Path(sys.executable).resolve()
    destination = windows_context_menu_launcher_path()
    if destination is None:
        return source
    try:
        return sync_windows_context_menu_launcher() or source
    except OSError:
        # If the stable copy is currently running, Windows may temporarily lock
        # it. Keep the existing stable target rather than reverting registry
        # entries to an older versioned release filename.
        return destination if destination.is_file() else source


def app_command_for_file_argument(executable: Path | None = None) -> str:
    if getattr(sys, "frozen", False):
        target = executable or windows_context_menu_executable()
        return f'{quote_windows_command_arg(target)} "%1"'
    return (
        f"{quote_windows_command_arg(Path(sys.executable).resolve())} "
        f'{quote_windows_command_arg(Path(__file__).resolve())} "%1"'
    )


def windows_context_menu_icon_value(executable: Path | None = None) -> str:
    if getattr(sys, "frozen", False):
        target = executable or windows_context_menu_executable()
        return f"{quote_windows_command_arg(target)},0"
    if LOGO_PATH.exists():
        return quote_windows_command_arg(LOGO_PATH)
    return f"{quote_windows_command_arg(Path(sys.executable).resolve())},0"


def notify_windows_file_association_changed() -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except (AttributeError, OSError):
        pass


def windows_context_menu_is_current(command: str, icon: str) -> bool:
    """Return whether every supported extension already points to the stable EXE."""
    if os.name != "nt":
        return False
    try:
        import winreg
    except ImportError:
        return False

    for extension in WINDOWS_CONTEXT_MENU_EXTENSIONS:
        menu_key_path = (
            fr"Software\Classes\SystemFileAssociations\{extension}"
            fr"\shell\{WINDOWS_CONTEXT_MENU_VERB}"
        )
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, menu_key_path) as menu_key:
                label, _ = winreg.QueryValueEx(menu_key, "MUIVerb")
                registered_icon, _ = winreg.QueryValueEx(menu_key, "Icon")
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, menu_key_path + r"\command") as command_key:
                registered_command, _ = winreg.QueryValueEx(command_key, "")
        except OSError:
            return False
        if (
            label != WINDOWS_CONTEXT_MENU_LABEL
            or registered_icon != icon
            or registered_command != command
        ):
            return False
    return True


def install_windows_context_menu() -> list[str]:
    if os.name != "nt":
        return []
    try:
        import winreg
    except ImportError as exc:
        return [str(exc)]

    executable = windows_context_menu_executable()
    command = app_command_for_file_argument(executable)
    icon = windows_context_menu_icon_value(executable)
    if windows_context_menu_is_current(command, icon):
        return []
    errors: list[str] = []
    for extension in WINDOWS_CONTEXT_MENU_EXTENSIONS:
        menu_key_path = (
            fr"Software\Classes\SystemFileAssociations\{extension}"
            fr"\shell\{WINDOWS_CONTEXT_MENU_VERB}"
        )
        command_key_path = menu_key_path + r"\command"
        try:
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER,
                menu_key_path,
                0,
                winreg.KEY_SET_VALUE,
            ) as menu_key:
                winreg.SetValueEx(menu_key, "", 0, winreg.REG_SZ, WINDOWS_CONTEXT_MENU_LABEL)
                winreg.SetValueEx(menu_key, "MUIVerb", 0, winreg.REG_SZ, WINDOWS_CONTEXT_MENU_LABEL)
                winreg.SetValueEx(menu_key, "Icon", 0, winreg.REG_SZ, icon)
                winreg.SetValueEx(menu_key, "MultiSelectModel", 0, winreg.REG_SZ, "Single")
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER,
                command_key_path,
                0,
                winreg.KEY_SET_VALUE,
            ) as command_key:
                winreg.SetValueEx(command_key, "", 0, winreg.REG_SZ, command)
        except OSError as exc:
            errors.append(f"{extension}: {exc}")

    if not errors:
        notify_windows_file_association_changed()
    return errors


def delete_windows_registry_tree(root: Any, key_path: str) -> None:
    import winreg

    try:
        with winreg.OpenKey(root, key_path, 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
            while True:
                try:
                    child_name = winreg.EnumKey(key, 0)
                except OSError:
                    break
                delete_windows_registry_tree(root, key_path + "\\" + child_name)
        winreg.DeleteKey(root, key_path)
    except FileNotFoundError:
        return


def uninstall_windows_context_menu() -> list[str]:
    if os.name != "nt":
        return []
    try:
        import winreg
    except ImportError as exc:
        return [str(exc)]

    errors: list[str] = []
    for extension in WINDOWS_CONTEXT_MENU_EXTENSIONS:
        menu_key_path = (
            fr"Software\Classes\SystemFileAssociations\{extension}"
            fr"\shell\{WINDOWS_CONTEXT_MENU_VERB}"
        )
        try:
            delete_windows_registry_tree(winreg.HKEY_CURRENT_USER, menu_key_path)
        except OSError as exc:
            errors.append(f"{extension}: {exc}")

    if not errors:
        notify_windows_file_association_changed()
    return errors


def current_appimage_path() -> Path | None:
    """Return the outer AppImage path when running from an AppImage."""
    raw_path = os.environ.get("APPIMAGE", "").strip()
    if not raw_path:
        return None
    path = Path(raw_path).expanduser()
    return path if path.is_file() else None


def linux_user_data_home() -> Path | None:
    if os.name != "posix":
        return None
    data_home = os.environ.get("XDG_DATA_HOME", "").strip()
    return Path(data_home).expanduser() if data_home else Path.home() / ".local" / "share"


def linux_context_menu_data_home() -> Path | None:
    if current_appimage_path() is None:
        return None
    return linux_user_data_home()


def linux_context_menu_launcher_path() -> Path | None:
    data_home = linux_context_menu_data_home()
    if data_home is None:
        return None
    return data_home / APP_ID / f"{APP_NAME}.AppImage"


def linux_context_menu_icon_path() -> Path | None:
    data_home = linux_context_menu_data_home()
    if data_home is None:
        return None
    return data_home / "icons" / "hicolor" / "256x256" / "apps" / f"{APP_ID}.png"


def linux_appimage_desktop_entry_path() -> Path | None:
    data_home = linux_context_menu_data_home()
    if data_home is None:
        return None
    return data_home / "applications" / f"{APP_ID}.desktop"


def linux_kde_service_menu_paths() -> tuple[Path, ...]:
    launcher = linux_context_menu_launcher_path()
    if launcher is None:
        return ()
    data_home = linux_context_menu_data_home()
    if data_home is None:
        return ()
    # A single definition avoids duplicate actions in installations which still
    # scan a legacy service-menu directory.  Plasma 6 uses KIO; Plasma 5 uses
    # kservices5.  Prefer the current KIO location when no cache builder is
    # discoverable (for example, before the first Plasma login).
    if shutil.which("kbuildsycoca6") is not None:
        directory = data_home / "kio" / "servicemenus"
    elif shutil.which("kbuildsycoca5") is not None:
        directory = data_home / "kservices5" / "ServiceMenus"
    else:
        directory = data_home / "kio" / "servicemenus"
    return (directory / LINUX_CONTEXT_MENU_FILE_NAME,)


def linux_appimage_managed_service_menu_paths() -> tuple[Path, ...]:
    """Return every possible user path used by prior AppImage integrations."""
    data_home = linux_user_data_home()
    if data_home is None:
        return ()
    return tuple(
        data_home.joinpath(*directory, LINUX_CONTEXT_MENU_FILE_NAME)
        for directory in LINUX_KDE_SERVICE_MENU_DIRS
    )


def is_system_linux_install() -> bool:
    """Identify the locations used by the package and install.sh installers."""
    if os.name != "posix" or current_appimage_path() is not None:
        return False
    app_dir = APP_DIR.resolve()
    return any(
        app_dir.is_relative_to(prefix)
        for prefix in (Path("/usr/lib/g-tmce"), Path("/opt/G-TMCE"))
    )


def quote_desktop_exec_arg(value: Path | str) -> str:
    """Quote an Exec argument according to the desktop-entry syntax."""
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def linux_kde_service_menu_contents(launcher: Path) -> str:
    executable = quote_desktop_exec_arg(launcher)
    # application/octet-stream is the parent of every regular file type in
    # KDE. Patterns= does not restrict service menus; use media MIME types.
    mime_types = ";".join(LINUX_EXTRACT_MIME_TYPES) + ";"
    return f"""[Desktop Entry]
Type=Service
Name=G-TMCE Extract
Name[tr]=G-TMCE Extract
Comment=Extract tracks, subtitles, chapters and attachments from media files
Comment[tr]=Medya dosyalarından parça, altyazı, chapter ve ek çıkar
ServiceTypes=KonqPopupMenu/Plugin
X-KDE-ServiceTypes=KonqPopupMenu/Plugin
X-KDE-Priority=TopLevel
MimeType={mime_types}
Icon=g-tmce
Actions=OpenGTMCEExtract;

[Desktop Action OpenGTMCEExtract]
Name=Open with G-TMCE Extract
Name[tr]=G-TMCE Extract ile Aç
Icon=g-tmce
Exec={executable} --extract %f
"""


def linux_appimage_desktop_entry_contents(launcher: Path) -> str:
    executable = quote_desktop_exec_arg(launcher)
    return f"""[Desktop Entry]
Type=Application
Version=1.0
Name={APP_NAME}
Name[tr]={APP_NAME}
Comment=Create and extract MKV media files
Comment[tr]=MKV medya dosyalarını oluştur ve çıkar
Exec={executable} --extract %f
Icon={APP_ID}
Terminal=false
StartupNotify=true
Categories=AudioVideo;Video;
MimeType=video/x-matroska;application/x-matroska;video/webm;video/mp2t;
Keywords=MKV;Matroska;Mux;Extract;Subtitle;
Keywords[tr]=MKV;Matroska;Birleştir;Çıkar;Altyazı;
"""


def write_authorized_linux_desktop_entry(path: Path, contents: str) -> bool:
    """Write a local desktop file and authorize it for KDE's safety checks."""
    try:
        current = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        current = ""
    changed = current != contents
    if changed:
        atomic_write_private_text(path, contents)
    # Local .desktop files are untrusted until their owner explicitly marks
    # them executable. Keep them private to the current user.
    if not path.stat().st_mode & stat.S_IXUSR:
        path.chmod(0o700)
        changed = True
    return changed


def refresh_linux_kde_service_menu_cache() -> None:
    for command in ("kbuildsycoca6", "kbuildsycoca5"):
        executable = shutil.which(command)
        if executable is None:
            continue
        try:
            subprocess.run(
                [executable, "--noincremental"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=20,
                env=system_gui_subprocess_env(),
            )
        except (OSError, subprocess.TimeoutExpired):
            continue


def install_linux_appimage_launcher() -> list[str]:
    """Refresh the stable AppImage and its application-menu entry on launch."""
    source = current_appimage_path()
    destination = linux_context_menu_launcher_path()
    app_launcher = linux_appimage_desktop_entry_path()
    if source is None or destination is None or app_launcher is None:
        return ["Linux application integration is available only from an AppImage."]
    try:
        sync_stable_launcher(source, destination)
        icon_destination = linux_context_menu_icon_path()
        icon_changed = False
        if icon_destination is not None and LOGO_PATH.is_file():
            icon_changed = not icon_destination.is_file() or not files_have_same_sha256(LOGO_PATH, icon_destination)
            if icon_changed:
                sync_stable_launcher(LOGO_PATH, icon_destination)
        app_launcher_changed = write_authorized_linux_desktop_entry(
            app_launcher,
            linux_appimage_desktop_entry_contents(destination),
        )
        if icon_changed or app_launcher_changed:
            refresh_linux_kde_service_menu_cache()
    except OSError as exc:
        return [str(exc)]
    return []


def install_linux_appimage_context_menu() -> list[str]:
    errors = install_linux_appimage_launcher()
    if errors:
        return errors
    try:
        destination = linux_context_menu_launcher_path()
        paths = linux_kde_service_menu_paths()
        if destination is None or not paths:
            return ["Linux right-click integration is available only from an AppImage."]
        service_menu = linux_kde_service_menu_contents(destination)
        menu_changed = False
        for path in paths:
            menu_changed = write_authorized_linux_desktop_entry(path, service_menu) or menu_changed
        if menu_changed:
            refresh_linux_kde_service_menu_cache()
    except OSError as exc:
        return [str(exc)]
    return []


def uninstall_linux_appimage_context_menu() -> list[str]:
    errors: list[str] = []
    service_menu_removed = False
    for path in linux_kde_service_menu_paths():
        try:
            service_menu_removed = service_menu_removed or path.exists()
            path.unlink(missing_ok=True)
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    if not errors and service_menu_removed:
        refresh_linux_kde_service_menu_cache()
    return errors


def remove_stale_appimage_service_menu_for_system_install() -> list[str]:
    """Let system/AUR service menus replace only our own stale AppImage entry."""
    if not is_system_linux_install():
        return []
    data_home = linux_user_data_home()
    if data_home is None:
        return []
    expected = linux_kde_service_menu_contents(data_home / APP_ID / f"{APP_NAME}.AppImage")
    # Exact old generated contents remain ours after tightening MIME matching.
    # Keep customized definitions, including user-level system-menu overrides.
    current_types = "MimeType=" + ";".join(LINUX_EXTRACT_MIME_TYPES) + ";"
    generated = {
        expected,
        expected.replace(current_types, "MimeType=application/octet-stream;video/*;"),
        expected.replace("text/vnd.trolltech.linguist;", ""),
    }
    errors: list[str] = []
    removed = False
    for path in linux_appimage_managed_service_menu_paths():
        try:
            if path.is_file() and path.read_text(encoding="utf-8") in generated:
                path.unlink()
                removed = True
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    if removed and not errors:
        refresh_linux_kde_service_menu_cache()
    return errors


def remove_stale_appimage_desktop_entry_for_system_install() -> list[str]:
    """Unshadow the system launcher only when the user entry is ours."""
    if not is_system_linux_install():
        return []
    data_home = linux_user_data_home()
    if data_home is None:
        return []
    path = data_home / "applications" / f"{APP_ID}.desktop"
    expected = linux_appimage_desktop_entry_contents(data_home / APP_ID / f"{APP_NAME}.AppImage")
    try:
        # Entries written before .ts support remain ours as well.
        generated = {expected, expected.replace("video/mp2t;", "")}
        if path.is_symlink() or not path.is_file() or path.read_text(encoding="utf-8") not in generated:
            return []
        path.unlink()
        refresh_linux_kde_service_menu_cache()
    except OSError as exc:
        return [f"{path}: {exc}"]
    return []


def context_menu_integration_supported() -> bool:
    return os.name == "nt" or current_appimage_path() is not None


def install_context_menu_integration() -> list[str]:
    if os.name == "nt":
        return install_windows_context_menu()
    if current_appimage_path() is not None:
        return install_linux_appimage_context_menu()
    return ["Right-click integration is available in the Windows EXE and Linux AppImage."]


def uninstall_context_menu_integration() -> list[str]:
    if os.name == "nt":
        return uninstall_windows_context_menu()
    if current_appimage_path() is not None:
        return uninstall_linux_appimage_context_menu()
    return []


def set_context_menu_enabled_preference(enabled: bool) -> None:
    """Persist the opt-in state shared by the checkbox and Windows CLI."""
    preferences = load_saved_preferences()
    preferences["context_menu_enabled"] = "true" if enabled else "false"
    save_saved_preferences(preferences)


def write_cli_line(message: str, *, error: bool = False) -> None:
    stream = sys.stderr if error else sys.stdout
    if stream is not None:
        print(message, file=stream)


def handle_windows_context_menu_cli(argv: list[str]) -> bool:
    options = {value.lower() for value in argv[1:] if value.startswith("--")}
    if "--install-context-menu" in options:
        errors = install_windows_context_menu()
        if errors:
            write_cli_line("Windows context menu could not be installed:", error=True)
            for error in errors:
                write_cli_line(f"- {error}", error=True)
        else:
            set_context_menu_enabled_preference(True)
            write_cli_line("Windows context menu installed.")
        return True
    if "--uninstall-context-menu" in options:
        errors = uninstall_windows_context_menu()
        if errors:
            write_cli_line("Windows context menu could not be removed:", error=True)
            for error in errors:
                write_cli_line(f"- {error}", error=True)
        else:
            set_context_menu_enabled_preference(False)
            write_cli_line("Windows context menu removed.")
        return True
    return False


def is_supported_extract_source_path(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in VIDEO_CONTAINER_EXTENSIONS


STANDARD_ATTACHMENT_NAMES = (
    "cover.jpg",
    "small_cover.jpg",
    "cover_land.jpg",
    "small_cover_land.jpg",
    "logo.png",
)
ARTWORK_TARGET_NAME_ALIASES = {
    "cover.jpg": "cover.jpg",
    "cover.jpeg": "cover.jpg",
    "small_cover.jpg": "small_cover.jpg",
    "small_cover.jpeg": "small_cover.jpg",
    "cover_land.jpg": "cover_land.jpg",
    "cover_land.jpeg": "cover_land.jpg",
    "small_cover_land.jpg": "small_cover_land.jpg",
    "small_cover_land.jpeg": "small_cover_land.jpg",
    "logo.png": "logo.png",
}
MUX_METADATA_FILE_PATTERNS = (
    "chapters.txt tags.xml "
    "cover.jpg cover.jpeg small_cover.jpg small_cover.jpeg "
    "cover_land.jpg cover_land.jpeg small_cover_land.jpg small_cover_land.jpeg logo.png"
)
MUX_ADD_FILE_PATTERNS = f"{TRACK_FILE_PATTERNS} {MUX_METADATA_FILE_PATTERNS}"
NORMAL_COVER_SMALLEST_SIDE = 600
SMALL_COVER_SMALLEST_SIDE = 120
TMDB_LOGO_CANVAS_SIZE = (800, 320)
TMDB_LOGO_CONTENT_SIZE = (760, 280)
TMDB_LOGO_MAX_BYTES = 512 * 1024
FONT_ATTACHMENT_EXTENSIONS = {".ttf", ".otf", ".ttc", ".otc", ".woff", ".woff2"}
IMAGE_ATTACHMENT_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
MUX_UNKNOWN_LANGUAGE = "und"
DEFAULT_OUTPUT_NAME = "output.mkv"
RELEASE_STOP_TOKENS = {
    "2160p",
    "1080p",
    "720p",
    "576p",
    "480p",
    "web",
    "webdl",
    "web-dl",
    "webrip",
    "bluray",
    "bdrip",
    "brrip",
    "hdtv",
    "hdrip",
    "remux",
    "proper",
    "repack",
    "hdr",
    "dv",
    "ddp",
    "ddp5",
    "dts",
    "atmos",
    "x264",
    "x265",
    "h264",
    "h265",
    "hevc",
    "avc",
}
SUBTITLE_DESCRIPTOR_TOKENS = {
    "cc",
    "caption",
    "captions",
    "closed",
    "force",
    "forced",
    "forc",
    "hearing",
    "impaired",
    "sdh",
}
LANG_ALIASES = {
    "eng": "en",
    "en": "en",
    "english": "en",
    "tur": "tr",
    "tr": "tr",
    "turkish": "tr",
    "deu": "de",
    "ger": "de",
    "de": "de",
    "german": "de",
    "fre": "fr",
    "fra": "fr",
    "fr": "fr",
    "french": "fr",
    "spa": "es",
    "es": "es",
    "spanish": "es",
    "ita": "it",
    "it": "it",
    "italian": "it",
    "jpn": "ja",
    "ja": "ja",
    "japanese": "ja",
    "kor": "ko",
    "ko": "ko",
    "korean": "ko",
    "por": "pt",
    "pt": "pt",
    "portuguese": "pt",
    "rus": "ru",
    "ru": "ru",
    "russian": "ru",
    "zho": "zh",
    "chi": "zh",
    "zh": "zh",
    "chinese": "zh",
    "ara": "ar",
    "ar": "ar",
    "arabic": "ar",
    "hin": "hi",
    "hi": "hi",
    "hindi": "hi",
    "nld": "nl",
    "dut": "nl",
    "nl": "nl",
    "dutch": "nl",
    "pol": "pl",
    "pl": "pl",
    "polish": "pl",
    "swe": "sv",
    "sv": "sv",
    "swedish": "sv",
    "nor": "no",
    "no": "no",
    "norwegian": "no",
    "dan": "da",
    "da": "da",
    "danish": "da",
    "fin": "fi",
    "fi": "fi",
    "finnish": "fi",
    "ces": "cs",
    "cze": "cs",
    "cs": "cs",
    "czech": "cs",
    "slk": "sk",
    "slo": "sk",
    "sk": "sk",
    "slovak": "sk",
    "hun": "hu",
    "hu": "hu",
    "hungarian": "hu",
    "ron": "ro",
    "rum": "ro",
    "ro": "ro",
    "romanian": "ro",
    "bul": "bg",
    "bg": "bg",
    "bulgarian": "bg",
    "hrv": "hr",
    "hr": "hr",
    "croatian": "hr",
    "srp": "sr",
    "sr": "sr",
    "serbian": "sr",
    "ukr": "uk",
    "uk": "uk",
    "ukrainian": "uk",
    "ell": "el",
    "gre": "el",
    "el": "el",
    "greek": "el",
    "heb": "he",
    "he": "he",
    "hebrew": "he",
    "vie": "vi",
    "vi": "vi",
    "vietnamese": "vi",
    "tha": "th",
    "th": "th",
    "thai": "th",
    "ind": "id",
    "id": "id",
    "indonesian": "id",
    "msa": "ms",
    "may": "ms",
    "ms": "ms",
    "malay": "ms",
    "fas": "fa",
    "per": "fa",
    "fa": "fa",
    "persian": "fa",
    "farsi": "fa",
    "cat": "ca",
    "ca": "ca",
    "catalan": "ca",
    "lat": "la",
    "la": "la",
    "latin": "la",
    "lit": "lt",
    "lt": "lt",
    "lithuanian": "lt",
    "lav": "lv",
    "lv": "lv",
    "latvian": "lv",
    "est": "et",
    "et": "et",
    "estonian": "et",
    "slv": "sl",
    "sl": "sl",
    "slovenian": "sl",
    "bos": "bs",
    "bs": "bs",
    "bosnian": "bs",
    "mkd": "mk",
    "mk": "mk",
    "macedonian": "mk",
    "alb": "sq",
    "sqi": "sq",
    "sq": "sq",
    "albanian": "sq",
    "bel": "be",
    "be": "be",
    "belarusian": "be",
    "aze": "az",
    "az": "az",
    "azerbaijani": "az",
    "kaz": "kk",
    "kk": "kk",
    "kazakh": "kk",
    "uzb": "uz",
    "uz": "uz",
    "uzbek": "uz",
    "geo": "ka",
    "kat": "ka",
    "ka": "ka",
    "georgian": "ka",
    "arm": "hy",
    "hye": "hy",
    "hy": "hy",
    "armenian": "hy",
    "isl": "is",
    "is": "is",
    "icelandic": "is",
    "gle": "ga",
    "ga": "ga",
    "irish": "ga",
    "wel": "cy",
    "cym": "cy",
    "cy": "cy",
    "welsh": "cy",
    "mlt": "mt",
    "mt": "mt",
    "maltese": "mt",
    "afr": "af",
    "af": "af",
    "afrikaans": "af",
    "swa": "sw",
    "sw": "sw",
    "swahili": "sw",
    "amh": "am",
    "am": "am",
    "amharic": "am",
    "hau": "ha",
    "ha": "ha",
    "hausa": "ha",
    "yor": "yo",
    "yo": "yo",
    "yoruba": "yo",
    "ibo": "ig",
    "ig": "ig",
    "igbo": "ig",
    "zul": "zu",
    "zu": "zu",
    "zulu": "zu",
    "xho": "xh",
    "xh": "xh",
    "xhosa": "xh",
    "som": "so",
    "so": "so",
    "somali": "so",
    "ben": "bn",
    "bn": "bn",
    "bengali": "bn",
    "tam": "ta",
    "ta": "ta",
    "tamil": "ta",
    "tel": "te",
    "te": "te",
    "telugu": "te",
    "mar": "mr",
    "mr": "mr",
    "marathi": "mr",
    "guj": "gu",
    "gu": "gu",
    "gujarati": "gu",
    "pan": "pa",
    "pa": "pa",
    "punjabi": "pa",
    "mal": "ml",
    "ml": "ml",
    "malayalam": "ml",
    "kan": "kn",
    "kn": "kn",
    "kannada": "kn",
    "sin": "si",
    "si": "si",
    "sinhala": "si",
    "nep": "ne",
    "ne": "ne",
    "nepali": "ne",
    "khm": "km",
    "km": "km",
    "khmer": "km",
    "mya": "my",
    "bur": "my",
    "my": "my",
    "burmese": "my",
    "lao": "lo",
    "lo": "lo",
    "lao": "lo",
    "mon": "mn",
    "mn": "mn",
    "mongolian": "mn",
    "tib": "bo",
    "bod": "bo",
    "bo": "bo",
    "tibetan": "bo",
    "urd": "ur",
    "ur": "ur",
    "urdu": "ur",
    "pus": "ps",
    "ps": "ps",
    "pashto": "ps",
    "kur": "ku",
    "ku": "ku",
    "kurdish": "ku",
    "hat": "ht",
    "ht": "ht",
    "haitian": "ht",
    "haitiancreole": "ht",
    "epo": "eo",
    "eo": "eo",
    "esperanto": "eo",
    "jav": "jv",
    "jv": "jv",
    "javanese": "jv",
    "sun": "su",
    "su": "su",
    "sundanese": "su",
    "ceb": "ceb",
    "cebuano": "ceb",
    "tgl": "tl",
    "fil": "tl",
    "tl": "tl",
    "filipino": "tl",
    "tagalog": "tl",
    "mri": "mi",
    "mi": "mi",
    "maori": "mi",
    "haw": "haw",
    "hawaiian": "haw",
    "smo": "sm",
    "sm": "sm",
    "samoan": "sm",
    "fij": "fj",
    "fj": "fj",
    "fijian": "fj",
    "baq": "eu",
    "eu": "eu",
    "basque": "eu",
    "glg": "gl",
    "gl": "gl",
    "galician": "gl",
    "nob": "no",
    "nb": "no",
    "bokmal": "no",
    "norwegianbokmal": "no",
}

AUDIO_SPEED_FACTORS = {
    "auto": 1.0,
    "23976_24000": 24000 / 23976,
    "24000_23976": 23976 / 24000,
    "24000_25000": 25000 / 24000,
    "23976_25000": 25000 / 23976,
    "25000_23976": 23976 / 25000,
    "25000_24000": 24000 / 25000,
    "30000_23976": 23976 / 30000,
    "30000_24000": 24000 / 30000,
    "30000_25000": 25000 / 30000,
}

class UserVisibleError(RuntimeError):
    """An expected problem that should be shown without a traceback."""


class OpenSubtitlesRequestError(UserVisibleError):
    def __init__(self, code: int | str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(ui_text("error_subtitle_request_failed", code=code, message=message))


class OperationCancelled(UserVisibleError):
    """Raised when the user cancels the current background operation."""


@dataclass
class TrackItem:
    entry: dict[str, Any]
    path: Path
    template_index: int | None
    file_id: int = 0
    is_extra: bool = False
    append_paths: tuple[Path, ...] = ()

    @property
    def track(self) -> dict[str, Any]:
        return self.entry["tracks"]["0"]

    @property
    def object_id(self) -> int | None:
        value = self.track.get("objectID")
        return int(value) if isinstance(value, int) else None


@dataclass(frozen=True)
class AdditionalMuxTrack:
    path: Path
    language: str
    delay: str = ""
    append_paths: tuple[Path, ...] = ()


@dataclass(frozen=True)
class AdditionalMuxAsset:
    path: Path
    kind: str
    target_name: str


@dataclass
class MuxTrackWindowRow:
    key: str
    path: Path
    kind: str
    language: str
    delay: str = ""
    delay_supported: bool = False
    append_paths: tuple[Path, ...] = ()
    append_overridden: bool = False
    asset_kind: str = ""
    target_name: str = ""
    manual: bool = False
    included: bool = True
    source_start_ms: Decimal | None = None
    source_codec_delay_ns: int = 0


@dataclass
class AppSettings:
    template_path: Path | None
    media_dir: Path
    output_path: Path
    output_name_extra: str
    output_name_year: bool
    api_key: str
    tmdb_id: str
    media_type: str
    image_language: str
    tag_language: str
    mkv_title: str
    video_fps: str
    audio_language_order: str
    subtitle_language_order: str
    include_extra_subtitles: bool
    download_before_mux: bool
    auto_chapters: bool
    chapter_interval_minutes: str
    chapter_name: str
    chapter_start_number: str
    chapter_end_minutes: str
    # Chosen by hand in the TMDB search window; wins over names on disk.
    episode_ref: EpisodeRef | None = None


@dataclass(frozen=True)
class EpisodeRef:
    season: int
    episode: int


@dataclass(frozen=True)
class BatchEpisodeTask:
    source: Path
    extract_dir: Path
    episode_ref: EpisodeRef


@dataclass(frozen=True)
class SubtitleSearchTarget:
    media_dir: Path
    query: str
    output_stem: str
    media_type: str
    tmdb_id: str = ""
    imdb_id: str = ""
    year: str = ""
    episode_ref: EpisodeRef | None = None
    source_name: str = ""


@dataclass(frozen=True)
class SubtitleResult:
    key: str
    target_index: int
    subtitle_id: str
    file_id: int
    language: str
    release: str
    file_name: str
    fps: str
    downloads: int
    forced: bool
    hearing_impaired: bool
    from_trusted: bool
    machine_translated: bool
    ai_translated: bool
    url: str


@dataclass(frozen=True)
class SubtitleLookupMetadata:
    query: str = ""
    tmdb_id: str = ""
    imdb_id: str = ""
    year: str = ""


@dataclass
class ChapterOptions:
    enabled: bool
    interval_minutes: str
    name: str
    start_number: str
    end_minutes: str


@dataclass
class ExtractItem:
    key: str
    kind: str
    item_id: int | None
    label: str
    output_name: str
    selected: bool = True
    language: str = ""
    language_override: str = ""
    extension: str = ""
    track_type: str = ""
    name_prefix_parts: tuple[str, ...] = ()
    name_suffix_parts: tuple[str, ...] = ()
    codec_delay_ns: int = 0
    source_fps: str = ""
    source_default_duration_ns: int = 0
    codec: str = ""


@dataclass
class AudioAdjustTask:
    path: Path
    delta_seconds: float
    codec: str
    bitrate: str
    sample_rate: str
    channel_layout: str
    volume_multiplier: float = 1.0
    speed_factor: float = 1.0
    original_codec: str = ""
    original_bitrate: str = ""
    original_sample_rate: str = ""
    original_channel_layout: str = ""


SUPPORTED_AUDIO_ENCODERS = {"ac3", "eac3", "aac", "dts", "mp3", "wav", "ogg", "flac", "opus"}
FFMPEG_AUDIO_ENCODERS = {
    "ac3": "ac3",
    "eac3": "eac3",
    "aac": "aac",
    "dts": "dts",
    "mp3": "libmp3lame",
    "wav": "pcm_s16le",
    "ogg": "libvorbis",
    "flac": "flac",
    "opus": "libopus",
}
# Encoder-valid choices offered by the Ses Ayarla dialog.  Lossless/PCM codecs
# have no bitrate control, so their list is empty and the bitrate is ignored.
AUDIO_CODECS_WITHOUT_BITRATE = {"wav", "flac"}
AUDIO_CODEC_BITRATES: dict[str, tuple[int, ...]] = {
    "ac3": (96, 128, 160, 192, 224, 256, 320, 384, 448, 512, 576, 640),
    "eac3": (96, 128, 192, 224, 256, 320, 384, 448, 512, 576, 640, 768, 1024, 1536),
    "aac": (64, 96, 128, 160, 192, 224, 256, 320, 384, 448, 512),
    "dts": (768, 960, 1152, 1344, 1536),
    "mp3": (32, 48, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
    "ogg": (64, 96, 112, 128, 160, 192, 224, 256, 320, 384, 448, 500),
    "opus": (32, 48, 64, 96, 128, 160, 192, 256, 320, 384, 448, 510),
    "wav": (),
    "flac": (),
}
AUDIO_CODEC_DEFAULT_BITRATES = {
    "ac3": 448, "eac3": 640, "aac": 256, "dts": 1536, "mp3": 320, "ogg": 256, "opus": 192,
}
AUDIO_CODEC_SAMPLE_RATES: dict[str, tuple[int, ...]] = {
    "ac3": (32000, 44100, 48000),
    "eac3": (32000, 44100, 48000),
    "aac": (8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000, 64000, 88200, 96000),
    "dts": (8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000),
    "mp3": (8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000),
    "ogg": (8000, 11025, 16000, 22050, 24000, 32000, 44100, 48000, 88200, 96000),
    "opus": (8000, 12000, 16000, 24000, 48000),
    "wav": (8000, 11025, 16000, 22050, 32000, 44100, 48000, 88200, 96000, 176400, 192000),
    "flac": (8000, 11025, 16000, 22050, 32000, 44100, 48000, 88200, 96000, 176400, 192000),
}
AUDIO_DEFAULT_SAMPLE_RATE = 48000
AUDIO_OUTPUT_SUFFIXES = {
    "ac3": ".ac3",
    "eac3": ".eac3",
    "aac": ".aac",
    "dts": ".dts",
    "mp3": ".mp3",
    "wav": ".wav",
    "ogg": ".ogg",
    "flac": ".flac",
    "opus": ".opus",
}

THIRD_PARTY_TOOL_GROUPS = {
    "mkvmerge": "mkvtoolnix",
    "mkvextract": "mkvtoolnix",
    "mkvpropedit": "mkvtoolnix",
    "ffmpeg": "ffmpeg",
    "ffprobe": "ffmpeg",
}
THIRD_PARTY_GROUP_TOOLS = {
    "mkvtoolnix": ("mkvmerge", "mkvextract", "mkvpropedit"),
    "ffmpeg": ("ffmpeg", "ffprobe"),
}
THIRD_PARTY_EXECUTABLE_NAMES = {
    "mkvmerge": "mkvmerge.exe" if os.name == "nt" else "mkvmerge",
    "mkvextract": "mkvextract.exe" if os.name == "nt" else "mkvextract",
    "mkvpropedit": "mkvpropedit.exe" if os.name == "nt" else "mkvpropedit",
    "ffmpeg": "ffmpeg.exe" if os.name == "nt" else "ffmpeg",
    "ffprobe": "ffprobe.exe" if os.name == "nt" else "ffprobe",
}
THIRD_PARTY_READY_GROUPS: set[str] = set()
THIRD_PARTY_LOCK = threading.Lock()


def platform_arch() -> str:
    return platform.machine().lower()


def platform_name() -> str:
    return platform.system().lower()


def version_key(value: str) -> tuple[int, ...]:
    parts = [int(part) for part in re.findall(r"\d+", value)]
    return tuple(parts + [0] * (4 - len(parts)))


def host_matches(hostname: str, allowed_hosts: set[str] | frozenset[str], allowed_suffixes: tuple[str, ...] = ()) -> bool:
    host = str(hostname or "").strip().lower().rstrip(".")
    if not host:
        return False
    if host in allowed_hosts:
        return True
    return any(host.endswith(suffix) and host != suffix.lstrip(".") for suffix in allowed_suffixes)


def validate_https_url(
    url: str,
    *,
    allowed_hosts: set[str] | frozenset[str],
    allowed_suffixes: tuple[str, ...] = (),
) -> str:
    value = str(url or "").strip()
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme.lower() != "https":
        raise ValueError("only HTTPS URLs are allowed")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("credentials in URLs are not allowed")
    if parsed.port not in (None, 443):
        raise ValueError("non-standard HTTPS ports are not allowed")
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not host_matches(hostname, allowed_hosts, allowed_suffixes):
        raise ValueError(f"untrusted HTTPS host: {hostname or '<missing>'}")
    return value


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_hosts: set[str] | frozenset[str], allowed_suffixes: tuple[str, ...] = ()) -> None:
        super().__init__()
        self.allowed_hosts = allowed_hosts
        self.allowed_suffixes = allowed_suffixes

    def redirect_request(self, req: urllib.request.Request, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> urllib.request.Request | None:
        validate_https_url(
            newurl,
            allowed_hosts=self.allowed_hosts,
            allowed_suffixes=self.allowed_suffixes,
        )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def trusted_ssl_context() -> ssl.SSLContext:
    """Return a portable TLS context backed by certifi's Mozilla CA bundle.

    PyInstaller-built AppImages can otherwise inherit the build machine's
    OpenSSL default CA path (for example Debian's /etc/ssl/certs layout),
    which may not exist on the user's distribution.  Using the bundled
    certifi store keeps certificate verification enabled while making HTTPS
    behavior consistent across source, Windows, and AppImage builds.
    """
    ca_bundle = Path(certifi.where()).resolve()
    if not ca_bundle.is_file():
        raise RuntimeError(f"trusted CA bundle is missing: {ca_bundle}")
    return ssl.create_default_context(cafile=os.fspath(ca_bundle))


def safe_urlopen(
    request: urllib.request.Request | str,
    *,
    timeout: int,
    allowed_hosts: set[str] | frozenset[str],
    allowed_suffixes: tuple[str, ...] = (),
) -> Any:
    url = request.full_url if isinstance(request, urllib.request.Request) else str(request)
    validate_https_url(url, allowed_hosts=allowed_hosts, allowed_suffixes=allowed_suffixes)
    opener = urllib.request.build_opener(
        SafeRedirectHandler(allowed_hosts, allowed_suffixes),
        urllib.request.HTTPSHandler(context=trusted_ssl_context()),
    )
    return opener.open(request, timeout=timeout)


def read_response_limited(response: Any, max_bytes: int) -> bytes:
    length_header = response.headers.get("Content-Length") if getattr(response, "headers", None) else None
    if length_header:
        try:
            if int(length_header) > max_bytes:
                raise ValueError("response exceeds maximum allowed size")
        except ValueError as exc:
            if str(exc) == "response exceeds maximum allowed size":
                raise
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = response.read(min(1024 * 1024, max_bytes - total + 1))
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ValueError("response exceeds maximum allowed size")
        chunks.append(chunk)
    return b"".join(chunks)


def third_party_request(url: str, accept: str = "*/*") -> urllib.request.Request:
    validate_https_url(url, allowed_hosts=THIRD_PARTY_ALLOWED_HOSTS)
    return urllib.request.Request(
        url,
        headers={
            "Accept": accept,
            "User-Agent": THIRD_PARTY_USER_AGENT,
        },
    )


def open_third_party_request(request: urllib.request.Request, timeout: int) -> Any:
    return safe_urlopen(
        request,
        timeout=timeout,
        allowed_hosts=THIRD_PARTY_ALLOWED_HOSTS,
    )


def read_third_party_text(url: str) -> str:
    with open_third_party_request(third_party_request(url), 45) as response:
        return read_response_limited(response, MAX_JSON_RESPONSE_BYTES).decode("utf-8", errors="replace")


def read_third_party_json(url: str) -> dict[str, Any]:
    with open_third_party_request(
        third_party_request(url, "application/vnd.github+json"),
        45,
    ) as response:
        payload = read_response_limited(response, MAX_JSON_RESPONSE_BYTES).decode("utf-8", errors="replace")
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise ValueError("JSON response is not an object")
    return value


def app_version_numbers(value: str) -> tuple[int, ...] | None:
    match = re.search(r"\d+(?:[._-]\d+)*", str(value or ""))
    if not match:
        return None
    parts = tuple(int(part) for part in re.findall(r"\d+", match.group(0)))
    return parts or None


def padded_version_numbers(parts: tuple[int, ...]) -> tuple[int, ...]:
    size = max(4, len(parts))
    return parts + (0,) * (size - len(parts))


def app_version_is_newer(latest_version: str, current_version: str) -> bool | None:
    latest = app_version_numbers(latest_version)
    current = app_version_numbers(current_version)
    if latest is None or current is None:
        return None
    return padded_version_numbers(latest) > padded_version_numbers(current)


def parse_github_datetime(value: str) -> datetime | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def app_build_datetime() -> datetime | None:
    path = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve()
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
    except OSError:
        return None


def latest_app_release() -> dict[str, str]:
    release = read_third_party_json(APP_RELEASE_API_URL)
    version = str(release.get("tag_name") or "").strip()
    if not version:
        raise ValueError("release tag is missing")
    return {
        "version": version,
        "url": str(release.get("html_url") or APP_LATEST_RELEASE_URL),
        "published_at": str(release.get("published_at") or release.get("created_at") or ""),
    }


def app_release_is_newer(release: dict[str, str]) -> bool:
    version_result = app_version_is_newer(str(release.get("version") or ""), APP_VERSION)
    if version_result is not None:
        return version_result

    published_at = parse_github_datetime(str(release.get("published_at") or ""))
    built_at = app_build_datetime()
    if published_at is None or built_at is None:
        return False
    # Unversioned packaged builds are usually created before the GitHub release is published.
    return published_at > built_at + timedelta(hours=24)


def error_reason(exc: BaseException) -> str:
    reason = getattr(exc, "reason", None)
    if reason:
        return str(reason)
    return str(exc) or exc.__class__.__name__


def third_party_platform_label() -> tuple[str, str]:
    return platform_name(), platform_arch()


def unsupported_third_party(name: str) -> UserVisibleError:
    system, arch = third_party_platform_label()
    return UserVisibleError(
        ui_text("error_third_party_platform", name=name, platform=system, arch=arch)
    )


def latest_mkvtoolnix_release() -> dict[str, str]:
    system = platform_name()
    arch = platform_arch()

    if system == "linux":
        if arch not in {"x86_64", "amd64"}:
            raise unsupported_third_party("MKVToolNix")

        try:
            html = read_third_party_text(MKVTOOLNIX_APPIMAGE_INDEX_URL)
        except (OSError, urllib.error.URLError, TimeoutError) as exc:
            raise UserVisibleError(
                ui_text("error_third_party_latest_failed", name="MKVToolNix", reason=error_reason(exc))
            ) from exc

        releases: dict[str, str] = {}
        pattern = r"(MKVToolNix_GUI-([0-9]+(?:\.[0-9]+){1,2})-x86_64\.AppImage)(?!\.zsync)"
        for filename, version in re.findall(pattern, html):
            releases[version] = filename
        if not releases:
            raise UserVisibleError(
                ui_text(
                    "error_third_party_latest_failed",
                    name="MKVToolNix",
                    reason="no AppImage asset found",
                )
            )

        version = max(releases, key=version_key)
        filename = releases[version]
        return {
            "version": version,
            "asset_name": filename,
            "download_url": urllib.parse.urljoin(MKVTOOLNIX_APPIMAGE_INDEX_URL, filename),
        }

    if system == "windows":
        if arch not in {"x86_64", "amd64", "amd6464"}:
            raise unsupported_third_party("MKVToolNix")

        try:
            html = read_third_party_text(MKVTOOLNIX_DOWNLOADS_URL)
        except (OSError, urllib.error.URLError, TimeoutError) as exc:
            raise UserVisibleError(
                ui_text("error_third_party_latest_failed", name="MKVToolNix", reason=error_reason(exc))
            ) from exc

        version_match = re.search(r"current version\s+v?([0-9]+(?:\.[0-9]+){1,2})", html, re.IGNORECASE)
        if not version_match:
            version_match = re.search(r"/windows/releases/([0-9]+(?:\.[0-9]+){1,2})/", html, re.IGNORECASE)
        if not version_match:
            raise UserVisibleError(
                ui_text(
                    "error_third_party_latest_failed",
                    name="MKVToolNix",
                    reason="no Windows release version found",
                )
            )

        version = version_match.group(1)
        filename = f"mkvtoolnix-64-bit-{version}.zip"
        return {
            "version": version,
            "asset_name": filename,
            "download_url": f"https://mkvtoolnix.download/windows/releases/{version}/{filename}",
        }

    raise unsupported_third_party("MKVToolNix")

def ffmpeg_asset_name() -> str:
    system = platform_name()
    arch = platform_arch()

    if system == "windows":
        if arch in {"x86_64", "amd64", "amd6464"}:
            return "ffmpeg-master-latest-win64-gpl.zip"
        raise unsupported_third_party("FFmpeg")

    if system == "linux":
        if arch in {"x86_64", "amd64"}:
            return "ffmpeg-master-latest-linux64-gpl.tar.xz"
        if arch in {"aarch64", "arm64"}:
            return "ffmpeg-master-latest-linuxarm64-gpl.tar.xz"
        raise unsupported_third_party("FFmpeg")

    raise unsupported_third_party("FFmpeg")

def latest_ffmpeg_release() -> dict[str, str]:
    asset_name = ffmpeg_asset_name()
    try:
        release = read_third_party_json(FFMPEG_RELEASE_API_URL)
    except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        raise UserVisibleError(
            ui_text("error_third_party_latest_failed", name="FFmpeg", reason=error_reason(exc))
        ) from exc

    assets = release.get("assets") or []
    if not isinstance(assets, list):
        assets = []
    asset = next(
        (
            item
            for item in assets
            if isinstance(item, dict) and item.get("name") == asset_name
        ),
        None,
    )
    if asset is None:
        raise UserVisibleError(
            ui_text(
                "error_third_party_latest_failed",
                name="FFmpeg",
                reason=f"{asset_name} asset not found",
            )
        )

    download_url = str(asset.get("browser_download_url") or "")
    if not download_url:
        raise UserVisibleError(
            ui_text(
                "error_third_party_latest_failed",
                name="FFmpeg",
                reason=f"{asset_name} download URL missing",
            )
        )
    version = str(
        asset.get("updated_at")
        or release.get("published_at")
        or release.get("tag_name")
        or asset_name
    )
    tag = str(release.get("tag_name") or "latest")
    return {
        "version": f"{tag}@{version}",
        "asset_name": asset_name,
        "download_url": download_url,
        "digest": str(asset.get("digest") or ""),
    }


def load_third_party_state() -> dict[str, Any]:
    try:
        payload = json.loads(THIRD_PARTY_STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def save_third_party_state(state: dict[str, Any]) -> None:
    atomic_write_private_text(
        THIRD_PARTY_STATE_PATH,
        json.dumps(state, indent=2, sort_keys=True) + "\n",
    )


def assert_third_party_child(path: Path) -> None:
    root = THIRD_PARTY_DIR.resolve()
    target = path.resolve()
    if target == root or root not in target.parents:
        raise RuntimeError(f"Refusing to modify path outside 3rdParty: {path}")


def remove_path(path: Path) -> None:
    if not path.exists() and not path.is_symlink():
        return
    assert_third_party_child(path)
    if path.is_symlink() or path.is_file():
        path.unlink()
    else:
        shutil.rmtree(path)


def make_fresh_directory(path: Path) -> None:
    remove_path(path)
    path.mkdir(parents=True, exist_ok=True)


def mark_executable(path: Path) -> None:
    if os.name == "nt":
        return
    path.chmod(path.stat().st_mode | 0o755)


def verify_sha256(path: Path, digest: str) -> None:
    if not digest.startswith("sha256:"):
        return
    expected = digest.removeprefix("sha256:").strip().lower()
    if not expected:
        return
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    actual = hasher.hexdigest()
    if actual != expected:
        raise ValueError(f"sha256 mismatch for {path.name}")


def download_third_party_file(name: str, url: str, filename: str, digest: str = "") -> Path:
    THIRD_PARTY_DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    destination = THIRD_PARTY_DOWNLOADS_DIR / filename
    temporary = destination.with_name(f"{destination.name}.download")
    remove_path(temporary)
    try:
        with open_third_party_request(third_party_request(url), 300) as response:
            length_header = response.headers.get("Content-Length")
            if length_header and int(length_header) > MAX_THIRD_PARTY_DOWNLOAD_BYTES:
                raise ValueError("download exceeds maximum allowed size")
            total = 0
            with temporary.open("xb") as handle:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_THIRD_PARTY_DOWNLOAD_BYTES:
                        raise ValueError("download exceeds maximum allowed size")
                    handle.write(chunk)
        verify_sha256(temporary, digest)
        temporary.replace(destination)
        return destination
    except (OSError, urllib.error.URLError, TimeoutError, ValueError) as exc:
        remove_path(temporary)
        raise UserVisibleError(
            ui_text("error_third_party_download_failed", name=name, reason=error_reason(exc))
        ) from exc


def install_third_party_tool(tool_name: str, source: Path) -> None:
    THIRD_PARTY_BIN_DIR.mkdir(parents=True, exist_ok=True)
    destination = THIRD_PARTY_BIN_DIR / THIRD_PARTY_EXECUTABLE_NAMES.get(tool_name, tool_name)
    temporary = destination.with_name(f".{tool_name}.new")
    remove_path(temporary)
    try:
        os.link(source, temporary)
    except OSError:
        shutil.copy2(source, temporary)
    mark_executable(temporary)
    remove_path(destination)
    temporary.rename(destination)


def mkvtoolnix_appdir_ready() -> bool:
    return (
        (THIRD_PARTY_MKVTOOLNIX_APPDIR / "AppRun").is_file()
        and os.access(THIRD_PARTY_MKVTOOLNIX_APPDIR / "AppRun", os.X_OK)
        and all(
            (THIRD_PARTY_MKVTOOLNIX_APPDIR / "usr" / "bin" / tool_name).is_file()
            for tool_name in THIRD_PARTY_GROUP_TOOLS["mkvtoolnix"]
        )
    )


def install_mkvtoolnix_wrapper(tool_name: str) -> None:
    THIRD_PARTY_BIN_DIR.mkdir(parents=True, exist_ok=True)
    destination = THIRD_PARTY_BIN_DIR / tool_name
    temporary = destination.with_name(f".{tool_name}.new")
    content = (
        "#!/bin/sh\n"
        "SCRIPT_DIR=$(CDPATH= cd -- \"$(dirname -- \"$0\")\" && pwd) || exit 127\n"
        "APPDIR=\"$SCRIPT_DIR/mkvtoolnix\"\n"
        "export APPDIR\n"
        "ARGV0=\"$0\"\n"
        "export ARGV0\n"
        "exec \"$APPDIR/AppRun\" \"$@\"\n"
    )
    remove_path(temporary)
    temporary.write_text(content, encoding="utf-8")
    mark_executable(temporary)
    remove_path(destination)
    temporary.rename(destination)


def install_mkvtoolnix_wrappers() -> None:
    for tool_name in THIRD_PARTY_GROUP_TOOLS["mkvtoolnix"]:
        install_mkvtoolnix_wrapper(tool_name)


def extract_mkvtoolnix_appimage(source: Path) -> None:
    source = source.resolve()
    if not os.access(source, os.X_OK):
        mark_executable(source)

    make_fresh_directory(THIRD_PARTY_MKVTOOLNIX_STAGING_DIR)
    try:
        process = subprocess.run(
            [str(source), "--appimage-extract"],
            cwd=str(THIRD_PARTY_MKVTOOLNIX_STAGING_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            **subprocess_common_kwargs(),
            check=False,
        )

        stdout = process.stdout.strip()
        stderr = process.stderr.strip()

        if process.returncode != 0:
            message = stderr or stdout or str(process.returncode)
            raise RuntimeError(f"AppImage extract failed: {message}")

        extracted = THIRD_PARTY_MKVTOOLNIX_STAGING_DIR / "squashfs-root"

        if not extracted.exists():
            matches = list(THIRD_PARTY_MKVTOOLNIX_STAGING_DIR.rglob("squashfs-root"))
            if matches:
                extracted = matches[0]

        if not extracted.exists():
            raise RuntimeError(
                "AppImage extract completed but squashfs-root was not created. "
                f"stdout={stdout!r} stderr={stderr!r}"
            )

        if not (extracted / "AppRun").is_file():
            raise FileNotFoundError(extracted / "AppRun")

        for tool_name in THIRD_PARTY_GROUP_TOOLS["mkvtoolnix"]:
            tool = extracted / "usr" / "bin" / tool_name
            if not tool.is_file():
                raise FileNotFoundError(tool)

        THIRD_PARTY_BIN_DIR.mkdir(parents=True, exist_ok=True)

        remove_path(THIRD_PARTY_MKVTOOLNIX_APPDIR)
        extracted.rename(THIRD_PARTY_MKVTOOLNIX_APPDIR)

        mark_executable(THIRD_PARTY_MKVTOOLNIX_APPDIR / "AppRun")

        for tool_name in THIRD_PARTY_GROUP_TOOLS["mkvtoolnix"]:
            mark_executable(THIRD_PARTY_MKVTOOLNIX_APPDIR / "usr" / "bin" / tool_name)

        install_mkvtoolnix_wrappers()

    except Exception:
        remove_path(THIRD_PARTY_MKVTOOLNIX_STAGING_DIR)
        raise

    remove_path(THIRD_PARTY_MKVTOOLNIX_STAGING_DIR)

def migrate_legacy_third_party_links() -> None:
    if THIRD_PARTY_MKVTOOLNIX_APPDIR.is_file():
        extract_mkvtoolnix_appimage(THIRD_PARTY_MKVTOOLNIX_APPDIR)
        return

    if mkvtoolnix_appdir_ready():
        install_mkvtoolnix_wrappers()


def cleanup_third_party_workdirs() -> None:
    for path in (
        THIRD_PARTY_DOWNLOADS_DIR,
        THIRD_PARTY_MKVTOOLNIX_STAGING_DIR,
        THIRD_PARTY_DIR / ".ffmpeg-new",
        THIRD_PARTY_DIR / ".mkvtoolnix-win-new",
        THIRD_PARTY_DIR / "mkvtoolnix",
        THIRD_PARTY_DIR / "ffmpeg",
    ):
        remove_path(path)


def third_party_group_installed(group: str, *, require_mkvpropedit: bool = True) -> bool:
    if platform_name() == "linux" and group == "mkvtoolnix" and not mkvtoolnix_appdir_ready():
        return False

    tool_paths = [
        THIRD_PARTY_BIN_DIR / THIRD_PARTY_EXECUTABLE_NAMES.get(tool, tool)
        for tool in THIRD_PARTY_GROUP_TOOLS[group]
        if require_mkvpropedit or tool != "mkvpropedit"
    ]
    if not all(path.exists() for path in tool_paths):
        return False

    # Windows MKVToolNix is not portable if only the exe files are present.
    # The CLI tools can exist but silently fail before producing JSON when the
    # runtime DLLs beside them are missing. Treat that as not installed so the
    # whole tool folder is downloaded/copied again.
    if os.name == "nt" and group == "mkvtoolnix":
        if not any(THIRD_PARTY_BIN_DIR.glob("*.dll")):
            return False
        probe = THIRD_PARTY_BIN_DIR / THIRD_PARTY_EXECUTABLE_NAMES["mkvmerge"]
        try:
            process = subprocess.run(
                [str(probe), "--version"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                **subprocess_common_kwargs(),
                check=False,
                env=third_party_subprocess_env(),
            )
        except OSError:
            return False
        if process.returncode != 0 or not ((process.stdout or process.stderr or "").strip()):
            return False

    return True


def install_mkvtoolnix(latest: dict[str, str]) -> dict[str, str]:
    if platform_name() == "windows":
        return install_mkvtoolnix_windows_zip(latest)

    filename = latest["asset_name"]
    downloaded = download_third_party_file(
        "MKVToolNix",
        latest["download_url"],
        filename,
    )
    try:
        mark_executable(downloaded)
        extract_mkvtoolnix_appimage(downloaded)
        cleanup_third_party_workdirs()
        return {
            "version": latest["version"],
            "asset_name": filename,
            "download_url": latest["download_url"],
        }
    except (OSError, RuntimeError) as exc:
        remove_path(downloaded)
        cleanup_third_party_workdirs()
        raise UserVisibleError(
            ui_text("error_third_party_install_failed", name="MKVToolNix", reason=error_reason(exc))
        ) from exc


def safe_extract_tar(archive: tarfile.TarFile, destination: Path) -> None:
    root = destination.resolve()
    members = archive.getmembers()
    total_size = 0
    for member in members:
        if member.name.startswith(("/", "\\")):
            raise ValueError(f"unsafe archive member: {member.name}")
        member_path = (destination / member.name).resolve()
        if member_path != root and root not in member_path.parents:
            raise ValueError(f"unsafe archive member: {member.name}")
        if member.issym() or member.islnk() or member.isdev() or member.isfifo():
            raise ValueError(f"unsupported archive member type: {member.name}")
        total_size += max(0, int(member.size or 0))
        if total_size > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
            raise ValueError("archive exceeds maximum allowed uncompressed size")
    archive.extractall(destination, members=members)


def safe_extract_zip(archive: zipfile.ZipFile, destination: Path) -> None:
    root = destination.resolve()
    total_size = 0
    for member in archive.infolist():
        if member.filename.startswith(("/", "\\")):
            raise ValueError(f"unsafe archive member: {member.filename}")
        member_path = (destination / member.filename).resolve()
        if member_path != root and root not in member_path.parents:
            raise ValueError(f"unsafe archive member: {member.filename}")
        mode = (member.external_attr >> 16) & 0xFFFF
        if stat.S_IFMT(mode) == stat.S_IFLNK:
            raise ValueError(f"symlink archive member is not allowed: {member.filename}")
        total_size += max(0, int(member.file_size or 0))
        if total_size > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
            raise ValueError("archive exceeds maximum allowed uncompressed size")
    archive.extractall(destination)


def install_mkvtoolnix_windows_zip(latest: dict[str, str]) -> dict[str, str]:
    filename = latest["asset_name"]
    downloaded = download_third_party_file(
        "MKVToolNix",
        latest["download_url"],
        filename,
    )
    staging = THIRD_PARTY_DIR / ".mkvtoolnix-win-new"
    extract_root = staging / "extract"
    try:
        make_fresh_directory(staging)
        extract_root.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(downloaded) as archive:
            safe_extract_zip(archive, extract_root)

        candidates = list(extract_root.rglob("mkvmerge.exe"))
        if not candidates:
            raise FileNotFoundError("mkvmerge.exe")
        bin_root = candidates[0].parent

        # Windows MKVToolNix executables need nearby DLL/runtime files.
        # Copy only required executables + DLLs instead of the whole folder.
        THIRD_PARTY_BIN_DIR.mkdir(parents=True, exist_ok=True)

        required_files = {
            THIRD_PARTY_EXECUTABLE_NAMES[tool] for tool in THIRD_PARTY_GROUP_TOOLS["mkvtoolnix"]
        }

        required_patterns = (
            "*.dll",
        )

        selected_files: list[Path] = []

        for source_file in bin_root.iterdir():
            if not source_file.is_file():
                continue

            lower_name = source_file.name.lower()

            if lower_name in required_files:
                selected_files.append(source_file)
                continue

            if any(source_file.match(pattern) for pattern in required_patterns):
                selected_files.append(source_file)

        for source_file in selected_files:
            destination = THIRD_PARTY_BIN_DIR / source_file.name
            temporary = destination.with_name(f".{source_file.name}.new")

            remove_path(temporary)
            shutil.copy2(source_file, temporary)

            remove_path(destination)
            temporary.rename(destination)

        for tool in THIRD_PARTY_GROUP_TOOLS["mkvtoolnix"]:
            candidate = THIRD_PARTY_BIN_DIR / THIRD_PARTY_EXECUTABLE_NAMES[tool]
            if not candidate.exists():
                raise FileNotFoundError(candidate)

        cleanup_third_party_workdirs()
        return {
            "version": latest["version"],
            "asset_name": filename,
            "download_url": latest["download_url"],
        }
    except (OSError, RuntimeError, zipfile.BadZipFile, ValueError) as exc:
        remove_path(staging)
        remove_path(downloaded)
        cleanup_third_party_workdirs()
        raise UserVisibleError(
            ui_text("error_third_party_install_failed", name="MKVToolNix", reason=error_reason(exc))
        ) from exc


def install_ffmpeg(latest: dict[str, str]) -> dict[str, str]:
    filename = latest["asset_name"]
    downloaded = download_third_party_file(
        "FFmpeg",
        latest["download_url"],
        filename,
        latest.get("digest", ""),
    )
    staging = THIRD_PARTY_DIR / ".ffmpeg-new"
    extract_root = staging / "extract"
    try:
        make_fresh_directory(staging)
        extract_root.mkdir(parents=True, exist_ok=True)

        if filename.lower().endswith(".zip"):
            with zipfile.ZipFile(downloaded) as archive:
                safe_extract_zip(archive, extract_root)
        else:
            with tarfile.open(downloaded, "r:*") as archive:
                safe_extract_tar(archive, extract_root)

        roots = [path for path in extract_root.iterdir() if path.is_dir()]
        extracted_root = roots[0] if len(roots) == 1 else extract_root

        for tool in ("ffmpeg", "ffprobe"):
            executable = THIRD_PARTY_EXECUTABLE_NAMES[tool]
            candidate = extracted_root / "bin" / executable
            if not candidate.exists():
                matches = list(extracted_root.rglob(executable))
                candidate = matches[0] if matches else candidate
            if not candidate.exists():
                raise FileNotFoundError(candidate)
            mark_executable(candidate)

        for tool in ("ffmpeg", "ffprobe"):
            executable = THIRD_PARTY_EXECUTABLE_NAMES[tool]
            candidate = extracted_root / "bin" / executable
            if not candidate.exists():
                candidate = list(extracted_root.rglob(executable))[0]
            install_third_party_tool(tool, candidate)

        cleanup_third_party_workdirs()
        return {
            "version": latest["version"],
            "asset_name": filename,
            "download_url": latest["download_url"],
        }
    except (OSError, RuntimeError, tarfile.TarError, zipfile.BadZipFile, ValueError) as exc:
        remove_path(staging)
        remove_path(downloaded)
        cleanup_third_party_workdirs()
        raise UserVisibleError(
            ui_text("error_third_party_install_failed", name="FFmpeg", reason=error_reason(exc))
        ) from exc

def latest_third_party_release(group: str) -> dict[str, str]:
    if group == "mkvtoolnix":
        return latest_mkvtoolnix_release()
    if group == "ffmpeg":
        return latest_ffmpeg_release()
    raise KeyError(group)


def install_third_party_group(group: str, latest: dict[str, str]) -> dict[str, str]:
    if group == "mkvtoolnix":
        return install_mkvtoolnix(latest)
    if group == "ffmpeg":
        return install_ffmpeg(latest)
    raise KeyError(group)


def ensure_third_party_group(
    group: str, force_check: bool = False, *, require_mkvpropedit: bool = False,
) -> dict[str, Any]:
    if group == "mkvtoolnix":
        try:
            migrate_legacy_third_party_links()
        except (OSError, RuntimeError):
            pass

    state = load_third_party_state()
    installed = state.get(group)
    installed_version = installed.get("version") if isinstance(installed, dict) else ""

    if (
        not force_check
        and group in THIRD_PARTY_READY_GROUPS
        and third_party_group_installed(group, require_mkvpropedit=require_mkvpropedit)
    ):
        migrate_legacy_third_party_links()
        cleanup_third_party_workdirs()
        return {
            "group": group,
            "version": installed_version,
            "changed": False,
            "checked": False,
            "existing_used": False,
        }

    try:
        latest = latest_third_party_release(group)
    except UserVisibleError:
        if third_party_group_installed(group, require_mkvpropedit=require_mkvpropedit):
            THIRD_PARTY_READY_GROUPS.add(group)
            migrate_legacy_third_party_links()
            cleanup_third_party_workdirs()
            return {
                "group": group,
                "version": installed_version,
                "changed": False,
                "checked": False,
                "existing_used": True,
            }
        raise

    if installed_version != latest["version"] or not third_party_group_installed(group):
        try:
            state[group] = install_third_party_group(group, latest)
            save_third_party_state(state)
        except UserVisibleError:
            if third_party_group_installed(group, require_mkvpropedit=require_mkvpropedit):
                THIRD_PARTY_READY_GROUPS.add(group)
                migrate_legacy_third_party_links()
                cleanup_third_party_workdirs()
                return {
                    "group": group,
                    "version": installed_version,
                    "changed": False,
                    "checked": True,
                    "existing_used": True,
                }
            raise

        THIRD_PARTY_READY_GROUPS.add(group)
        cleanup_third_party_workdirs()
        return {
            "group": group,
            "version": latest["version"],
            "changed": True,
            "checked": True,
            "existing_used": False,
        }

    THIRD_PARTY_READY_GROUPS.add(group)
    migrate_legacy_third_party_links()
    cleanup_third_party_workdirs()
    return {
        "group": group,
        "version": latest["version"],
        "changed": False,
        "checked": True,
        "existing_used": False,
    }

def installed_third_party_tool_path(tool_name: str) -> str | None:
    tool_path = THIRD_PARTY_BIN_DIR / THIRD_PARTY_EXECUTABLE_NAMES.get(tool_name, tool_name)
    if tool_path.exists():
        return str(tool_path)
    return None


def third_party_tool_path(
    tool_name: str,
    required: bool = True,
    auto_install: bool = True,
) -> str | None:
    if not auto_install:
        path = installed_third_party_tool_path(tool_name)
        if path:
            return path
        if not required:
            return None
        raise UserVisibleError(ui_text("error_third_party_missing", name=tool_name))

    group = THIRD_PARTY_TOOL_GROUPS[tool_name]
    try:
        with THIRD_PARTY_LOCK:
            ensure_third_party_group(group, require_mkvpropedit=tool_name == "mkvpropedit")
    except UserVisibleError:
        if required:
            raise
        return None

    tool_path = installed_third_party_tool_path(tool_name)
    if tool_path:
        return tool_path
    if required:
        raise UserVisibleError(ui_text("error_third_party_missing", name=tool_name))
    return None


def third_party_subprocess_executable(args: list[str]) -> str | None:
    if not args:
        return None
    # On Windows, passing both args[0] and subprocess.run(executable=...) can
    # make CreateProcess build a command line that starts but returns no stdout
    # for some CLI tools. The absolute path is already in args[0], so let
    # subprocess use it directly. Linux keeps the old helper behavior for
    # AppImage/wrapper compatibility.
    if os.name == "nt":
        return None
    tool_name = Path(str(args[0])).name.lower()
    if tool_name.endswith(".exe"):
        tool_name = tool_name[:-4]
    if tool_name not in THIRD_PARTY_TOOL_GROUPS:
        return None
    return installed_third_party_tool_path(tool_name)


def third_party_subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = str(THIRD_PARTY_BIN_DIR) + os.pathsep + env.get("PATH", "")
    for key in (
        "APPIMAGE_EXTRACT_AND_RUN",
        "LD_PRELOAD",
        "LD_LIBRARY_PATH",
        "DYLD_INSERT_LIBRARIES",
        "DYLD_LIBRARY_PATH",
        "PYTHONPATH",
        "PYTHONHOME",
        "TMDB_API_KEY",
        "OPENSUBTITLES_API_KEY",
        "OPENSUBTITLES_USERNAME",
        "OPENSUBTITLES_PASSWORD",
        "GITHUB_TOKEN",
        "GH_TOKEN",
    ):
        env.pop(key, None)
    return env


def subprocess_text_kwargs() -> dict[str, Any]:
    """Use UTF-8 tolerant text decoding for tool output on every platform."""
    return {
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }


def subprocess_window_kwargs() -> dict[str, Any]:
    """Prevent console windows from flashing when Windows GUI code runs CLI tools."""
    if os.name != "nt":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return {
        "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0),
        "startupinfo": startupinfo,
    }


def subprocess_common_kwargs() -> dict[str, Any]:
    return {
        **subprocess_text_kwargs(),
        **subprocess_window_kwargs(),
    }


def terminate_process(process: subprocess.Popen[Any], timeout: float = 3.0) -> None:
    if process.poll() is not None:
        return
    try:
        process.terminate()
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=timeout)
    except OSError:
        pass


def run_cancellable_capture(
    args: list[str],
    *,
    stdout: int | None = subprocess.PIPE,
    stderr: int | None = subprocess.PIPE,
    cwd: str | None = None,
    env: dict[str, str] | None = None,
    executable: str | None = None,
    cancel_event: threading.Event | None = None,
    register_process: Callable[[subprocess.Popen[Any]], None] | None = None,
    unregister_process: Callable[[subprocess.Popen[Any]], None] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a capture subprocess without allowing PIPE backpressure to deadlock.

    FFmpeg writes most diagnostic/filter output to stderr.  Polling the child
    until it exits and only then calling ``communicate()`` can deadlock once a
    pipe fills (particularly on Windows, where pipe buffers are comparatively
    small). ``communicate(timeout=...)`` starts/drains the pipe readers while
    still giving us regular opportunities to honor cancellation.
    """
    process = subprocess.Popen(
        args,
        stdout=stdout,
        stderr=stderr,
        cwd=cwd,
        env=env,
        executable=executable,
        **subprocess_common_kwargs(),
    )
    if register_process is not None:
        register_process(process)
    try:
        while True:
            if cancel_event is not None and cancel_event.is_set():
                terminate_process(process)
                # Reap/drain whatever the child already produced so Windows
                # does not leave pipe reader handles behind in a frozen GUI app.
                try:
                    process.communicate(timeout=1.0)
                except (subprocess.TimeoutExpired, OSError):
                    pass
                raise OperationCancelled(ui_text("log_operation_cancelled"))
            try:
                stdout_value, stderr_value = process.communicate(timeout=0.15)
                break
            except subprocess.TimeoutExpired:
                continue
        return subprocess.CompletedProcess(
            args,
            process.returncode,
            stdout_value or "",
            stderr_value or "",
        )
    finally:
        if unregister_process is not None:
            unregister_process(process)


def title_from_details(details: dict[str, Any]) -> str:
    return str(
        details.get("title")
        or details.get("name")
        or details.get("original_title")
        or details.get("original_name")
        or ""
    )


def safe_filename_stem(value: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', " ", value)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().strip(".")
    return cleaned or "output"


def clean_output_name_extra(value: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', " ", value or "")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned if cleaned.strip() else ""


def output_path_with_name_extra(output_path: Path, extra: str) -> Path:
    cleaned_extra = clean_output_name_extra(extra)
    if not cleaned_extra:
        return output_path

    suffix = output_path.suffix or ".mkv"
    stem = output_path.stem if output_path.suffix else output_path.name
    if not stem.endswith(cleaned_extra):
        stem = f"{stem}{cleaned_extra}"
    return output_path.with_name(f"{stem}{suffix}")


def output_path_without_name_extra(output_path: Path, extra: str) -> Path:
    cleaned_extra = clean_output_name_extra(extra)
    if not cleaned_extra:
        return output_path

    suffix = output_path.suffix
    stem = output_path.stem if suffix else output_path.name
    if not stem.endswith(cleaned_extra):
        return output_path
    stem = stem[: -len(cleaned_extra)] or "output"
    return output_path.with_name(f"{stem}{suffix}")


def release_year_from_text(value: str) -> str:
    match = re.search(r"(?:^|[ ._\-\[\(])((?:19|20)\d{2})(?:$|[ ._\-\]\)])", str(value or ""))
    return match.group(1) if match else ""


def local_release_year(media_dir: Path, output_path: Path | None = None, extra: str = "") -> str:
    candidates: list[str] = []
    if output_path is not None:
        base_output = output_path_without_name_extra(output_path, extra)
        candidates.append(base_output.stem if base_output.suffix else base_output.name)

    for directory in (media_dir, media_dir.parent):
        try:
            name = directory.name
        except Exception:
            name = ""
        if name:
            candidates.append(name)

    try:
        for path in media_dir.iterdir():
            if not path.is_file():
                continue
            if path.suffix.lower() in VIDEO_CONTAINER_EXTENSIONS or path.suffix.lower() in VIDEO_EXTENSIONS:
                candidates.append(path.stem)
    except OSError:
        pass

    for candidate in candidates:
        year = release_year_from_text(candidate)
        if year:
            return year
    return ""


def output_path_with_year(output_path: Path, year: str, extra: str = "") -> Path:
    year = str(year or "").strip()
    if not re.fullmatch(r"(?:19|20)\d{2}", year):
        return output_path_with_name_extra(output_path, extra)

    base_output = output_path_without_name_extra(output_path, extra)
    suffix = base_output.suffix or ".mkv"
    stem = base_output.stem if base_output.suffix else base_output.name
    if not release_year_from_text(stem):
        stem = f"{stem.rstrip()} ({year})"
    base_output = base_output.with_name(f"{stem}{suffix}")
    return output_path_with_name_extra(base_output, extra)


def output_path_with_optional_year(
    output_path: Path,
    *,
    enabled: bool,
    media_type: str,
    media_dir: Path,
    extra: str,
    tmdb_year: str = "",
) -> Path:
    if not enabled or normalise_tmdb_media_type(media_type) != "movie":
        return output_path_with_name_extra(output_path, extra)
    year = local_release_year(media_dir, output_path, extra) or str(tmdb_year or "").strip()
    return output_path_with_year(output_path, year, extra)


def tmdb_output_path(media_dir: Path, title: str) -> Path:
    return workspace_output_directory(media_dir) / f"{safe_filename_stem(title)}.mkv"


def episode_code(ref: EpisodeRef) -> str:
    return f"S{ref.season:02d}E{ref.episode:02d}"


def tv_episode_output_title(
    series_title: str,
    episode_ref: EpisodeRef,
    episode_title: str = "",
) -> str:
    parts = [series_title.strip() or "TV", episode_code(episode_ref)]
    if episode_title.strip():
        parts.append(episode_title.strip())
    return " - ".join(parts)


def batch_episode_series_title(source_dir: Path, source: Path) -> str:
    title, _ = parse_release_name(source.stem)
    if title:
        return title
    title, _ = parse_release_name(source_dir.name)
    if title:
        return title
    return clean_release_title(source_dir.name or source.stem) or source.stem


def batch_episode_preview_title(source_dir: Path, task: BatchEpisodeTask) -> str:
    return tv_episode_output_title(
        batch_episode_series_title(source_dir, task.source),
        task.episode_ref,
    )


def batch_episode_output_path(source_dir: Path, task: BatchEpisodeTask) -> Path:
    return workspace_output_directory(task.extract_dir) / f"{safe_filename_stem(batch_episode_preview_title(source_dir, task))}.mkv"


def batch_mkv_title_for_episode(
    user_title: str,
    default_title: str,
    first_default_title: str,
    first_ref: EpisodeRef,
    current_ref: EpisodeRef,
) -> str:
    title = user_title.strip()
    if not title:
        return default_title
    if current_ref == first_ref:
        return title

    if first_default_title and title.startswith(first_default_title):
        return default_title + title[len(first_default_title):]

    first_code = episode_code(first_ref)
    current_code = episode_code(current_ref)
    return re.sub(re.escape(first_code), current_code, title, count=1, flags=re.IGNORECASE)


def localized_season_label(season: int, language: str) -> str:
    if normalise_language(language) == "tr":
        return f"Sezon {season}"
    return f"Season {season}"


def season_folder_name(
    series_title: str,
    season_name: str,
    season: int,
    language: str,
) -> str:
    title = series_title.strip() or "TV"
    name = season_name.strip() or localized_season_label(season, language)
    return safe_filename_stem(f"{title} - {name}")


_NAME_GAP = r"[ ._\-,]*"
_EPISODE_WORD = r"(?:episode|ep|bolum|bölüm)"
EPISODE_REF_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        # S01E02, S01.E02 and double episodes such as S01E02E03 or S01E02-E03
        r"(?<![a-z0-9])s(\d{1,2})[ ._\-]*e(\d{1,4})(?!\d)",
        r"(?<![a-z0-9])(\d{1,2})x(\d{1,3})(?![a-z0-9])",
        # 1. Sezon 2. Bölüm, but not the "2 Sezon 1 Bölüm" in "Dizi 2 Sezon 1 Bölüm 3"
        rf"(?<!\d)(\d{{1,2}}){_NAME_GAP}(?:season|sezon){_NAME_GAP}(\d{{1,3}}){_NAME_GAP}{_EPISODE_WORD}"
        rf"(?!{_NAME_GAP}\d{{1,3}}(?![a-z0-9]))",
        # Sezon 1 2. Bölüm
        rf"(?:season|sezon){_NAME_GAP}(\d{{1,2}})[ ._\-,]+(\d{{1,3}}){_NAME_GAP}{_EPISODE_WORD}"
        rf"(?!{_NAME_GAP}\d{{1,3}}(?![a-z0-9]))",
        # Season 1 Episode 2
        rf"(?:season|sezon){_NAME_GAP}(\d{{1,2}})(?!\d).{{0,30}}?{_EPISODE_WORD}{_NAME_GAP}(\d{{1,3}})(?![a-z0-9])",
    )
)
# "NOW_HD_Title_2026-12-30_14-58-01": a TV recording named by its start time.
RECORDING_NAME_PATTERN = re.compile(r"^(.+?)[ _]+(\d{4}-\d{2}-\d{2})[ _T]+\d{2}-\d{2}-\d{2}(?!\d)")


def find_episode_marker(value: str) -> tuple[EpisodeRef, int] | None:
    """Return the season/episode in a name and the position where it starts."""
    for pattern in EPISODE_REF_PATTERNS:
        match = pattern.search(value)
        if match and int(match.group(2)) > 0:
            return EpisodeRef(int(match.group(1)), int(match.group(2))), match.start()
    return None


def parse_episode_ref_from_text(value: str) -> EpisodeRef | None:
    found = find_episode_marker(value)
    return found[0] if found else None


def parse_season_number_from_text(value: str) -> int | None:
    text = value.lower()
    patterns = (
        r"(?:^|[^a-z0-9])s(\d{1,2})(?:$|[^a-z0-9])",
        r"(?:season|sezon)[ ._\-]*(\d{1,2})(?!\d)",
        r"(?<!\d)(\d{1,2})[ ._\-]*(?:season|sezon)",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def parse_episode_number_from_text(value: str) -> int | None:
    text = value.lower()
    patterns = (
        r"(?:^|[^a-z0-9])e(\d{1,3})(?:$|[^a-z0-9])",
        r"(?:episode|ep|bolum|bölüm)[ ._\-]*(\d{1,3})(?![a-z0-9])",
        r"(?<!\d)(\d{1,3})[ ._\-]*(?:bolum|bölüm)",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            episode = int(match.group(1))
            if episode > 0:
                return episode
    return None


def recording_date_from_path(path: Path) -> str:
    """Return the broadcast day (YYYY-MM-DD) from a TV recording's name."""
    for name in (path.name, path.parent.name):
        match = RECORDING_NAME_PATTERN.match(name)
        if match:
            return match.group(2)
    return ""


def tmdb_selectable_seasons(details: dict[str, Any]) -> list[dict[str, Any]]:
    """Return a series' seasons in order, with specials (season 0) last."""
    seasons = [
        season for season in details.get("seasons") or []
        if isinstance(season.get("season_number"), int) and season.get("episode_count")
    ]
    return sorted(seasons, key=lambda season: (season["season_number"] == 0, season["season_number"]))


def suggested_tmdb_season(
    seasons: list[dict[str, Any]], episode_ref: EpisodeRef | None, recording_date: str,
) -> int | None:
    numbers = [season["season_number"] for season in seasons]
    if episode_ref is not None and episode_ref.season in numbers:
        return episode_ref.season
    if recording_date:
        aired = [
            season["season_number"] for season in seasons
            if season["season_number"] and season.get("air_date") and season["air_date"] <= recording_date
        ]
        if aired:
            return aired[-1]
    return numbers[0] if numbers else None


def suggested_tmdb_episode(
    episodes: list[dict[str, Any]], episode_number: int | None, recording_date: str,
) -> int | None:
    """Choose by the number in the name, or by a recording's broadcast day."""
    for episode in episodes:
        if episode_number is not None:
            if episode.get("episode_number") == episode_number:
                return episode_number
        elif recording_date and episode.get("air_date") == recording_date:
            return episode["episode_number"]
    return None


def episode_ref_from_path(path: Path, default_season: int | None = None) -> EpisodeRef | None:
    for candidate in (path.stem, path.name):
        parsed = parse_episode_ref_from_text(candidate)
        if parsed is not None:
            return parsed

    season = default_season
    if season is None:
        for parent in (path.parent, path.parent.parent):
            season = parse_season_number_from_text(parent.name)
            if season is not None:
                break

    episode = parse_episode_number_from_text(path.stem)
    if season is not None and episode is not None:
        return EpisodeRef(season, episode)

    return None


def episode_ref_from_settings(settings: AppSettings) -> EpisodeRef | None:
    if settings.media_type != "tv":
        return None
    if settings.episode_ref is not None:
        return settings.episode_ref
    for candidate in (settings.media_dir, settings.output_path):
        parsed = episode_ref_from_path(candidate)
        if parsed is not None:
            return parsed
    return None


def natural_path_sort_key(path: Path) -> list[Any]:
    parts: list[Any] = []
    for token in re.split(r"(\d+)", path.name.lower()):
        if token.isdigit():
            parts.append(int(token))
        elif token:
            parts.append(token)
    return parts


def path_is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def video_sources_in_folder(source_dir: Path) -> list[Path]:
    if workspace_layout(source_dir) is not None:
        source_dir = workspace_directory(source_dir, "video")
    if not source_dir.is_dir():
        return []
    return sorted(
        (
            path
            for path in source_dir.iterdir()
            if path.is_file() and path.suffix.lower() in VIDEO_CONTAINER_EXTENSIONS
        ),
        key=natural_path_sort_key,
    )


def clean_release_title(value: str) -> str:
    cleaned = re.sub(r"[._+\-\[\]\(\)]+", " ", value)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def parse_release_name(name: str) -> tuple[str, str]:
    stem = name
    recording = RECORDING_NAME_PATTERN.match(stem)
    if recording:
        # The date is the broadcast day, not a release year. Recorders also put
        # the channel first ("NOW HD Title").
        stem = clean_release_title(recording.group(1).replace("_", " "))
        stem = re.sub(r"(?i)^(?:\S+ ){1,3}?(?:HD|FHD|UHD|4K) (?=\S)", "", stem)
    marker = find_episode_marker(stem)
    if marker is not None and clean_release_title(stem[:marker[1]]):
        stem = stem[:marker[1]]
    year_match = re.search(r"(?:^|[ ._\-\[\(])((?:19|20)\d{2})(?:$|[ ._\-\]\)])", stem)
    if year_match:
        title = clean_release_title(stem[: year_match.start()])
        return title, year_match.group(1)

    tokens = [token for token in re.split(r"[._\-\s]+", stem) if token]
    title_tokens: list[str] = []
    for token in tokens:
        normalised = normalise_title_for_match(token)
        if (
            normalised in RELEASE_STOP_TOKENS
            or re.fullmatch(r"s\d{1,2}e\d{1,2}", normalised)
            # Release folders commonly append technical indexing data after an
            # underscore or dash: ``_title25_109min``. It is not part of the
            # TMDB title and neither is anything after it.
            or re.fullmatch(r"(?:title|tmdb|imdb|episode|ep|part|disc|cd)\d+", normalised)
            or re.fullmatch(r"\d{1,4}(?:min|mins|minute|minutes)", normalised)
        ):
            break
        title_tokens.append(token)
    return clean_release_title(" ".join(title_tokens)), ""


def strip_track_folder_suffix(name: str) -> str:
    return re.sub(r"(?i)(?:[._\-\s]+)?(?:tracks?|parçalar)$", "", name).strip(" ._-")


def is_generic_track_folder_name(name: str) -> bool:
    return clean_release_title(name).lower() in {"track", "tracks", "parçalar", "video", "ses", "audio", "bölümler", "episodes"}


def release_output_name_candidates(media_dir: Path) -> list[str]:
    result: list[str] = []
    for raw in (media_dir.name, media_dir.parent.name):
        for candidate in (strip_track_folder_suffix(raw), raw):
            candidate = candidate.strip()
            if not candidate or is_generic_track_folder_name(candidate):
                continue
            if candidate not in result:
                result.append(candidate)
    return result


def release_output_title_from_folder(media_dir: Path) -> str:
    fallback = ""
    for candidate in release_output_name_candidates(media_dir):
        title, year = parse_release_name(candidate)
        if not title:
            continue
        output_title = f"{title} ({year})" if year else title
        if year:
            return output_title
        if not fallback:
            fallback = output_title
    return fallback


def default_output_name(config: dict[str, Any], media_dir: Path) -> str:
    template_name = template_output_name(config)
    if template_name.casefold() != DEFAULT_OUTPUT_NAME:
        return template_name

    release_title = release_output_title_from_folder(media_dir)
    if release_title:
        return f"{safe_filename_stem(release_title)}.mkv"
    return DEFAULT_OUTPUT_NAME


def default_output_path(config: dict[str, Any], media_dir: Path) -> Path:
    return workspace_output_directory(media_dir) / default_output_name(config, media_dir)


def release_name_candidates(settings: AppSettings) -> list[str]:
    candidates = [
        settings.media_dir.name,
        settings.output_path.parent.name,
        settings.output_path.stem,
    ]
    result: list[str] = []
    for candidate in candidates:
        raw = candidate.strip()
        for value in (strip_track_folder_suffix(raw), raw):
            value = value.strip()
            if value and value not in {".", "/"} and value not in result:
                result.append(value)
    return result


def normalise_title_for_match(value: str) -> str:
    # TMDB titles commonly use a typographic apostrophe for Turkish suffixes
    # (``Gölge'nin``), while release names commonly omit it (``Gölgenin``).
    # Removing punctuation before comparing deliberately treats those forms as
    # the same title. Transliteration also keeps Turkish letters comparable.
    value = value.casefold().translate(str.maketrans("çğıöşü", "cgiosu"))
    # Keep every Unicode letter and number. The previous ASCII-only pattern
    # erased Cyrillic, CJK, Arabic and many accented titles before scoring.
    value = unicodedata.normalize("NFKD", value)
    return "".join(char for char in value if char.isalnum())


def tmdb_search_query_variants(query: str) -> list[str]:
    """Return likely official spellings for a punctuation-light release title."""
    base = re.sub(r"\s+", " ", query).strip()
    if not base:
        return []

    variants: list[str] = []

    def add(value: str) -> None:
        value = re.sub(r"\s+", " ", value).strip()
        if value and value not in variants:
            variants.append(value)

    add(base)
    # Dots and release separators are interchangeable in source names, so a
    # manual search such as ``Avtostopom.po.galaktike`` also tries the human
    # title spelling. ``parse_release_name`` removes technical suffixes such
    # as ``_title25_109min`` without altering a normal title.
    parsed_base, _parsed_year = parse_release_name(base)
    add(parsed_base)
    # First installments are frequently stored as "Title" in TMDB even when
    # folder and release names append a standalone "1" (for example,
    # "Hep Yek 1"). Keep the original query first so genuine numbered titles
    # remain the preferred match.
    add(re.sub(r"\s+\d{1,2}$", "", base))
    # "Title 3. Bölüm" names an episode without its season.
    add(re.sub(r"(?i)\s+\d{1,3}[ .]*(?:bölüm|bolum)\b.*$", "", base))

    # Release names often omit Turkish possessive apostrophes: Gölgenin ->
    # Gölge'nin and Günün -> Gü'nün.
    add(
        re.sub(
            r"(?iu)\b([^\W\d_]+?)(n(?:in|ın|un|ün))\b",
            r"\1'\2",
            base,
        )
    )

    # A sequel number followed by a subtitle is frequently represented by
    # TMDB as "Title 2: Subtitle", while release names omit the colon.
    for value in tuple(variants):
        sequel_match = re.match(r"^(.+?\b\d+)\s+(.+)$", value)
        if sequel_match:
            add(f"{sequel_match.group(1)}: {sequel_match.group(2)}")

    return variants


def result_title(result: dict[str, Any]) -> str:
    return str(
        result.get("title")
        or result.get("name")
        or result.get("original_title")
        or result.get("original_name")
        or ""
    )


def result_year(result: dict[str, Any]) -> str:
    date_value = str(result.get("release_date") or result.get("first_air_date") or "")
    return date_value[:4] if re.match(r"\d{4}", date_value) else ""


def result_original_title(result: dict[str, Any]) -> str:
    return str(
        result.get("original_title")
        or result.get("original_name")
        or result_title(result)
        or ""
    )


def score_tmdb_result(result: dict[str, Any], query: str, year: str) -> float:
    query_key = normalise_title_for_match(query)
    # Popularity is only a tiebreaker.  Leaving it unbounded can select an
    # unrelated, very popular title over a close title variant.
    score = min(float(result.get("popularity") or 0), 100.0)

    # ``title`` can be translated according to the requested API language, so
    # the original title is an equally important matching target.
    title_keys = {
        normalise_title_for_match(result_title(result)),
        normalise_title_for_match(result_original_title(result)),
    }
    if query_key in title_keys:
        score += 10000
    elif any(
        key.startswith(query_key) or query_key.startswith(key)
        for key in title_keys
        if key
    ):
        score += 5000
    elif query_key and any(query_key in key for key in title_keys):
        score += 2500

    found_year = result_year(result)
    if year and found_year == year:
        score += 300
    elif year and found_year:
        score -= min(abs(int(found_year) - int(year)) * 20, 200)

    return score


def normalize_video_fps(value: str) -> str:
    raw = value.strip().lower().removesuffix("fps").strip().replace(",", ".")
    if not raw:
        return ""
    if re.fullmatch(r"\d+(?:\.\d+)?", raw):
        if float(raw) <= 0:
            raise UserVisibleError(ui_text("error_video_fps_positive"))
        if "." in raw:
            raw = raw.rstrip("0").rstrip(".")
        return f"{raw}fps"
    if re.fullmatch(r"\d+/\d+", raw):
        numerator, denominator = raw.split("/", 1)
        if int(numerator) <= 0 or int(denominator) <= 0:
            raise UserVisibleError(ui_text("error_video_fps_fraction_positive"))
        return f"{raw}fps"
    raise UserVisibleError(ui_text("error_video_fps_format"))


def parse_positive_minutes(value: str, label: str) -> float:
    raw = value.strip().replace(",", ".")
    if not raw:
        raise UserVisibleError(ui_text("error_required", label=label))
    if not re.fullmatch(r"\d+(?:\.\d+)?", raw):
        raise UserVisibleError(ui_text("error_minutes_numeric", label=label))
    minutes = float(raw)
    if minutes <= 0:
        raise UserVisibleError(ui_text("error_minutes_positive", label=label))
    return minutes


def parse_optional_positive_minutes(value: str, label: str) -> float | None:
    raw = value.strip()
    if not raw:
        return None
    return parse_positive_minutes(raw, label)


def parse_chapter_start_number(value: str) -> int:
    raw = value.strip() or "1"
    if not re.fullmatch(r"\d+", raw):
        raise UserVisibleError(ui_text("error_chapter_start_integer"))
    number = int(raw)
    if number <= 0:
        raise UserVisibleError(ui_text("error_chapter_start_positive"))
    return number


def numbered_entries(section: dict[str, Any]) -> list[tuple[int, dict[str, Any]]]:
    count = int(section.get("numberOfEntries", 0))
    return [(index, section[str(index)]) for index in range(count) if str(index) in section]


def basename_from_config_path(value: str) -> str:
    return Path(value).name


def load_template_config(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise UserVisibleError(ui_text("error_config_not_found", path=path)) from exc
    except json.JSONDecodeError as exc:
        raise UserVisibleError(ui_text("error_config_json", error=exc)) from exc


def base_template_config() -> dict[str, Any]:
    return {
        "MKVToolNix GUI Settings": {"type": "MuxConfig", "version": 3},
        "global": {
            "chapterLanguage": "tr",
            "chapters": "chapters.txt",
            "destination": DEFAULT_OUTPUT_NAME,
            "destinationAuto": DEFAULT_OUTPUT_NAME,
            "globalTags": "",
            "title": "",
            "stopAfterVideoEnds": False,
        },
        "input": {
            "attachments": {"numberOfEntries": 0},
            "files": {"numberOfEntries": 0},
            "firstInputFileName": "",
            "trackOrder": [],
        },
    }


def load_or_create_template_config(
    template_path: Path | None,
    media_dir: Path,
) -> dict[str, Any]:
    if template_path is not None:
        return load_template_config(template_path)
    return create_auto_template_config(media_dir)


def atomic_write_private_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        try:
            path.chmod(0o600)
        except OSError:
            pass
    except Exception:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def load_saved_preferences() -> dict[str, str]:
    try:
        payload = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, dict):
        return {}
    return {str(key): str(value) for key, value in payload.items() if value is not None}


def save_saved_preferences(preferences: dict[str, str]) -> None:
    atomic_write_private_text(
        SETTINGS_PATH,
        json.dumps(preferences, ensure_ascii=False, indent=2) + "\n",
    )


def template_output_name(config: dict[str, Any]) -> str:
    destination = config.get("global", {}).get("destination") or DEFAULT_OUTPUT_NAME
    return Path(destination).name


def template_title(config: dict[str, Any]) -> str:
    return str(config.get("global", {}).get("title") or "")


def is_subtitle_entry(entry: dict[str, Any]) -> bool:
    track = entry.get("tracks", {}).get("0", {})
    if track.get("type") == 2:
        return True
    suffix = Path(str(entry.get("fileName", ""))).suffix.lower()
    return suffix in SUBTITLE_EXTENSIONS


def is_video_entry(entry: dict[str, Any]) -> bool:
    track = entry.get("tracks", {}).get("0", {})
    return track.get("type") == 1


def apply_video_fps_override(items: list[TrackItem], video_fps: str) -> None:
    default_duration = normalize_video_fps(video_fps)
    if not default_duration:
        return
    for item in items:
        if is_video_entry(item.entry):
            timing = item.track.get("gtmceSourceTiming", {})
            if timing and item.track.get("timestamps"):
                source_fps = parse_fps_number(str(timing.get("source_fps") or ""))
                requested_fps = parse_fps_number(default_duration)
                if source_fps is None or (
                    requested_fps is not None
                    and math.isclose(source_fps, requested_fps, rel_tol=0.0001)
                ):
                    # The UI also fills this field automatically. Forcing the
                    # same nominal FPS would erase gaps/VFR from the source.
                    continue
                reset_extracted_track_timing(item)
            item.track["defaultDuration"] = default_duration


def track_type_value(item: TrackItem) -> int | None:
    try:
        return int(item.track.get("type"))
    except (TypeError, ValueError):
        return None


def track_language_value(item: TrackItem) -> str:
    value = str(item.track.get("language") or "").strip().lower()
    if "-" in value:
        value = value.split("-", 1)[0]
    return LANG_ALIASES.get(value, value)


def normalise_mux_language(language: str, fallback: str = MUX_UNKNOWN_LANGUAGE) -> str:
    value = str(language or "").strip().lower()
    if not value:
        return fallback
    if "-" in value:
        value = value.split("-", 1)[0]
    return LANG_ALIASES.get(value, value)


def normalise_mux_delay(delay: str) -> str:
    value = str(delay or "").strip()
    if not value:
        return ""
    if not re.fullmatch(r"[+-]?\d+", value):
        raise UserVisibleError(ui_text("error_track_delay_format"))
    return str(int(value))


def path_identity_key(path: Path) -> str:
    try:
        return str(path.expanduser().resolve()).lower()
    except OSError:
        return str(path.expanduser()).lower()


def track_type_label(item: TrackItem) -> str:
    return {
        0: ui_text("track_type_audio"),
        1: ui_text("track_type_video"),
        2: ui_text("track_type_subtitle"),
    }.get(track_type_value(item), ui_text("track_type_generic"))


def truthy_flag(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "evet"}
    return bool(value)


def parse_language_order(value: str) -> list[str]:
    languages: list[str] = []
    seen: set[str] = set()
    for raw in re.split(r"[,;|\s]+", value.strip().lower()):
        if not raw:
            continue
        language = raw.split("-", 1)[0]
        language = LANG_ALIASES.get(language, language)
        if language in seen:
            continue
        languages.append(language)
        seen.add(language)
    return languages


def is_forced_track_item(item: TrackItem) -> bool:
    return truthy_flag(item.track.get("forcedTrackFlag"))


def is_sdh_track_item(item: TrackItem) -> bool:
    if truthy_flag(item.track.get("hearingImpairedFlag")):
        return True
    name = str(item.track.get("name") or "").strip().lower()
    if re.search(r"\b(sdh|hi|cc|hearing impaired|closed captions?)\b", name):
        return True
    tokens = {token for token in re.split(r"[._\-\s]+", item.path.stem.lower()) if token}
    return bool(
        tokens
        & {
            "sdh",
            "hi",
            "cc",
            "hearing",
            "impaired",
            "closed",
            "caption",
            "captions",
        }
    )


def is_regular_subtitle_track_item(item: TrackItem) -> bool:
    if track_type_value(item) != 2 and media_kind_from_path(item.path) != "subtitle":
        return False
    return not is_forced_track_item(item) and not is_sdh_track_item(item)


def first_preferred_track_item(
    items: list[TrackItem],
    track_type: int,
) -> TrackItem | None:
    if not items:
        return None
    if track_type == 2:
        forced_items = [item for item in items if is_forced_track_item(item)]
        if forced_items:
            return forced_items[0]
    return items[0]


def select_default_track_item(
    ordered: list[TrackItem],
    track_type: int,
    language_order: list[str],
    *,
    fallback_to_first: bool,
    label: str,
) -> TrackItem | None:
    candidates = [item for item in ordered if track_type_value(item) == track_type]
    if not candidates:
        return None

    if not language_order:
        return candidates[0] if fallback_to_first else None

    for language in language_order:
        matches = [item for item in candidates if track_language_value(item) == language]
        if not matches:
            continue
        if track_type == 2:
            forced_matches = [item for item in matches if is_forced_track_item(item)]
            if forced_matches:
                return forced_matches[0]
        return matches[0]

    fallback_language_matches = [
        item for item in candidates if track_language_value(item) == MUX_UNKNOWN_LANGUAGE
    ]
    fallback_item = first_preferred_track_item(
        fallback_language_matches,
        track_type,
    )
    if fallback_item is not None:
        return fallback_item

    return candidates[0] if fallback_to_first else None


def select_default_subtitle_item(
    ordered: list[TrackItem],
    language_order: list[str],
    audio_language_order: list[str] | None = None,
) -> TrackItem | None:
    candidates = [item for item in ordered if track_type_value(item) == 2]
    if not candidates or not language_order:
        return None

    audio_language_order = list(audio_language_order or [])
    audio_languages = {
        track_language_value(item)
        for item in ordered
        if track_type_value(item) == 0
    }

    # Keep all existing forced/SDH behavior, but do not fall through to a
    # different regular subtitle language when the audio and subtitle priority
    # lists start with the same language and that subtitle language is absent.
    shared_primary_language = ""
    if (
        audio_language_order
        and language_order
        and audio_language_order[0] == language_order[0]
    ):
        shared_primary_language = language_order[0]

    shared_primary_subtitle_missing = bool(
        shared_primary_language
        and not any(
            track_language_value(item) == shared_primary_language
            for item in candidates
        )
    )

    for language in language_order:
        matches = [item for item in candidates if track_language_value(item) == language]
        if not matches:
            continue
        forced_matches = [item for item in matches if is_forced_track_item(item)]
        if forced_matches:
            return forced_matches[0]
        if shared_primary_subtitle_missing:
            continue
        if language in audio_languages:
            return None
        return matches[0]

    fallback_language_matches = [
        item for item in candidates if track_language_value(item) == MUX_UNKNOWN_LANGUAGE
    ]
    fallback_item = first_preferred_track_item(
        fallback_language_matches,
        2,
    )
    if fallback_item is None:
        return None
    if is_forced_track_item(fallback_item):
        return fallback_item
    if shared_primary_subtitle_missing:
        return None
    if track_language_value(fallback_item) in audio_languages:
        return None
    return fallback_item


def set_default_track_flags(
    items: list[TrackItem],
    track_type: int,
    selected: TrackItem | None,
) -> None:
    for item in items:
        if track_type_value(item) != track_type:
            continue
        item.track["defaultTrackFlag"] = item is selected
        item.track["defaultTrackFlagWasSet"] = True


def reorder_track_type_by_language(
    ordered: list[TrackItem],
    track_type: int,
    language_order: list[str],
    selected: TrackItem | None,
) -> list[TrackItem]:
    if not language_order and selected is None:
        return ordered

    ranked_languages = {language: index for index, language in enumerate(language_order)}
    indexed = list(enumerate(ordered))
    target_items = [
        (index, item)
        for index, item in indexed
        if track_type_value(item) == track_type
    ]
    if not target_items:
        return ordered

    def sort_key(pair: tuple[int, TrackItem]) -> tuple[int, int, int, int]:
        index, item = pair
        selected_rank = 0 if item is selected else 1
        language_rank = ranked_languages.get(track_language_value(item), len(ranked_languages))
        forced_rank = 0 if track_type == 2 and is_forced_track_item(item) else 1
        return (selected_rank, language_rank, forced_rank, index)

    sorted_targets = [item for _, item in sorted(target_items, key=sort_key)]
    replacements = iter(sorted_targets)
    return [
        next(replacements) if track_type_value(item) == track_type else item
        for item in ordered
    ]


def group_track_order_by_type(ordered: list[TrackItem]) -> list[TrackItem]:
    type_rank = {
        1: 0,  # video
        0: 1,  # audio
        2: 2,  # subtitle
    }
    return [
        item
        for _, item in sorted(
            enumerate(ordered),
            key=lambda pair: (type_rank.get(track_type_value(pair[1]), 3), pair[0]),
        )
    ]


def apply_default_track_preferences(
    config: dict[str, Any],
    items: list[TrackItem],
    audio_language_order: str,
    subtitle_language_order: str,
) -> list[TrackItem]:
    ordered = ordered_items(config, items)
    audio_order = parse_language_order(audio_language_order)
    subtitle_order = parse_language_order(subtitle_language_order)

    selected_audio = select_default_track_item(
        ordered,
        0,
        audio_order,
        fallback_to_first=True,
        label=ui_text("track_type_audio"),
    )
    selected_subtitle = select_default_subtitle_item(
        ordered,
        subtitle_order,
        audio_order,
    )

    set_default_track_flags(items, 0, selected_audio)
    set_default_track_flags(items, 2, selected_subtitle)

    ordered = reorder_track_type_by_language(ordered, 0, audio_order, selected_audio)
    ordered = reorder_track_type_by_language(ordered, 2, subtitle_order, selected_subtitle)
    return group_track_order_by_type(ordered)


def next_object_id(config: dict[str, Any]) -> int:
    max_id = 0
    files = config.get("input", {}).get("files", {})
    for _, entry in numbered_entries(files):
        for key in ("objectID",):
            value = entry.get(key)
            if isinstance(value, int):
                max_id = max(max_id, value)
        tracks = entry.get("tracks", {})
        for _, track in numbered_entries(tracks):
            value = track.get("objectID")
            if isinstance(value, int):
                max_id = max(max_id, value)
    return max_id + 1


def next_object_id_for_items(config: dict[str, Any], items: list[TrackItem]) -> int:
    max_id = next_object_id(config) - 1
    for item in items:
        for value in (item.entry.get("objectID"), item.track.get("objectID")):
            if isinstance(value, int):
                max_id = max(max_id, value)
    return max_id + 1


def generated_subtitle_info_from_filename(path: Path) -> tuple[str, bool] | None:
    """Return the target language and AI-translation state of a G-TMCE SRT.

    Audio transcription uses ``<audio>.<language>.generated.srt`` while AI
    translation uses ``<source>.<target>.generated.srt``.  The last language
    token is therefore the output language; scanning from the start would mark
    ``eng.tr.generated.srt`` as English instead of Turkish.
    """
    ai_match = re.fullmatch(r"([a-z]{2,3})\(ai(?:-\d+)?\)", path.stem.lower())
    if ai_match:
        code = ai_match.group(1)
        lang = LANG_ALIASES.get(code)
        if lang is None:
            lang = next((key for key, value in SUBTITLE_FILENAME_LANGUAGE_CODES.items() if len(key) == 2 and value == code), None)
        if lang is not None:
            return lang, True
    ai_name = re.fullmatch(r"([a-z]{2,3})\(ai(?:-\d+)?\)", path.stem, re.IGNORECASE)
    if ai_name:
        code = ai_name.group(1).lower()
        return LANG_ALIASES.get(code, code), True
    tokens = [token for token in re.split(r"[._\-\s()]+", path.stem.lower()) if token]
    if not tokens or tokens[-1] != "generated":
        return None

    languages: list[str] = []
    for token in tokens[:-1]:
        if token in SUBTITLE_DESCRIPTOR_TOKENS:
            continue
        if token in LANG_ALIASES:
            languages.append(LANG_ALIASES[token])
        elif re.fullmatch(r"[a-z]{2}", token):
            languages.append(token)
    if not languages:
        return None

    target_language = languages[-1]
    is_ai_translation = len(languages) >= 2 and languages[-2] != target_language
    return target_language, is_ai_translation


def generated_subtitle_track_name(path: Path) -> str:
    """Give locally produced subtitles a useful Matroska track title."""
    # Independent subtitle creator: fre(ai).srt, tur(ai-2).srt, etc.
    if re.fullmatch(r"[a-z]{2,3}\(ai(?:-\d+)?\)", path.stem, re.IGNORECASE):
        language_code = path.stem.split("(", 1)[0].lower()
        language = LANG_ALIASES.get(language_code, language_code)
        return "AI ile Çevrildi" if language == "tr" else "AI Translated"
    info = generated_subtitle_info_from_filename(path)
    if info is None:
        return ""
    language, is_ai_translation = info
    if is_ai_translation:
        return {
            "tr": "AI ile Çevrildi",
            "en": "AI Translated",
        }.get(language, "AI Translated")
    return {
        "tr": "Sesten Oluşturuldu",
        "en": "Generated from Audio",
    }.get(language, "Generated from Audio")


def infer_language_from_filename(path: Path, unknown_language: str = "und") -> str:
    generated_info = generated_subtitle_info_from_filename(path)
    if generated_info is not None:
        return generated_info[0]
    tokens = [token for token in re.split(r"[._\-\s]+", path.stem.lower()) if token]
    for token in tokens:
        if token in SUBTITLE_DESCRIPTOR_TOKENS:
            continue
        if token == "und":
            return unknown_language
        if token in LANG_ALIASES:
            return LANG_ALIASES[token]
        if re.fullmatch(r"[a-z]{2}", token):
            return token
    return unknown_language


def media_kind_from_path(path: Path) -> str | None:
    suffix = path.suffix.lower()
    if suffix in VIDEO_EXTENSIONS:
        return "video"
    if suffix in AUDIO_EXTENSIONS:
        return "audio"
    if suffix in SUBTITLE_EXTENSIONS:
        return "subtitle"
    return None


def mux_asset_info_from_path(path: Path) -> tuple[str, str] | None:
    name = path.name.lower()
    if name == "chapters.txt":
        return "chapters", "chapters.txt"
    if name == "tags.xml":
        return "tags", "tags.xml"
    target_name = ARTWORK_TARGET_NAME_ALIASES.get(name)
    if target_name:
        return "artwork", target_name
    if path.suffix.casefold() in FONT_ATTACHMENT_EXTENSIONS:
        return "font", path.name
    return None


def is_supported_mux_add_path(path: Path) -> bool:
    return media_kind_from_path(path) is not None or mux_asset_info_from_path(path) is not None


def is_media_track_path(path: Path) -> bool:
    # ``name.source.ext`` is the retained original created by Audio Adjust.
    # It is deliberately a playable file, but must never be offered as a
    # second mux track beside its generated counterpart.
    if path.stem.endswith(".source"):
        return False
    return path.is_file() and media_kind_from_path(path) is not None


def workspace_layout(root: Path) -> dict[str, Any] | None:
    try:
        return _workspace.read_layout(root)
    except (OSError, ValueError) as exc:
        raise UserVisibleError(ui_text("error_workspace_layout", path=root, error=exc)) from exc


def workspace_directory(root: Path, kind: str, *, create: bool = False) -> Path:
    try:
        return _workspace.directory(root, kind, create=create)
    except (OSError, ValueError) as exc:
        raise UserVisibleError(ui_text("error_workspace_layout", path=root, error=exc)) from exc


def media_workspace_root(path: Path) -> Path | None:
    try:
        return _workspace.root_for_path(path)
    except (OSError, ValueError) as exc:
        raise UserVisibleError(ui_text("error_workspace_layout", path=path, error=exc)) from exc


def ensure_media_workspace(root: Path, language: str | None = None, *, mode: str = "single") -> None:
    try:
        _workspace.ensure_layout(root, normalise_ui_language(language or ACTIVE_UI_LANGUAGE), mode=mode)
        kinds = ("episodes", "output") if mode == "batch" else ("video", "audio", "subtitle", "artwork", "metadata")
        for kind in kinds:
            _workspace.directory(root, kind, create=True)
    except (OSError, ValueError) as exc:
        raise UserVisibleError(ui_text("error_workspace_layout", path=root, error=exc)) from exc


def prepare_extraction_workspace(root: Path, language: str | None = None, *, mode: str = "single") -> None:
    # Existing flat directories keep their old semantics. The automatic
    # layout applies only to new/empty destinations and registered workspaces.
    if workspace_layout(root) is not None or not root.exists() or not any(root.iterdir()):
        ensure_media_workspace(root, language, mode=mode)


def workspace_output_directory(root: Path) -> Path:
    try:
        return _workspace.output_directory(root)
    except (OSError, ValueError) as exc:
        raise UserVisibleError(ui_text("error_workspace_layout", path=root, error=exc)) from exc


def extraction_folder_suffix(language: str | None = None) -> str:
    return "_parçalar" if normalise_ui_language(language or ACTIVE_UI_LANGUAGE) == "tr" else "_tracks"


def extraction_folder_base_name(name: str) -> str:
    for suffix in ("_tracks", "_parçalar"):
        if name.casefold().endswith(suffix):
            return name[:-len(suffix)]
    return ""


def discover_episode_workspace_dirs(root: Path) -> list[Path]:
    try:
        return _workspace.episode_directories(root)
    except (OSError, ValueError) as exc:
        raise UserVisibleError(ui_text("error_workspace_layout", path=root, error=exc)) from exc


def batch_episode_directory(root: Path, stem: str, language: str | None = None, *, for_new: bool = False) -> Path:
    layout = workspace_layout(root)
    if layout is not None:
        parent = workspace_directory(root, "episodes")
    elif for_new and (not root.exists() or not any(root.iterdir())):
        names = _workspace.FOLDER_NAMES[normalise_ui_language(language or ACTIVE_UI_LANGUAGE)]
        parent = root / names["episodes"]
    else:
        parent = root
    for suffix in ("_tracks", "_parçalar"):
        candidate = parent / f"{safe_filename_stem(stem)}{suffix}"
        if candidate.is_dir():
            return candidate
    return parent / f"{safe_filename_stem(stem)}{extraction_folder_suffix(language)}"


def workspace_file_path(root: Path, name: str, kind: str | None = None, *, create: bool = False) -> Path:
    # Configurations use basenames, even if they contain another machine's
    # absolute path. Resolve into known categories, not an arbitrary rglob.
    name = basename_from_config_path(name)
    if not name or Path(name).name != name:
        raise UserVisibleError(ui_text("error_workspace_layout", path=root, error="Invalid filename"))
    layout = workspace_layout(root)
    if kind is None:
        kind = media_kind_from_path(Path(name))
        if kind is None:
            suffix = Path(name).suffix.lower()
            kind = ("artwork" if suffix in IMAGE_ATTACHMENT_EXTENSIONS
                    or (suffix in FONT_ATTACHMENT_EXTENSIONS and (layout is None or layout["version"] == 1))
                    else "metadata")
    # Editable Matroska tags/chapters belong alongside the raw tracks, not
    # with ffmetadata dumps and other technical files in metadata/üstveri.
    if (layout is not None and layout["version"] >= 2 and kind == "metadata"
            and name.casefold() in _workspace.ROOT_METADATA_NAMES):
        folder = root
    else:
        folder = workspace_directory(root, kind, create=create)
    if layout is not None:
        try:
            return _workspace.contained_path(root, folder.relative_to(root) / name)
        except ValueError as exc:
            raise UserVisibleError(ui_text("error_workspace_layout", path=root, error=exc)) from exc
    return folder / name


def extracted_item_output_path(root: Path, item: ExtractItem, *, name: str | None = None) -> Path:
    kind = item.track_type if item.kind == "track" else "artwork" if item.kind == "attachment" else "metadata"
    if kind == "subtitles":
        kind = "subtitle"
    if kind not in {"audio", "video", "subtitle", "artwork", "metadata"}:
        kind = "metadata"
    output_name = name or item.output_name
    layout = workspace_layout(root)
    if layout is not None and layout["version"] >= 2:
        if item.kind == "attachment" and Path(output_name).suffix.casefold() not in IMAGE_ATTACHMENT_EXTENSIONS:
            kind = "metadata"
        elif item.kind in {"chapters", "tags"}:
            # Even a collision-renamed chapter/tag filename stays editable at
            # the root (v1 continues using its existing metadata directory).
            kind = "artwork"
    return workspace_file_path(root, output_name, kind, create=True)


def generated_subtitle_directory(path: Path) -> Path:
    root = media_workspace_root(path)
    return workspace_directory(root, "subtitle", create=True) if root is not None else path.parent




def audio_adjust_delay_manifest_path(path: Path) -> Path:
    """Path of the adjustment settings and managed append information."""
    return _workspace.control_path(path, ".gtmce-delay.json")


def read_audio_adjust_manifest(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(audio_adjust_delay_manifest_path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def read_audio_adjust_delay_append_path(path: Path) -> Path | None:
    """Return the managed append source for a delayed audio track, if any."""
    payload = read_audio_adjust_manifest(path)
    append_name = payload.get("append")
    if not isinstance(append_name, str) or not append_name:
        return None
    if payload.get("version") == 2 and payload.get("relative_to") == "workspace":
        root = media_workspace_root(path)
        if root is None:
            return None
        try:
            append_path = _workspace.contained_path(root, append_name)
        except ValueError:
            return None
    else:
        if Path(append_name).name != append_name:
            return None
        append_path = path.parent / append_name
    if append_path == path or not append_path.is_file() or media_kind_from_path(append_path) != "audio":
        return None
    if "append_identity" in payload and payload["append_identity"] != audio_adjust_file_identity(append_path):
        return None
    return append_path


def audio_adjust_append_fields(path: Path, append_path: Path) -> dict[str, Any]:
    root = media_workspace_root(path)
    if root is not None:
        return {"version": 2, "relative_to": "workspace", "append": append_path.relative_to(root).as_posix()}
    return {"version": 1, "append": append_path.name}


def write_audio_adjust_delay_manifest(path: Path, append_path: Path, delta_seconds: float) -> None:
    """Atomically record the append source used to preserve a positive delay."""
    manifest = audio_adjust_delay_manifest_path(path)
    payload = {**audio_adjust_append_fields(path, append_path), "delay_ms": round(delta_seconds * 1000)}
    try:
        atomic_write_private_text(manifest, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    except OSError as exc:
        raise UserVisibleError(ui_text("error_file_prepare_failed", name=manifest.name, error=exc)) from exc


def remove_audio_adjust_delay_manifest(path: Path) -> None:
    try:
        audio_adjust_delay_manifest_path(path).unlink(missing_ok=True)
    except OSError as exc:
        raise UserVisibleError(
            ui_text("error_file_prepare_failed", name=path.name, error=exc)
        ) from exc


def discover_media_track_paths(media_dir: Path) -> list[Path]:
    roots = [media_dir]
    if workspace_layout(media_dir) is not None:
        # All three kinds resolve to the same root in v2.  Never yield three
        # copies of each track to the muxer.
        roots = list(dict.fromkeys(workspace_directory(media_dir, kind) for kind in ("video", "audio", "subtitle")))
    return sorted(
        (path for root in roots if root.is_dir() for path in root.iterdir() if is_media_track_path(path)),
        key=lambda item: item.name.lower(),
    )


def extracted_track_timestamps_path(path: Path) -> Path:
    return _workspace.control_path(path, ".timestamps.txt")


def extracted_track_timing_manifest_path(path: Path) -> Path:
    return _workspace.control_path(path, ".gtmce-timing.json")


def read_extracted_track_timing(path: Path, *, media_path: Path | None = None) -> dict[str, Any] | None:
    """Validate saved timing and read only the first packet for a cheap preview.

    media_path is used only to display the original retained by Audio Adjust;
    muxing always validates the actual input file.
    """
    try:
        manifest = json.loads(extracted_track_timing_manifest_path(path).read_text(encoding="utf-8"))
        info = (media_path or path).stat()
        timestamps = extracted_track_timestamps_path(path)
        timestamp_info = timestamps.stat()
        if (
            not isinstance(manifest, dict)
            or manifest.get("version") != 1
            or manifest.get("size") != info.st_size
            or manifest.get("mtime_ns") != info.st_mtime_ns
            or manifest.get("timestamps_size") != timestamp_info.st_size
            or manifest.get("timestamps_mtime_ns") != timestamp_info.st_mtime_ns
        ):
            return None
        with timestamps.open(encoding="utf-8") as handle:
            if handle.readline().strip() not in {"# timestamp format v2", "# timecode format v2"}:
                return None
            for line in handle:
                value = line.strip()
                if value and not value.startswith("#"):
                    first = Decimal(value)
                    if not first.is_finite():
                        return None
                    manifest["first_timestamp_ms"] = first
                    manifest["codec_delay_ns"] = int(manifest.get("codec_delay_ns", 0))
                    return manifest
    except (OSError, ValueError, TypeError, InvalidOperation):
        pass
    return None


def read_timestamp_map(path: Path) -> list[float]:
    with path.open(encoding="utf-8") as handle:
        return [float(line) for line in handle if line.strip() and not line.startswith("#")]


@dataclass(frozen=True)
class AudioGaps:
    timestamps: Path
    count: int
    missing_ms: float


def audio_source_gaps(source: Path) -> AudioGaps | None:
    """Find missing packets or a late start in an original audio track.

    Raw tracks simply continue after lost packets. Decoding one without its
    timestamp map closes every gap, so the sound runs ahead a little more each
    time. Broadcast recordings can lose many seconds this way.
    """
    # WAV is not split into the packets which the timestamp map describes.
    if source.suffix.lower() == ".wav":
        return None
    try:
        original = audio_adjust_original_path(source) if source.stem.endswith(".source") else source
        if read_extracted_track_timing(original, media_path=source) is None:
            return None
        timestamps = extracted_track_timestamps_path(original)
        times = read_timestamp_map(timestamps)
    except (OSError, ValueError, UserVisibleError):
        return None
    if len(times) < 3:
        return None
    steps = [after - before for before, after in zip(times, times[1:])]
    usual = sorted(steps)[len(steps) // 2]
    # Repeated timestamps come from laced blocks and do not locate the packets.
    if usual <= 0 or sum(step < usual - 10 for step in steps) * 100 > len(steps):
        return None
    gaps = [step - usual for step in steps if step - usual > 10]
    if not gaps and times[0] <= 10:
        return None
    return AudioGaps(timestamps, len(gaps), sum(gaps))


def audio_adjust_source_timing(path: Path) -> dict[str, Any] | None:
    """Show original timing even after an edit, without reusing it for muxing."""
    backup = find_audio_adjust_source_backup(path)
    if backup is not None:
        try:
            original = audio_adjust_original_path(backup)
        except UserVisibleError:
            return None
        return read_extracted_track_timing(original, media_path=backup)
    return read_extracted_track_timing(path)


def source_video_start_ms(media_dir: Path) -> Decimal | None:
    for path in discover_media_track_paths(media_dir):
        if media_kind_from_path(path) == "video":
            timing = read_extracted_track_timing(path)
            if timing is not None:
                return timing["first_timestamp_ms"]
            # Do not silently compare against a different video track.
            return None
    return None


def format_source_timestamp(value: Decimal | None) -> str:
    if value is None:
        return "—"
    milliseconds = int(abs(value).quantize(Decimal("1")))
    seconds, ms = divmod(milliseconds, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{'−' if value < 0 else ''}{hours:02d}:{minutes:02d}:{seconds:02d}.{ms:03d}"


def format_source_offset(value: Decimal | None, reference: Decimal | None) -> str:
    if value is None or reference is None:
        return "—"
    difference = value - reference
    return f"{difference:+.3f}".rstrip("0").rstrip(".")


def timestamp_stretch_factor(stretch_by: str) -> Decimal:
    numerator, _, denominator = (stretch_by or "1").partition("/")
    factor = Decimal(numerator) / Decimal(denominator or "1")
    if not factor.is_finite() or factor <= 0:
        raise ValueError("Invalid timestamp stretch factor")
    return factor


def adjusted_extracted_timestamps(path: Path, offset_ms: int, stretch_by: str) -> Path:
    """External timestamps override --sync, so apply adjustments to the map."""
    timestamps = extracted_track_timestamps_path(path)
    if offset_ms == 0 and not stretch_by:
        return timestamps.resolve()
    try:
        factor = timestamp_stretch_factor(stretch_by)
        lines = []
        with timestamps.open(encoding="utf-8") as handle:
            for line in handle:
                value = line.strip()
                if not value or value.startswith("#"):
                    lines.append(value)
                else:
                    lines.append(format(Decimal(value) * factor + offset_ms, "f"))
        # Immutable per-adjustment names also protect an active mux from a
        # subsequent track preview/config generation with different settings.
        digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:16]
        adjusted = extracted_track_timestamps_path(path).with_name(f".{path.name}.{digest}.mux.timestamps.txt")
        if not adjusted.exists():
            atomic_write_private_text(adjusted, "\n".join(lines) + "\n")
        return adjusted.resolve()
    except (OSError, ValueError, InvalidOperation, ZeroDivisionError) as exc:
        raise UserVisibleError(ui_text("error_file_prepare_failed", name=timestamps.name, error=exc)) from exc


def write_extracted_track_timing(output_dir: Path, items: list[ExtractItem]) -> None:
    """Commit timing sidecars only after a successful extraction."""
    for item in items:
        if not item.selected or item.kind != "track" or item.track_type not in {"audio", "video"}:
            continue
        path = extracted_item_output_path(output_dir, item)
        timestamps = extracted_track_timestamps_path(path)
        if not path.is_file() or not timestamps.is_file():
            continue
        info = path.stat()
        timestamp_info = timestamps.stat()
        atomic_write_private_text(
            extracted_track_timing_manifest_path(path),
            json.dumps({
                "version": 1,
                "size": info.st_size,
                "mtime_ns": info.st_mtime_ns,
                "timestamps_size": timestamp_info.st_size,
                "timestamps_mtime_ns": timestamp_info.st_mtime_ns,
                "codec_delay_ns": item.codec_delay_ns,
                "source_fps": item.source_fps,
                "source_default_duration_ns": item.source_default_duration_ns,
            }, ensure_ascii=False, indent=2) + "\n",
        )


def reset_extracted_track_timing(item: TrackItem) -> None:
    """Undo automatic settings before reloading a generated template."""
    timing = item.track.pop("gtmceSourceTiming", None)
    if not isinstance(timing, dict):
        return
    if item.track.get("timestamps") == timing.get("timestamps"):
        item.track.pop("timestamps", None)
    if str(item.track.get("delay") or "") == timing.get("effective_delay"):
        base_delay = timing.get("base_delay", "")
        if base_delay:
            item.track["delay"] = base_delay
        else:
            item.track.pop("delay", None)


def apply_extracted_track_timing(items: list[TrackItem]) -> None:
    """Reuse source timestamps only for untouched, standalone raw tracks."""
    saved: dict[int, tuple[Path, dict[str, Any], int]] = {}
    for item in items:
        if item.append_paths or track_type_value(item) not in {0, 1} or item.track.get("timestamps"):
            continue
        path = item.path
        timestamps = extracted_track_timestamps_path(path)
        manifest = read_extracted_track_timing(path)
        if manifest is None:
            continue
        try:
            # Raw audio formats cannot retain Matroska's CodecDelay header.
            # Ogg/Opus keep their own pre-skip, so do not compensate it twice.
            codec_delay_ns = int(manifest.get("codec_delay_ns", 0))
            codec_delay_ms = (
                round(codec_delay_ns / 1_000_000)
                if path.suffix.lower() in {".aac", ".ac3", ".eac3", ".ec3", ".dts", ".dtshd", ".mp2", ".mp3", ".thd", ".truehd"}
                else 0
            )
        except (OSError, ValueError, TypeError):
            continue
        saved[id(item)] = (timestamps.resolve(), manifest, codec_delay_ms)

    # Negative --sync offsets cause mkvmerge to discard leading raw packets.
    # Move the common timeline forward instead, preserving all media and the
    # relative timing of video, other audio tracks and subtitles alike.
    origin_bias_ms = max([0, *(data[2] for data in saved.values())])
    for item in items:
        data = saved.get(id(item))
        if data is None and (not origin_bias_ms or item.track.get("timestamps")):
            continue
        codec_delay_ms = data[2] if data else 0
        base_delay = str(item.track.get("delay") or "")
        offset_ms = origin_bias_ms - codec_delay_ms
        try:
            effective_delay = str(int(base_delay or 0) + offset_ms) if offset_ms else base_delay
        except ValueError:
            continue
        if data:
            item.track["timestamps"] = str(adjusted_extracted_timestamps(
                item.path, int(effective_delay or 0), str(item.track.get("stretchBy") or "").strip(),
            ))
            item.track.pop("defaultDuration", None)
        if effective_delay:
            item.track["delay"] = effective_delay
        item.track["gtmceSourceTiming"] = {
            "timestamps": item.track.get("timestamps"),
            "source_fps": str(data[1].get("source_fps") or "") if data else "",
            "source_default_duration_ns": data[1].get("source_default_duration_ns", 0) if data else 0,
            "base_delay": base_delay,
            "effective_delay": effective_delay,
            "origin_bias_ms": origin_bias_ms,
        }


def muxed_source_video_duration_ns(item: TrackItem) -> int:
    timing = item.track.get("gtmceSourceTiming", {})
    if not timing.get("timestamps"):
        return 0
    duration = timing.get("source_default_duration_ns")
    if type(duration) is not int or duration <= 0:
        # Older extraction manifests store the formatted frame rate only.
        rate = str(timing.get("source_fps") or "")
        fps = COMMON_FPS_RATES.get(rate) or parse_fps_rate(rate)
        if not math.isfinite(fps) or fps <= 0:
            return 0
        duration = int(1_000_000_000 / fps)
    stretch_by = str(item.track.get("stretchBy") or "").strip()
    return int(Decimal(duration) * timestamp_stretch_factor(stretch_by))


def video_has_separate_fields(item: TrackItem, duration_ns: int) -> bool:
    """Whether the timestamp map has a block per field, not per frame (1080i TV)."""
    if duration_ns <= 0:
        return False
    try:
        times = read_timestamp_map(Path(str(item.track.get("timestamps") or "")))
    except (OSError, ValueError):
        return False
    span = times[-1] - times[0] if len(times) > 1 else 0
    return span > 0 and 1.05 < (len(times) - 1) * duration_ns / 1_000_000 / span < 2.1


def append_part_number(path: Path) -> tuple[str, int] | None:
    match = re.fullmatch(r"(.+)\.([1-9]\d*)", path.stem)
    if match is None:
        return None
    return match.group(1), int(match.group(2))


def discover_media_track_paths_with_appends(
    media_dir: Path,
) -> tuple[list[Path], dict[str, tuple[Path, ...]], set[str]]:
    paths = discover_media_track_paths(media_dir)
    by_name = {path.name.lower(): path for path in paths}
    grouped: dict[str, list[tuple[int, Path]]] = {}

    for path in paths:
        parsed = append_part_number(path)
        if parsed is None:
            continue
        base_stem, number = parsed
        base_name = f"{base_stem}{path.suffix}".lower()
        base_path = by_name.get(base_name)
        if base_path is None:
            continue
        if media_kind_from_path(base_path) != media_kind_from_path(path):
            continue
        if media_kind_from_path(path) == "subtitle":
            continue
        grouped.setdefault(base_path.name.lower(), []).append((number, path))

    append_paths_by_base: dict[str, tuple[Path, ...]] = {}
    append_names: set[str] = set()
    for base_name, parts in grouped.items():
        if not any(number == 1 for number, _ in parts):
            continue
        ordered_parts = tuple(
            path for _, path in sorted(parts, key=lambda item: (item[0], item[1].name.lower()))
        )
        append_paths_by_base[base_name] = ordered_parts
        append_names.update(path.name.lower() for path in ordered_parts)

    # Positive delays are stored as a tiny encoded-silence file plus the
    # untouched source audio. The manifest makes that pair one logical track
    # for every future MKV build, without re-encoding the full audio stream.
    for path in paths:
        if media_kind_from_path(path) != "audio":
            continue
        managed_append = read_audio_adjust_delay_append_path(path)
        if managed_append is None:
            continue
        existing = append_paths_by_base.get(path.name.lower(), ())
        append_paths_by_base[path.name.lower()] = (managed_append, *(part for part in existing if part != managed_append))
        if managed_append.parent == path.parent and append_part_number(managed_append) is not None:
            append_names.add(managed_append.name.lower())

    root_paths = [path for path in paths if path.name.lower() not in append_names]
    return root_paths, append_paths_by_base, append_names


def normalise_append_paths_for_track(base_path: Path, append_paths: tuple[Path, ...] | list[Path]) -> tuple[Path, ...]:
    base_kind = media_kind_from_path(base_path)
    if base_kind not in {"audio", "video"}:
        return ()

    base_suffix = base_path.suffix.lower()
    base_key = path_identity_key(base_path)
    result: list[Path] = []
    seen: set[str] = set()
    for raw_path in append_paths:
        path = Path(raw_path).expanduser()
        if path.exists():
            path = path.resolve()
        if not path.is_file():
            raise UserVisibleError(ui_text("error_track_file_not_found", path=path))
        key = path_identity_key(path)
        if key == base_key:
            raise UserVisibleError(ui_text("error_append_audio_self"))
        if key in seen:
            continue
        if media_kind_from_path(path) != base_kind or path.suffix.lower() != base_suffix:
            raise UserVisibleError(ui_text("error_append_audio_type", name=base_path.name))
        result.append(path)
        seen.add(key)
    return tuple(result)


def infer_video_fps_from_text(value: str) -> str:
    pattern = (
        r"(?:^|[._\-\s])"
        r"(24000/1001|30000/1001|60000/1001|23\.976|23\.98|24|25|29\.970|29\.97|30|50|59\.940|59\.94|60)"
        r"(?:$|[._\-\s])"
    )
    match = re.search(pattern, str(value or ""), flags=re.IGNORECASE)
    return match.group(1) if match else ""


def infer_video_fps_from_filename(path: Path) -> str:
    # Raw elementary streams such as und.25.h264 / und.24000-1001.h265 do not
    # always expose FPS through ffprobe/mkvmerge. Prefer explicit FPS tokens in
    # the actual raw video filename before falling back to metadata probing.
    if media_kind_from_path(path) != "video" and path.suffix.lower() not in VIDEO_CONTAINER_EXTENSIONS:
        return ""
    fps = infer_video_fps_from_text(path.stem)
    if fps:
        return fps
    # Some release folders keep the FPS only in the parent/title folder name.
    return infer_video_fps_from_text(path.parent.name)


def track_type_for_kind(kind: str) -> int:
    return {"audio": 0, "video": 1, "subtitle": 2}[kind]


def file_type_for_kind(kind: str) -> int:
    return {"audio": 2, "video": 4, "subtitle": 27}[kind]


def infer_subtitle_track_flags(
    path: Path, unknown_language: str = MUX_UNKNOWN_LANGUAGE,
) -> dict[str, Any]:
    tokens = {token for token in re.split(r"[._\-\s]+", path.stem.lower()) if token}
    forced = bool(tokens & {"forced", "force", "forc"})
    sdh = bool(tokens & {"sdh", "hi", "cc", "hearing"})
    name_parts = []
    generated_name = generated_subtitle_track_name(path)
    if generated_name:
        name_parts.append(generated_name)
    if forced:
        name_parts.append("Forced")
    if sdh:
        name_parts.append("SDH")
    name = " ".join(name_parts)
    return {
        "language": infer_language_from_filename(path, unknown_language),
        "name": name,
        "nameWasPresent": bool(name),
        "defaultTrackFlag": False,
        "defaultTrackFlagWasSet": True,
        "forcedTrackFlag": 1 if forced else 0,
        "forcedTrackFlagWasSet": True,
        "hearingImpairedFlag": sdh,
        "hearingImpairedFlagWasSet": True,
        "originalFlag": False,
        "originalFlagWasSet": True,
    }


def apply_subtitle_name_from_filename(entry: dict[str, Any], path: Path) -> None:
    if not is_subtitle_entry(entry):
        return
    track = entry.get("tracks", {}).get("0", {})
    if track.get("name"):
        return
    inferred = infer_subtitle_track_flags(path)
    if inferred["name"]:
        track["name"] = inferred["name"]
        track["nameWasPresent"] = True


def apply_track_metadata_from_filename(entry: dict[str, Any], path: Path, unknown_language: str = MUX_UNKNOWN_LANGUAGE) -> None:
    kind = media_kind_from_path(path)
    if kind is None:
        return
    track = entry.setdefault("tracks", {}).setdefault("0", {})
    track["type"] = track_type_for_kind(kind)
    track["language"] = infer_language_from_filename(path, unknown_language)
    if kind == "video":
        fps = detect_video_fps_from_media_path(path)
        if fps:
            track["defaultDuration"] = normalize_video_fps(fps)
    if kind == "subtitle":
        track.update(infer_subtitle_track_flags(path, unknown_language))


def template_entries_for_kind(config: dict[str, Any], kind: str, suffix: str) -> list[dict[str, Any]]:
    files = config.get("input", {}).get("files", {})
    target_type = track_type_for_kind(kind)
    entries = []
    for _, entry in numbered_entries(files):
        track = entry.get("tracks", {}).get("0", {})
        if track.get("type") != target_type:
            continue
        entries.append(entry)

    same_extension = [
        entry
        for entry in entries
        if Path(str(entry.get("fileName", ""))).suffix.lower() == suffix
    ]
    return same_extension or entries


def make_minimal_track_entry(path: Path, object_id_seed: int, unknown_language: str = MUX_UNKNOWN_LANGUAGE) -> tuple[dict[str, Any], int]:
    kind = media_kind_from_path(path)
    if kind is None:
        raise UserVisibleError(ui_text("error_unsupported_track_type", name=path.name))

    track: dict[str, Any] = {
        "id": 0,
        "objectID": object_id_seed + 1,
        "type": track_type_for_kind(kind),
        "language": infer_language_from_filename(path, unknown_language),
        "muxThis": True,
        "trackEnabledFlag": 1,
        "trackEnabledFlagWasSet": True,
    }
    fps = detect_video_fps_from_media_path(path)
    if kind == "video" and fps:
        track["defaultDuration"] = normalize_video_fps(fps)
    if kind == "subtitle":
        track.update(infer_subtitle_track_flags(path, unknown_language))

    entry = {
        "additionalPart": False,
        "fileName": str(path),
        "objectID": object_id_seed,
        "tracks": {"0": track, "numberOfEntries": 1},
        "type": file_type_for_kind(kind),
    }
    return entry, object_id_seed + 2


def make_track_entry_from_path(
    config: dict[str, Any], path: Path, object_id_seed: int, unknown_language: str = MUX_UNKNOWN_LANGUAGE,
) -> tuple[dict[str, Any], int]:
    kind = media_kind_from_path(path)
    if kind is None:
        raise UserVisibleError(ui_text("error_unsupported_track_type", name=path.name))

    templates = template_entries_for_kind(config, kind, path.suffix.lower())
    if templates:
        entry = copy.deepcopy(templates[0])
        entry["fileName"] = str(path)
        entry["objectID"] = object_id_seed
        track = entry.setdefault("tracks", {}).setdefault("0", {})
        entry["tracks"]["numberOfEntries"] = 1
        track["id"] = int(track.get("id", 0) or 0)
        track["objectID"] = object_id_seed + 1
        track["type"] = track_type_for_kind(kind)
        track["language"] = infer_language_from_filename(path, unknown_language)
        track["muxThis"] = True
        if kind == "video":
            fps = detect_video_fps_from_media_path(path)
            if fps:
                track["defaultDuration"] = normalize_video_fps(fps)
        if kind == "subtitle":
            track.update(infer_subtitle_track_flags(path, unknown_language))
        return entry, object_id_seed + 2

    return make_minimal_track_entry(path, object_id_seed, unknown_language)


def discover_auto_attachment_paths(media_dir: Path) -> list[Path]:
    paths: list[Path] = []
    used: set[str] = set()

    for name in STANDARD_ATTACHMENT_NAMES:
        path = workspace_file_path(media_dir, name, "artwork")
        if path.exists() and path.is_file():
            paths.append(path)
            used.add(str(path.resolve()).lower())

    layout = workspace_layout(media_dir)
    organized = layout is not None
    attachment_root = workspace_directory(media_dir, "artwork")
    if not attachment_root.is_dir():
        return paths
    flat_layout = layout is not None and layout["version"] >= 2
    # In v2 artwork lives beside media tracks. Never recurse through the
    # workspace root: doing so would attach audio, video and .gtmce sidecars
    # to the remux as Matroska attachments.
    candidates = (attachment_root.iterdir() if flat_layout else attachment_root.rglob("*"))
    for path in sorted(candidates, key=lambda item: str(item).lower()):
        if not path.is_file():
            continue
        if flat_layout and not path.resolve().is_relative_to(media_dir.resolve()):
            continue
        if flat_layout and path.suffix.lower() not in IMAGE_ATTACHMENT_EXTENSIONS | FONT_ATTACHMENT_EXTENSIONS:
            continue
        if not organized and path.suffix.lower() not in FONT_ATTACHMENT_EXTENSIONS:
            continue
        key = str(path.resolve()).lower()
        if key in used:
            continue
        paths.append(path)
        used.add(key)

    if flat_layout:
        # Non-image MKV attachments (such as font files, XML or text files)
        # are retained under metadata/üstveri. Only recorded extracted files
        # and font files are candidates, never arbitrary metadata sidecars.
        metadata_root = workspace_directory(media_dir, "metadata")
        attachment_names = read_extracted_attachment_names(media_dir)
        if metadata_root.is_dir():
            for path in sorted(metadata_root.iterdir(), key=lambda item: item.name.casefold()):
                if (not path.is_file() or path.suffix.casefold() not in FONT_ATTACHMENT_EXTENSIONS
                        and path.name not in attachment_names):
                    continue
                if not path.resolve().is_relative_to(media_dir.resolve()):
                    continue
                key = str(path.resolve()).lower()
                if key not in used:
                    paths.append(path)
                    used.add(key)

    return paths


def read_extracted_attachment_names(media_dir: Path) -> set[str]:
    """Only trust a list of basenames within this workspace's metadata dir."""
    manifest = media_dir / ".gtmce" / "extracted-attachments.json"
    try:
        names = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    if not isinstance(names, list):
        return set()
    return {name for name in names if isinstance(name, str) and name not in {".", ".."}
            and Path(name).name == name and not name.startswith(".")}


def record_extracted_attachments(media_dir: Path, items: list[ExtractItem]) -> None:
    """Remember non-image attachments after successful extraction for remux."""
    layout = workspace_layout(media_dir)
    if layout is None or layout["version"] < 2:
        return
    selected = [item for item in items if item.selected and item.kind == "attachment"]
    if not selected:
        return
    metadata_root = workspace_directory(media_dir, "metadata")
    remembered = read_extracted_attachment_names(media_dir)
    for item in selected:
        path = extracted_item_output_path(media_dir, item)
        if path.parent == metadata_root and path.is_file():
            remembered.add(path.name)
    manifest = workspace_directory(media_dir, "control", create=True) / "extracted-attachments.json"
    atomic_write_private_text(manifest, json.dumps(sorted(remembered), ensure_ascii=False, indent=2) + "\n")


def attachment_mime_type(path: Path) -> str:
    suffix = path.suffix.lower()
    font_mimes = {
        ".ttf": "font/ttf",
        ".otf": "font/otf",
        ".ttc": "font/collection",
        ".otc": "font/collection",
        ".woff": "font/woff",
        ".woff2": "font/woff2",
    }
    return font_mimes.get(suffix) or guess_mime_type(path)


def create_auto_template_config(media_dir: Path) -> dict[str, Any]:
    config = base_template_config()
    entries: list[dict[str, Any]] = []
    seed = 1
    root_paths, _, _ = discover_media_track_paths_with_appends(media_dir)
    for path in root_paths:
        entry, seed = make_minimal_track_entry(path, seed)
        entries.append(entry)

    input_section = config["input"]
    input_section["files"] = rebuild_numbered_section(input_section["files"], entries)
    input_section["firstInputFileName"] = str(entries[0]["fileName"]) if entries else ""
    input_section["trackOrder"] = [
        entry["tracks"]["0"]["objectID"]
        for entry in entries
        if entry.get("tracks", {}).get("0", {}).get("objectID") is not None
    ]

    attachments = []
    for path in discover_auto_attachment_paths(media_dir):
        attachments.append(
            {
                "MIMEType": attachment_mime_type(path),
                "description": "",
                "fileName": str(path),
                "name": path.name,
                "style": 1,
            }
        )
    input_section["attachments"] = rebuild_numbered_section(
        input_section["attachments"],
        attachments,
    )
    return config


def make_extra_subtitle_entry(
    config: dict[str, Any],
    path: Path,
    object_id_seed: int,
) -> tuple[dict[str, Any], int]:
    files = config.get("input", {}).get("files", {})
    subtitle_templates = [entry for _, entry in numbered_entries(files) if is_subtitle_entry(entry)]
    if not subtitle_templates:
        raise UserVisibleError(ui_text("error_extra_subtitle_template_missing"))

    same_extension = [
        entry
        for entry in subtitle_templates
        if Path(str(entry.get("fileName", ""))).suffix.lower() == path.suffix.lower()
    ]
    entry = copy.deepcopy((same_extension or subtitle_templates)[0])
    entry["fileName"] = str(path)
    entry["objectID"] = object_id_seed

    track = entry["tracks"]["0"]
    track.update(infer_subtitle_track_flags(path))
    track["objectID"] = object_id_seed + 1
    return entry, object_id_seed + 2


def assign_track_file_ids(items: list[TrackItem]) -> None:
    file_id = 0
    for item in items:
        item.file_id = file_id
        file_id += 1 + len(item.append_paths)


def discover_track_items(
    config: dict[str, Any],
    media_dir: Path,
    include_extra_subtitles: bool,
    unknown_language: str = MUX_UNKNOWN_LANGUAGE,
) -> tuple[list[TrackItem], list[str], list[str]]:
    files = config.get("input", {}).get("files", {})
    root_paths, append_paths_by_base, append_names = discover_media_track_paths_with_appends(
        media_dir
    )

    items: list[TrackItem] = []
    missing_optional: list[str] = []
    missing_required: list[str] = []
    used_names: set[str] = set()

    for index, entry in numbered_entries(files):
        name = basename_from_config_path(str(entry.get("fileName", "")))
        if not name:
            continue
        candidate = workspace_file_path(media_dir, name)
        if candidate.name.lower() in append_names:
            continue
        if candidate.exists():
            copied = copy.deepcopy(entry)
            copied["fileName"] = str(candidate)
            apply_track_metadata_from_filename(copied, candidate, unknown_language)
            apply_subtitle_name_from_filename(copied, candidate)
            append_paths = append_paths_by_base.get(candidate.name.lower(), ())
            items.append(
                TrackItem(copied, candidate, index, append_paths=append_paths)
            )
            used_names.add(candidate.name.lower())
            used_names.update(path.name.lower() for path in append_paths)
        else:
            missing_optional.append(name)

    seed = next_object_id(config)
    for path in root_paths:
        if path.name.lower() in used_names:
            continue
        if path.suffix.lower() in SUBTITLE_EXTENSIONS and not include_extra_subtitles:
            continue
        entry, seed = make_track_entry_from_path(config, path, seed, unknown_language)
        append_paths = append_paths_by_base.get(path.name.lower(), ())
        items.append(
            TrackItem(entry, path, None, is_extra=True, append_paths=append_paths)
        )
        used_names.add(path.name.lower())
        used_names.update(part.name.lower() for part in append_paths)

    assign_track_file_ids(items)

    return items, missing_optional, missing_required


def append_additional_mux_tracks(
    config: dict[str, Any],
    items: list[TrackItem],
    additional_tracks: list[AdditionalMuxTrack],
    unknown_language: str = MUX_UNKNOWN_LANGUAGE,
) -> None:
    seed = next_object_id_for_items(config, items)
    for additional in additional_tracks:
        path = additional.path.expanduser()
        if path.exists():
            path = path.resolve()
        if not path.is_file():
            raise UserVisibleError(ui_text("error_track_file_not_found", path=path))
        entry, seed = make_track_entry_from_path(config, path, seed, unknown_language)
        track = entry.setdefault("tracks", {}).setdefault("0", {})
        track["language"] = normalise_mux_language(additional.language, unknown_language)
        delay = normalise_mux_delay(additional.delay)
        if delay and track.get("type") in (0, 2):
            track["delay"] = delay
        elif "delay" in track:
            track.pop("delay", None)
        append_paths = normalise_append_paths_for_track(path, list(additional.append_paths))
        items.append(TrackItem(entry, path, None, is_extra=True, append_paths=append_paths))
    assign_track_file_ids(items)


def apply_mux_track_append_overrides(
    items: list[TrackItem],
    append_overrides: dict[str, tuple[Path, ...]],
) -> None:
    if not append_overrides:
        return
    for item in items:
        append_paths = append_overrides.get(path_identity_key(item.path))
        if append_paths is None:
            continue
        item.append_paths = normalise_append_paths_for_track(item.path, list(append_paths))


def remove_items_consumed_as_appends(items: list[TrackItem]) -> list[TrackItem]:
    """Drop files that are already consumed as append parts of another item.

    Manual append selection must behave like mkvmerge's ``base + append`` input:
    the append file participates in the base track chain and must not also be
    emitted as an independent track.
    """
    append_source_keys = {
        path_identity_key(append_path)
        for item in items
        for append_path in item.append_paths
    }
    if not append_source_keys:
        return items
    return [
        item for item in items
        if path_identity_key(item.path) not in append_source_keys
    ]


def apply_mux_track_language_overrides(
    items: list[TrackItem],
    language_overrides: dict[str, str],
    unknown_language: str = MUX_UNKNOWN_LANGUAGE,
) -> None:
    if not language_overrides:
        return
    for item in items:
        language = language_overrides.get(path_identity_key(item.path))
        if language is None:
            continue
        item.track["language"] = normalise_mux_language(language, unknown_language)


def apply_mux_track_delay_overrides(
    items: list[TrackItem],
    delay_overrides: dict[str, str],
) -> None:
    if not delay_overrides:
        return
    for item in items:
        delay = delay_overrides.get(path_identity_key(item.path))
        if delay is None:
            continue
        if track_type_value(item) not in (0, 2):
            item.track.pop("delay", None)
            continue
        normalised = normalise_mux_delay(delay)
        if normalised:
            item.track["delay"] = normalised
        else:
            item.track.pop("delay", None)


def apply_custom_track_order(
    ordered: list[TrackItem],
    track_order_keys: list[str],
) -> list[TrackItem]:
    if not track_order_keys:
        return ordered
    buckets: dict[str, list[TrackItem]] = {}
    for item in ordered:
        buckets.setdefault(path_identity_key(item.path), []).append(item)

    result: list[TrackItem] = []
    seen_ids: set[int] = set()
    for key in track_order_keys:
        bucket = buckets.get(key)
        if not bucket:
            continue
        item = bucket.pop(0)
        result.append(item)
        seen_ids.add(id(item))

    result.extend(item for item in ordered if id(item) not in seen_ids)
    return result


def prepare_mux_track_items(
    config: dict[str, Any],
    media_dir: Path,
    include_extra_subtitles: bool,
    unknown_language: str = MUX_UNKNOWN_LANGUAGE,
    additional_tracks: list[AdditionalMuxTrack] | None = None,
    language_overrides: dict[str, str] | None = None,
    delay_overrides: dict[str, str] | None = None,
    append_overrides: dict[str, tuple[Path, ...]] | None = None,
    excluded_track_keys: set[str] | None = None,
) -> tuple[list[TrackItem], list[str]]:
    items, missing_optional, _ = discover_track_items(
        config,
        media_dir,
        include_extra_subtitles,
        unknown_language,
    )
    append_additional_mux_tracks(
        config,
        items,
        list(additional_tracks or []),
        unknown_language,
    )
    apply_mux_track_append_overrides(items, dict(append_overrides or {}))
    excluded = set(excluded_track_keys or set())
    if excluded:
        items = [item for item in items if path_identity_key(item.path) not in excluded]
    # A manual append source is part of an *active* preceding track chain, not a
    # second standalone track. Apply user exclusions first so disabling the base
    # track does not accidentally hide a source that should become independent
    # again.
    items = remove_items_consumed_as_appends(items)
    for item in items:
        reset_extracted_track_timing(item)
    apply_mux_track_language_overrides(
        items,
        dict(language_overrides or {}),
        unknown_language,
    )
    apply_mux_track_delay_overrides(
        items,
        dict(delay_overrides or {}),
    )
    apply_extracted_track_timing(items)
    assign_track_file_ids(items)
    return items, missing_optional


def ordered_items(config: dict[str, Any], items: list[TrackItem]) -> list[TrackItem]:
    order = config.get("input", {}).get("trackOrder") or []
    by_object_id = {item.object_id: item for item in items if item.object_id is not None}
    ordered: list[TrackItem] = []

    for object_id in order:
        item = by_object_id.pop(object_id, None)
        if item is not None:
            ordered.append(item)

    remaining_template_items = [
        item for item in items if not item.is_extra and item not in ordered
    ]
    extra_items = [item for item in items if item.is_extra]
    return ordered + remaining_template_items + extra_items


def bool_arg(value: Any) -> str:
    return "1" if truthy_flag(value) else "0"


def add_if_present(args: list[str], option: str, track_id: int, value: Any) -> None:
    if value in (None, ""):
        return
    args.extend([option, f"{track_id}:{value}"])


def append_source_options(args: list[str], item: TrackItem) -> None:
    track = item.track
    track_id = int(track.get("id", 0))

    add_if_present(args, "--language", track_id, track.get("language"))

    name = track.get("name")
    if name:
        args.extend(["--track-name", f"{track_id}:{name}"])

    flags = [
        ("--default-track-flag", "defaultTrackFlag"),
        ("--forced-display-flag", "forcedTrackFlag"),
        ("--track-enabled-flag", "trackEnabledFlag"),
        ("--hearing-impaired-flag", "hearingImpairedFlag"),
        ("--visual-impaired-flag", "visualImpairedFlag"),
        ("--text-descriptions-flag", "textDescriptionsFlag"),
        ("--original-flag", "originalFlag"),
        ("--commentary-flag", "commentaryFlag"),
    ]
    for option, key in flags:
        if key in track:
            args.extend([option, f"{track_id}:{bool_arg(track.get(key))}"])

    add_if_present(args, "--sub-charset", track_id, track.get("characterSet"))
    add_if_present(args, "--timestamps", track_id, track.get("timestamps"))
    add_if_present(args, "--default-duration", track_id, track.get("defaultDuration"))

    delay = str(track.get("delay") or "").strip()
    stretch_by = str(track.get("stretchBy") or "").strip()
    if delay and not (track.get("gtmceSourceTiming") and track.get("timestamps")):
        sync_value = delay if not stretch_by else f"{delay},{stretch_by}"
        args.extend(["--sync", f"{track_id}:{sync_value}"])

    args.append(str(item.path))
    for append_path in item.append_paths:
        args.extend(["+", str(append_path)])


def append_to_mappings(items: list[TrackItem]) -> list[str]:
    mappings: list[str] = []
    for item in items:
        previous_file_id = item.file_id
        for offset, _ in enumerate(item.append_paths, start=1):
            append_file_id = item.file_id + offset
            mappings.append(f"{append_file_id}:0:{previous_file_id}:0")
            previous_file_id = append_file_id
    return mappings


def required_attachments(
    config: dict[str, Any],
    media_dir: Path,
    *,
    auto_paths: list[Path] | None = None,
) -> list[dict[str, Any]]:
    attachments = config.get("input", {}).get("attachments", {})
    if auto_paths is None:
        auto_paths = discover_auto_attachment_paths(media_dir)
    discovered_by_name: dict[str, Path] = {}
    for path in auto_paths:
        discovered_by_name.setdefault(path.name, path)
    result: list[dict[str, Any]] = []
    for _, attachment in numbered_entries(attachments):
        name = str(attachment.get("name") or basename_from_config_path(str(attachment.get("fileName", ""))))
        file_name = basename_from_config_path(str(attachment.get("fileName", name)))
        path = workspace_file_path(media_dir, file_name, "artwork")
        if not path.is_file():
            path = discovered_by_name.get(file_name, path)
        result.append(
            {
                "path": path,
                "name": name,
                "mime": attachment.get("MIMEType") or attachment_mime_type(path),
                "description": attachment.get("description") or "",
            }
        )
    return result


def discover_attachments(
    config: dict[str, Any],
    media_dir: Path,
) -> tuple[list[dict[str, Any]], list[str]]:
    result: list[dict[str, Any]] = []
    missing: list[str] = []
    used_names: set[str] = set()
    auto_paths = discover_auto_attachment_paths(media_dir)

    for attachment in required_attachments(config, media_dir, auto_paths=auto_paths):
        used_names.add(str(attachment["name"]).lower())
        if attachment["path"].is_file():
            result.append(attachment)
        else:
            missing.append(attachment["path"].name)

    for path in auto_paths:
        attachment_name = path.name
        if attachment_name.lower() in used_names:
            continue
        result.append(
            {
                "path": path,
                "name": attachment_name,
                "mime": attachment_mime_type(path),
                "description": "",
            }
        )
        used_names.add(attachment_name.lower())

    return result, missing


def guess_mime_type(path: Path) -> str:
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or "application/octet-stream"


def format_chapter_timestamp(total_seconds: float) -> str:
    milliseconds = int(round(total_seconds * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{milliseconds:03d}"


def chapter_end_minutes_from_duration_seconds(duration_seconds: float) -> str:
    if duration_seconds <= 0:
        return ""
    return str(max(1, int(math.ceil(duration_seconds / 60))))


def duration_seconds_from_identify_payload(payload: dict[str, Any]) -> float:
    durations = [
        parse_duration_seconds(payload.get("container", {}).get("properties", {}).get("duration"))
    ]
    for track in payload.get("tracks", []):
        durations.append(parse_duration_seconds(track.get("properties", {}).get("duration")))
    return max(durations, default=0.0)


def detect_chapter_end_minutes_for_source(source: Path) -> str:
    return chapter_end_minutes_from_duration_seconds(
        duration_seconds_from_identify_payload(identify_mkv(source))
    )


def detect_ffprobe_duration_seconds(
    path: Path,
    cancel_event: threading.Event | None = None,
    register_process: Callable[[subprocess.Popen[Any]], None] | None = None,
    unregister_process: Callable[[subprocess.Popen[Any]], None] | None = None,
) -> float:
    ffprobe = ffprobe_path(auto_install=False)
    if not ffprobe:
        return 0.0
    args = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=duration",
        "-of",
        "json",
        str(path),
    ]
    process = run_cancellable_capture(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=third_party_subprocess_env(),
        executable=third_party_subprocess_executable(args),
        cancel_event=cancel_event,
        register_process=register_process,
        unregister_process=unregister_process,
    )
    if process.returncode != 0:
        return 0.0
    try:
        payload = json.loads(process.stdout)
    except json.JSONDecodeError:
        return 0.0

    def ffprobe_seconds(value: Any) -> float:
        try:
            duration = float(str(value or "").strip())
        except ValueError:
            return 0.0
        return duration if duration > 0 else 0.0

    durations = [ffprobe_seconds(payload.get("format", {}).get("duration"))]
    for stream in payload.get("streams", []):
        durations.append(ffprobe_seconds(stream.get("duration")))
    return max(durations, default=0.0)


def detect_item_duration_seconds(
    item: TrackItem,
    cancel_event: threading.Event | None = None,
    register_process: Callable[[subprocess.Popen[Any]], None] | None = None,
    unregister_process: Callable[[subprocess.Popen[Any]], None] | None = None,
) -> float:
    if media_kind_from_path(item.path) == "audio":
        duration = detect_ffprobe_duration_seconds(
            item.path,
            cancel_event=cancel_event,
            register_process=register_process,
            unregister_process=unregister_process,
        )
        if duration > 0:
            return duration

    mkvmerge = third_party_tool_path("mkvmerge", required=False)
    if not mkvmerge:
        return 0.0
    args = [mkvmerge, "--identification-format", "json", "--identify", str(item.path)]
    process = run_cancellable_capture(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=third_party_subprocess_env(),
        executable=third_party_subprocess_executable(args),
        cancel_event=cancel_event,
        register_process=register_process,
        unregister_process=unregister_process,
    )
    if process.returncode > 1:
        return 0.0
    try:
        payload = json.loads(process.stdout)
    except json.JSONDecodeError:
        return 0.0

    return duration_seconds_from_identify_payload(payload)


def duration_detection_priority(item: TrackItem) -> tuple[int, str]:
    kind = media_kind_from_path(item.path)
    if kind == "audio":
        return 0, item.path.name.lower()
    if kind == "video":
        return 1, item.path.name.lower()
    return 2, item.path.name.lower()


def detect_media_duration_seconds(
    items: list[TrackItem],
    cancel_event: threading.Event | None = None,
    register_process: Callable[[subprocess.Popen[Any]], None] | None = None,
    unregister_process: Callable[[subprocess.Popen[Any]], None] | None = None,
) -> float:
    ordered = sorted(
        items,
        key=duration_detection_priority,
    )
    for item in ordered:
        duration = detect_item_duration_seconds(
            item,
            cancel_event=cancel_event,
            register_process=register_process,
            unregister_process=unregister_process,
        )
        if duration > 0:
            return duration
    return 0.0


def detect_chapter_end_minutes_for_media_dir(
    config: dict[str, Any],
    media_dir: Path,
    include_extra_subtitles: bool,
    tag_language: str = "",
    cancel_event: threading.Event | None = None,
    register_process: Callable[[subprocess.Popen[Any]], None] | None = None,
    unregister_process: Callable[[subprocess.Popen[Any]], None] | None = None,
) -> str:
    unknown_language = normalise_language(tag_language) if tag_language else MUX_UNKNOWN_LANGUAGE
    items, _, _ = discover_track_items(
        config,
        media_dir,
        include_extra_subtitles,
        unknown_language,
    )
    return chapter_end_minutes_from_duration_seconds(
        detect_media_duration_seconds(
            items,
            cancel_event=cancel_event,
            register_process=register_process,
            unregister_process=unregister_process,
        )
    )


def write_auto_chapters_file(
    path: Path,
    options: ChapterOptions,
    duration_seconds: float,
) -> Path:
    name = options.name.strip()
    if not name:
        raise UserVisibleError(ui_text("error_auto_chapter_name_required"))

    interval_minutes = parse_positive_minutes(
        options.interval_minutes,
        ui_text("field_chapter_interval"),
    )
    start_number = parse_chapter_start_number(options.start_number)
    end_minutes = parse_optional_positive_minutes(
        options.end_minutes,
        ui_text("field_chapter_end"),
    )
    if end_minutes is None:
        if duration_seconds <= 0:
            raise UserVisibleError(ui_text("error_auto_chapter_end_required"))
        end_minutes = duration_seconds / 60

    # Work in milliseconds to keep chapters on exact interval boundaries.
    interval_ms = round(interval_minutes * 60_000)
    end_ms = round(end_minutes * 60_000)
    if interval_ms <= 0:
        raise UserVisibleError(ui_text("error_minutes_positive", label=ui_text("field_chapter_interval")))
    current_ms = interval_ms * start_number
    if current_ms > end_ms:
        raise UserVisibleError(ui_text("error_chapter_start_after_end"))

    lines: list[str] = []
    chapter_number = start_number
    while current_ms <= end_ms:
        marker = f"CHAPTER{chapter_number:02d}"
        lines.append(f"{marker}={format_chapter_timestamp(current_ms / 1000)}")
        lines.append(f"{marker}NAME= {name} {chapter_number}")
        chapter_number += 1
        current_ms += interval_ms

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def resolve_chapter_path(
    config: dict[str, Any],
    media_dir: Path,
    items: list[TrackItem],
    options: ChapterOptions | None,
    cancel_event: threading.Event | None = None,
    register_process: Callable[[subprocess.Popen[Any]], None] | None = None,
    unregister_process: Callable[[subprocess.Popen[Any]], None] | None = None,
) -> tuple[Path | None, list[str]]:
    global_config = config.get("global", {})
    chapters_name = basename_from_config_path(str(global_config.get("chapters", "chapters.txt")))
    if not chapters_name:
        chapters_name = "chapters.txt"

    chapters_path = workspace_file_path(media_dir, chapters_name, "metadata", create=True)
    if chapters_path.exists():
        return chapters_path, []

    if options is not None and options.enabled:
        # Bitiş dakikası elle girildiyse büyük video dosyasını mkvmerge --identify ile tarama.
        # Bu ilk mux öncesi uzun beklemeyi engeller.
        if str(options.end_minutes or "").strip():
            duration_seconds = 0.0
        else:
            duration_seconds = detect_media_duration_seconds(
                items,
                cancel_event=cancel_event,
                register_process=register_process,
                unregister_process=unregister_process,
            )

        return write_auto_chapters_file(
            chapters_path,
            options,
            duration_seconds,
        ), []

    return None, [chapters_name]


def resolve_global_tags_path(
    config: dict[str, Any],
    media_dir: Path,
) -> tuple[Path | None, list[str]]:
    global_config = config.get("global", {})
    configured_value = str(global_config.get("globalTags") or "").strip()
    configured = bool(configured_value)
    tags_name = basename_from_config_path(configured_value) if configured else "tags.xml"
    if not tags_name:
        tags_name = "tags.xml"

    tags_path = workspace_file_path(media_dir, tags_name, "metadata")
    if tags_path.exists():
        return tags_path, []

    return None, [tags_name] if configured else []


def build_mkvmerge_args(
    config: dict[str, Any],
    media_dir: Path,
    output_path: Path,
    title: str,
    include_extra_subtitles: bool,
    video_fps: str = "",
    chapter_options: ChapterOptions | None = None,
    audio_language_order: str = "",
    subtitle_language_order: str = "",
    tag_language: str = "",
    additional_tracks: list[AdditionalMuxTrack] | None = None,
    track_order_keys: list[str] | None = None,
    language_overrides: dict[str, str] | None = None,
    delay_overrides: dict[str, str] | None = None,
    append_overrides: dict[str, tuple[Path, ...]] | None = None,
    excluded_track_keys: set[str] | None = None,
    cancel_event: threading.Event | None = None,
    register_process: Callable[[subprocess.Popen[Any]], None] | None = None,
    unregister_process: Callable[[subprocess.Popen[Any]], None] | None = None,
    *,
    source_video_durations: dict[int, int] | None = None,
    separate_field_tracks: set[int] | None = None,
) -> tuple[list[str], list[str]]:
    if cancel_event is not None and cancel_event.is_set():
        raise OperationCancelled(ui_text("log_operation_cancelled"))
    _unknown_language = normalise_language(tag_language) if tag_language else MUX_UNKNOWN_LANGUAGE
    mkvmerge = third_party_tool_path("mkvmerge")
    if not mkvmerge:
        raise UserVisibleError(ui_text("error_mkvmerge_missing"))

    items, missing_optional = prepare_mux_track_items(
        config,
        media_dir,
        include_extra_subtitles,
        _unknown_language,
        additional_tracks,
        language_overrides,
        delay_overrides,
        append_overrides,
        excluded_track_keys,
    )
    if cancel_event is not None and cancel_event.is_set():
        raise OperationCancelled(ui_text("log_operation_cancelled"))
    if not items:
        raise UserVisibleError(ui_text("error_mux_no_files"))
    apply_video_fps_override(items, video_fps)
    ordered = apply_default_track_preferences(
        config,
        items,
        audio_language_order,
        subtitle_language_order,
    )
    ordered = apply_custom_track_order(ordered, list(track_order_keys or []))
    if source_video_durations is not None:
        source_video_durations.clear()
        videos = (item for item in ordered if is_video_entry(item.entry))
        for track_number, item in enumerate(videos, start=1):
            duration = muxed_source_video_duration_ns(item)
            if duration > 0:
                source_video_durations[track_number] = duration
                if separate_field_tracks is not None and video_has_separate_fields(item, duration):
                    separate_field_tracks.add(track_number)

    attachments, missing_attachments = discover_attachments(config, media_dir)
    missing_optional.extend(missing_attachments)
    if cancel_event is not None and cancel_event.is_set():
        raise OperationCancelled(ui_text("log_operation_cancelled"))

    args = [mkvmerge, "--output", str(output_path)]
    if any(item.track.get("gtmceSourceTiming") for item in items):
        # Laced audio frames derive intermediate timestamps from sample counts;
        # standalone blocks preserve repeated/nonuniform source timestamps.
        args.append("--disable-lacing")
    if title:
        args.extend(["--title", title])

    global_config = config.get("global", {})
    tags_path, missing_tags = resolve_global_tags_path(config, media_dir)
    if tags_path is not None:
        args.extend(["--global-tags", str(tags_path)])
    else:
        missing_optional.extend(missing_tags)

    chapters_path, missing_chapters = resolve_chapter_path(
        config,
        media_dir,
        items,
        chapter_options,
        cancel_event=cancel_event,
        register_process=register_process,
        unregister_process=unregister_process,
    )
    if chapters_path is not None:
        chapter_language = (
            normalise_language(tag_language)
            if tag_language
            else str(global_config.get("chapterLanguage") or "")
        )
        if chapter_language:
            args.extend(["--chapter-language", chapter_language])
        args.extend(["--chapters", str(chapters_path)])
    else:
        missing_optional.extend(missing_chapters)

    if global_config.get("stopAfterVideoEnds"):
        args.append("--stop-after-video-ends")

    if ordered:
        track_order = ",".join(f"{item.file_id}:0" for item in ordered)
        args.extend(["--track-order", track_order])

    append_mappings = append_to_mappings(items)
    if append_mappings:
        args.extend(["--append-to", ",".join(append_mappings)])

    for attachment in attachments:
        if attachment["description"]:
            args.extend(["--attachment-description", attachment["description"]])
        args.extend(["--attachment-mime-type", attachment["mime"]])
        args.extend(["--attachment-name", attachment["name"]])
        args.extend(["--attach-file", str(attachment["path"])])

    for item in items:
        append_source_options(args, item)

    return args, sorted(set(missing_optional))


def build_mkvpropedit_video_duration_args(
    output_path: Path, durations: dict[int, int], separate_field_tracks: set[int] | None = None,
) -> list[str]:
    if not durations:
        return []
    # With a v2 timestamp file, mkvmerge derives DefaultDuration from the
    # quantized timestamps, even when given --default-duration. Restore only
    # the header after muxing so the original packet times remain intact.
    mkvpropedit = third_party_tool_path("mkvpropedit")
    if not mkvpropedit:
        raise UserVisibleError(ui_text("error_third_party_missing", name="mkvpropedit"))
    args = [mkvpropedit, str(output_path.resolve())]
    for track_number, duration in durations.items():
        args.extend(["--edit", f"track:v{track_number}", "--set", f"default-duration={duration}"])
    for track_number in sorted(separate_field_tracks or ()):
        # mkvmerge counts every field as a frame in the statistics tags, so
        # players and MediaInfo would show 25 fps video as 50 fps.
        args.extend(["--tags", f"track:v{track_number}:"])
    return args


def rebuild_numbered_section(
    original: dict[str, Any],
    entries: list[dict[str, Any]],
) -> dict[str, Any]:
    rebuilt = {
        key: copy.deepcopy(value)
        for key, value in original.items()
        if not key.isdigit() and key != "numberOfEntries"
    }
    for index, entry in enumerate(entries):
        rebuilt[str(index)] = entry
    rebuilt["numberOfEntries"] = len(entries)
    return rebuilt


def write_generated_config(
    config: dict[str, Any],
    media_dir: Path,
    output_path: Path,
    title: str,
    include_extra_subtitles: bool,
    video_fps: str = "",
    chapter_options: ChapterOptions | None = None,
    audio_language_order: str = "",
    subtitle_language_order: str = "",
    tag_language: str = "",
    additional_tracks: list[AdditionalMuxTrack] | None = None,
    track_order_keys: list[str] | None = None,
    language_overrides: dict[str, str] | None = None,
    delay_overrides: dict[str, str] | None = None,
    append_overrides: dict[str, tuple[Path, ...]] | None = None,
    excluded_track_keys: set[str] | None = None,
) -> Path:
    _unknown_language = normalise_language(tag_language) if tag_language else MUX_UNKNOWN_LANGUAGE
    items, _ = prepare_mux_track_items(
        config,
        media_dir,
        include_extra_subtitles,
        _unknown_language,
        additional_tracks,
        language_overrides,
        delay_overrides,
        append_overrides,
        excluded_track_keys,
    )
    apply_video_fps_override(items, video_fps)
    ordered = apply_default_track_preferences(
        config,
        items,
        audio_language_order,
        subtitle_language_order,
    )
    ordered = apply_custom_track_order(ordered, list(track_order_keys or []))
    generated = copy.deepcopy(config)
    generated.setdefault("global", {})
    generated["global"]["destination"] = str(output_path)
    generated["global"]["destinationAuto"] = str(output_path)
    generated["global"]["title"] = title
    if tag_language:
        generated["global"]["chapterLanguage"] = normalise_language(tag_language)

    chapter_path, _ = resolve_chapter_path(
        config,
        media_dir,
        items,
        chapter_options,
    )
    generated["global"]["chapters"] = str(chapter_path) if chapter_path is not None else ""
    tags_path, _ = resolve_global_tags_path(config, media_dir)
    generated["global"]["globalTags"] = str(tags_path) if tags_path is not None else ""

    input_section = generated.setdefault("input", {})
    input_section["firstInputFileName"] = str(items[0].path) if items else ""
    input_section["files"] = rebuild_numbered_section(
        input_section.get("files", {}),
        [copy.deepcopy(item.entry) for item in items],
    )
    input_section["trackOrder"] = [
        item.object_id for item in ordered if item.object_id is not None
    ]

    attachments = []
    for attachment in discover_attachments(config, media_dir)[0]:
        attachments.append(
            {
                "MIMEType": attachment["mime"],
                "description": attachment["description"],
                "fileName": str(attachment["path"]),
                "name": attachment["name"],
                "style": 1,
            }
        )
    input_section["attachments"] = rebuild_numbered_section(
        input_section.get("attachments", {}),
        attachments,
    )

    generated_path = (workspace_directory(media_dir, "control", create=True) / output_path.with_suffix(".generated.mtxcfg").name
                      if workspace_layout(media_dir) is not None else output_path.with_suffix(".generated.mtxcfg"))
    generated_path.write_text(
        json.dumps(generated, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return generated_path


class TMDBClient:
    def __init__(self, api_key: str, timeout: int = 30) -> None:
        self.api_key = api_key
        self.timeout = timeout

    def get_json(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        if not path.startswith("/") or path.startswith("//") or "://" in path:
            raise ValueError("invalid TMDB API path")
        params = dict(params)
        params["api_key"] = self.api_key
        query = urllib.parse.urlencode(params)
        url = f"{TMDB_API_BASE}{path}?{query}"
        request = urllib.request.Request(
            url,
            headers={"Accept": "application/json", "User-Agent": "g-tmce/1.0"},
        )
        try:
            with safe_urlopen(
                request,
                timeout=self.timeout,
                allowed_hosts=frozenset({"api.themoviedb.org"}),
            ) as response:
                return json.loads(read_response_limited(response, MAX_JSON_RESPONSE_BYTES).decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(body)
                message = payload.get("status_message") or body
            except json.JSONDecodeError:
                message = body or str(exc)
            raise UserVisibleError(
                ui_text("error_tmdb_request_failed", code=exc.code, message=message)
            ) from exc
        except urllib.error.URLError as exc:
            raise UserVisibleError(
                ui_text("error_tmdb_connection_failed", reason=exc.reason)
            ) from exc

    def search(
        self,
        media_type: str,
        query: str,
        year: str,
        language: str = "en-US",
    ) -> list[dict[str, Any]]:
        path = f"/search/{media_type}"
        params = {
            "query": query,
            "include_adult": "false",
            "language": language,
            "page": "1",
        }
        if year:
            if media_type == "movie":
                params["year"] = year
                params["primary_release_year"] = year
            else:
                params["first_air_date_year"] = year

        payload = self.get_json(path, params)
        results = payload.get("results") or []
        if results or not year:
            return results

        fallback_params = dict(params)
        fallback_params.pop("year", None)
        fallback_params.pop("primary_release_year", None)
        fallback_params.pop("first_air_date_year", None)
        return self.get_json(path, fallback_params).get("results") or []

    def search_multi(self, query: str, language: str) -> list[dict[str, Any]]:
        # TMDB text search itself spans original, translated and alternative
        # titles. ``language`` controls only localized response fields, so it
        # must never limit which title languages can be matched.
        results: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for search_query in tmdb_search_query_variants(query):
            payload = self.get_json(
                "/search/multi",
                {
                    "query": search_query,
                    "include_adult": "false",
                    "language": language,
                    "page": "1",
                },
            )
            for result in payload.get("results") or []:
                media_type = str(result.get("media_type") or "")
                result_id = str(result.get("id") or "")
                if media_type not in TMDB_MEDIA_TYPES or not result_id or not result_title(result):
                    continue
                if result_id in seen_ids:
                    continue
                seen_ids.add(result_id)
                results.append(result)
        return results

    def download_bytes(self, file_path: str) -> bytes:
        if not file_path.startswith("/") or file_path.startswith("//") or "://" in file_path:
            raise ValueError("invalid TMDB image path")
        url = f"{TMDB_IMAGE_BASE}{file_path}"
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "g-tmce/1.0"},
        )
        try:
            with safe_urlopen(
                request,
                timeout=self.timeout,
                allowed_hosts=frozenset({"image.tmdb.org"}),
            ) as response:
                return read_response_limited(response, MAX_IMAGE_RESPONSE_BYTES)
        except urllib.error.URLError as exc:
            raise UserVisibleError(
                ui_text("error_image_download_failed", reason=exc.reason)
            ) from exc


class OpenSubtitlesClient:
    def __init__(self, api_key: str, username: str = "", password: str = "", timeout: int = 30) -> None:
        self.api_key = api_key
        self.username = username
        self.password = password
        self.timeout = timeout

    def headers(self, token: str = "", *, json_body: bool = False) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Api-Key": self.api_key,
            "User-Agent": OPENSUBTITLES_USER_AGENT,
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if json_body:
            headers["Content-Type"] = "application/json"
        return headers

    def api_url(self, path: str, params: dict[str, str] | None = None, base_url: str = "") -> str:
        base = normalise_opensubtitles_base_url(base_url)
        query = urllib.parse.urlencode({key: value for key, value in (params or {}).items() if value != ""})
        return f"{base}{path}" + (f"?{query}" if query else "")

    def request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        payload: dict[str, Any] | None = None,
        token: str = "",
        base_url: str = "",
    ) -> dict[str, Any]:
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.api_url(path, params, base_url),
            data=data,
            headers=self.headers(token, json_body=payload is not None),
            method=method,
        )
        try:
            with safe_urlopen(
                request,
                timeout=self.timeout,
                allowed_hosts=frozenset({"opensubtitles.com"}),
                allowed_suffixes=(OPENSUBTITLES_ALLOWED_HOST_SUFFIX,),
            ) as response:
                value = json.loads(read_response_limited(response, MAX_JSON_RESPONSE_BYTES).decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            message = opensubtitles_error_message(body) or str(exc)
            raise OpenSubtitlesRequestError(exc.code, message) from exc
        except urllib.error.URLError as exc:
            raise UserVisibleError(
                ui_text("error_subtitle_connection_failed", reason=exc.reason)
            ) from exc
        except json.JSONDecodeError as exc:
            raise UserVisibleError(
                ui_text("error_subtitle_request_failed", code="JSON", message=exc)
            ) from exc
        if not isinstance(value, dict):
            raise UserVisibleError(
                ui_text("error_subtitle_request_failed", code="JSON", message="response is not an object")
            )
        return value

    def login(self) -> tuple[str, str]:
        if not self.username.strip() or not self.password:
            raise UserVisibleError(ui_text("error_subtitle_credentials_required"))
        payload = self.request_json(
            "POST",
            "/login",
            payload={
                "username": self.username.strip(),
                "password": self.password,
            },
        )
        token = str(payload.get("token") or "").strip()
        base_url = str(payload.get("base_url") or "").strip()
        if not token:
            raise UserVisibleError(
                ui_text("error_subtitle_request_failed", code="login", message="token missing")
            )
        return token, base_url

    def search(
        self,
        target: SubtitleSearchTarget,
        target_index: int,
        language: str,
        query: str,
        *,
        limit: int,
    ) -> list[SubtitleResult]:
        query = query.strip()
        search_target = (
            replace(target, query=query, source_name=query, output_stem=query)
            if query
            else target
        )
        results: list[SubtitleResult] = []
        seen_file_ids: set[int] = set()
        request_succeeded = False
        not_enough_parameters_error: OpenSubtitlesRequestError | None = None
        for params in opensubtitles_search_param_variants(search_target, language, query):
            try:
                payload = self.request_json("GET", "/subtitles", params=params)
            except OpenSubtitlesRequestError as exc:
                if opensubtitles_error_is_not_enough_parameters(exc):
                    not_enough_parameters_error = exc
                    continue
                raise
            request_succeeded = True
            data = payload.get("data") or []
            if not isinstance(data, list):
                continue

            for item in data:
                if not isinstance(item, dict):
                    continue
                attributes = item.get("attributes") or {}
                if not isinstance(attributes, dict):
                    continue
                if not opensubtitles_result_matches_target(search_target, attributes):
                    continue
                files = attributes.get("files") or []
                if not isinstance(files, list):
                    continue
                for file_info in files:
                    if not isinstance(file_info, dict):
                        continue
                    try:
                        file_id = int(file_info.get("file_id"))
                    except (TypeError, ValueError):
                        continue
                    if file_id in seen_file_ids:
                        continue
                    seen_file_ids.add(file_id)
                    key = f"{target_index}:{attributes.get('subtitle_id') or item.get('id')}:{file_id}:{len(results)}"
                    results.append(
                        SubtitleResult(
                            key=key,
                            target_index=target_index,
                            subtitle_id=str(attributes.get("subtitle_id") or item.get("id") or ""),
                            file_id=file_id,
                            language=str(attributes.get("language") or language),
                            release=str(attributes.get("release") or ""),
                            file_name=str(file_info.get("file_name") or ""),
                            fps=opensubtitles_fps_text(attributes.get("fps")),
                            downloads=int(attributes.get("download_count") or attributes.get("new_download_count") or 0),
                            forced=opensubtitles_result_is_forced(attributes, file_info),
                            hearing_impaired=bool(attributes.get("hearing_impaired")),
                            from_trusted=bool(attributes.get("from_trusted")),
                            machine_translated=bool(attributes.get("machine_translated")),
                            ai_translated=bool(attributes.get("ai_translated")),
                            url=str(attributes.get("url") or ""),
                        )
                    )
                    if len(results) >= limit:
                        return results
        if not request_succeeded and not_enough_parameters_error is not None:
            raise not_enough_parameters_error
        return results

    def download_link(
        self,
        result: SubtitleResult,
        token: str,
        base_url: str,
        destination_name: str,
        out_fps: float | None,
    ) -> str:
        payload: dict[str, Any] = {
            "file_id": result.file_id,
            "sub_format": "srt",
            "file_name": destination_name,
        }
        in_fps = parse_fps_number(result.fps)
        if in_fps is not None and out_fps is not None:
            payload["in_fps"] = in_fps
            payload["out_fps"] = out_fps
        response = self.request_json(
            "POST",
            "/download",
            payload=payload,
            token=token,
            base_url=base_url,
        )
        link = str(response.get("link") or "").strip()
        if not link:
            raise UserVisibleError(ui_text("error_subtitle_download_link_missing"))
        return link

    def download_bytes(self, link: str) -> tuple[bytes, str]:
        validate_https_url(
            link,
            allowed_hosts=frozenset({"opensubtitles.com"}),
            allowed_suffixes=(OPENSUBTITLES_ALLOWED_HOST_SUFFIX,),
        )
        request = urllib.request.Request(
            link,
            headers={"User-Agent": OPENSUBTITLES_USER_AGENT},
        )
        try:
            with safe_urlopen(
                request,
                timeout=max(self.timeout, 60),
                allowed_hosts=frozenset({"opensubtitles.com"}),
                allowed_suffixes=(OPENSUBTITLES_ALLOWED_HOST_SUFFIX,),
            ) as response:
                return read_response_limited(response, MAX_SUBTITLE_RESPONSE_BYTES), response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            message = opensubtitles_error_message(body) or str(exc)
            raise UserVisibleError(
                ui_text("error_subtitle_request_failed", code=exc.code, message=message)
            ) from exc
        except urllib.error.URLError as exc:
            raise UserVisibleError(
                ui_text("error_subtitle_connection_failed", reason=exc.reason)
            ) from exc


def normalise_opensubtitles_base_url(base_url: str) -> str:
    value = str(base_url or "").strip()
    if not value:
        return OPENSUBTITLES_API_BASE
    if "://" not in value:
        value = f"https://{value}"
    parsed = urllib.parse.urlsplit(value)
    validate_https_url(
        value,
        allowed_hosts=frozenset({"opensubtitles.com"}),
        allowed_suffixes=(OPENSUBTITLES_ALLOWED_HOST_SUFFIX,),
    )
    if parsed.query or parsed.fragment:
        raise ValueError("OpenSubtitles base URL must not contain a query or fragment")
    hostname = (parsed.hostname or "").lower().rstrip(".")
    path = parsed.path.rstrip("/")
    if path and path != "/api/v1":
        raise ValueError("unexpected OpenSubtitles API base path")
    return f"https://{hostname}/api/v1"


def opensubtitles_error_message(body: str) -> str:
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return body.strip()
    if isinstance(payload, dict):
        for key in ("message", "error"):
            value = payload.get(key)
            if value:
                return str(value)
        errors = payload.get("errors")
        if isinstance(errors, list):
            return "; ".join(str(error) for error in errors)
    return body.strip()


def opensubtitles_error_is_not_enough_parameters(error: OpenSubtitlesRequestError) -> bool:
    return str(error.code) == "400" and "not enough parameter" in error.message.lower()


def normalise_subtitle_language(language: str) -> str:
    raw = str(language or "").strip().lower()
    if raw in {"pt-br", "pt-pt", "zh-cn", "zh-tw"}:
        return raw
    return normalise_language(raw or "en")


def subtitle_filename_language_code(language: str) -> str:
    code = normalise_subtitle_language(language)
    return SUBTITLE_FILENAME_LANGUAGE_CODES.get(code, code)


def subtitle_descriptor_tokens(*values: str) -> set[str]:
    tokens: set[str] = set()
    for value in values:
        tokens.update(token for token in re.split(r"[._\-\s\[\]\(\)]+", value.lower()) if token)
    return tokens


def opensubtitles_result_is_forced(
    attributes: dict[str, Any],
    file_info: dict[str, Any],
) -> bool:
    if bool(attributes.get("foreign_parts_only")):
        return True
    tokens = subtitle_descriptor_tokens(
        str(attributes.get("release") or ""),
        str(file_info.get("file_name") or ""),
        str(attributes.get("comments") or ""),
    )
    return bool(tokens & {"forced", "force", "forc", "foreign", "foreignparts"})


def clean_numeric_id(value: Any) -> str:
    return re.sub(r"\D+", "", str(value or ""))


def opensubtitles_feature_details(attributes: dict[str, Any]) -> dict[str, Any]:
    feature = attributes.get("feature_details") or {}
    return feature if isinstance(feature, dict) else {}


def opensubtitles_feature_id_values(feature: dict[str, Any], *keys: str) -> set[str]:
    values: set[str] = set()
    for key in keys:
        value = clean_numeric_id(feature.get(key))
        if value:
            values.add(value)
    return values


def opensubtitles_result_id_matches_target(
    target: SubtitleSearchTarget,
    feature: dict[str, Any],
) -> bool | None:
    target_tmdb = clean_numeric_id(target.tmdb_id)
    target_imdb = clean_numeric_id(target.imdb_id)

    if target.media_type == "tv" and target.episode_ref is not None:
        feature_tmdb_values = opensubtitles_feature_id_values(feature, "parent_tmdb_id")
        if not feature_tmdb_values:
            feature_tmdb_values = opensubtitles_feature_id_values(feature, "tmdb_id")
        feature_imdb_values = opensubtitles_feature_id_values(feature, "parent_imdb_id")
        if not feature_imdb_values:
            feature_imdb_values = opensubtitles_feature_id_values(feature, "imdb_id")
    else:
        feature_tmdb_values = opensubtitles_feature_id_values(feature, "tmdb_id")
        feature_imdb_values = opensubtitles_feature_id_values(feature, "imdb_id")

    if target_tmdb and feature_tmdb_values:
        return target_tmdb in feature_tmdb_values
    if target_imdb and feature_imdb_values:
        return target_imdb in feature_imdb_values

    if (target_tmdb or target_imdb) and (feature_tmdb_values or feature_imdb_values):
        return False
    return None


def opensubtitles_year_values(attributes: dict[str, Any], feature: dict[str, Any]) -> set[str]:
    values: set[str] = set()
    for value in (
        feature.get("year"),
        feature.get("movie_name"),
        feature.get("title"),
        feature.get("parent_title"),
        attributes.get("release"),
    ):
        values.update(re.findall(r"(?:19|20)\d{2}", str(value or "")))
    return values


def strip_year_text(value: str, year: str) -> str:
    if not year:
        return value
    return re.sub(rf"(?:^|[\s._\-\(\)\[\]]){re.escape(year)}(?:$|[\s._\-\(\)\[\]])", " ", value)


def opensubtitles_text_values(attributes: dict[str, Any], feature: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for value in (
        feature.get("movie_name"),
        feature.get("title"),
        feature.get("parent_title"),
        attributes.get("release"),
    ):
        text = str(value or "").strip()
        if text and text not in values:
            values.append(text)
    return values


def opensubtitles_result_text_matches_target(
    target: SubtitleSearchTarget,
    attributes: dict[str, Any],
    feature: dict[str, Any],
) -> bool:
    target_values = [
        value
        for value in (target.query, target.source_name, target.output_stem)
        if str(value or "").strip()
    ]
    if not target_values:
        return True

    target_year = str(target.year or "").strip()
    if target_year:
        years = opensubtitles_year_values(attributes, feature)
        if years and target_year not in years:
            return False

    candidate_keys = [
        normalise_title_for_match(value)
        for value in opensubtitles_text_values(attributes, feature)
    ]
    candidate_keys = [value for value in candidate_keys if value]
    if not candidate_keys:
        return True

    for value in target_values:
        full_key = normalise_title_for_match(value)
        base_key = normalise_title_for_match(strip_year_text(value, target_year))
        keys = [key for key in (full_key, base_key) if key]
        for key in keys:
            for candidate in candidate_keys:
                if candidate == key or candidate.startswith(key) or key.startswith(candidate):
                    return True
                if target_year and key in candidate:
                    return True
    return False


def opensubtitles_result_matches_target(
    target: SubtitleSearchTarget,
    attributes: dict[str, Any],
) -> bool:
    feature = opensubtitles_feature_details(attributes)
    id_match = opensubtitles_result_id_matches_target(target, feature)
    if id_match is not None:
        return id_match
    return opensubtitles_result_text_matches_target(target, attributes, feature)


def opensubtitles_search_params(
    target: SubtitleSearchTarget,
    language: str,
    query: str,
) -> dict[str, str]:
    params = opensubtitles_base_search_params(language, target)
    query = query.strip()
    if query:
        params["query"] = query
    if target.media_type == "tv" and target.episode_ref is not None:
        params["season_number"] = str(target.episode_ref.season)
        params["episode_number"] = str(target.episode_ref.episode)
        if target.tmdb_id:
            params["parent_tmdb_id"] = target.tmdb_id
        if target.imdb_id:
            params["parent_imdb_id"] = clean_imdb_id_number(target.imdb_id)
    elif target.tmdb_id:
        params["tmdb_id"] = target.tmdb_id
    elif target.imdb_id:
        params["imdb_id"] = clean_imdb_id_number(target.imdb_id)
    return params


def clean_imdb_id_number(value: str) -> str:
    return str(value or "").strip().lower().removeprefix("tt")


def opensubtitles_episode_params(target: SubtitleSearchTarget) -> dict[str, str]:
    if target.media_type != "tv" or target.episode_ref is None:
        return {}
    return {
        "season_number": str(target.episode_ref.season),
        "episode_number": str(target.episode_ref.episode),
    }


def opensubtitles_id_params(target: SubtitleSearchTarget, *, prefer_imdb: bool = False) -> dict[str, str]:
    params: dict[str, str] = {}
    imdb_id = clean_imdb_id_number(target.imdb_id)
    if target.media_type == "tv" and target.episode_ref is not None:
        if prefer_imdb and imdb_id:
            params.update(opensubtitles_episode_params(target))
            params["parent_imdb_id"] = imdb_id
        elif target.tmdb_id:
            params.update(opensubtitles_episode_params(target))
            params["parent_tmdb_id"] = target.tmdb_id
        elif imdb_id:
            params.update(opensubtitles_episode_params(target))
            params["parent_imdb_id"] = imdb_id
        return params

    if prefer_imdb and imdb_id:
        params["imdb_id"] = imdb_id
    elif target.tmdb_id:
        params["tmdb_id"] = target.tmdb_id
    elif imdb_id:
        params["imdb_id"] = imdb_id
    return params


def opensubtitles_type_param(target: SubtitleSearchTarget | None) -> str:
    if target is None:
        return ""
    if target.media_type == "movie":
        return "movie"
    if target.media_type == "tv" and target.episode_ref is not None:
        return "episode"
    return ""


def opensubtitles_base_search_params(
    language: str,
    target: SubtitleSearchTarget | None = None,
) -> dict[str, str]:
    params = {
        "languages": normalise_subtitle_language(language),
        "order_by": "download_count",
        "order_direction": "desc",
        "per_page": "60",
    }
    type_param = opensubtitles_type_param(target)
    if type_param:
        params["type"] = type_param
    return params


def add_unique_search_params(
    variants: list[dict[str, str]],
    seen: set[tuple[tuple[str, str], ...]],
    params: dict[str, str],
) -> None:
    cleaned = {key: value for key, value in params.items() if str(value).strip()}
    key = tuple(sorted(cleaned.items()))
    if key in seen:
        return
    variants.append(cleaned)
    seen.add(key)


def opensubtitles_query_candidates(target: SubtitleSearchTarget, query: str) -> list[str]:
    explicit_query = re.sub(r"\s+", " ", str(query or "").strip())
    base_candidates: list[str] = []
    source_values = (explicit_query,) if explicit_query else (target.query, target.source_name, target.output_stem)
    for value in source_values:
        value = re.sub(r"\s+", " ", str(value or "").strip())
        if value and value not in base_candidates:
            base_candidates.append(value)

    candidates: list[str] = []
    if target.year:
        for value in base_candidates:
            if target.year not in value:
                with_year = f"{value} {target.year}"
                if with_year not in candidates:
                    candidates.append(with_year)
    for value in base_candidates:
        if value not in candidates:
            candidates.append(value)
    return candidates


def opensubtitles_search_param_variants(
    target: SubtitleSearchTarget,
    language: str,
    query: str,
) -> list[dict[str, str]]:
    base = opensubtitles_base_search_params(language, target)
    variants: list[dict[str, str]] = []
    seen: set[tuple[tuple[str, str], ...]] = set()
    queries = opensubtitles_query_candidates(target, query)
    episode_params = opensubtitles_episode_params(target)
    has_id_variants = False

    for id_params in (
        opensubtitles_id_params(target),
        opensubtitles_id_params(target, prefer_imdb=True),
    ):
          if not id_params:
              continue
          has_id_variants = True
          for candidate in queries[:2]:
              add_unique_search_params(variants, seen, {**base, **id_params, "query": candidate})
          add_unique_search_params(variants, seen, {**base, **id_params})

    query_limit = 2 if has_id_variants else len(queries)
    for candidate in queries[:query_limit]:
        if episode_params:
            add_unique_search_params(variants, seen, {**base, **episode_params, "query": candidate})
        add_unique_search_params(variants, seen, {**base, "query": candidate})
    return variants


def opensubtitles_fps_text(value: Any) -> str:
    if value is None or value == "":
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return format_fps_value(number)


def parse_fps_number(value: str) -> float | None:
    raw = str(value or "").strip().lower().removesuffix("fps").strip().replace(",", ".")
    if not raw:
        return None
    if "/" in raw:
        numerator, denominator = raw.split("/", 1)
        try:
            return float(numerator) / float(denominator)
        except (ValueError, ZeroDivisionError):
            return None
    try:
        return float(raw)
    except ValueError:
        return None


def subtitle_target_label(target: SubtitleSearchTarget) -> str:
    if target.episode_ref is not None:
        return episode_code(target.episode_ref)
    return target.media_dir.name


def subtitle_flags(result: SubtitleResult) -> str:
    flags = []
    if result.forced:
        flags.append(ui_text("value_subtitle_flag_forced"))
    if result.hearing_impaired:
        flags.append(ui_text("value_subtitle_flag_hi"))
    if result.from_trusted:
        flags.append(ui_text("value_subtitle_flag_trusted"))
    if result.machine_translated:
        flags.append(ui_text("value_subtitle_flag_machine"))
    if result.ai_translated:
        flags.append(ui_text("value_subtitle_flag_ai"))
    return ", ".join(flags)


def subtitle_output_stem_for_dir(media_dir: Path, fallback: str) -> str:
    for path in discover_media_track_paths(media_dir):
        if media_kind_from_path(path) == "video":
            return safe_filename_stem(path.stem)
    return safe_filename_stem(fallback or media_dir.name or "subtitle")


def subtitle_query_from_settings(settings: AppSettings) -> str:
    return first_non_empty(
        settings.mkv_title,
        release_output_title_from_folder(settings.media_dir),
        settings.output_path.stem,
        settings.media_dir.name,
    )


def subtitle_lookup_metadata_from_tmdb(settings: AppSettings) -> SubtitleLookupMetadata:
    if not settings.api_key:
        return SubtitleLookupMetadata()
    tmdb_id = settings.tmdb_id.strip()
    if not tmdb_id.isdigit():
        tmdb_id, _title, _found_year, _query = find_tmdb_match_from_folder(settings)
    client = TMDBClient(settings.api_key)
    details = client.get_json(
        f"/{settings.media_type}/{tmdb_id}",
        {
            "language": "en-US",
            "append_to_response": "external_ids",
        },
    )
    return SubtitleLookupMetadata(
        query=first_non_empty(detail_original_title(details), title_from_details(details)),
        tmdb_id=tmdb_id,
        imdb_id=imdb_id_from_details(details),
        year=detail_release_date(details)[:4],
    )


def subtitle_target_from_settings(settings: AppSettings) -> SubtitleSearchTarget:
    query = subtitle_query_from_settings(settings)
    return SubtitleSearchTarget(
        media_dir=settings.media_dir,
        query=query,
        output_stem=subtitle_output_stem_for_dir(settings.media_dir, query),
        media_type=settings.media_type,
        tmdb_id=settings.tmdb_id if settings.tmdb_id.isdigit() else "",
        imdb_id="",
        year="",
        episode_ref=episode_ref_from_settings(settings),
        source_name=settings.media_dir.name,
    )


def batch_subtitle_targets(
    settings: AppSettings,
    source_dir: Path,
    tasks: list[BatchEpisodeTask],
) -> list[SubtitleSearchTarget]:
    targets: list[SubtitleSearchTarget] = []
    for task in tasks:
        query = task.source.stem
        fallback = batch_episode_preview_title(source_dir, task)
        targets.append(
            SubtitleSearchTarget(
                media_dir=task.extract_dir,
                query=query,
                output_stem=safe_filename_stem(task.source.stem or fallback),
                media_type="tv",
                tmdb_id=settings.tmdb_id if settings.tmdb_id.isdigit() else "",
                imdb_id="",
                year="",
                episode_ref=task.episode_ref,
                source_name=task.source.name,
            )
        )
    return targets


def subtitle_destination_path(
    target: SubtitleSearchTarget,
    result: SubtitleResult,
) -> Path:
    language = subtitle_filename_language_code(result.language)
    parts = []
    if result.forced:
        parts.append("forced")
    if result.hearing_impaired:
        parts.append("sdh")
    parts.append(language)
    stem = ".".join(part for part in parts if part)
    destination = workspace_file_path(target.media_dir, f"{stem}.srt", "subtitle", create=True)
    counter = 2
    while destination.exists():
        destination = workspace_file_path(target.media_dir, f"{stem}.{counter}.srt", "subtitle", create=True)
        counter += 1
    return destination


def extract_subtitle_payload(data: bytes, content_type: str) -> bytes:
    if not data:
        raise UserVisibleError(ui_text("error_subtitle_file_empty"))
    if data.startswith(b"\x1f\x8b"):
        data = gzip.decompress(data)
    stream = io.BytesIO(data)
    if zipfile.is_zipfile(stream) or "zip" in content_type.lower():
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            candidates = [
                name
                for name in archive.namelist()
                if Path(name).suffix.lower() in {".srt", ".ass", ".ssa", ".vtt", ".sub"}
            ]
            if not candidates:
                raise UserVisibleError(ui_text("error_subtitle_file_empty"))
            return archive.read(candidates[0])
    return data


def download_subtitle_result(
    client: OpenSubtitlesClient,
    result: SubtitleResult,
    target: SubtitleSearchTarget,
    token: str,
    base_url: str,
    out_fps: float | None,
) -> Path:
    if not target.media_dir.exists():
        raise UserVisibleError(ui_text("error_subtitle_missing_target", path=target.media_dir))
    destination = subtitle_destination_path(target, result)
    link = client.download_link(result, token, base_url, destination.name, out_fps)
    data, content_type = client.download_bytes(link)
    subtitle_bytes = extract_subtitle_payload(data, content_type)
    if not subtitle_bytes:
        raise UserVisibleError(ui_text("error_subtitle_file_empty"))
    destination.write_bytes(subtitle_bytes)
    return destination


def normalise_language(language: str) -> str:
    value = language.strip().lower() or "en"
    if "-" in value:
        value = value.split("-", 1)[0]
    return LANG_ALIASES.get(value, value)


def detail_language(language: str) -> str:
    code = normalise_language(language)
    defaults = {"en": "en-US", "tr": "tr-TR"}
    return defaults.get(code, f"{code}-{code.upper()}")


def image_score(image: dict[str, Any], preferred_language: str, prefer_null: bool = False) -> tuple[int, float, int, int]:
    image_language = image.get("iso_639_1")
    if image_language == preferred_language:
        language_score = 3
    elif image_language is None:
        language_score = 2 if prefer_null else 1
    else:
        language_score = 0
    area = int(image.get("width") or 0) * int(image.get("height") or 0)
    return (
        language_score,
        float(image.get("vote_average") or 0),
        int(image.get("vote_count") or 0),
        area,
    )


def choose_image(
    images: list[dict[str, Any]],
    preferred_language: str,
    *,
    prefer_png: bool = False,
    prefer_null: bool = False,
) -> dict[str, Any] | None:
    candidates = [image for image in images if image.get("file_path")]
    if prefer_png:
        png_candidates = [
            image for image in candidates if str(image.get("file_path", "")).lower().endswith(".png")
        ]
        if png_candidates:
            candidates = png_candidates
        else:
            raster_candidates = [
                image
                for image in candidates
                if not str(image.get("file_path", "")).lower().endswith(".svg")
            ]
            if raster_candidates:
                candidates = raster_candidates
            else:
                return None
    if not candidates:
        return None
    return max(candidates, key=lambda image: image_score(image, preferred_language, prefer_null))


def write_original_or_convert(data: bytes, file_path: str, destination: Path, image_format: str) -> None:
    suffix = Path(file_path).suffix.lower()
    if image_format == "JPEG" and suffix in {".jpg", ".jpeg"}:
        destination.write_bytes(data)
        return
    if image_format == "PNG" and suffix == ".png":
        destination.write_bytes(data)
        return
    if suffix == ".svg":
        raise UserVisibleError(
            ui_text("error_tmdb_svg_logo", name=destination.name)
        )
    if Image is None:
        raise UserVisibleError(ui_text("error_pillow_image_convert"))
    with Image.open(io.BytesIO(data)) as image:
        image = ImageOps.exif_transpose(image)
        if image_format == "JPEG":
            image = image.convert("RGB")
            image.save(destination, "JPEG", quality=95)
        else:
            image.save(destination, image_format)


def prepare_fixed_tmdb_logo(data: bytes, file_path: str, destination: Path) -> None:
    """Create a fixed-size, compact PNG logo while preserving transparency."""
    suffix = Path(file_path).suffix.lower()
    if suffix == ".svg":
        raise UserVisibleError(ui_text("error_tmdb_svg_logo", name=destination.name))
    if Image is None or ImageOps is None:
        raise UserVisibleError(ui_text("error_pillow_image_convert"))

    try:
        with Image.open(io.BytesIO(data)) as opened:
            logo = ImageOps.exif_transpose(opened).convert("RGBA")
    except (OSError, ValueError) as exc:
        raise UserVisibleError(str(exc)) from exc

    alpha = logo.getchannel("A")
    visible_bounds = alpha.getbbox()
    if visible_bounds is None:
        logo = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    else:
        logo = logo.crop(visible_bounds)

    max_width, max_height = TMDB_LOGO_CONTENT_SIZE
    width, height = logo.size
    scale = min(max_width / max(1, width), max_height / max(1, height))
    resized_size = (
        max(1, round(width * scale)),
        max(1, round(height * scale)),
    )
    if resized_size != logo.size:
        logo = logo.resize(resized_size, Image.Resampling.LANCZOS)

    canvas_width, canvas_height = TMDB_LOGO_CANVAS_SIZE
    canvas = Image.new("RGBA", (canvas_width, canvas_height), (0, 0, 0, 0))
    offset = (
        (canvas_width - logo.width) // 2,
        (canvas_height - logo.height) // 2,
    )
    canvas.alpha_composite(logo, offset)

    candidates: list[bytes] = []

    rgba_buffer = io.BytesIO()
    canvas.save(
        rgba_buffer,
        "PNG",
        optimize=True,
        compress_level=9,
    )
    candidates.append(rgba_buffer.getvalue())

    if len(candidates[0]) > TMDB_LOGO_MAX_BYTES:
        quantize_method = getattr(getattr(Image, "Quantize", object()), "FASTOCTREE", 2)
        dither_none = getattr(getattr(Image, "Dither", object()), "NONE", 0)
        for colour_count in (256, 192, 128, 96, 64, 48, 32):
            paletted = canvas.quantize(
                colors=colour_count,
                method=quantize_method,
                dither=dither_none,
            )
            palette_buffer = io.BytesIO()
            paletted.save(
                palette_buffer,
                "PNG",
                optimize=True,
                compress_level=9,
            )
            encoded = palette_buffer.getvalue()
            candidates.append(encoded)
            if len(encoded) <= TMDB_LOGO_MAX_BYTES:
                break

    acceptable = [item for item in candidates if len(item) <= TMDB_LOGO_MAX_BYTES]
    output_bytes = acceptable[0] if acceptable else min(candidates, key=len)
    destination.write_bytes(output_bytes)


def resize_jpeg_cover_art(source: Path, destination: Path, smallest_side: int) -> None:
    if Image is None:
        raise UserVisibleError(ui_text("error_pillow_small_cover"))
    with Image.open(source) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
    width, height = image.size
    scale = smallest_side / max(1, min(width, height))
    resized_size = (
        max(1, round(width * scale)),
        max(1, round(height * scale)),
    )
    resized = image.resize(resized_size, Image.Resampling.LANCZOS)
    resized.save(destination, "JPEG", quality=95)


def make_small_cover(
    source: Path,
    destination: Path,
    smallest_side: int = SMALL_COVER_SMALLEST_SIDE,
) -> None:
    resize_jpeg_cover_art(source, destination, smallest_side)


def download_optional_tmdb_image(
    client: TMDBClient,
    image: dict[str, Any] | None,
    destination: Path,
    image_format: str,
    log: Callable[[str], None],
    ready_message: str | None,
    *,
    replace_existing: bool = False,
    fixed_tmdb_logo: bool = False,
) -> bool:
    if destination.exists() and not replace_existing:
        log(ui_text("log_file_exists_skipped", name=destination.name))
        return False
    if image is None:
        log(ui_text("log_file_not_found_skipped", name=destination.name))
        return False

    file_path = str(image["file_path"])
    try:
        image_bytes = client.download_bytes(file_path)
        if fixed_tmdb_logo:
            prepare_fixed_tmdb_logo(image_bytes, file_path, destination)
        else:
            write_original_or_convert(image_bytes, file_path, destination, image_format)
    except UserVisibleError as exc:
        log(ui_text("log_file_prepare_skipped", name=destination.name, error=exc))
        return False

    if ready_message:
        log(ready_message)
    return True


def detail_original_title(details: dict[str, Any]) -> str:
    return str(details.get("original_title") or details.get("original_name") or "")


def detail_release_date(details: dict[str, Any]) -> str:
    return str(details.get("release_date") or details.get("first_air_date") or "")


def first_non_empty(*values: Any) -> str:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def names_from_list(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    names: list[str] = []
    for value in values:
        if not isinstance(value, dict):
            continue
        name = str(value.get("name") or "").strip()
        if name and name not in names:
            names.append(name)
    return names


def crew_names(details: dict[str, Any], jobs: set[str]) -> list[str]:
    credits = details.get("credits", {})
    if not isinstance(credits, dict):
        return []
    crew = credits.get("crew", [])
    if not isinstance(crew, list):
        return []

    names: list[str] = []
    for member in crew:
        if not isinstance(member, dict):
            continue
        job = str(member.get("job") or "").strip()
        name = str(member.get("name") or "").strip()
        if job in jobs and name and name not in names:
            names.append(name)
    return names


def imdb_id_from_details(details: dict[str, Any]) -> str:
    direct = str(details.get("imdb_id") or "").strip()
    if direct:
        return direct
    external_ids = details.get("external_ids", {})
    if isinstance(external_ids, dict):
        return str(external_ids.get("imdb_id") or "").strip()
    return ""


def tv_episode_title_from_details(details: dict[str, Any]) -> str:
    return str(details.get("name") or "").strip()


def tv_episode_air_date(details: dict[str, Any]) -> str:
    return str(details.get("air_date") or "").strip()


def tv_episode_crew_names(details: dict[str, Any], jobs: set[str]) -> list[str]:
    crew_values: list[Any] = []
    credits = details.get("credits")
    if isinstance(credits, dict) and isinstance(credits.get("crew"), list):
        crew_values.extend(credits["crew"])
    if isinstance(details.get("crew"), list):
        crew_values.extend(details["crew"])

    names: list[str] = []
    for member in crew_values:
        if not isinstance(member, dict):
            continue
        job = str(member.get("job") or "").strip()
        name = str(member.get("name") or "").strip()
        if job in jobs and name and name not in names:
            names.append(name)
    return names


def add_simple_tag(parent: ET.Element, name: str, value: Any, language: str) -> None:
    text = str(value or "").strip()
    if not text:
        return

    simple = ET.SubElement(parent, "Simple")
    ET.SubElement(simple, "Name").text = name
    ET.SubElement(simple, "String").text = text
    ET.SubElement(simple, "TagLanguage").text = language


def add_repeated_simple_tags(
    parent: ET.Element,
    name: str,
    values: list[str],
    language: str,
) -> None:
    for value in values:
        add_simple_tag(parent, name, value, language)


def simple_tag_child_text(simple: ET.Element, child_name: str) -> str:
    return str(simple.findtext(child_name) or "").strip()


def simple_tag_exists(root: ET.Element, name: str, value: str) -> bool:
    for simple in root.iter("Simple"):
        if (
            simple_tag_child_text(simple, "Name") == name
            and simple_tag_child_text(simple, "String") == value
        ):
            return True
    return False


def has_empty_targets(targets: ET.Element | None) -> bool:
    return targets is not None and not list(targets) and not str(targets.text or "").strip()


def find_or_create_global_tag(root: ET.Element) -> ET.Element:
    for tag in root.findall("Tag"):
        if has_empty_targets(tag.find("Targets")):
            return tag

    tag = ET.SubElement(root, "Tag")
    ET.SubElement(tag, "Targets")
    return tag


def ensure_app_credit_tags(root: ET.Element, language: str) -> bool:
    added = False
    target_tag: ET.Element | None = None
    for name, value in APP_TAG_SIMPLE_TAGS:
        if simple_tag_exists(root, name, value):
            continue
        if target_tag is None:
            target_tag = find_or_create_global_tag(root)
        add_simple_tag(target_tag, name, value, language)
        added = True
    return added


def ensure_app_credit_tags_file(path: Path, language: str) -> bool:
    tree = ET.parse(path)
    root = tree.getroot()
    if root.tag != "Tags":
        raise ValueError("root element is not Tags")
    if not ensure_app_credit_tags(root, language):
        return False

    ET.indent(root, space="  ")
    tree.write(path, encoding="utf-8", xml_declaration=True)
    return True


def write_tmdb_tags_file(
    path: Path,
    details: dict[str, Any],
    media_type: str,
    tmdb_id: str,
    language: str,
) -> Path:
    root = ET.Element("Tags")
    tag = ET.SubElement(root, "Tag")
    ET.SubElement(tag, "Targets")

    title = title_from_details(details)
    original_title = detail_original_title(details)
    add_simple_tag(tag, "TITLE", title, language)
    if original_title and original_title != title:
        add_simple_tag(tag, "ORIGINAL_TITLE", original_title, language)
    add_simple_tag(tag, "SUBTITLE", details.get("tagline"), language)
    add_simple_tag(tag, "SUMMARY", details.get("overview"), language)
    add_simple_tag(tag, "DATE_RELEASED", detail_release_date(details), language)
    add_simple_tag(tag, "ORIGINAL_LANGUAGE", details.get("original_language"), language)
    add_repeated_simple_tags(tag, "GENRE", names_from_list(details.get("genres")), language)
    add_repeated_simple_tags(
        tag,
        "PRODUCTION_STUDIO",
        names_from_list(details.get("production_companies")),
        language,
    )

    if media_type == "movie":
        add_repeated_simple_tags(tag, "DIRECTOR", crew_names(details, {"Director"}), language)
        add_repeated_simple_tags(
            tag,
            "WRITTEN_BY",
            crew_names(details, {"Writer", "Screenplay", "Story"}),
            language,
        )
        add_simple_tag(tag, "DURATION", details.get("runtime"), language)
    else:
        add_repeated_simple_tags(tag, "CREATED_BY", names_from_list(details.get("created_by")), language)
        add_simple_tag(tag, "NUMBER_OF_SEASONS", details.get("number_of_seasons"), language)
        add_simple_tag(tag, "NUMBER_OF_EPISODES", details.get("number_of_episodes"), language)

    add_simple_tag(tag, "STATUS", details.get("status"), language)
    add_simple_tag(tag, "TMDB_ID", tmdb_id, language)
    add_simple_tag(tag, "URL", f"https://www.themoviedb.org/{media_type}/{tmdb_id}", language)
    add_simple_tag(tag, "IMDB", imdb_id_from_details(details), language)
    ensure_app_credit_tags(root, language)

    ET.indent(root, space="  ")
    tree = ET.ElementTree(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(path, encoding="utf-8", xml_declaration=True)
    return path


def write_tmdb_episode_tags_file(
    path: Path,
    series_details: dict[str, Any],
    episode_details: dict[str, Any],
    tmdb_id: str,
    episode_ref: EpisodeRef,
    language: str,
) -> Path:
    root = ET.Element("Tags")
    tag = ET.SubElement(root, "Tag")
    ET.SubElement(tag, "Targets")

    series_title = title_from_details(series_details)
    series_original_title = detail_original_title(series_details)
    episode_title = tv_episode_title_from_details(episode_details)
    output_title = tv_episode_output_title(series_title, episode_ref, episode_title)
    summary = first_non_empty(episode_details.get("overview"), series_details.get("overview"))
    release_date = first_non_empty(tv_episode_air_date(episode_details), detail_release_date(series_details))
    directors = tv_episode_crew_names(episode_details, {"Director"})
    if not directors:
        directors = crew_names(series_details, {"Director"})
    writers = tv_episode_crew_names(
        episode_details,
        {"Writer", "Screenplay", "Story", "Teleplay"},
    )
    if not writers:
        writers = crew_names(series_details, {"Writer", "Screenplay", "Story", "Teleplay"})

    add_simple_tag(tag, "TITLE", output_title, language)
    add_simple_tag(tag, "SERIES_TITLE", series_title, language)
    if series_original_title and series_original_title != series_title:
        add_simple_tag(tag, "ORIGINAL_TITLE", series_original_title, language)
    add_simple_tag(tag, "EPISODE_TITLE", episode_title, language)
    add_simple_tag(tag, "SEASON_NUMBER", episode_ref.season, language)
    add_simple_tag(tag, "EPISODE_NUMBER", episode_ref.episode, language)
    add_simple_tag(tag, "PART_NUMBER", episode_ref.episode, language)
    add_simple_tag(tag, "SUBTITLE", series_details.get("tagline"), language)
    add_simple_tag(tag, "SUMMARY", summary, language)
    add_simple_tag(tag, "DATE_RELEASED", release_date, language)
    add_simple_tag(tag, "ORIGINAL_LANGUAGE", series_details.get("original_language"), language)
    add_repeated_simple_tags(tag, "GENRE", names_from_list(series_details.get("genres")), language)
    add_repeated_simple_tags(
        tag,
        "PRODUCTION_STUDIO",
        names_from_list(series_details.get("production_companies")),
        language,
    )
    add_repeated_simple_tags(tag, "CREATED_BY", names_from_list(series_details.get("created_by")), language)
    add_repeated_simple_tags(tag, "DIRECTOR", directors, language)
    add_repeated_simple_tags(tag, "WRITTEN_BY", writers, language)
    add_simple_tag(tag, "NUMBER_OF_SEASONS", series_details.get("number_of_seasons"), language)
    add_simple_tag(tag, "NUMBER_OF_EPISODES", series_details.get("number_of_episodes"), language)
    add_simple_tag(tag, "STATUS", series_details.get("status"), language)
    add_simple_tag(tag, "TMDB_ID", tmdb_id, language)
    add_simple_tag(
        tag,
        "URL",
        f"https://www.themoviedb.org/tv/{tmdb_id}/season/{episode_ref.season}/episode/{episode_ref.episode}",
        language,
    )
    add_simple_tag(
        tag,
        "IMDB",
        first_non_empty(imdb_id_from_details(episode_details), imdb_id_from_details(series_details)),
        language,
    )
    ensure_app_credit_tags(root, language)

    ET.indent(root, space="  ")
    tree = ET.ElementTree(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(path, encoding="utf-8", xml_declaration=True)
    return path


def ensure_tmdb_tags_file(
    settings: AppSettings,
    client: TMDBClient,
    media_type: str,
    tmdb_id: str,
    language: str,
    log: Callable[[str], None],
    episode_ref: EpisodeRef | None = None,
    *,
    replace_existing: bool = False,
) -> bool:
    tags_path = workspace_file_path(settings.media_dir, "tags.xml", "metadata", create=True)
    if tags_path.exists() and not replace_existing:
        log(ui_text("log_tags_exists"))
        return False

    details = client.get_json(
        f"/{media_type}/{tmdb_id}",
        {
            "language": detail_language(language),
            "append_to_response": "credits,external_ids",
        },
    )
    if media_type == "tv" and episode_ref is not None:
        episode_details = client.get_json(
            f"/tv/{tmdb_id}/season/{episode_ref.season}/episode/{episode_ref.episode}",
            {
                "language": detail_language(language),
                "append_to_response": "credits,external_ids",
            },
        )
        write_tmdb_episode_tags_file(
            tags_path,
            details,
            episode_details,
            tmdb_id,
            episode_ref,
            language,
        )
    else:
        write_tmdb_tags_file(tags_path, details, media_type, tmdb_id, language)
    log(ui_text("log_tags_ready"))
    return True


def download_tmdb_assets(
    settings: AppSettings,
    log: Callable[[str], None],
    episode_ref: EpisodeRef | None = None,
    *,
    replace_existing: bool = False,
    on_asset_written: Callable[[], None] | None = None,
) -> tuple[str, str]:
    def report_asset_written() -> None:
        if on_asset_written is not None:
            on_asset_written()

    client = TMDBClient(settings.api_key)
    language = normalise_language(settings.image_language)
    tag_language = normalise_language(settings.tag_language)
    media_type = settings.media_type
    tmdb_id = settings.tmdb_id
    if episode_ref is None:
        episode_ref = episode_ref_from_settings(settings)

    details = client.get_json(
        f"/{media_type}/{tmdb_id}",
        {"language": detail_language(language)},
    )
    images = client.get_json(
        f"/{media_type}/{tmdb_id}/images",
        {"include_image_language": f"{language},null"},
    )

    title = title_from_details(details)
    if title:
        log(ui_text("log_tmdb_title", title=title))

    poster = choose_image(images.get("posters", []), language)
    backdrop = choose_image(images.get("backdrops", []), language, prefer_null=True)
    logo = choose_image(images.get("logos", []), language, prefer_png=True)

    settings.media_dir.mkdir(parents=True, exist_ok=True)

    cover = workspace_file_path(settings.media_dir, "cover.jpg", "artwork", create=True)
    cover_downloaded = download_optional_tmdb_image(
        client,
        poster,
        cover,
        "JPEG",
        log,
        None,
        replace_existing=replace_existing,
    )
    if cover_downloaded:
        report_asset_written()
        try:
            resize_jpeg_cover_art(cover, cover, NORMAL_COVER_SMALLEST_SIDE)
            log(ui_text("log_cover_ready"))
        except UserVisibleError as exc:
            log(ui_text("log_file_prepare_skipped", name=cover.name, error=exc))
    small_cover = workspace_file_path(settings.media_dir, "small_cover.jpg", "artwork", create=True)
    if cover.exists() and (replace_existing or not small_cover.exists()):
        try:
            make_small_cover(cover, small_cover)
            report_asset_written()
            log(ui_text("log_small_cover_ready"))
        except UserVisibleError as exc:
            log(ui_text("log_small_cover_skipped", error=exc))

    cover_land = workspace_file_path(settings.media_dir, "cover_land.jpg", "artwork", create=True)
    cover_land_downloaded = download_optional_tmdb_image(
        client,
        backdrop,
        cover_land,
        "JPEG",
        log,
        None,
        replace_existing=replace_existing,
    )
    if cover_land_downloaded:
        report_asset_written()
        try:
            resize_jpeg_cover_art(cover_land, cover_land, NORMAL_COVER_SMALLEST_SIDE)
            log(ui_text("log_cover_land_ready"))
        except UserVisibleError as exc:
            log(ui_text("log_file_prepare_skipped", name=cover_land.name, error=exc))
    small_cover_land = workspace_file_path(settings.media_dir, "small_cover_land.jpg", "artwork", create=True)
    if cover_land.exists() and (replace_existing or not small_cover_land.exists()):
        try:
            make_small_cover(cover_land, small_cover_land)
            report_asset_written()
            log(ui_text("log_small_cover_land_ready"))
        except UserVisibleError as exc:
            log(ui_text("log_small_cover_land_skipped", error=exc))

    logo_downloaded = download_optional_tmdb_image(
        client,
        logo,
        workspace_file_path(settings.media_dir, "logo.png", "artwork", create=True),
        "PNG",
        log,
        ui_text("log_logo_ready"),
        replace_existing=replace_existing,
        fixed_tmdb_logo=True,
    )
    if logo_downloaded:
        report_asset_written()

    tags_written = ensure_tmdb_tags_file(
        settings,
        client,
        media_type,
        tmdb_id,
        tag_language,
        log,
        episode_ref=episode_ref if media_type == "tv" else None,
        replace_existing=replace_existing,
    )
    if tags_written:
        report_asset_written()

    if media_type == "tv" and episode_ref is not None:
        episode_details = client.get_json(
            f"/tv/{tmdb_id}/season/{episode_ref.season}/episode/{episode_ref.episode}",
            {"language": detail_language(language)},
        )
        return (
            tv_episode_output_title(
                title,
                episode_ref,
                tv_episode_title_from_details(episode_details),
            ),
            result_year(details),
        )

    return title, result_year(details)


def find_tmdb_match_from_folder(
    settings: AppSettings,
) -> tuple[str, str, str, str]:
    query = ""
    year = ""
    source_name = ""
    for candidate in release_name_candidates(settings):
        query, year = parse_release_name(candidate)
        if query:
            source_name = candidate
            break
    if not query:
        raise UserVisibleError(ui_text("error_folder_title_missing"))

    client = TMDBClient(settings.api_key)
    results: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    search_language = detail_language(settings.image_language)
    for search_query in tmdb_search_query_variants(query):
        for result in client.search(
            settings.media_type,
            search_query,
            year,
            language=search_language,
        ):
            result_id = str(result.get("id") or "")
            dedupe_key = result_id or json.dumps(result, sort_keys=True, ensure_ascii=False)
            if dedupe_key in seen_ids:
                continue
            seen_ids.add(dedupe_key)
            results.append(result)

        # An exact normalised title is already present.  This keeps the normal
        # case to one request, but tries spelling variants after an empty or
        # unrelated response.
        if results and max(score_tmdb_result(result, query, year) for result in results) >= 10000:
            break
    if not results:
        year_text = f" ({year})" if year else ""
        raise UserVisibleError(
            ui_text("error_tmdb_no_result", query=query, year_text=year_text)
        )

    best = max(results, key=lambda result: score_tmdb_result(result, query, year))
    tmdb_id = str(best.get("id") or "")
    title = result_title(best)
    found_year = result_year(best)
    if not tmdb_id:
        raise UserVisibleError(ui_text("error_tmdb_missing_id"))
    if source_name and normalise_title_for_match(source_name) != normalise_title_for_match(query):
        query = f"{query} [{source_name}]"
    return tmdb_id, title, found_year, query


def tmdb_title_for_language(settings: AppSettings, tmdb_id: str, language: str) -> str:
    client = TMDBClient(settings.api_key)
    details = client.get_json(
        f"/{settings.media_type}/{tmdb_id}",
        {"language": detail_language(normalise_language(language))},
    )
    return title_from_details(details)


def tmdb_output_title_for_language(
    settings: AppSettings,
    tmdb_id: str,
    language: str,
    episode_ref: EpisodeRef | None = None,
) -> str:
    series_title = tmdb_title_for_language(settings, tmdb_id, language)
    if settings.media_type != "tv":
        return series_title
    if episode_ref is None:
        episode_ref = episode_ref_from_settings(settings)
    if episode_ref is None:
        return series_title

    client = TMDBClient(settings.api_key)
    episode_details = client.get_json(
        f"/tv/{tmdb_id}/season/{episode_ref.season}/episode/{episode_ref.episode}",
        {"language": detail_language(normalise_language(language))},
    )
    return tv_episode_output_title(
        series_title,
        episode_ref,
        tv_episode_title_from_details(episode_details),
    )


def tmdb_season_folder_path(source_dir: Path, settings: AppSettings, season: int) -> Path:
    language = normalise_language(settings.image_language)
    if settings.download_before_mux and settings.media_type == "tv" and settings.api_key and settings.tmdb_id:
        client = TMDBClient(settings.api_key)
        series_details = client.get_json(
            f"/tv/{settings.tmdb_id}",
            {"language": detail_language(language)},
        )
        season_details = client.get_json(
            f"/tv/{settings.tmdb_id}/season/{season}",
            {"language": detail_language(language)},
        )
        folder_name = season_folder_name(
            title_from_details(series_details),
            str(season_details.get("name") or ""),
            season,
            language,
        )
    else:
        folder_name = season_folder_name(source_dir.name, "", season, language)
    return source_dir.parent / folder_name


def command_preview(args: list[str]) -> str:
    return " ".join(shlex.quote(part) for part in args)


def ffmpeg_path() -> str:
    # Runtime media operations must start the already-installed executable
    # immediately.  Do not perform a network release check before every FFmpeg
    # invocation; on Windows that can stall media operations before
    # ffmpeg.exe is even spawned.  Automatic installation is only the fallback
    # when the executable is genuinely missing.
    ffmpeg = installed_third_party_tool_path("ffmpeg")
    if ffmpeg:
        THIRD_PARTY_READY_GROUPS.add("ffmpeg")
        return ffmpeg
    ffmpeg = third_party_tool_path("ffmpeg")
    if not ffmpeg:
        raise UserVisibleError(ui_text("error_ffmpeg_missing"))
    return ffmpeg


def ffprobe_path(auto_install: bool = True) -> str | None:
    ffprobe = installed_third_party_tool_path("ffprobe")
    if ffprobe:
        THIRD_PARTY_READY_GROUPS.add("ffmpeg")
        return ffprobe
    return third_party_tool_path("ffprobe", required=False, auto_install=auto_install)


def parse_milliseconds_delta(value: str) -> float:
    raw = value.strip().replace(",", ".")
    if not raw:
        return 0.0
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", raw):
        raise UserVisibleError(ui_text("error_audio_adjust_numeric"))
    return float(raw) / 1000


def audio_adjust_backup_path(path: Path) -> Path:
    """Return the stable, playable original-audio backup path.

    Keeping the original extension is important: FFmpeg can determine the
    input format without guessing, and the backup remains understandable when
    inspected in a file manager (``tur.source.ac3``).
    """
    return _workspace.backup_path(path, f"{path.stem}.source{path.suffix}")


def find_audio_adjust_source_backup(path: Path) -> Path | None:
    """Find the original retained for an adjusted track.

    Also accepts the old ``tur.ac3.source`` naming so existing folders remain
    recoverable after the reversible adjustment workflow was introduced.
    """
    saved = read_audio_adjust_manifest(path)
    original = saved.get("original")
    if isinstance(original, str):
        try:
            candidate = _workspace.contained_path(media_workspace_root(path) or path.parent, original)
            if candidate.is_file() and audio_adjust_original_path(candidate).stem == path.stem:
                return candidate
        except (ValueError, UserVisibleError):
            pass
        return None

    modern = audio_adjust_backup_path(path)
    legacy = path.with_name(f"{path.name}.source")
    for candidate in (modern, legacy):
        if candidate.is_file():
            return candidate

    modern_prefix = f"{path.stem}.source."
    legacy_prefix = f"{path.name}.source"
    try:
        parents = {path.parent, modern.parent}
        candidates = sorted((item for parent in parents if parent.is_dir() for item in parent.iterdir()), key=lambda item: item.name.casefold())
    except OSError:
        return None
    for candidate in candidates:
        if not candidate.is_file():
            continue
        if candidate.name.startswith(modern_prefix) or candidate.name.startswith(legacy_prefix):
            return candidate
    return None


def audio_adjust_original_path(backup_path: Path) -> Path:
    """Derive the original track name from modern or legacy backup names."""
    if backup_path.stem.endswith(".source"):
        return _workspace.original_audio_path(backup_path, f"{backup_path.stem[:-7]}{backup_path.suffix}")
    legacy_match = re.fullmatch(r"(.+)\.source\d*", backup_path.name)
    if legacy_match:
        return _workspace.original_audio_path(backup_path, legacy_match.group(1))
    raise UserVisibleError(ui_text("error_audio_restore_missing", name=backup_path.name))


def prepare_audio_adjust_source(path: Path) -> tuple[Path, bool]:
    """Return the preserved original, creating it once when needed."""
    backup = find_audio_adjust_source_backup(path)
    if backup is not None:
        return backup, False
    if not path.is_file():
        raise UserVisibleError(ui_text("error_asr_audio_missing", path=path))
    backup = audio_adjust_backup_path(path)
    try:
        backup.parent.mkdir(parents=True, exist_ok=True)
        path.rename(backup)
    except OSError as exc:
        raise UserVisibleError(ui_text("error_file_prepare_failed", name=path.name, error=exc)) from exc
    return backup, True


def audio_adjust_undelayed_path(path: Path) -> Path:
    return _workspace.contained_path(path.parent, Path(".gtmce") / "audio-adjust" / path.name)


def audio_adjust_file_identity(path: Path) -> list[int] | None:
    try:
        info = path.stat()
    except OSError:
        return None
    return [info.st_size, info.st_mtime_ns]


def audio_adjust_settings(path: Path) -> dict[str, Any]:
    manifest = read_audio_adjust_manifest(path)
    settings = manifest.get("settings")
    identity = audio_adjust_file_identity(path)
    if identity is None or manifest.get("output_identity") != identity or not isinstance(settings, dict):
        return {}
    if not all(isinstance(settings.get(key), str) for key in ("codec", "bitrate", "sample_rate", "channel_layout")):
        return {}
    if not all(type(settings.get(key)) in (int, float) and math.isfinite(settings[key])
               for key in ("delta_seconds", "volume_multiplier", "speed_factor")):
        return {}
    return settings


def upgrade_audio_adjust_backup_path(backup_path: Path) -> Path:
    """Give legacy ``track.ext.source`` backups a usable media extension."""
    if backup_path.stem.endswith(".source"):
        return backup_path
    original = audio_adjust_original_path(backup_path)
    modern = audio_adjust_backup_path(original)
    if modern.exists():
        return backup_path
    try:
        modern.parent.mkdir(parents=True, exist_ok=True)
        backup_path.rename(modern)
    except OSError:
        return backup_path
    return modern


def legacy_audio_adjust_append_paths(path: Path) -> list[Path]:
    """Find the numbered parts created by the pre-reversible delay workflow."""
    pattern = re.compile(rf"{re.escape(path.stem)}\.([1-9]\d*)$")
    try:
        candidates = list(path.parent.iterdir())
    except OSError:
        return []
    return [
        candidate
        for candidate in candidates
        if candidate.is_file()
        and candidate.suffix.lower() in AUDIO_EXTENSIONS
        and pattern.fullmatch(candidate.stem) is not None
    ]


def restore_audio_adjust_original(path: Path) -> Path:
    """Discard one generated version and put its retained original back."""
    backup = find_audio_adjust_source_backup(path)
    if backup is None:
        raise UserVisibleError(ui_text("error_audio_restore_missing", name=path.name))
    original = audio_adjust_original_path(backup)
    managed_append = read_audio_adjust_delay_append_path(path)
    if original.exists() and original != path:
        raise UserVisibleError(ui_text("error_output_exists_choose", name=original.name))
    try:
        removals = {path, audio_adjust_delay_manifest_path(path), audio_adjust_undelayed_path(path)}
        if managed_append is not None and managed_append != backup:
            removals.add(managed_append)
        # Old positive delays consisted of ``track.ext`` (silence) plus
        # ``track.1.ext`` (audio). A legacy sidecar identifies that layout,
        # so restore can safely clear those obsolete generated parts too.
        if re.fullmatch(r".+\.source\d*", backup.name) and not read_audio_adjust_manifest(path).get("original"):
            removals.update(legacy_audio_adjust_append_paths(path))
        with tempfile.TemporaryDirectory(prefix=".gtmce-audio-", dir=path.parent) as directory:
            publish_audio_adjust_files({original: backup}, removals, Path(directory))
    except OSError as exc:
        raise UserVisibleError(ui_text("error_file_prepare_failed", name=original.name, error=exc)) from exc
    return original


def channel_layout_from_channels(channels: int) -> str:
    return {
        1: "mono",
        2: "stereo",
        3: "2.1",
        4: "quad",
        5: "5.0",
        6: "5.1",
        7: "6.1",
        8: "7.1",
    }.get(channels, "stereo")


def codec_from_audio_track(path: Path, track: dict[str, Any] | None = None) -> str:
    suffix = path.suffix.lower().lstrip(".")
    if suffix == "ec3":
        return "eac3"
    if suffix in SUPPORTED_AUDIO_ENCODERS:
        return suffix
    codec_id = ""
    codec = ""
    if track:
        codec_id = str(track.get("codec_id") or "").upper()
        codec = str(track.get("codec") or "").lower()
    if "EAC3" in codec_id or "e-ac-3" in codec:
        return "eac3"
    if "AC3" in codec_id or "ac-3" in codec:
        return "ac3"
    if "DTS" in codec_id or "dts" in codec:
        return "dts"
    if "AAC" in codec_id or "aac" in codec:
        return "aac"
    if "FLAC" in codec_id or "flac" in codec:
        return "flac"
    if "VORBIS" in codec_id or "vorbis" in codec:
        return "ogg"
    if "OPUS" in codec_id or "opus" in codec:
        return "opus"
    if "L3" in codec_id or "mp3" in codec:
        return "mp3"
    if "PCM" in codec_id or "pcm" in codec:
        return "wav"
    return suffix or "eac3"


def normalise_audio_bitrate(value: Any) -> str:
    raw = str(value or "").strip().lower()
    if not raw or raw in {"n/a", "none"}:
        return ""
    if raw.endswith("bps"):
        raw = raw[:-3].strip()
    if raw.endswith("k"):
        return raw
    try:
        return f"{round(float(raw) / 1000)}k"
    except ValueError:
        return raw


def normalise_audio_rate(value: Any) -> str:
    raw = str(value or "").strip().lower()
    if not raw or raw in {"n/a", "none"}:
        return ""
    try:
        return str(int(float(raw)))
    except ValueError:
        return raw


def normalise_audio_layout(value: Any, channels: Any = None) -> str:
    raw = str(value or "").strip().lower()
    if raw and raw not in {"n/a", "none", "unknown"}:
        return raw
    try:
        return channel_layout_from_channels(int(channels))
    except (TypeError, ValueError):
        return ""


def audio_probe_defaults(path: Path) -> dict[str, str]:
    result = {
        "codec": codec_from_audio_track(path),
        "bitrate": "",
        "sample_rate": "",
        "channel_layout": "",
    }

    ffprobe = ffprobe_path(auto_install=False)
    if ffprobe:
        args = [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_name,codec_tag_string,bit_rate,sample_rate,channels,channel_layout",
            "-of",
            "json",
            str(path),
        ]
        process = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            **subprocess_common_kwargs(),
            check=False,
            env=third_party_subprocess_env(),
            executable=third_party_subprocess_executable(args),
        )
        if process.returncode == 0 and process.stdout.strip():
            try:
                payload = json.loads(process.stdout)
                streams = payload.get("streams") or []
            except json.JSONDecodeError:
                streams = []
            if streams:
                stream = streams[0]
                codec_name = str(stream.get("codec_name") or "").lower()
                codec_tag = str(stream.get("codec_tag_string") or "").lower()
                result["codec"] = codec_from_audio_track(
                    path,
                    {"codec": codec_name, "codec_id": codec_tag},
                )
                result["bitrate"] = normalise_audio_bitrate(stream.get("bit_rate"))
                result["sample_rate"] = normalise_audio_rate(stream.get("sample_rate"))
                result["channel_layout"] = normalise_audio_layout(
                    stream.get("channel_layout"),
                    stream.get("channels"),
                )
                return {
                    "codec": result["codec"] or codec_from_audio_track(path),
                    "bitrate": result["bitrate"] or "384k",
                    "sample_rate": result["sample_rate"] or "48000",
                    "channel_layout": result["channel_layout"] or "stereo",
                }

    if not third_party_tool_path("mkvmerge", required=False, auto_install=False):
        return {
            "codec": result["codec"] or "eac3",
            "bitrate": result["bitrate"] or "384k",
            "sample_rate": result["sample_rate"] or "48000",
            "channel_layout": result["channel_layout"] or "stereo",
        }

    try:
        payload = identify_mkv(path)
    except UserVisibleError:
        return {
            "codec": result["codec"] or "eac3",
            "bitrate": result["bitrate"] or "384k",
            "sample_rate": result["sample_rate"] or "48000",
            "channel_layout": result["channel_layout"] or "stereo",
        }
    for track in payload.get("tracks", []):
        if str(track.get("type") or "") != "audio":
            continue
        props = track.get("properties", {})
        result["codec"] = codec_from_audio_track(path, {**track, **props})
        result["sample_rate"] = normalise_audio_rate(
            props.get("audio_sampling_frequency") or props.get("sampling_frequency")
        )
        result["channel_layout"] = normalise_audio_layout(
            props.get("audio_channel_layout"),
            props.get("audio_channels") or props.get("channels"),
        )
        result["bitrate"] = normalise_audio_bitrate(
            props.get("audio_bits_per_second") or props.get("bit_rate") or props.get("bitrate")
        )
        break
    return {
        "codec": result["codec"] or "eac3",
        "bitrate": result["bitrate"] or "384k",
        "sample_rate": result["sample_rate"] or "48000",
        "channel_layout": result["channel_layout"] or "stereo",
    }


def normalise_audio_adjust_value(value: str) -> str:
    return str(value or "").strip().lower()


def normalise_audio_volume_multiplier(value: Any) -> float:
    try:
        volume = round(float(value), 1)
    except (TypeError, ValueError):
        return 1.0
    return float(min(5, max(1, volume)))


def audio_adjust_requires_reencode(task: AudioAdjustTask) -> bool:
    if normalise_audio_volume_multiplier(task.volume_multiplier) != 1:
        return True
    if abs(task.speed_factor - 1.0) > 0.0001:
        return True
    bitrate_pair = (
        ("", "")
        if normalise_audio_adjust_value(task.codec) in AUDIO_CODECS_WITHOUT_BITRATE
        else (task.bitrate, task.original_bitrate)
    )
    return any(
        normalise_audio_adjust_value(current) != normalise_audio_adjust_value(original)
        for current, original in (
            (task.codec, task.original_codec),
            bitrate_pair,
            (task.sample_rate, task.original_sample_rate),
            (task.channel_layout, task.original_channel_layout),
        )
    )


def audio_adjust_encoding_settings(task: AudioAdjustTask) -> dict[str, str | float]:
    return {
        "codec": task.codec,
        "bitrate": "" if task.codec in AUDIO_CODECS_WITHOUT_BITRATE else normalise_audio_adjust_value(task.bitrate),
        "sample_rate": normalise_audio_adjust_value(task.sample_rate),
        "channel_layout": normalise_audio_adjust_value(task.channel_layout),
        "volume_multiplier": normalise_audio_volume_multiplier(task.volume_multiplier),
        "speed_factor": task.speed_factor,
    }


def audio_adjust_needs_gap_repair(path: Path) -> bool:
    """Whether a generated track predates gap filling and is out of sync."""
    if read_audio_adjust_manifest(path).get("gaps_filled"):
        return False
    source = find_audio_adjust_source_backup(path)
    return source is not None and audio_source_gaps(source) is not None


def audio_adjust_has_work(task: AudioAdjustTask) -> bool:
    settings = audio_adjust_settings(task.path)
    if settings:
        if settings != {**audio_adjust_encoding_settings(task), "delta_seconds": task.delta_seconds}:
            return True
        return bool(read_audio_adjust_manifest(task.path).get("cache_identity")) and audio_adjust_needs_gap_repair(task.path)
    return task.delta_seconds != 0 or audio_adjust_requires_reencode(task)


def validate_audio_adjust_task(task: AudioAdjustTask) -> None:
    if task.codec not in SUPPORTED_AUDIO_ENCODERS:
        raise UserVisibleError(ui_text("error_audio_codec_unsupported", codec=task.codec))
    if not audio_adjust_has_work(task):
        raise UserVisibleError(ui_text("error_audio_adjust_none"))


def audio_bitrate_kbps(value: str) -> int | None:
    raw = str(value or "").strip().lower()
    if not raw:
        return None
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([kmg]?)", raw)
    if match is None:
        return None
    amount = float(match.group(1))
    unit = match.group(2)
    if unit == "m":
        return round(amount * 1000)
    if unit == "g":
        return round(amount * 1_000_000)
    if unit == "k":
        return round(amount)
    return round(amount / 1000)


def audio_encoder_bitrate(task: AudioAdjustTask) -> str:
    bitrate = task.bitrate.strip()
    if task.codec == "dts":
        kbps = audio_bitrate_kbps(bitrate)
        if kbps is None or kbps < 768:
            return "768k"
    return bitrate


def _audio_choice_number(value: Any, parser: Callable[[str], int | None]) -> int | None:
    try:
        return parser(str(value or "").strip().lower())
    except (TypeError, ValueError):
        return None


def _audio_sample_rate_number(value: str) -> int | None:
    raw = value.removesuffix("hz").strip()
    if raw.endswith("k"):
        return round(float(raw[:-1]) * 1000)
    return round(float(raw)) if raw else None


def audio_codec_bitrate_options(codec: str, keep: Any = "") -> list[str]:
    """Bitrates valid for ``codec``; ``keep`` adds the source value if it is off-list."""
    codec = str(codec or "").strip().lower()
    values = set(AUDIO_CODEC_BITRATES.get(codec, ()))
    if values:
        kept = _audio_choice_number(keep, audio_bitrate_kbps)
        if kept:
            values.add(kept)
    return [f"{value}k" for value in sorted(values)]


def audio_codec_sample_rate_options(codec: str, keep: Any = "") -> list[str]:
    """Sample rates valid for ``codec``; ``keep`` adds the source value if it is off-list."""
    codec = str(codec or "").strip().lower()
    values = set(AUDIO_CODEC_SAMPLE_RATES.get(codec, (AUDIO_DEFAULT_SAMPLE_RATE,)))
    kept = _audio_choice_number(keep, _audio_sample_rate_number)
    if kept:
        values.add(kept)
    return [str(value) for value in sorted(values)]


def _nearest_audio_choice(options: list[str], target: int | None, fallback: int, parser: Callable[[str], int | None]) -> str:
    if not options:
        return ""
    numbers = {option: _audio_choice_number(option, parser) or 0 for option in options}
    wanted = target if target else fallback
    return min(options, key=lambda option: (abs(numbers[option] - wanted), -numbers[option]))


def snap_audio_bitrate(codec: str, value: Any, keep: Any = "") -> str:
    """Return ``value`` if valid for ``codec``, else the closest valid bitrate."""
    codec = str(codec or "").strip().lower()
    options = audio_codec_bitrate_options(codec, keep)
    if not options:
        return ""
    current = _audio_choice_number(value, audio_bitrate_kbps)
    if current and f"{current}k" in options:
        return f"{current}k"
    fallback = AUDIO_CODEC_DEFAULT_BITRATES.get(codec, 192)
    return _nearest_audio_choice(options, current, fallback, audio_bitrate_kbps)


def snap_audio_sample_rate(codec: str, value: Any, keep: Any = "") -> str:
    """Return ``value`` if valid for ``codec``, else the closest valid sample rate."""
    options = audio_codec_sample_rate_options(codec, keep)
    current = _audio_choice_number(value, _audio_sample_rate_number)
    if current and str(current) in options:
        return str(current)
    return _nearest_audio_choice(options, current, AUDIO_DEFAULT_SAMPLE_RATE, _audio_sample_rate_number)


def ffmpeg_audio_output_args(task: AudioAdjustTask) -> list[str]:
    encoder = FFMPEG_AUDIO_ENCODERS[task.codec]
    args = ["-c:a", encoder]
    if task.codec == "dts":
        args.extend(["-strict", "-2"])
    bitrate = audio_encoder_bitrate(task)
    if task.codec not in AUDIO_CODECS_WITHOUT_BITRATE and bitrate:
        args.extend(["-b:a", bitrate])
    if task.sample_rate.strip():
        args.extend(["-ar", task.sample_rate.strip()])
    if task.channel_layout.strip():
        args.extend(["-channel_layout", task.channel_layout.strip()])
    return args


def ffmpeg_audio_filter_chain(task: AudioAdjustTask) -> list[str]:
    filters = []
    volume = normalise_audio_volume_multiplier(task.volume_multiplier)
    if volume != 1:
        filters.append(f"volume={volume:g}")
    if abs(task.speed_factor - 1.0) > 0.0001:
        speed = task.speed_factor
        if speed < 0.5:
            current = speed
            while current < 0.5:
                filters.append("atempo=0.5")
                current *= 2
            if current > 1.0:
                filters.append(f"atempo={current:.6f}")
            elif current < 0.9999:
                filters.append(f"atempo={current:.6f}")
        elif speed > 2.0:
            remaining = speed
            while remaining > 2.0:
                filters.append("atempo=2.0")
                remaining /= 2.0
            if remaining > 1.0001:
                filters.append(f"atempo={remaining:.6f}")
            elif remaining < 0.9999:
                filters.append(f"atempo={remaining:.6f}")
        else:
            filters.append(f"atempo={speed:.6f}")

    return filters


def ffmpeg_can_drop_changed_frames(ffmpeg: str) -> bool:
    args = [ffmpeg, "-hide_banner", "-h", "full"]
    try:
        process = subprocess.run(
            args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **subprocess_common_kwargs(),
            check=False, env=third_party_subprocess_env(), executable=third_party_subprocess_executable(args),
        )
    except OSError:
        return False
    return "-drop_changed" in (process.stdout or "")


def ffmpeg_audio_filter_args(task: AudioAdjustTask, gap_filter: str = "") -> list[str]:
    filters = [*([gap_filter] if gap_filter else []), *ffmpeg_audio_filter_chain(task)]
    if not filters:
        return []
    return ["-filter:a", ",".join(filters)]


def run_logged_process(args: list[str], log: Callable[[str], None]) -> None:
    log(ui_text("log_audio_adjust_command"))
    log(command_preview(args))
    process = subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        **subprocess_common_kwargs(),
        env=third_party_subprocess_env(),
        executable=third_party_subprocess_executable(args),
        bufsize=1,
    )
    assert process.stdout is not None
    for line in process.stdout:
        log(line.rstrip())
    return_code = process.wait()
    if return_code != 0:
        raise UserVisibleError(ui_text("error_ffmpeg_exit", code=return_code))


def run_cancellable_logged_process(
    args: list[str],
    log: Callable[[str], None],
    *,
    cancel_event: threading.Event | None = None,
    register_process: Callable[[subprocess.Popen[Any]], None] | None = None,
    unregister_process: Callable[[subprocess.Popen[Any]], None] | None = None,
    accepted_codes: tuple[int, ...] = (0,),
) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise OperationCancelled(ui_text("log_operation_cancelled"))
    log(ui_text("log_audio_adjust_command"))
    log(command_preview(args))
    process = subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        **subprocess_common_kwargs(),
        env=third_party_subprocess_env(),
        executable=third_party_subprocess_executable(args),
        bufsize=1,
    )
    if register_process is not None:
        register_process(process)
    try:
        if cancel_event is not None and cancel_event.is_set():
            terminate_process(process)
            raise OperationCancelled(ui_text("log_operation_cancelled"))
        assert process.stdout is not None
        for line in process.stdout:
            if cancel_event is not None and cancel_event.is_set():
                terminate_process(process)
                break
            log(line.rstrip())
        if cancel_event is not None and cancel_event.is_set():
            terminate_process(process)
            raise OperationCancelled(ui_text("log_operation_cancelled"))
        return_code = process.wait()
        if cancel_event is not None and cancel_event.is_set():
            raise OperationCancelled(ui_text("log_operation_cancelled"))
    finally:
        if unregister_process is not None:
            unregister_process(process)

    if return_code not in accepted_codes:
        raise UserVisibleError(ui_text("error_ffmpeg_exit", code=return_code))


def publish_audio_adjust_files(replacements: dict[Path, Path], removals: set[Path], staging: Path) -> None:
    """Publish the audio and its sidecars together, rolling back failed moves."""
    previous: dict[Path, Path] = {}
    published: dict[Path, Path] = {}
    try:
        for index, destination in enumerate(sorted(removals | replacements.keys())):
            if destination.exists() or destination.is_symlink():
                if destination.is_dir():
                    raise IsADirectoryError(str(destination))
                saved = staging / f"previous-{index}"
                destination.replace(saved)
                previous[destination] = saved
        for destination, source in replacements.items():
            destination.parent.mkdir(parents=True, exist_ok=True)
            source.replace(destination)
            published[destination] = source
    except OSError:
        for destination, source in reversed(published.items()):
            destination.replace(source)
        for destination, saved in previous.items():
            saved.replace(destination)
        raise


def audio_adjust_visible_append_path(target: Path, previous_append: Path | None) -> Path:
    """Keep the generated continuation beside the silence without replacing user parts."""
    for number in itertools.count(1):
        candidate = target.with_name(f"{target.stem}.{number}{target.suffix}")
        if candidate == previous_append or not (candidate.exists() or candidate.is_symlink()):
            return candidate


def run_audio_adjust_task(
    task: AudioAdjustTask,
    log: Callable[[str], None],
    *,
    cancel_event: threading.Event | None = None,
    register_process: Callable[[subprocess.Popen[Any]], None] | None = None,
    unregister_process: Callable[[subprocess.Popen[Any]], None] | None = None,
) -> Path:
    validate_audio_adjust_task(task)
    ffmpeg = ffmpeg_path()
    target = task.path.with_suffix(AUDIO_OUTPUT_SUFFIXES.get(task.codec, task.path.suffix))
    if target != task.path and (target.exists() or target.is_symlink()):
        raise UserVisibleError(ui_text("error_output_exists_choose", name=target.name))

    original = find_audio_adjust_source_backup(task.path)
    previous_manifest = read_audio_adjust_manifest(task.path)
    if original is None and previous_manifest.get("original"):
        raise UserVisibleError(ui_text("error_audio_restore_missing", name=task.path.name))
    source = original or task.path
    if not source.is_file():
        raise UserVisibleError(ui_text("error_asr_audio_missing", path=source))
    backup = original or audio_adjust_backup_path(task.path)
    previous_append = read_audio_adjust_delay_append_path(task.path)
    previous_cache = audio_adjust_undelayed_path(task.path)
    cache = audio_adjust_undelayed_path(target)
    settings = audio_adjust_encoding_settings(task)
    previous_settings = audio_adjust_settings(task.path)
    previous_settings.pop("delta_seconds", None)
    source_defaults = previous_manifest.get("source_defaults")
    source_identity = audio_adjust_file_identity(source)
    if previous_manifest.get("source_identity") != source_identity:
        previous_settings = {}
    encoding_fields = ("codec", "bitrate", "sample_rate", "channel_layout")
    if not previous_settings or not isinstance(source_defaults, dict) or not all(
        isinstance(source_defaults.get(key), str) for key in encoding_fields
    ):
        source_defaults = audio_probe_defaults(source) if original is not None else {
            "codec": task.original_codec or codec_from_audio_track(source),
            "bitrate": task.original_bitrate,
            "sample_rate": task.original_sample_rate,
            "channel_layout": task.original_channel_layout,
        }

    def run(args: list[str]) -> None:
        run_cancellable_logged_process(
            [ffmpeg, "-y", *args],
            log,
            cancel_event=cancel_event,
            register_process=register_process,
            unregister_process=unregister_process,
        )

    try:
        with tempfile.TemporaryDirectory(prefix=".gtmce-audio-", dir=task.path.parent) as directory:
            staging = Path(directory)
            staged_target = staging / target.name
            replacements = {target: staged_target}
            manifest_path = audio_adjust_delay_manifest_path(target)
            removals = {task.path, previous_cache, audio_adjust_delay_manifest_path(task.path)}
            if previous_append is not None and previous_append != backup:
                removals.add(previous_append)

            undelayed = source
            cache_identity = None
            gaps = audio_source_gaps(source)
            gaps_filled = False
            if (
                previous_settings == settings
                and (gaps is None or previous_manifest.get("gaps_filled"))
                and (identity := audio_adjust_file_identity(previous_cache)) is not None
                and identity == previous_manifest.get("cache_identity")
            ):
                undelayed = previous_cache
                cache_identity = identity
                gaps_filled = gaps is not None
                removals.discard(previous_cache)
            else:
                source_task = replace(
                    task,
                    original_codec=source_defaults["codec"],
                    original_bitrate=source_defaults["bitrate"],
                    original_sample_rate=source_defaults["sample_rate"],
                    original_channel_layout=source_defaults["channel_layout"],
                )
                # Moving a copied track loses its timestamp map as well, so a
                # noticeably broken source has to be re-encoded for that too.
                if audio_adjust_requires_reencode(source_task) or (gaps is not None and gaps.missing_ms >= 500):
                    undelayed = staging / f"undelayed{target.suffix}"
                    audio_input, input_args, gap_filter = source, [], ""
                    mkvmerge = third_party_tool_path("mkvmerge") if gaps is not None else None
                    if gaps is not None and mkvmerge:
                        log(ui_text("log_audio_gaps_filled", count=gaps.count, seconds=f"{gaps.missing_ms / 1000:.1f}"))
                        audio_input = staging / "timed.mka"
                        # mkvmerge warns (code 1) about each damaged packet.
                        run_cancellable_logged_process(
                            [mkvmerge, "--disable-lacing", "--timestamps", f"0:{gaps.timestamps}", str(source),
                             "--output", str(audio_input)],
                            lambda _message: None,
                            cancel_event=cancel_event,
                            register_process=register_process,
                            unregister_process=unregister_process,
                            accepted_codes=(0, 1),
                        )
                        gap_filter = "aresample=async=1:min_hard_comp=0.01"
                        if ffmpeg_can_drop_changed_frames(ffmpeg):
                            # A damaged header can claim another sample rate.
                            # That restarts the filters, and first_pts would
                            # then insert everything from zero once more.
                            input_args = ["-drop_changed:a", "1"]
                            gap_filter += ":first_pts=0"
                        gaps_filled = True
                    run([
                        *input_args, "-i", str(audio_input), "-map", "0:a:0", "-vn", "-sn", "-dn",
                        *ffmpeg_audio_filter_args(task, gap_filter), *ffmpeg_audio_output_args(task), str(undelayed),
                    ])
                    cache_identity = audio_adjust_file_identity(undelayed)
                    replacements[cache] = undelayed

            manifest: dict[str, Any] = {
                "settings": {**settings, "delta_seconds": task.delta_seconds},
                "source_defaults": source_defaults,
                "source_identity": source_identity,
                "original": backup.relative_to(media_workspace_root(task.path) or task.path.parent).as_posix(),
            }
            if cache_identity is not None:
                manifest["cache_identity"] = cache_identity
            if gaps_filled:
                manifest["gaps_filled"] = True

            if task.delta_seconds > 0:
                append = audio_adjust_visible_append_path(target, previous_append)
                if append == previous_append and previous_settings == settings and (
                    audio_adjust_file_identity(append) == audio_adjust_file_identity(undelayed)
                ):
                    removals.discard(append)
                    staged_append = append
                else:
                    staged_append = staging / append.name
                    shutil.copy2(undelayed, staged_append)
                    replacements[append] = staged_append
                seconds = f"{task.delta_seconds:.6f}".rstrip("0").rstrip(".")
                lavfi = f"anullsrc=channel_layout={task.channel_layout}:sample_rate={task.sample_rate}"
                run([
                    "-f", "lavfi", "-i", lavfi, "-t", seconds, "-vn", "-sn", "-dn",
                    *ffmpeg_audio_output_args(task), str(staged_target),
                ])
                manifest.update(audio_adjust_append_fields(target, append))
                manifest["delay_ms"] = round(task.delta_seconds * 1000)
                manifest["append_identity"] = audio_adjust_file_identity(staged_append)
            elif task.delta_seconds < 0:
                seconds = f"{abs(task.delta_seconds):.6f}".rstrip("0").rstrip(".")
                run([
                    "-i", str(undelayed), "-ss", seconds, "-map", "0:a:0", "-vn", "-sn", "-dn",
                    "-c:a", "copy", str(staged_target),
                ])
            else:
                shutil.copy2(undelayed, staged_target)

            identity = audio_adjust_file_identity(staged_target)
            if identity is None or identity[0] == 0:
                raise UserVisibleError(ui_text("error_audio_adjust_empty", name=target.name))
            if cancel_event is not None and cancel_event.is_set():
                raise OperationCancelled(ui_text("log_operation_cancelled"))
            manifest["output_identity"] = identity
            staged_manifest = staging / "settings.json"
            atomic_write_private_text(staged_manifest, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
            replacements[manifest_path] = staged_manifest

            if original is None:
                backup.parent.mkdir(parents=True, exist_ok=True)
                task.path.rename(backup)
            try:
                publish_audio_adjust_files(replacements, removals, staging)
            except OSError:
                if original is None:
                    backup.rename(task.path)
                raise
    except (OSError, ValueError) as exc:
        raise UserVisibleError(ui_text("error_file_prepare_failed", name=target.name, error=exc)) from exc

    log(ui_text("log_audio_adjust_ready", name=target.name))
    return target


def identify_mkv(source: Path) -> dict[str, Any]:
    mkvmerge = third_party_tool_path("mkvmerge")
    if not mkvmerge:
        raise UserVisibleError(ui_text("error_mkvmerge_missing"))
    if not source.exists() or not source.is_file():
        raise UserVisibleError(ui_text("error_mkv_source_not_found", source=source))

    command_variants = [
        [mkvmerge, "--identify", "--identification-format", "json", str(source)],
        [mkvmerge, "--identification-format", "json", "--identify", str(source)],
        [mkvmerge, "-J", str(source)],
    ]
    attempts: list[str] = []
    env = third_party_subprocess_env()
    cwd = str(Path(mkvmerge).parent) if os.name == "nt" else None

    def parse_payload(raw: str, command: str) -> dict[str, Any] | None:
        text_value = (raw or "").strip().lstrip("\ufeff")
        if not text_value:
            return None
        try:
            payload = json.loads(text_value)
        except json.JSONDecodeError as exc:
            attempts.append(f"json_error={exc}; command={command}; output_head={text_value[:160]!r}")
            return None
        if not payload.get("container", {}).get("recognized"):
            raise UserVisibleError(ui_text("error_mkv_not_recognized"))
        return payload

    for args in command_variants:
        process = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            **subprocess_common_kwargs(),
            check=False,
            env=env,
            cwd=cwd,
            executable=third_party_subprocess_executable(args),
        )

        stdout = process.stdout or ""
        stderr = (process.stderr or "").strip()
        command = " ".join(shlex.quote(str(part)) for part in args)
        attempts.append(
            f"pipe: returncode={process.returncode}; stdout_len={len(stdout.strip())}; "
            f"stderr={stderr or '-'}; command={command}"
        )

        if process.returncode <= 1:
            payload = parse_payload(stdout, command)
            if payload is not None:
                return payload

    # Some Windows builds can return 0 but emit nothing when stdout is captured
    # through PIPE. Retry with normal cmd.exe redirection to a temporary file.
    if os.name == "nt":
        import tempfile

        for args in command_variants:
            with tempfile.TemporaryDirectory(prefix="gtmce-mkvmerge-") as tmpdir:
                out_path = Path(tmpdir) / "identify.json"
                err_path = Path(tmpdir) / "identify.err"
                command = subprocess.list2cmdline([str(part) for part in args])
                with out_path.open("w", encoding="utf-8", errors="replace") as stdout_handle, err_path.open(
                    "w", encoding="utf-8", errors="replace"
                ) as stderr_handle:
                    process = subprocess.run(
                        args,
                        stdout=stdout_handle,
                        stderr=stderr_handle,
                        text=True,
                        check=False,
                        env=env,
                        cwd=cwd,
                        executable=third_party_subprocess_executable(args),
                        **subprocess_window_kwargs(),
                    )
                stdout_file = out_path.read_text(encoding="utf-8-sig", errors="replace") if out_path.exists() else ""
                stderr_file = err_path.read_text(encoding="utf-8-sig", errors="replace").strip() if err_path.exists() else ""
                attempts.append(
                    f"redirect: returncode={process.returncode}; file_len={len(stdout_file.strip())}; "
                    f"stderr={stderr_file or '-'}; command={command}"
                )
                if process.returncode <= 1:
                    payload = parse_payload(stdout_file, command)
                    if payload is not None:
                        return payload

    raise UserVisibleError(
        ui_text(
            "error_mkv_read_failed",
            message="mkvmerge produced no usable JSON output; " + " | ".join(attempts),
        )
    )

def clean_output_component(value: str, fallback: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", value)
    cleaned = re.sub(r"\s+", "_", cleaned).strip("._ ")
    return cleaned or fallback


def dedupe_plain_filename(name: str, used_names: set[str]) -> str:
    path = Path(name)
    stem = clean_output_component(path.stem, "item")
    suffix = path.suffix
    candidate = f"{stem}{suffix}"
    counter = 2
    while candidate.lower() in used_names:
        candidate = f"{stem}.{counter}{suffix}"
        counter += 1
    used_names.add(candidate.lower())
    return candidate


def language_for_extract_output(track: dict[str, Any]) -> str:
    properties = track.get("properties", {})
    for key in ("language", "language_ietf"):
        value = str(properties.get(key) or "").strip().lower()
        if not value:
            continue
        if key == "language_ietf":
            value = value.split("-", 1)[0]
        value = re.sub(r"[^a-z0-9]+", "", value)
        return value or "und"
    return "und"


def normalise_extract_language_override(value: str) -> str:
    language = value.strip().lower()
    if not language:
        return ""
    language = re.split(r"[,;|\s_]+", language, maxsplit=1)[0]
    language = language.split("-", 1)[0]
    language = LANG_ALIASES.get(language, language)
    return re.sub(r"[^a-z0-9]+", "", language)


def extract_item_output_language(item: ExtractItem) -> str:
    # The Qt extractor lets the user override the language directly in the
    # table for every track, not only tracks originally tagged ``und``.
    override = normalise_extract_language_override(item.language_override)
    return override or item.language


def extract_item_name_parts(item: ExtractItem) -> list[str]:
    parts = list(item.name_prefix_parts)
    if item.language:
        parts.append(extract_item_output_language(item))
    parts.extend(item.name_suffix_parts)
    return parts


def rebuild_extract_output_names(items: list[ExtractItem]) -> None:
    counters: dict[tuple[str, str], int] = {}
    used_names: set[str] = set()
    for item in items:
        if item.kind == "track" and item.extension:
            item.output_name = make_numbered_track_name(
                extract_item_name_parts(item),
                item.extension,
                counters,
                used_names,
            )
        else:
            used_names.add(item.output_name.lower())


def track_output_extension(track: dict[str, Any]) -> str:
    properties = track.get("properties", {})
    codec_id = str(properties.get("codec_id") or "").upper()
    codec = str(track.get("codec") or "").lower()
    track_type = str(track.get("type") or "")

    if track_type == "video":
        if "AVC" in codec_id or "H.264" in codec_id or "H264" in codec_id or "h.264" in codec or "h264" in codec or "avc" in codec:
            return "h264"
        if "HEVC" in codec_id or "H.265" in codec_id or "H265" in codec_id or "h.265" in codec or "h265" in codec or "hevc" in codec:
            return "h265"
        if "AV1" in codec_id or "av1" in codec:
            return "ivf"
        if "VP9" in codec_id or "vp9" in codec:
            return "ivf"
        if "MPEG2" in codec_id or "MPEG-2" in codec_id or "mpeg-2" in codec or "mpeg2" in codec:
            return "m2v"
        return "video"

    if track_type == "audio":
        if "EAC3" in codec_id or "E-AC-3" in codec:
            return "eac3"
        if "AC3" in codec_id or "AC-3" in codec:
            return "ac3"
        if "DTS" in codec_id or "dts" in codec:
            return "dts"
        if "TRUEHD" in codec_id or "truehd" in codec:
            return "thd"
        if "AAC" in codec_id or "aac" in codec:
            return "aac"
        if "FLAC" in codec_id or "flac" in codec:
            return "flac"
        if "OPUS" in codec_id or "opus" in codec:
            return "opus"
        if "VORBIS" in codec_id or "vorbis" in codec:
            return "ogg"
        if "L3" in codec_id or "mp3" in codec:
            return "mp3"
        if "L2" in codec_id or "mp2" in codec:
            return "mp2"
        if "PCM" in codec_id or "pcm" in codec:
            return "wav"
        return "audio"

    if track_type == "subtitles":
        if "UTF8" in codec_id or "subrip" in codec or "srt" in codec:
            return "srt"
        if (
            "MOV_TEXT" in codec_id
            or "TX3G" in codec_id
            or "timed text" in codec
            or "mov_text" in codec
        ):
            return "srt"
        if "ASS" in codec_id or "ass" in codec:
            return "ass"
        if "SSA" in codec_id or "ssa" in codec:
            return "ssa"
        if "WEBVTT" in codec_id or "webvtt" in codec:
            return "vtt"
        if "PGS" in codec_id or "hdmv" in codec:
            return "sup"
        if codec == "dvb_teletext":
            return "srt"
        if codec in {"dvb_subtitle", "dvd_subtitle"}:
            # FFmpeg names. Bitmap subtitles without a raw FFmpeg muxer: its
            # ".sub" is MicroDVD text, so keep them in a Matroska file.
            return "mks"
        return "sub"

    return "bin"


def parse_duration_seconds(value: Any) -> float:
    if isinstance(value, (int, float)) and value > 0:
        return float(value) / 1_000_000_000
    raw = str(value or "").strip()
    if not raw:
        return 0.0
    if re.fullmatch(r"\d+(?:\.\d+)?", raw):
        numeric = float(raw)
        return numeric / 1_000_000_000 if numeric > 1_000 else numeric
    match = re.fullmatch(r"(\d+):(\d+):(\d+(?:\.\d+)?)", raw)
    if match:
        hours, minutes, seconds = match.groups()
        return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    return 0.0


COMMON_FPS_RATES = {
    "23.976": 24000 / 1001,
    "24": 24,
    "25": 25,
    "29.970": 30000 / 1001,
    "30": 30,
    "50": 50,
    "59.940": 60000 / 1001,
    "60": 60,
}


def format_fps_value(fps: float) -> str:
    for label, expected in COMMON_FPS_RATES.items():
        if abs(fps - expected) < 0.02:
            return label
    if abs(fps - round(fps)) < 0.01:
        return str(int(round(fps)))
    return f"{fps:.3f}".rstrip("0").rstrip(".")


def parse_fps_rate(value: Any) -> float:
    raw = str(value or "").strip().lower()
    if not raw or raw in {"0/0", "n/a", "none"}:
        return 0.0
    if re.fullmatch(r"\d+(?:\.\d+)?", raw):
        fps = float(raw)
        return fps if fps > 0 else 0.0
    match = re.fullmatch(r"(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)", raw)
    if not match:
        return 0.0
    numerator, denominator = (float(part) for part in match.groups())
    if numerator <= 0 or denominator <= 0:
        return 0.0
    return numerator / denominator


def fps_from_rate(value: Any) -> str:
    fps = parse_fps_rate(value)
    return format_fps_value(fps) if fps > 0 else ""


def fps_from_track(track: dict[str, Any]) -> str:
    properties = track.get("properties", {})
    duration_seconds = parse_duration_seconds(properties.get("default_duration"))
    if duration_seconds > 0:
        return format_fps_value(1 / duration_seconds)
    for key in ("frame_rate", "frames_per_second", "fps", "video_frame_rate"):
        fps = fps_from_rate(properties.get(key) or track.get(key))
        if fps:
            return fps
    return ""


def ffprobe_video_fps_for_source(source: Path) -> tuple[dict[int, str], list[str]]:
    ffprobe = ffprobe_path(auto_install=False)
    if not ffprobe:
        return {}, []
    args = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "v",
        "-show_entries",
        "stream=index,avg_frame_rate,r_frame_rate",
        "-of",
        "json",
        str(source),
    ]
    process = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        **subprocess_common_kwargs(),
        check=False,
        env=third_party_subprocess_env(),
        executable=third_party_subprocess_executable(args),
    )
    if process.returncode != 0 or not process.stdout.strip():
        return {}, []
    try:
        payload = json.loads(process.stdout)
    except json.JSONDecodeError:
        return {}, []

    by_stream_index: dict[int, str] = {}
    by_video_order: list[str] = []
    for stream in payload.get("streams", []):
        fps = fps_from_rate(stream.get("avg_frame_rate")) or fps_from_rate(
            stream.get("r_frame_rate")
        )
        if not fps:
            continue
        by_video_order.append(fps)
        try:
            stream_index = int(stream.get("index"))
        except (TypeError, ValueError):
            continue
        by_stream_index[stream_index] = fps
    return by_stream_index, by_video_order


def video_fps_from_track(
    track: dict[str, Any],
    track_id: int,
    video_index: int,
    ffprobe_fps_by_stream_index: dict[int, str],
    ffprobe_fps_by_video_order: list[str],
) -> str:
    fps = fps_from_track(track)
    if fps:
        return fps
    fps = ffprobe_fps_by_stream_index.get(track_id, "")
    if fps:
        return fps
    if video_index < len(ffprobe_fps_by_video_order):
        return ffprobe_fps_by_video_order[video_index]
    return ""


def first_video_fps_from_identify_payload(identify_payload: dict[str, Any], source: Path | None = None) -> str:
    ffprobe_fps_by_stream_index: dict[int, str] = {}
    ffprobe_fps_by_video_order: list[str] = []
    if source is not None:
        ffprobe_fps_by_stream_index, ffprobe_fps_by_video_order = ffprobe_video_fps_for_source(source)

    video_index = 0
    for track in identify_payload.get("tracks", []):
        if str(track.get("type") or "").lower() != "video":
            continue
        try:
            track_id = int(track.get("id"))
        except (TypeError, ValueError):
            track_id = video_index
        fps = video_fps_from_track(
            track,
            track_id,
            video_index,
            ffprobe_fps_by_stream_index,
            ffprobe_fps_by_video_order,
        )
        if fps:
            return fps
        video_index += 1
    return ""


def detect_video_fps_from_media_path(path: Path) -> str:
    if media_kind_from_path(path) != "video" and path.suffix.lower() not in VIDEO_CONTAINER_EXTENSIONS:
        return ""

    # Priority order:
    # 1) explicit FPS token in raw/video filename, e.g. und.25.h264
    # 2) real media metadata through ffprobe / mkvmerge identify
    # 3) fallback FPS token from parent/release title
    filename_fps = infer_video_fps_from_text(path.stem)
    if filename_fps:
        return filename_fps

    _ffprobe_by_stream, ffprobe_by_order = ffprobe_video_fps_for_source(path)
    if ffprobe_by_order:
        return ffprobe_by_order[0]

    if path.suffix.lower() in VIDEO_CONTAINER_EXTENSIONS:
        try:
            fps = first_video_fps_from_identify_payload(identify_mkv(path), path)
        except UserVisibleError:
            fps = ""
        if fps:
            return fps

    return infer_video_fps_from_text(path.parent.name)


def discover_video_fps_candidate_paths(media_dir: Path) -> list[Path]:
    """Return video/container files that can carry a reliable FPS value.

    Track folders can contain extracted elementary video streams such as .h264/.h265,
    but users also often point the app at a folder that still contains the original
    .mkv/.mp4 source.  ID lookup must therefore scan both groups instead of relying
    only on raw track extensions or release-name tokens.
    """
    candidates: list[Path] = []
    seen: set[str] = set()

    def add(path: Path) -> None:
        key = str(path).lower()
        if key not in seen:
            seen.add(key)
            candidates.append(path)

    for path in discover_media_track_paths(media_dir):
        if media_kind_from_path(path) == "video":
            add(path)
    for path in video_sources_in_folder(media_dir):
        add(path)

    return sorted(candidates, key=natural_path_sort_key)


def detect_first_video_fps_from_media_dir(media_dir: Path) -> str:
    # First pass: extracted raw tracks commonly store FPS only in filenames
    # like und.25.h264. Read those tokens before any metadata probing.
    for track_path in discover_video_fps_candidate_paths(media_dir):
        if media_kind_from_path(track_path) == "video":
            fps = infer_video_fps_from_text(track_path.stem)
            if fps:
                return fps

    # Second pass: use actual media metadata when available.
    for track_path in discover_video_fps_candidate_paths(media_dir):
        fps = detect_video_fps_from_media_path(track_path)
        if fps:
            return fps

    # Final fallback: release/folder title. Do not reuse UI's previous FPS here.
    return infer_video_fps_from_text(media_dir.name)


def is_truthy_property(properties: dict[str, Any], *names: str) -> bool:
    for name in names:
        value = properties.get(name)
        if isinstance(value, bool):
            if value:
                return True
        elif str(value).strip().lower() in {"1", "true", "yes"}:
            return True
    return False


def is_forced_extract_track(track: dict[str, Any]) -> bool:
    properties = track.get("properties", {})
    name = str(properties.get("track_name") or track.get("name") or "").lower()
    return is_truthy_property(properties, "forced_track", "forced") or "forced" in name


def is_sdh_extract_track(track: dict[str, Any]) -> bool:
    properties = track.get("properties", {})
    name = str(properties.get("track_name") or track.get("name") or "").lower()
    return is_truthy_property(
        properties,
        "hearing_impaired",
        "hearing_impaired_flag",
    ) or bool(re.search(r"\b(sdh|hi|cc|hearing impaired)\b", name))


def make_numbered_track_name(
    parts: list[str],
    extension: str,
    counters: dict[tuple[str, str], int],
    used_names: set[str],
) -> str:
    base = ".".join(clean_output_component(part, "und") for part in parts if part)
    if not base:
        base = "track"
    key = (base.lower(), extension.lower())
    counters[key] = counters.get(key, 0) + 1
    if counters[key] == 1:
        candidate = f"{base}.{extension}"
    else:
        candidate = f"{base}.({counters[key]}).{extension}"

    while candidate.lower() in used_names:
        counters[key] += 1
        candidate = f"{base}.({counters[key]}).{extension}"
    used_names.add(candidate.lower())
    return candidate


def build_extract_items(identify_payload: dict[str, Any], source: Path | None = None) -> list[ExtractItem]:
    items: list[ExtractItem] = []
    counters: dict[tuple[str, str], int] = {}
    used_names: set[str] = set()
    use_mkvextract = source is None or source_uses_mkvextract(source)
    ffprobe_fps_by_stream_index: dict[int, str] = {}
    ffprobe_fps_by_video_order: list[str] = []
    if source is not None and not use_mkvextract:
        ffprobe_fps_by_stream_index, ffprobe_fps_by_video_order = ffprobe_video_fps_for_source(
            source
        )
    video_index = 0

    for track in identify_payload.get("tracks", []):
        track_id = int(track.get("id"))
        track_type = str(track.get("type") or "track")
        language = language_for_extract_output(track)
        extension = track_output_extension(track)
        prefix_parts: list[str] = []
        suffix_parts: list[str] = []
        if track_type == "subtitles":
            if is_forced_extract_track(track):
                prefix_parts.append("forced")
            if is_sdh_extract_track(track):
                prefix_parts.append("sdh")
        if track_type == "video":
            fps = video_fps_from_track(
                track,
                track_id,
                video_index,
                ffprobe_fps_by_stream_index,
                ffprobe_fps_by_video_order,
            )
            if fps:
                suffix_parts.append(fps)
            video_index += 1

        output_name = make_numbered_track_name(
            [*prefix_parts, language, *suffix_parts],
            extension,
            counters,
            used_names,
        )
        codec = str(track.get("codec") or "")
        label = ui_text(
            "extract_label_track",
            track_id=track_id,
            track_type=track_type,
            language=language,
            codec=codec,
        )
        items.append(
            ExtractItem(
                key=f"track:{track_id}",
                kind="track",
                item_id=track_id,
                label=label,
                output_name=output_name,
                language=language,
                extension=extension,
                track_type=track_type,
                name_prefix_parts=tuple(prefix_parts),
                name_suffix_parts=tuple(suffix_parts),
                codec_delay_ns=int(track.get("properties", {}).get("codec_delay") or 0),
                source_fps=fps if track_type == "video" else "",
                source_default_duration_ns=(
                    int(track.get("properties", {}).get("default_duration") or 0)
                    if use_mkvextract and track_type == "video" else 0
                ),
                codec=codec,
            )
        )

    if use_mkvextract:
        for attachment in identify_payload.get("attachments", []):
            attachment_id = int(attachment.get("id"))
            properties = attachment.get("properties", {})
            name = str(
                properties.get("file_name")
                or attachment.get("file_name")
                or attachment.get("name")
                or f"attachment.{attachment_id}.bin"
            )
            output_name = dedupe_plain_filename(name, used_names)
            content_type = str(properties.get("content_type") or attachment.get("content_type") or "")
            label = ui_text(
                "extract_label_attachment",
                attachment_id=attachment_id,
                description=content_type or output_name,
            )
            items.append(
                ExtractItem(
                    key=f"attachment:{attachment_id}",
                    kind="attachment",
                    item_id=attachment_id,
                    label=label,
                    output_name=output_name,
                )
            )

    if identify_payload.get("chapters"):
        output_name = dedupe_plain_filename("chapters.txt", used_names)
        items.append(
            ExtractItem(
                key="chapters",
                kind="chapters",
                item_id=None,
                label=ui_text("extract_label_chapters") if use_mkvextract else "Chapters | ffmetadata",
                output_name=output_name,
            )
        )

    if identify_payload.get("global_tags") or identify_payload.get("track_tags"):
        output_name = dedupe_plain_filename("tags.xml" if use_mkvextract else "metadata.txt", used_names)
        items.append(
            ExtractItem(
                key="tags",
                kind="tags",
                item_id=None,
                label=ui_text("extract_label_tags") if use_mkvextract else "Metadata | ffmetadata",
                output_name=output_name,
            )
        )

    return items


def first_video_fps_from_items(items: list[ExtractItem]) -> str:
    for item in items:
        if item.kind != "track":
            continue
        match = re.search(
            r"(?:^|\.)(\d{2,3}(?:\.\d+)?)(?:\.\(\d+\))?(?:\.[^.]+)$",
            item.output_name,
        )
        if match:
            return match.group(1)
    return ""


def build_mkvextract_args(
    source: Path,
    output_dir: Path,
    items: list[ExtractItem],
) -> list[str]:
    mkvextract = third_party_tool_path("mkvextract")
    if not mkvextract:
        raise UserVisibleError(ui_text("error_mkvextract_missing"))
    selected = [item for item in items if item.selected]
    if not selected:
        raise UserVisibleError(ui_text("error_extract_none_selected"))

    output_dir.mkdir(parents=True, exist_ok=True)
    args = [mkvextract, str(source)]

    track_items = [item for item in selected if item.kind == "track"]
    if track_items:
        args.append("tracks")
        args.extend(
            f"{item.item_id}:{extracted_item_output_path(output_dir, item)}"
            for item in track_items
            if item.item_id is not None
        )
        timing_items = [item for item in track_items if item.track_type in {"audio", "video"}]
        if timing_items:
            for item in timing_items:
                extracted_track_timestamps_path(extracted_item_output_path(output_dir, item)).parent.mkdir(parents=True, exist_ok=True)
            args.append("timestamps_v2")
            args.extend(
                f"{item.item_id}:{extracted_track_timestamps_path(extracted_item_output_path(output_dir, item))}"
                for item in timing_items
                if item.item_id is not None
            )

    attachment_items = [item for item in selected if item.kind == "attachment"]
    if attachment_items:
        args.append("attachments")
        args.extend(
            f"{item.item_id}:{extracted_item_output_path(output_dir, item)}"
            for item in attachment_items
            if item.item_id is not None
        )

    for item in selected:
        if item.kind == "chapters":
            args.extend(["chapters", "--simple", str(extracted_item_output_path(output_dir, item))])
        elif item.kind == "tags":
            args.extend(["tags", str(extracted_item_output_path(output_dir, item))])

    return args


def detect_extract_container(source: Path) -> str:
    """Inspect the actual file signature, never trust a renamed extension.

    An EBML header identifies Matroska/WebM; an ISO-BMFF ``ftyp`` box
    identifies MP4/MOV/M4V. Other nonempty headers are not Matroska.
    An unreadable/missing/empty file keeps the old extension fallback so
    test fixtures and unavailable files don't misidentify an unknown format.
    """
    try:
        with source.open("rb") as stream:
            header = stream.read(16)
    except OSError:
        return "unknown"
    if not header:
        return "unknown"
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        return "matroska"
    if len(header) >= 8 and header[4:8] == b"ftyp":
        return "mp4"
    return "other"


def source_uses_mkvextract(source: Path) -> bool:
    content_type = detect_extract_container(source)
    if content_type != "unknown":
        return content_type == "matroska"
    return source.suffix.lower() in MATROSKA_EXTRACT_EXTENSIONS


def source_is_mpegts(source: Path) -> bool:
    """Recognize MPEG-TS by its sync bytes, or by name if a capture starts mid-packet."""
    try:
        with source.open("rb") as stream:
            header = stream.read(197)
    except OSError:
        header = b""
    # Plain packets are 188 bytes; M2TS puts a 4-byte timecode before each one.
    if len(header) > 188 and header[0] == header[188] == 0x47:
        return True
    if len(header) > 196 and header[4] == header[196] == 0x47:
        return True
    return source.suffix.lower() in MPEGTS_EXTENSIONS and detect_extract_container(source) in {"other", "unknown"}


def extract_container_mismatch(source: Path) -> str:
    """Report only recognizable, mislabeled Matroska/MP4 content."""
    actual = detect_extract_container(source)
    if actual == "matroska" and source.suffix.lower() not in MATROSKA_EXTRACT_EXTENSIONS:
        return "Matroska/WebM"
    if actual == "mp4" and source.suffix.lower() in MATROSKA_EXTRACT_EXTENSIONS:
        return "MP4/MOV"
    return ""


def identify_extract_source(source: Path) -> dict[str, Any]:
    """Use real FFmpeg stream indexes when extracting non-Matroska media.

    mkvmerge can identify MP4 tracks, but its track IDs need not match the
    stream indexes used by ffmpeg's ``-map 0:N``. Retain its container/chapter
    information, while taking the actual stream IDs from ffprobe.
    """
    payload = identify_mkv(source)
    if source_uses_mkvextract(source):
        return payload
    ffprobe = ffprobe_path(auto_install=False)
    if not ffprobe:
        return payload
    args = [ffprobe, "-v", "error", "-show_streams", "-of", "json", str(source)]
    process = subprocess.run(
        args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        **subprocess_common_kwargs(), check=False,
        env=third_party_subprocess_env(),
        executable=third_party_subprocess_executable(args),
    )
    if process.returncode != 0 or not process.stdout.strip():
        return payload
    try:
        probe = json.loads(process.stdout)
    except json.JSONDecodeError:
        return payload
    tracks = []
    for stream in probe.get("streams", []):
        kind = stream.get("codec_type")
        if kind not in {"video", "audio", "subtitle"}:
            continue
        # Cover art is not a normal video elementary stream.
        flags = stream.get("disposition") or {}
        if flags.get("attached_pic"):
            continue
        tags = stream.get("tags") or {}
        codec = str(stream.get("codec_name") or "")
        tracks.append({
            "id": int(stream["index"]),
            "type": "subtitles" if kind == "subtitle" else kind,
            "codec": codec,
            "properties": {
                "language": tags.get("language") or "und",
                "codec_id": codec.upper(),
                "track_name": tags.get("title") or "",
                "forced_track": flags.get("forced", 0),
                "hearing_impaired": flags.get("hearing_impaired", 0),
                "frame_rate": stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "",
            },
        })
    if tracks:
        payload = dict(payload)
        payload["tracks"] = tracks
    return payload


def apply_extract_language_selection(
    items: list[ExtractItem],
    audio_languages: str,
    subtitle_languages: str,
    *,
    audio_only: bool = False,
    subtitle_only: bool = False,
) -> None:
    """Preselect requested audio/subtitle languages without hiding any tracks.

    Video, chapters, tags and attachments retain their original selection.
    Unknown language tracks are disabled unless the user explicitly lists und.
    All rows remain manually toggleable in the extraction dialog.
    """
    audio_set = set(parse_language_order(audio_languages)) if audio_only else None
    subtitle_set = set(parse_language_order(subtitle_languages)) if subtitle_only else None
    for item in items:
        if item.kind != "track":
            continue
        allowed = audio_set if item.track_type == "audio" else (
            subtitle_set if item.track_type == "subtitles" else None
        )
        if allowed is not None:
            language = normalise_extract_language_override(item.language) or "und"
            item.selected = language in allowed


def ffmpeg_extract_extension(item: ExtractItem) -> str:
    """Return a real filename extension that ffmpeg can infer as an output format."""
    ext = item.extension.lower().lstrip(".")
    if ext == "sub":
        return "mks"
    if ext and ext not in {"video", "audio", "track", "bin"}:
        return ext

    label = item.label.lower()
    output = item.output_name.lower()
    probe = f"{label} {output}"

    if ext == "video" or "| video |" in probe:
        if "avc" in probe or "h.264" in probe or "h264" in probe:
            return "h264"
        if "hevc" in probe or "h.265" in probe or "h265" in probe:
            return "h265"
        if "mpeg-2" in probe or "mpeg2" in probe:
            return "m2v"
        if "av1" in probe or "vp9" in probe:
            return "mkv"
        return "mkv"

    if ext == "audio" or "| audio |" in probe:
        if "aac" in probe:
            return "aac"
        if "e-ac-3" in probe or "eac3" in probe:
            return "eac3"
        if "ac-3" in probe or "ac3" in probe:
            return "ac3"
        if "dts" in probe:
            return "dts"
        if "flac" in probe:
            return "flac"
        if "opus" in probe:
            return "opus"
        if "mp3" in probe:
            return "mp3"
        if "pcm" in probe or "wav" in probe:
            return "wav"
        return "mka"

    return ext or "bin"


def ffmpeg_extract_output_path(output_dir: Path, item: ExtractItem, used_paths: set[str]) -> Path:
    extension = ffmpeg_extract_extension(item)
    original = Path(item.output_name)
    stem = original.stem or "track"

    if original.suffix.lower().lstrip(".") == extension:
        candidate = extracted_item_output_path(output_dir, item, name=original.name)
    else:
        candidate = extracted_item_output_path(output_dir, item, name=f"{stem}.{extension}")

    counter = 2
    while str(candidate).lower() in used_paths:
        candidate = extracted_item_output_path(output_dir, item, name=f"{stem}.{counter}.{extension}")
        counter += 1
    used_paths.add(str(candidate).lower())
    return candidate


def ffmpeg_video_bsf_for_extension(extension: str) -> str:
    ext = extension.lower().lstrip(".")
    if ext == "h264":
        return "h264_mp4toannexb"
    if ext in {"h265", "hevc"}:
        return "hevc_mp4toannexb"
    return ""


def item_is_subtitle_track(item: ExtractItem) -> bool:
    if item.track_type == "subtitles":
        return True
    return "| subtitles |" in item.label.lower()


def ffmpeg_subtitle_encoder_for_extension(extension: str) -> str:
    ext = extension.lower().lstrip(".")
    return {
        "srt": "srt",
        "vtt": "webvtt",
        "ass": "ass",
    }.get(ext, "")


def extracted_track_packets_path(path: Path) -> Path:
    return _workspace.control_path(path, ".packets.txt")


def ffmpeg_extract_output_args(item: ExtractItem, extension: str) -> list[str]:
    codec = item.codec.lower()
    if item_is_subtitle_track(item):
        encoder = ffmpeg_subtitle_encoder_for_extension(extension)
        if encoder:
            return ["-c:s", encoder]
        return ["-c", "copy", *(["-f", "matroska"] if extension == "mks" else [])]
    if codec == "aac_latm":
        # Broadcast AAC cannot be copied into ADTS; mkvmerge reads LOAS/LATM.
        return ["-c", "copy", "-f", "latm"]
    if codec in {"pcm_bluray", "pcm_dvd"}:
        return ["-c:a", "pcm_s24le"]
    bsf = ffmpeg_video_bsf_for_extension(extension)
    return ["-c", "copy", *(["-bsf:v", bsf] if bsf else [])]


def build_ffmpeg_extract_args(
    source: Path,
    output_dir: Path,
    items: list[ExtractItem],
) -> list[str]:
    ffmpeg = ffmpeg_path()
    selected = [item for item in items if item.selected]
    if not selected:
        raise UserVisibleError(ui_text("error_extract_none_selected"))

    unsupported_items = [item for item in selected if item.kind not in {"track", "chapters", "tags"}]
    if unsupported_items:
        raise UserVisibleError(ui_text("error_extract_non_matroska_metadata"))

    output_dir.mkdir(parents=True, exist_ok=True)
    args = [ffmpeg, "-hide_banner", "-y"]
    for item in selected:
        if item.kind == "track" and item.codec.lower() == "dvb_teletext":
            # Decode the subtitle pages only, not news/weather/programme pages.
            args.extend([
                f"-txt_page:{item.item_id}", "subtitle",
                f"-txt_format:{item.item_id}", "text",
                f"-fix_sub_duration:{item.item_id}",
            ])
    args.extend(["-i", str(source)])
    log_packets = source_is_mpegts(source)

    used_paths: set[str] = set()
    for item in selected:
        if item.kind != "track" or item.item_id is None:
            continue
        output_path = ffmpeg_extract_output_path(output_dir, item, used_paths)
        output_extension = output_path.suffix.lower().lstrip(".")
        args.extend(["-map", f"0:{item.item_id}"])
        args.extend(ffmpeg_extract_output_args(item, output_extension))
        args.append(str(output_path))
        if log_packets and item.codec.lower() != "dvb_teletext":
            # Raw tracks lose their timestamps, but broadcast audio and video
            # start at different times. List the packets in the same pass.
            packets = extracted_track_packets_path(output_path)
            packets.parent.mkdir(parents=True, exist_ok=True)
            args.extend(["-map", f"0:{item.item_id}", "-c", "copy", "-f", "framecrc", str(packets)])

    for item in selected:
        if item.kind == "chapters":
            output_path = extracted_item_output_path(output_dir, item)
            args.extend([
                "-map_metadata",
                "-1",
                "-map_chapters",
                "0",
                "-f",
                "ffmetadata",
                str(output_path),
            ])
        elif item.kind == "tags":
            output_path = extracted_item_output_path(output_dir, item)
            args.extend([
                "-map_metadata",
                "0",
                "-map_chapters",
                "-1",
                "-f",
                "ffmetadata",
                str(output_path),
            ])

    return args


def read_packet_timestamps(packets: Path) -> list[Decimal]:
    """Return framecrc packet times in milliseconds, in presentation order."""
    numerator, denominator = Decimal(1), Decimal(1000)
    result: list[Decimal] = []
    with packets.open(encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("#tb "):
                numerator, denominator = map(Decimal, line.split(":", 1)[1].strip().split("/"))
            elif line.strip() and not line.startswith("#"):
                _stream, dts, pts, duration = (part.strip() for part in line.split(",", 4)[:4])
                value = pts if pts != "NOPTS" else dts
                if value != "NOPTS":
                    result.append(Decimal(value) * 1000 * numerator / denominator)
                else:
                    # Every packet needs an entry, or later ones would shift.
                    step = Decimal(duration) * 1000 * numerator / denominator
                    result.append(result[-1] + step if result else Decimal(0))
    return sorted(result)


def finish_ffmpeg_extract(source: Path, output_dir: Path, items: list[ExtractItem]) -> list[str]:
    """Save MPEG-TS track timing and return the names of removed empty subtitles."""
    if not source_is_mpegts(source):
        return []
    empty: list[str] = []
    used_paths: set[str] = set()
    for item in items:
        if not item.selected or item.kind != "track" or item.item_id is None:
            continue
        path = ffmpeg_extract_output_path(output_dir, item, used_paths)
        packets = extracted_track_packets_path(path)
        try:
            if item_is_subtitle_track(item):
                has_content = bool(read_packet_timestamps(packets)) if packets.is_file() else (
                    path.is_file() and path.stat().st_size > 0
                )
                if not has_content:
                    path.unlink(missing_ok=True)
                    empty.append(path.name)
            elif packets.is_file() and media_kind_from_path(path) is not None:
                timestamps = read_packet_timestamps(packets)
                if timestamps:
                    atomic_write_private_text(
                        extracted_track_timestamps_path(path),
                        "\n".join(["# timestamp format v2", *(f"{value:.6f}" for value in timestamps)]) + "\n",
                    )
            packets.unlink(missing_ok=True)
        except (OSError, ValueError, InvalidOperation) as exc:
            raise UserVisibleError(ui_text("error_file_prepare_failed", name=path.name, error=exc)) from exc
    write_extracted_track_timing(output_dir, items)
    return empty


def build_extract_command(
    source: Path,
    output_dir: Path,
    items: list[ExtractItem],
) -> tuple[list[str], str, str]:
    if source_uses_mkvextract(source):
        return (
            build_mkvextract_args(source, output_dir, items),
            "log_mkvextract_command",
            "error_mkvextract_exit",
        )
    return (
        build_ffmpeg_extract_args(source, output_dir, items),
        "log_ffmpeg_extract_command",
        "error_ffmpeg_extract_exit",
    )
