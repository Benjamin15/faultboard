"""Publie chaque ligne reçue dans une file quorum, et la réaffiche une fois confirmée.

On publie sans attendre : pika reçoit les confirmations dans un autre fil. Ce qui n'est pas
confirmé quand la connexion tombe est renvoyé sur la suivante.
"""

import itertools
import os
import select
import sys
import time
from collections import deque

import pika

SERVER = pika.ConnectionParameters(os.environ["FB_HOST"], int(os.environ["FB_PORT"]), heartbeat=10)
QUORUM = {"x-queue-type": "quorum"}
PERSISTENT = pika.BasicProperties(delivery_mode=pika.DeliveryMode.Persistent)

backlog: deque[bytes] = deque()  # reçues, pas encore publiées
rest = b""


class Confirms:
    """Les tâches publiées sur un canal, par numéro d'envoi, jusqu'à leur confirmation."""

    def __init__(self) -> None:
        self.waiting: dict[int, bytes] = {}
        self.oldest = 1

    def on_confirm(self, frame) -> None:
        tag = frame.method.delivery_tag
        tags = [tag]
        if frame.method.multiple:  # la réponse vaut aussi pour tous les numéros précédents
            tags = range(self.oldest, tag + 1)
            self.oldest = tag + 1
        jobs = [self.waiting.pop(tag) for tag in tags if tag in self.waiting]
        if isinstance(frame.method, pika.spec.Basic.Ack):
            os.write(1, b"".join(job + b"\n" for job in jobs))
        else:
            backlog.extend(jobs)  # refusées par RabbitMQ : à republier


def read_jobs() -> None:
    global rest
    chunk = os.read(0, 65536)  # tout ce qui est disponible, sans attendre un lot complet
    if not chunk:
        sys.exit()
    *jobs, rest = (rest + chunk).split(b"\n")
    backlog.extend(jobs)


def publish(channel, confirms: Confirms) -> None:
    """Publie tout ce qui arrive, jusqu'à ce que la connexion tombe."""
    for tag in itertools.count(1):
        while not backlog:
            if select.select([0], [], [], 0.1)[0]:
                read_jobs()
            elif not channel.is_open:
                return
        confirms.waiting[tag] = backlog.popleft()
        channel.basic_publish("", "jobs", confirms.waiting[tag], PERSISTENT)


ready = False
while True:
    connection, confirms = None, Confirms()
    try:
        connection = pika.Connection(SERVER, timeout=5)
        channel = connection.channel()
        channel.queue_declare("jobs", durable=True, arguments=QUORUM)
        channel.confirm_delivery(confirms.on_confirm)
        if not ready:
            print("READY", flush=True)
            ready = True
        publish(channel, confirms)
    except (pika.exceptions.AMQPError, OSError, ValueError) as error:  # pika lève les trois
        print(repr(error), file=sys.stderr, flush=True)
    finally:
        if connection:
            connection.abort(timeout=1)
    backlog.extendleft(reversed(list(confirms.waiting.values())))
    time.sleep(0.1)
