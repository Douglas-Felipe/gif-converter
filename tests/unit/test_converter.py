"""Testes unitários para o orquestrador de conversão."""

from __future__ import annotations

from pathlib import Path
import subprocess
import pytest

from video_to_gif.converter import ConversionResult, convert_video_to_gif
from video_to_gif.errors import (
    ConversionFailedError,
    InputVideoNotFoundError,
    OutputPathError,
)
from video_to_gif.options import ConversionOptions, OutputFormat, Preset


class TestConvertVideoToGifUnit:
    def test_missing_input_raises(self, tmp_path: Path) -> None:
        with pytest.raises(InputVideoNotFoundError):
            convert_video_to_gif(tmp_path / "nao_existe.mp4")

    def test_directory_input_raises(self, tmp_path: Path) -> None:
        with pytest.raises(InputVideoNotFoundError):
            convert_video_to_gif(tmp_path)

    def test_directory_output_raises(self, tmp_path: Path) -> None:
        video = tmp_path / "video.mp4"
        video.write_bytes(b"video")
        out_dir = tmp_path / "outdir"
        out_dir.mkdir()
        with pytest.raises(OutputPathError):
            convert_video_to_gif(video, out_dir)

    def test_same_input_and_output_raises(self, tmp_path: Path) -> None:
        gif_input = tmp_path / "clip.gif"
        gif_input.write_bytes(b"gif")
        with pytest.raises(OutputPathError):
            convert_video_to_gif(
                gif_input, gif_input, ConversionOptions(overwrite=True)
            )

    def test_existing_output_without_overwrite_raises(self, tmp_path: Path) -> None:
        video = tmp_path / "video.mp4"
        video.write_bytes(b"video")
        out = tmp_path / "video.gif"
        out.write_bytes(b"existing")
        with pytest.raises(OutputPathError, match="--overwrite"):
            convert_video_to_gif(video)

    def test_existing_output_with_overwrite_succeeds(self, tmp_path: Path) -> None:
        video = tmp_path / "video.mp4"
        video.write_bytes(b"video")
        out = tmp_path / "video.gif"
        out.write_bytes(b"old")
        fake_ffmpeg = tmp_path / "ffmpeg.exe"
        fake_ffmpeg.write_text("exe")

        def _fake_runner(cmd: object) -> subprocess.CompletedProcess[str]:
            out.write_bytes(b"GIF89a_new_data")
            return subprocess.CompletedProcess(list(cmd), 0, "", "")  # type: ignore[arg-type]

        result = convert_video_to_gif(
            video,
            options=ConversionOptions(overwrite=True),
            ffmpeg_path=fake_ffmpeg,
            runner=_fake_runner,
        )
        assert isinstance(result, ConversionResult)
        assert result.output_path == out
        assert result.size_bytes == len(b"GIF89a_new_data")

    def test_creates_parent_directories_and_returns_result(self, tmp_path: Path) -> None:
        video = tmp_path / "video.mp4"
        video.write_bytes(b"video")
        out = tmp_path / "nested" / "sub" / "out.gif"
        fake_ffmpeg = tmp_path / "ffmpeg.exe"
        fake_ffmpeg.write_text("exe")

        def _fake_runner(cmd: object) -> subprocess.CompletedProcess[str]:
            out.write_bytes(b"GIF89a")
            return subprocess.CompletedProcess(list(cmd), 0, "", "")  # type: ignore[arg-type]

        result = convert_video_to_gif(
            video,
            out,
            ConversionOptions(preset=Preset.LOW),
            ffmpeg_path=fake_ffmpeg,
            runner=_fake_runner,
        )
        assert result.input_path == video
        assert result.output_path == out
        assert result.size_bytes == 6
        assert result.options.preset is Preset.LOW
        assert result.command[0] == str(fake_ffmpeg)
        assert result.command[-1] == str(out)

    def test_nonzero_exit_cleans_partial_new_file(self, tmp_path: Path) -> None:
        video = tmp_path / "video.mp4"
        video.write_bytes(b"video")
        out = tmp_path / "video.gif"
        fake_ffmpeg = tmp_path / "ffmpeg.exe"
        fake_ffmpeg.write_text("exe")

        def _failing_runner(cmd: object) -> subprocess.CompletedProcess[str]:
            out.write_bytes(b"partial")
            return subprocess.CompletedProcess(list(cmd), 1, "", "erro de codec")  # type: ignore[arg-type]

        with pytest.raises(ConversionFailedError) as exc_info:
            convert_video_to_gif(
                video, ffmpeg_path=fake_ffmpeg, runner=_failing_runner
            )

        assert exc_info.value.returncode == 1
        assert exc_info.value.stderr == "erro de codec"
        assert not out.exists()

    def test_nonzero_exit_preserves_preexisting_file_when_overwrite_true(
        self, tmp_path: Path
    ) -> None:
        video = tmp_path / "video.mp4"
        video.write_bytes(b"video")
        out = tmp_path / "video.gif"
        out.write_bytes(b"original")
        fake_ffmpeg = tmp_path / "ffmpeg.exe"
        fake_ffmpeg.write_text("exe")

        def _failing_runner(cmd: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(list(cmd), 2, "", "")  # type: ignore[arg-type]

        with pytest.raises(ConversionFailedError) as exc_info:
            convert_video_to_gif(
                video,
                options=ConversionOptions(overwrite=True),
                ffmpeg_path=fake_ffmpeg,
                runner=_failing_runner,
            )

        assert exc_info.value.returncode == 2
        assert out.read_bytes() == b"original"

    def test_empty_output_raises_and_cleans_up(self, tmp_path: Path) -> None:
        video = tmp_path / "video.mp4"
        video.write_bytes(b"video")
        out = tmp_path / "video.gif"
        fake_ffmpeg = tmp_path / "ffmpeg.exe"
        fake_ffmpeg.write_text("exe")

        def _empty_runner(cmd: object) -> subprocess.CompletedProcess[str]:
            out.write_bytes(b"")
            return subprocess.CompletedProcess(list(cmd), 0, "", "")  # type: ignore[arg-type]

        with pytest.raises(ConversionFailedError):
            convert_video_to_gif(
                video, ffmpeg_path=fake_ffmpeg, runner=_empty_runner
            )

        assert not out.exists()

    def test_autodetects_webp_from_output_extension(self, tmp_path: Path) -> None:
        video = tmp_path / "video.mp4"
        video.write_bytes(b"video")
        out = tmp_path / "video.webp"
        fake_ffmpeg = tmp_path / "ffmpeg.exe"
        fake_ffmpeg.write_text("exe")

        def _webp_runner(cmd: object) -> subprocess.CompletedProcess[str]:
            out.write_bytes(b"RIFFWEBP")
            return subprocess.CompletedProcess(list(cmd), 0, "", "")  # type: ignore[arg-type]

        result = convert_video_to_gif(
            video, out, ffmpeg_path=fake_ffmpeg, runner=_webp_runner
        )
        assert result.options.output_format is OutputFormat.WEBP
        assert "libwebp_anim" in result.command

    def test_empty_webp_output_mentions_webp(self, tmp_path: Path) -> None:
        video = tmp_path / "video.mp4"
        video.write_bytes(b"video")
        out = tmp_path / "video.webp"
        fake_ffmpeg = tmp_path / "ffmpeg.exe"
        fake_ffmpeg.write_text("exe")

        def _empty_runner(cmd: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(list(cmd), 0, "", "")  # type: ignore[arg-type]

        with pytest.raises(ConversionFailedError, match="WEBP"):
            convert_video_to_gif(
                video, out, ffmpeg_path=fake_ffmpeg, runner=_empty_runner
            )
