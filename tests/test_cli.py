from pathlib import Path

import pytest

from vid_splitter import cli
from vid_splitter.core import BlackFrameDetection


def test_cli_requires_one_split_mode(tmp_path):
    input_path = tmp_path / "input.mp4"
    input_path.write_bytes(b"fake")

    with pytest.raises(SystemExit) as exc:
        cli.parse_args([str(input_path)])

    assert exc.value.code == 2


def test_cli_dry_run_equal_parts_prints_commands_without_running(monkeypatch, tmp_path, capsys):
    input_path = tmp_path / "input.mp4"
    input_path.write_bytes(b"fake")
    output_dir = tmp_path / "clips"
    monkeypatch.setattr(cli, "probe_duration", lambda *_args, **_kwargs: 20.0)
    calls = []
    monkeypatch.setattr(cli, "run_split", lambda **kwargs: calls.append(kwargs) or [["ffmpeg", "...part_001.mp4"], ["ffmpeg", "...part_002.mp4"]])

    exit_code = cli.main([str(input_path), "--parts", "2", "--output-dir", str(output_dir), "--dry-run"])

    assert exit_code == 0
    assert calls[0]["dry_run"] is True
    assert calls[0]["plan"][0].duration == pytest.approx(10.0)
    assert "ffmpeg ...part_001.mp4" in capsys.readouterr().out


def test_cli_fixed_duration_uses_duration_without_probe(monkeypatch, tmp_path):
    input_path = tmp_path / "input.mp4"
    input_path.write_bytes(b"fake")
    monkeypatch.setattr(cli, "probe_duration", lambda *_args, **_kwargs: pytest.fail("probe should not be needed"))
    captured = {}
    monkeypatch.setattr(cli, "run_split", lambda **kwargs: captured.update(kwargs) or [])

    exit_code = cli.main([str(input_path), "--duration", "65", "--segment-duration", "00:00:30"])

    assert exit_code == 0
    assert [round(item.duration, 3) for item in captured["plan"]] == [30, 30, 5]


def test_cli_black_frame_mode_detects_and_splits(monkeypatch, tmp_path):
    input_path = tmp_path / "input.mp4"
    input_path.write_bytes(b"fake")
    monkeypatch.setattr(cli, "probe_duration", lambda *_args, **_kwargs: 20.0)
    monkeypatch.setattr(
        cli,
        "detect_black_frames",
        lambda *_args, **_kwargs: [BlackFrameDetection(start=5, end=6, duration=1)],
    )
    captured = {}
    monkeypatch.setattr(cli, "run_split", lambda **kwargs: captured.update(kwargs) or [])

    exit_code = cli.main([
        str(input_path),
        "--black-frames",
        "--black-min-duration",
        "0.4",
        "--black-pic-threshold",
        "0.97",
        "--black-pixel-threshold",
        "0.08",
        "--min-content-duration",
        "1",
    ])

    assert exit_code == 0
    assert captured["reencode"] is True
    assert captured["plan"][0].start == 0
    assert captured["plan"][0].duration == 5
    assert captured["plan"][1].start == 6
    assert captured["plan"][1].duration == 14


def test_cli_passes_requested_output_format_to_splitter(monkeypatch, tmp_path):
    input_path = tmp_path / "input.wmv"
    input_path.write_bytes(b"fake")
    monkeypatch.setattr(cli, "probe_duration", lambda *_args, **_kwargs: 20.0)
    captured = {}
    monkeypatch.setattr(cli, "run_split", lambda **kwargs: captured.update(kwargs) or [])

    exit_code = cli.main([str(input_path), "--parts", "2", "--output-format", "mp4"])

    assert exit_code == 0
    assert captured["output_format"] == "mp4"


def test_cli_batches_folder_inputs_into_per_video_output_dirs(monkeypatch, tmp_path):
    folder = tmp_path / "batch"
    folder.mkdir()
    first = folder / "a.mp4"
    second = folder / "b.wmv"
    first.write_bytes(b"fake")
    second.write_bytes(b"fake")
    out = tmp_path / "out"
    monkeypatch.setattr(cli, "probe_duration", lambda *_args, **_kwargs: 20.0)
    calls = []
    monkeypatch.setattr(cli, "run_split", lambda **kwargs: calls.append(kwargs) or [["ffmpeg", "cmd"]])

    exit_code = cli.main([str(folder), "--parts", "2", "--output-dir", str(out)])

    assert exit_code == 0
    assert [call["input_path"] for call in calls] == [first, second]
    assert [call["output_dir"] for call in calls] == [out / "a_clips", out / "b_clips"]



def test_cli_rejects_out_of_range_black_threshold(tmp_path):
    input_path = tmp_path / "input.mp4"
    input_path.write_bytes(b"fake")

    with pytest.raises(SystemExit) as exc:
        cli.parse_args([str(input_path), "--black-frames", "--black-pic-threshold", "1.5"])

    assert exc.value.code == 2
