"""Envoie chaque ligne reçue dans une queue pgmq, et la réaffiche une fois validée."""

import os
import sys
import time

import psycopg
from psycopg.types.json import Jsonb

DSN = f"host={os.environ['FB_HOST']} port={os.environ['FB_PORT']} user=postgres password=bench"
connection = None


def accept(jobs: list[str]) -> None:
    """Réessaie jusqu'au COMMIT : une panne ne doit pas faire oublier une tâche."""
    global connection
    while True:
        try:
            if connection is None:
                connection = psycopg.connect(DSN, connect_timeout=3, autocommit=True)
                connection.execute("CREATE EXTENSION IF NOT EXISTS pgmq")
                connection.execute("SELECT pgmq.create('jobs')")  # sans effet si elle existe déjà
            if jobs:
                messages = [Jsonb({"body": job}) for job in jobs]
                connection.execute("SELECT pgmq.send_batch('jobs', %s::jsonb[])", [messages])
            return
        except psycopg.Error as error:
            print(error, file=sys.stderr, flush=True)
            if connection is not None:
                connection.close()
            connection = None
            time.sleep(0.1)


accept([])
print("READY", flush=True)

rest = b""
while chunk := os.read(0, 65536):  # tout ce qui est disponible, sans attendre un lot complet
    *jobs, rest = (rest + chunk).split(b"\n")
    if jobs:
        accept([job.decode() for job in jobs])
        os.write(1, b"\n".join(jobs) + b"\n")
