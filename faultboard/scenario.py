"""Chargement des scénarios : une charge, et éventuellement une panne."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

FAULTS = ("none", "network_stall", "network_reset", "worker_kill", "queue_kill")
FOLDER = Path(__file__).parent / "scenarios"


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    description: str
    kind: str  # "speed" ou "fault"
    jobs: int
    rate: float | None = None  # tâches par seconde ; None = aussi vite que possible
    workers: int = 2
    work_ms: int = 0
    repeats: int = 3
    fault: str = "none"
    at_job: int = 0
    duration: float = 0.0
    backlog_s: float = 0.0  # pause des workers juste avant la panne, pour remplir la queue


def load_all(folder: Path = FOLDER) -> list[Scenario]:
    return [load(path) for path in sorted(folder.glob("*.toml"))]


def load(path: Path) -> Scenario:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    scenario = Scenario(**data)
    if scenario.fault not in FAULTS:
        raise ValueError(f"{path.name} : panne inconnue « {scenario.fault} »")
    if scenario.kind not in ("speed", "fault"):
        raise ValueError(f"{path.name} : kind doit valoir speed ou fault")
    if scenario.kind == "fault" and not 0 < scenario.at_job < scenario.jobs:
        raise ValueError(f"{path.name} : at_job doit tomber pendant l'envoi")
    return scenario
