"""Testes unitários para a interface Web FastAPI e seus helpers."""

from __future__ import annotations

from pathlib import Path
import io
import sys
import threading
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
import pytest

from video_to_gif.converter import ConversionResult
from video_to_gif.errors import (
    ConversionFailedError,
    FFmpegNotFoundError,
    InvalidOptionError,
)
from video_to_gif.options import ConversionOptions, OutputFormat, resolve_options
from video_to_gif.web import (
    _sanitize_input_extension,
    build_web_conversion_options,
    build_web_parser,
    count_animation_frames,
    create_app,
    parse_optional_float,
    parse_optional_int,
    run_web_server,
    sanitize_download_stem,
    web_entrypoint,
)


def _make_animated_image_bytes(fmt: str, frames: int) -> bytes:
    buf = io.BytesIO()
    imgs = [Image.new("RGB", (8, 8), (i * 40 % 255, 50, 100)) for i in range(frames)]
    if frames == 1:
        imgs[0].save(buf, format=fmt)
    else:
        imgs[0].save(
            buf,
            format=fmt,
            save_all=True,
            append_images=imgs[1:],
            duration=100,
            loop=0,
        )
    return buf.getvalue()


class TestCountAnimationFrames:
    def test_empty_and_invalid_payloads_return_none(self) -> None:
        assert count_animation_frames(b"") is None
        assert count_animation_frames(b"not an image") is None

    def test_single_and_animated_frames(self) -> None:
        assert count_animation_frames(_make_animated_image_bytes("GIF", 1)) == 1
        assert count_animation_frames(_make_animated_image_bytes("GIF", 4)) == 4
        assert count_animation_frames(_make_animated_image_bytes("WEBP", 3)) == 3


class TestSanitizeDownloadStem:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("meu_video.mp4", "meu_video"),
            ("meu   vídeo final.mov", "meu_v_deo_final"),
            ("../../evil.mp4", "evil"),
            (r"C:\Users\dougl\..\clip-01.mkv", "clip-01"),
            ("...", "video"),
            ("   ", "video"),
            ("", "video"),
            (None, "video"),
        ],
    )
    def test_sanitize_download_stem(self, raw: str | None, expected: str) -> None:
        assert sanitize_download_stem(raw) == expected

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, ".mp4"),
            ("", ".mp4"),
            ("clip", ".mp4"),
            ("clip.MOV", ".mov"),
            ("clip.weird ext", ".mp4"),
            ("clip.abcdefghijk", ".mp4"),
        ],
    )
    def test_sanitize_input_extension(self, raw: str | None, expected: str) -> None:
        assert _sanitize_input_extension(raw) == expected


class TestOptionalFormParsers:
    @pytest.mark.parametrize("raw", [None, "", "   "])
    def test_parse_optional_int_empty_returns_none(self, raw: str | None) -> None:
        assert parse_optional_int(raw, "width") is None

    def test_parse_optional_int_valid(self) -> None:
        assert parse_optional_int(" 640 ", "width") == 640

    def test_parse_optional_int_invalid(self) -> None:
        with pytest.raises(
            InvalidOptionError,
            match=r"^width deve ser um número inteiro válido\.$",
        ):
            parse_optional_int("abc", "width")

    @pytest.mark.parametrize("raw", [None, "", "   "])
    def test_parse_optional_float_empty_returns_none(self, raw: str | None) -> None:
        assert parse_optional_float(raw, "fps") is None

    def test_parse_optional_float_valid(self) -> None:
        assert parse_optional_float(" 12.5 ", "fps") == 12.5

    def test_parse_optional_float_invalid(self) -> None:
        with pytest.raises(
            InvalidOptionError,
            match=r"^fps deve ser um número válido\.$",
        ):
            parse_optional_float("xyz", "fps")


