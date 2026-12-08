"""Testes unitários para o módulo de opções, presets e validações."""

from __future__ import annotations

import math
from pathlib import Path
import pytest

from video_to_gif.errors import InvalidOptionError
from video_to_gif.options import (
    MAX_FPS,
    MAX_WEBP_LOOP,
    MAX_WEBP_QUALITY,
    PRESETS,
    ConversionOptions,
    DiffMode,
    OutputFormat,
    Preset,
    parse_diff_mode,
    parse_output_format,
    parse_preset,
    parse_timestamp,
    resolve_options,
    resolve_output_format,
    resolve_output_path,
)


class TestParsePreset:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (Preset.LOW, Preset.LOW),
            (Preset.MEDIUM, Preset.MEDIUM),
            (Preset.HIGH, Preset.HIGH),
            ("low", Preset.LOW),
            ("MEDIUM", Preset.MEDIUM),
            (" High ", Preset.HIGH),
        ],
    )
    def test_valid_presets(self, raw: Preset | str, expected: Preset) -> None:
        assert parse_preset(raw) is expected

    @pytest.mark.parametrize("raw", ["ultra", "", "   ", 123, None])
    def test_invalid_presets(self, raw: object) -> None:
        with pytest.raises(InvalidOptionError, match="Preset"):
            parse_preset(raw)  # type: ignore[arg-type]

    def test_invalid_preset_messages(self) -> None:
        with pytest.raises(InvalidOptionError, match="Preset inválido: 123"):
            parse_preset(123)  # type: ignore[arg-type]
        with pytest.raises(InvalidOptionError, match="Preset desconhecido: 'ultra'"):
            parse_preset("ultra")


class TestParseOutputFormat:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (OutputFormat.GIF, OutputFormat.GIF),
            (OutputFormat.WEBP, OutputFormat.WEBP),
            ("gif", OutputFormat.GIF),
            (" WEBP ", OutputFormat.WEBP),
            ("Gif", OutputFormat.GIF),
        ],
    )
    def test_valid_output_formats(
        self, raw: OutputFormat | str, expected: OutputFormat
    ) -> None:
        assert parse_output_format(raw) is expected

    def test_invalid_output_format_messages(self) -> None:
        with pytest.raises(InvalidOptionError, match=r"^Formato de saída inválido: 123\.$"):
            parse_output_format(123)  # type: ignore[arg-type]
        with pytest.raises(
            InvalidOptionError,
            match=r"^Formato de saída desconhecido: 'mp4'\. Use 'gif' ou 'webp'\.$",
        ):
            parse_output_format("mp4")


class TestParseDiffMode:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (DiffMode.RECTANGLE, DiffMode.RECTANGLE),
            (DiffMode.NONE, DiffMode.NONE),
            ("rectangle", DiffMode.RECTANGLE),
            (" NONE ", DiffMode.NONE),
            ("Rectangle", DiffMode.RECTANGLE),
        ],
    )
    def test_valid_diff_modes(self, raw: DiffMode | str, expected: DiffMode) -> None:
        assert parse_diff_mode(raw) is expected

    def test_invalid_diff_mode_messages(self) -> None:
        with pytest.raises(InvalidOptionError, match=r"^diff_mode inválido: 123\.$"):
            parse_diff_mode(123)  # type: ignore[arg-type]
        with pytest.raises(
            InvalidOptionError,
            match=r"^diff_mode desconhecido: 'full'\. Use 'rectangle' ou 'none'\.$",
        ):
            parse_diff_mode("full")


