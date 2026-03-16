# API Reference / Справочник API

## Authentication / Аутентификация

When `auth.enabled: true` in config, all `/v1/*` endpoints require a Bearer token.
Если `auth.enabled: true` в конфиге, все `/v1/*` эндпоинты требуют Bearer-токен.

```
Authorization: Bearer sk-your-key
```

### Errors / Ошибки

| Code / Код | Description / Описание |
|---|---|
| `401` | Missing, invalid or unknown API key / Отсутствующий, невалидный или неизвестный API-ключ |
| `429` | Rate limit exceeded / Превышен лимит запросов или символов |

---

## POST /v1/audio/speech

Synthesize speech from text (OpenAI-compatible).
Синтез речи из текста (совместим с OpenAI API).

### Request Headers / Заголовки запроса

| Header / Заголовок | Required / Обязательный | Description / Описание |
|---|---|---|
| `Content-Type` | Yes / Да | `application/json` |
| `Authorization` | When auth enabled | `Bearer <api-key>` |

### Request Body / Тело запроса

| Field / Поле | Type / Тип | Default | Description / Описание |
|---|---|---|---|
| `model` | string | `v5_ru` | Model ID / ID модели (`v5_ru`, `v3_en`, `v3_de`, `v3_es`, `v3_fr`, `v4_cyrillic`, `v4_ua`, `v4_uz`, `v5_cis_base`, `v5_cis_base_nostress`, `v5_cis_ext`, `v5_2_ru`) |
| `input` | string | required | Text or SSML to synthesize / Текст или SSML для синтеза (max 100000 chars) |
| `voice` | string | `xenia` | Speaker name / Имя голоса |
| `response_format` | string | `opus` | Audio format / Формат аудио: `wav`, `mp3`, `opus`, `flac` |
| `speed` | float | `1.0` | Playback speed 0.25-4.0 / Скорость воспроизведения 0.25-4.0 |
| `sample_rate` | int | `48000` | Sample rate / Частота дискретизации: `8000`, `24000`, `48000` |

### Long text / Длинный текст

Long texts are automatically split into chunks (~700 chars) by sentence boundaries, synthesized separately, and concatenated with natural pauses.
Длинные тексты автоматически разбиваются на части (~700 символов) по границам предложений, синтезируются отдельно и склеиваются с естественными паузами.

- Sentence pause / Пауза между предложениями: 0.15s
- Paragraph pause / Пауза между абзацами: 0.6s
- SSML text is not split / SSML-текст не разбивается

### Speed / Скорость

Playback speed is controlled via the `speed` parameter (0.25-4.0).
Скорость воспроизведения регулируется параметром `speed` (0.25-4.0).

Applied after synthesis using ffmpeg atempo filter.
Применяется после синтеза с помощью ffmpeg-фильтра atempo.

### Example / Пример

```bash
curl -X POST http://localhost:8000/v1/audio/speech \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer sk-your-key" \
  -d '{
    "model": "v5_ru",
    "input": "Привет, мир!",
    "voice": "xenia",
    "response_format": "opus",
    "speed": 1.25
  }' \
  --output speech.ogg
```

### SSML

Wrap text in `<speak>` tags to use SSML. Supported by V5 and V4 models.
Оберните текст в тег `<speak>` для использования SSML. Поддерживается моделями V5 и V4.

```json
{
  "model": "v5_ru",
  "input": "<speak><p>Привет <break time='500ms'/> мир!</p></speak>",
  "voice": "xenia"
}
```

### Response / Ответ

Binary audio data with appropriate `Content-Type` header.
Бинарные аудиоданные с соответствующим заголовком `Content-Type`.

| Format / Формат | Content-Type |
|---|---|
| `wav` | `audio/wav` |
| `mp3` | `audio/mpeg` |
| `opus` | `audio/ogg` |
| `flac` | `audio/flac` |

---

## POST /v1/jobs

Create a background TTS synthesis job for long texts.
Создание фоновой задачи для синтеза длинных текстов.

Request body is the same as `POST /v1/audio/speech`.
Тело запроса аналогично `POST /v1/audio/speech`.

### Response / Ответ

```json
{
  "job_id": "b8e64efec275",
  "status": "pending",
  "chunks_total": 5,
  "chunks_done": 0,
  "input_chars": 2400,
  "created_at": 1700000000.0,
  "completed_at": null,
  "error": null
}
```

### Job statuses / Статусы задач

| Status / Статус | Description / Описание |
|---|---|
| `pending` | Job created, waiting to start / Задача создана, ожидает начала |
| `processing` | Synthesis in progress / Синтез выполняется |
| `completed` | Done, result available / Готово, результат доступен |
| `failed` | Error occurred / Произошла ошибка |

---

## GET /v1/jobs

List all jobs for the current token.
Список всех задач текущего токена.

### Response / Ответ

Array of job objects (same format as `POST /v1/jobs` response).
Массив объектов задач (формат как у ответа `POST /v1/jobs`).

---

## GET /v1/jobs/{job_id}

Get status and progress of a specific job.
Получить статус и прогресс конкретной задачи.