class TestBuildWebConversionOptions:
    def test_defaults_with_empty_optional_fields(self) -> None:
        opts = build_web_conversion_options(
            output_format=" ",
            preset="medium",
            fps="",
            width=None,
            height=" ",
            start="",
            end=None,
            loop="",
            diff_mode="rectangle",
            quality="",
        )
        assert opts == ConversionOptions(
            preset="medium",
            output_format=None,
            fps=None,
            width=None,
            height=None,
            start=None,
            end=None,
            loop=0,
            overwrite=True,
            diff_mode="rectangle",
            quality=None,
        )

    def test_all_custom_fields_parsed(self) -> None:
        opts = build_web_conversion_options(
            output_format=" webp ",
            preset="high",
            fps="24.5",
            width="320",
            height="240",
            start=" 00:01 ",
            end=" 00:05 ",
            loop="-1",
            diff_mode="none",
            quality="85",
        )
        assert opts == ConversionOptions(
            preset="high",
            output_format="webp",
            fps=24.5,
            width=320,
            height=240,
            start="00:01",
            end="00:05",
            loop=-1,
            overwrite=True,
            diff_mode="none",
            quality=85,
        )

    @pytest.mark.parametrize(
        ("kwargs", "expected_msg"),
        [
            ({"loop": "abc"}, "loop deve ser um número inteiro válido."),
            ({"fps": "abc"}, "fps deve ser um número válido."),
            ({"width": "abc"}, "width deve ser um número inteiro válido."),
            ({"height": "abc"}, "height deve ser um número inteiro válido."),
            ({"quality": "abc"}, "quality deve ser um número inteiro válido."),
        ],
    )
    def test_invalid_numeric_fields_report_field_name(
        self, kwargs: dict[str, str], expected_msg: str
    ) -> None:
        base: dict[str, str | None] = {
            "output_format": None,
            "preset": "medium",
            "fps": None,
            "width": None,
            "height": None,
            "start": None,
            "end": None,
            "loop": "0",
            "diff_mode": "rectangle",
            "quality": None,
        }
        base.update(kwargs)
        with pytest.raises(InvalidOptionError, match=expected_msg):
            build_web_conversion_options(**base)  # type: ignore[arg-type]


