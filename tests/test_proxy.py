import asyncio

import pytest

from faultboard.proxy import Proxy


async def rig(scenario):
    """Un serveur d'écho derrière le proxy, et un client connecté."""

    async def echo(reader, writer):
        while data := await reader.read(1024):
            writer.write(data)
        writer.close()

    server = await asyncio.start_server(echo, "127.0.0.1", 0)
    proxy = Proxy("127.0.0.1", server.sockets[0].getsockname()[1])
    front = await asyncio.start_server(proxy.handle, "127.0.0.1", 0)
    port = front.sockets[0].getsockname()[1]
    async with server, front:
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"bonjour")
        assert await asyncio.wait_for(reader.read(100), 2) == b"bonjour"
        await scenario(proxy, reader, writer, port)
        writer.close()


def test_un_reseau_muet_retient_les_octets_sans_rien_perdre():
    async def scenario(proxy, reader, writer, port):
        await proxy.command("stall")
        writer.write(b"attends")
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(reader.read(100), 0.3)
        await proxy.command("resume")
        assert await asyncio.wait_for(reader.read(100), 2) == b"attends"

    asyncio.run(rig(scenario))


def test_une_coupure_ferme_tout_puis_refuse_et_accepte():
    async def scenario(proxy, reader, writer, port):
        await proxy.command("reset")
        with pytest.raises(ConnectionResetError):
            if await asyncio.wait_for(reader.read(100), 2) == b"":
                raise ConnectionResetError

        async def works() -> bool:
            try:
                other_reader, other = await asyncio.open_connection("127.0.0.1", port)
                other.write(b"x")
                return await asyncio.wait_for(other_reader.read(10), 2) == b"x"
            except ConnectionError:
                return False

        assert not await works()
        await proxy.command("accept")
        assert await works()

    asyncio.run(rig(scenario))
