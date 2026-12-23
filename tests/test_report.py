import json
from pathlib import Path

from faultboard.report import render

KV = json.loads((Path(__file__).parent / "fixtures" / "kv.json").read_text(encoding="utf-8"))


def test_un_ci_en_echec_donne_quand_meme_un_rapport():
    text = render([], jobs={"tests": "failure", "banc": "skipped"}, commit="abcdef123")
    assert "`abcdef1`" in text and "❌ échoué" in text and "Aucun résultat" in text


def test_les_textes_de_l_auteur_ne_cassent_pas_le_rapport():
    tech = KV["tech"] | {"name": "a | b\n# titre", "notes": "<img src=x> [clic](https://exemple.com)"}
    text = render([KV | {"tech": tech}])
    assert (
        "\n# titre" not in text
        and "<img" not in text.replace("\\<img", "")
        and "](" not in text.replace("\\](", "")
    )
    header, _, row = [line for line in text.splitlines() if line.startswith("|")][:3]
    assert "a \\| b" in row and header.count("|") == row.replace("\\|", "").count("|")


def test_un_passage_partiel_est_annonce():
    assert "Passage partiel" in render([KV | {"complete": False}])
    assert "Passage partiel" not in render([KV])


def test_un_chiffre_absolu_n_est_pas_compare_a_la_reference():
    row = next(line for line in render([KV]).splitlines() if "Relecture correcte" in line)
    assert "×" not in row
