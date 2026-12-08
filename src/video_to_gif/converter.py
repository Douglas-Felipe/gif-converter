"""Orquestração da conversão de vídeo para GIF."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
from typing import Callable, Sequence

from video_to_gif.errors import (
    ConversionFailedError,
    InputVideoNotFoundError,
    OutputPathError,
)
from video_to_gif.ffmpeg import (
    build_ffmpeg_command,
    resolve_ffmpeg_executable,
    run_ffmpeg,
)
from video_to_gif.options import (
    ConversionOptions,
    ResolvedOptions,
    resolve_options,
    resolve_output_path,
)


@dataclass(frozen=True)
class ConversionResult:
    """Resultado detalhado de uma conversão concluída."""

    input_path: Path
    output_path: Path
    size_bytes: int
    options: ResolvedOptions
    command: tuple[str, ...]


def _cleanup_new_file(path: Path, existed_before: bool) -> None:
    if not existed_before and path.is_file():
        path.unlink(missing_ok=True)


def convert_video_to_gif(
    input_path: str | Path,
    output_path: str | Path | None = None,
    options: ConversionOptions | None = None,
    *,
    ffmpeg_path: str | Path | None = None,
    runner: Callable[[Sequence[str]], subprocess.CompletedProcess[str]] = run_ffmpeg,
) -> ConversionResult:
    """Converte um arquivo de vídeo em GIF ou WebP animado via FFmpeg."""
    explicit_out = Path(output_path) if output_path is not None else None
    resolved = resolve_options(options, output_path=explicit_out)

    in_path = Path(input_path)
    if not in_path.exists() or not in_path.is_file():
        raise InputVideoNotFoundError(
            f"Vídeo de entrada não encontrado ou não é um arquivo: {in_path}"
        )

    target_output = resolve_output_path(in_path, explicit_out, resolved.output_format)

    if target_output.exists() and target_output.is_dir():
        raise OutputPathError(
            f"O caminho de saída é um diretório existente: {target_output}"
        )

    if in_path.resolve() == target_output.resolve():
        raise OutputPathError(
            "O caminho de saída não pode ser igual ao arquivo de entrada."
        )

    existed_before = target_output.exists()
    if existed_before and not resolved.overwrite:
        raise OutputPathError(
            f"O arquivo de saída já existe: {target_output}. Use --overwrite (-y) para sobrescrever."
        )

    target_output.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg_exe = resolve_ffmpeg_executable(ffmpeg_path)
    command = build_ffmpeg_command(ffmpeg_exe, in_path, target_output, resolved)
    completed = runner(command)

    if completed.returncode != 0:
        _cleanup_new_file(target_output, existed_before)
        stderr_msg = completed.stderr.strip()
        detail = f": {stderr_msg}" if stderr_msg else ""
        raise ConversionFailedError(
            f"Falha ao converter vídeo com FFmpeg (código {completed.returncode}){detail}",
            returncode=completed.returncode,
            stderr=stderr_msg,
        )

    if not target_output.is_file() or target_output.stat().st_size == 0:
        _cleanup_new_file(target_output, existed_before)
        fmt_label = resolved.output_format.value.upper()
        raise ConversionFailedError(
            f"O FFmpeg finalizou sem gerar um arquivo {fmt_label} válido em: {target_output}",
            returncode=completed.returncode,
            stderr=completed.stderr.strip(),
        )

    return ConversionResult(
        input_path=in_path,
        output_path=target_output,
        size_bytes=target_output.stat().st_size,
        options=resolved,
        command=tuple(command),
    )
