from pathlib import Path

import pytest

from vid_splitter.core import (
    SplitPlan,
    build_ffmpeg_command,
    format_timestamp,
    parse_timestamp,
    plan_equal_segments,
    plan_fixed_duration_segments,
)


def test_parse_timestamp_accepts_seconds_mmss_and_hhmmss():
    assert parse_timestamp("90") == pytest.approx(90.0)
    assert parse_timestamp("01:30") == pytest.approx(90.0)
    assert parse_timestamp("01:02:03.5") == pytest.approx(3723.5)


def test_parse_timestamp_rejects_invalid_values():
    with pytest.raises(ValueError):
        parse_timestamp("1:2:3:4")
    with pytest.raises(ValueError):
        parse_timestamp("nope")
    with pytest.raises(ValueError):
        parse_timestamp("-1")


def test_format_timestamp_uses_ffmpeg_friendly_hhmmss_millis():
    assert format_timestamp(0) == "00:00:00.000"
    assert format_timestamp(65.25) == "00:01:05.250"
    assert format_timestamp(3661.9996) == "01:01:02.000"


def test_plan_equal_segments_covers_full_duration_without_gaps():
    plan = plan_equal_segments(total_duration=100, parts=3)

    assert plan == [
        SplitPlan(index=1, start=0.0, duration=pytest.approx(33.3333333333)),
        SplitPlan(index=2, start=pytest.approx(33.3333333333), duration=pytest.approx(33.3333333333)),
        SplitPlan(index=3, start=pytest.approx(66.6666666667), duration=pytest.approx(33.3333333333)),
    ]
    assert plan[-1].start + plan[-1].duration == pytest.approx(100)


def test_plan_fixed_duration_segments_has_short_final_segment():
    assert plan_fixed_duration_segments(total_duration=125, segment_duration=60) == [
        SplitPlan(index=1, start=0, duration=60),
        SplitPlan(index=2, start=60, duration=60),
        SplitPlan(index=3, start=120, duration=5),
    ]


def test_build_ffmpeg_command_defaults_to_fast_stream_copy():
    command = build_ffmpeg_command(
        ffmpeg="ffmpeg",
        input_path=Path("input video.mp4"),
        output_path=Path("out/part_001.mp4"),
        start=65.25,
        duration=30,
        reencode=False,
    )

    assert command == [
        "ffmpeg",
        "-hide_banner",
        "-y",
        "-ss",
        "00:01:05.250",
        "-i",
        "input video.mp4",
        "-t",
        "00:00:30.000",
        "-map",
        "0",
        "-c",
        "copy",
        "-avoid_negative_ts",
        "make_zero",
        "out/part_001.mp4",
    ]


def test_build_ffmpeg_command_can_reencode_for_frame_accurate_cuts():
    command = build_ffmpeg_command(
        ffmpeg="ffmpeg",
        input_path=Path("in.mp4"),
        output_path=Path("out.mp4"),
        start=0,
        duration=10,
        reencode=True,
    )

    assert "-c:v" in command
    assert "libx264" in command
    assert "-c:a" in command
    assert "aac" in command
    assert "-c" not in command