class TestWebRoutes:
    def test_index_returns_html_with_controls(self) -> None:
        app = create_app()
        assert app.title == "video-to-gif Web"
        client = TestClient(app)
        response = client.get("/")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        body = response.text
        assert "dropzone" in body
        assert 'data-format="gif"' in body
        assert 'data-format="webp"' in body
        assert "diff_mode" in body
        assert "quality" in body
        assert "frame-estimate" in body
        assert "stat-frames" in body

    def test_health_endpoint(self) -> None:
        client = TestClient(create_app())
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    def test_convert_gif_happy_path(self) -> None:
        captured: dict[str, object] = {}

        def _fake_converter(
            input_path: Path, output_path: Path, options: ConversionOptions
        ) -> ConversionResult:
            captured["input_suffix"] = input_path.suffix
            captured["output_name"] = output_path.name
            captured["options"] = options
            output_path.write_bytes(b"GIF89a_payload")
            return ConversionResult(
                input_path=input_path,
                output_path=output_path,
                size_bytes=len(b"GIF89a_payload"),
                options=resolve_options(options, output_path=output_path),
                command=("ffmpeg",),
            )

        client = TestClient(create_app(converter=_fake_converter))
        response = client.post(
            "/api/convert",
            files={"file": ("../../demo clip.MP4", b"video-bytes", "video/mp4")},
            data={"output_format": "gif", "preset": "low", "diff_mode": "none"},
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "image/gif"
        assert response.headers["content-disposition"] == 'attachment; filename="demo_clip.gif"'
        assert response.headers["x-original-size-bytes"] == str(len(b"video-bytes"))
        assert response.headers["x-converted-size-bytes"] == str(len(b"GIF89a_payload"))
        assert response.headers["x-output-format"] == "gif"
        assert response.headers["x-output-filename"] == "demo_clip.gif"
        assert "x-frame-count" not in response.headers
        assert response.content == b"GIF89a_payload"
        assert captured["input_suffix"] == ".mp4"
        assert captured["output_name"] == "demo_clip.gif"

    def test_convert_sets_x_frame_count_when_valid_animation(self) -> None:
        gif_bytes = _make_animated_image_bytes("GIF", 3)

        def _gif_converter(
            input_path: Path, output_path: Path, options: ConversionOptions
        ) -> ConversionResult:
            output_path.write_bytes(gif_bytes)
            return ConversionResult(
                input_path=input_path,
                output_path=output_path,
                size_bytes=len(gif_bytes),
                options=resolve_options(options, output_path=output_path),
                command=("ffmpeg",),
            )

        client = TestClient(create_app(converter=_gif_converter))
        response = client.post(
            "/api/convert",
            files={"file": ("clip.mp4", b"video-bytes", "video/mp4")},
        )
        assert response.status_code == 200
        assert response.headers["x-frame-count"] == "3"

    def test_convert_webp_and_invalid_extension_fallback(self) -> None:
        captured: dict[str, object] = {}

        def _fake_converter(
            input_path: Path, output_path: Path, options: ConversionOptions
        ) -> ConversionResult:
            captured["input_suffix"] = input_path.suffix
            output_path.write_bytes(b"RIFFWEBP")
            return ConversionResult(
                input_path=input_path,
                output_path=output_path,
                size_bytes=8,
                options=resolve_options(options, output_path=output_path),
                command=("ffmpeg",),
            )

        client = TestClient(create_app(converter=_fake_converter))
        response = client.post(
            "/api/convert",
            files={"file": ("clip.weird ext", b"video-bytes", "application/octet-stream")},
            data={"output_format": "webp", "quality": "80"},
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "image/webp"
        assert response.headers["x-output-format"] == "webp"
        assert response.headers["x-output-filename"] == "clip.webp"
        assert captured["input_suffix"] == ".mp4"

    def test_convert_empty_file_returns_400(self) -> None:
        client = TestClient(create_app())
        response = client.post(
            "/api/convert",
            files={"file": ("empty.mp4", b"", "video/mp4")},
        )
        assert response.status_code == 400
        assert response.json()["detail"] == "O arquivo enviado está vazio."

    def test_convert_oversized_file_returns_413(self) -> None:
        client = TestClient(create_app(max_upload_bytes=1024 * 1024))
        response = client.post(
            "/api/convert",
            files={"file": ("big.mp4", b"x" * (1024 * 1024 + 1), "video/mp4")},
        )
        assert response.status_code == 413
        assert response.json()["detail"] == "Arquivo excede o limite máximo de 1 MB."

    @pytest.mark.parametrize(
        "data",
        [
            {"fps": "abc"},
            {"output_format": "mp4"},
        ],
    )
    def test_convert_invalid_form_returns_400(self, data: dict[str, str]) -> None:
        client = TestClient(create_app())
        response = client.post(
            "/api/convert",
            files={"file": ("clip.mp4", b"abc", "video/mp4")},
            data=data,
        )
        assert response.status_code == 400

    @pytest.mark.parametrize(
        ("exc", "expected_status"),
        [
            (InvalidOptionError("opção inválida"), 400),
            (ConversionFailedError("erro ffmpeg", returncode=1), 422),
            (FFmpegNotFoundError("sem ffmpeg"), 500),
        ],
    )
    def test_convert_domain_errors_mapped_to_http_status(
        self, exc: Exception, expected_status: int
    ) -> None:
        def _failing_converter(*args: object) -> ConversionResult:
            raise exc

        client = TestClient(create_app(converter=_failing_converter))
        response = client.post(
            "/api/convert",
            files={"file": ("clip.mp4", b"abc", "video/mp4")},
        )
        assert response.status_code == expected_status
        assert response.json()["detail"] == str(exc)


class TestWebServerLauncher:
    def test_build_web_parser_defaults_and_help(self) -> None:
        parser = build_web_parser()
        assert parser.prog == "video-to-gif-web"
        assert (
            parser.description
            == "Inicia a interface Web local para conversão de vídeos em GIF ou WebP."
        )
        help_text = parser.format_help()
        assert "127.0.0.1" in help_text
        assert "8000" in help_text
        assert "--no-browser" in help_text
        ns = parser.parse_args([])
        assert ns.host == "127.0.0.1"
        assert ns.port == 8000
        assert ns.no_browser is False

    def test_run_web_server_reads_sys_argv_when_none(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            sys, "argv", ["video-to-gif-web", "--port", "9123", "--no-browser"]
        )
        recorded: dict[str, object] = {}

        def _fake_runner(app: object, *, host: str, port: int) -> None:
            recorded["app"] = app
            recorded["host"] = host
            recorded["port"] = port

        code = run_web_server(server_runner=_fake_runner)
        assert code == 0
        assert isinstance(recorded["app"], FastAPI)
        assert recorded["host"] == "127.0.0.1"
        assert recorded["port"] == 9123

    def test_run_web_server_no_browser(self) -> None:
        recorded: dict[str, object] = {}

        def _fake_runner(app: object, *, host: str, port: int) -> None:
            recorded["app"] = app
            recorded["host"] = host
            recorded["port"] = port

        opened: list[str] = []
        code = run_web_server(
            ["--host", "127.0.0.1", "--port", "9001", "--no-browser"],
            server_runner=_fake_runner,
            browser_opener=opened.append,
        )
        assert code == 0
        assert isinstance(recorded["app"], FastAPI)
        assert recorded["host"] == "127.0.0.1"
        assert recorded["port"] == 9001
        assert opened == []

    @pytest.mark.parametrize(
        ("bind_host", "expected_browser_host"),
        [("0.0.0.0", "127.0.0.1"), ("localhost", "localhost")],
    )
    def test_run_web_server_opens_browser_and_cancels_timer(
        self,
        monkeypatch: pytest.MonkeyPatch,
        bind_host: str,
        expected_browser_host: str,
    ) -> None:
        timer_events: dict[str, object] = {}

        class _FakeTimer:
            def __init__(
                self, interval: float, function: object, args: tuple[str, ...]
            ) -> None:
                timer_events["interval"] = interval
                timer_events["function"] = function
                timer_events["args"] = args
                self.daemon = False
                timer_events["instance"] = self

            def start(self) -> None:
                timer_events["started"] = True

            def cancel(self) -> None:
                timer_events["cancelled"] = True

        monkeypatch.setattr(threading, "Timer", _FakeTimer)

        def _fake_runner(app: object, *, host: str, port: int) -> None:
            timer_events["app"] = app
            timer_events["runner_host"] = host
            timer_events["runner_port"] = port

        opened: list[str] = []
        opener = opened.append
        code = run_web_server(
            ["--host", bind_host, "--port", "8080"],
            server_runner=_fake_runner,
            browser_opener=opener,
        )

        assert code == 0
        assert isinstance(timer_events["app"], FastAPI)
        assert timer_events["interval"] == 0.8
        assert timer_events["function"] is opener
        assert timer_events["args"] == (f"http://{expected_browser_host}:8080",)
        assert timer_events["instance"].daemon is True  # type: ignore[union-attr]
        assert timer_events["started"] is True
        assert timer_events["cancelled"] is True
        assert timer_events["runner_host"] == bind_host
        assert timer_events["runner_port"] == 8080

    def test_web_entrypoint_exits_with_code(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("video_to_gif.web.run_web_server", lambda: 0)
        with pytest.raises(SystemExit) as exc_info:
            web_entrypoint()
        assert exc_info.value.code == 0
