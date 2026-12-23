"""Le cœur doit rester générique : ces tests échouent dès qu'une catégorie s'y infiltre."""

import asyncio
import json
import re
import shutil
from pathlib import Path

import pytest

from faultboard import runner
from faultboard.manifest import load
from faultboard.report import render
from tests.mini_kv import CATEGORY as KV

ROOT = Path(__file__).parent.parent
SHARED = [
    *ROOT.glob("faultboard/*.py"),
    ROOT / "site" / "app.js",
    ROOT / "supabase" / "functions" / "submit" / "submission.ts",
    ROOT / "supabase" / "functions" / "submit" / "index.ts",
]


@pytest.mark.parametrize("path", SHARED, ids=lambda path: path.name)
def test_aucune_categorie_dans_le_code_partage(path):
    text = path.read_text(encoding="utf-8").replace("asyncio.Queue", "")
    words = "queue|produce|consume|worker|tâche|doublon|redis|postgres|dataframe|pandas|parquet"
    assert not re.findall(words, text, re.IGNORECASE)


@pytest.fixture(scope="module")
def result(tmp_path_factory) -> dict:
    if not shutil.which("docker"):
        pytest.skip("Docker est nécessaire")
    manifest = load(ROOT / "tests" / "mini_kv")
    logs = tmp_path_factory.mktemp("logs")
    asyncio.run(runner.check(KV, manifest, logs))
    return asyncio.run(runner.bench(KV, manifest, None, logs))


@pytest.mark.docker
def test_une_categorie_tres_differente_passe_sans_toucher_au_coeur(result):
    assert result["category"]["unit"] == {
        "one": {"en": "write", "fr": "écriture"},
        "many": {"en": "writes", "fr": "écritures"},
    }
    writing, killed = result["scenarios"]
    kept = next(metric for metric in writing["metrics"] if metric["id"] == "kept")
    assert kept["value"] == 100 and kept["ranked_by"] == "value"
    # Redis sans journal prétend ici être durable : le banc doit le démasquer.
    assert killed["counts"][0]["value"] > 0
    assert (killed["kept"], result["kept"], result["faults"]) == (False, 0, 1)
    assert sum(killed["timeline"]["done"]) == 400


@pytest.mark.docker
def test_le_rapport_et_la_reception_l_acceptent(result):
    text = render([result], "fr")
    assert "Stockage clé-valeur" in text and "écritures perdues" in text and "promesse rompue" in text
    text = render([result], "en")
    assert "Key-value stores" in text and "lost writes" in text and "promise broken" in text
    # Le même résultat est relu par les tests de la fonction Supabase.
    stored = json.loads((ROOT / "tests" / "fixtures" / "kv.json").read_text(encoding="utf-8"))
    assert _shape(stored) == _shape(result)


def _shape(value):
    """La forme d'un résultat, sans ses valeurs."""
    if isinstance(value, dict):
        return {key: _shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_shape(value[0])] if value else []
    return "nombre" if isinstance(value, int | float) else type(value).__name__
