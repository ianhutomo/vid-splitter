from __future__ import annotations

import argparse
import shlex
from pathlib import Path
from typing import Sequence

from .core import (
    detect_black_frames,
    discover_video_inputs,
    parse_timestamp,
    plan_black_frame_segments,
    plan_equal_segments,
    plan_fixed_duration_segments,
    probe_duration,
    run_split,
)


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return parsed


def _positive_timestamp(value: str) -> float:
    try:
        parsed = parse_timestamp(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return parsed


def _ratio(value: str) -> float:
    parsed = float(value)
    if not 0 <= parsed <= 1:
        raise argparse.ArgumentTypeError("must be between 0 and 1")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Split videos into equal parts, fixed-duration chunks, or around black frames using ffmpeg.")
    parser.add_argument("input", type=Path, help="Input video file or folder of videos")
    parser.add_argument("--output-dir", type=Path, default=None, help="Directory for split clips; default: <input>_clips")
    parser.add_argument("--recursive", action="store_true", help="When input is a folder, include videos in subfolders")
    parser.add_argument("--duration", type=_positive_timestamp, default=None, help="Input duration override, e.g. 90, 01:30, 00:01:30")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--parts", type=_positive_int, help="Split into N equal parts")
    mode.add_argument("--segment-duration", type=_positive_timestamp, help="Split into chunks of this duration")
    mode.add_argument("--black-frames", action="store_true", help="Detect black frames and split content around them, removing black sections")
    parser.add_argument("--black-min-duration", type=_positive_timestamp, default=0.5, help="Minimum black-frame duration to detect; default: 0.5")
    parser.add_argument("--black-pic-threshold", type=_ratio, default=0.98, help="blackdetect pic_th threshold; default: 0.98")
    parser.add_argument("--black-pixel-threshold", type=_ratio, default=0.1, help="blackdetect pix_th threshold; default: 0.1")
    parser.add_argument("--min-content-duration", type=_positive_timestamp, default=0.25, help="Skip clips shorter than this; default: 0.25")
    parser.add_argument("--reencode", action="store_true", help="Re-encode for more accurate cuts; slower but safer around keyframes")
    parser.add_argument("--dry-run", action="store_true", help="Print ffmpeg commands without executing them")
    parser.add_argument("--output-format", default="source", help="Output container/extension: source, mp4, mkv, mov, wmv, etc.; default: source")
    parser.add_argument("--ffmpeg", default="ffmpeg", help="ffmpeg executable path/name")
    parser.add_argument("--ffprobe", default="ffprobe", help="ffprobe executable path/name")
    return parser


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    return build_parser().parse_args(argv)


def _plan_for_input(input_path: Path, args: argparse.Namespace):
    total_duration = args.duration if args.duration is not None else probe_duration(input_path, args.ffprobe)
    if args.parts:
        return plan_equal_segments(total_duration=total_duration, parts=args.parts)
    if args.segment_duration:
        return plan_fixed_duration_segments(total_duration=total_duration, segment_duration=args.segment_duration)
    detections = detect_black_frames(
        input_path,
        ffmpeg=args.ffmpeg,
        min_black_duration=args.black_min_duration,
        picture_black_ratio=args.black_pic_threshold,
        pixel_black_threshold=args.black_pixel_threshold,
    )
    return plan_black_frame_segments(
        total_duration=total_duration,
        detections=detections,
        min_content_duration=args.min_content_duration,
    )


def _output_dir_for(input_path: Path, root_input: Path, output_dir: Path | None, batch: bool) -> Path:
    if batch:
        base = output_dir or root_input.with_name(f"{root_input.name}_clips")
        return base / f"{input_path.stem}_clips"
    return output_dir or input_path.with_name(f"{input_path.stem}_clips")


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    root_input = args.input
    if not root_input.exists():
        raise SystemExit(f"Input file or folder does not exist: {root_input}")

    input_paths = discover_video_inputs(root_input, recursive=args.recursive)
    if not input_paths:
        raise SystemExit(f"No supported video files found in: {root_input}")

    black_mode = bool(args.black_frames)
    all_commands: list[list[str]] = []
    batch = root_input.is_dir()
    for input_path in input_paths:
        plan = _plan_for_input(input_path, args)
        output_dir = _output_dir_for(input_path, root_input, args.output_dir, batch=batch)
        commands = run_split(
            input_path=input_path,
            output_dir=output_dir,
            plan=plan,
            ffmpeg=args.ffmpeg,
            reencode=args.reencode or black_mode,
            dry_run=args.dry_run,
            output_format=args.output_format,
        )
        all_commands.extend(commands)
        for command in commands:
            print(" ".join(shlex.quote(part) for part in command))
        if not args.dry_run:
            print(f"Wrote {len(commands)} clip(s) to {output_dir}")

    if batch:
        action = "planned" if args.dry_run else "wrote"
        print(f"Batch {action} {len(all_commands)} clip(s) from {len(input_paths)} video(s)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
