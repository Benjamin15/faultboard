"""Mini-catégorie d'essai, volontairement très différente des files de tâches.

Un seul programme, un dialogue question-réponse, un contrôle final par relecture et un
chiffre qui se compare sans référence. Si elle passe sans toucher au cœur, au rapport, au
site ni à la réception, c'est que ceux-ci sont vraiment génériques.
"""

import asyncio
import secrets
from pathlib import Path

from faultboard.category import (
    Category,
    Count,
    Headline,
    Metric,
    Outcome,
    Unit,
    Workload,
    speed,
    speed_metrics,
)
from faultboard.scenario import Scenario
from faultboard.text import both


class KvWorkload(Workload):
    def __init__(self, scenario, programs):
        super().__init__(scenario, programs)
        self.written, self.sent = {}, {}
        self.stored, self.read = {}, {}

    def issue(self, count, now):
        entries = {secrets.token_hex(8): secrets.token_hex(16) for _ in range(count)}
        self.written |= entries
        self.sent |= dict.fromkeys(entries, now)
        self.programs.write("client", [f"SET {key} {value}" for key, value in entries.items()])

    def on_line(self, role, line, now):
        self.last_activity = now
        verb, key, *value = line.split(" ")
        if verb == "OK":
            self.stored.setdefault(key, now)
        else:
            self.read[key] = value[0] if value else None

    def on_restart(self, role, index):
        missing = [f"SET {key} {value}" for key, value in self.written.items() if key not in self.stored]
        self.programs.write("client", missing)

    def settled(self):
        return len(self.stored) == len(self.written)

    async def verify(self):
        self.programs.write("client", [f"GET {key}" for key in self.stored])
        for _ in range(400):
            if len(self.read) == len(self.stored):
                return
            await asyncio.sleep(0.05)

    def outcome(self, origin, fault):
        done = list(self.stored.values())
        latencies = [now - self.sent[key] for key, now in self.stored.items()]
        lost = sum(self.read.get(key) != self.written[key] for key in self.stored)
        waiting = (
            [t - fault.end for key, t in self.stored.items() if self.sent[key] <= fault.end < t]
            if fault
            else []
        )
        return Outcome(
            counts={"lost": lost},
            metrics=speed(latencies, done, origin) | {"kept": 100 * (1 - lost / max(1, len(done)))},
            completions=done,
            recovery_s=max(waiting, default=0.0),
        )


class Kv(Category):
    id = "kv"
    name = both("Key-value stores", "Stockage clé-valeur")
    tagline = both(
        "We read everything back at the end and count the confirmed writes that vanished.",
        "On relit tout à la fin, et on compte les écritures confirmées qui ont disparu.",
    )
    unit = Unit(both("write", "écriture"), both("writes", "écritures"))
    roles = ("client",)
    guarantees = {
        "durable": both("a confirmed write is kept", "une écriture confirmée est conservée"),
        "cache": both("none, it is a cache", "aucune, c'est un cache"),
    }
    metrics = (
        *speed_metrics(unit),
        Metric("kept", both("Read back correctly", "Relecture correcte"), "%", digits=1, ranked_by="value"),
    )
    counts = (
        Count(
            "lost", both("lost write", "écriture perdue"), both("lost writes", "écritures perdues"), bad=True
        ),
    )
    headlines = (
        Headline(both("Throughput", "Débit"), "ecriture", "throughput"),
        Headline(both("Read back", "Relecture"), "ecriture", "kept"),
    )
    folder = Path(__file__).parent

    def workload(self, scenario, programs):
        return KvWorkload(scenario, programs)

    def kept(self, guarantee, counts):
        return guarantee == "cache" or counts["lost"] == 0

    def contract(self):
        return Scenario("contract", "Contract", "", "measure", units=100, rate=200)


CATEGORY = Kv()
