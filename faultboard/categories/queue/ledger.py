"""Le registre d'une file : ce qui a été envoyé, ce qui a été confirmé, ce qui est ressorti."""

from __future__ import annotations

from dataclasses import dataclass, field

from ...category import Fault


@dataclass
class Ledger:
    sent: dict[str, float] = field(default_factory=dict)
    confirmed: dict[str, float] = field(default_factory=dict)
    seen: dict[str, list[float]] = field(default_factory=dict)
    unknown: int = 0

    def on_confirmed(self, job: str, now: float) -> None:
        if job in self.sent:
            self.confirmed.setdefault(job, now)
        else:
            self.unknown += 1

    def on_seen(self, job: str, now: float) -> None:
        if job in self.sent:
            self.seen.setdefault(job, []).append(now)
        else:
            self.unknown += 1

    def complete(self) -> bool:
        return len(self.confirmed) == len(self.sent) == len(self.seen)

    def counts(self) -> dict[str, int]:
        return {
            # Acceptées par la file, puis jamais ressorties : les vraies pertes.
            "lost": sum(job not in self.seen for job in self.confirmed),
            "duplicates": sum(len(times) - 1 for times in self.seen.values()),
            # Jamais acceptées ni vues : l'appelant sait qu'il doit réessayer.
            "refused": sum(job not in self.confirmed and job not in self.seen for job in self.sent),
            "unknown": self.unknown,
        }

    def completions(self) -> list[float]:
        return [min(times) for times in self.seen.values()]

    def latencies(self) -> list[float]:
        return [min(times) - self.sent[job] for job, times in self.seen.items()]

    def recovery(self, fault: Fault) -> float:
        """Temps, après la panne, pour écouler tout ce qui était alors en attente."""
        waiting = [
            min(times)
            for job, times in self.seen.items()
            if self.sent[job] <= fault.end and min(times) > fault.end
        ]
        return max(waiting) - fault.end if waiting else 0.0

    def bypassed(self, fault: Fault) -> int:
        """Tâches envoyées puis traitées pendant que la file était injoignable.

        C'est impossible sans la contourner : ce compteur sert d'antitriche.
        """
        return sum(
            self.sent[job] > fault.start and min(times) < fault.end for job, times in self.seen.items()
        )
