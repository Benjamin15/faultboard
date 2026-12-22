"""Ligne de commande : `python -m faultboard check|run|publish`."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from . import __version__
from .bench import BenchError, build_images, run_once, summarize
from .docker import DockerError, docker
from .manifest import Manifest, ManifestError, load
from .scenario import Scenario, load_all

ROOT = Path(__file__).resolve().parent.parent
REFERENCE = ROOT / "adapters" / "postgres" / "faultboard.toml"


def main() -> int:
    parser = argparse.ArgumentParser(prog="faultboard", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    check = commands.add_parser("check", help="test rapide : la queue respecte-t-elle le contrat ?")
    check.add_argument("manifest", type=Path)

    run = commands.add_parser("run", help="test complet, avec la queue de référence")
    run.add_argument("manifest", type=Path)
    run.add_argument("--out", type=Path, default=Path("results"))
    run.add_argument("--reference", type=Path, default=REFERENCE)
    run.add_argument("--only", action="append", metavar="SCENARIO", help="répétable")
    run.add_argument("--queue-version", help="remplace queue.version, par exemple par le tag publié")

    publish = commands.add_parser("publish", help="regroupe les résultats pour le site")
    publish.add_argument("results", type=Path)
    publish.add_argument("target", type=Path)

    args = parser.parse_args()
    try:
        if args.command == "publish":
            return _publish(args.results, args.target)
        manifest = load(args.manifest)
        if args.command == "check":
            return asyncio.run(_check(manifest))
        if args.queue_version:
            manifest = replace(manifest, version=args.queue_version[:50])
        return asyncio.run(_run(manifest, load(args.reference), args.out, args.only))
    except (ManifestError, BenchError, DockerError) as error:
        print(f"\n✗ {error}", file=sys.stderr)
        return 1


async def _check(manifest: Manifest) -> int:
    say(f"Préparation de {manifest.name}…")
    images = await build_images(manifest)
    logs = Path(".faultboard") / manifest.id
    calm = Scenario("contrat", "Contrat", "", "speed", jobs=300, rate=150)
    result = await run_once(manifest, images, calm, logs / "contrat")
    problems = []
    if result["lost"] or result["unconfirmed"]:
        problems.append(f"{result['lost']} tâche(s) perdue(s), {result['unconfirmed']} jamais confirmée(s)")
    if result["duplicates"]:
        problems.append(f"{result['duplicates']} doublon(s) sans aucune panne")
    if result["unknown"]:
        problems.append(f"{result['unknown']} ligne(s) inattendue(s) sur stdout")
    if result["restarts"]:
        problems.append(f"{result['restarts']} plantage(s) (voir {logs})")
    if problems:
        raise BenchError("Contrat non respecté : " + " ; ".join(problems))
    say(f"✓ Contrat respecté : 300 tâches sur 300, latence médiane {result['p50_ms']} ms")
    return 0


async def _run(manifest: Manifest, reference: Manifest, out: Path, only: list[str] | None) -> int:
    scenarios = [s for s in load_all() if not only or s.id in only]
    if not scenarios:
        raise BenchError(f"aucun scénario ne correspond à {only}")
    say(f"Préparation de {manifest.name}…")
    images = await build_images(manifest)
    is_reference = manifest.id == reference.id
    reference_images = images if is_reference else await build_images(reference)
    logs = Path(".faultboard") / manifest.id

    summaries: dict[str, dict] = {}
    for scenario in scenarios:
        runs, baseline = [], []
        for number in range(1, scenario.repeats + 1):
            say(f"  {scenario.title} · passage {number}/{scenario.repeats}")
            runs.append(await run_once(manifest, images, scenario, logs / f"{scenario.id}-{number}"))
            # La référence tourne juste après, sur la même machine, pour que le ratio soit juste.
            if scenario.kind == "speed" and not is_reference:
                baseline.append(
                    await run_once(
                        reference, reference_images, scenario, logs / f"{scenario.id}-{number}-ref"
                    )
                )
        summary = summarize(scenario, runs)
        if scenario.kind == "speed":
            compared = summarize(scenario, baseline) if baseline else summary
            summary["reference"] = {key: compared[key] for key in ("throughput", "p50_ms", "p99_ms")}
        summaries[scenario.id] = summary
        say(f"    {_one_line(summary)}")

    faults = [s for s in summaries.values() if s["kind"] == "fault"]
    result = {
        "schema": 1,
        "harness": __version__,
        "queue": {
            "id": manifest.id,
            "name": manifest.name,
            "profile": manifest.profile,
            "version": manifest.version,
            "url": manifest.url,
            "guarantee": manifest.guarantee,
            "notes": manifest.notes,
        },
        "kept": sum(s["kept"] for s in faults),
        "faults": len(faults),
        "suspect": any(s["bypassed"] for s in faults),
        "scenarios": summaries,
        "reference": reference.name,
        "machine": await _machine(),
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{manifest.id}.json"
    target.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    say(f"✓ {result['kept']}/{result['faults']} pannes surmontées. Résultat : {target}")
    return 0


def _one_line(summary: dict) -> str:
    if summary["kind"] == "speed":
        return f"{summary['throughput']:.0f} tâches/s, p50 {summary['p50_ms']} ms, p99 {summary['p99_ms']} ms"
    verdict = "promesse tenue" if summary["kept"] else "PROMESSE NON TENUE"
    return (
        f"{verdict} : {summary['lost']} perdue(s), {summary['duplicates']} doublon(s), "
        f"reprise en {summary['recovery_s']} s"
    )


async def _machine() -> dict:
    model = "inconnu"
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                model = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {
        "cpu": model,
        "cores": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count(),
        "system": f"{platform.system()} {platform.release()}",
        "docker": await docker("version", "--format", "{{.Server.Version}}"),
    }


def _publish(results: Path, target: Path) -> int:
    entries = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(results.glob("*.json"))]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(entries, ensure_ascii=False) + "\n", encoding="utf-8")
    say(f"✓ {len(entries)} résultat(s) écrits dans {target}")
    return 0


def say(message: str) -> None:
    print(message, flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
