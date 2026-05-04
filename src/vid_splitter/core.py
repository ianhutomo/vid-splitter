from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import math
import re
import subprocess
from typing import Iterable, Sequence


@dataclass(frozen=True)
class SplitPlan:
    index: int
    start: float
    duration: float


_TIMESTAMP_RE = re.compile(r"^\d+(?:\.\d+)?(?::\d+(?:\.\d+)?){0,2}$")


def parse_timestamp(value: str | int | float) -> float:
    """Parse seconds, MM:SS, or HH:MM:SS into seconds."""
    if isinstance(value, (int, float)):
        seconds = float(value)
    else:
        text = value.strip()
        if not text or not _TIMESTAMP_RE.match(text):
            raise ValueError(f"Invalid timestamp: {value!r}")
        parts = [float(part) for part in text.split(":")]
        if len(parts) == 1:
            seconds = parts[0]
        elif len(parts) == 2:
            minutes, secs = parts
            seconds = minutes * 60 + secs
        elif len(parts) == 3:
            hours, minutes, secs = parts
            seconds = hours * 3600 + minutes * 60 + secs
        else:  # pragma: no cover - regex prevents this
            raise ValueError(f"Invalid timestamp: {value!r}")
    if seconds < 0:
        raise ValueError("Timestamp must be non-negative")
    return seconds


def format_timestamp(seconds: float) -> str:
    """Format seconds as HH:MM:SS.mmm for ffmpeg."""
    if seconds < 0:
        raise ValueError("Timestamp must be non-negative")
    millis_total = int(round(seconds * 1000))
    hours, remainder = divmod(millis_total, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def plan_equal_segments(total_duration: float, parts: int) -> list[SplitPlan]:
    if total_duration <= 0:
        raise ValueError("Total duration must be positive")
    if parts <= 0:
        raise ValueError("Parts must be positive")
    segment = total_duration / parts
    return [SplitPlan(index=i + 1, start=i * segment, duration=segment) for i in range(parts)]


def plan_fixed_duration_segments(total_duration: float, segment_duration: float) -> list[SplitPlan]:
    if total_duration <= 0:
        raise ValueError("Total duration must be positive")
    if segment_duration <= 0:
        raise ValueError("Segment duration must be positive")
    plans: list[SplitPlan] = []
    start = 0.0
    index = 1
    while start < total_duration:
        duration = min(segment_duration, total_duration - start)
        plans.append(SplitPlan(index=index, start=start, duration=duration))
        start += segment_duration
        index += 1
    return plans


def build_ffmpeg_command(
    *,
    ffmpeg: str,
    input_path: Path,
    output_path: Path,
    start: float,
    duration: float,
    reencode: bool,
) -> list[str]:
    command = [
        ffmpeg,
        "-hide_banner",
        "-y",
        "-ss",
        format_timestamp(start),
        "-i",
        str(input_path),
        "-t",
        format_timestamp(duration),
        "-map",
        "0",
    ]
    if reencode:
        command.extend([
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
        ])
    else:
        command.extend(["-c", "copy", "-avoid_negative_ts", "make_zero"])
    command.append(str(output_path))
    return command


def probe_duration(input_path: Path, ffprobe: str = "ffprobe") -> float:
    command = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(input_path),
    ]
    result = subprocess.run(command, text=True, capture_output=True, check=True)
    try:
        duration = float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"Could not parse ffprobe duration: {result.stdout!r}") from exc
    if not math.isfinite(duration) or duration <= 0:
        raise RuntimeError(f"Invalid media duration: {duration!r}")
    return duration


def output_path_for(input_path: Path, output_dir: Path, index: int) -> Path:
    return output_dir / f"{input_path.stem}_part_{index:03d}{input_path.suffix}"


def run_split(
    *,
    input_path: Path,
    output_dir: Path,
    plan: Sequence[SplitPlan],
    ffmpeg: str = "ffmpeg",
    reencode: bool = False,
    dry_run: bool = False,
) -> list[list[str]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    commands: list[list[str]] = []
    for item in plan:
        command = build_ffmpeg_command(
            ffmpeg=ffmpeg,
            input_path=input_path,
            output_path=output_path_for(input_path, output_dir, item.index),
            start=item.start,
            duration=item.duration,
            reencode=reencode,
        )
        commands.append(command)
        if not dry_run:
            subprocess.run(command, check=True)
    return commands
