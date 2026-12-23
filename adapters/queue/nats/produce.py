"""Publie chaque ligne reçue dans un flux JetStream, et la réaffiche une fois son accusé reçu."""

import asyncio
import os
import sys

import nats
from nats.js.api import RetentionPolicy, StreamConfig

SERVER = f"nats://{os.environ['FB_HOST']}:{os.environ['FB_PORT']}"
STREAM = StreamConfig(name="JOBS", subjects=["jobs"], retention=RetentionPolicy.WORK_QUEUE)
IN_FLIGHT = 500  # publications en attente d'un accusé


async def log(error: Exception) -> None:
    print(repr(error), file=sys.stderr, flush=True)


async def accept(js, slots: asyncio.Semaphore, job: bytes) -> None:
    """Réessaie jusqu'à l'accusé. L'identifiant permet à JetStream d'ignorer un renvoi inutile."""
    async with slots:
        while True:
            try:
                await js.publish("jobs", job, timeout=5, headers={"Nats-Msg-Id": job.decode()})
                break
            except nats.errors.Error as error:
                await log(error)
                await asyncio.sleep(0.1)
    os.write(1, job + b"\n")


async def main() -> None:
    client = await nats.connect(
        SERVER,
        error_cb=log,
        ping_interval=2,  # une connexion muette est abandonnée après 2 pings sans réponse
        reconnect_time_wait=0.1,
        max_reconnect_attempts=-1,
    )
    js = client.jetstream()
    while True:
        try:
            await js.add_stream(STREAM)
            break
        except nats.errors.Error as error:
            await log(error)
            await asyncio.sleep(0.1)
    print("READY", flush=True)

    stdin = asyncio.StreamReader()
    await asyncio.get_running_loop().connect_read_pipe(lambda: asyncio.StreamReaderProtocol(stdin), sys.stdin)
    slots = asyncio.Semaphore(IN_FLIGHT)
    async with asyncio.TaskGroup() as group:
        async for line in stdin:
            group.create_task(accept(js, slots, line.rstrip()))


asyncio.run(main())
