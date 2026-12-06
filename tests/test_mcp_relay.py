import asyncio
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "docker"))
import mcp_relay


class RelayTests(unittest.IsolatedAsyncioTestCase):
    async def test_client_half_close_still_receives_response(self):
        dial = asyncio.open_connection
        payload = b"reply after end of request\n" * 10000

        async def upstream(reader, writer):
            try:
                writer.write((await reader.read()).upper())
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        async with await asyncio.start_server(upstream, "127.0.0.1", 0) as server:
            upstream_port = server.sockets[0].getsockname()[1]

            async def connect_to_upstream(host, port):
                self.assertEqual((host, port), ("agent", 8766))
                return await dial("127.0.0.1", upstream_port)

            with patch.object(mcp_relay.asyncio, "open_connection", side_effect=connect_to_upstream):
                async with await asyncio.start_server(mcp_relay.relay, "127.0.0.1", 0) as proxy:
                    reader, writer = await dial("127.0.0.1", proxy.sockets[0].getsockname()[1])
                    try:
                        writer.write(payload)
                        await writer.drain()
                        writer.write_eof()
                        response = await asyncio.wait_for(reader.read(), timeout=5)
                        self.assertEqual(response, payload.upper())
                    finally:
                        writer.close()
                        await writer.wait_closed()
