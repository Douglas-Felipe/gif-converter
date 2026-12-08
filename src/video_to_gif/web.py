"""Interface Web local (FastAPI) para conversão de vídeo para GIF ou WebP."""

from __future__ import annotations

import argparse
import io
from pathlib import Path
import re
import tempfile
import threading
from typing import Any, Callable, Sequence
import webbrowser

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, Response
from PIL import Image
import uvicorn

from video_to_gif.converter import ConversionResult, convert_video_to_gif
from video_to_gif.errors import (
    ConversionFailedError,
    InvalidOptionError,
    VideoToGifError,
)
from video_to_gif.options import (
    ConversionOptions,
    OutputFormat,
    resolve_output_format,
)

DEFAULT_MAX_UPLOAD_BYTES = 500 * 1024 * 1024
UPLOAD_CHUNK_SIZE = 1024 * 1024
STATIC_INDEX_PATH = Path(__file__).parent / "static" / "index.html"
MEDIA_TYPES = {
    OutputFormat.GIF: "image/gif",
    OutputFormat.WEBP: "image/webp",
}


def count_animation_frames(payload: bytes) -> int | None:
    """Conta a quantidade exata de frames de um GIF ou WebP animado em memória."""
    if not payload:
        return None
    try:
        with Image.open(io.BytesIO(payload)) as img:
            return int(getattr(img, "n_frames", 1))
    except (OSError, ValueError):
        return None


def sanitize_download_stem(filename: str | None) -> str:
    """Normaliza o nome base do arquivo enviado para uso seguro em downloads."""
    if not filename or not filename.strip():
        return "video"
    basename = Path(filename.replace("\\", "/")).name
    stem = Path(basename).stem
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", stem)
    cleaned = re.sub(r"_+", "_", cleaned).strip("._-")
    return cleaned or "video"


def _sanitize_input_extension(filename: str | None) -> str:
    if not filename:
        return ".mp4"
    basename = Path(filename.replace("\\", "/")).name
    suffix = Path(basename).suffix.lower()
    if re.fullmatch(r"\.[a-z0-9]{1,10}", suffix):
        return suffix
    return ".mp4"


def _normalize_optional_text(raw: str | None) -> str | None:
    if raw is None:
        return None
    stripped = raw.strip()
    return stripped if stripped else None


def parse_optional_int(raw: str | None, field_name: str) -> int | None:
    """Converte texto opcional de formulário em inteiro ou ``None``."""
    normalized = _normalize_optional_text(raw)
    if normalized is None:
        return None
    try:
        return int(normalized)
    except ValueError as exc:
        raise InvalidOptionError(
            f"{field_name} deve ser um número inteiro válido."
        ) from exc


def parse_optional_float(raw: str | None, field_name: str) -> float | None:
    """Converte texto opcional de formulário em float ou ``None``."""
    normalized = _normalize_optional_text(raw)
    if normalized is None:
        return None
    try:
        return float(normalized)
    except ValueError as exc:
        raise InvalidOptionError(f"{field_name} deve ser um número válido.") from exc


def build_web_conversion_options(
    *,
    output_format: str | None,
    preset: str,
    fps: str | None,
    width: str | None,
    height: str | None,
    start: str | None,
    end: str | None,
    loop: str | None,
    diff_mode: str,
    quality: str | None,
) -> ConversionOptions:
    """Constrói ``ConversionOptions`` a partir dos campos recebidos via formulário Web."""
    parsed_loop = parse_optional_int(loop, "loop")
    return ConversionOptions(
        preset=preset,
        output_format=_normalize_optional_text(output_format),
        fps=parse_optional_float(fps, "fps"),
        width=parse_optional_int(width, "width"),
        height=parse_optional_int(height, "height"),
        start=_normalize_optional_text(start),
        end=_normalize_optional_text(end),
        loop=parsed_loop if parsed_loop is not None else 0,
        overwrite=True,
        diff_mode=diff_mode,
        quality=parse_optional_int(quality, "quality"),
    )


