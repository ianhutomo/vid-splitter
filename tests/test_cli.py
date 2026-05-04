from pathlib import Path

import pytest

from vid_splitter import cli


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