class TestResolveOutputFormat:
    @pytest.mark.parametrize(
        ("explicit", "output_path", "expected"),
        [
            (None, None, OutputFormat.GIF),
            (None, Path("out.gif"), OutputFormat.GIF),
            (None, Path("out.webp"), OutputFormat.WEBP),
            (None, Path("OUT.WEBP"), OutputFormat.WEBP),
            (None, Path("out.custom"), OutputFormat.GIF),
            (OutputFormat.WEBP, None, OutputFormat.WEBP),
            ("webp", Path("out.webp"), OutputFormat.WEBP),
            ("webp", Path("OUT.WEBP"), OutputFormat.WEBP),
            ("webp", Path("out.custom"), OutputFormat.WEBP),
            ("gif", Path("out.gif"), OutputFormat.GIF),
        ],
    )
    def test_resolve_output_format(
        self,
        explicit: OutputFormat | str | None,
        output_path: Path | None,
        expected: OutputFormat,
    ) -> None:
        assert resolve_output_format(explicit, output_path) is expected

    @pytest.mark.parametrize(
        ("explicit", "output_path", "expected_msg"),
        [
            (
                "gif",
                Path("out.webp"),
                "Formato 'gif' incompatível com a extensão de saída '.webp'.",
            ),
            (
                "webp",
                Path("out.GIF"),
                "Formato 'webp' incompatível com a extensão de saída '.GIF'.",
            ),
        ],
    )
    def test_format_extension_mismatch_raises(
        self, explicit: str, output_path: Path, expected_msg: str
    ) -> None:
        with pytest.raises(InvalidOptionError, match=expected_msg):
            resolve_output_format(explicit, output_path)


class TestParseTimestamp:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (0, 0.0),
            (0.0, 0.0),
            (12, 12.0),
            (12.5, 12.5),
            ("0", 0.0),
            (" 42.25 ", 42.25),
            ("00:00", 0.0),
            ("01:30", 90.0),
            ("02:05.5", 125.5),
            ("01:02:03", 3723.0),
            ("00:01:59.75", 119.75),
        ],
    )
    def test_valid_timestamps(self, raw: float | int | str, expected: float) -> None:
        assert parse_timestamp(raw) == pytest.approx(expected)

    @pytest.mark.parametrize(
        "raw",
        [
            True,
            False,
            -1,
            -0.01,
            math.nan,
            math.inf,
            -math.inf,
            "",
            "   ",
            "abc",
            "-5",
            "nan",
            "inf",
            "01:60",
            "01:-10",
            "01:+10",
            "01: 10",
            "01:aa",
            "01:nan",
            "01:inf",
            "aa:10",
            "-01:10",
            "01:59.999999999999999999",  # rounds to 60.0? wait let's check
            "00:60:00",
            "00:01:60",
            "00:01:nan",
            "00:aa:10",
            "aa:00:10",
            "01:02:03:04",
            None,
            [],
        ],
    )
    def test_invalid_timestamps(self, raw: object) -> None:
        with pytest.raises(InvalidOptionError, match="Timestamp|Minutos|Segundos|Formato|Tipo"):
            parse_timestamp(raw)  # type: ignore[arg-type]

    def test_invalid_timestamp_specific_messages(self) -> None:
        with pytest.raises(InvalidOptionError, match=r"^Timestamp não pode ser booleano\.$"):
            parse_timestamp(True)
        with pytest.raises(InvalidOptionError, match=r"^Tipo de timestamp inválido: list\.$"):
            parse_timestamp([])  # type: ignore[arg-type]
        with pytest.raises(InvalidOptionError, match=r"^Timestamp vazio\.$"):
            parse_timestamp("   ")
        with pytest.raises(InvalidOptionError, match=r"^Timestamp inválido: '01:-10'\.$"):
            parse_timestamp("01:-10")
        with pytest.raises(InvalidOptionError, match=r"^Timestamp inválido: '00:01:-10'\.$"):
            parse_timestamp("00:01:-10")


