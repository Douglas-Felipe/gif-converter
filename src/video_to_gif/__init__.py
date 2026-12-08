"""Conversor de vídeo para GIF otimizado via FFmpeg."""

from __future__ import annotations

from video_to_gif.converter import ConversionResult, convert_video_to_gif
from video_to_gif.errors import (
    ConversionFailedError,
    FFmpegNotFoundError,
    InputVideoNotFoundError,
    InvalidOptionError,
    OutputPathError,
    VideoToGifError,
)
from video_to_gif.options import (
    ConversionOptions,
    DiffMode,
    OutputFormat,
    Preset,
    ResolvedOptions,
)

__all__ = [
    "ConversionFailedError",
    "ConversionOptions",
    "ConversionResult",
    "DiffMode",
    "FFmpegNotFoundError",
    "InputVideoNotFoundError",
    "InvalidOptionError",
    "OutputFormat",
    "OutputPathError",
    "Preset",
    "ResolvedOptions",
    "VideoToGifError",
    "convert_video_to_gif",
]
