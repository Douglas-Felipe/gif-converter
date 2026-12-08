"""Modelos, presets e validações puras de opções de conversão."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from pathlib import Path

from video_to_gif.errors import InvalidOptionError


class Preset(str, Enum):
    """Presets pré-configurados de qualidade e tamanho."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class OutputFormat(str, Enum):
    """Formatos de saída suportados."""

    GIF = "gif"
    WEBP = "webp"


class DiffMode(str, Enum):
    """Modo de diferença entre quadros no filtro paletteuse para GIF."""

    RECTANGLE = "rectangle"
    NONE = "none"


@dataclass(frozen=True)
class PresetConfig:
    """Configuração interna associada a um preset."""

    fps: float
    max_colors: int
    dither: str
    stats_mode: str
    webp_quality: int
    webp_compression_level: int


PRESETS: dict[Preset, PresetConfig] = {
    Preset.LOW: PresetConfig(
        fps=10.0,
        max_colors=128,
        dither="bayer:bayer_scale=5",
        stats_mode="diff",
        webp_quality=60,
        webp_compression_level=6,
    ),
    Preset.MEDIUM: PresetConfig(
        fps=15.0,
        max_colors=256,
        dither="bayer:bayer_scale=3",
        stats_mode="diff",
        webp_quality=75,
        webp_compression_level=4,
    ),
    Preset.HIGH: PresetConfig(
        fps=24.0,
        max_colors=256,
        dither="sierra2_4a",
        stats_mode="full",
        webp_quality=90,
        webp_compression_level=4,
    ),
}

MAX_FPS = 60.0
MAX_WEBP_QUALITY = 100
MAX_WEBP_LOOP = 65535


@dataclass(frozen=True)
class ConversionOptions:
    """Opções fornecidas pelo usuário para conversão de vídeo."""

    preset: Preset | str = Preset.MEDIUM
    output_format: OutputFormat | str | None = None
    fps: float | None = None
    width: int | None = None
    height: int | None = None
    start: float | int | str | None = None
    end: float | int | str | None = None
    loop: int = 0
    overwrite: bool = False
    diff_mode: DiffMode | str = DiffMode.RECTANGLE
    quality: int | None = None


@dataclass(frozen=True)
class ResolvedOptions:
    """Opções validadas e resolvidas prontas para montagem do comando FFmpeg."""

    preset: Preset
    output_format: OutputFormat
    fps: float
    width: int | None
    height: int | None
    start_seconds: float | None
    end_seconds: float | None
    duration_seconds: float | None
    max_colors: int
    dither: str
    stats_mode: str
    diff_mode: DiffMode
    webp_quality: int
    webp_compression_level: int
    loop: int
    overwrite: bool


def parse_preset(value: Preset | str) -> Preset:
    """Converte um valor de preset (Enum ou string) para ``Preset``."""
    if isinstance(value, Preset):
        return value
    if not isinstance(value, str):
        raise InvalidOptionError(f"Preset inválido: {value!r}.")
    normalized = value.strip().lower()
    for preset in Preset:
        if preset.value == normalized:
            return preset
    raise InvalidOptionError(
        f"Preset desconhecido: {value!r}. Use 'low', 'medium' ou 'high'."
    )


def parse_output_format(value: OutputFormat | str) -> OutputFormat:
    """Converte um valor de formato (Enum ou string) para ``OutputFormat``."""
    if isinstance(value, OutputFormat):
        return value
    if not isinstance(value, str):
        raise InvalidOptionError(f"Formato de saída inválido: {value!r}.")
    normalized = value.strip().lower()
    for fmt in OutputFormat:
        if fmt.value == normalized:
            return fmt
    raise InvalidOptionError(
        f"Formato de saída desconhecido: {value!r}. Use 'gif' ou 'webp'."
    )


