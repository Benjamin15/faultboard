"""Exécution d'un scénario : montage des conteneurs, charge, panne, puis verdict.

    produce ──┐                        ┌── consume 1
              ├── queue (ou proxy) ────┤
    (réseau A)┘                        └── consume 2 (réseau B)

`produce` et `consume` sont sur des réseaux Docker séparés et sans accès à Internet :
ils ne peuvent se parler qu'à travers la queue.
"""

from __future__ import annotations

import asyncio
import secrets
import statistics
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from .docker import docker, prepare
from .ledger import Fault, Ledger, promise_kept
from .manifest import Manifest
from .scenario import Scenario

PROXY_IMAGE = "python:3.13-slim"
READY_TIMEOUT = 90.0  # démarrage d'un programme
IDLE_TIMEOUT = 40.0  # sans aucune activité pendant ce temps, ce qui manque est perdu
SETTLE = 7.0  # attente supplémentaire pour voir arriver les doublons tardifs
MAX_RESTARTS = 30
TIMELINE_STEP = 0.5

SANDBOX = (
    "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
    "--tmpfs", "/tmp", "--pids-limit", "512", "--memory", "1g",
)  # fmt: skip


class BenchError(RuntimeError):
    """Le test n'a pas pu aller au bout (à distinguer d'une queue qui perd des tâches)."""


@dataclass
class Images:
    service: str
    adapter: str


async def build_images(manifest: Manifest) -> Images:
    service, adapter = await asyncio.gather(
        prepare(manifest.service, f"faultboard/{manifest.id}-service"),
        prepare(manifest.adapter, f"faultboard/{manifest.id}-adapter"),
    )
    if not await docker("image", "ls", "-q", PROXY_IMAGE):
        await docker("pull", "-q", PROXY_IMAGE)
    return Images(service, adapter)


class Program:
    """Un `produce` ou un `consume` : on lui parle par stdin, on l'écoute par stdout."""

    def __init__(
        self,
        name: str,
        command: list[str],
        log: Path,
        on_line: Callable[[str, float], None],
        on_ready: Callable[[], None] = lambda: None,
    ) -> None:
        self.name, self.command, self.log = name, command, log
        self.on_line, self.on_ready = on_line, on_ready
        self.ready = asyncio.Event()
        self.stopping = False
        self.restarts = 0
        self.process: asyncio.subprocess.Process | None = None
        self.task: asyncio.Task | None = None

    def start(self) -> None:
        self.task = asyncio.create_task(self._supervise())

    async def _supervise(self) -> None:
        """Lit les lignes et relance le programme s'il plante, comme le ferait systemd."""
        while not self.stopping:
            generation = f"{self.name}-{self.restarts}"
            with self.log.open("ab") as errors:
                self.process = await asyncio.create_subprocess_exec(
                    "docker", "run", "--rm", "-i", "--name", generation, *self.command,
                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                    stderr=errors, limit=1 << 20,
                )  # fmt: skip
            async for raw in self.process.stdout:
                now = time.perf_counter()
                line = raw.decode(errors="replace").strip()
                if line == "READY":
                    self.ready.set()
                    self.on_ready()
                elif line:
                    self.on_line(line, now)
            await self.process.wait()
            self.ready.clear()
            if self.stopping:
                return
            self.restarts += 1
            if self.restarts > MAX_RESTARTS:
                return
            await asyncio.sleep(0.5)

    def write(self, jobs: list[str]) -> None:
        if jobs and self.ready.is_set() and self.process and not self.process.stdin.is_closing():
            self.process.stdin.write(("\n".join(jobs) + "\n").encode())

    @property
    def container(self) -> str:
        return f"{self.name}-{self.restarts}"

    async def kill(self) -> None:
        self.stopping = True
        await docker("kill", "-s", "KILL", self.container, check=False)

    async def wait_ready(self) -> None:
        waiter = asyncio.create_task(self.ready.wait())
        await asyncio.wait({waiter, self.task}, timeout=READY_TIMEOUT, return_when=asyncio.FIRST_COMPLETED)
        waiter.cancel()
        if not self.ready.is_set():
            tail = self.log.read_text(errors="replace")[-1200:].strip()
            raise BenchError(
                f"{self.name.split('-', 2)[-1]} n'a pas affiché READY à temps."
                + (f" Dernières erreurs :\n{tail}" if tail else "")
            )


