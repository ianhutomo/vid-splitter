# Vid Splitter

Local video splitter powered by `ffmpeg`.

## Features

- Split by equal number of parts or fixed segment duration.
- Fast stream-copy mode by default: no quality loss, very quick.
- Optional re-encode mode for more frame-accurate cuts.
- CLI plus a small Tkinter desktop GUI.

## Setup

```bash
cd /mnt/d/Projects/vid-splitter
python3 -m venv .venv
. .venv/bin/activate
pip install -e .[test]
```

Install ffmpeg if missing:

```bash
sudo apt-get update && sudo apt-get install -y ffmpeg
```

## CLI examples

Split into 4 equal parts:

```bash
vid-splitter input.mp4 --parts 4 --output-dir clips
```

Split into 60-second chunks:

```bash
vid-splitter input.mp4 --segment-duration 60 --output-dir clips
```

Frame-accurate re-encode mode:

```bash
vid-splitter input.mp4 --parts 4 --reencode
```

Dry run without writing files:

```bash
vid-splitter input.mp4 --parts 4 --dry-run
```

## GUI

```bash
vid-splitter-gui
```

Windows note: if launching from Windows, use WSL paths or install Python/ffmpeg on Windows and run the package there.
