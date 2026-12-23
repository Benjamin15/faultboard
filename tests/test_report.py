import json
from pathlib import Path

from faultboard.report import render

KV = json.loads((Path(__file__).parent / "fixtures" / "kv.json").read_text(encoding="utf-8"))


def test_un_ci_en_echec_donne_quand_meme_un_rapport():
    text = render([], "fr", jobs={"tests": "failure", "banc": "skipped"}, commit="abcdef123")
    assert "`abcdef1`" in text and "❌ échoué" in text and "Aucun résultat" in text


def test_les_textes_de_l_auteur_ne_cassent_pas_le_rapport():
    tech = KV["tech"] | {"name": "a | b\n# titre", "notes": "<img src=x> [clic](https://exemple.com)"}
    text = render([KV | {"tech": tech}], "fr")
    assert (
        "\n# titre" not in text
        and "<img" not in text.replace("\\<img", "")
        and "](" not in text.replace("\\](", "")
    )
    header, _, row = [line for line in text.splitlines() if line.startswith("|")][:3]
    assert "a \\| b" in row and header.count("|") == row.replace("\\|", "").count("|")


def test_un_passage_partiel_est_annonce():
    assert "Passage partiel" in render([KV | {"complete": False}], "fr")
    assert "Passage partiel" not in render([KV], "fr")


def test_un_chiffre_absolu_n_est_pas_compare_a_la_reference():
    row = next(line for line in render([KV], "fr").splitlines() if "Relecture correcte" in line)
    assert "×" not in row


def test_aucun_mot_francais_dans_le_rapport_anglais():
    text = render([KV], "en", jobs={"code": "success"}, commit="abc", run_url="https://exemple.com")
    assert not any(letter in text for letter in "éèêàçùœ")


def test_un_texte_sans_traduction_s_affiche_tel_quel():
    # Un auteur n'écrit souvent ses notes que dans une langue.
    tech = KV["tech"] | {"notes": "Solo en français", "profile": {"en": "only english"}}
    for language in ("en", "fr"):
        text = render([KV | {"tech": tech}], language)
        assert "Solo en français" in text and "only english" in text