class Rig:
    """Tous les conteneurs d'un passage. Rien ne survit à la sortie du bloc `async with`."""

    def __init__(self, manifest: Manifest, images: Images, scenario: Scenario, logs: Path) -> None:
        self.manifest, self.images, self.scenario = manifest, images, scenario
        self.run = f"fb-{secrets.token_hex(3)}"
        self.logs = logs
        self.ledger = Ledger()
        self.proxy: Program | None = None
        self.proxy_replies: asyncio.Queue[str] = asyncio.Queue()
        self.producer: Program | None = None
        self.consumers: list[Program] = []

    async def __aenter__(self) -> Rig:
        self.logs.mkdir(parents=True, exist_ok=True)
        try:
            await self._start()
        except BaseException:
            await self.close()
            raise
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def _start(self) -> None:
        for side in ("back", "produce", "consume"):
            await docker("network", "create", "--internal", f"{self.run}-{side}")
        through_proxy = self.scenario.kind == "fault"

        env = [part for k, v in self.manifest.service_env.items() for part in ("-e", f"{k}={v}")]
        service = f"{self.run}-service"
        await docker(
            "create", "--name", service, "--network", f"{self.run}-back",
            "--network-alias", "service", "--memory", "2g", *env,
            self.images.service, *self.manifest.service_command,
        )  # fmt: skip
        if not through_proxy:
            await self._join_fronts(service)
        await docker("start", service)

        if through_proxy:
            source = Path(__file__).with_name("proxy.py")
            self.proxy = Program(
                f"{self.run}-proxy",
                ["--network", f"{self.run}-back", *SANDBOX,
                 "-v", f"{source}:/proxy.py:ro", PROXY_IMAGE,
                 "python", "-u", "/proxy.py", str(self.manifest.port), "service", str(self.manifest.port)],
                self.logs / "proxy.log",
                lambda line, _: self.proxy_replies.put_nowait(line),
            )  # fmt: skip
            self.proxy.start()
            await self.proxy.wait_ready()
            await self._join_fronts(self.proxy.container)

        self.producer = self._program("produce", "produce", self.manifest.produce, self.ledger.on_confirmed)
        self.producer.on_ready = self._send_unconfirmed
        self.producer.start()
        await self.producer.wait_ready()
        self.consumers = [
            self._program(f"consume{n + 1}", "consume", self.manifest.consume, self.ledger.on_seen)
            for n in range(self.scenario.workers)
        ]
        for consumer in self.consumers:
            consumer.start()
        for consumer in self.consumers:
            await consumer.wait_ready()

    async def _join_fronts(self, container: str) -> None:
        for side in ("produce", "consume"):
            await docker("network", "connect", "--alias", "queue", f"{self.run}-{side}", container)

    def _program(
        self, name: str, side: str, argv: tuple[str, ...], on_line: Callable[[str, float], None]
    ) -> Program:
        env = {
            "FB_HOST": "queue",
            "FB_PORT": str(self.manifest.port),
            "FB_WORK_MS": str(self.scenario.work_ms),
        }
        flags = [part for k, v in env.items() for part in ("-e", f"{k}={v}")]
        command = ["--network", f"{self.run}-{side}", *SANDBOX, *flags, self.images.adapter, *argv]
        return Program(f"{self.run}-{name}", command, self.logs / f"{name}.log", on_line)

    def _send_unconfirmed(self) -> None:
        """Après un redémarrage de `produce`, on renvoie ce qu'il n'avait pas confirmé."""
        self.producer.write([job for job in self.ledger.sent if job not in self.ledger.confirmed])

    def send(self, jobs: list[str]) -> None:
        now = time.perf_counter()
        for job in jobs:
            self.ledger.on_sent(job, now)
        self.producer.write(jobs)

    async def tell_proxy(self, command: str) -> None:
        self.proxy.process.stdin.write(f"{command}\n".encode())
        reply = await asyncio.wait_for(self.proxy_replies.get(), 10)
        if reply != f"ok {command}":
            raise BenchError(f"le proxy a répondu {reply!r}")

    async def inject(self) -> Fault:
        """Applique la panne du scénario et renvoie la fenêtre exacte où elle a duré."""
        kind, duration = self.scenario.fault, self.scenario.duration
        if kind == "worker_kill":
            await self.consumers[0].kill()
            now = time.perf_counter()
            return Fault(kind, now, now)

        begin, finish = self._levers(kind)
        paused = [c.container for c in self.consumers] if self.scenario.backlog_s else []
        if paused:
            await docker("pause", *paused)
            await asyncio.sleep(self.scenario.backlog_s)
        await begin()
        start = time.perf_counter()
        if paused:
            await docker("unpause", *paused)
        await asyncio.sleep(duration)
        end = time.perf_counter()
        await finish()
        return Fault(kind, start, end)

    def _levers(self, kind: str) -> tuple[Callable[[], Awaitable], Callable[[], Awaitable]]:
        service = f"{self.run}-service"
        return {
            "network_stall": (lambda: self.tell_proxy("stall"), lambda: self.tell_proxy("resume")),
            "network_reset": (lambda: self.tell_proxy("reset"), lambda: self.tell_proxy("accept")),
            "queue_kill": (
                lambda: docker("kill", "-s", "KILL", service),
                lambda: docker("start", service),
            ),
        }[kind]

    async def close(self) -> None:
        programs = [p for p in (self.producer, *self.consumers, self.proxy) if p is not None]
        for program in programs:
            program.stopping = True
        names = (await docker("ps", "-aq", "--filter", f"name=^{self.run}-", check=False)).split()
        if names:
            await docker("rm", "-f", "-v", *names, check=False)
        await asyncio.gather(*(p.task for p in programs if p.task), return_exceptions=True)
        # Un programme relancé au mauvais moment a pu échapper au premier passage.
        late = (await docker("ps", "-aq", "--filter", f"name=^{self.run}-", check=False)).split()
        if late:
            await docker("rm", "-f", "-v", *late, check=False)
        for side in ("back", "produce", "consume"):
            await docker("network", "rm", f"{self.run}-{side}", check=False)


