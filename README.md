# TTS Server

OpenAI-compatible Text-to-Speech server powered by [Silero Models](https://github.com/snakers4/silero-models).

## Quick Start

```bash
docker compose up --build
```

The server starts on `http://localhost:8000`.

## API

### Synthesize speech

```bash
curl -X POST http://localhost:8000/v1/audio/speech \
  -H "Content-Type: application/json" \
  -d '{
    "model": "v5_ru",
    "input": "Привет, мир!",
    "voice": "xenia",
    "response_format": "opus",
    "sample_rate": 48000
  }' \
  --output speech.ogg
```

### List models

```bash
curl http://localhost:8000/v1/models
```

### Health check

```bash
curl http://localhost:8000/health
```

## Configuration

Environment variables (prefix `TTS_`):

| Variable | Default | Description |
|---|---|---|
| `TTS_PRELOAD_MODELS` | `v5_ru` | Comma-separated model IDs to load at startup |
| `TTS_MODELS_DIR` | `/models` | Directory for cached model files |
| `TTS_DEFAULT_SAMPLE_RATE` | `48000` | Default sample rate |
| `TTS_TORCH_THREADS` | `4` | CPU threads for inference |
| `TTS_DEFAULT_RESPONSE_FORMAT` | `opus` | Default audio format |

## Documentation

- [API Reference (RU/EN)](docs/api.md)
