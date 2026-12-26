import asyncio
import unittest

from sbg.playback import Playback


class PlaybackTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.started = []
        self.finished = []
        self.errors = []

        async def player(data, volume):
            self.started.append((data, volume))
            try:
                await asyncio.Future()
            finally:
                self.finished.append(data)

        self.player = Playback(player)
        self.addAsyncCleanup(self.player.close)

    async def play(self, mode, clip, key="key-1", volume=55):
        async def read():
            return clip

        self.player.trigger(key, mode, volume, read, self.errors.append)
        await asyncio.sleep(0)

    async def test_overlap_allows_multiple_instances(self):
        await self.play("overlap", b"first")
        await self.play("overlap", b"second", volume=100)
        self.assertEqual(self.started, [(b"first", 55), (b"second", 100)])
        self.assertFalse(self.finished)

    async def test_restart_stops_previous_playback(self):
        await self.play("restart", b"first")
        await self.play("restart", b"second")
        self.assertEqual(self.finished, [b"first"])
        self.assertEqual(len(self.started), 2)

    async def test_toggle_stops_then_can_start_again(self):
        await self.play("toggle", b"first")
        await self.play("toggle", b"ignored")
        await self.play("toggle", b"third")
        self.assertEqual(self.finished, [b"first"])
        self.assertEqual(self.started, [(b"first", 55), (b"third", 55)])

    async def test_once_ignores_only_repeats_on_same_key(self):
        await self.play("once", b"first")
        await self.play("once", b"ignored")
        await self.play("once", b"another", key="key-2")
        self.assertEqual(self.started, [(b"first", 55), (b"another", 55)])

    async def test_zero_volume_never_starts_player(self):
        await self.play("overlap", b"first", volume=0)
        self.assertFalse(self.started)
        self.assertFalse(self.errors)
