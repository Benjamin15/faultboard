"""Traite les tâches d'un consommateur durable partagé, et les acquitte une par une.

Une tâche sans acquittement au bout de ACK_WAIT est redonnée à un autre worker.
"""

import asyncio
import os
import sys

import nats
from nats.js.api import ConsumerConfig, RetentionPolicy, StreamConfig

SERVER = f"nats://{os.environ['FB_HOST']}:{os.environ['FB_PORT']}"
STREAM = StreamConfig(name="JOBS", subjects=["jobs"], retention=RetentionPolicy.WORK_QUEUE)
ACK_WAIT = 5  # secondes
BATCH = 100  # chaque tâche est acquittée dès qu'elle est faite, sans attendre la fin du lot

work = int(os.environ["FB_WORK_MS"]) / 1000


async def log(error: Exception) -> None:
    print(repr(error), file=sys.stderr, flush=True)


async def main() -> None:
    client = await nats.connect(
        SERVER,
        error_cb=log,
        ping_interval=2,  # une connexion muette est abandonnée après 2 pings sans réponse
        reconnect_time_wait=0.1,
        max_reconnect_attempts=-1,
    )
    js = client.jetstream()
    workers = None
    while True:
        try:
            if workers is None:
                await js.add_stream(STREAM)
                workers = await js.pull_subscribe(
                    "jobs", "workers", stream="JOBS", config=ConsumerConfig(ack_wait=ACK_WAIT)
                )
                print("READY", flush=True)
            for job in await workers.fetch(BATCH, timeout=5):
                await asyncio.sleep(work)
                os.write(1, job.data + b"\n")
                await job.ack()
        except nats.errors.TimeoutError:
            pass  # aucune tâche à faire pour l'instant
        except nats.errors.Error as error:
            await log(error)
            await asyncio.sleep(0.1)


asyncio.run(main())
