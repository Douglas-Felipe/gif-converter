"""Testes de integração com o executável real do FFmpeg."""

from __future__ import annotations

from pathlib import Path
import subprocess
from PIL import Image
import pytest

from video_to_gif import (
    ConversionOptions,
    DiffMode,
    OutputFormat,
    Preset,
    convert_video_to_gif,
)
from video_to_gif.ffmpeg import resolve_ffmpeg_executable


def _create_sample_video(target: Path, duration: int = 2) -> Path:
    ffmpeg_exe = resolve_ffmpeg_executable()
    cmd = [
        ffmpeg_exe,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=duration={duration}:size=320x240:rate=24",
        "-pix_fmt",
        "yuv420p",
        str(target),
    ]
    completed = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr
    return target


class TestFFmpegIntegration:
    @pytest.mark.parametrize("preset", [Preset.LOW, Preset.MEDIUM, Preset.HIGH])
    def test_convert_all_presets(self, tmp_path: Path, preset: Preset) -> None:
        video = _create_sample_video(tmp_path / "sample.mp4")
        out_gif = tmp_path / f"out_{preset.value}.gif"

        result = convert_video_to_gif(
            video,
            out_gif,
            ConversionOptions(preset=preset),
        )

        assert result.output_path == out_gif
        assert result.size_bytes > 0
        with Image.open(out_gif) as img:
            assert img.format == "GIF"
            assert img.is_animated is True
            assert img.n_frames >= 2
            assert img.size == (320, 240)

    def test_trim_resize_fps_and_loop(self, tmp_path: Path) -> None:
        video = _create_sample_video(tmp_path / "sample.mp4", duration=2)
        out_gif = tmp_path / "trimmed.gif"

        convert_video_to_gif(
            video,
            out_gif,
            ConversionOptions(
                fps=10,
                width=160,
                height=None,
                start="00:00:00.5",
                end="00:00:01.5",
                loop=2,
            ),
        )

        with Image.open(out_gif) as img:
            assert img.format == "GIF"
            assert img.is_animated is True
            assert img.n_frames >= 2
            assert img.size == (160, 120)
            assert img.info.get("loop") == 2

    def test_height_only_preserves_aspect_ratio(self, tmp_path: Path) -> None:
        video = _create_sample_video(tmp_path / "sample.mp4", duration=1)
        out_gif = tmp_path / "height_only.gif"

        convert_video_to_gif(
            video,
            out_gif,
            ConversionOptions(preset=Preset.LOW, height=120),
        )

        with Image.open(out_gif) as img:
            assert img.format == "GIF"
            assert img.size == (160, 120)

    @pytest.mark.parametrize("diff_mode", [DiffMode.RECTANGLE, DiffMode.NONE])
    def test_gif_diff_modes(self, tmp_path: Path, diff_mode: DiffMode) -> None:
        video = _create_sample_video(tmp_path / "sample.mp4", duration=1)
        out_gif = tmp_path / f"diff_{diff_mode.value}.gif"

        convert_video_to_gif(
            video,
            out_gif,
            ConversionOptions(preset=Preset.LOW, diff_mode=diff_mode),
        )

        with Image.open(out_gif) as img:
            assert img.format == "GIF"
            assert img.is_animated is True
            assert img.size == (320, 240)

    @pytest.mark.parametrize("preset", [Preset.LOW, Preset.MEDIUM, Preset.HIGH])
    def test_convert_webp_all_presets(self, tmp_path: Path, preset: Preset) -> None:
        video = _create_sample_video(tmp_path / "sample.mp4", duration=1)
        out_webp = tmp_path / f"out_{preset.value}.webp"

        result = convert_video_to_gif(
            video,
            out_webp,
            ConversionOptions(preset=preset, output_format=OutputFormat.WEBP),
        )

        assert result.output_path == out_webp
        assert result.size_bytes > 0
        with Image.open(out_webp) as img:
            assert img.format == "WEBP"
            assert img.is_animated is True
            assert img.n_frames >= 2
            assert img.size == (320, 240)

    @pytest.mark.parametrize(("loop", "expected_loop"), [(-1, 1), (0, 0)])
    def test_webp_autodetection_trim_resize_quality_and_loop(
        self, tmp_path: Path, loop: int, expected_loop: int
    ) -> None:
        video = _create_sample_video(tmp_path / "sample.mp4", duration=2)
        out_webp = tmp_path / f"auto_{loop}.webp"

        result = convert_video_to_gif(
            video,
            out_webp,
            ConversionOptions(
                fps=10,
                width=160,
                start="0.5",
                end="1.5",
                quality=65,
                loop=loop,
            ),
        )

        assert result.options.output_format is OutputFormat.WEBP
        with Image.open(out_webp) as img:
            assert img.format == "WEBP"
            assert img.is_animated is True
            assert img.n_frames >= 2
            assert img.size == (160, 120)
            assert img.info.get("loop") == expected_loop
