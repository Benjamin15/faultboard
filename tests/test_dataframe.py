import asyncio
import json
import time

import pytest

from faultboard.categories.dataframe import CATEGORY, QUERIES, DataframeWorkload, same
from faultboard.scenario import Scenario


@pytest.mark.parametrize(
    ("expected", "got", "right"),
    [
        ([["fr", 3, 1.5]], [["fr", 3, 1.5 + 1e-12]], True),
        ([["fr", 3, 1.5]], [["fr", 3, 1.5001]], False),
        ([1.0], [1], True),
        # Un identifiant arrondi par un nombre à virgule, et une somme qui a débordé.
        ([4_000_000_000_000_000_001], [4e18], False),
        ([6_000_000_000], [1_705_032_704], False),
        ([1, 2], [1], False),
        ([1.5], [None], False),
        ([1.5], None, False),
    ],
)
def test_une_reponse_est_juste_ou_fausse(expected, got, right):
    assert same(expected, got) is right


class Program:
    """Un programme d'auteur imaginaire : une réaction par question."""

    def __init__(self, *reactions):
        self.reactions = list(reactions)

    def write(self, role, lines, index=0):
        query = json.loads(lines[0])
        reaction = self.reactions.pop(0)
        if reaction == "tué":
            self.workload.on_restart(role, index)
        else:
            self.workload.on_line(role, json.dumps({"id": query["id"]} | reaction), time.perf_counter())


def play(*reactions, **options):
    program = Program(*reactions)
    workload = DataframeWorkload(Scenario("essai", "", "", "trial", options=options), program)
    program.workload = workload
    for number in range(len(reactions)):
        item = {"query": {"id": f"top-{number}", "query": "top"}, "answer": [number]}
        workload.on_line("data", json.dumps(item), 0.0)
    asyncio.run(workload.play())
    return workload.outcome(0.0, None)


def test_chaque_question_est_comptee_une_fois():
    outcome = play({"answer": [0]}, {"answer": [99]}, "tué", {"error": "mémoire"}, {"answer": [4]})
    assert outcome.counts == {"wrong": 1, "missing": 2}
    assert len(outcome.completions) == 2


def test_le_premier_tour_n_est_pas_chronometre():
    outcome = play({"answer": [0]}, {"answer": [1]}, warmup=1, queries=["top"])
    assert len(outcome.completions) == 2 and set(outcome.metrics) == {"top", "speed"}


def test_ne_pas_demarrer_c_est_ne_repondre_a_rien():
    tight = Scenario("m", "", "", "trial", memory="64m", options={"queries": ["top", "join"]})
    assert CATEGORY.unstarted(tight) == {"wrong": 0, "missing": 2}
    assert not CATEGORY.kept("exact", CATEGORY.unstarted(tight))


def test_les_trois_tailles_mesurent_les_memes_operations():
    sizes = [scenario for scenario in CATEGORY.scenarios() if scenario.kind == "measure"]
    assert [scenario.options["rows"] for scenario in sizes] == [100_000, 1_000_000, 10_000_000]
    assert not any(scenario.metrics or "queries" in scenario.options for scenario in sizes)
    assert {metric.id for metric in CATEGORY.metrics} == {"speed", *QUERIES}


def test_les_epreuves_de_justesse_sont_bien_piegees():
    # Une épreuve sans son piège serait réussie par tout le monde, et personne ne le verrait.
    trials = {scenario.id: scenario.options for scenario in CATEGORY.scenarios() if scenario.kind == "trial"}
    assert trials["grands-identifiants"]["wide_ids"] is True
    assert trials["grandes-sommes"]["large_quantities"] is True
