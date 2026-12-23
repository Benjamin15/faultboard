import asyncio
import json

import pytest

from faultboard.categories.rest import CATEGORY, RestWorkload
from faultboard.manifest import ManifestError, load
from faultboard.scenario import Scenario

REPLY = {"ok": 5, "wrong": 0, "lost": 0, "late": 0, "accepted": 0, "seconds": 2, "p50_ms": 1, "p99_ms": 3}


class Stage:
    """Le client du banc, remplacé par des réponses toutes prêtes."""

    def __init__(self, **anomalies):
        self.anomalies, self.log = anomalies, []

    def write(self, role, lines, index=0):
        order = json.loads(lines[0])
        self.log.append(order["do"])
        answers = [{"done": order["do"]} | REPLY | self.anomalies]
        if order["do"] == "inflight":
            answers.insert(0, {"done": "sent"})
        for answer in answers:
            self.workload.on_line(role, json.dumps(answer), 0.0)

    async def stop_service(self):
        self.log.append("arrêt")

    async def service_memory(self):
        return 42.0

    async def service_cpu(self, seconds):
        return 0.5


def play(kind="trial", options=None, metrics=(), **anomalies):
    stage = Stage(**anomalies)
    stage.workload = RestWorkload(Scenario("essai", "", "", kind, options=options, metrics=metrics), stage)
    asyncio.run(stage.workload.play())
    return stage.workload.outcome(0.0, None), stage.log


def test_une_mesure_donne_un_debit_et_une_memoire():
    outcome, _ = play("measure", {"do": "load", "what": "orders", "connections": 4, "seconds": 2})
    assert outcome.metrics == {"throughput": 2.5, "p50": 1, "p99": 3, "memory": 42.0}


def test_le_debit_par_coeur_divise_par_le_processeur_consomme():
    options = {"do": "load", "what": "orders", "connections": 4, "seconds": 2, "warmup": 0}
    outcome, _ = play("measure", options, metrics=("per_core",))
    assert outcome.metrics["per_core"] == 5.0


@pytest.mark.parametrize("anomaly", ["lost", "wrong", "late", "accepted"])
def test_une_seule_anomalie_rompt_la_promesse(anomaly):
    outcome, _ = play(options={"do": "burst", "connections": 4}, **{anomaly: 1})
    assert outcome.counts[anomaly] == 1 and not CATEGORY.kept("reliable", outcome.counts)


def test_le_service_chauffe_puis_les_connexions_sont_prises_avant_la_charge():
    _, log = play(options={"heat": 1, "block": "slow", "held": 3, "do": "pace", "rate": 10, "seconds": 1})
    assert log == ["load", "block", "pace"]


def test_le_redeploiement_arrete_le_service_pendant_les_requetes():
    outcome, log = play(options={"do": "redeploy", "connections": 8})
    assert log == ["inflight", "arrêt"] and CATEGORY.kept("reliable", outcome.counts)


def test_l_auteur_ne_fournit_que_son_service(tmp_path):
    text = """
category = "rest"
tech = { id = "api", name = "Mon API", version = "1", url = "https://exemple.com", guarantee = "reliable" }
service = { image = "mon-api:1", port = 8000 }
"""
    path = tmp_path / "faultboard.toml"
    path.write_text(text, encoding="utf-8")
    CATEGORY.check(load(path))
    path.write_text(text + 'adapter = { image = "x:1", programs = { client = ["x"] } }\n', encoding="utf-8")
    with pytest.raises(ManifestError, match="remove the section"):
        CATEGORY.check(load(path))