def parse_diff_mode(value: DiffMode | str) -> DiffMode:
    """Converte um valor de diff_mode (Enum ou string) para ``DiffMode``."""
    if isinstance(value, DiffMode):
        return value
    if not isinstance(value, str):
        raise InvalidOptionError(f"diff_mode inválido: {value!r}.")
    normalized = value.strip().lower()
    for mode in DiffMode:
        if mode.value == normalized:
            return mode
    raise InvalidOptionError(
        f"diff_mode desconhecido: {value!r}. Use 'rectangle' ou 'none'."
    )


def resolve_output_format(
    output_format: OutputFormat | str | None,
    output_path: Path | None = None,
) -> OutputFormat:
    """Resolve o formato de saída combinando opção explícita e extensão do arquivo."""
    if output_format is not None:
        fmt = parse_output_format(output_format)
        if output_path is not None:
            suffix = output_path.suffix.lower()
            if suffix in (".gif", ".webp") and suffix != f".{fmt.value}":
                raise InvalidOptionError(
                    f"Formato '{fmt.value}' incompatível com a extensão de saída '{output_path.suffix}'."
                )
        return fmt

    if output_path is not None and output_path.suffix.lower() == ".webp":
        return OutputFormat.WEBP
    return OutputFormat.GIF


def _is_ascii_digits(text: str) -> bool:
    return bool(text) and text.isascii() and text.isdigit()


def _parse_seconds_part(part: str, raw_value: str) -> float:
    if not part or part != part.strip() or part.startswith(("+", "-")):
        raise InvalidOptionError(f"Timestamp inválido: {raw_value!r}.")
    try:
        seconds = float(part)
    except ValueError as exc:
        raise InvalidOptionError(f"Timestamp inválido: {raw_value!r}.") from exc
    if not math.isfinite(seconds) or seconds < 0.0 or seconds >= 60.0:
        raise InvalidOptionError(f"Segundos inválidos no timestamp: {raw_value!r}.")
    return seconds


def parse_timestamp(value: float | int | str) -> float:
    """Converte segundos numéricos ou strings ``SS``, ``MM:SS`` ou ``HH:MM:SS`` em segundos."""
    if isinstance(value, bool):
        raise InvalidOptionError("Timestamp não pode ser booleano.")

    if isinstance(value, (int, float)):
        seconds = float(value)
        if not math.isfinite(seconds) or seconds < 0.0:
            raise InvalidOptionError(f"Timestamp inválido: {value!r}.")
        return seconds

    if not isinstance(value, str):
        raise InvalidOptionError(f"Tipo de timestamp inválido: {type(value).__name__}.")

    text = value.strip()
    if not text:
        raise InvalidOptionError("Timestamp vazio.")

    if ":" not in text:
        try:
            seconds = float(text)
        except ValueError as exc:
            raise InvalidOptionError(f"Timestamp inválido: {value!r}.") from exc
        if not math.isfinite(seconds) or seconds < 0.0:
            raise InvalidOptionError(f"Timestamp inválido: {value!r}.")
        return seconds

    parts = text.split(":")
    if len(parts) == 2:
        minutes_str, seconds_str = parts
        if not _is_ascii_digits(minutes_str):
            raise InvalidOptionError(f"Minutos inválidos no timestamp: {value!r}.")
        minutes = int(minutes_str)
        seconds = _parse_seconds_part(seconds_str, value)
        return float(minutes * 60) + seconds

    if len(parts) == 3:
        hours_str, minutes_str, seconds_str = parts
        if not _is_ascii_digits(hours_str) or not _is_ascii_digits(minutes_str):
            raise InvalidOptionError(f"Timestamp inválido: {value!r}.")
        hours = int(hours_str)
        minutes = int(minutes_str)
        if minutes >= 60:
            raise InvalidOptionError(f"Minutos inválidos no timestamp: {value!r}.")
        seconds = _parse_seconds_part(seconds_str, value)
        return float(hours * 3600 + minutes * 60) + seconds

    raise InvalidOptionError(f"Formato de timestamp inválido: {value!r}.")


