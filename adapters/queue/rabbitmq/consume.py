"""Traite les tâches d'une file quorum, et les acquitte une par une.

Si le worker meurt, sa connexion se ferme et RabbitMQ redonne aussitôt ses tâches à un autre.
"""

import os
import sys
import threading
import time

import pika

SERVER = pika.ConnectionParameters(os.environ["FB_HOST"], int(os.environ["FB_PORT"]), heartbeat=10)
QUORUM = {"x-queue-type": "quorum"}
PREFETCH = 100  # tâches confiées d'avance à un worker ; la doc conseille de 100 à 300

work = int(os.environ["FB_WORK_MS"]) / 1000


def handle(channel, method, _properties, body: bytes) -> None:
    if not channel.is_open:
        return  # connexion perdue : RabbitMQ redonnera cette tâche
    time.sleep(work)
    os.write(1, body + b"\n")
    channel.basic_ack(method.delivery_tag)


ready = False
while True:
    connection, closed = None, threading.Event()
    try:
        connection = pika.Connection(SERVER, timeout=5, on_close_callback=lambda *_, e=closed: e.set())
        channel = connection.channel()
        channel.queue_declare("jobs", durable=True, arguments=QUORUM)
        channel.basic_qos(prefetch_count=PREFETCH)
        channel.add_on_cancel_callback(lambda _, e=closed: e.set())
        channel.basic_consume("jobs", handle)
        if not ready:
            print("READY", flush=True)
            ready = True
        closed.wait()
        print("connexion perdue", file=sys.stderr, flush=True)
    except (pika.exceptions.AMQPError, OSError, ValueError) as error:  # pika lève les trois
        print(repr(error), file=sys.stderr, flush=True)
    finally:
        if connection:
            connection.abort(timeout=1)
    time.sleep(0.1)
