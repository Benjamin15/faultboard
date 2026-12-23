"""Ligne de commande : `python -m faultboard list|check|run|report|publish`."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import replace
from pathlib import Path

from . import categories, runner
from .docker import DockerError
from .manifest import ManifestError, load
from .report import collect, render
from .rig import BenchError

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(prog="faultboard", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    listing = commands.add_parser("list", help="les catégories et les technos de ce dépôt")
    listing.add_argument("--json", action="store_true", help="seulement les manifestes, pour le CI")

    check = commands.add_parser("check", help="test rapide : la techno respecte-t-elle le contrat ?")
    check.add_argument("manifest", type=Path)

    run = commands.add_parser("run", help="test complet, avec la techno de référence")
    run.add_argument("manifest", type=Path)
    run.add_argument("--out", type=Path, default=Path("results"))
    run.add_argument("--reference", type=Path, help="remplace la référence de la catégorie")
    run.add_argument("--quick", action="store_true", help="un seul passage, sans les longs scénarios")
    run.add_argument("--only", action="append", metavar="SCENARIO", help="répétable")
    run.add_argument("--tech-version", help="remplace tech.version, par exemple par le tag publié")

    report = commands.add_parser("report", help="rapport Markdown à partir de résultats")
    report.add_argument("results", type=Path, nargs="+", help="fichiers ou dossiers")
    report.add_argument("-o", "--output", type=Path)
    report.add_argument("--jobs", type=json.loads, help="état des étapes du CI, en JSON")
    report.add_argument("--commit", default="")
    report.add_argument("--run-url", default="")

    publish = commands.add_parser("publish", help="regroupe les résultats pour le site")
    publish.add_argument("results", type=Path)
    publish.add_argument("target", type=Path)

    args = parser.parse_args()
    try:
        return globals()[f"_{args.command}"](args)
    except (ManifestError, BenchError, DockerError) as error:
        print(f"\n✗ {error}", file=sys.stderr)
        return 1


def _list(args: argparse.Namespace) -> int:
    paths = [*ROOT.glob("adapters/*/*/*.toml"), *ROOT.glob("examples/*/faultboard.toml")]
    manifests = sorted((load(path) for path in paths), key=lambda m: (m.category, m.id))
    if args.json:
        say(json.dumps([str(manifest.path.relative_to(ROOT)) for manifest in manifests]))
        return 0
    for category in categories.every():
        say(f"{category.id} : {category.name}")
        for manifest in manifests:
            if manifest.category == category.id:
                say(f"  {manifest.path.relative_to(ROOT)} ({manifest.name})")
    return 0


def _check(args: argparse.Namespace) -> int:
    manifest = load(args.manifest)
    say(f"Vérification de {manifest.name}…")
    result = asyncio.run(runner.check(categories.get(manifest.category), manifest, _logs(manifest)))
    say(f"✓ Contrat respecté : {result}")
    return 0


def _run(args: argparse.Namespace) -> int:
    manifest = load(args.manifest)
    category = categories.get(manifest.category)
    if args.tech_version:
        manifest = replace(manifest, version=args.tech_version[:50])
    reference = args.reference or category.reference
    result = asyncio.run(
        runner.bench(
            category,
            manifest,
            load(reference) if reference else None,
            _logs(manifest),
            quick=args.quick,
            only=args.only,
            say=say,
        )
    )
    target = args.out / category.id / f"{manifest.id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    say(f"✓ {result['kept']} panne(s) surmontée(s) sur {result['faults']}. Résultat : {target}")
    return 0


def _report(args: argparse.Namespace) -> int:
    results = collect(path for path in args.results if path.exists())
    text = render(results, jobs=args.jobs, commit=args.commit, run_url=args.run_url)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
        say(f"✓ Rapport écrit dans {args.output}")
    else:
        say(text)
    return 0


def _publish(args: argparse.Namespace) -> int:
    results = collect([args.results])
    partial = [result["tech"]["id"] for result in results if not result["complete"]]
    if partial:
        raise BenchError(f"résultat partiel, à refaire sans --quick ni --only : {', '.join(partial)}")
    args.target.parent.mkdir(parents=True, exist_ok=True)
    args.target.write_text(json.dumps(results, ensure_ascii=False) + "\n", encoding="utf-8")
    say(f"✓ {len(results)} résultat(s) écrits dans {args.target}")
    return 0


def _logs(manifest) -> Path:
    return Path(".faultboard") / manifest.category / manifest.id


def say(message: str) -> None:
    print(message, flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
