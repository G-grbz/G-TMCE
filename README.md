

<p align="center">
  <a href="https://github.com/G-grbz/G-TMCE/actions/workflows/ci.yml"><img src="https://github.com/G-grbz/G-TMCE/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/G-grbz/G-TMCE/actions/workflows/codeql.yml"><img src="https://github.com/G-grbz/G-TMCE/actions/workflows/codeql.yml/badge.svg" alt="CodeQL"></a>
</p>

<img width="1672" height="941" alt="g-tmce" src="https://github.com/user-attachments/assets/1fc914b0-b5d2-4e1d-9197-ec2c927d1f7c" />




Create professional MKV remuxes with TMDB metadata, artwork, chapters, language handling, and MKVToolNix automation — without manually building `mkvmerge` commands.

G-TMCE is a cross-platform PySide6/Qt 6 desktop application for creating, extracting, and managing MKV files on Linux and Windows. The interface includes native Dark and Light themes and is independent of any specific Linux desktop environment.

It combines MKVToolNix, FFmpeg, and TMDB into a single workflow and automatically handles tasks that are normally performed manually:

* 🎬 MKV remuxing and extraction
* 🏷️ Automatic TMDB metadata (`tags.xml`) generation
* 🖼️ Automatic poster, backdrop, and logo downloads
* 🌐 Audio and subtitle language management
* 📖 Automatic chapter generation
* 🎯 Forced and SDH subtitle detection
* 🔊 Audio synchronization between different frame rates (23.976 ↔ 24 ↔ 25 FPS)
* 📦 Consistent MKV structure and output naming

---

## Why G-TMCE?

Creating a properly tagged MKV often requires multiple tools and many manual steps:

1. Search TMDB
2. Download artwork
3. Create `tags.xml`
4. Configure tracks
5. Set default audio/subtitle flags
6. Handle forced or SDH subtitles
7. Create chapters
8. Build the final `mkvmerge` command

G-TMCE automates the entire process and keeps every MKV organized using predictable naming rules and metadata handling.

---

## 📚 Documentation

