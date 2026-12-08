# video-to-gif

Programa em Python (CLI e biblioteca reutilizável) para converter vídeos em GIFs otimizados (paleta em 2 passos com `diff_mode=rectangle` por padrão) ou WebP animado (`libwebp_anim`) usando FFmpeg embutido (`imageio-ffmpeg`).

## Instalação

```powershell
uv sync
```

## Interface Web visual

Para subir vídeos pelo navegador (drag-and-drop), escolher entre **GIF** e **WebP animado**, ajustar opções avançadas recolhíveis, acompanhar a estimativa de frames antes de converter, visualizar o preview animado, conferir o total exato de frames gerados, comparar o tamanho original vs. convertido e baixar o arquivo:

```powershell
uv run video-to-gif-web
# ou:
uv run python -m video_to_gif.web --host 127.0.0.1 --port 8000
```

Opções do servidor Web:
- `--host`: Endereço de bind (padrão: `127.0.0.1`)
- `--port`: Porta HTTP (padrão: `8000`)
- `--no-browser`: Inicia sem abrir o navegador automaticamente

## Uso na linha de comando (CLI)

Conversão simples (gera `<video>.gif` usando o preset `medium`):

```powershell
uv run video-to-gif meu_video.mp4
```

Conversão para WebP animado (arquivos muito menores mantendo a resolução original):

```powershell
uv run video-to-gif meu_video.mp4 -f webp
# ou especificando o arquivo .webp diretamente:
uv run video-to-gif meu_video.mp4 -o saida.webp
```

Ou via módulo Python:

```powershell
uv run python -m video_to_gif meu_video.mp4
```

### Opções disponíveis

- `-o`, `--output`: Caminho do arquivo de saída (padrão: mesmo nome com extensão `.gif` ou `.webp`)
- `-f`, `--format`: Formato de saída (`gif` ou `webp`; se omitido, detecta por `-o` quando terminar em `.webp`, ou usa `gif`)
- `--preset`: Preset de qualidade (`low`, `medium`, `high`; padrão: `medium`)
  - `low`: 10 fps, 128 cores / WebP qualidade 60 (arquivo menor; mantém resolução original)
  - `medium`: 15 fps, 256 cores / WebP qualidade 75 (equilibrado; mantém resolução original)
  - `high`: 24 fps, 256 cores, dithering `sierra2_4a` / WebP qualidade 90 (mantém resolução original)
- `--diff-mode`: Modo de diferença entre quadros no GIF (`rectangle` ou `none`; padrão: `rectangle`, que grava apenas a região alterada entre quadros)
- `--quality`: Qualidade para saída WebP (`0` a `100`; padrão definido pelo preset)
- `--fps`: Taxa de quadros por segundo (entre 0 e 60)
- `--width`: Largura em pixels (mantém proporção se `--height` não for informada; se ambas forem omitidas, mantém a largura e altura originais do vídeo)
- `--height`: Altura em pixels (mantém proporção se `--width` não for informada; se ambas forem omitidas, mantém a largura e altura originais do vídeo)
- `--start`: Tempo inicial do recorte (`SS`, `MM:SS` ou `HH:MM:SS`)
- `--end`: Tempo final do recorte (`SS`, `MM:SS` ou `HH:MM:SS`)
- `--loop`: Quantidade de repetições (`0` = infinito, `-1` = sem loop, `N` = N vezes; padrão: `0`)
- `-y`, `--overwrite`: Sobrescreve o arquivo de saída se ele já existir

### Exemplos

```powershell
# Preset leve com largura fixa em GIF
uv run video-to-gif aula.mp4 --preset low --width 480

# WebP animado mantendo resolução original com qualidade personalizada
uv run video-to-gif aula.mp4 -o aula.webp --quality 80 -y

# Recorte de tempo, FPS e diff_mode desativado
uv run video-to-gif clipe.mp4 -o trecho.gif --start 00:05 --end 00:12.5 --fps 12 --diff-mode none -y

# Loop único e alta qualidade
uv run video-to-gif demo.mov --preset high --loop -1
```

## Uso como biblioteca Python

```python
from video_to_gif import (
    ConversionOptions,
    DiffMode,
    OutputFormat,
    Preset,
    convert_video_to_gif,
)

# GIF com diff_mode rectangle (padrão)
resultado_gif = convert_video_to_gif(
    "meu_video.mp4",
    "saida.gif",
    ConversionOptions(
        preset=Preset.MEDIUM,
        fps=15,
        width=640,
        start="00:02",
        end="00:08",
        diff_mode=DiffMode.RECTANGLE,
        overwrite=True,
    ),
)

# WebP animado
resultado_webp = convert_video_to_gif(
    "meu_video.mp4",
    "saida.webp",
    ConversionOptions(
        output_format=OutputFormat.WEBP,
        quality=80,
        overwrite=True,
    ),
)
print(resultado_webp.output_path, resultado_webp.size_bytes)
```

## Testes e qualidade

```powershell
# Executar toda a pirâmide de testes com cobertura (mínimo 90%)
uv run pytest --cov=video_to_gif --cov-branch --cov-report=term-missing --cov-fail-under=90

# Executar testes de mutação nos módulos críticos
uv run mutmut run
uv run mutmut results
```