class TestResolveOptions:
    def test_defaults_with_none(self) -> None:
        resolved = resolve_options(None)
        cfg = PRESETS[Preset.MEDIUM]
        assert resolved.preset is Preset.MEDIUM
        assert resolved.output_format is OutputFormat.GIF
        assert resolved.fps == cfg.fps
        assert resolved.width is None
        assert resolved.height is None
        assert resolved.start_seconds is None
        assert resolved.end_seconds is None
        assert resolved.duration_seconds is None
        assert resolved.max_colors == cfg.max_colors
        assert resolved.dither == cfg.dither
        assert resolved.stats_mode == cfg.stats_mode
        assert resolved.diff_mode is DiffMode.RECTANGLE
        assert resolved.webp_quality == cfg.webp_quality
        assert resolved.webp_compression_level == cfg.webp_compression_level
        assert resolved.loop == 0
        assert resolved.overwrite is False

    @pytest.mark.parametrize("preset", [Preset.LOW, Preset.MEDIUM, Preset.HIGH])
    def test_presets_configuration(self, preset: Preset) -> None:
        resolved = resolve_options(ConversionOptions(preset=preset))
        cfg = PRESETS[preset]
        assert resolved.preset is preset
        assert resolved.output_format is OutputFormat.GIF
        assert resolved.fps == cfg.fps
        assert resolved.width is None
        assert resolved.height is None
        assert resolved.max_colors == cfg.max_colors
        assert resolved.dither == cfg.dither
        assert resolved.stats_mode == cfg.stats_mode
        assert resolved.diff_mode is DiffMode.RECTANGLE
        assert resolved.webp_quality == cfg.webp_quality
        assert resolved.webp_compression_level == cfg.webp_compression_level

    def test_single_dimension_keeps_other_none(self) -> None:
        only_width = resolve_options(ConversionOptions(preset=Preset.LOW, width=480))
        assert only_width.width == 480
        assert only_width.height is None

        only_height = resolve_options(ConversionOptions(preset=Preset.LOW, height=240))
        assert only_height.width is None
        assert only_height.height == 240

    def test_explicit_width_and_height(self) -> None:
        resolved = resolve_options(ConversionOptions(width=320, height=240))
        assert resolved.width == 320
        assert resolved.height == 240

    @pytest.mark.parametrize("fps", [0.1, 1, 24.5, MAX_FPS])
    def test_valid_fps(self, fps: float) -> None:
        resolved = resolve_options(ConversionOptions(fps=fps))
        assert resolved.fps == float(fps)

    @pytest.mark.parametrize("fps", [0, 0.0, -1, MAX_FPS + 0.1, math.nan, math.inf, True, "15"])
    def test_invalid_fps(self, fps: object) -> None:
        with pytest.raises(InvalidOptionError, match="FPS"):
            resolve_options(ConversionOptions(fps=fps))  # type: ignore[arg-type]

    def test_invalid_fps_messages(self) -> None:
        with pytest.raises(InvalidOptionError, match=r"^FPS deve ser um número válido\.$"):
            resolve_options(ConversionOptions(fps=True))  # type: ignore[arg-type]
        with pytest.raises(InvalidOptionError, match=r"^FPS deve estar entre 0 \(exclusivo\) e 60\.0\.$"):
            resolve_options(ConversionOptions(fps=0))

    @pytest.mark.parametrize("dimension", [0, -1, True, 12.5, "100"])
    def test_invalid_width_and_height(self, dimension: object) -> None:
        with pytest.raises(InvalidOptionError, match=r"^width deve ser um inteiro >= 1\.$"):
            resolve_options(ConversionOptions(width=dimension))  # type: ignore[arg-type]
        with pytest.raises(InvalidOptionError, match=r"^height deve ser um inteiro >= 1\.$"):
            resolve_options(ConversionOptions(height=dimension))  # type: ignore[arg-type]

    def test_valid_minimum_dimensions(self) -> None:
        resolved = resolve_options(ConversionOptions(width=1, height=1))
        assert resolved.width == 1
        assert resolved.height == 1

    def test_start_only_leaves_duration_none(self) -> None:
        resolved = resolve_options(ConversionOptions(start="00:05"))
        assert resolved.start_seconds == 5.0
        assert resolved.end_seconds is None
        assert resolved.duration_seconds is None

    def test_end_only_computes_duration_from_zero(self) -> None:
        resolved = resolve_options(ConversionOptions(end=7.5))
        assert resolved.start_seconds is None
        assert resolved.end_seconds == 7.5
        assert resolved.duration_seconds == 7.5

    def test_start_and_end_computes_duration(self) -> None:
        resolved = resolve_options(ConversionOptions(start="00:02", end="00:05.5"))
        assert resolved.start_seconds == 2.0
        assert resolved.end_seconds == 5.5
        assert resolved.duration_seconds == 3.5

    def test_start_zero_and_end_positive(self) -> None:
        resolved = resolve_options(ConversionOptions(start=0, end=2))
        assert resolved.start_seconds == 0.0
        assert resolved.end_seconds == 2.0
        assert resolved.duration_seconds == 2.0

    @pytest.mark.parametrize(
        ("start", "end"),
        [
            (None, 0),
            (0, 0),
            (5, 5),
            (6, 5),
            ("00:10", "00:05"),
        ],
    )
    def test_end_must_be_greater_than_start(
        self, start: float | str | None, end: float | str
    ) -> None:
        with pytest.raises(
            InvalidOptionError,
            match=r"^O tempo final \('end'\) deve ser maior que o tempo inicial \('start'\)\.$",
        ):
            resolve_options(ConversionOptions(start=start, end=end))

    @pytest.mark.parametrize("loop", [-1, 0, 1, 5])
    def test_valid_loop(self, loop: int) -> None:
        resolved = resolve_options(ConversionOptions(loop=loop))
        assert resolved.loop == loop

    @pytest.mark.parametrize("loop", [-2, True, False, "0", 1.5])
    def test_invalid_loop(self, loop: object) -> None:
        with pytest.raises(InvalidOptionError, match=r"^loop deve ser um inteiro >= -1\.$"):
            resolve_options(ConversionOptions(loop=loop))  # type: ignore[arg-type]

    def test_invalid_overwrite_type(self) -> None:
        with pytest.raises(InvalidOptionError, match=r"^overwrite deve ser booleano\.$"):
            resolve_options(ConversionOptions(overwrite=1))  # type: ignore[arg-type]

    @pytest.mark.parametrize("quality", [0, 50, MAX_WEBP_QUALITY])
    def test_valid_quality(self, quality: int) -> None:
        resolved = resolve_options(ConversionOptions(quality=quality))
        assert resolved.webp_quality == quality

    @pytest.mark.parametrize(
        "quality", [-1, MAX_WEBP_QUALITY + 1, True, False, 12.5, "75"]
    )
    def test_invalid_quality(self, quality: object) -> None:
        with pytest.raises(
            InvalidOptionError,
            match=r"^quality deve ser um inteiro entre 0 e 100\.$",
        ):
            resolve_options(ConversionOptions(quality=quality))  # type: ignore[arg-type]

    def test_webp_loop_upper_bound(self) -> None:
        ok = resolve_options(
            ConversionOptions(output_format=OutputFormat.WEBP, loop=MAX_WEBP_LOOP)
        )
        assert ok.loop == MAX_WEBP_LOOP

        gif_ok = resolve_options(
            ConversionOptions(output_format=OutputFormat.GIF, loop=MAX_WEBP_LOOP + 1)
        )
        assert gif_ok.loop == MAX_WEBP_LOOP + 1

        with pytest.raises(
            InvalidOptionError,
            match=r"^Para WebP, loop deve ser <= 65535\.$",
        ):
            resolve_options(
                ConversionOptions(
                    output_format=OutputFormat.WEBP, loop=MAX_WEBP_LOOP + 1
                )
            )


