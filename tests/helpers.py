import io
from pathlib import Path
import wave

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "src" / "com.sbgplayer.local.sdPlugin"


def wav_bytes(seconds=0.1, amplitude=0):
    """Generate an independent PCM fixture with no third-party media."""
    data = io.BytesIO()
    with wave.open(data, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(8_000)
        stream.writeframes(amplitude.to_bytes(2, "little", signed=True) * int(8_000 * seconds))
    return data.getvalue()


def picture_bytes():
    data = io.BytesIO()
    Image.new("RGB", (80, 40), (230, 85, 90)).save(data, "PNG")
    return data.getvalue()
