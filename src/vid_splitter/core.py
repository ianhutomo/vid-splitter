from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import math
import re
import subprocess
from typing import Callable, Sequence


@dataclass(frozen=True)
class SplitPlan:
    index: int
    start: float
    duration: float


@dataclass(frozen=True)
class BlackFrameDetection:
    start: float
    end: float
    duration: float


_TIMESTAMP_RE = re.compile(r"^\d+(?:\.\d+)?(?::\d+(?:\.\d+)?){0,2}$")
_BLACKDETECT_RE = re.compile(
    r"black_start:(?P<start>\d+(?:\.\d+)?)\s+"
    r"black_end:(?P<end>\d+(?:\.\d+)?)\s+"
    r"black_duration:(?P<duration>\d+(?:\.\d+)?)"
)
_VIDEO_EXTENSIONS = {
    ".3g2",
    ".3gp",
    ".avi",
    ".flv",
    ".m4v",
    ".mkv",
    ".mov",
    ".mp4",
    ".mpeg",
    ".mpg",
    ".ts",
    ".webm",
    ".wmv",
}


def discover_video_inputs(input_path: Path, *, recursive: bool = False) -> list[Path]:
    """Return a sorted list of video files from a file or directory input."""
    if input_path.is_file():
        return [input_path]
    if not input_path.is_dir():
        raise ValueError(f"Input path is neither a file nor a directory: {input_path}")
    paths = input_path.rglob("*") if recursive else input_path.iterdir()
    return sorted(
        (path for path in paths if path.is_file() and path.suffix.lower() in _VIDEO_EXTENSIONS),
        key=lambda path: path.name.lower(),
    )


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


def parse_blackdetect_output(output: str) -> list[BlackFrameDetection]:
    detections: list[BlackFrameDetection] = []
    for match in _BLACKDETECT_RE.finditer(output):
        detections.append(
            BlackFrameDetection(
                start=float(match.group("start")),
                end=float(match.group("end")),
                duration=float(match.group("duration")),
            )
        )
    return detections


def plan_black_frame_segments(
    total_duration: float,
    detections: Sequence[BlackFrameDetection],
    min_content_duration: float = 0.25,
) -> list[SplitPlan]:
    if total_duration <= 0:
        raise ValueError("Total duration must be positive")
    if min_content_duration < 0:
        raise ValueError("Minimum content duration must be non-negative")

    sorted_detections = sorted(detections, key=lambda detection: detection.start)
    plans: list[SplitPlan] = []
    content_start = 0.0
    for detection in sorted_detections:
        if not math.isfinite(detection.start) or not math.isfinite(detection.end):
            raise ValueError("Black-frame detection timestamps must be finite")
        if detection.end < detection.start:
            raise ValueError("Black-frame detection end must be greater than or equal to start")
        black_start = max(0.0, min(detection.start, total_duration))
        black_end = max(0.0, min(detection.end, total_duration))
        if black_end < content_start:
            continue
        content_duration = black_start - content_start
        if content_duration >= min_content_duration:
            plans.append(SplitPlan(index=len(plans) + 1, start=content_start, duration=content_duration))
        content_start = max(content_start, black_end)

    final_duration = total_duration - content_start
    if final_duration >= min_content_duration:
        plans.append(SplitPlan(index=len(plans) + 1, start=content_start, duration=final_duration))
    return plans


def build_blackdetect_command(
    *,
    ffmpeg: str,
    input_path: Path,
    min_black_duration: float = 0.5,
    picture_black_ratio: float = 0.98,
    pixel_black_threshold: float = 0.1,
) -> list[str]:
    if min_black_duration <= 0:
        raise ValueError("Minimum black duration must be positive")
    if not 0 <= picture_black_ratio <= 1:
        raise ValueError("Picture black ratio must be between 0 and 1")
    if not 0 <= pixel_black_threshold <= 1:
        raise ValueError("Pixel black threshold must be between 0 and 1")
    return [
        ffmpeg,
        "-hide_banner",
        "-i",
        str(input_path),
        "-vf",
        f"blackdetect=d={min_black_duration}:pic_th={picture_black_ratio}:pix_th={pixel_black_threshold}",
        "-an",
        "-f",
        "null",
        "-",
    ]


def detect_black_frames(
    input_path: Path,
    *,
    ffmpeg: str = "ffmpeg",
    min_black_duration: float = 0.5,
    picture_black_ratio: float = 0.98,
    pixel_black_threshold: float = 0.1,
) -> list[BlackFrameDetection]:
    command = build_blackdetect_command(
        ffmpeg=ffmpeg,
        input_path=input_path,
        min_black_duration=min_black_duration,
        picture_black_ratio=picture_black_ratio,
        pixel_black_threshold=pixel_black_threshold,
    )
    result = subprocess.run(command, text=True, capture_output=True, check=True)
    return parse_blackdetect_output(result.stderr)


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


def normalized_output_format(output_format: str | None) -> str | None:
    if output_format is None:
        return None
    normalized = output_format.strip().lower().lstrip(".")
    if normalized in {"", "source", "original", "same"}:
        return None
    if not re.fullmatch(r"[a-z0-9]+", normalized):
        raise ValueError("Output format must be an extension like mp4, mkv, or wmv")
    return normalized


def output_path_for(input_path: Path, output_dir: Path, index: int, output_format: str | None = None) -> Path:
    normalized = normalized_output_format(output_format)
    suffix = f".{normalized}" if normalized else input_path.suffix
    return output_dir / f"{input_path.stem}_part_{index:03d}{suffix}"


def run_split(
    *,
    input_path: Path,
    output_dir: Path,
    plan: Sequence[SplitPlan],
    ffmpeg: str = "ffmpeg",
    reencode: bool = False,
    dry_run: bool = False,
    output_format: str | None = None,
    progress_callback: Callable[[int, int, Path], None] | None = None,
) -> list[list[str]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    commands: list[list[str]] = []
    total = len(plan)
    for current, item in enumerate(plan, start=1):
        output_path = output_path_for(input_path, output_dir, item.index, output_format=output_format)
        command = build_ffmpeg_command(
            ffmpeg=ffmpeg,
            input_path=input_path,
            output_path=output_path,
            start=item.start,
            duration=item.duration,
            reencode=reencode,
        )
        commands.append(command)
        if not dry_run:
            subprocess.run(command, check=True)
        if progress_callback is not None:
            progress_callback(current, total, output_path)
    return commands
