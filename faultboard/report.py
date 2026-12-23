"""Rapport Markdown, à partir d'un ou plusieurs résultats de n'importe quelles catégories."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

STATUS = {"success": "✅ réussi", "failure": "❌ échoué", "cancelled": "⚪ annulé", "skipped": "⚪ ignoré"}


def collect(paths: Iterable[Path]) -> list[dict]:
    """Lit des fichiers de résultats, ou tous ceux que contiennent des dossiers."""
    files = [file for path in paths for file in (sorted(path.rglob("*.json")) if path.is_dir() else [path])]
    return [json.loads(file.read_text(encoding="utf-8")) for file in files]


def render(
    results: list[dict], *, jobs: dict[str, str] | None = None, commit: str = "", run_url: str = ""
) -> str:
    lines = ["# Rapport faultboard", ""]
    if commit:
        lines.append(f"- Commit : `{commit[:7]}`")
    if run_url:
        lines.append(f"- Exécution : {run_url}")
    lines.append(f"- Technos testées : {len(results)}")
    if any(not result["complete"] for result in results):
        lines.append("- **Passage partiel** : assez pour repérer un défaut, pas pour figurer au classement")
    lines.append("")

    if jobs:
        lines += ["## État du CI", "", *_table(["Étape", "Résultat"], _job_rows(jobs)), ""]
    if not results:
        return "\n".join([*lines, "Aucun résultat n'a été produit. Regarde les étapes en échec.", ""])

    categories: dict[str, list[dict]] = {}
    for result in results:
        categories.setdefault(result["category"]["id"], []).append(result)
    for group in categories.values():
        lines += _category(group)
    return "\n".join(lines)


def _job_rows(jobs: dict[str, str]) -> list[list[str]]:
    return [[_safe(name), STATUS.get(status, _safe(status))] for name, status in jobs.items()]


def _category(results: list[dict]) -> list[str]:
    category = results[0]["category"]
    results = sorted(results, key=lambda r: (-r["kept"], _safe(r["tech"]["name"]), r["tech"]["id"]))
    header = ["Techno", *(["Pannes surmontées"] if any(r["faults"] for r in results) else [])]
    header += [headline["label"] for headline in category["headlines"]]
    rows = []
    for result in results:
        row = [_title(result["tech"])]
        if "Pannes surmontées" in header:
            icon = "✅" if result["kept"] == result["faults"] else "❌"
            row.append(f"{icon} {result['kept']} sur {result['faults']}")
        rows.append([*row, *(_headline(result, headline) for headline in category["headlines"])])
    lines = [f"## {_safe(category['name'])}", "", _safe(category["tagline"]), "", *_table(header, rows), ""]
    for result in results:
        lines += _tech(result)
    return lines


def _headline(result: dict, headline: dict) -> str:
    for scenario in result["scenarios"]:
        if scenario["id"] == headline["scenario"]:
            for metric in scenario.get("metrics", []):
                if metric["id"] == headline["metric"]:
                    shown = _number(metric["value"], metric["digits"]) + f" {_safe(metric['unit'])}"
                    return shown + (f" ({_ratio(metric)})" if metric["ranked_by"] == "ratio" else "")
    return "non mesuré"


def _tech(result: dict) -> list[str]:
    tech, machine = result["tech"], result["machine"]
    lines = [
        f"### {_title(tech)}",
        "",
        f"Garantie annoncée : {_safe(tech['guarantee'])}. {_safe(tech['notes'])}",
        "",
    ]
    if result["suspect"]:
        lines += ["**Suspect :** du travail a abouti pendant que le service était injoignable.", ""]

    faults = [s for s in result["scenarios"] if s["kind"] == "fault"]
    if faults:
        rows = [
            [
                _safe(s["title"]),
                "✅ promesse tenue" if s["kept"] else "❌ promesse rompue",
                _anomalies(s),
                f"{_number(s['recovery_s'], 1)} s",
            ]
            for s in faults
        ]
        lines += [*_table(["Panne", "Verdict", "Anomalies", "Retard rattrapé en"], rows), ""]

    measures = [(s, m) for s in result["scenarios"] if s["kind"] == "measure" for m in s["metrics"]]
    if measures:
        rows = [
            [
                _safe(s["title"]),
                _safe(m["label"]),
                f"{_number(m['value'], m['digits'])} {_safe(m['unit'])}",
                f"{_number(m['low'], m['digits'])} à {_number(m['high'], m['digits'])}"
                if s["runs"] > 1
                else "",
                _ratio(m) if m["ranked_by"] == "ratio" else "",
            ]
            for s, m in measures
        ]
        reference = f"Face à {_safe(result['reference'])}"
        lines += [*_table(["Mesure", "Chiffre", "Médiane", "Fourchette", reference], rows), ""]

    date = datetime.fromisoformat(result["measured_at"]).strftime("%Y-%m-%d %H:%M UTC")
    lines += [f"_Mesuré le {date}, {machine['cores']} cœurs, {_safe(machine['cpu'])}._", ""]
    return lines


def _anomalies(scenario: dict) -> str:
    found = [
        f"{_number(c['value'])} {_safe(c['one'] if c['value'] < 2 else c['many'])}"
        for c in scenario["counts"]
        if c["value"]
    ]
    if scenario["restarts"]:
        found.append(f"{scenario['restarts']} plantage" + ("s" if scenario["restarts"] > 1 else ""))
    return ", ".join(found) or "aucune"


def _title(tech: dict) -> str:
    profile = f", {_safe(tech['profile'])}" if tech["profile"] else ""
    return f"{_safe(tech['name'])} {_safe(tech['version'])}{profile}"


def _ratio(metric: dict) -> str:
    return f"{_number(metric['value'] / metric['reference'], 2)}×" if metric["reference"] else "?"


def _number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", "\u202f").replace(".", ",")


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    return [
        "| " + " | ".join(header) + " |",
        "|" + "---|" * len(header),
        *("| " + " | ".join(row) + " |" for row in rows),
    ]


def _safe(text: str) -> str:
    """Les textes de l'auteur ne doivent ni casser un tableau, ni glisser un lien ou du HTML."""
    return re.sub(r"([\\`*_\[\]<>|#])", r"\\\1", " ".join(str(text).split()))
