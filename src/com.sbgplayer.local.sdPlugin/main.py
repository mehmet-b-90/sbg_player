"""Process entry point started by OpenDeck."""

import argparse
import asyncio
import json
import logging
import signal
import sys

try:
    from websockets.asyncio.client import connect

    from sbg.cache import Cache, data_home
    from sbg.opendeck import OpenDeck
except ModuleNotFoundError as error:
    sys.exit(f"SBG Player: missing {error.name}. Install python3-websockets and python3-pillow.")


async def run(args, cache):
    async with connect(
        f"ws://127.0.0.1:{args.port}", proxy=None, max_size=16 * 1024 * 1024,
        compression=None, open_timeout=5,
    ) as socket:
        await socket.send(json.dumps({"event": args.registerEvent, "uuid": args.pluginUUID}))
        plugin = OpenDeck(socket, cache)
        try:
            async for raw in socket:
                try:
                    message = json.loads(raw)
                except (ValueError, RecursionError):
                    continue
                await plugin.handle(message)
        finally:
            await plugin.close()


async def until_stopped(args, cache):
    task = asyncio.create_task(run(args, cache))
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGTERM, task.cancel)
    try:
        await task
    except asyncio.CancelledError:
        pass


def main():
    parser = argparse.ArgumentParser(description="SBG Player for OpenDeck")
    parser.add_argument("-port", required=True, type=int)
    parser.add_argument("-pluginUUID", required=True)
    parser.add_argument("-registerEvent", required=True, choices=["registerPlugin"])
    parser.add_argument("-info", required=True)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("invalid OpenAction port")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s SBG Player %(message)s")
    cache = None
    try:
        cache = Cache(data_home())
        asyncio.run(until_stopped(args, cache))
    except Exception:
        logging.exception("Plugin stopped unexpectedly")
        return 1
    finally:
        if cache is not None:
            cache.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
