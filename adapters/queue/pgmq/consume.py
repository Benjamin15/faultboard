"""Traite les messages d'une queue pgmq, et ne les supprime qu'une fois le travail fait.

Un message lu devient invisible pendant VISIBILITY_S. Si le worker meurt avant de le
supprimer, il redevient visible et un autre worker le reprend.
"""

import os
import sys
import time

import psycopg

DSN = f"host={os.environ['FB_HOST']} port={os.environ['FB_PORT']} user=postgres password=bench"
VISIBILITY_S = 5  # bien plus long que le traitement d'un lot, comme le demande la documentation
# Postgres attend lui-même les messages : 5 s au plus, en regardant toutes les 10 ms.
READ = f"""
    SELECT msg_id, message ->> 'body' FROM pgmq.read_with_poll(
        'jobs', vt => {VISIBILITY_S}, qty => 100, max_poll_seconds => 5, poll_interval_ms => 10)
"""
DELETE = "SELECT pgmq.delete('jobs', %s::bigint[])"

work = int(os.environ["FB_WORK_MS"]) / 1000
connection = None
ready = False
while True:
    try:
        if connection is None:
            connection = psycopg.connect(DSN, connect_timeout=3, autocommit=True)
        if not ready:
            print("READY", flush=True)
            ready = True
        messages = connection.execute(READ).fetchall()
        for _, body in messages:
            time.sleep(work)
            os.write(1, body.encode() + b"\n")
        if messages:
            connection.execute(DELETE, [[msg_id for msg_id, _ in messages]])
    except psycopg.Error as error:
        print(error, file=sys.stderr, flush=True)
        if connection is not None:
            connection.close()
        connection = None
        time.sleep(0.1)
