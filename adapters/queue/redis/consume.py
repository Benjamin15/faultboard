"""Traite les tâches d'un groupe de consommateurs, et reprend celles d'un worker disparu."""

import os
import sys
import time

import redis

GROUP = "workers"
ME = os.uname().nodename
CLAIM_AFTER_MS = 5000  # une tâche sans nouvelles depuis 5 s est reprise par un autre worker

client = redis.Redis(os.environ["FB_HOST"], int(os.environ["FB_PORT"]))
work = int(os.environ["FB_WORK_MS"]) / 1000


def join_group() -> None:
    try:
        client.xgroup_create("jobs", GROUP, id="0", mkstream=True)
    except redis.ResponseError as error:
        if "BUSYGROUP" not in str(error):
            raise


def handle(entries: list) -> None:
    """Traite un lot, puis l'acquitte d'un coup, comme l'adaptateur Postgres avec son COMMIT."""
    done = []
    for entry_id, fields in entries:
        if fields:
            time.sleep(work)
            os.write(1, fields[b"body"] + b"\n")
            done.append(entry_id)
    if done:
        client.xack("jobs", GROUP, *done)


ready = False
next_claim = 0.0
while True:
    try:
        if not ready:
            join_group()
            print("READY", flush=True)
            ready = True
        if time.monotonic() >= next_claim:
            handle(client.xautoclaim("jobs", GROUP, ME, CLAIM_AFTER_MS, count=100)[1])
            next_claim = time.monotonic() + 1
        for _, entries in client.xreadgroup(GROUP, ME, {"jobs": ">"}, count=100, block=500) or []:
            handle(entries)
    except redis.RedisError as error:
        print(error, file=sys.stderr, flush=True)
        time.sleep(0.1)
        if "NOGROUP" in str(error):
            join_group()
