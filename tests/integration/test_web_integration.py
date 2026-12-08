"""Testes de integração da API FastAPI com conversão real via FFmpeg."""

from __future__ import annotations

import io
from pathlib import Path
import subprocess
from fastapi.testclient import TestClient
from PIL import Image

from video_to_gif.ffmpeg import resolve_ffmpeg_executable
from video_to_gif.web import create_app


def _build_mp4_bytes(tmp_path: Path, duration: int = 2) -> bytes:
    target = tmp_path / "sample.mp4"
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
        f"testsrc=duration={duration}:size=320x240:rate=24",
        "-pix_fmt",
        "yuv420p",
        str(target),
    ]
    completed = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr
    return target.read_bytes()


class TestWebIntegration:
    def test_upload_and_convert_to_gif_defaults(self, tmp_path: Path) -> None:
        mp4_bytes = _build_mp4_bytes(tmp_path, duration=1)
        client = TestClient(create_app())

        response = client.post(
            "/api/convert",
            files={"file": ("sample.mp4", mp4_bytes, "video/mp4")},
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "image/gif"
        assert int(response.headers["x-original-size-bytes"]) == len(mp4_bytes)
        assert int(response.headers["x-converted-size-bytes"]) == len(response.content)

        with Image.open(io.BytesIO(response.content)) as img:
            assert img.format == "GIF"
            assert img.is_animated is True
            assert img.n_frames >= 2
            assert img.size == (320, 240)
            assert int(response.headers["x-frame-count"]) == img.n_frames

    def test_upload_and_convert_to_webp_with_options(self, tmp_path: Path) -> None:
        mp4_bytes = _build_mp4_bytes(tmp_path, duration=2)
        client = TestClient(create_app())

        response = client.post(
            "/api/convert",
            files={"file": ("sample.mp4", mp4_bytes, "video/mp4")},
            data={
                "output_format": "webp",
                "quality": "70",
                "width": "160",
                "start": "0.2",
                "end": "1.2",
                "loop": "-1",
            },
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "image/webp"
        assert response.headers["x-output-filename"] == "sample.webp"

        with Image.open(io.BytesIO(response.content)) as img:
            assert img.format == "WEBP"
            assert img.is_animated is True
            assert img.n_frames >= 2
            assert img.size == (160, 120)
            assert img.info.get("loop") == 1
            assert int(response.headers["x-frame-count"]) == img.n_frames

    def test_corrupt_video_returns_422(self) -> None:
        client = TestClient(create_app())
        response = client.post(
            "/api/convert",
            files={"file": ("broken.mp4", b"not a real video", "video/mp4")},
        )
        assert response.status_code == 422
        assert "Falha ao converter vídeo" in response.json()["detail"]