Response format is the same as `POST /v1/jobs`.
Формат ответа аналогичен `POST /v1/jobs`.

Returns `404` if job not found or belongs to another token.
Возвращает `404` если задача не найдена или принадлежит другому токену.

---

## GET /v1/jobs/{job_id}/result

Download the audio result of a completed job.
Скачать аудио-результат завершённой задачи.

Returns audio file with appropriate `Content-Type`. Returns `202` if job is still processing, `404` if not found, `500` if job failed.
Возвращает аудиофайл с соответствующим `Content-Type`. Возвращает `202` если задача ещё обрабатывается, `404` если не найдена, `500` если задача завершилась с ошибкой.

### Example workflow / Пример использования

```bash
# 1. Create job / Создать задачу
JOB=$(curl -s -X POST http://localhost:8000/v1/jobs \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer sk-your-key" \
  -d '{"model": "v5_ru", "input": "Long text...", "voice": "xenia", "speed": 1.25}')
JOB_ID=$(echo $JOB | python3 -c "import sys,json; print(json.load(sys.stdin)['job_id'])")

# 2. Poll status / Проверить статус
curl -s -H "Authorization: Bearer sk-your-key" \
  http://localhost:8000/v1/jobs/$JOB_ID

# 3. Download result / Скачать результат
curl -H "Authorization: Bearer sk-your-key" \
  http://localhost:8000/v1/jobs/$JOB_ID/result --output result.ogg
```

---

## GET /v1/usage

Check current rate limit usage for your API token.
Проверка текущего использования лимитов для вашего API-токена.

Requires `Authorization: Bearer <key>` header. Returns `404` if auth is disabled.
Требует заголовок `Authorization: Bearer <key>`. Возвращает `404` если аутентификация отключена.

### Response / Ответ

```json
{
  "token_name": "dev",
  "requests_per_minute": {
    "limit": 10,
    "used": 3,
    "remaining": 7
  },
  "chars_per_hour": {
    "limit": 50000,
    "used": 1200,
    "remaining": 48800
  }
}
```

| Field / Поле | Description / Описание |
|---|---|
| `token_name` | Token name from config / Имя токена из конфига |
| `limit` | Configured limit (0 = unlimited) / Настроенный лимит (0 = безлимитно) |
| `used` | Current usage in sliding window / Текущее использование в скользящем окне |
| `remaining` | Remaining quota (`null` if unlimited) / Остаток квоты (`null` если безлимитно) |

---

## GET /v1/models

List available TTS models.
Список доступных TTS-моделей.

### Response / Ответ

```json
[
  {
    "id": "v5_ru",
    "lang": "ru",
    "speakers": ["aidar", "baya", "kseniya", "xenia", "eugene"],
    "sample_rates": [8000, 24000, 48000],
    "ssml": true
  }
]
```

---

## GET /health

Health check endpoint.
Эндпоинт проверки здоровья.

### Response / Ответ

```json
{"status": "ok"}
```

---

## Configuration / Конфигурация

Configuration is loaded from YAML file with env variable overrides.
Конфигурация загружается из YAML-файла с возможностью переопределения через env-переменные.

**Priority / Приоритет:** env variables (`TTS_*`) > YAML config > defaults.

### Config file / Файл конфигурации

```yaml
preload_models: "v5_ru,v3_en"
models_dir: /models
default_sample_rate: 48000
torch_threads: 4
max_concurrent: 2
default_response_format: opus

auth:
  enabled: true
  tokens:
    - key: "sk-my-secret-key"
      name: "dev"
      requests_per_minute: 10    # 0 = unlimited / безлимитно
      chars_per_hour: 50000      # 0 = unlimited / безлимитно
```

### Rate limiting / Ограничение запросов

- `requests_per_minute` - sliding window per token / скользящее окно на токен
- `chars_per_hour` - sliding window per token / скользящее окно на токен
- Counters are stored in memory and reset on restart / Счётчики хранятся в памяти и сбрасываются при перезапуске
- `0` means unlimited / `0` означает отсутствие ограничения

---

## Available Models / Доступные модели

| Model ID / ID модели | Language / Язык | Speakers / Голоса |
|---|---|---|
| `v5_ru` | Russian | aidar, baya, kseniya, xenia, eugene |
| `v5_2_ru` | Russian | aidar, baya, kseniya, xenia, eugene |
| `v5_cis_base` | Multi (CIS) | Per-language speakers / Голоса по языкам |
| `v5_cis_base_nostress` | Multi (CIS) | Per-language speakers / Голоса по языкам |
| `v5_cis_ext` | Multi (CIS) | Per-language speakers / Голоса по языкам |
| `v3_en` | English | en_0 ... en_117, random |
| `v3_de` | German | eva_k, karlsson, random |
| `v3_es` | Spanish | es_0, es_1, es_2, random |
| `v3_fr` | French | fr_0 ... fr_5, random |
| `v4_cyrillic` | Cyrillic (multi) | Multiple speakers / Много голосов |
| `v4_ua` | Ukrainian | mykyta, random |
| `v4_uz` | Uzbek | dilnavoz |
