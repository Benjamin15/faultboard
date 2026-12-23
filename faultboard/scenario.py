"""Un scénario : une charge, et éventuellement une panne. C'est un simple fichier TOML."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .text import Text, is_text

FAULTS = ("network_stall", "network_reset", "service_kill", "power_cut", "program_kill")


@dataclass(frozen=True)
class Scenario:
    id: str
    title: Text
    description: Text
    # "measure" : on compare des chiffres.
    # "fault" : on vérifie une promesse pendant une panne, provoquée à un instant précis.
    # "trial" : on vérifie une promesse dans des conditions difficiles du début à la fin.
    kind: str
    units: int = 0  # nombre d'unités de travail envoyées
    rate: float | None = None  # unités par seconde ; None = aussi vite que possible
    repeats: int = 3
    quick: bool = True  # fait-il partie du passage rapide ?
    crew: dict[str, int] = field(default_factory=dict, hash=False)  # exemplaires par rôle (1 par défaut)
    metrics: tuple[str, ...] = ()  # chiffres qui ont un sens ici (tous par défaut)
    memory: str = ""  # mémoire laissée à ce qu'on teste, par exemple "512m"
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
        raise ValueError(f"{path.name}: {error}") from None
    if not is_text(scenario.title) or not is_text(scenario.description):
        raise ValueError(f"{path.name}: title and description must be text, or a table with en and fr")
    if scenario.kind not in ("measure", "fault", "trial"):
        raise ValueError(f"{path.name}: kind must be measure, fault or trial")
    if scenario.fault and scenario.kind != "fault":
        raise ValueError(f"{path.name}: only a scenario of kind fault can have a fault")
    if scenario.memory and not re.fullmatch(r"[1-9][0-9]*[mg]", scenario.memory):
        raise ValueError(f"{path.name}: memory must look like 512m or 2g")
    if scenario.kind == "fault":
        if scenario.fault not in FAULTS:
            raise ValueError(f"{path.name}: unknown fault '{scenario.fault}'")
        if not 0 < scenario.at_unit < scenario.units:
            raise ValueError(f"{path.name}: at_unit must fall while work is being sent")
        if scenario.rate is None:
            raise ValueError(f"{path.name}: a fault needs a steady pace (rate)")
        if (scenario.fault == "program_kill") != bool(scenario.target):
            raise ValueError(f"{path.name}: target goes with program_kill, and only with it")
    return scenario
