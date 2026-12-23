"""Les textes affichés existent en anglais et en français.

Un texte est soit une simple chaîne (la même dans toutes les langues, par exemple une note
d'auteur), soit une table `{en = "...", fr = "..."}`. Il voyage tel quel dans les résultats :
c'est le site ou le rapport qui choisit la langue au moment d'afficher.
"""

from __future__ import annotations

LANGUAGES = ("en", "fr")

Text = str | dict[str, str]


def both(en: str, fr: str) -> Text:
    return {"en": en, "fr": fr}


def pick(text: Text, language: str = "en") -> str:
    if isinstance(text, str):
        return text
    return text.get(language) or next(iter(text.values()), "")


def is_text(value: object) -> bool:
    if isinstance(value, dict):
        return (
            bool(value) and set(value) <= set(LANGUAGES) and all(isinstance(v, str) for v in value.values())
        )
    return isinstance(value, str)


def plural(value: float, one: Text, many: Text, language: str = "en") -> str:
    """Le mot seul, accordé : en français zéro est singulier, en anglais il est pluriel."""
    singular = value < 2 if language == "fr" else value == 1
    return pick(one if singular else many, language)
