# API Reference / Справочник API

## POST /v1/audio/speech

Synthesize speech from text (OpenAI-compatible).
Синтез речи из текста (совместим с OpenAI API).

### Request Body / Тело запроса

| Field / Поле | Type / Тип | Default | Description / Описание |
|---|---|---|---|
| `model` | string | `v5_ru` | Model ID / ID модели (`v5_ru`, `v3_en`, `v3_de`, `v3_es`, `v3_fr`, `v4_cyrillic`, `v4_ua`, `v4_uz`, `v5_cis_base`, `v5_cis_base_nostress`, `v5_cis_ext`, `v5_2_ru`) |
| `input` | string | required | Text or SSML to synthesize / Текст или SSML для синтеза (max 10000 chars) |
| `voice` | string | `xenia` | Speaker name / Имя голоса |
| `response_format` | string | `opus` | Audio format / Формат аудио: `wav`, `mp3`, `opus`, `flac` |
| `speed` | float | `1.0` | Speed multiplier (reserved) / Множитель скорости (зарезервировано) |
| `sample_rate` | int | `48000` | Sample rate / Частота дискретизации: `8000`, `24000`, `48000` |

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
