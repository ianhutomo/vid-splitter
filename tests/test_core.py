from pathlib import Path

import pytest

from vid_splitter.core import (
    BlackFrameDetection,
    SplitPlan,
    build_ffmpeg_command,
    discover_video_inputs,
    build_blackdetect_command,
    detect_black_frames,
    format_timestamp,
    parse_blackdetect_output,
    parse_timestamp,
    plan_black_frame_segments,
    plan_equal_segments,
    plan_fixed_duration_segments,
    run_split,
)


def test_discover_video_inputs_accepts_file_or_folder(tmp_path):
    folder = tmp_path / "videos"
    folder.mkdir()
    mp4 = folder / "b.mp4"
    wmv = folder / "a.wmv"
    txt = folder / "notes.txt"
    nested = folder / "nested"
    nested.mkdir()
    nested_video = nested / "c.mkv"
    for path in [mp4, wmv, txt, nested_video]:
        path.write_bytes(b"fake")

    assert discover_video_inputs(wmv) == [wmv]
    assert discover_video_inputs(folder) == [wmv, mp4]
    assert discover_video_inputs(folder, recursive=True) == [wmv, mp4, nested_video]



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


def test_build_ffmpeg_command_can_write_requested_output_format():
    command = build_ffmpeg_command(
        ffmpeg="ffmpeg",
        input_path=Path("in.wmv"),
        output_path=Path("out/part_001.mp4"),
        start=0,
        duration=10,
        reencode=True,
    )

    assert command[-1] == "out/part_001.mp4"


def test_run_split_reports_progress_after_each_clip(monkeypatch, tmp_path):
    calls = []
    progress = []

    def fake_run(command, check):
        calls.append((command, check))

    monkeypatch.setattr("vid_splitter.core.subprocess.run", fake_run)

    commands = run_split(
        input_path=Path("input.wmv"),
        output_dir=tmp_path,
        plan=[SplitPlan(index=1, start=0, duration=10), SplitPlan(index=2, start=10, duration=5)],
        reencode=True,
        output_format="mp4",
        progress_callback=lambda current, total, path: progress.append((current, total, path.name)),
    )

    assert commands[0][-1].endswith("input_part_001.mp4")
    assert commands[1][-1].endswith("input_part_002.mp4")
    assert len(calls) == 2
    assert progress == [(1, 2, "input_part_001.mp4"), (2, 2, "input_part_002.mp4")]


def test_parse_blackdetect_output_extracts_black_ranges():
    output = """
    [blackdetect @ 0xabc] black_start:10 black_end:11.5 black_duration:1.5
    [blackdetect @ 0xabc] black_start:30.25 black_end:31 black_duration:0.75
    """

    assert parse_blackdetect_output(output) == [
        BlackFrameDetection(start=10.0, end=11.5, duration=1.5),
        BlackFrameDetection(start=30.25, end=31.0, duration=0.75),
    ]


def test_plan_black_frame_segments_removes_black_sections():
    detections = [
        BlackFrameDetection(start=10, end=12, duration=2),
        BlackFrameDetection(start=30, end=31, duration=1),
    ]

    assert plan_black_frame_segments(total_duration=40, detections=detections) == [
        SplitPlan(index=1, start=0, duration=10),
        SplitPlan(index=2, start=12, duration=18),
        SplitPlan(index=3, start=31, duration=9),
    ]


def test_plan_black_frame_segments_filters_tiny_content_segments():
    detections = [BlackFrameDetection(start=0.2, end=1.0, duration=0.8)]

    assert plan_black_frame_segments(total_duration=2, detections=detections, min_content_duration=0.5) == [
        SplitPlan(index=1, start=1.0, duration=1.0),
    ]


def test_build_blackdetect_command_uses_ffmpeg_filter_options():
    assert build_blackdetect_command(
        ffmpeg="ffmpeg",
        input_path=Path("input video.mp4"),
        min_black_duration=0.4,
        picture_black_ratio=0.98,
        pixel_black_threshold=0.1,
    ) == [
        "ffmpeg",
        "-hide_banner",
        "-i",
        "input video.mp4",
        "-vf",
        "blackdetect=d=0.4:pic_th=0.98:pix_th=0.1",
        "-an",
        "-f",
        "null",
        "-",
    ]


def test_detect_black_frames_runs_ffmpeg_and_parses_stderr(monkeypatch):
    calls = []

    class Result:
        stderr = "black_start:4 black_end:5 black_duration:1"

    def fake_run(command, text, capture_output, check):
        calls.append((command, text, capture_output, check))
        return Result()

    monkeypatch.setattr("vid_splitter.core.subprocess.run", fake_run)

    detections = detect_black_frames(Path("input.mp4"), ffmpeg="ffmpeg")

    assert detections == [BlackFrameDetection(start=4, end=5, duration=1)]
    assert calls[0][0][0] == "ffmpeg"
    assert calls[0][3] is True


def test_plan_black_frame_segments_rejects_invalid_detection_range():
    with pytest.raises(ValueError):
        plan_black_frame_segments(10, [BlackFrameDetection(start=5, end=4, duration=1)])
