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
from .text import Text, both, pick


@dataclass(frozen=True)
class Unit:
    """L'unité de travail : une écriture, un document, une requête…"""

    one: Text
    many: Text


@dataclass(frozen=True)
class Metric:
    """Un chiffre produit par les scénarios de type « measure »."""

    id: str
    label: Text
    unit: Text
    better: str = "higher"  # ou "lower"
    digits: int = 0
    # "ratio" : comparé à la référence, pour ce qui dépend de la machine (vitesse).
    # "value" : comparé tel quel, pour ce qui n'en dépend pas (taux d'erreur, rappel).
    ranked_by: str = "ratio"


@dataclass(frozen=True)
class Count:
    """Un compteur d'anomalies, affiché quand il n'est pas nul."""

    id: str
    one: Text
    many: Text
    bad: bool = False  # True pour une vraie perte, mise en évidence


@dataclass(frozen=True)
class Headline:
    """Un critère de classement : tel chiffre de tel scénario."""

    label: Text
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


@dataclass(frozen=True)
class Tool:
    """Un programme fourni par la catégorie, et non par l'auteur.

    - "setup" : remplit le dossier /data, puis se termine. Les programmes le voient en lecture seule.
    - "backend" : tourne à côté du service, qui le joint par le nom de l'outil (une dépendance).
    - "client" : parle au service de l'extérieur, comme le ferait un programme d'auteur.

    On lui parle comme à un programme d'auteur : des lignes sur stdin et stdout.
    """

    place: str
    build: Path
    command: tuple[str, ...]


class Stage(Protocol):
    """Ce que le cœur offre à une charge."""

    def write(self, role: str, lines: list[str], index: int = 0) -> None: ...

    async def stop_service(self) -> None:
        """Demande au service de s'arrêter proprement, comme un redéploiement."""

    async def service_memory(self) -> float:
        """Mémoire occupée par le service en ce moment, en Mo."""

    async def service_cpu(self, seconds: float) -> float:
        """Nombre de processeurs occupés par le service, en moyenne, pendant les secondes qui viennent."""


class Workload(ABC):
    """La charge d'un passage : elle parle aux programmes et tient les comptes.

    Les programmes ne donnent jamais de chiffres. Ils font passer des lignes de texte,
    que la charge horodate et vérifie.

    Par défaut (`paced`), le cœur appelle `issue` au rythme du scénario et déclenche la panne.
    Une charge qui a son propre déroulement met `paced = False` et écrit `play`.
    """

    paced = True

    def __init__(self, scenario: Scenario, stage: Stage) -> None:
        self.scenario = scenario
        self.stage = stage
        self.last_activity = 0.0

    def env(self) -> dict[str, str]:
        """Variables des programmes de l'auteur, en plus de FB_HOST, FB_PORT et FB_MEMORY_MB."""
        return {}

    def service_env(self) -> dict[str, str]:
        """Variables du service, en plus de celles de son manifeste et de FB_CPUS."""
        return {}

    def tool_env(self, name: str) -> dict[str, str]:
        """Variables d'un outil de la catégorie."""
        return {}

    def issue(self, count: int, now: float) -> None:
        """Envoie les `count` prochaines unités de travail."""
        raise NotImplementedError

    async def play(self) -> None:
        """Déroule toute la charge, quand elle n'est pas `paced`."""
        raise NotImplementedError

    @abstractmethod
    def on_line(self, role: str, line: str, now: float) -> None:
        """Un programme a écrit une ligne."""

    def on_restart(self, role: str, index: int) -> None:  # noqa: B027 (facultatif)
        """Un programme planté est de nouveau prêt. Il faut peut-être lui renvoyer du travail."""

    def settled(self) -> bool:
        """Tout ce qui était attendu est-il arrivé ?"""
        return True

    async def verify(self) -> None:  # noqa: B027 (facultatif)
        """Contrôle final, une fois la charge passée. Par exemple, tout relire."""

    @abstractmethod
    def outcome(self, origin: float, fault: Fault | None) -> Outcome:
        """Fait les comptes."""


class Category(ABC):
    id: str
    name: Text
    tagline: Text  # une phrase pour le site
    unit: Unit
    guarantees: dict[str, Text]  # promesse annoncée -> texte lisible
    roles: tuple[str, ...] = ()  # programmes que l'auteur doit fournir, dans l'ordre de démarrage
    metrics: tuple[Metric, ...] = ()
    counts: tuple[Count, ...] = ()
    headlines: tuple[Headline, ...] = ()
    needs_service: bool = True  # False pour une librairie, qui n'a pas de serveur
    tools: dict[str, Tool] = {}  # programmes fournis par la catégorie
    split_cpus: bool = False  # le service et le reste sur des processeurs différents
    scratch: bool = False  # donne aux programmes un dossier /scratch sur le disque
    folder: Path  # contient scenarios/
    reference: Path | None = None  # manifeste de la techno de référence

    @abstractmethod
    def workload(self, scenario: Scenario, stage: Stage) -> Workload: ...

    @abstractmethod
    def kept(self, guarantee: str, counts: dict[str, int]) -> bool:
        """La techno tient-elle la promesse que son auteur a annoncée ?"""

    @abstractmethod
    def contract(self) -> Scenario:
        """Petite charge sans panne, pour vérifier en quelques secondes que tout est branché."""

    def unstarted(self, scenario: Scenario) -> dict[str, int]:
        """Les comptes d'une épreuve si dure que la techno n'a même pas pu démarrer."""
        raise NotImplementedError

    def scenarios(self) -> list[Scenario]:
        return load_all(self.folder / "scenarios")

    def check(self, manifest: Manifest) -> None:
        """Contrôle ce qui, dans un manifeste, dépend de la catégorie."""
        if manifest.guarantee not in self.guarantees:
            raise ManifestError(f"tech.guarantee must be one of: {', '.join(self.guarantees)}")
        if not self.roles and manifest.programs:
            raise ManifestError("this category provides every program: remove the section [adapter]")
        if set(manifest.programs) != set(self.roles):
            raise ManifestError(f"[adapter.programs] must define exactly: {', '.join(self.roles)}")
        if self.needs_service and manifest.service is None:
            raise ManifestError("missing section [service]")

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
    per_second = both(*(f"{pick(unit.many, language)}/s" for language in ("en", "fr")))
    return (
        Metric("throughput", both("Throughput", "Débit"), per_second),
        Metric("p50", both("Median latency", "Latence médiane"), "ms", better="lower", digits=1),
        Metric(
            "p99", both("99th percentile latency", "Latence au 99e centile"), "ms", better="lower", digits=1
        ),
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