| 🚀 Setup | 🎬 MKV Tools | 🏷️ Metadata & Rules | ⚙️ Advanced |
|----------|-------------|---------------------|-------------|
| [✨ Features](#features) | [🎞️ Create MKV Workflow](#create-mkv-workflow) | [📂 Track Folder Naming Rules](#track-folder-naming-rules) | [🛠️ Automatic Template Generation](#automatic-template-generation) |
| [📋 Requirements](#requirements) | [📤 Extract MKV Workflow](#extract-mkv-workflow) | [🎭 TMDB Integration](#tmdb-integration) | [📖 Automatic Chapters](#automatic-chapters) |
| [📦 Installation](#installation) | | [🏷️ Output Naming](#output-naming) | [🌐 Language Handling](#language-handling) |
| [⬇️ Releases & Downloads](#releases--downloads) | | [📁 Extraction Naming Rules](#extraction-naming-rules) | [⚙️ Settings](#settings) |
| [▶️ Launch](#launch) | | | [📝 Notes](#notes) |
| [🧰 Third-Party Tool Management](#third-party-tool-management) | | | [📄 License](#license) |

---

## Features

### 🎬 MKV Creation

- Automatic MKVToolNix config generation
- TMDB metadata and artwork integration
- Automatic `tags.xml` generation
- Automatic output naming from TMDB titles
- Season and episode selection in the TMDB search window for single episodes; TV recordings suggest the episode aired that day
- Automatic chapter generation
- Language-aware audio and subtitle ordering
- Default audio/subtitle selection rules
- Forced and SDH subtitle detection
- Audio and video append support
- Automatic FPS detection
- Generated `.generated.mtxcfg` audit file for every mux

### 📤 MKV Extraction

- Video, audio, subtitle, attachment, chapter, and tag extraction
- Automatic track naming
- Forced/SDH subtitle naming
- FPS-aware video extraction
- Extraction output ready for re-muxing
- Real container detection from the file header (a renamed MP4 uses FFmpeg rather than mkvextract)
- TV recordings (`.ts` / `.m2ts`): DVB subtitles as `.mks`, teletext subtitle pages as `.srt`, and original audio/video timing kept for re-muxing
- Separate **Rest off / Gerisi pasif** checkboxes beside audio/subtitle priorities: only the listed languages start selected during extraction; other tracks including `und` remain available for manual selection

### 🔊 Audio Processing

- Delay adjustment
- Audio trimming/cutting
- Codec conversion
- Bitrate and sample-rate conversion
- Channel-layout conversion
- Volume boost

### 🎯 FPS Synchronization

- PAL speedup presets
- NTSC ↔ PAL audio synchronization
- 23.976 ↔ 24 ↔ 25 FPS conversion workflows
- Audio speed correction for remux projects

---

### Interface themes

G-TMCE ships with two application-controlled themes:

- **Dark** — the default modern navy/indigo interface.
- **Light** — the same layout with a bright neutral palette.

Use the sun/moon button beside the interface-language selector to switch themes instantly. The selected theme is persisted in the per-user settings file. Because the styling is implemented with Qt/QSS rather than KDE-specific APIs, the same G-TMCE appearance is used across supported desktop environments.

## Requirements

**Runtime:**
- Linux or Windows
- Python 3.11+
- PySide6 / Qt 6 (`>=6.12.1,<7`)
- Pillow (`>=13.1.0,<14`)
- certifi (`>=2026.11.20,<2027`) for the bundled trusted CA certificate store
- faster-whisper (`>=1.2.1,<2`) for local speech-to-subtitle generation
- CTranslate2 (`>=4.9.5,<5`) for Whisper inference and GPU capability detection

Install the runtime dependencies for a source checkout with:

```bash
python3 -m pip install --upgrade -r requirements.txt
```

G-TMCE no longer uses Tkinter, `tkinterdnd2`, or Tk-specific file-dialog
helpers. File dialogs, drag-and-drop, and theming are supplied by PySide6/Qt 6.

The Qt interface is desktop-environment agnostic: KDE Plasma, GNOME, XFCE, Cinnamon, Wayland, and X11 are supported as long as the normal Qt platform libraries are available.

**Supported Architectures:**

| Component | Supported |
|---|---|
| MKVToolNix AppImage | Linux x86_64 |
| FFmpeg | Linux x86_64, Linux aarch64 |
| Windows EXE | Windows x86_64 |

---

## Installation

### Arch Linux (AUR)

G-TMCE is available on the Arch User Repository as [`g-tmce`](https://aur.archlinux.org/packages/g-tmce).

```bash
# Using yay
yay -S g-tmce

# Using paru
paru -S g-tmce

# Manual
git clone https://aur.archlinux.org/g-tmce.git
cd g-tmce
makepkg -si
```

The AUR package installs the `g-tmce` launcher command, desktop menu entry, application icon, and Dolphin/KDE service menu integration.

File dialogs are provided directly by Qt and do not require KDE-specific helpers.

### Clone Repository

```bash
git clone https://github.com/G-grbz/G-TMCE.git
cd G-TMCE
python3 -m pip install --upgrade -r requirements.txt
```

### Automatic Installation

```bash
chmod +x install.sh && sudo ./install.sh
```

The installer automatically installs required system dependencies, desktop launcher entries, application icons, Dolphin context menu integration, and creates the `g-tmce` launcher command.

Supported distributions: Debian / Ubuntu, Fedora, Arch Linux, openSUSE

---

## Releases & Downloads

Pre-built Windows executables and Linux AppImages are available on the [Releases](../../releases) page.

Version tags (`vX.Y.Z`) are built through the verified release workflow. Release assets include the Windows EXE, Linux AppImage, source archive, CycloneDX SBOM, and `SHA256SUMS`; GitHub artifact attestations are generated before publication.
>
> **VirusTotal Note:** A few antivirus engines may occasionally flag G-TMCE as suspicious. The application uses FFmpeg and MKVToolNix, works directly with media files, and launches external processes as part of its normal operation. Because of this, some machine learning–based antivirus solutions may generate false positives.
>
> At the time of writing, the latest release is detected by 5 out of 71 security vendors on VirusTotal, while major vendors such as BitDefender, Kaspersky, ESET, Malwarebytes, Sophos, and Trend Micro report the file as clean.
>
> [VirusTotal Report](https://www.virustotal.com/gui/file/8093821caf8639574a6be6cfd91bb672d986ae5213c0dbc4f43389bd779b01fd/detection)

### Building from Source

Project files are grouped by purpose: `src/gtmce/` contains the application
modules, `assets/` contains shipped UI/branding images, `scripts/` contains
release helpers, and `tests/` contains regression coverage. The root
`mkv_creator_ui.py` file remains the compatible application entry point.

**Windows EXE:**

```powershell
py -3 -m pip install --upgrade -r requirements-build.txt
py -3 scripts/build_windows_exe.py
```

Output: `dist\G-TMCE.exe`

The right-click integration is opt-in: enable **Extract right-click menu** once from the main interface. On Windows, it registers a per-user Explorer entry for supported media containers named `Open with G-TMCE Extract`; no admin permission is required because it uses `HKEY_CURRENT_USER`.

The Linux/Dolphin Extract action matches video and supported Matroska, Ogg,
ASF and RealMedia container MIME types. It does not register for the generic
`application/octet-stream` parent, which would make it appear for executables,
AppImages, images, documents and archives. New AppImage launches with the option
enabled refresh their menu definition; existing `install.sh` installations need
the updated desktop/service-menu definitions installed.

The EXE is copied to the stable `%LOCALAPPDATA%\G-TMCE\G-TMCE.exe` launcher path; Explorer always uses that path rather than a versioned GitHub download name. Open a newer release once and it atomically updates this stable launcher, so the right-click menu keeps working without unregistering an old version or registering every new one.

On Linux, double-clicking any AppImage version atomically refreshes the stable per-user AppImage and **G-TMCE** application-search entry under `~/.local/share/`. This keeps application search on the newest version without administrator privileges or duplicate entries. The same option additionally enables the user-level KDE/Dolphin service menu; other Linux file managers do not share Dolphin's service-menu API. When the AUR package or `install.sh` installation is launched instead, G-TMCE removes only its own stale per-user AppImage application and service-menu entries so the system `g-tmce` launchers take precedence. `install.sh` also clears the invoking user's stale AppImage application entry during installation. Customized user entries are left untouched. Turning the option off removes only the AppImage context-menu integration.

```powershell
dist\G-TMCE.exe --install-context-menu
dist\G-TMCE.exe --uninstall-context-menu
```

These commands are the manual/recovery equivalent of the checkbox and save the same preference, so an uninstall is not restored at the next launch.

**AppImage:**

```bash
chmod +x build_appimage.sh
./build_appimage.sh
```

Output: `dist/G-TMCE-x86_64.AppImage`

### Running Tests

Install the test environment and run the complete regression suite, including
both pytest functions and unittest-based security tests:

```bash
python -m pip install -r requirements-test.txt
QT_QPA_PLATFORM=offscreen python -m pytest -v tests
```

On Windows, set `QT_QPA_PLATFORM=offscreen` in the environment before running
the same pytest command. CI and release verification use this test environment;
application installation and binary builds do not require pytest.

---

## Launch

```bash
# As a command
g-tmce

# Directly
python3 mkv_creator_ui.py
```

---

## Third-Party Tool Management

G-TMCE does not depend on system-installed MKVToolNix or FFmpeg binaries. On first use, the application automatically creates the `3rdParty/` directory and downloads:

- MKVToolNix AppImage → `mkvmerge`, `mkvextract`
- FFmpeg build → `ffmpeg`, `ffprobe`

**Automatic Updates:** Latest versions are checked once per session. New versions are downloaded before old versions are removed; old versions are cleaned automatically after successful installation.

If there is no internet connection, existing installed tools continue to work. Operations fail only if no previous installation exists.

Persistent files:
```
3rdParty/bin/
3rdParty/installed.json
```

---

## Create MKV Workflow

1. Select the track folder
2. Enter your TMDB API key
3. Select media type (`movie` or `tv`), artwork language, and tag language
4. Press `Find ID`
5. Optionally enter video FPS, default audio languages, and default subtitle languages
6. Press `Download Artwork/Tags`
7. Press `Create MKV`

For a source-folder batch, enable **Add tracks before muxing** and use **Create MKV**
or the batch mux action to open one tab per episode. Add media/metadata files,
set audio/subtitle delays, choose included tracks, and reorder tracks in the
selected tab. Changes belong only to that episode; unedited episodes keep their
own tracks and settings. Switching tabs preserves pending edits, and tabs are
loaded on demand to keep large seasons responsive. Confirming starts the batch
mux with each episode's individual choices.

---

## Extract MKV Workflow

1. Select the source MKV
2. Track scan opens automatically
3. Optionally refresh with `Scan MKV`
4. Toggle off unwanted items
5. Press `Extract Selected`

The extraction folder is automatically set as the current track folder.

Matroska audio and video extraction also saves `*.timestamps.txt` and
`*.gtmce-timing.json`. New organized workspaces keep these technical files under
`.gtmce/`; older flat folders keep them beside each raw track. Keep the complete workspace together:
Create MKV automatically restores source timing, including gaps, variable frame
intervals and audio/video start offsets, without re-encoding. The automatically
detected FPS does not flatten these timestamps. Choosing a different video FPS
explicitly keeps the existing frame-rate override behavior.

Timing is reused only while the extracted file is unchanged and has no appended
parts. Edited/re-encoded tracks use their own timing instead of stale source
timestamps. Previously extracted folders need to be extracted again to obtain
the timing sidecars.

Add Tracks and Audio Adjust display the original first packet timestamp (PTS)
and its difference from the first video track, when saved source timing is
available. Missing or stale timing is shown as a dash, rather than a guessed
zero. Hover for the exact milliseconds and source CodecDelay. A source start
difference is not necessarily a sync error: enter only your extra correction.
For a delay without editing the audio or flattening saved source timestamps,
use Add Tracks → Delay. Audio Adjust shows the retained original's timing as
a reference even after an audio edit.

---

## Track Folder Naming Rules

The selected track folder should contain one media track per file. Files extracted with G-TMCE are already named in the expected format. Select the workspace root.

New extractions keep **video, audio, subtitles, images, `tags.xml` and `chapters.txt` directly at the track folder root** for quick manual editing. Other extracted attachments and technical metadata are stored in `metadata/` (English) or `üstveri/` (Turkish). The default extraction folder suffix is `_tracks` in English and `_parçalar` in Turkish. `.gtmce/layout.json` records the chosen layout, so switching the UI language later does not rename folders or lose tracks.

Completed single-file MKVs stay at the workspace root and are never rediscovered as source tracks. Batch extractions use `episodes` / `bölümler`; each episode workspace has the same flat editing layout, and completed MKVs are collected under `output` / `çıktı`, with existing season grouping retained. Source timing, generated mux configurations, audio-delay records and reversible audio originals live under `.gtmce/` (original audio in `.gtmce/backups/audio/` or `.gtmce/yedekler/ses/`). Even when audio is transcoded to a different format, only the new audio file is placed at the editable root; the original audio backup is kept inside that separate folder and can be restored. Audio append names such as `tur.ac3`, `tur.1.ac3`, and `tur.2.ac3` are unchanged. Downloaded, transcribed and AI-translated subtitles now go to the workspace root.

Existing flat folders **and previous organized workspaces** remain supported without moving or renaming their files. The new flat layout is created automatically for new extractions; no separate organization action is required.

Recommended naming style:

```
<language>[.<flag>...][.<fps>].<extension>
```

Examples:

```
und.23.976.h265
en.eac3
tr.ac3
forced.en.srt
sdh.tr.srt
tr.ass
```

### Supported Track Extensions

| Type | Extensions |
|---|---|
| Video | `.h264` `.h265` `.hevc` `.avc` `.m1v` `.m2v` `.ivf` |
| Audio | `.aac` `.ac3` `.eac3` `.ec3` `.dts` `.dtshd` `.flac` `.m4a` `.mp2` `.mp3` `.ogg` `.opus` `.thd` `.truehd` `.wav` |
| Subtitle | `.srt` `.ass` `.ssa` `.vtt` `.sup` `.sub` `.mks` |

### Language Tokens

G-TMCE reads the language from filename tokens separated by dots, underscores, hyphens, or spaces. Use a clear two-letter language code whenever possible:

```
en.eac3   tr.srt   ja.ass
```

Common aliases are also accepted:

| Alias | Language |
|---|---|
| `eng` | `en` |
| `tur` | `tr` |
| `jpn` | `ja` |
| `deu` / `ger` | `de` |
| `fre` / `fra` | `fr` |
| `spa` | `es` |

If the filename contains `und`, the track is treated as unknown and inherits the selected tag language during muxing.

### Video FPS Tokens

Video FPS can be detected from the video filename when it appears as its own token:

```
und.23.976.h265
und.24.h264
und.24000/1001.h265
```

If the Video FPS field in the UI is filled, that value overrides the filename-detected FPS.

### Forced and SDH Subtitles

**Forced subtitles** are detected from these tokens: `forced`, `force`, `forc`

```
forced.en.srt   en.forced.ass
```

- Track name becomes `Forced`
- Forced display flag is enabled

**SDH / hearing-impaired subtitles** are detected from these tokens: `sdh`, `hi`, `cc`, `hearing`

```
sdh.en.srt   tr.cc.ass
```

- Track name becomes `SDH`
- Hearing-impaired flag is enabled

If both tokens are present, the track name becomes `Forced SDH`.

### Audio Append

Split audio files can be appended automatically. The main file and numbered parts must share the same base name and extension:

```
en.eac3
en.1.eac3
en.2.eac3
```

- `.1` must exist for append detection to start
- `.2`, `.3`, etc. are appended in numeric order
- Append parts are not added as separate tracks
- Audio and video append is supported; subtitle append is not

In the **Add Tracks** window, audio rows have a `+` control to append one or more audio files to the selected track without manually placing numbered files in the folder.

### Attachments, Artwork, and Fonts

The following artwork files are attached automatically when present in the selected track folder:

```
cover.jpg         small_cover.jpg
cover_land.jpg    small_cover_land.jpg
logo.png
```

Cover artwork is normalized to Matroska cover-art sizes:
- `cover.jpg` and `cover_land.jpg`: 600 px on the smallest side
- `small_cover.jpg` and `small_cover_land.jpg`: 120 px on the smallest side

Font files are attached automatically: place them inside `metadata/` or `üstveri/` in new workspaces (or at the root). Previous organized workspaces continue supporting the artwork subfolder. Legacy flat folders also support fonts in subfolders.

Supported font extensions: `.ttf` `.otf` `.ttc` `.otc` `.woff` `.woff2`

Font attachment notes:
- Keep the original font files used by `.ass` / `.ssa` subtitles
- Avoid duplicate font filenames that differ only by letter case
- Attachment names are written using the file name

### Example Folder Structure

```
Movie.Name.2025_tracks/
  Movie.Name.2025.mkv         # completed output
  und.23.976.h265
  en.eac3
  tr.ac3
  forced.en.srt
  tr.ass
  chapters.txt
  tags.xml
  cover.jpg
  small_cover.jpg
  cover_land.jpg
  small_cover_land.jpg
  logo.png
  metadata/
    Arial.ttf
    other-extracted-attachment.txt
  .gtmce/                    # layout, timing, configs and reversible originals
```

Key points:
- Use clear language tokens such as `en`, `tr`, `ja`, or `und`
- Put metadata words like `forced` and `sdh` in separate filename tokens
- Keep media track files at the top level of the track folder
- Keep append parts beside the main file
- Use extracted single-track files for predictable muxing

---

## TMDB Integration

G-TMCE can automatically download:

```
cover.jpg   small_cover.jpg   cover_land.jpg   small_cover_land.jpg   logo.png
```

It can also automatically generate `tags.xml`.

If `tags.xml` already exists it is not overwritten, but missing G-TMCE app tags are added. Existing artwork files are also kept and skipped by the TMDB download step. During muxing, `--global-tags` is automatically applied.

---

## Output Naming

The final MKV filename is generated from the TMDB title using the selected artwork language.

Example:
```
Artwork language: tr
TMDB title:       Interstellar
Output:           Yıldızlararası.mkv
```

`Find ID` also attempts to detect title and year from folder names:

```
Project.Hail.Mary.2026.1080p...  →  Project Hail Mary (2026)
```

---

## Language Handling

Tracks without a detectable language (`und.*`) automatically inherit the selected tag language during muxing.

### Default Audio Selection

Language priority can be entered as:

```
en,tr,jp
```

- The first matching language becomes default
- Video tracks stay first
- Audio tracks are grouped together after video tracks
- Matching audio languages are moved to the top of the audio group

### Default Subtitle Selection

If subtitle priority is empty, no subtitle track becomes default.

Subtitle tracks are grouped after audio tracks. When subtitle priority is set, matching languages are moved to the top of the subtitle group. Forced subtitles only become default if explicitly selected by language priority.

---

## Automatic Template Generation

Template config is optional. If no config is provided, G-TMCE automatically generates a mux template using known track extensions such as:

```
*.h264   *.h265   *.ac3   *.eac3   *.srt
```

---

## Automatic Chapters

If `chapters.txt` does not exist and automatic chapters are enabled, G-TMCE generates chapters using: chapter name, interval, start number, and end minute.

Example output:

```
CHAPTER03=00:30:00.000
CHAPTER03NAME=ggrbz 3
```

Durations over 60 minutes are automatically written as:

```
01:00:00.000
```

---

## Extraction Naming Rules

Second extracted tracks with the same language are numbered with parentheses so they stay separate from append parts:

```
eng.(2).srt
tur.(2).srt
```

Append parts still use plain numeric suffixes, such as `eng.1.eac3` and `eng.2.eac3`, and are appended to `eng.eac3`.

Extracted video tracks include the detected FPS:

```
und.23.976.h264
```

If `mkvmerge` exits with code `1`, the operation is still considered successful because MKVToolNix uses exit code `1` for warnings.

---

## Settings

The following settings are saved automatically:

- TMDB API key
- Media type
- Artwork language
- Tag language
- Video FPS
- Chapter settings

Location: `~/.config/g-tmce/settings.json`

---

## Security

G-TMCE validates trusted HTTPS origins and redirects for metadata, subtitle, application-update, and third-party tool downloads; constrains archive extraction; avoids shell-based media tool execution; and removes API credentials and dangerous loader variables from third-party subprocess environments. Sensitive per-user settings are written atomically with private file permissions where supported.

The repository uses CI, CodeQL `security-extended`, Dependabot, and dependency auditing. Please report vulnerabilities privately as described in [`SECURITY.md`](SECURITY.md).

---

## Notes

- Missing optional tracks are skipped automatically
- Missing TMDB artwork does not stop muxing
- Existing artwork files are reused if already present
- Every mux operation writes a `*.generated.mtxcfg` file beside the output MKV for auditing and debugging

---

## License

[LICENSE](LICENSE)

### Local audio-to-subtitle engine

The **Adjust Audio / Ses Ayarla** window can create subtitles directly from each audio track.
G-TMCE uses a local `faster-whisper`/CTranslate2 engine; audio is not uploaded to a transcription service.
The track language is passed to the model explicitly (`tr` → Turkish, `en` → English, `de` → German, `fr` → French, etc.) and output is written next to the track as `*.generated.srt`.

Clicking **Create Subtitle / Altyazı Oluştur** now opens a per-job speed picker instead of storing one global quality choice. The UI presents the actual model names: **`turbo` / `medium` / `large-v3` / `large-v3+`**. `large-v3+` uses the same `large-v3` checkpoint with a moderately wider, more patient beam search rather than implying a separate Whisper model; its search width is intentionally bounded to reduce the risk of extreme RAM/VRAM pressure. The picker visibly warns that `large-v3` and especially `large-v3+` can consume substantial CPU/RAM, and that low-memory Linux systems may terminate an ASR process via the OOM killer. No built-in Turkish hotword bias is applied; custom hints can be supplied explicitly through `GTMCE_ASR_HOTWORDS`. Models are downloaded on first use and cached outside the application bundle. Non-profile callers default to `large-v3`; advanced overrides remain available through `GTMCE_ASR_MODEL`, `GTMCE_ASR_MODEL_DIR`, and `GTMCE_ASR_DEVICE=auto|cpu|cuda`.

For supported surround layouts, transcription uses a temporary dialogue-focused mono mix that emphasizes the center channel without modifying the source audio. Primary transcription runs in roughly two-minute blocks, aligns boundaries to detected silence when possible, and removes duplicate cues at overlapping boundaries. Repetition-loop filtering reduces runaway repeated text while preserving short, genuine repetitions. ASR logs also report host memory and, when available, NVIDIA GPU memory usage to help diagnose resource pressure.

The same window also exposes **AI Translate / AI Çeviri** for every audio track with a known language. Clicking it opens a target-language picker. G-TMCE reuses an existing `*.generated.srt` source subtitle when available; otherwise it runs Whisper once and then translates the generated text. Translated files remain separate by target language (for example `eng.generated.srt` → `eng.tr.generated.srt`, `eng.de.generated.srt`, etc.). **This local AI translation feature is currently beta:** review translated subtitles before publishing or muxing final media.

AI translation is local and uses a CTranslate2 INT8 build of `MADLAD-400-3B-MT`, a multilingual translation model covering hundreds of languages. The ~2.98 GB INT8 model is downloaded on first use and cached under the G-TMCE model cache; no API key, account, cloud inference, or subscription is required. Adjacent Whisper cues that appear to be fragments of the same sentence are conservatively joined only as translation context to reduce context-free errors such as split idioms. After translation, the result is redistributed onto the original cue timing windows so long sentences do not collapse into oversized subtitle paragraphs. Any translated piece that still exceeds roughly two 42-character lines is split again inside that timing window for readability. Decoder loops and source-language echoes are retried with conservative decoding; stubborn echoes are additionally retried with sentence reshaping and, as a final local rescue, one neighbouring cue as translation-only context while preserving proper names. `GTMCE_TRANSLATION_MODEL` can point to another compatible MADLAD CTranslate2 model/repository and `GTMCE_TRANSLATION_MODEL_DIR` can override its cache directory. The default MADLAD-400 model is Apache-2.0.

Generated subtitles pass through a conservative hallucination-cleanup stage before long-gap recovery and again before the SRT is written. It removes subtitle-credit boilerplate (for example split `Altyazı M.K.`-style artifacts), detached punctuation/initial fragments, impossible multi-word micro-cues, and implausibly short creator/outro boilerplate while preserving ordinary dialogue. Cleanup counts and reasons are written to the ASR log.

### ASR GPU runtime on Linux

When the source installer detects an NVIDIA GPU on Linux x86-64, it installs
`nvidia-cublas-cu12` and `nvidia-cudnn-cu12` into G-TMCE's private `vendor`
directory and exposes those libraries only to the G-TMCE launcher. This keeps
the host Python environment untouched while satisfying current faster-whisper /
CTranslate2 CUDA runtime requirements. The first ASR model download is cached
under `~/.cache/G-TMCE/models` and its progress is reported in the G-TMCE log.

### Audio subtitle creation

Clicking **Create Subtitle / Altyazı Oluştur** first asks for **`turbo` / `medium` / `large-v3` / `large-v3+`** and then starts the local faster-whisper transcription with that one-time profile. The choice is intentionally asked again for every subtitle job. **AI Translate / AI Çeviri** asks for a target language and translates the generated subtitle text locally. If the source `*.generated.srt` already exists, Whisper is not run again. The original and translated outputs remain separate `*.generated.srt` files.

Normal dialogue transcription runs sensitive VAD rescue on subtitle gaps of 8 seconds or longer. The rescue pass still requires speech-like audio before invoking Whisper, so shorter genuine dialogue omissions can be recovered without blindly transcribing quiet film passages.

### AI Translation + Whisper profile handoff
When **AI Translation / AI Çeviri** needs to create the source-language SRT first, G-TMCE now opens the same per-job Whisper profile picker (`turbo`, `medium`, `large-v3`, `large-v3+`) before starting ASR. If the generated source SRT already exists, translation begins directly without asking for an irrelevant Whisper choice. The target-language picker shows every supported language, including Turkish; the current source language stays visible but disabled to prevent same-language translation and output-path collisions.

### AI subtitle translation quality profiles

Both **Create Subtitle** and **Audio Adjust → AI Translation** use the same local MADLAD translation engine and the same three quality profiles:

- **Fast** — larger batches, a small beam, minimal retry.
- **Balanced** — batch-first translation with QA/retry; default.
- **Maximum quality** — wider beam, more retries, and neighbour-context candidates for short dialogue; slower.

The translation engine preserves authored cue windows and presentation markup in every profile. Display line breaks are joined before translation; explicit speaker boundaries remain separate. Nearby unfinished sentences with matching styling share translation context, then their text is distributed back into the original cue windows. This policy is shared by all supported language pairs and does not use movie-specific corrections.

Translation and quality checks run incrementally in small chronological windows, starting with a smaller warm-up window. Completed-cue progress is reported before the next window is translated, rather than waiting for a first pass over the entire file. Sentence groups remain intact across window boundaries. The standalone UI also shows the completed/total cue count, so early progress is visible even below 1%. Model loading and an individual model call can still take time; these changes improve progress visibility without skipping quality checks or guaranteeing faster overall translation.

Every MADLAD input includes its required source end-of-sequence token, preventing the model from treating a complete subtitle as an unfinished text prefix. Completed sentences and exact comma-separated repeated utterances inside a cue are translated separately so short commands and intentional repetitions are not silently omitted. Adjacent identical utterances from the same speaker reuse their translated words, keeping the authored repetition count and punctuation instead of producing different synonyms for each occurrence. Related sentences from the same speaker can supply local translation context without mixing speakers. With the standard CTranslate2 runtime, a bounded set of alternatives is ranked using both translation likelihood and reconstruction of the original source with the same loaded model; contextual retries also consider target-language fluency. Very similar endings or low-confidence short spans may trigger a wider search for that item only. Low reconstruction confidence can trigger a punctuation-only retry of an unfinished span and an explicit review warning. These shared checks add processing work in every profile but require no additional model or language-specific replacement dictionary; Fast uses the smallest search and Maximum uses more retries/context.

After translation and source-structure validation, long output is reflowed into at most two 42-column lines and, when needed, split into consecutive subtitle blocks **inside the original cue's time interval**. Blocks are balanced before time is allocated to avoid a long first screen followed by a fleeting one-word tail. Wrapping prefers complete words and keeps punctuation runs together; explicit speaker breaks survive inline styling. Inline/nested styles, SDH brackets and positioning are retained on each piece. Wide CJK characters count as two display columns. Source files are never rewritten. If the authored interval is too short for comfortable reading, the QA log reports the remaining timing issue rather than extending into another subtitle or discarding dialogue.

Structural QA detects omitted text, added clauses and duplicate alternatives, retries suspicious spans, and conservatively repairs demonstrable doubled clauses or sentences when decoding cannot resolve them, including alternatives joined without a space after punctuation. Length-limited decodes that have not reached the model's end-of-sentence token are rejected rather than exported as partial words. Word counts are not treated as sufficient evidence of omissions in morphologically compact or unspaced languages. These checks cannot guarantee semantic accuracy: **AI translation remains beta and should be reviewed before final use.**
