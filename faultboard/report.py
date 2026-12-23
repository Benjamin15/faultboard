"""Rapport Markdown, à partir d'un ou plusieurs résultats de n'importe quelles catégories."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from .text import Text, both, pick, plural

WORDS: dict[str, Text] = {
    "title": both("faultboard report", "Rapport faultboard"),
    "run": both("Run", "Exécution"),
    "tested": both("Technologies tested", "Technos testées"),
    "partial": both(
        "**Partial run**: enough to spot a defect, not to enter the leaderboard",
        "**Passage partiel** : assez pour repérer un défaut, pas pour figurer au classement",
    ),
    "jobs": both("CI status", "État du CI"),
    "step": both("Step", "Étape"),
    "result": both("Result", "Résultat"),
    "success": both("✅ passed", "✅ réussi"),
    "failure": both("❌ failed", "❌ échoué"),
    "cancelled": both("⚪ cancelled", "⚪ annulé"),
    "skipped": both("⚪ skipped", "⚪ ignoré"),
    "empty": both(
        "No result available. Look at the failed steps.",
        "Aucun résultat disponible. Regarde les étapes en échec.",
    ),
    "tech": both("Technology", "Techno"),
    "survived": both("Tests passed", "Épreuves réussies"),
    "of": both("of", "sur"),
    "missing": both("not measured", "non mesuré"),
    "guarantee": both("Announced guarantee:", "Garantie annoncée :"),
    "suspect": both(
        "**Suspect:** some work came through while the service was unreachable.",
        "**Suspect :** du travail a abouti pendant que le service était injoignable.",
    ),
    "fault": both("Test", "Épreuve"),
    "verdict": both("Verdict", "Verdict"),
    "anomalies": both("Anomalies", "Anomalies"),
    "recovery": both("Caught up in", "Retard rattrapé en"),
    "kept": both("✅ promise kept", "✅ promesse tenue"),
    "broken": both("❌ promise broken", "❌ promesse rompue"),
    "none": both("none", "aucune"),
    "crash": both("crash", "plantage"),
    "crashes": both("crashes", "plantages"),
    "measure": both("Test", "Mesure"),
    "metric": both("Figure", "Chiffre"),
    "median": both("Median", "Médiane"),
    "range": both("Range", "Fourchette"),
    "to": both("to", "à"),
    "against": both("Against", "Face à"),
    "measured": both("Measured on", "Mesuré le"),
    "cores": both("cores", "cœurs"),
}


def collect(paths: Iterable[Path]) -> list[dict]:
    """Lit des fichiers de résultats, ou tous ceux que contiennent des dossiers."""
    files = [file for path in paths for file in (sorted(path.rglob("*.json")) if path.is_dir() else [path])]
    return [json.loads(file.read_text(encoding="utf-8")) for file in files]


def render(
    results: list[dict],
    language: str = "en",
    *,
    jobs: dict[str, str] | None = None,
    commit: str = "",
    run_url: str = "",
) -> str:
    return _Report(language).render(results, jobs or {}, commit, run_url)


class _Report:
    def __init__(self, language: str) -> None:
        self.language = language

    def render(self, results: list[dict], jobs: dict[str, str], commit: str, run_url: str) -> str:
        colon = " :" if self.language == "fr" else ":"
        lines = [f"# {self.say('title')}", ""]
        if commit:
            lines.append(f"- Commit{colon} `{commit[:7]}`")
        if run_url:
            lines.append(f"- {self.say('run')}{colon} {run_url}")
        lines.append(f"- {self.say('tested')}{colon} {len(results)}")
        if any(not result["complete"] for result in results):
            lines.append(f"- {self.say('partial')}")
        lines.append("")

        if jobs:
            rows = [
                [_safe(name), self.say(state) if state in WORDS else _safe(state)]
                for name, state in jobs.items()
            ]
            lines += [f"## {self.say('jobs')}", "", *_table([self.say("step"), self.say("result")], rows), ""]
        if not results:
            return "\n".join([*lines, self.say("empty"), ""])

        categories: dict[str, list[dict]] = {}
        for result in results:
            categories.setdefault(result["category"]["id"], []).append(result)
        for group in categories.values():
            lines += self.category(group)
        return "\n".join(lines)

    def say(self, word: str) -> str:
        return pick(WORDS[word], self.language)

    def text(self, text: Text) -> str:
        return _safe(pick(text, self.language))

    def number(self, value: float, digits: int = 0) -> str:
        shown = f"{value:,.{digits}f}"
        return shown.replace(",", "\u202f").replace(".", ",") if self.language == "fr" else shown

    def category(self, results: list[dict]) -> list[str]:
        category = results[0]["category"]
        results = sorted(results, key=lambda r: (-r["kept"], _safe(r["tech"]["name"]), r["tech"]["id"]))
        faults = any(result["faults"] for result in results)
        header = [self.say("tech"), *([self.say("survived")] if faults else [])]
        header += [self.text(headline["label"]) for headline in category["headlines"]]
        rows = []
        for result in results:
            row = [self.title(result["tech"])]
            if faults:
                icon = "✅" if result["kept"] == result["faults"] else "❌"
                row.append(f"{icon} {result['kept']} {self.say('of')} {result['faults']}")
            rows.append([*row, *(self.headline(result, headline) for headline in category["headlines"])])
        lines = [f"## {self.text(category['name'])}", "", self.text(category["tagline"]), ""]
        lines += [*_table(header, rows), ""]
        for result in results:
            lines += self.tech(result)
        return lines

    def headline(self, result: dict, headline: dict) -> str:
        for scenario in result["scenarios"]:
            if scenario["id"] == headline["scenario"]:
                for metric in scenario.get("metrics", []):
                    if metric["id"] == headline["metric"]:
                        relative = f" ({self.ratio(metric)})" if metric["ranked_by"] == "ratio" else ""
                        return self.value(metric) + relative
        return self.say("missing")

    def tech(self, result: dict) -> list[str]:
        tech, machine = result["tech"], result["machine"]
        guarantee = f"{self.say('guarantee')} {self.text(tech['guarantee'])}. {self.text(tech['notes'])}"
        lines = [f"### {self.title(tech)}", "", guarantee, ""]
        if result["suspect"]:
            lines += [self.say("suspect"), ""]

        faults = [scenario for scenario in result["scenarios"] if scenario["kind"] != "measure"]
        if faults:
            header = [self.say(word) for word in ("fault", "verdict", "anomalies", "recovery")]
            rows = [
                [
                    self.text(scenario["title"]),
                    self.say("kept" if scenario["kept"] else "broken"),
                    self.anomalies(scenario),
                    f"{self.number(scenario['recovery_s'], 1)} s" if "recovery_s" in scenario else "",
                ]
                for scenario in faults
            ]
            lines += [*_table(header, rows), ""]

        measures = [(s, m) for s in result["scenarios"] if s["kind"] == "measure" for m in s["metrics"]]
        if measures:
            header = [self.say(word) for word in ("measure", "metric", "median", "range")]
            header.append(f"{self.say('against')} {_safe(result['reference'])}")
            rows = [
                [
                    self.text(scenario["title"]),
                    self.text(metric["label"]),
                    self.value(metric),
                    self.range(metric) if scenario["runs"] > 1 else "",
                    self.ratio(metric) if metric["ranked_by"] == "ratio" else "",
                ]
                for scenario, metric in measures
            ]
            lines += [*_table(header, rows), ""]

        date = datetime.fromisoformat(result["measured_at"]).strftime("%Y-%m-%d %H:%M UTC")
        cores = f"{machine['cores']} {self.say('cores')}"
        return [*lines, f"_{self.say('measured')} {date}, {cores}, {_safe(machine['cpu'])}._", ""]

    def anomalies(self, scenario: dict) -> str:
        found = [
            f"{self.number(c['value'])} {_safe(plural(c['value'], c['one'], c['many'], self.language))}"
            for c in scenario["counts"]
            if c["value"]
        ]
        if scenario["restarts"]:
            word = "crash" if scenario["restarts"] == 1 else "crashes"
            found.append(f"{scenario['restarts']} {self.say(word)}")
        return ", ".join(found) or self.say("none")

    def title(self, tech: dict) -> str:
        profile = self.text(tech["profile"])
        return f"{_safe(tech['name'])} {_safe(tech['version'])}" + (f", {profile}" if profile else "")

    def value(self, metric: dict) -> str:
        return f"{self.number(metric['value'], metric['digits'])} {self.text(metric['unit'])}"

    def range(self, metric: dict) -> str:
        low, high = (self.number(metric[key], metric["digits"]) for key in ("low", "high"))
        return f"{low} {self.say('to')} {high}"

    def ratio(self, metric: dict) -> str:
        return f"{self.number(metric['value'] / metric['reference'], 2)}×" if metric["reference"] else "?"


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    return [
        "| " + " | ".join(header) + " |",
        "|" + "---|" * len(header),
        *("| " + " | ".join(row) + " |" for row in rows),
    ]


def _safe(text: str) -> str:
    """Les textes de l'auteur ne doivent ni casser un tableau, ni glisser un lien ou du HTML."""
    return re.sub(r"([\\`*_\[\]<>|#])", r"\\\1", " ".join(str(text).split()))
