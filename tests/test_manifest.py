from pathlib import Path

import pytest

from faultboard import categories
from faultboard.manifest import ManifestError, is_manifest, load
from faultboard.scenario import load as load_scenario

ROOT = Path(__file__).parent.parent
VALID = """
category = "queue"
[tech]
id = "ma-queue"
name = "Ma Queue"
version = "1.0"
url = "https://example.com"
guarantee = "at-least-once"
[service]
image = "redis:8-alpine"
port = 6379
[adapter]
image = "moi/bench"
[adapter.programs]
produce = ["./produce"]
consume = ["./consume"]
"""


def write(folder: Path, text: str, name: str = "faultboard.toml") -> Path:
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path


def read(path: Path):
    manifest = load(path)
    categories.get(manifest.category).check(manifest)
    return manifest


def test_un_dossier_suffit(tmp_path):
    write(tmp_path, VALID)
    manifest = read(tmp_path)
    assert (manifest.id, manifest.service.port, manifest.profile) == ("ma-queue", 6379, "")


@pytest.mark.parametrize(
    ("before", "after", "message"),
    [
        ('category = "queue"', 'category = "inconnue"', "Available: .*queue"),
        ('id = "ma-queue"', 'id = "Ma Queue"', "tech.id"),
        ('"https://example.com"', '"javascript:alert(1)"', "https://"),
        ('"at-least-once"', '"toujours"', "at-most-once"),
        ("port = 6379", 'port = "6379"', "port"),
        ('image = "moi/bench"', 'build = "absent"', "Dockerfile"),
        ('produce = ["./produce"]', 'produce = "./produce"', "list"),
        ('produce = ["./produce"]', "", "produce, consume"),
        ("[adapter.programs]", "[adapter.autre]", "adapter.programs"),
        ('image = "redis:8-alpine"', "", "image"),
        ('image = "redis:8-alpine"', 'image = "--volume=/:/host"', "image reference"),
        ('name = "Ma Queue"', 'name = "Ma Queue"\nnotes = 3', "tech.notes"),
        ("port = 6379", 'port = 6379\ndata = "/a:/b"', "absolute path"),
        ('[service]\nimage = "redis:8-alpine"\nport = 6379', "", "service"),
    ],
)
def test_les_erreurs_disent_quoi_corriger(tmp_path, before, after, message):
    assert before in VALID
    with pytest.raises(ManifestError, match=message):
        read(write(tmp_path, VALID.replace(before, after)))


def test_les_manifestes_du_depot_sont_valides():
    paths = [*ROOT.glob("adapters/*/*/*.toml"), *ROOT.glob("examples/*/faultboard.toml")]
    keys = [(m.category, m.id) for m in map(read, filter(is_manifest, paths))]
    assert len(keys) >= 4 and len(set(keys)) == len(keys)


@pytest.mark.parametrize("category", categories.every(), ids=lambda c: c.id)
def test_chaque_categorie_est_coherente(category):
    scenarios = {s.id: s for s in category.scenarios()}
    metrics = {m.id for m in category.metrics}
    assert len(scenarios) == len(category.scenarios()) > 0
    for headline in category.headlines:
        scenario = scenarios[headline.scenario]
        assert scenario.kind == "measure" and headline.metric in (scenario.metrics or metrics)
    for scenario in scenarios.values():
        assert set(scenario.metrics) <= metrics
        assert set(scenario.crew) | {scenario.target, scenario.pause} <= {*category.roles, ""}
    if category.reference:
        assert read(category.reference).category == category.id


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('fault = "volcan"\nat_unit = 5\nrate = 1', "volcan"),
        ('fault = "service_kill"\nat_unit = 50\nrate = 1', "at_unit"),
        ('fault = "service_kill"\nat_unit = 5', "rate"),
        ('fault = "program_kill"\nat_unit = 5\nrate = 1', "target"),
        ("surprise = 1", "surprise"),
    ],
)
def test_un_scenario_invalide_est_explique(tmp_path, text, message):
    base = 'id = "x"\ntitle = "x"\ndescription = "x"\nkind = "fault"\nunits = 10\n'
    with pytest.raises(ValueError, match=message):
        load_scenario(write(tmp_path, base + text, "x.toml"))
