"""OpenAction registration, action lifecycle and inspector operations."""

import asyncio
from dataclasses import dataclass, replace
import json
import logging
import time

from . import catalog
from .cache import PAGE_SIZE, Clip, valid_id
from .errors import SbgError
from .media import AUDIO_LIMIT, IMAGE_LIMIT, png_url, unpack
from .playback import MODES, Playback

ACTION = "com.sbgplayer.local.play"
LOG = logging.getLogger(__name__)
ASSIGNMENT_COMMANDS = ("import", "assign", "delete", "clear")


def text_input(value, limit):
    if not isinstance(value, str) or len(value) > limit:
        raise SbgError("invalidInput")
    return value


def int_input(value, low, high, default):
    return min(max(value, low), high) if type(value) is int else default


@dataclass(frozen=True)
class Settings:
    clip_id: str | None = None
    title: str = ""
    source: str = ""
    volume: int = 70
    mode: str = "overlap"

    @classmethod
    def load(cls, data):
        data = data if isinstance(data, dict) else {}
        clip_id = data.get("clipId")
        mode = data.get("mode")
        title = data.get("title")
        source = data.get("source")
        try:
            source = catalog.sound_url(source) if source else ""
        except SbgError:
            source = ""
        return cls(
            clip_id if valid_id(clip_id) else None,
            catalog.clean_title(title) if isinstance(title, str) else "",
            source,
            int_input(data.get("volume"), 0, 100, 70),
            mode if isinstance(mode, str) and mode in MODES else "overlap",
        )

    def payload(self):
        return {
            "clipId": self.clip_id, "title": self.title, "source": self.source,
            "volume": self.volume, "mode": self.mode,
        }


