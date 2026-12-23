"""Un scénario : une charge, et éventuellement une panne. C'est un simple fichier TOML."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

FAULTS = ("network_stall", "network_reset", "service_kill", "power_cut", "program_kill")


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    description: str
    kind: str  # "measure" : on compare des chiffres ; "fault" : on vérifie une promesse
    units: int  # nombre d'unités de travail envoyées
    short: str = ""  # titre court pour les petits écrans
    rate: float | None = None  # unités par seconde ; None = aussi vite que possible
    repeats: int = 3
    quick: bool = True  # fait-il partie du passage rapide ?
    crew: dict[str, int] = field(default_factory=dict, hash=False)  # exemplaires par rôle (1 par défaut)
    metrics: tuple[str, ...] = ()  # chiffres qui ont un sens ici (tous par défaut)
    options: dict = field(default_factory=dict, hash=False)  # réglages propres à la catégorie
    # Panne
    fault: str = ""
    at_unit: int = 0  # déclenchement, en nombre d'unités envoyées
    duration: float = 0.0
    target: str = ""  # program_kill : rôle dont un exemplaire est tué
    pause: str = ""  # rôle mis en pause juste avant la panne, pour accumuler du retard
    pause_s: float = 0.0


def load_all(folder: Path) -> list[Scenario]:
    return [load(path) for path in sorted(folder.glob("*.toml"))]


def load(path: Path) -> Scenario:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    try:
        scenario = Scenario(**data | {"metrics": tuple(data.get("metrics", ()))})
    except TypeError as error:
        raise ValueError(f"{path.name} : {error}") from None
    if scenario.kind not in ("measure", "fault"):
        raise ValueError(f"{path.name} : kind doit valoir measure ou fault")
    if scenario.kind == "fault":
        if scenario.fault not in FAULTS:
            raise ValueError(f"{path.name} : panne inconnue « {scenario.fault} »")
        if not 0 < scenario.at_unit < scenario.units:
            raise ValueError(f"{path.name} : at_unit doit tomber pendant l'envoi")
        if scenario.rate is None:
            raise ValueError(f"{path.name} : une panne demande un rythme régulier (rate)")
        if (scenario.fault == "program_kill") != bool(scenario.target):
            raise ValueError(f"{path.name} : target va avec program_kill, et seulement avec lui")
    return scenario