def _validate_positive_int(value: int | None, field_name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise InvalidOptionError(f"{field_name} deve ser um inteiro >= 1.")
    return value


def _validate_fps(fps: float | int) -> float:
    if isinstance(fps, bool) or not isinstance(fps, (int, float)):
        raise InvalidOptionError("FPS deve ser um número válido.")
    fps_float = float(fps)
    if not math.isfinite(fps_float) or fps_float <= 0.0 or fps_float > MAX_FPS:
        raise InvalidOptionError(f"FPS deve estar entre 0 (exclusivo) e {MAX_FPS}.")
    return fps_float


def _validate_quality(quality: int) -> int:
    if (
        isinstance(quality, bool)
        or not isinstance(quality, int)
        or quality < 0
        or quality > MAX_WEBP_QUALITY
    ):
        raise InvalidOptionError(
            f"quality deve ser um inteiro entre 0 e {MAX_WEBP_QUALITY}."
        )
    return quality


def resolve_options(
    options: ConversionOptions | None = None,
    *,
    output_path: Path | None = None,
) -> ResolvedOptions:
    """Valida e resolve ``ConversionOptions`` aplicando padrões do preset."""
    opts = options if options is not None else ConversionOptions()
    preset = parse_preset(opts.preset)
    preset_cfg = PRESETS[preset]

    output_format = resolve_output_format(opts.output_format, output_path)
    diff_mode = parse_diff_mode(opts.diff_mode)
    webp_quality = _validate_quality(
        opts.quality if opts.quality is not None else preset_cfg.webp_quality
    )

    fps = _validate_fps(opts.fps if opts.fps is not None else preset_cfg.fps)

    width = _validate_positive_int(opts.width, "width")
    height = _validate_positive_int(opts.height, "height")

    start_seconds = parse_timestamp(opts.start) if opts.start is not None else None
    end_seconds = parse_timestamp(opts.end) if opts.end is not None else None

    if end_seconds is not None:
        effective_start = start_seconds if start_seconds is not None else 0.0
        if end_seconds <= effective_start:
            raise InvalidOptionError(
                "O tempo final ('end') deve ser maior que o tempo inicial ('start')."
            )
        duration_seconds: float | None = end_seconds - effective_start
    else:
        duration_seconds = None

    if isinstance(opts.loop, bool) or not isinstance(opts.loop, int) or opts.loop < -1:
        raise InvalidOptionError("loop deve ser um inteiro >= -1.")

    if output_format is OutputFormat.WEBP and opts.loop > MAX_WEBP_LOOP:
        raise InvalidOptionError(f"Para WebP, loop deve ser <= {MAX_WEBP_LOOP}.")

    if not isinstance(opts.overwrite, bool):
        raise InvalidOptionError("overwrite deve ser booleano.")

    return ResolvedOptions(
        preset=preset,
        output_format=output_format,
        fps=fps,
        width=width,
        height=height,
        start_seconds=start_seconds,
        end_seconds=end_seconds,
        duration_seconds=duration_seconds,
        max_colors=preset_cfg.max_colors,
        dither=preset_cfg.dither,
        stats_mode=preset_cfg.stats_mode,
        diff_mode=diff_mode,
        webp_quality=webp_quality,
        webp_compression_level=preset_cfg.webp_compression_level,
        loop=opts.loop,
        overwrite=opts.overwrite,
    )


def resolve_output_path(
    input_path: Path,
    output_path: Path | None,
    output_format: OutputFormat = OutputFormat.GIF,
) -> Path:
    """Determina o caminho do arquivo de saída quando não informado explicitamente."""
    if output_path is not None:
        return output_path
    ext = f".{output_format.value}"
    if input_path.suffix.lower() == ext:
        return input_path.with_name(f"{input_path.stem}_converted{ext}")
    return input_path.with_suffix(ext)
