# Vid Splitter

Local video splitter powered by FFmpeg. Use it from the command line or a small Tkinter GUI to cut one video, batch-process a folder, split on black-frame scene breaks, or export clips with a different container extension.

## Features

- Split a video into an equal number of parts.
- Split a video into fixed-duration chunks.
- Split around detected black frames using FFmpeg `blackdetect`, removing black sections.
- Process a single video file or every supported video in a folder.
- Optional recursive folder scan for batch jobs.
- Keep the source container or choose an output extension such as `mp4`, `mkv`, `mov`, or `wmv`.
- Fast stream-copy mode by default: quick and no re-encoding quality loss.
- Optional re-encode mode for more frame-accurate cuts and safer format changes.
- CLI plus a Tkinter desktop GUI with progress and command logging.

Supported input extensions include: `.mp4`, `.wmv`, `.mov`, `.mkv`, `.avi`, `.webm`, `.m4v`, `.flv`, `.mpeg`, `.mpg`, `.ts`, `.3gp`, and `.3g2`.

## Requirements

- Python 3.10+
- FFmpeg and FFprobe available on `PATH`
- Tkinter for the GUI, usually included with desktop Python installs

Install FFmpeg:

```bash
# Debian/Ubuntu/WSL
sudo apt-get update && sudo apt-get install -y ffmpeg

# macOS with Homebrew
brew install ffmpeg

# Windows with winget
winget install Gyan.FFmpeg
```

## Setup

```bash
git clone https://github.com/ianhutomo/vid-splitter.git
cd vid-splitter
python3 -m venv .venv
. .venv/bin/activate
pip install -e .[test]
```

Verify the install:

```bash
vid-splitter --help
vid-splitter-gui
```

If you do not install the package, the helper scripts can run it from the source checkout:

```bash
./vid-splitter.sh --help
./run_gui.sh
```

On Windows, use `run_gui.bat` or install the package in a Windows Python environment.

## CLI usage

The CLI requires an input path and one split mode:

```bash
vid-splitter INPUT (--parts N | --segment-duration DURATION | --black-frames) [options]
```

Useful options:

```text
--output-dir DIR              Directory for split clips; default: <input>_clips
--recursive                   Include videos in subfolders when INPUT is a folder
--duration DURATION           Override probed input duration, e.g. 90, 01:30, 00:01:30
--reencode                    Re-encode for more accurate cuts; slower
--dry-run                     Print FFmpeg commands without executing them
--output-format FORMAT        source, mp4, mkv, mov, wmv, etc.; default: source
--ffmpeg PATH                 FFmpeg executable path/name; default: ffmpeg
--ffprobe PATH                FFprobe executable path/name; default: ffprobe
```

Black-frame tuning options:

```text
--black-min-duration SECONDS      Minimum black-frame duration to detect; default: 0.5
--black-pic-threshold RATIO       FFmpeg blackdetect pic_th threshold; default: 0.98
--black-pixel-threshold RATIO     FFmpeg blackdetect pix_th threshold; default: 0.1
--min-content-duration SECONDS    Skip clips shorter than this; default: 0.25
```

## Examples

Split into 4 equal parts:

```bash
vid-splitter input.mp4 --parts 4 --output-dir clips
```

Split into 60-second chunks:

```bash
vid-splitter input.mp4 --segment-duration 60 --output-dir clips
```

Split at black frames and remove the black sections. This mode automatically re-encodes clips so cuts land accurately instead of only on nearby keyframes:

```bash
vid-splitter input.mp4 --black-frames --output-dir clips
```

Tune black-frame detection:

```bash
vid-splitter input.mp4 --black-frames \
  --black-min-duration 0.4 \
  --black-pic-threshold 0.98 \
  --black-pixel-threshold 0.1 \
  --min-content-duration 1
```

Frame-accurate re-encode mode:

```bash
vid-splitter input.mp4 --parts 4 --reencode
```

Batch process every supported video in a folder:

```bash
vid-splitter ./videos --parts 2 --output-dir batch_clips
```

Each input video gets its own subfolder, for example `batch_clips/movie_a_clips/` and `batch_clips/movie_b_clips/`. Add `--recursive` to include subfolders:

```bash
vid-splitter ./videos --parts 2 --recursive --output-dir batch_clips
```

Choose an output container/extension while splitting:

```bash
vid-splitter input.wmv --parts 2 --output-format mp4 --reencode
```

Use `source` to keep the input extension. If you change containers without `--reencode`, FFmpeg stream-copies the original codecs and may fail when the target container does not support them. Multimedia formats: still chaos, but at least documented chaos.

Dry run without writing files:

```bash
vid-splitter input.mp4 --parts 4 --dry-run
```

## GUI

Launch the desktop GUI:

```bash
vid-splitter-gui
```

The GUI includes:

- Input file and folder pickers
- Batch folder processing with optional recursive scan
- Equal-parts, fixed-duration, and black-frame split modes
- Black-frame threshold controls
- Output-format selection
- Dry-run and re-encode toggles
- Progress bar and command log

## Output naming

Clips are written as:

```text
<input_stem>_part_001.<extension>
<input_stem>_part_002.<extension>
<input_stem>_part_003.<extension>
```

For a single input file, the default output directory is beside the input as `<input_stem>_clips`.

For a folder input, the default output directory is beside the input folder as `<folder_name>_clips`, with one subfolder per source video.

## Development

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .[test]
pytest
```

Package metadata lives in `pyproject.toml`; source code is under `src/vid_splitter`; tests are under `tests`.

## Privacy notes

This repository should contain only source code, tests, package metadata, and generic documentation. Do not commit local videos, generated clips, virtual environments, caches, private plans, credentials, or machine-specific paths.