class TestResolveOutputPath:
    def test_explicit_output_path_is_returned(self) -> None:
        out = resolve_output_path(Path("video.mp4"), Path("custom/out.gif"))
        assert out == Path("custom/out.gif")

    def test_default_output_replaces_video_extension(self) -> None:
        out = resolve_output_path(Path("pasta/meu_video.mp4"), None)
        assert out == Path("pasta/meu_video.gif")
        assert out.name == "meu_video.gif"

    def test_default_webp_output_replaces_video_extension(self) -> None:
        out = resolve_output_path(Path("pasta/meu_video.mp4"), None, OutputFormat.WEBP)
        assert out == Path("pasta/meu_video.webp")
        assert out.name == "meu_video.webp"

    @pytest.mark.parametrize("filename", ["anim.gif", "ANIM.GIF"])
    def test_default_output_avoids_overwriting_gif_input(self, filename: str) -> None:
        out = resolve_output_path(Path(filename), None)
        assert out == Path(f"{Path(filename).stem}_converted.gif")

    @pytest.mark.parametrize("filename", ["anim.webp", "ANIM.WEBP"])
    def test_default_output_avoids_overwriting_webp_input(self, filename: str) -> None:
        out = resolve_output_path(Path(filename), None, OutputFormat.WEBP)
        assert out == Path(f"{Path(filename).stem}_converted.webp")
        assert out.name == f"{Path(filename).stem}_converted.webp"
