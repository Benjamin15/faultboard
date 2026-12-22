from pathlib import Path

import pytest

from faultboard.manifest import ManifestError, load
from faultboard.scenario import load_all

ROOT = Path(__file__).parent.parent
VALID = """
[queue]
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
produce = ["./produce"]
consume = ["./consume"]
"""


def write(folder: Path, text: str) -> Path:
    path = folder / "faultboard.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_un_dossier_suffit(tmp_path):
    write(tmp_path, VALID)
    manifest = load(tmp_path)
    assert (manifest.id, manifest.port, manifest.profile) == ("ma-queue", 6379, "default")


@pytest.mark.parametrize(
    ("before", "after", "message"),
    [
        ('id = "ma-queue"', 'id = "Ma Queue"', "queue.id"),
        ('"https://example.com"', '"javascript:alert(1)"', "https://"),
        ('"at-least-once"', '"toujours"', "guarantee"),
        ("port = 6379", 'port = "6379"', "port"),
        ('image = "moi/bench"', 'build = "absent"', "Dockerfile"),
        ('produce = ["./produce"]', 'produce = "./produce"', "liste"),
        ("[adapter]", "[adaptateur]", "adapter"),
        ('image = "redis:8-alpine"', "", "image"),
        ('image = "redis:8-alpine"', 'image = "--volume=/:/host"', "référence d'image"),
    ],
)
def test_les_erreurs_disent_quoi_corriger(tmp_path, before, after, message):
    assert before in VALID
    with pytest.raises(ManifestError, match=message):
        load(write(tmp_path, VALID.replace(before, after)))


def test_les_manifestes_du_depot_sont_valides():
    paths = [*ROOT.glob("adapters/*/*.toml"), *ROOT.glob("examples/*/faultboard.toml")]
    ids = [load(path).id for path in paths]
    assert len(ids) >= 4 and len(set(ids)) == len(ids)


def test_les_scenarios_sont_valides():
    scenarios = load_all()
    assert len({s.id for s in scenarios}) == len(scenarios) == 7