class OpenDeck:
    def __init__(self, socket, cache, playback=None, lookup=catalog.lookup):
        self.socket = socket
        self.cache = cache
        self.playback = playback or Playback()
        self.lookup = lookup
        self.settings = {}
        self.visible = set()
        self.tasks = set()
        self.requests = {}
        self.settings_waiters = {}
        self.last_log = {}
        self.assignment_lock = asyncio.Lock()

    async def send(self, event, context=None, payload=None):
        data = {"event": event}
        if context is not None:
            data["context"] = context
        if payload is not None:
            data["payload"] = payload
        if event == "sendToPropertyInspector":
            data["action"] = ACTION
        await self.socket.send(json.dumps(data, ensure_ascii=False))

    def background(self, coroutine):
        task = asyncio.create_task(coroutine)
        self.tasks.add(task)
        task.add_done_callback(self.finish)
        return task

    def finish(self, task):
        self.tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            LOG.error("Background operation failed", exc_info=task.exception())

    async def handle(self, message):
        if not isinstance(message, dict) or message.get("action") != ACTION:
            return
        context = message.get("context")
        if not isinstance(context, str) or not context or len(context) > 1024:
            return
        event = message.get("event")
        payload = message.get("payload")
        if event in ("willAppear", "didReceiveSettings", "keyDown"):
            data = payload.get("settings") if isinstance(payload, dict) else None
            previous = self.settings.get(context)
            settings = Settings.load(data)
            self.settings[context] = settings
            if previous is not None and previous.clip_id != settings.clip_id:
                self.playback.stop(context)
            waiter = self.settings_waiters.get(context)
            if waiter is not None and not waiter.done():
                waiter.set_result(settings)
            if event == "keyDown":
                self.press(context, settings)
            elif event == "willAppear":
                self.visible.add(context)
                self.background(self.refresh_image(context, settings.clip_id))
            elif previous is not None and previous.clip_id != settings.clip_id:
                self.background(self.refresh_image(context, settings.clip_id))
        elif event == "willDisappear":
            self.visible.discard(context)
            self.settings.pop(context, None)
            self.playback.stop(context)
            self.playback.stop(("preview", context))
        elif event == "propertyInspectorDidAppear":
            await self.send("sendToPropertyInspector", context, {"inspectorOpened": True})
        elif event == "propertyInspectorDidDisappear":
            self.playback.stop(("preview", context))
        elif event == "sendToPlugin" and isinstance(payload, dict):
            request_id = payload.get("requestId")
            if not isinstance(request_id, str) or not 1 <= len(request_id) <= 64:
                return
            if context in self.requests or len(self.requests) >= 4:
                await self.respond(context, request_id, error="busy")
            else:
                self.requests[context] = self.background(self.inspect(context, request_id, payload))

    async def get_settings(self, context):
        if context in self.settings:
            return self.settings[context]
        waiter = asyncio.get_running_loop().create_future()
        self.settings_waiters[context] = waiter
        try:
            await self.send("getSettings", context)
            return await asyncio.wait_for(waiter, 3)
        except TimeoutError as error:
            raise SbgError("settingsUnavailable") from error
        finally:
            self.settings_waiters.pop(context, None)

    async def update(self, context, settings):
        old = self.settings.get(context)
        self.settings[context] = settings
        if old is not None and old.clip_id != settings.clip_id:
            self.playback.stop(context)
        await self.send("setSettings", context, settings.payload())

    async def status(self, settings):
        if not settings.clip_id:
            return {"settings": settings.payload(), "clip": None}
        try:
            clip, image, issue = await asyncio.to_thread(self.current_clip, settings.clip_id)
        except OSError as error:
            self.log_error(SbgError("cacheIo", str(error)))
            clip, image, issue = None, None, "cacheIo"
        info = {
            "id": settings.clip_id, "title": clip.title if clip else settings.title,
            "source": clip.source if clip else settings.source, "image": png_url(image), "issue": issue,
        }
        return {"settings": settings.payload(), "clip": info}

    def current_clip(self, clip_id):
        clip = self.cache.clip(clip_id)
        if clip is None:
            return None, None, "cacheMissing"
        image = self.cache.artwork(clip)
        try:
            self.cache.audio_bytes(clip)
        except SbgError as error:
            return clip, image, error.code
        return clip, image, "cacheImage" if image is None and clip.image_sha else None

    async def refresh_image(self, context, clip_id):
        image = None
        if clip_id:
            try:
                clip = await asyncio.to_thread(self.cache.clip, clip_id)
                if clip:
                    image = await asyncio.to_thread(self.cache.artwork, clip)
            except OSError as error:
                self.log_error(SbgError("cacheIo", str(error)))
        current = self.settings.get(context)
        if current is not None and current.clip_id == clip_id:
            await self.send("setImage", context, {"image": png_url(image) or "", "target": 0})

    def log_error(self, error):
        now = time.monotonic()
        if now - self.last_log.get(error.code, -60) >= 60:
            LOG.warning("%s: %s", error.code, error)
            self.last_log[error.code] = now

    def playback_error(self, context, preview, error):
        self.log_error(error)
        if not preview:
            self.background(self.send("showAlert", context))
        self.background(self.send("sendToPropertyInspector", context, {"playbackError": error.code}))

    async def read_audio(self, clip_id):
        def read():
            clip = self.cache.clip(clip_id)
            if clip is None:
                raise SbgError("cacheMissing")
            return self.cache.audio_bytes(clip)

        return await asyncio.to_thread(read)

    def press(self, context, settings):
        if not settings.clip_id:
            return
        self.playback.trigger(
            context, settings.mode, settings.volume, lambda: self.read_audio(settings.clip_id),
            lambda error: self.playback_error(context, False, error),
        )

    async def respond(self, context, request_id, result=None, error=None):
        await self.send("sendToPropertyInspector", context, {
            "requestId": request_id, "result": result, "error": error,
        })

    async def inspect(self, context, request_id, payload):
        try:
            if payload.get("command") in ASSIGNMENT_COMMANDS:
                async with self.assignment_lock:
                    result = await self.dispatch(context, payload)
            else:
                result = await self.dispatch(context, payload)
            await self.respond(context, request_id, result=result)
        except SbgError as error:
            if error.code in {"decodeFailed", "noDecoder", "cacheMissing", "cacheAudio"}:
                self.log_error(error)
            await self.respond(context, request_id, error=error.code)
        except OSError as error:
            self.log_error(SbgError("cacheIo", str(error)))
            await self.respond(context, request_id, error="cacheIo")
        finally:
            self.requests.pop(context, None)

    async def dispatch(self, context, payload):
        command = payload.get("command")
        if command == "lookup":
            url = catalog.sound_url(payload.get("source"))
            cached = await asyncio.to_thread(self.cache.by_source, url)
            if cached:
                image = await asyncio.to_thread(self.cache.artwork, cached)
                return {"title": cached.title, "image": png_url(image), "clipId": cached.id}
            info = await asyncio.to_thread(self.lookup, url)
            return {"title": info.title, "image": png_url(info.image), "imageError": info.image_error}
        if command == "browse":
            source = payload.get("source")
            url = catalog.sound_url(source) if source else catalog.browse_url(payload.get("language"))
            await self.send("openUrl", payload={"url": url})
            return {}
        if command == "search":
            query = text_input(payload.get("query"), 120)
            start = int_input(payload.get("start"), 0, 100_000, 0)
            return await asyncio.to_thread(self.search, query, start)
        if command == "stopPreview":
            self.playback.stop(("preview", context))
            return {}

        settings = await self.get_settings(context)
        if command == "init":
            return await self.status(settings)
        if command == "options":
            updated = Settings.load({**settings.payload(), "volume": payload.get("volume"), "mode": payload.get("mode")})
            await self.update(context, updated)
            return await self.status(updated)
        if command == "clear":
            updated = Settings(volume=settings.volume, mode=settings.mode)
            await self.update(context, updated)
            await self.refresh_image(context, None)
            return await self.status(updated)
        if command in ("preview", "previewFile"):
            volume = int_input(payload.get("volume"), 0, 100, settings.volume)
            if command == "preview":
                clip_id = payload.get("clipId")
                if not valid_id(clip_id):
                    raise SbgError("invalidInput")

                async def read_audio():
                    return await self.read_audio(clip_id)
            else:
                audio = unpack(payload.get("audio"), AUDIO_LIMIT)

                async def read_audio():
                    return await asyncio.to_thread(self.cache.preview, audio)

            self.playback.trigger(
                ("preview", context), "restart", volume, read_audio,
                lambda error: self.playback_error(context, True, error),
            )
            return {}
        if command == "import":
            title = text_input(payload.get("title"), 120)
            source = text_input(payload.get("source"), 2048)
            audio = unpack(payload.get("audio"), AUDIO_LIMIT)
            image = unpack(payload["image"], IMAGE_LIMIT) if payload.get("image") else None
            clip = await asyncio.to_thread(self.cache.store, audio, image, title, source)
            return await self.assign(context, settings, clip)
        if command in ("assign", "delete"):
            clip_id = payload.get("clipId")
            if not valid_id(clip_id):
                raise SbgError("invalidInput")
            if command == "delete":
                if any(value.clip_id == clip_id for value in self.settings.values()):
                    raise SbgError("cacheInUse")
                await asyncio.to_thread(self.cache.remove, clip_id)
                return {}
            clip = await asyncio.to_thread(self.cache.clip, clip_id)
            if not clip:
                raise SbgError("cacheMissing")
            await asyncio.to_thread(self.cache.audio_bytes, clip)
            return await self.assign(context, settings, clip)
        raise SbgError("invalidInput")

    def search(self, query, start):
        clips, more = self.cache.search(query, start)
        return {"clips": [
            {"id": clip.id, "title": clip.title, "source": clip.source,
             "image": png_url(self.cache.artwork(clip))}
            for clip in clips
        ], "next": start + PAGE_SIZE if more else None}

    async def assign(self, context, settings, clip: Clip):
        updated = replace(settings, clip_id=clip.id, title=clip.title, source=clip.source)
        await self.update(context, updated)
        await self.refresh_image(context, clip.id)
        for other in self.visible - {context}:
            if self.settings.get(other, Settings()).clip_id == clip.id:
                self.background(self.refresh_image(other, clip.id))
        return await self.status(updated)

    async def close(self):
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*tuple(self.tasks), return_exceptions=True)
        await self.playback.close()
