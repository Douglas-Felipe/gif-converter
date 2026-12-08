"""Testes End-to-End (E2E) da CLI invocada via subprocess."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
from PIL import Image

from video_to_gif.ffmpeg import resolve_ffmpeg_executable


def _create_sample_video(target: Path) -> Path:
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
        "testsrc=duration=2:size=320x240:rate=24",
        "-pix_fmt",
        "yuv420p",
        str(target),
    ]
    completed = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr
    return target


class TestCliE2E:
    def test_full_cli_lifecycle(self, tmp_path: Path) -> None:
        video = _create_sample_video(tmp_path / "demo.mp4")
        expected_gif = tmp_path / "demo.gif"

        # 1. Conversão padrão com apenas o caminho do vídeo
        first = subprocess.run(
            [sys.executable, "-m", "video_to_gif", str(video)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert first.returncode == 0, first.stderr
        assert expected_gif.is_file()
        with Image.open(expected_gif) as img:
            assert img.format == "GIF"
            assert img.is_animated is True
            assert img.size == (320, 240)

        # 2. Sem --overwrite deve falhar protegendo o arquivo existente
        second = subprocess.run(
            [sys.executable, "-m", "video_to_gif", str(video)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert second.returncode == 1
        assert "--overwrite" in second.stderr or "já existe" in second.stderr

        # 3. Com -y, preset, redimensionamento e recorte deve sobrescrever
        third = subprocess.run(
            [
                sys.executable,
                "-m",
                "video_to_gif",
                str(video),
                "-y",
                "--preset",
                "low",
                "--width",
                "160",
                "--start",
                "0.2",
                "--end",
                "1.2",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert third.returncode == 0, third.stderr
        with Image.open(expected_gif) as img:
            assert img.format == "GIF"
            assert img.size == (160, 120)

    def test_missing_input_returns_error(self, tmp_path: Path) -> None:
        missing = tmp_path / "inexistente.mp4"
        completed = subprocess.run(
            [sys.executable, "-m", "video_to_gif", str(missing)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert completed.returncode == 1
        assert "Erro:" in completed.stderr

    def test_webp_and_diff_mode_cli_e2e(self, tmp_path: Path) -> None:
        video = _create_sample_video(tmp_path / "demo.mp4")

        # 1. Saída WebP explícita via --format webp mantendo tamanho original
        webp_default = tmp_path / "demo.webp"
        res_webp = subprocess.run(
            [sys.executable, "-m", "video_to_gif", str(video), "--format", "webp"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert res_webp.returncode == 0, res_webp.stderr
        assert "WEBP gerado com sucesso:" in res_webp.stdout
        assert webp_default.is_file()
        with Image.open(webp_default) as img:
            assert img.format == "WEBP"
            assert img.is_animated is True
            assert img.size == (320, 240)

        # 2. Auto-detecção via -o custom.webp com --quality e --width
        custom_webp = tmp_path / "custom.webp"
        res_custom = subprocess.run(
            [
                sys.executable,
                "-m",
                "video_to_gif",
                str(video),
                "-o",
                str(custom_webp),
                "--quality",
                "60",
                "--width",
                "160",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert res_custom.returncode == 0, res_custom.stderr
        with Image.open(custom_webp) as img:
            assert img.format == "WEBP"
            assert img.is_animated is True
            assert img.size == (160, 120)

        # 3. GIF com --diff-mode none
        diff_none_gif = tmp_path / "diff_none.gif"
        res_diff = subprocess.run(
            [
                sys.executable,
                "-m",
                "video_to_gif",
                str(video),
                "-o",
                str(diff_none_gif),
                "--diff-mode",
                "none",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert res_diff.returncode == 0, res_diff.stderr
        with Image.open(diff_none_gif) as img:
            assert img.format == "GIF"
            assert img.is_animated is True
