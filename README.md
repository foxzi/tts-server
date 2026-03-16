# TTS Server

OpenAI-compatible Text-to-Speech server powered by [Silero Models](https://github.com/snakers4/silero-models).

## Quick Start

```bash
cp config.example.yml config.yml   # edit as needed
docker compose up --build
```

The server starts on `http://localhost:8000`.

## API

### Synthesize speech

```bash
curl -X POST http://localhost:8000/v1/audio/speech \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer sk-your-key" \
  -d '{
    "model": "v5_ru",
    "input": "Привет, мир!",
    "voice": "xenia",
    "response_format": "opus",
    "sample_rate": 48000,
    "speed": 1.25
  }' \
  --output speech.ogg
```

> `Authorization` header is required only when `auth.enabled: true` in config.

Long texts (articles, books) are automatically split into chunks by sentence boundaries, synthesized separately, and concatenated with natural pauses between sentences and paragraphs. Max input length is 100,000 characters.

### Check usage / rate limits

```bash
curl -H "Authorization: Bearer sk-your-key" \
  http://localhost:8000/v1/usage
```

```json
{
  "token_name": "dev",
  "requests_per_minute": { "limit": 10, "used": 3, "remaining": 7 },
  "chars_per_hour": { "limit": 50000, "used": 1200, "remaining": 48800 }
}
```

### Background jobs (for long texts)

```bash
# Create a job
curl -X POST http://localhost:8000/v1/jobs \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer sk-your-key" \
  -d '{"model": "v5_ru", "input": "Very long text...", "voice": "xenia"}' 

# Check status
curl -H "Authorization: Bearer sk-your-key" \
  http://localhost:8000/v1/jobs/{job_id}

# Download result when completed
curl -H "Authorization: Bearer sk-your-key" \
  http://localhost:8000/v1/jobs/{job_id}/result --output result.ogg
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

Configuration is loaded from a YAML file with env variable overrides.

**Priority:** env variables (`TTS_*`) > YAML config > defaults.

### Config file

Copy the example and edit:

```bash
cp config.example.yml config.yml
```

Path to config is set via `TTS_CONFIG_PATH` env variable (default: `/etc/tts-server/config.yml`).

### Environment variables

| Variable | Default | Description |
|---|---|---|
| `TTS_CONFIG_PATH` | `/etc/tts-server/config.yml` | Path to YAML config file |
| `TTS_PRELOAD_MODELS` | `v5_ru` | Comma-separated model IDs to load at startup |
| `TTS_MODELS_DIR` | `/models` | Directory for cached model files |
| `TTS_DEFAULT_SAMPLE_RATE` | `48000` | Default sample rate |
| `TTS_TORCH_THREADS` | `4` | CPU threads for inference |
| `TTS_MAX_CONCURRENT` | `2` | Max parallel TTS requests (0 = unlimited) |
| `TTS_DEFAULT_RESPONSE_FORMAT` | `opus` | Default audio format |

### Authentication & rate limiting

Enable in `config.yml`:

```yaml
auth:
  enabled: true
  tokens:
    - key: "sk-my-secret-key"
      name: "dev"
      requests_per_minute: 10
      chars_per_hour: 50000
```

- `requests_per_minute` - sliding window, 0 = unlimited
- `chars_per_hour` - sliding window, 0 = unlimited
- Counters are in-memory and reset on server restart

## Documentation

- [API Reference (RU/EN)](docs/api.md)
