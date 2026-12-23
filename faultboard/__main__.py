"""Ligne de commande : `python -m faultboard list|check|run|report|publish`.

Les messages sont en anglais, car les auteurs de technos viennent de partout.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import replace
from pathlib import Path

from . import categories, runner
from .docker import DockerError
from .manifest import ManifestError, is_manifest, load
from .report import collect, render
from .rig import BenchError
from .text import LANGUAGES, pick, plural

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="faultboard", description="Benchmark technologies for speed and under faults."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    listing = commands.add_parser("list", help="categories and technologies in this repository")
    listing.add_argument("--json", action="store_true", help="manifests only, for the CI")

    check = commands.add_parser("check", help="quick test: does the technology follow the contract?")
    check.add_argument("manifest", type=Path)

    run = commands.add_parser("run", help="full test, with the reference technology")
    run.add_argument("manifest", type=Path)
    run.add_argument("--out", type=Path, default=Path("results"))
    run.add_argument("--reference", type=Path, help="replaces the reference of the category")
    run.add_argument("--quick", action="store_true", help="a single run, without the long scenarios")
    run.add_argument("--only", action="append", metavar="SCENARIO", help="repeatable")
    run.add_argument("--tech-version", help="replaces tech.version, for example with the released tag")

    report = commands.add_parser("report", help="Markdown report from results")
    report.add_argument("results", type=Path, nargs="+", help="files or folders")
    report.add_argument("-o", "--output", type=Path)
    report.add_argument("--jobs", type=json.loads, help="state of the CI steps, as JSON")
    report.add_argument("--language", choices=LANGUAGES, default="en")
    report.add_argument("--commit", default="")
    report.add_argument("--run-url", default="")

    publish = commands.add_parser("publish", help="gathers results for the site")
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
    paths = [path for path in paths if is_manifest(path)]
    manifests = sorted((load(path) for path in paths), key=lambda m: (m.category, m.id))
    if args.json:
        say(json.dumps([str(manifest.path.relative_to(ROOT)) for manifest in manifests]))
        return 0
    for category in categories.every():
        say(f"{category.id}: {pick(category.name)}")
        for manifest in manifests:
            if manifest.category == category.id:
                say(f"  {manifest.path.relative_to(ROOT)} ({_label(manifest)})")
    return 0


def _check(args: argparse.Namespace) -> int:
    manifest = load(args.manifest)
    say(f"Checking {manifest.name}…")
    result = asyncio.run(runner.check(categories.get(manifest.category), manifest, _logs(manifest)))
    say(f"✓ Contract respected: {result}")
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
    tests = f"{result['faults']} {plural(result['faults'], 'test', 'tests')}"
    say(f"✓ Passed {result['kept']} of {tests}. Result: {target}")
    return 0


def _report(args: argparse.Namespace) -> int:
    results = collect(path for path in args.results if path.exists())
    text = render(results, args.language, jobs=args.jobs, commit=args.commit, run_url=args.run_url)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
        say(f"✓ Report written to {args.output}")
    else:
        say(text)
    return 0


def _publish(args: argparse.Namespace) -> int:
    results = collect([args.results])
    partial = [result["tech"]["id"] for result in results if not result["complete"]]
    if partial:
        raise BenchError(f"partial result, run again without --quick or --only: {', '.join(partial)}")
    args.target.parent.mkdir(parents=True, exist_ok=True)
    args.target.write_text(json.dumps(results, ensure_ascii=False) + "\n", encoding="utf-8")
    say(f"✓ {len(results)} {plural(len(results), 'result', 'results')} written to {args.target}")
    return 0


def _label(manifest) -> str:
    return ", ".join(filter(None, [manifest.name, pick(manifest.profile)]))


def _logs(manifest) -> Path:
    return Path(".faultboard") / manifest.category / manifest.id


def say(message: str) -> None:
    print(message, flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
