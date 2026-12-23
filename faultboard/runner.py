"""Déroulement d'un test : envoyer la charge, déclencher la panne, répéter, résumer."""

from __future__ import annotations

import asyncio
import os
import platform
import statistics
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from . import __version__
from .category import Category, Count, Fault, Outcome
from .docker import docker
from .manifest import Manifest
from .rig import BenchError, Images, Rig, SetupError, build_images
from .scenario import Scenario
from .text import pick, plural

SCHEMA = 1
IDLE_TIMEOUT = 40.0  # sans aucune activité pendant ce temps, ce qui manque ne viendra plus
SETTLE = 7.0  # attente supplémentaire pour voir arriver les retardataires
TIMELINE_STEP = 0.5


@dataclass
class Run:
    """Un passage d'un scénario."""

    outcome: Outcome
    restarts: int
    origin: float
    fault: Fault | None


async def run_once(
    category: Category, manifest: Manifest, images: Images, scenario: Scenario, logs: Path
) -> Run:
    async with Rig(category, manifest, images, scenario, logs) as rig:
        workload = rig.workload
        origin = workload.last_activity = time.perf_counter()
        fault = None
        if workload.paced:
            fault = await _pace(rig, scenario, origin)
        else:
            await workload.play()
        await workload.verify()
        outcome = workload.outcome(origin, fault)
        if scenario.kind != "trial" and not outcome.completions:
            raise BenchError(f"no {pick(category.unit.one)} came through (see {logs})")
        return Run(outcome, rig.restarts, origin, fault)


async def _pace(rig: Rig, scenario: Scenario, origin: float) -> Fault | None:
    """Envoie la charge au rythme du scénario, déclenche la panne, puis attend que tout arrive."""
    workload = rig.workload
    injection: asyncio.Task[Fault] | None = None
    sent = 0
    while sent < scenario.units:
        now = time.perf_counter()
        due = min(scenario.units, sent + 500 if scenario.rate is None else _due(scenario, now - origin))
        if due > sent:
            workload.issue(due - sent, now)
            sent = due
        if scenario.fault and injection is None and sent >= scenario.at_unit:
            injection = asyncio.create_task(rig.inject())
        if scenario.rate is None:
            await rig.drain()
        else:
            await asyncio.sleep(0.002)

    fault = await injection if injection else None
    while not workload.settled() and _quiet(workload.last_activity) < IDLE_TIMEOUT:
        await asyncio.sleep(0.05)
    if fault:
        calm = time.perf_counter()
        while _quiet(max(calm, workload.last_activity)) < SETTLE:
            await asyncio.sleep(0.1)
    return fault


async def _attempt(
    say: Callable[[str], None],
    category: Category,
    manifest: Manifest,
    images: Images,
    scenario: Scenario,
    logs: Path,
) -> Run:
    """Un incident pendant l'installation ne doit pas jeter dix minutes de mesures : un seul nouvel essai."""
    try:
        return await run_once(category, manifest, images, scenario, logs)
    except SetupError as error:
        say(f"    Setup failed, trying once more. {error}")
    try:
        return await run_once(category, manifest, images, scenario, logs)
    except SetupError:
        if scenario.kind != "trial" or not scenario.memory:
            raise
        # Trop peu de mémoire pour démarrer : c'est le résultat de l'épreuve, pas un incident.
        return Run(Outcome(category.unstarted(scenario)), 1, 0.0, None)


def _due(scenario: Scenario, elapsed: float) -> int:
    return int(elapsed * scenario.rate) + 1


def _quiet(since: float) -> float:
    return time.perf_counter() - since


def summarize(
    category: Category, guarantee: str, scenario: Scenario, runs: list[Run], reference: list[Run]
) -> dict:
    """Mesure : médiane des passages. Panne ou épreuve : le pire passage, car un échec suffit."""
    base = {
        "id": scenario.id,
        "title": scenario.title,
        "description": scenario.description,
        "kind": scenario.kind,
        "runs": len(runs),
    }
    if scenario.kind == "measure":
        wanted = [spec for spec in category.metrics if not scenario.metrics or spec.id in scenario.metrics]
        return base | {"metrics": [_metric(spec, runs, reference) for spec in wanted]}

    def severity(run: Run) -> tuple:
        counts = run.outcome.counts
        bad = sum(counts[spec.id] for spec in category.counts if spec.bad)
        return bad, not category.kept(guarantee, counts), sum(counts.values()), run.outcome.recovery_s

    base |= {
        "kept": all(category.kept(guarantee, run.outcome.counts) for run in runs),
        "counts": [
            asdict(spec) | {"value": max(run.outcome.counts[spec.id] for run in runs)}
            for spec in category.counts
        ],
        "restarts": max(run.restarts for run in runs),
    }
    if scenario.kind == "trial":
        return base
    return base | {
        "fault": scenario.fault,
        "recovery_s": round(max(run.outcome.recovery_s for run in runs), 2),
        "bypassed": max(run.outcome.bypassed for run in runs),
        "timeline": _timeline(scenario, max(runs, key=severity)),
    }


def _metric(spec, runs: list[Run], reference: list[Run]) -> dict:
    values = [run.outcome.metrics[spec.id] for run in runs]
    compared = [run.outcome.metrics[spec.id] for run in reference] or values
    return asdict(spec) | {
        "value": round(statistics.median(values), 3),
        "low": round(min(values), 3),
        "high": round(max(values), 3),
        "reference": round(statistics.median(compared), 3),
    }


