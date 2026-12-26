"""Persistent, content-addressed audio, artwork and metadata."""

from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import unicodedata

from .catalog import clean_title, sound_identity, sound_url
from .errors import SbgError
from .media import FRAME_BYTES, PCM_LIMIT, TILE_LIMIT, as_pcm, as_tile

PLUGIN_ID = "com.sbgplayer.local"
DIGEST = re.compile(r"[0-9a-f]{64}")
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
METADATA_LIMIT = 8192
PAGE_SIZE = 12


def valid_id(value) -> bool:
    return isinstance(value, str) and DIGEST.fullmatch(value) is not None


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def data_home() -> Path:
    configured = Path(os.environ.get("XDG_DATA_HOME", ""))
    return configured if configured.is_absolute() else Path.home() / ".local" / "share"


def folded(value: str) -> str:
    return unicodedata.normalize("NFKC", value).casefold()


@dataclass(frozen=True)
class Clip:
    id: str
    title: str
    source: str
    pcm_sha: str
    image_sha: str | None


class Cache:
    def __init__(self, base: Path):
        self._stack = ExitStack()
        self._thread_lock = threading.Lock()
        try:
            base.mkdir(parents=True, exist_ok=True)
            fd = self._track(os.open(base, os.O_RDONLY | os.O_DIRECTORY))
            for part in ("opendeck", "plugin-data", PLUGIN_ID, "cache"):
                fd = self._subdirectory(fd, part)
            self.audio = self._subdirectory(fd, "audio")
            self.images = self._subdirectory(fd, "images")
            self.metadata = self._subdirectory(fd, "metadata")
            lock_fd = os.open(".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=fd)
            self._lock = self._track(lock_fd)
            if not stat.S_ISREG(os.fstat(lock_fd).st_mode):
                raise OSError("cache lock is not a regular file")
        except BaseException:
            self._stack.close()
            raise

    def _track(self, fd: int) -> int:
        self._stack.callback(os.close, fd)
        return fd

    def _subdirectory(self, parent: int, name: str) -> int:
        try:
            os.mkdir(name, 0o700, dir_fd=parent)
        except FileExistsError:
            pass
        return self._track(os.open(name, DIRECTORY_FLAGS, dir_fd=parent))

    def close(self):
        self._stack.close()

    @contextmanager
    def _writing(self):
        with self._thread_lock:
            fcntl.flock(self._lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(self._lock, fcntl.LOCK_UN)

    @staticmethod
    def _read(directory: int, name: str, limit: int) -> bytes | None:
        try:
            fd = os.open(name, READ_FLAGS, dir_fd=directory)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                return None
            data = stream.read(limit + 1)
            return data if 0 < len(data) <= limit else None

    @staticmethod
    def _write(directory: int, name: str, data: bytes):
        temporary = ".tmp-" + secrets.token_hex(14)
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
            os.fsync(directory)
        finally:
            Cache._unlink(directory, temporary)

    @staticmethod
    def _unlink(directory: int, name: str):
        try:
            os.unlink(name, dir_fd=directory)
        except FileNotFoundError:
            pass

    def clip(self, clip_id: str) -> Clip | None:
        if not valid_id(clip_id):
            return None
        data = self._read(self.metadata, clip_id + ".json", METADATA_LIMIT)
        if data is None:
            return None
        try:
            clip = Clip(**json.loads(data))
            if clip.id != clip_id or not valid_id(clip.pcm_sha):
                return None
            if clip.image_sha is not None and not valid_id(clip.image_sha):
                return None
            if not isinstance(clip.title, str) or not clip.title or clean_title(clip.title) != clip.title:
                return None
            if not isinstance(clip.source, str) or (clip.source and sound_url(clip.source) != clip.source):
                return None
            return clip
        except (ValueError, TypeError, SbgError):
            return None

    def audio_bytes(self, clip: Clip) -> bytes:
        if not valid_id(clip.id):
            raise SbgError("cacheAudio")
        data = self._read(self.audio, clip.id + ".pcm", PCM_LIMIT)
        if not data or len(data) % FRAME_BYTES or digest(data) != clip.pcm_sha:
            raise SbgError("cacheAudio")
        return data

    def artwork(self, clip: Clip) -> bytes | None:
        if not valid_id(clip.id) or clip.image_sha is None:
            return None
        data = self._read(self.images, clip.id + ".png", TILE_LIMIT)
        if not data or digest(data) != clip.image_sha:
            return None
        return data

    def clips(self):
        for name in os.listdir(self.metadata):
            if name.endswith(".json"):
                clip = self.clip(name[:-5])
                if clip:
                    yield clip

    def by_source(self, source: str) -> Clip | None:
        identity = sound_identity(source)
        matches = [clip for clip in self.clips() if clip.source and sound_identity(clip.source) == identity]
        # If several files were imported with the same page URL, let the user choose.
        return matches[0] if len(matches) == 1 else None

    def search(self, query: str, start: int) -> tuple[list[Clip], bool]:
        words = folded(query).split()
        matches = [
            clip for clip in self.clips()
            if all(word in folded(clip.title + " " + clip.source) for word in words)
        ]
        matches.sort(key=lambda clip: (folded(clip.title), clip.id))
        return matches[start:start + PAGE_SIZE], len(matches) > start + PAGE_SIZE

    def preview(self, audio: bytes) -> bytes:
        existing = self.clip(digest(audio))
        if existing:
            try:
                return self.audio_bytes(existing)
            except SbgError:
                pass
        return as_pcm(audio)

    def store(self, audio: bytes, cover: bytes | None, title: str, source: str) -> Clip:
        clip_id = digest(audio)
        title = clean_title(title) or "Sound"
        source = sound_url(source) if source else ""
        tile = as_tile(cover) if cover else None
        with self._writing():
            existing = self.clip(clip_id)
            if existing is not None:
                title = existing.title
                source = existing.source or source
            pcm_sha = None
            if existing is not None:
                try:
                    self.audio_bytes(existing)
                    pcm_sha = existing.pcm_sha
                except SbgError:
                    pass
            if pcm_sha is None:
                pcm = as_pcm(audio)
                pcm_sha = digest(pcm)
                self._write(self.audio, clip_id + ".pcm", pcm)

            image_sha = existing.image_sha if existing else None
            if tile is not None:
                replacement_sha = digest(tile)
                if existing is None or image_sha != replacement_sha or self.artwork(existing) is None:
                    self._write(self.images, clip_id + ".png", tile)
                image_sha = replacement_sha

            clip = Clip(clip_id, title, source, pcm_sha, image_sha)
            if clip != existing:
                self._write(self.metadata, clip_id + ".json", json.dumps(asdict(clip), ensure_ascii=False).encode())
            return clip

    def remove(self, clip_id: str):
        if not valid_id(clip_id):
            raise SbgError("invalidInput")
        with self._writing():
            self._unlink(self.metadata, clip_id + ".json")
            self._unlink(self.audio, clip_id + ".pcm")
            self._unlink(self.images, clip_id + ".png")
