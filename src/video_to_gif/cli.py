"""Interface de linha de comando (CLI) para o conversor de vídeo para GIF."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Callable, Sequence, TextIO

from video_to_gif.converter import ConversionResult, convert_video_to_gif
from video_to_gif.errors import VideoToGifError
from video_to_gif.options import ConversionOptions, DiffMode, OutputFormat, Preset


def format_size(size_bytes: int) -> str:
    """Formata um tamanho em bytes para B, KB ou MB."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.2f} MB"


def build_parser() -> argparse.ArgumentParser:
    """Cria o parser de argumentos da CLI."""
    parser = argparse.ArgumentParser(
        prog="video-to-gif",
        description="Converte um vídeo em GIF (com paleta em 2 passos) ou WebP animado via FFmpeg.",
    )
    parser.add_argument(
        "input",
        type=Path,
        help="Caminho do arquivo de vídeo de entrada.",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Caminho do arquivo de saída (padrão: mesmo nome com extensão .gif ou .webp).",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=[fmt.value for fmt in OutputFormat],
        default=None,
        help="Formato de saída (gif ou webp). Se omitido, detecta por -o (.webp) ou usa gif.",
    )
    parser.add_argument(
        "--preset",
        choices=[preset.value for preset in Preset],
        default=Preset.MEDIUM.value,
        help="Preset de qualidade e tamanho (low, medium, high). Padrão: medium.",
    )
    parser.add_argument(
        "--diff-mode",
        choices=[mode.value for mode in DiffMode],
        default=DiffMode.RECTANGLE.value,
        help="Modo de diferença entre quadros no GIF (rectangle reduz tamanho; none desativa). Padrão: rectangle.",
    )
    parser.add_argument(
        "--quality",
        type=int,
        default=None,
        help="Qualidade para saída WebP (0 a 100; padrão definido pelo preset).",
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=None,
        help="Taxa de quadros por segundo (entre 0 e 60).",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=None,
        help="Largura do GIF em pixels (mantém proporção se --height não for informada; se omitido com --height, usa o tamanho original do vídeo).",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=None,
        help="Altura do GIF em pixels (mantém proporção se --width não for informada; se omitido com --width, usa o tamanho original do vídeo).",
    )
    parser.add_argument(
        "--start",
        type=str,
        default=None,
        help="Tempo inicial do recorte (SS, MM:SS ou HH:MM:SS).",
    )
    parser.add_argument(
        "--end",
        type=str,
        default=None,
        help="Tempo final do recorte (SS, MM:SS ou HH:MM:SS).",
    )
    parser.add_argument(
        "--loop",
        type=int,
        default=0,
        help="Quantidade de repetições (0 = infinito, -1 = sem loop). Padrão: 0.",
    )
    parser.add_argument(
        "-y",
        "--overwrite",
        action="store_true",
        help="Sobrescreve o arquivo de saída caso já exista.",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    converter: Callable[..., ConversionResult] = convert_video_to_gif,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Ponto de entrada principal da CLI, retornando o código de saída."""
    out_stream = stdout if stdout is not None else sys.stdout
    err_stream = stderr if stderr is not None else sys.stderr

    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    options = ConversionOptions(
        preset=args.preset,
        output_format=args.format,
        fps=args.fps,
        width=args.width,
        height=args.height,
        start=args.start,
        end=args.end,
        loop=args.loop,
        overwrite=args.overwrite,
        diff_mode=args.diff_mode,
        quality=args.quality,
    )

    try:
        result = converter(args.input, args.output, options)
    except VideoToGifError as exc:
        print(f"Erro: {exc}", file=err_stream)
        return 1

    fmt_label = result.options.output_format.value.upper()
    print(
        f"{fmt_label} gerado com sucesso: {result.output_path} ({format_size(result.size_bytes)})",
        file=out_stream,
    )
    return 0


def cli_entrypoint() -> None:
    """Wrapper para script de entrada instalado."""
    raise SystemExit(main())
