"""Le registre : ce que le banc a envoyé, ce qui a été confirmé, ce qui est ressorti.

Tout le verdict vient d'ici. Les programmes testés ne donnent jamais de chiffre :
ils font seulement passer des identifiants que le banc horodate lui-même.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Fault:
    """Fenêtre pendant laquelle la panne a été appliquée (horloge du banc)."""

    kind: str
    start: float
    end: float


@dataclass
class Ledger:
    sent: dict[str, float] = field(default_factory=dict)
    confirmed: dict[str, float] = field(default_factory=dict)
    seen: dict[str, list[float]] = field(default_factory=dict)
    unknown: int = 0
    last_activity: float = 0.0

    def on_sent(self, job: str, now: float) -> None:
        self.sent.setdefault(job, now)

    def on_confirmed(self, job: str, now: float) -> None:
        if job not in self.sent:
            self.unknown += 1
            return
        self.confirmed.setdefault(job, now)
        self.last_activity = now

    def on_seen(self, job: str, now: float) -> None:
        if job not in self.sent:
            self.unknown += 1
            return
        self.seen.setdefault(job, []).append(now)
        self.last_activity = now

    @property
    def lost(self) -> list[str]:
        """Tâches que la queue a acceptées, puis qui ne sont jamais ressorties."""
        return [job for job in self.confirmed if job not in self.seen]

    @property
    def unconfirmed(self) -> list[str]:
        """Tâches jamais acceptées ni vues : l'appelant sait qu'il doit réessayer."""
        return [job for job in self.sent if job not in self.confirmed and job not in self.seen]

    @property
    def duplicates(self) -> int:
        return sum(len(times) - 1 for times in self.seen.values())

    def complete(self) -> bool:
        return all(job in self.seen and job in self.confirmed for job in self.sent)

    def latencies(self) -> list[float]:
        return [times[0] - self.sent[job] for job, times in self.seen.items()]

    def recovery(self, fault: Fault) -> float | None:
        """Temps, après la panne, pour écouler tout ce qui était alors en attente."""
        waiting = [
            min(times)
            for job, times in self.seen.items()
            if self.sent[job] <= fault.end and min(times) > fault.end
        ]
        return max(waiting) - fault.end if waiting else 0.0

    def bypassed(self, fault: Fault) -> int:
        """Tâches envoyées puis traitées alors que la queue était injoignable.

        C'est impossible sans contourner la queue : ce compteur sert d'antitriche.
        """
        if fault.kind == "worker_kill":
            return 0
        return sum(
            1 for job, times in self.seen.items() if self.sent[job] > fault.start and min(times) < fault.end
        )

    def timeline(self, origin: float, step: float, until: float) -> list[int]:
        """Nombre de tâches traitées par tranche de `step` secondes, sans compter les doublons."""
        bins = [0] * (int((until - origin) / step) + 1)
        for times in self.seen.values():
            index = int((min(times) - origin) / step)
            if 0 <= index < len(bins):
                bins[index] += 1
        return bins


def promise_kept(guarantee: str, lost: int, duplicates: int) -> bool:
    """La queue tient-elle la garantie que son auteur a déclarée ?"""
    if guarantee == "at-least-once":
        return lost == 0
    if guarantee == "at-most-once":
        return duplicates == 0
    return lost == 0 and duplicates == 0