def create_app(
    *,
    converter: Callable[..., ConversionResult] = convert_video_to_gif,
    max_upload_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
) -> FastAPI:
    """Cria e configura a aplicação FastAPI para conversão de vídeos."""
    app = FastAPI(title="video-to-gif Web")

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(STATIC_INDEX_PATH.read_text(encoding="utf-8"))

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/convert")
    async def convert(
        file: UploadFile = File(...),
        output_format: str | None = Form(None),
        preset: str = Form("medium"),
        fps: str | None = Form(None),
        width: str | None = Form(None),
        height: str | None = Form(None),
        start: str | None = Form(None),
        end: str | None = Form(None),
        loop: str | None = Form("0"),
        diff_mode: str = Form("rectangle"),
        quality: str | None = Form(None),
    ) -> Response:
        try:
            options = build_web_conversion_options(
                output_format=output_format,
                preset=preset,
                fps=fps,
                width=width,
                height=height,
                start=start,
                end=end,
                loop=loop,
                diff_mode=diff_mode,
                quality=quality,
            )
            target_format = resolve_output_format(options.output_format)
        except InvalidOptionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        download_stem = sanitize_download_stem(file.filename)
        download_name = f"{download_stem}.{target_format.value}"
        input_ext = _sanitize_input_extension(file.filename)

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            input_path = tmp_root / f"input{input_ext}"
            output_path = tmp_root / download_name

            total_bytes = 0
            with input_path.open("wb") as buffer:
                while True:
                    chunk = await file.read(UPLOAD_CHUNK_SIZE)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_upload_bytes:
                        limit_mb = max_upload_bytes // (1024 * 1024)
                        raise HTTPException(
                            status_code=413,
                            detail=f"Arquivo excede o limite máximo de {limit_mb} MB.",
                        )
                    buffer.write(chunk)

            if total_bytes == 0:
                raise HTTPException(
                    status_code=400,
                    detail="O arquivo enviado está vazio.",
                )

            try:
                result = await run_in_threadpool(
                    converter, input_path, output_path, options
                )
            except InvalidOptionError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            except ConversionFailedError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            except VideoToGifError as exc:
                raise HTTPException(status_code=500, detail=str(exc)) from exc

            payload = result.output_path.read_bytes()

        frame_count = count_animation_frames(payload)
        response_headers = {
            "Content-Disposition": f'attachment; filename="{download_name}"',
            "X-Original-Size-Bytes": str(total_bytes),
            "X-Converted-Size-Bytes": str(result.size_bytes),
            "X-Output-Format": result.options.output_format.value,
            "X-Output-Filename": download_name,
        }
        if frame_count is not None:
            response_headers["X-Frame-Count"] = str(frame_count)

        return Response(
            content=payload,
            media_type=MEDIA_TYPES[result.options.output_format],
            headers=response_headers,
        )

    return app


def build_web_parser() -> argparse.ArgumentParser:
    """Cria o parser de argumentos da CLI do servidor Web."""
    parser = argparse.ArgumentParser(
        prog="video-to-gif-web",
        description="Inicia a interface Web local para conversão de vídeos em GIF ou WebP.",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Endereço de bind do servidor (padrão: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Porta HTTP do servidor (padrão: 8000).",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Não abre o navegador automaticamente ao iniciar.",
    )
    return parser


def run_web_server(
    argv: Sequence[str] | None = None,
    *,
    server_runner: Callable[..., Any] = uvicorn.run,
    browser_opener: Callable[[str], Any] = webbrowser.open,
) -> int:
    """Inicia o servidor Web local e opcionalmente abre o navegador."""
    parser = build_web_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    open_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    url = f"http://{open_host}:{args.port}"

    timer: threading.Timer | None = None
    if not args.no_browser:
        timer = threading.Timer(0.8, browser_opener, args=(url,))
        timer.daemon = True
        timer.start()

    try:
        server_runner(create_app(), host=args.host, port=args.port)
    finally:
        if timer is not None:
            timer.cancel()

    return 0


def web_entrypoint() -> None:
    """Wrapper para script de entrada instalado."""
    raise SystemExit(run_web_server())


if __name__ == "__main__":  # pragma: no cover
    web_entrypoint()
