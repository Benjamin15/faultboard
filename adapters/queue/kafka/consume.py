"""Traite les tâches d'un groupe de consommateurs, et ne valide leur position qu'ensuite.

Si le worker meurt, Kafka confie ses partitions à un autre, qui repart de la dernière
position validée.
"""

import os
import sys
import time

from confluent_kafka import Consumer, KafkaException

work = int(os.environ["FB_WORK_MS"]) / 1000
ready = False


def on_assign(_consumer: Consumer, _partitions: list) -> None:
    """Le worker n'est prêt qu'une fois admis dans le groupe."""
    global ready
    if not ready:
        print("READY", flush=True)
        ready = True


consumer = Consumer(
    {
        "bootstrap.servers": f"{os.environ['FB_HOST']}:{os.environ['FB_PORT']}",
        "reconnect.backoff.max.ms": 1000,  # valeur d'origine du client Java, 10 s dans celui-ci
        "group.id": "workers",
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
        "session.timeout.ms": 6000,  # le minimum accepté par Kafka (45 s d'origine)
        "heartbeat.interval.ms": 2000,  # un tiers du précédent, comme conseillé
    }
)
consumer.subscribe(["jobs"], on_assign=on_assign)

while True:
    try:
        first = consumer.poll(1)
        if first is None:
            continue
        for message in [first, *consumer.consume(99, timeout=0)]:  # ce qui est déjà arrivé
            if message.error():
                raise KafkaException(message.error())
            time.sleep(work)
            os.write(1, message.value() + b"\n")
        consumer.commit(asynchronous=False)
    except KafkaException as error:
        print(error, file=sys.stderr, flush=True)
