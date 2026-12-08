"""Testes unitários para o módulo de construção de comandos e descoberta do FFmpeg."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
import pytest

from video_to_gif.errors import FFmpegNotFoundError
from video_to_gif.ffmpeg import (
    build_ffmpeg_command,
    build_filter_complex,
    build_video_filter_chain,
    format_number,
    resolve_ffmpeg_executable,
    run_ffmpeg,
)
from video_to_gif.options import (
    ConversionOptions,
    DiffMode,
    OutputFormat,
    Preset,
    resolve_options,
)


class TestFormatNumber:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (0.0, "0"),
            (-0.0, "0"),
            (5.0, "5"),
            (2.5, "2.5"),
            (0.000125, "0.000125"),
            (12.340000, "12.34"),
        ],
    )
    def test_format_number(self, value: float, expected: str) -> None:
        assert format_number(value) == expected


class TestBuildFilterComplex:
    def test_default_options_omit_scale_to_keep_original_size(self) -> None:
        opts = resolve_options(ConversionOptions())
        assert build_video_filter_chain(opts) == "fps=15"
        fc = build_filter_complex(opts)
        assert ",scale=" not in fc
        assert fc == (
            "[0:v] fps=15,split [a][b]; "
            "[a] palettegen=max_colors=256:stats_mode=diff [p]; "
            "[b][p] paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle"
        )

    def test_without_scale_uses_fps_only(self) -> None:
        opts = resolve_options(
            ConversionOptions(preset=Preset.HIGH, fps=20, diff_mode=DiffMode.NONE)
        )
        fc = build_filter_complex(opts)
        assert fc == (
            "[0:v] fps=20,split [a][b]; "
            "[a] palettegen=max_colors=256:stats_mode=full [p]; "
            "[b][p] paletteuse=dither=sierra2_4a:diff_mode=none"
        )

    def test_with_width_only(self) -> None:
        opts = resolve_options(ConversionOptions(preset=Preset.LOW, width=400))
        fc = build_filter_complex(opts)
        assert "[0:v] fps=10,scale=400:-1:flags=lanczos,split [a][b];" in fc
        assert "max_colors=128:stats_mode=diff" in fc
        assert "paletteuse=dither=bayer:bayer_scale=5" in fc

    def test_with_height_only(self) -> None:
        opts = resolve_options(ConversionOptions(preset=Preset.MEDIUM, height=300))
        fc = build_filter_complex(opts)
        assert "[0:v] fps=15,scale=-1:300:flags=lanczos,split [a][b];" in fc

    def test_with_width_and_height(self) -> None:
        opts = resolve_options(ConversionOptions(width=320, height=240))
        fc = build_filter_complex(opts)
        assert "[0:v] fps=15,scale=320:240:flags=lanczos,split [a][b];" in fc


class TestBuildFFmpegCommand:
    def test_basic_command_flags_and_order(self) -> None:
        opts = resolve_options(ConversionOptions())
        cmd = build_ffmpeg_command("ffmpeg", Path("in.mp4"), Path("out.gif"), opts)
        assert cmd[:6] == [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-n",
        ]
        assert "-ss" not in cmd
        assert "-t" not in cmd
        assert cmd[6:8] == ["-i", "in.mp4"]
        assert cmd[8] == "-filter_complex"
        assert "palettegen" in cmd[9]
        assert ",scale=" not in cmd[9]
        assert cmd[-3:] == ["-loop", "0", "out.gif"]

    def test_subsecond_start_includes_ss_flag(self) -> None:
        opts = resolve_options(ConversionOptions(start=0.5, end=1.5))
        cmd = build_ffmpeg_command("ffmpeg", Path("in.mp4"), Path("out.gif"), opts)
        ss_idx = cmd.index("-ss")
        assert cmd[ss_idx + 1] == "0.5"
        assert ss_idx < cmd.index("-i")

    def test_overwrite_and_trim_positions(self) -> None:
        opts = resolve_options(
            ConversionOptions(start=1.5, end=4.0, loop=3, overwrite=True)
        )
        cmd = build_ffmpeg_command("ffmpeg.exe", Path("in.mp4"), Path("out.gif"), opts)
        assert "-y" in cmd
        assert "-n" not in cmd
        ss_idx = cmd.index("-ss")
        i_idx = cmd.index("-i")
        t_idx = cmd.index("-t")
        assert ss_idx < i_idx < t_idx
        assert cmd[ss_idx + 1] == "1.5"
        assert cmd[t_idx + 1] == "2.5"
        loop_idx = cmd.index("-loop")
        assert cmd[loop_idx + 1] == "3"
        assert cmd[-1] == "out.gif"

    def test_start_zero_omits_ss_flag(self) -> None:
        opts = resolve_options(ConversionOptions(start=0.0, end=2.0))
        cmd = build_ffmpeg_command("ffmpeg", Path("in.mp4"), Path("out.gif"), opts)
        assert "-ss" not in cmd
        t_idx = cmd.index("-t")
        assert cmd[t_idx + 1] == "2"

    def test_webp_command_uses_libwebp_anim_and_maps_loop(self) -> None:
        opts = resolve_options(
            ConversionOptions(
                output_format=OutputFormat.WEBP,
                preset=Preset.LOW,
                width=400,
                start=0.5,
                end=2.5,
                quality=82,
                loop=-1,
                overwrite=True,
            )
        )
        cmd = build_ffmpeg_command("ffmpeg", Path("in.mp4"), Path("out.webp"), opts)
        assert cmd == [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            "0.5",
            "-i",
            "in.mp4",
            "-t",
            "2",
            "-an",
            "-vf",
            "fps=10,scale=400:-1:flags=lanczos",
            "-c:v",
            "libwebp_anim",
            "-lossless",
            "0",
            "-quality",
            "82",
            "-compression_level",
            "6",
            "-loop",
            "1",
            "out.webp",
        ]

    @pytest.mark.parametrize(("loop", "expected"), [(0, "0"), (3, "3")])
    def test_webp_command_preserves_non_negative_loop(
        self, loop: int, expected: str
    ) -> None:
        opts = resolve_options(
            ConversionOptions(output_format=OutputFormat.WEBP, loop=loop)
        )
        cmd = build_ffmpeg_command("ffmpeg", Path("in.mp4"), Path("out.webp"), opts)
        loop_idx = cmd.index("-loop")
        assert cmd[loop_idx + 1] == expected


class TestResolveFFmpegExecutable:
    def test_explicit_file_path(self, tmp_path: Path) -> None:
        fake_exe = tmp_path / "ffmpeg.exe"
        fake_exe.write_text("binary")
        assert resolve_ffmpeg_executable(fake_exe) == str(fake_exe)

    def test_explicit_command_found_via_which(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
        assert resolve_ffmpeg_executable("custom-ffmpeg") == "/usr/bin/custom-ffmpeg"

    def test_explicit_missing_raises(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(shutil, "which", lambda _: None)
        missing = tmp_path / "missing-ffmpeg"
        with pytest.raises(FFmpegNotFoundError, match="missing-ffmpeg"):
            resolve_ffmpeg_executable(missing)

    def test_uses_imageio_ffmpeg_when_available(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        bundled = tmp_path / "ffmpeg-bundled.exe"
        bundled.write_text("exe")
        fake_mod = SimpleNamespace(get_ffmpeg_exe=lambda: str(bundled))
        monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_mod)
        assert resolve_ffmpeg_executable() == str(bundled)

    def test_falls_back_to_system_ffmpeg_when_imageio_fails(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def _boom() -> str:
            raise RuntimeError("no binary")

        monkeypatch.setitem(
            sys.modules, "imageio_ffmpeg", SimpleNamespace(get_ffmpeg_exe=_boom)
        )
        monkeypatch.setattr(
            shutil,
            "which",
            lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None,
        )
        assert resolve_ffmpeg_executable() == "/usr/bin/ffmpeg"

    def test_falls_back_when_imageio_returns_nonexistent_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setitem(
            sys.modules,
            "imageio_ffmpeg",
            SimpleNamespace(get_ffmpeg_exe=lambda: str(tmp_path / "nope")),
        )
        monkeypatch.setattr(shutil, "which", lambda _: None)
        with pytest.raises(
            FFmpegNotFoundError,
            match=r"^Nenhum executável do FFmpeg encontrado \(imageio-ffmpeg ou PATH\)\.$",
        ):
            resolve_ffmpeg_executable()


class TestRunFFmpeg:
    def test_invokes_subprocess_run(self, monkeypatch: pytest.MonkeyPatch) -> None:
        recorded: dict[str, object] = {}

        def _fake_run(
            cmd: list[str], *, capture_output: bool, text: bool, check: bool
        ) -> subprocess.CompletedProcess[str]:
            recorded["cmd"] = cmd
            recorded["capture_output"] = capture_output
            recorded["text"] = text
            recorded["check"] = check
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", _fake_run)
        result = run_ffmpeg(("ffmpeg", "-version"))
        assert result.returncode == 0
        assert recorded == {
            "cmd": ["ffmpeg", "-version"],
            "capture_output": True,
            "text": True,
            "check": False,
        }
