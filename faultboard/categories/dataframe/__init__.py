"""Dataframes : les mêmes questions, posées aux mêmes fichiers.

Une librairie n'a pas de réseau à couper. Ses vraies pannes sont ailleurs : manquer de mémoire,
et surtout répondre faux sans prévenir. La catégorie fabrique donc des données dont elle connaît
les réponses, et compare.
"""

from __future__ import annotations

import asyncio
import json
import math
import secrets
import statistics
import time
from pathlib import Path

from ...category import Category, Count, Headline, Metric, Outcome, Tool, Unit, Workload
from ...scenario import Scenario
from ...text import both

HERE = Path(__file__).resolve().parent
PATIENCE = 120.0  # au-delà, une question reste sans réponse

QUERIES = {
    "filter": both("Filter", "Filtrer"),
    "group": both("Group, few groups", "Grouper, peu de groupes"),
    "top": both("Group, many groups", "Grouper, beaucoup de groupes"),
    "join": both("Join", "Joindre"),
    "latest": both("Last row of each group", "Dernière ligne par groupe"),
    "distinct": both("Count distinct values", "Compter les valeurs distinctes"),
    "pivot": both("Pivot table", "Tableau croisé"),
    "rolling": both("Moving average", "Moyenne mobile"),
    "text": both("Split text", "Découper du texte"),
    "csv": both("Read a CSV", "Lire un CSV"),
}


class DataframeWorkload(Workload):
    """Pose les questions une par une, chronomètre et corrige les réponses."""

    paced = False

    def __init__(self, scenario, stage) -> None:
        super().__init__(scenario, stage)
        self.exam: list[dict] = []  # les questions et leurs bonnes réponses
        self.events: asyncio.Queue[tuple[str, dict, float]] = asyncio.Queue()
        self.times: dict[str, list[float]] = {}
        self.counts = {"wrong": 0, "missing": 0}
        self.completions: list[float] = []

    def tool_env(self, name: str) -> dict[str, str]:
        options = {"queries": list(QUERIES), "rounds": 1} | self.scenario.options
        return {"FB_SEED": str(secrets.randbits(32)), "FB_OPTIONS": json.dumps(options)}

    def on_line(self, role: str, line: str, now: float) -> None:
        if role == "data":
            self.exam.append(json.loads(line))
        else:
            self.events.put_nowait(("line", json.loads(line), now))

    def on_restart(self, role: str, index: int) -> None:
        self.events.put_nowait(("restart", {}, time.perf_counter()))

    async def play(self) -> None:
        warmup = self.scenario.options.get("warmup", 0) * len(self.scenario.options.get("queries", QUERIES))
        for number, item in enumerate(self.exam):
            start = time.perf_counter()
            self.stage.write("query", [json.dumps(item["query"])])
            try:
                event, reply, now = await asyncio.wait_for(self.events.get(), PATIENCE)
            except TimeoutError:  # bloqué : les questions suivantes n'auraient pas plus de chance
                self.counts["missing"] += len(self.exam) - number
                return
            if event == "restart" or "error" in reply:
                self.counts["missing"] += 1
            elif reply["id"] != item["query"]["id"] or not same(item["answer"], reply["answer"]):
                self.counts["wrong"] += 1
            else:
                self.completions.append(now)
                if number >= warmup:
                    self.times.setdefault(item["query"]["query"], []).append(now - start)

    def outcome(self, origin, fault) -> Outcome:
        medians = {name: statistics.median(times) * 1000 for name, times in self.times.items()}
        metrics = dict(medians)
        if medians:
            # Moyenne géométrique : aller deux fois plus vite compte autant sur chaque question.
            metrics["speed"] = 1000 / statistics.geometric_mean(medians.values())
        return Outcome(self.counts, metrics, self.completions)


def same(expected: object, got: object) -> bool:
    """Les entiers et les textes à l'identique, les nombres à virgule à un milliardième près."""
    if isinstance(expected, list):
        return (
            isinstance(got, list)
            and len(got) == len(expected)
            and all(same(a, b) for a, b in zip(expected, got, strict=True))
        )
    if isinstance(expected, float):
        return isinstance(got, int | float) and math.isclose(expected, got, rel_tol=1e-9)
    return expected == got


class Dataframe(Category):
    id = "dataframe"
    name = both("Dataframes", "Dataframes")
    tagline = both(
        "The same ten questions asked to the same files. We count the wrong answers, "
        "and those that never come because memory runs out.",
        "Les mêmes dix questions posées aux mêmes fichiers. On compte les réponses fausses, "
        "et celles qui n'arrivent jamais faute de mémoire.",
    )
    unit = Unit(both("question", "question"), both("questions", "questions"))
    roles = ("query",)
    guarantees = {"exact": both("the exact answer to every question", "la réponse exacte à chaque question")}
    metrics = (
        Metric("speed", both("Speed", "Vitesse"), both("questions/s", "questions/s"), digits=1),
        *(Metric(name, label, "ms", better="lower", digits=1) for name, label in QUERIES.items()),
    )
    counts = (
        Count(
            "wrong",
            both("wrong answer", "réponse fausse"),
            both("wrong answers", "réponses fausses"),
            bad=True,
        ),
        Count(
            "missing",
            both("question without an answer", "question sans réponse"),
            both("questions without an answer", "questions sans réponse"),
            bad=True,
        ),
    )
    headlines = (
        Headline(both("Small", "Petit"), "petit", "speed"),
        Headline(both("Medium", "Moyen"), "moyen", "speed"),
        Headline(both("Large", "Grand"), "grand", "speed"),
    )
    needs_service = False
    tools = {"data": Tool("setup", HERE / "data", ("python", "/generate.py"))}
    scratch = True
    folder = HERE
    reference = HERE.parents[2] / "adapters" / "dataframe" / "pandas"

    def workload(self, scenario, stage) -> DataframeWorkload:
        return DataframeWorkload(scenario, stage)

    def kept(self, guarantee: str, counts: dict[str, int]) -> bool:
        return not any(counts.values())

    def unstarted(self, scenario: Scenario) -> dict[str, int]:
        options = scenario.options
        return {"wrong": 0, "missing": len(options.get("queries", QUERIES)) * options.get("rounds", 1)}

    def contract(self) -> Scenario:
        options = {"rows": 50_000, "rounds": 2}
        return Scenario("contract", "Contract", "", "trial", memory="4g", options=options)


CATEGORY = Dataframe()
