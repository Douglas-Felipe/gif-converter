"""Testes End-to-End (E2E) com servidor uvicorn real e cliente HTTP."""

from __future__ import annotations

import io
from pathlib import Path
import socket
import subprocess
import threading
import time
import httpx
from PIL import Image
import uvicorn

from video_to_gif.ffmpeg import resolve_ffmpeg_executable
from video_to_gif.web import create_app


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _build_mp4_bytes(tmp_path: Path) -> bytes:
    target = tmp_path / "e2e_video.mp4"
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
        "testsrc=duration=1:size=320x240:rate=24",
        "-pix_fmt",
        "yuv420p",
        str(target),
    ]
    completed = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr
    return target.read_bytes()


class TestWebE2E:
    def test_real_uvicorn_server_ui_and_conversions(self, tmp_path: Path) -> None:
        mp4_bytes = _build_mp4_bytes(tmp_path)
        port = _find_free_port()
        config = uvicorn.Config(
            create_app(),
            host="127.0.0.1",
            port=port,
            log_level="error",
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()

        base_url = f"http://127.0.0.1:{port}"
        try:
            with httpx.Client(
                base_url=base_url, timeout=15.0, trust_env=False
            ) as client:
                # 1. Aguarda servidor subir
                healthy = False
                for _ in range(50):
                    try:
                        res = client.get("/api/health")
                        if res.status_code == 200:
                            healthy = True
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.1)
                assert healthy, "Servidor uvicorn não respondeu a tempo"

                # 2. Carrega página HTML inicial
                html_res = client.get("/")
                assert html_res.status_code == 200
                assert "video-to-gif" in html_res.text

                # 3. Converte para WebP mantendo resolução original
                webp_res = client.post(
                    "/api/convert",
                    files={"file": ("e2e.mp4", mp4_bytes, "video/mp4")},
                    data={"output_format": "webp", "quality": "75"},
                )
                assert webp_res.status_code == 200
                with Image.open(io.BytesIO(webp_res.content)) as img:
                    assert img.format == "WEBP"
                    assert img.is_animated is True
                    assert img.size == (320, 240)
                    assert int(webp_res.headers["x-frame-count"]) == img.n_frames

                # 4. Converte para GIF com diff_mode=rectangle
                gif_res = client.post(
                    "/api/convert",
                    files={"file": ("e2e.mp4", mp4_bytes, "video/mp4")},
                    data={"output_format": "gif", "diff_mode": "rectangle"},
                )
                assert gif_res.status_code == 200
                with Image.open(io.BytesIO(gif_res.content)) as img:
                    assert img.format == "GIF"
                    assert img.is_animated is True
                    assert img.size == (320, 240)
                    assert int(gif_res.headers["x-frame-count"]) == img.n_frames
        finally:
            server.should_exit = True
            thread.join(timeout=5.0)
