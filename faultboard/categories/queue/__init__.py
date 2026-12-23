"""Files de tâches : des programmes déposent du travail, d'autres le font."""

from __future__ import annotations

import secrets
from pathlib import Path

from ...category import (
    Category,
    Count,
    Fault,
    Headline,
    Outcome,
    Unit,
    Workload,
    speed,
    speed_metrics,
)
from ...scenario import Scenario
from .ledger import Ledger

ROOT = Path(__file__).resolve().parents[3]


class QueueWorkload(Workload):
    """`produce` reçoit des tâches et les confirme, `consume` les fait ressortir."""

    def __init__(self, scenario, programs) -> None:
        super().__init__(scenario, programs)
        self.ledger = Ledger()

    def env(self) -> dict[str, str]:
        return {"FB_WORK_MS": str(self.scenario.options.get("work_ms", 0))}

    def issue(self, count: int, now: float) -> None:
        # Des identifiants aléatoires de 64 caractères, impossibles à deviner par un adaptateur.
        jobs = [secrets.token_hex(32) for _ in range(count)]
        self.ledger.sent.update(dict.fromkeys(jobs, now))
        self.programs.write("produce", jobs)

    def on_line(self, role: str, line: str, now: float) -> None:
        self.last_activity = now
        (self.ledger.on_confirmed if role == "produce" else self.ledger.on_seen)(line, now)

    def on_restart(self, role: str, index: int) -> None:
        if role == "produce":  # on lui renvoie ce qu'il n'avait pas confirmé
            pending = [job for job in self.ledger.sent if job not in self.ledger.confirmed]
            self.programs.write("produce", pending)

    def settled(self) -> bool:
        return self.ledger.complete()

    def outcome(self, origin: float, fault: Fault | None) -> Outcome:
        completions = self.ledger.completions()
        unreachable = fault and fault.kind != "program_kill"
        return Outcome(
            counts=self.ledger.counts(),
            metrics=speed(self.ledger.latencies(), completions, origin),
            completions=completions,
            recovery_s=self.ledger.recovery(fault) if fault else 0.0,
            bypassed=self.ledger.bypassed(fault) if unreachable else 0,
        )


class Queue(Category):
    id = "queue"
    name = "Files de tâches"
    tagline = "On compte les tâches acceptées qui ne ressortent jamais."
    unit = Unit("tâche", "tâches")
    roles = ("produce", "consume")
    guarantees = {
        "at-least-once": "au moins une fois",
        "at-most-once": "au plus une fois",
        "exactly-once": "exactement une fois",
    }
    metrics = speed_metrics(unit)
    counts = (
        Count("lost", "tâche perdue", "tâches perdues", bad=True),
        Count("duplicates", "doublon", "doublons"),
        Count("refused", "tâche jamais acceptée", "tâches jamais acceptées"),
        Count("unknown", "ligne inattendue", "lignes inattendues"),
    )
    headlines = (
        Headline("Débit", "debit", "throughput"),
        Headline("Latence", "latence", "p50"),
    )
    folder = Path(__file__).parent
    reference = ROOT / "adapters" / "queue" / "postgres"

    def workload(self, scenario, programs) -> QueueWorkload:
        return QueueWorkload(scenario, programs)

    def kept(self, guarantee: str, counts: dict[str, int]) -> bool:
        if guarantee == "at-least-once":
            return counts["lost"] == 0
        if guarantee == "at-most-once":
            return counts["duplicates"] == 0
        return counts["lost"] == counts["duplicates"] == 0

    def contract(self) -> Scenario:
        return Scenario("contrat", "Contrat", "", "measure", units=300, rate=150, crew={"consume": 2})


CATEGORY = Queue()
