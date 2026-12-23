"""Envoie chaque ligne reçue dans un sujet Kafka, et la réaffiche une fois confirmée."""

import os
import sys
import time

from confluent_kafka import KafkaError, KafkaException, Producer
from confluent_kafka.admin import AdminClient, NewTopic

BROKER = {
    "bootstrap.servers": f"{os.environ['FB_HOST']}:{os.environ['FB_PORT']}",
    "reconnect.backoff.max.ms": 1000,  # valeur d'origine du client Java, 10 s dans celui-ci
}
PARTITIONS = 4  # une partition n'est lue que par un worker à la fois : il en faut au moins un par worker


def create_topic() -> None:
    admin = AdminClient(BROKER)
    while True:
        try:
            topic = NewTopic("jobs", num_partitions=PARTITIONS, replication_factor=1)
            admin.create_topics([topic])["jobs"].result()
            return
        except KafkaException as error:
            if error.args[0].code() == KafkaError.TOPIC_ALREADY_EXISTS:
                return
            print(error, file=sys.stderr, flush=True)
            time.sleep(0.1)


def accept(jobs: list[bytes]) -> None:
    """Réessaie jusqu'à ce que Kafka confirme : une panne ne doit pas faire oublier une tâche."""
    while jobs:
        refused = []

        def report(error: KafkaError | None, message, refused=refused) -> None:
            if error:
                print(error, file=sys.stderr, flush=True)
                refused.append(message.value())

        for job in jobs:
            producer.produce("jobs", job, on_delivery=report)
        producer.flush()  # envoie sans délai de regroupement, et attend les confirmations
        jobs = refused


create_topic()
producer = Producer(BROKER | {"acks": "all", "enable.idempotence": True})
print("READY", flush=True)

rest = b""
while chunk := os.read(0, 65536):  # tout ce qui est disponible, sans attendre un lot complet
    *jobs, rest = (rest + chunk).split(b"\n")
    if jobs:
        accept(jobs)
        os.write(1, b"\n".join(jobs) + b"\n")
