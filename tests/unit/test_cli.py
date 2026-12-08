"""Testes unitários para a interface de linha de comando (CLI)."""

from __future__ import annotations

import io
from pathlib import Path
import sys
import pytest

from video_to_gif.cli import cli_entrypoint, format_size, main
from video_to_gif.converter import ConversionResult
from video_to_gif.errors import InvalidOptionError
from video_to_gif.options import ConversionOptions, resolve_options


class TestFormatSize:
    @pytest.mark.parametrize(
        ("size_bytes", "expected"),
        [
            (0, "0 B"),
            (1023, "1023 B"),
            (1024, "1.0 KB"),
            (1536, "1.5 KB"),
            (1024 * 1024, "1.00 MB"),
            (int(2.5 * 1024 * 1024), "2.50 MB"),
        ],
    )
    def test_format_size(self, size_bytes: int, expected: str) -> None:
        assert format_size(size_bytes) == expected


class TestCliMain:
    def test_default_arguments_and_success_output(self) -> None:
        captured: dict[str, object] = {}

        def _fake_converter(
            input_path: Path, output_path: Path | None, options: ConversionOptions
        ) -> ConversionResult:
            captured["input_path"] = input_path
            captured["output_path"] = output_path
            captured["options"] = options
            return ConversionResult(
                input_path=input_path,
                output_path=Path("clip.gif"),
                size_bytes=2048,
                options=resolve_options(options),
                command=("ffmpeg",),
            )

        out = io.StringIO()
        err = io.StringIO()
        code = main(["clip.mp4"], converter=_fake_converter, stdout=out, stderr=err)

        assert code == 0
        assert captured["input_path"] == Path("clip.mp4")
        assert captured["output_path"] is None
        assert captured["options"] == ConversionOptions(
            preset="medium",
            output_format=None,
            fps=None,
            width=None,
            height=None,
            start=None,
            end=None,
            loop=0,
            overwrite=False,
            diff_mode="rectangle",
            quality=None,
        )
        assert "GIF gerado com sucesso: clip.gif (2.0 KB)" in out.getvalue()
        assert err.getvalue() == ""

    def test_all_cli_flags_forwarded(self) -> None:
        captured: dict[str, object] = {}

        def _fake_converter(
            input_path: Path, output_path: Path | None, options: ConversionOptions
        ) -> ConversionResult:
            captured["input_path"] = input_path
            captured["output_path"] = output_path
            captured["options"] = options
            return ConversionResult(
                input_path=input_path,
                output_path=output_path or Path("out.webp"),
                size_bytes=512,
                options=resolve_options(options, output_path=output_path),
                command=("ffmpeg",),
            )

        out = io.StringIO()
        err = io.StringIO()
        code = main(
            [
                "in.mp4",
                "-o",
                "custom.webp",
                "-f",
                "webp",
                "--preset",
                "high",
                "--diff-mode",
                "none",
                "--quality",
                "80",
                "--fps",
                "20",
                "--width",
                "400",
                "--height",
                "300",
                "--start",
                "00:01",
                "--end",
                "00:04",
                "--loop",
                "2",
                "-y",
            ],
            converter=_fake_converter,
            stdout=out,
            stderr=err,
        )

        assert code == 0
        assert captured["output_path"] == Path("custom.webp")
        assert captured["options"] == ConversionOptions(
            preset="high",
            output_format="webp",
            fps=20.0,
            width=400,
            height=300,
            start="00:01",
            end="00:04",
            loop=2,
            overwrite=True,
            diff_mode="none",
            quality=80,
        )
        assert "WEBP gerado com sucesso: custom.webp (512 B)" in out.getvalue()

    def test_domain_error_writes_stderr_and_returns_one(self) -> None:
        def _failing_converter(
            input_path: Path, output_path: Path | None, options: ConversionOptions
        ) -> ConversionResult:
            raise InvalidOptionError("FPS inválido")

        out = io.StringIO()
        err = io.StringIO()
        code = main(["in.mp4"], converter=_failing_converter, stdout=out, stderr=err)

        assert code == 1
        assert out.getvalue() == ""
        assert "Erro: FPS inválido" in err.getvalue()

    def test_cli_entrypoint_raises_system_exit(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(sys, "argv", ["video-to-gif", "nao_existe.mp4"])
        with pytest.raises(SystemExit) as exc_info:
            cli_entrypoint()
        assert exc_info.value.code == 1
