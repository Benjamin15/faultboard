"""Envoie chaque ligne reçue dans un flux Redis, et la réaffiche une fois acceptée."""

import os
import sys
import time

import redis

client = redis.Redis(os.environ["FB_HOST"], int(os.environ["FB_PORT"]))


def accept(jobs: list[bytes]) -> None:
    """Réessaie jusqu'à ce que Redis confirme : une panne ne doit pas faire oublier une tâche."""
    while True:
        try:
            pipe = client.pipeline(transaction=False)
            for job in jobs:
                pipe.xadd("jobs", {"body": job})
            pipe.execute()
            return
        except redis.RedisError as error:
            print(error, file=sys.stderr, flush=True)
            time.sleep(0.1)


while True:
    try:
        client.ping()
        break
    except redis.RedisError:
        time.sleep(0.1)
print("READY", flush=True)

rest = b""
while chunk := os.read(0, 65536):  # tout ce qui est disponible, sans attendre un lot complet
    *jobs, rest = (rest + chunk).split(b"\n")
    if jobs:
        accept(jobs)
        os.write(1, b"\n".join(jobs) + b"\n")
