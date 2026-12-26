from concurrent.futures import ThreadPoolExecutor
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

import sbg.cache as module
from sbg.cache import Cache, digest
from sbg.errors import SbgError
from sbg.media import FRAME_BYTES, SAMPLE_RATE, as_pcm, as_tile, unpack

from helpers import picture_bytes, wav_bytes


class CacheTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.path = self.root / "opendeck" / "plugin-data" / module.PLUGIN_ID / "cache"

    def open(self):
        cache = Cache(self.root)
        self.addCleanup(cache.close)
        return cache

    @staticmethod
    def store(cache):
        return cache.store(wav_bytes(), picture_bytes(), "Klingel", "https://soundboardguys.com/de/sound/door")

    def test_import_persists_and_can_be_reassigned_after_restart(self):
        cache = self.open()
        clip = self.store(cache)
        self.assertEqual(clip.id, digest(wav_bytes()))
        cache.close()

        reopened = self.open()
        self.assertEqual(reopened.by_source("https://soundboardguys.com/sound/door"), clip)
        self.assertEqual(reopened.search("KLINGEL", 0), ([clip], False))
        self.assertEqual(len(reopened.audio_bytes(clip)), int(0.1 * SAMPLE_RATE) * FRAME_BYTES)
        self.assertTrue(reopened.artwork(clip).startswith(b"\x89PNG"))

    def test_parallel_imports_share_one_decode_and_one_copy(self):
        cache = self.open()
        with patch.object(module, "as_pcm", wraps=as_pcm) as decode:
            with ThreadPoolExecutor(4) as threads:
                imported = list(threads.map(lambda _: self.store(cache), range(6)))
            self.assertEqual(decode.call_count, 1)
        self.assertEqual(len(set(imported)), 1)
        for directory in ("audio", "images", "metadata"):
            self.assertEqual(len(list((self.path / directory).iterdir())), 1)

    def test_reimport_repairs_audio_and_artwork(self):
        cache = self.open()
        clip = self.store(cache)
        audio = self.path / "audio" / (clip.id + ".pcm")
        image = self.path / "images" / (clip.id + ".png")
        audio.write_bytes(b"broken")
        image.unlink()
        with self.assertRaisesRegex(SbgError, "cacheAudio"):
            cache.audio_bytes(clip)
        self.assertIsNone(cache.artwork(clip))
        self.assertEqual(clip, self.store(cache))
        self.assertTrue(cache.audio_bytes(clip))
        self.assertTrue(cache.artwork(clip))

    def test_delete_is_scoped_to_one_clip(self):
        cache = self.open()
        first = self.store(cache)
        second = cache.store(wav_bytes(amplitude=7), None, "Two", "")
        with self.assertRaisesRegex(SbgError, "invalidInput"):
            cache.remove("../outside")
        cache.remove(first.id)
        self.assertEqual(cache.search("", 0), ([second], False))
        self.assertFalse((self.path / "audio" / (first.id + ".pcm")).exists())

    def test_symlink_targets_are_never_read_or_overwritten(self):
        keep = self.root / "keep"
        keep.write_bytes(b"untouched")
        cache = self.open()
        clip = self.store(cache)
        target = self.path / "audio" / (clip.id + ".pcm")
        target.unlink()
        target.symlink_to(keep)
        with self.assertRaises(OSError):
            cache.audio_bytes(clip)
        cache.remove(clip.id)
        self.assertEqual(keep.read_bytes(), b"untouched")
        self.assertFalse(target.is_symlink())

    def test_rejects_symlink_cache_subdirectory(self):
        (self.path).mkdir(parents=True)
        (self.path / "audio").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(OSError):
            Cache(self.root)

    def test_unpacks_and_limits_transferred_files(self):
        self.assertEqual(unpack("aGk=", 2), b"hi")
        with self.assertRaisesRegex(SbgError, "invalidInput"):
            unpack("aG?..", 20)
        with self.assertRaisesRegex(SbgError, "fileTooLarge"):
            unpack("aGln", 2)

    def test_image_letterbox_preserves_aspect_ratio(self):
        with Image.open(io.BytesIO(as_tile(picture_bytes()))) as tile:
            self.assertEqual(tile.size, (144, 144))
            self.assertEqual(tile.getbbox(), (32, 52, 112, 92))

    def test_audio_rejects_invalid_files_and_long_clips(self):
        with self.assertRaisesRegex(SbgError, "audioFormat"):
            as_pcm(b"file https://example.invalid/audio.mp3")
        with self.assertRaises(SbgError) as caught:
            as_pcm(b"ID3" + bytes(20))
        self.assertEqual(caught.exception.code, "decodeFailed")
        with self.assertRaisesRegex(SbgError, "audioTooLong"):
            as_pcm(wav_bytes(seconds=91))
