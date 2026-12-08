"""Construção de filtros/comandos FFmpeg e execução do processo."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from typing import Sequence

from video_to_gif.errors import FFmpegNotFoundError
from video_to_gif.options import OutputFormat, ResolvedOptions


def format_number(value: float) -> str:
    """Formata um número decimal sem zeros finais desnecessários."""
    formatted = f"{value:.6f}".rstrip("0").rstrip(".")
    if formatted in ("", "-0"):
        return "0"
    return formatted


def build_video_filter_chain(options: ResolvedOptions) -> str:
    """Monta a cadeia base de filtros de vídeo (FPS e redimensionamento opcional)."""
    chain_parts = [f"fps={format_number(options.fps)}"]
    if options.width is not None or options.height is not None:
        width_arg = str(options.width) if options.width is not None else "-1"
        height_arg = str(options.height) if options.height is not None else "-1"
        chain_parts.append(f"scale={width_arg}:{height_arg}:flags=lanczos")
    return ",".join(chain_parts)


def build_filter_complex(options: ResolvedOptions) -> str:
    """Monta o filter_complex de 2 passos (palettegen + paletteuse) para o FFmpeg."""
    chain = build_video_filter_chain(options)
    return (
        f"[0:v] {chain},split [a][b]; "
        f"[a] palettegen=max_colors={options.max_colors}:stats_mode={options.stats_mode} [p]; "
        f"[b][p] paletteuse=dither={options.dither}:diff_mode={options.diff_mode.value}"
    )


def build_ffmpeg_command(
    ffmpeg_exe: str,
    input_path: Path,
    output_path: Path,
    options: ResolvedOptions,
) -> list[str]:
    """Constrói a lista completa de argumentos para invocação do FFmpeg."""
    command = [
        ffmpeg_exe,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y" if options.overwrite else "-n",
    ]

    if options.start_seconds is not None and options.start_seconds > 0.0:
        command.extend(["-ss", format_number(options.start_seconds)])

    command.extend(["-i", str(input_path)])

    if options.duration_seconds is not None:
        command.extend(["-t", format_number(options.duration_seconds)])

    if options.output_format is OutputFormat.WEBP:
        webp_loop = 1 if options.loop == -1 else options.loop
        command.extend(
            [
                "-an",
                "-vf",
                build_video_filter_chain(options),
                "-c:v",
                "libwebp_anim",
                "-lossless",
                "0",
                "-quality",
                str(options.webp_quality),
                "-compression_level",
                str(options.webp_compression_level),
                "-loop",
                str(webp_loop),
                str(output_path),
            ]
        )
        return command

    command.extend(
        [
            "-filter_complex",
            build_filter_complex(options),
            "-loop",
            str(options.loop),
            str(output_path),
        ]
    )
    return command


def resolve_ffmpeg_executable(ffmpeg_path: str | Path | None = None) -> str:
    """Localiza um executável válido do FFmpeg (explícito, imageio-ffmpeg ou PATH)."""
    if ffmpeg_path is not None:
        candidate_str = str(ffmpeg_path)
        candidate_path = Path(ffmpeg_path)
        if candidate_path.is_file():
            return str(candidate_path)
        which_path = shutil.which(candidate_str)
        if which_path is not None:
            return which_path
        raise FFmpegNotFoundError(
            f"Executável do FFmpeg não encontrado em: {candidate_str}"
        )

    try:
        import imageio_ffmpeg

        bundled_exe = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled_exe and Path(bundled_exe).is_file():
            return bundled_exe
    except Exception:
        pass

    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg is not None:
        return system_ffmpeg

    raise FFmpegNotFoundError(
        "Nenhum executável do FFmpeg encontrado (imageio-ffmpeg ou PATH)."
    )


def run_ffmpeg(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Executa o comando FFmpeg capturando stdout e stderr."""
    return subprocess.run(
        list(command),
        capture_output=True,
        text=True,
        check=False,
    )
