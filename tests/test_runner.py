import asyncio

import pytest

from faultboard import runner
from faultboard.rig import BenchError, SetupError


def _attempt(monkeypatch, *outcomes):
    said, remaining = [], list(outcomes)

    async def fake(*_):
        outcome = remaining.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(runner, "run_once", fake)
    return asyncio.run(runner._attempt(said.append)), said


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
