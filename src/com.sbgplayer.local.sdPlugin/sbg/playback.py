"""Non-blocking per-key playback on the PulseAudio compatibility socket."""

import asyncio
from collections import defaultdict
import logging

from .errors import SbgError
from .media import CHANNELS, DURATION_LIMIT, SAMPLE_RATE

MODES = {"overlap", "restart", "toggle", "once"}
MAX_PER_KEY = 8
MAX_PLAYERS = 24
LOG = logging.getLogger(__name__)


async def play_pcm(data: bytes, volume: int):
    try:
        process = await asyncio.create_subprocess_exec(
            "pacat", "--playback", "--raw", "--format=s16le",
            f"--rate={SAMPLE_RATE}", f"--channels={CHANNELS}", "--latency-msec=35",
            "--client-name=SBG Player", "--stream-name=SBG Player",
            f"--volume={round(volume * 65536 / 100)}",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as error:
        raise SbgError("playerMissing", str(error)) from error
    try:
        _, stderr = await asyncio.wait_for(process.communicate(data), DURATION_LIMIT + 10)
        if process.returncode:
            raise SbgError("playbackFailed", stderr[:240].decode(errors="replace").strip())
    except TimeoutError as error:
        raise SbgError("playbackFailed", "pacat timed out") from error
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await process.wait()


class Playback:
    def __init__(self, player=play_pcm):
        self._player = player
        self._active = defaultdict(set)
        self._tasks = set()

    def trigger(self, key, mode, volume, read_audio, on_error):
        active = self._active.get(key, set())
        if active and mode == "once":
            return
        if active and mode == "toggle":
            self.stop(key)
            return
        if mode == "restart":
            self.stop(key)
            active = set()

        if len(active) >= MAX_PER_KEY or len(self._tasks) >= MAX_PLAYERS:
            on_error(SbgError("tooManyPlayers"))
            return
        if volume == 0:
            return

        async def run():
            try:
                data = await read_audio()
                await self._player(data, volume)
            except SbgError as error:
                on_error(error)
            except OSError as error:
                on_error(SbgError("cacheIo", str(error)))

        task = asyncio.create_task(run())
        self._active[key].add(task)
        self._tasks.add(task)
        task.add_done_callback(lambda finished: self._finished(key, finished))

    def _finished(self, key, task):
        self._tasks.discard(task)
        active = self._active.get(key)
        if active:
            active.discard(task)
            if not active:
                self._active.pop(key, None)
        if not task.cancelled() and task.exception() is not None:
            LOG.error("Playback task failed", exc_info=task.exception())

    def stop(self, key):
        for task in self._active.pop(key, ()):
            task.cancel()

    async def close(self):
        for key in list(self._active):
            self.stop(key)
        await asyncio.gather(*tuple(self._tasks), return_exceptions=True)
