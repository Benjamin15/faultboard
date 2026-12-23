"""Traite les tâches d'une table avec FOR UPDATE SKIP LOCKED.

La tâche n'est supprimée qu'au COMMIT. Si le worker meurt, Postgres annule la
transaction et la tâche redevient visible aussitôt.
"""

import os
import sys
import time

import psycopg

DSN = f"host={os.environ['FB_HOST']} port={os.environ['FB_PORT']} user=postgres password=bench"
TAKE = """
    DELETE FROM jobs WHERE id IN (
        SELECT id FROM jobs ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 100
    ) RETURNING body
"""
IDLE_PAUSE = 0.01  # la table est interrogée toutes les 10 ms quand elle est vide

work = int(os.environ["FB_WORK_MS"]) / 1000
connection = None
ready = False
while True:
    try:
        if connection is None:
            connection = psycopg.connect(DSN, connect_timeout=3)
        jobs = connection.execute(TAKE).fetchall()
        for (body,) in jobs:
            time.sleep(work)
            os.write(1, body.encode() + b"\n")
        connection.commit()
        if not ready:
            print("READY", flush=True)
            ready = True
        if not jobs:
            time.sleep(IDLE_PAUSE)
    except psycopg.Error as error:
        print(error, file=sys.stderr, flush=True)
        if connection is not None:
            connection.close()
        connection = None
        time.sleep(0.1)
