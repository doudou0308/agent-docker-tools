"""Forward the host's published MCP port to the isolated core service."""

import asyncio
from contextlib import suppress


CONNECT_TIMEOUT = 5


async def forward(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()
    writer.write_eof()


async def relay(client_reader, client_writer):
    core_writer = None
    tasks = []
    try:
        core_reader, core_writer = await asyncio.wait_for(
            asyncio.open_connection("agent", 8766), timeout=CONNECT_TIMEOUT,
        )
        tasks = [
            asyncio.create_task(forward(client_reader, core_writer)),
            asyncio.create_task(forward(core_reader, client_writer)),
        ]
        # A TCP peer may finish sending while it still expects a response.
        await asyncio.gather(*tasks)
    except (OSError, asyncio.TimeoutError):
        # The core may be stopping, or the client may already have disconnected.
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for writer in (core_writer, client_writer):
            if writer is not None:
                writer.close()
                with suppress(OSError):
                    await writer.wait_closed()


async def main():
    server = await asyncio.start_server(relay, "0.0.0.0", 8766)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
