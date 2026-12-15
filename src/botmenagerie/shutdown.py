"""Process-local Windows loop choice and idempotent resource shutdown."""
from __future__ import annotations

import asyncio
import sys


async def close_once(client, close_runtime, close_discord):
    """Attempt both cleanups once, propagate errors, let TLS transports drain."""
    task = getattr(client, '_app_close_task', None)
    if task is None:
        async def cleanup():
            try:
                await close_discord()
            finally:
                try:
                    await close_runtime()
                finally:
                    # aiohttp recommends a short drain before closing the SSL loop.
                    await asyncio.sleep(0.25 if sys.platform == 'win32' else 0)
        task = asyncio.create_task(cleanup())
        client._app_close_task = task
    await asyncio.shield(task)


def run_client(client, token):
    if sys.platform != 'win32':
        client.run(token, log_handler=None)
        return

    # Avoid the Windows Proactor socket-shutdown callback in this process only.
    # The Discord/HTTP clients need sockets, not Windows async subprocess/pipe APIs.
    async def runner():
        async with client:
            await client.start(token)

    try:
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as loop:
            loop.run(runner())
    except KeyboardInterrupt:
        pass
