"""Exceções de domínio para conversão de vídeo para GIF."""

from __future__ import annotations


class VideoToGifError(Exception):
    """Exceção base para erros do conversor de vídeo para GIF."""


class InvalidOptionError(VideoToGifError):
    """Erro de validação nas opções de conversão informadas."""


class InputVideoNotFoundError(VideoToGifError):
    """Erro lançado quando o vídeo de entrada não existe ou não é um arquivo."""


class OutputPathError(VideoToGifError):
    """Erro relacionado ao caminho do arquivo GIF de saída."""


class FFmpegNotFoundError(VideoToGifError):
    """Erro lançado quando nenhum executável válido do FFmpeg é encontrado."""


class ConversionFailedError(VideoToGifError):
    """Erro lançado quando o FFmpeg falha ou produz um arquivo inválido."""

    def __init__(
        self,
        message: str,
        *,
        returncode: int | None = None,
        stderr: str = "",
    ) -> None:
        super().__init__(message)
        self.returncode = returncode
        self.stderr = stderr
