import asyncio

import pytest

from faultboard import runner
from faultboard.categories.dataframe import CATEGORY
from faultboard.rig import BenchError, SetupError
from faultboard.scenario import Scenario

MEASURE = Scenario("vitesse", "", "", "measure")


def _attempt(monkeypatch, *outcomes, scenario=None):
    said, remaining = [], list(outcomes)

    async def fake(*_):
        outcome = remaining.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(runner, "run_once", fake)
    return asyncio.run(runner._attempt(said.append, CATEGORY, None, None, scenario or MEASURE, None)), said


def test_un_incident_d_installation_est_reessaye_et_annonce(monkeypatch):
    result, said = _attempt(monkeypatch, SetupError("pas prêt"), "mesure")
    assert result == "mesure" and "pas prêt" in said[0]


def test_une_installation_qui_echoue_deux_fois_arrete_tout(monkeypatch):
    with pytest.raises(SetupError):
        _attempt(monkeypatch, SetupError("un"), SetupError("deux"))


def test_un_echec_pendant_la_mesure_n_est_jamais_reessaye(monkeypatch):
    # Sinon on cacherait une techno qui échoue une fois sur deux.
    with pytest.raises(BenchError):
        _attempt(monkeypatch, BenchError("rien n'aboutit"), "mesure")


def test_trop_peu_de_memoire_pour_demarrer_est_un_resultat(monkeypatch):
    tight = Scenario("m", "", "", "trial", memory="64m", options={"queries": ["top", "join"]})
    run, _ = _attempt(monkeypatch, SetupError("un"), SetupError("deux"), scenario=tight)
    assert run.outcome.counts == {"wrong": 0, "missing": 2} and run.restarts == 1