def new_jobs(count: int) -> list[str]:
    """Identifiants aléatoires de 64 caractères : impossibles à deviner par un adaptateur."""
    return [secrets.token_hex(32) for _ in range(count)]


async def run_once(manifest: Manifest, images: Images, scenario: Scenario, logs: Path) -> dict:
    async with Rig(manifest, images, scenario, logs) as rig:
        ledger, jobs = rig.ledger, new_jobs(scenario.jobs)
        origin = time.perf_counter()
        ledger.last_activity = origin
        injection: asyncio.Task[Fault] | None = None

        if scenario.rate is None:
            for offset in range(0, len(jobs), 500):
                rig.send(jobs[offset : offset + 500])
                await rig.producer.process.stdin.drain()
        else:
            position = 0
            while position < len(jobs):
                due = min(len(jobs), int((time.perf_counter() - origin) * scenario.rate) + 1)
                if due > position:
                    rig.send(jobs[position:due])
                    position = due
                if scenario.fault != "none" and injection is None and position >= scenario.at_job:
                    injection = asyncio.create_task(rig.inject())
                await asyncio.sleep(0.002)

        fault = await injection if injection else None
        await _drain(ledger)
        finished = max((min(times) for times in ledger.seen.values()), default=origin)
        if fault:
            await _settle(ledger)
        return _measure(manifest, scenario, ledger, fault, origin, finished, rig)


async def _drain(ledger: Ledger) -> None:
    while not ledger.complete():
        if time.perf_counter() - ledger.last_activity > IDLE_TIMEOUT:
            return
        await asyncio.sleep(0.05)


async def _settle(ledger: Ledger) -> None:
    quiet_since = max(ledger.last_activity, time.perf_counter() - SETTLE)
    while time.perf_counter() - max(quiet_since, ledger.last_activity) < SETTLE:
        await asyncio.sleep(0.1)


def _measure(
    manifest: Manifest, scenario: Scenario, ledger: Ledger, fault: Fault | None,
    origin: float, finished: float, rig: Rig,
) -> dict:  # fmt: skip
    latencies = sorted(ledger.latencies())
    if not latencies:
        raise BenchError("aucune tâche n'est ressortie de la queue")
    measure = {
        "sent": len(ledger.sent),
        "lost": len(ledger.lost),
        "duplicates": ledger.duplicates,
        "unconfirmed": len(ledger.unconfirmed),
        "unknown": ledger.unknown,
        "restarts": rig.producer.restarts + sum(c.restarts for c in rig.consumers),
        "p50_ms": round(_quantile(latencies, 0.50) * 1000, 2),
        "p99_ms": round(_quantile(latencies, 0.99) * 1000, 2),
        "throughput": round(len(ledger.seen) / (finished - origin), 1),
    }
    if fault:
        measure |= {
            "recovery_s": round(ledger.recovery(fault), 2),
            "bypassed": ledger.bypassed(fault),
            "kept": promise_kept(manifest.guarantee, measure["lost"], measure["duplicates"]),
            "fault_start_s": round(fault.start - origin, 2),
            "fault_end_s": round(fault.end - origin, 2),
            "timeline": ledger.timeline(origin, TIMELINE_STEP, finished + 1),
        }
    return measure


def _quantile(ordered: list[float], q: float) -> float:
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def summarize(scenario: Scenario, runs: list[dict]) -> dict:
    """Vitesse : médiane des passages. Panne : le pire passage, car une perte suffit."""
    base = {
        "title": scenario.title, "description": scenario.description, "kind": scenario.kind,
        "jobs": scenario.jobs, "rate": scenario.rate,
    }  # fmt: skip
    if scenario.kind == "speed":
        keys = ("throughput", "p50_ms", "p99_ms")
        return base | {
            "runs": len(runs),
            **{key: statistics.median(run[key] for run in runs) for key in keys},
            "spread": {key: [min(r[key] for r in runs), max(r[key] for r in runs)] for key in keys},
        }
    worst = max(runs, key=lambda run: (run["lost"], not run["kept"], run["duplicates"], run["recovery_s"]))
    return base | {
        "runs": len(runs),
        "fault": scenario.fault,
        "duration_s": scenario.duration,
        "kept": all(run["kept"] for run in runs),
        "lost": worst["lost"],
        "sent": worst["sent"],
        "duplicates": max(run["duplicates"] for run in runs),
        "unconfirmed": max(run["unconfirmed"] for run in runs),
        "restarts": max(run["restarts"] for run in runs),
        "bypassed": max(run["bypassed"] for run in runs),
        "recovery_s": max(run["recovery_s"] for run in runs),
        "worst": {key: worst[key] for key in ("timeline", "fault_start_s", "fault_end_s")}
        | {"step_s": TIMELINE_STEP},
    }