def _timeline(scenario: Scenario, run: Run) -> dict:
    """Unités abouties par tranche de temps, pour tracer ce que la panne a provoqué."""
    moments = [moment - run.origin for moment in run.outcome.completions]
    done = [0] * (int((max(moments) + 1) / TIMELINE_STEP) + 1)
    for moment in moments:
        done[int(moment / TIMELINE_STEP)] += 1
    return {
        "step_s": TIMELINE_STEP,
        "done": done,
        "total": scenario.units,
        "rate": scenario.rate,
        "fault_start_s": round(run.fault.start - run.origin, 2),
        "fault_end_s": round(run.fault.end - run.origin, 2),
    }


def _anomalies(specs: Iterable[Count], run: Run) -> list[str]:
    return [
        f"{value} {plural(value, spec.one, spec.many)}"
        for spec in specs
        if (value := run.outcome.counts[spec.id])
    ]


def _last_errors(logs: Path) -> str:
    """La fin de chaque journal : c'est là que se trouve l'explication."""
    tails = {log.stem: log.read_text(errors="replace")[-1200:].strip() for log in sorted(logs.glob("*.log"))}
    return "".join(f"\nLast errors of {name}:\n{tail}" for name, tail in tails.items() if tail)


async def _measure(
    say: Callable[[str], None],
    category: Category,
    manifest: Manifest,
    images: dict[str, str],
    scenario: Scenario,
    logs: Path,
) -> Run:
    """Une vitesse obtenue avec des pertes ou des réponses fausses n'en est pas une."""
    run = await _attempt(say, category, manifest, images, scenario, logs)
    if problems := _anomalies((spec for spec in category.counts if spec.bad), run):
        problem = f"{manifest.name}: nothing was broken on purpose, yet {', '.join(problems)}"
        raise BenchError(problem + _last_errors(logs))
    return run


async def check(category: Category, manifest: Manifest, logs: Path) -> str:
    """Le contrat est-il respecté ? Aucune anomalie n'est tolérée quand il n'y a pas de panne."""
    category.check(manifest)
    images = await build_images(category, manifest)
    scenario = category.contract()
    run = await run_once(category, manifest, images, scenario, logs / "contract")
    problems = _anomalies(category.counts, run)
    if run.restarts:
        problems.append(f"{run.restarts} crash(es) (see {logs})")
    if problems:
        problem = f"Contract broken, without any fault: {', '.join(problems)}"
        raise BenchError(problem + _last_errors(logs / scenario.id))
    if not scenario.units:
        return "no anomaly"
    return f"{scenario.units} of {scenario.units} {pick(category.unit.many)}"


async def bench(
    category: Category,
    manifest: Manifest,
    reference: Manifest | None,
    logs: Path,
    *,
    quick: bool = False,
    only: list[str] | None = None,
    say: Callable[[str], None] = lambda _: None,
) -> dict:
    """Passe tous les scénarios et renvoie un résultat complet, prêt à être publié."""
    category.check(manifest)
    scenarios = [s for s in category.scenarios() if (not only or s.id in only) and (s.quick or not quick)]
    if not scenarios:
        raise BenchError(f"no scenario matches {only}")
    if reference and reference.id == manifest.id:
        reference = None
    say(f"Preparing {manifest.name}…")
    images = await build_images(category, manifest)
    reference_images = await build_images(category, reference) if reference else None

    results = []
    for scenario in scenarios:
        repeats = 1 if quick else scenario.repeats
        runs, baseline = [], []
        for number in range(1, repeats + 1):
            say(f"  {pick(scenario.title)}, run {number}/{repeats}")
            place = logs / f"{scenario.id}-{number}"
            play = _measure if scenario.kind == "measure" else _attempt
            runs.append(await play(say, category, manifest, images, scenario, place))
            # La référence tourne juste après, sur la même machine, pour que le ratio soit juste.
            if reference and scenario.kind == "measure":
                place = logs / f"{scenario.id}-{number}-reference"
                baseline.append(await _measure(say, category, reference, reference_images, scenario, place))
        results.append(summarize(category, manifest.guarantee, scenario, runs, baseline))
        say(f"    {one_line(results[-1])}")

    faults = [result for result in results if result["kind"] != "measure"]
    return {
        "schema": SCHEMA,
        "harness": __version__,
        "category": category.describe(),
        "tech": {
            "id": manifest.id,
            "name": manifest.name,
            "version": manifest.version,
            "url": manifest.url,
            "profile": manifest.profile,
            "notes": manifest.notes,
            "guarantee": category.guarantees[manifest.guarantee],
        },
        "reference": (reference or manifest).name,
        "complete": not quick and not only,
        "kept": sum(result["kept"] for result in faults),
        "faults": len(faults),
        "suspect": any(result.get("bypassed") for result in faults),
        "scenarios": results,
        "machine": await _machine(),
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def one_line(result: dict) -> str:
    if result["kind"] == "measure":
        return ", ".join(
            f"{pick(m['label']).lower()} {m['value']:.{m['digits']}f} {pick(m['unit'])}"
            for m in result["metrics"]
        )
    verdict = "promise kept" if result["kept"] else "PROMISE BROKEN"
    found = [
        f"{c['value']} {plural(c['value'], c['one'], c['many'])}" for c in result["counts"] if c["value"]
    ]
    if result["restarts"]:
        found.append(f"{result['restarts']} {plural(result['restarts'], 'crash', 'crashes')}")
    if "recovery_s" in result:
        found.append(f"caught up in {result['recovery_s']} s")
    return ", ".join([verdict, *found])


async def _machine() -> dict:
    model = "unknown"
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
