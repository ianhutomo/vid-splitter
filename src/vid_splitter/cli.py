from __future__ import annotations

import argparse
import shlex
from pathlib import Path
from typing import Sequence

from .core import (
    detect_black_frames,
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
    parser.add_argument("input", type=Path, help="Input video path")
    parser.add_argument("--output-dir", type=Path, default=None, help="Directory for split clips; default: <input>_clips")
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
    parser.add_argument("--ffmpeg", default="ffmpeg", help="ffmpeg executable path/name")
    parser.add_argument("--ffprobe", default="ffprobe", help="ffprobe executable path/name")
    return parser


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    return build_parser().parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    input_path = args.input
    if not input_path.exists():
        raise SystemExit(f"Input file does not exist: {input_path}")

    total_duration = args.duration if args.duration is not None else probe_duration(input_path, args.ffprobe)
    if args.parts:
        plan = plan_equal_segments(total_duration=total_duration, parts=args.parts)
    elif args.segment_duration:
        plan = plan_fixed_duration_segments(total_duration=total_duration, segment_duration=args.segment_duration)
    else:
        detections = detect_black_frames(
            input_path,
            ffmpeg=args.ffmpeg,
            min_black_duration=args.black_min_duration,
            picture_black_ratio=args.black_pic_threshold,
            pixel_black_threshold=args.black_pixel_threshold,
        )
        plan = plan_black_frame_segments(
            total_duration=total_duration,
            detections=detections,
            min_content_duration=args.min_content_duration,
        )

    output_dir = args.output_dir or input_path.with_name(f"{input_path.stem}_clips")
    black_mode = bool(args.black_frames)
    commands = run_split(
        input_path=input_path,
        output_dir=output_dir,
        plan=plan,
        ffmpeg=args.ffmpeg,
        reencode=args.reencode or black_mode,
        dry_run=args.dry_run,
    )

    for command in commands:
        print(" ".join(shlex.quote(part) for part in command))
    if not args.dry_run:
        print(f"Wrote {len(commands)} clip(s) to {output_dir}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
