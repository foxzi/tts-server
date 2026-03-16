"""Audio format conversion utilities.

Converts raw PCM / WAV audio to MP3, OGG/Opus via ffmpeg subprocess.
"""

import io
import logging
import struct
import subprocess

import torch

logger = logging.getLogger(__name__)

SUPPORTED_FORMATS = ("wav", "mp3", "opus", "flac")

CONTENT_TYPES = {
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "opus": "audio/ogg",
    "flac": "audio/flac",
}


def tensor_to_wav_bytes(audio: torch.Tensor, sample_rate: int) -> bytes:
    """Convert a 1D float32 tensor to WAV bytes (PCM 16-bit)."""
    audio_np = audio.detach().cpu().numpy()
    # Clamp to [-1, 1] and convert to int16
    audio_np = (audio_np * 32767).clip(-32768, 32767).astype("int16")

    buf = io.BytesIO()
    num_samples = len(audio_np)
    data_size = num_samples * 2  # 16-bit = 2 bytes per sample
    # Write WAV header
    buf.write(b"RIFF")
    buf.write(struct.pack("<I", 36 + data_size))
    buf.write(b"WAVE")
    buf.write(b"fmt ")
    buf.write(struct.pack("<I", 16))  # chunk size
    buf.write(struct.pack("<H", 1))  # PCM
    buf.write(struct.pack("<H", 1))  # mono
    buf.write(struct.pack("<I", sample_rate))
    buf.write(struct.pack("<I", sample_rate * 2))  # byte rate
    buf.write(struct.pack("<H", 2))  # block align
    buf.write(struct.pack("<H", 16))  # bits per sample
    buf.write(b"data")
    buf.write(struct.pack("<I", data_size))
    buf.write(audio_np.tobytes())
    return buf.getvalue()


def convert_audio(wav_bytes: bytes, output_format: str) -> bytes:
    """Convert WAV bytes to the target format using ffmpeg."""
    if output_format == "wav":
        return wav_bytes

    format_args = {
        "mp3": ["-codec:a", "libmp3lame", "-q:a", "2", "-f", "mp3"],
        "opus": ["-codec:a", "libopus", "-b:a", "64k", "-f", "ogg"],
        "flac": ["-codec:a", "flac", "-f", "flac"],
    }

    if output_format not in format_args:
        raise ValueError(f"Unsupported format: {output_format}")

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-i", "pipe:0",
        *format_args[output_format],
        "pipe:1",
    ]

    proc = subprocess.run(
        cmd,
        input=wav_bytes,
        capture_output=True,
        timeout=30,
    )

    if proc.returncode != 0:
        logger.error("ffmpeg error: %s", proc.stderr.decode(errors="replace"))
        raise RuntimeError(f"ffmpeg conversion failed: {proc.stderr.decode(errors='replace')}")

    return proc.stdout
