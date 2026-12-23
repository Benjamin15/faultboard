"""Ce qu'une famille de technos doit définir pour être testée.

Le cœur s'occupe du reste : conteneurs, isolation, pannes, répétitions, comparaison avec
la référence, rapport et envoi. Le site et la réception des résultats lisent seulement ce
que la catégorie déclare, donc ajouter une catégorie ne demande d'y changer aucune ligne.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol

from .manifest import Manifest, ManifestError
from .scenario import Scenario, load_all


@dataclass(frozen=True)
class Unit:
    """L'unité de travail : une écriture, un document, une requête…"""

    one: str
    many: str


@dataclass(frozen=True)
class Metric:
    """Un chiffre produit par les scénarios de type « measure »."""

    id: str
    label: str
    unit: str
    better: str = "higher"  # ou "lower"
    digits: int = 0
    # "ratio" : comparé à la référence, pour ce qui dépend de la machine (vitesse).
    # "value" : comparé tel quel, pour ce qui n'en dépend pas (taux d'erreur, rappel).
    ranked_by: str = "ratio"


@dataclass(frozen=True)
class Count:
    """Un compteur d'anomalies, affiché quand il n'est pas nul."""

    id: str
    one: str
    many: str
    bad: bool = False  # True pour une vraie perte, mise en évidence


@dataclass(frozen=True)
class Headline:
    """Un critère de classement : tel chiffre de tel scénario."""

    label: str
    scenario: str
    metric: str


@dataclass(frozen=True)
class Fault:
    """Fenêtre pendant laquelle la panne a été appliquée (horloge du banc)."""

    kind: str
    start: float
    end: float


@dataclass
class Outcome:
    """Ce qu'un passage a donné."""

    counts: dict[str, int]
    metrics: dict[str, float] = field(default_factory=dict)
    completions: list[float] = field(default_factory=list)  # instant où chaque unité a abouti
    recovery_s: float = 0.0  # temps, après la panne, pour rattraper ce qui attendait
    bypassed: int = 0  # unités abouties pendant que le service était injoignable : triche


class Programs(Protocol):
    """Ce que le cœur offre à une charge pour parler aux programmes de l'auteur."""

    def write(self, role: str, lines: list[str], index: int = 0) -> None: ...


class Workload(ABC):
    """La charge d'un passage : elle parle aux programmes et tient les comptes.

    Les programmes ne donnent jamais de chiffres. Ils font passer des lignes de texte,
    que la charge horodate et vérifie.
    """

    def __init__(self, scenario: Scenario, programs: Programs) -> None:
        self.scenario = scenario
        self.programs = programs
        self.last_activity = 0.0

    def env(self) -> dict[str, str]:
        """Variables d'environnement en plus de FB_HOST et FB_PORT."""
        return {}

    @abstractmethod
    def issue(self, count: int, now: float) -> None:
        """Envoie les `count` prochaines unités de travail."""

    @abstractmethod
    def on_line(self, role: str, line: str, now: float) -> None:
        """Un programme a écrit une ligne."""

    def on_restart(self, role: str, index: int) -> None:  # noqa: B027 (facultatif)
        """Un programme planté est de nouveau prêt. Il faut peut-être lui renvoyer du travail."""

    @abstractmethod
    def settled(self) -> bool:
        """Tout ce qui était attendu est-il arrivé ?"""

    async def verify(self) -> None:  # noqa: B027 (facultatif)
        """Contrôle final, une fois la charge passée. Par exemple, tout relire."""

    @abstractmethod
    def outcome(self, origin: float, fault: Fault | None) -> Outcome:
        """Fait les comptes."""


class Category(ABC):
    id: str
    name: str
    tagline: str  # une phrase pour le site
    unit: Unit
    roles: tuple[str, ...]  # programmes à fournir, dans l'ordre de démarrage
    guarantees: dict[str, str]  # promesse annoncée -> texte lisible
    metrics: tuple[Metric, ...] = ()
    counts: tuple[Count, ...] = ()
    headlines: tuple[Headline, ...] = ()
    needs_service: bool = True  # False pour une librairie, qui n'a pas de serveur
    folder: Path  # contient scenarios/
    reference: Path | None = None  # manifeste de la techno de référence

    @abstractmethod
    def workload(self, scenario: Scenario, programs: Programs) -> Workload: ...

    @abstractmethod
    def kept(self, guarantee: str, counts: dict[str, int]) -> bool:
        """La techno tient-elle la promesse que son auteur a annoncée ?"""

    @abstractmethod
    def contract(self) -> Scenario:
        """Petite charge sans panne, pour vérifier en quelques secondes que tout est branché."""

    def scenarios(self) -> list[Scenario]:
        return load_all(self.folder / "scenarios")

    def check(self, manifest: Manifest) -> None:
        """Contrôle ce qui, dans un manifeste, dépend de la catégorie."""
        if manifest.guarantee not in self.guarantees:
            raise ManifestError(f"tech.guarantee doit valoir {', '.join(self.guarantees)}")
        if set(manifest.programs) != set(self.roles):
            raise ManifestError(f"[adapter.programs] doit définir exactement : {', '.join(self.roles)}")
        if self.needs_service and manifest.service is None:
            raise ManifestError("section [service] manquante")

    def describe(self) -> dict:
        """Tout ce que le site et le rapport doivent savoir pour afficher un résultat."""
        return {
            "id": self.id,
            "name": self.name,
            "tagline": self.tagline,
            "unit": asdict(self.unit),
            "headlines": [asdict(headline) for headline in self.headlines],
        }


def quantile(ordered: list[float], q: float) -> float:
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


# Les trois chiffres de vitesse dont la plupart des catégories ont besoin.
def speed_metrics(unit: Unit) -> tuple[Metric, ...]:
    return (
        Metric("throughput", "Débit", f"{unit.many}/s"),
        Metric("p50", "Latence médiane", "ms", better="lower", digits=1),
        Metric("p99", "Latence au 99e centile", "ms", better="lower", digits=1),
    )


def speed(latencies: list[float], completions: list[float], origin: float) -> dict[str, float]:
    if not completions:
        return {}
    ordered = sorted(latencies)
    return {
        "throughput": len(completions) / (max(completions) - origin),
        "p50": quantile(ordered, 0.50) * 1000,
        "p99": quantile(ordered, 0.99) * 1000,
    }
