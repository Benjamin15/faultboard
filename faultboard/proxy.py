"""Petit proxy TCP placé entre les programmes et le service testé, pour simuler les pannes réseau.

Il est piloté par le banc sur son entrée standard :

    stall    le réseau devient muet : les octets sont retenus, les connexions restent ouvertes
    resume   les octets retenus repartent, comme après une retransmission TCP
    reset    toutes les connexions sont coupées net et les nouvelles sont refusées
    accept   les connexions sont de nouveau acceptées
"""

from __future__ import annotations

import asyncio
import contextlib
import socket
import struct
import sys

CHUNK = 256 * 1024


class Proxy:
    def __init__(self, host: str, port: int) -> None:
        self.target = (host, port)
        self.flowing = asyncio.Event()
        self.flowing.set()
        self.refusing = False
        self.writers: set[asyncio.StreamWriter] = set()

    async def command(self, name: str) -> None:
        if name == "stall":
            self.flowing.clear()
        elif name == "resume":
            self.flowing.set()
        elif name == "reset":
            self.refusing = True
            for writer in list(self.writers):
                _hard_close(writer)
        elif name == "accept":
            self.refusing = False
        else:
            raise ValueError(f"commande inconnue : {name}")

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.writers.add(writer)
        upstream_writer = None
        try:
            await self.flowing.wait()
            if self.refusing:
                return
            upstream, upstream_writer = await asyncio.wait_for(
                asyncio.open_connection(*self.target), timeout=5
            )
            self.writers.add(upstream_writer)
            pipes = [
                asyncio.create_task(self._pipe(reader, upstream_writer)),
                asyncio.create_task(self._pipe(upstream, writer)),
            ]
            _, pending = await asyncio.wait(pipes, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pipes, return_exceptions=True)
        except (TimeoutError, OSError):
            pass
        finally:
            for side in (writer, upstream_writer):
                if side is not None:
                    self.writers.discard(side)
                    _hard_close(side) if self.refusing else side.close()

    async def _pipe(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        while data := await reader.read(CHUNK):
            await self.flowing.wait()
            writer.write(data)
            await writer.drain()
        await self.flowing.wait()


def _hard_close(writer: asyncio.StreamWriter) -> None:
    """Ferme avec un RST, comme une machine qui disparaît, et non une fermeture polie."""
    sock = writer.get_extra_info("socket")
    if sock is not None:
        with contextlib.suppress(OSError):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    writer.transport.abort()


async def main(listen: int, host: str, port: int) -> None:
    proxy = Proxy(host, port)
    server = await asyncio.start_server(proxy.handle, "0.0.0.0", listen)
    loop = asyncio.get_running_loop()
    commands = asyncio.StreamReader()
    await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(commands), sys.stdin)
    print("READY", flush=True)
    async with server:
        while line := await commands.readline():
            name = line.decode().strip()
            await proxy.command(name)
            print(f"ok {name}", flush=True)


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]), sys.argv[2], int(sys.argv[3])))
