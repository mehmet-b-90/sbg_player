import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from websockets.asyncio.server import serve

from sbg.opendeck import ACTION

from helpers import PLUGIN, picture_bytes, wav_bytes


class FakeHost:
    def __init__(self):
        self.settings = {}
        self.socket = None
        self.outgoing = asyncio.Queue()
        self.connected = None
        self.counter = 0

    async def launch(self, home):
        self.connected = asyncio.Event()
        self.outgoing = asyncio.Queue()
        self.server = await serve(self.handle_client, "127.0.0.1", 0)
        port = self.server.sockets[0].getsockname()[1]
        args = ["-port", str(port), "-pluginUUID", PLUGIN.name, "-registerEvent", "registerPlugin", "-info", "{}"]
        env = {**os.environ, "XDG_DATA_HOME": str(home)}
        self.process = await asyncio.create_subprocess_exec(str(PLUGIN / "launch"), *args, env=env)
        await asyncio.wait_for(self.connected.wait(), 5)

    async def close(self):
        self.server.close()
        await self.server.wait_closed()
        await asyncio.wait_for(self.process.wait(), 5)
        if self.process.returncode != 0:
            raise AssertionError(f"plugin exited with {self.process.returncode}")

    async def handle_client(self, socket):
        self.socket = socket
        registration = json.loads(await socket.recv())
        if registration != {"uuid": PLUGIN.name, "event": "registerPlugin"}:
            raise AssertionError(registration)
        self.connected.set()
        async for message in socket:
            message = json.loads(message)
            event, context = message["event"], message.get("context")
            if event == "setSettings":
                self.settings[context] = message["payload"]
            if event == "getSettings":
                await self.push("didReceiveSettings", context, {"settings": self.settings.get(context, {})})
            await self.outgoing.put(message)

    async def push(self, event, context, payload):
        await self.socket.send(json.dumps({
            "event": event, "action": ACTION, "context": context, "payload": payload,
        }))

    async def message(self, event, context, request_id=None):
        async with asyncio.timeout(5):
            while True:
                message = await self.outgoing.get()
                if message["event"] == event and message.get("context") == context:
                    if request_id is None or message["payload"].get("requestId") == request_id:
                        return message

    async def request(self, context, command, **fields):
        self.counter += 1
        request_id = str(self.counter)
        await self.push("sendToPlugin", context, {"command": command, "requestId": request_id, **fields})
        return (await self.message("sendToPropertyInspector", context, request_id))["payload"]


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_assignment_offline_restart_and_shared_cache(self):
        host = FakeHost()
        first, second = "test-a.Default.Keypad.0.0", "test-a.Default.Keypad.1.0"
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            await host.launch(home)
            try:
                await host.push("willAppear", first, {"settings": {}})
                await host.message("setImage", first)
                await host.push("propertyInspectorDidAppear", first, {})
                notice = await host.message("sendToPropertyInspector", first)
                self.assertTrue(notice["payload"]["inspectorOpened"])
                result = await host.request(
                    first, "import", title="Independent fixture",
                    source="https://soundboardguys.com/de/sound/fixture",
                    audio=base64.b64encode(wav_bytes()).decode(),
                    image=base64.b64encode(picture_bytes()).decode(),
                )
                self.assertIsNone(result["error"])
                assigned = result["result"]["clip"]
                self.assertTrue(assigned["image"].startswith("data:image/png;base64,"))
                found = await host.request(second, "lookup", source="https://soundboardguys.com/sound/fixture")
                self.assertEqual(found["result"]["clipId"], assigned["id"])
                result = await host.request(second, "assign", clipId=assigned["id"])
                self.assertIsNone(result["error"])
                self.assertEqual(host.settings[first]["clipId"], host.settings[second]["clipId"])
                self.assertEqual(len(list(home.rglob("*.pcm"))), 1)
            finally:
                await host.close()

            await host.launch(home)
            try:
                await host.push("willAppear", second, {"settings": host.settings[second]})
                image = (await host.message("setImage", second))["payload"]["image"]
                self.assertEqual(image, assigned["image"])
                restored = await host.request(second, "init")
                self.assertIsNone(restored["result"]["clip"]["issue"])
                cached = await host.request(second, "search", query="fixture", start=0)
                self.assertEqual(cached["result"]["clips"], [{k: assigned[k] for k in ("id", "title", "source", "image")}])
                used = await host.request(second, "delete", clipId=assigned["id"])
                self.assertEqual(used["error"], "cacheInUse")
                await host.request(second, "clear")
                deleted = await host.request(second, "delete", clipId=assigned["id"])
                self.assertIsNone(deleted["error"])
                self.assertFalse(list(home.rglob("*.pcm")))
            finally:
                await host.close()

    async def test_playback_cache_failure_alerts_without_network(self):
        host = FakeHost()
        context = "test-a.Default.Keypad.0.0"
        with tempfile.TemporaryDirectory() as directory:
            await host.launch(Path(directory))
            try:
                await host.push("keyDown", context, {"settings": {
                    "clipId": hashlib.sha256(b"missing").hexdigest(),
                    "source": "https://soundboardguys.com/sound/offline-test",
                }})
                await host.message("showAlert", context)
                message = await host.message("sendToPropertyInspector", context)
                self.assertEqual(message["payload"]["playbackError"], "cacheMissing")
            finally:
                await host.close()
