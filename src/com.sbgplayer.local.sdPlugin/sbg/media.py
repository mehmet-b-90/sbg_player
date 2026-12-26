"""Validate imported bytes and convert them to the deck and audio formats."""

import base64
import binascii
import io
import subprocess

from PIL import Image, ImageOps

from .errors import SbgError

AUDIO_LIMIT = 8 * 1024 * 1024
IMAGE_LIMIT = 3 * 1024 * 1024
TILE_SIZE = 144
TILE_LIMIT = 128 * 1024
SAMPLE_RATE = 48_000
CHANNELS = 2
FRAME_BYTES = 2 * CHANNELS
DURATION_LIMIT = 90
PCM_LIMIT = DURATION_LIMIT * SAMPLE_RATE * FRAME_BYTES


def unpack(encoded: str, limit: int) -> bytes:
    if not isinstance(encoded, str) or not encoded:
        raise SbgError("invalidInput")
    if len(encoded) > 4 * ((limit + 2) // 3):
        raise SbgError("fileTooLarge")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as error:
        raise SbgError("invalidInput") from error
    if len(data) > limit:
        raise SbgError("fileTooLarge")
    return data


def png_url(data: bytes | None) -> str | None:
    if data is None:
        return None
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def as_tile(data: bytes) -> bytes:
    if len(data) > IMAGE_LIMIT:
        raise SbgError("fileTooLarge")
    try:
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as image:
            if image.width * image.height > 16_000_000 or max(image.size) > 8192:
                raise SbgError("imageDimensions")
            image = ImageOps.exif_transpose(image).convert("RGBA")
            image.thumbnail((TILE_SIZE, TILE_SIZE), Image.Resampling.LANCZOS)
            tile = Image.new("RGBA", (TILE_SIZE, TILE_SIZE))
            offset = tuple((TILE_SIZE - length) // 2 for length in image.size)
            tile.paste(image, offset)
            result = io.BytesIO()
            tile.save(result, "PNG")
            return result.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise SbgError("imageFormat") from error


def audio_format(data: bytes) -> str:
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data.startswith(b"fLaC"):
        return "flac"
    if data.startswith(b"OggS"):
        return "ogg"
    if data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 255 and data[1] & 224 == 224):
        return "mp3"
    raise SbgError("audioFormat")


def as_pcm(data: bytes) -> bytes:
    if len(data) > AUDIO_LIMIT:
        raise SbgError("fileTooLarge")
    source_format = audio_format(data)
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-xerror", "-nostdin",
        "-protocol_whitelist", "pipe", "-err_detect", "explode",
        "-f", source_format, "-i", "pipe:0", "-map", "0:a:0", "-map_metadata", "-1",
        "-t", str(DURATION_LIMIT + 0.01), "-f", "s16le", "-acodec", "pcm_s16le",
        "-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS), "pipe:1",
    ]
    try:
        result = subprocess.run(command, input=data, capture_output=True, timeout=18, check=False)
    except FileNotFoundError as error:
        raise SbgError("noDecoder", "ffmpeg missing from PATH") from error
    except subprocess.TimeoutExpired as error:
        raise SbgError("decodeFailed", "ffmpeg timed out") from error
    if result.returncode or not result.stdout or len(result.stdout) % FRAME_BYTES:
        raise SbgError("decodeFailed", f"ffmpeg exit status {result.returncode} ({source_format})")
    if len(result.stdout) > PCM_LIMIT:
        raise SbgError("audioTooLong")
    return result.stdout
