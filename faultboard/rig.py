"""Le montage : conteneurs, réseaux isolés, pannes.

    programme A ──┐
                  ├── service testé (ou proxy, pour les pannes)
    programme B ──┘

Chaque rôle a son propre réseau Docker, sans accès à Internet : les programmes ne peuvent
se parler qu'à travers le service.
"""

from __future__ import annotations

import asyncio
import re
import secrets
import shutil
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from .category import Category, Fault, Tool, Workload
from .disk import Disk
from .docker import cpu_used, docker, prepare
from .manifest import Image, Manifest
from .scenario import Scenario

PROXY_IMAGE = "python:3.13-slim"
READY_TIMEOUT = 90.0  # démarrage d'un programme
MAX_RESTARTS = 30

PROGRAM_MEMORY, SERVICE_MEMORY = "1g", "2g"  # sauf si le scénario en décide autrement

# /tmp doit permettre l'exécution : beaucoup de librairies Java y déposent leur code natif.
SANDBOX = (
    "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
    "--tmpfs", "/tmp:exec", "--pids-limit", "4096",
)  # fmt: skip


def _memory(limit: str) -> tuple[str, ...]:
    """Sans la seconde option, Docker laisserait déborder sur le swap au lieu d'arrêter le programme."""
    return "--memory", limit, "--memory-swap", limit


def _megabytes(size: str) -> float:
    """Lit « 512m », « 2g », ou ce qu'affiche `docker stats` : « 23.4MiB »."""
    number, unit = re.fullmatch(r"([0-9.]+)\s*([kmgKMG]?)i?B?", size.strip()).groups()
    return float(number) * {"": 1 / 1024**2, "k": 1 / 1024, "m": 1, "g": 1024}[unit.lower()]


# Un client qui se reconnecte sans cesse épuise les 28 000 ports d'origine en moins d'une minute, et
# ses échecs ressembleraient à des requêtes perdues par le service. On élargit la plage, et on permet
# de reprendre un port libéré depuis une seconde.
CLIENT_PORTS = (
    "--sysctl", "net.ipv4.ip_local_port_range=1024 65535", "--sysctl", "net.ipv4.tcp_tw_reuse=1",
)  # fmt: skip


class BenchError(RuntimeError):
    """Le test n'a pas pu aller au bout (à distinguer d'une techno qui échoue au test)."""


class SetupError(BenchError):
    """Tout s'est arrêté avant la première unité de travail : ça ne dit rien de la techno."""


@dataclass
class Images:
    adapter: str | None
    service: str | None
    tools: dict[str, str]
    files: str = "nofile=1024"  # limite de fichiers ouverts, donc de connexions


async def build_images(category: Category, manifest: Manifest) -> Images:
    prefix = f"faultboard/{category.id}"
    tools = {
        name: await prepare(Image(build=tool.build), f"{prefix}-tool-{name}")
        for name, tool in category.tools.items()
    }
    adapter = service = None
    if manifest.adapter:
        adapter = await prepare(manifest.adapter, f"{prefix}-{manifest.id}-adapter")
    if manifest.service:
        service = await prepare(manifest.service.image, f"{prefix}-{manifest.id}-service")
    return Images(adapter, service, tools, await _file_limit())


async def _file_limit() -> str:
    """Selon les versions de Docker, la limite de départ est de 1 024 ou d'un million de connexions.

    On la fixe pour que tout le monde ait la même, sans dépasser ce que la machine permet.
    """
    if not await docker("image", "ls", "-q", PROXY_IMAGE):
        await docker("pull", "-q", PROXY_IMAGE)
    hard = await docker("run", "--rm", "--network", "none", PROXY_IMAGE, "sh", "-c", "ulimit -Hn")
    return f"nofile={65536 if hard == 'unlimited' else min(65536, int(hard))}"


class Program:
    """Un programme de l'auteur : on lui parle par stdin, on l'écoute par stdout."""

    def __init__(
        self,
        name: str,
        command: list[str],
        log: Path,
        on_line: Callable[[str, float], None],
        on_restart: Callable[[], None] = lambda: None,
    ) -> None:
        self.name, self.command, self.log = name, command, log
        self.on_line, self.on_restart = on_line, on_restart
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
            with self.log.open("ab") as errors:
                self.process = await asyncio.create_subprocess_exec(
                    "docker", "run", "--rm", "-i", "--name", self.container, *self.command,
                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                    stderr=errors, limit=1 << 20,
                )  # fmt: skip
            async for raw in self.process.stdout:
                now = time.perf_counter()
                line = raw.decode(errors="replace").strip()
                if line == "READY":
                    self.ready.set()
                    if self.restarts:
                        self.on_restart()
                elif line:
                    self.on_line(line, now)
            await self.process.wait()
            self.ready.clear()
            if self.stopping or self.restarts >= MAX_RESTARTS:
                return
            self.restarts += 1
            await asyncio.sleep(0.5)

    @property
    def container(self) -> str:
        return f"{self.name}-{self.restarts}"

    def write(self, lines: list[str]) -> None:
        if lines and self.ready.is_set() and self.process and not self.process.stdin.is_closing():
            self.process.stdin.write(("\n".join(lines) + "\n").encode())

    async def drain(self) -> None:
        if self.ready.is_set() and self.process:
            await self.process.stdin.drain()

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
                f"{self.name.split('-', 2)[-1]} did not print READY in time."
                + (f" Last errors:\n{tail}" if tail else "")
            )


class Rig:
    """Tous les conteneurs d'un passage. Rien ne survit à la sortie du bloc `async with`."""

    def __init__(
        self, category: Category, manifest: Manifest, images: Images, scenario: Scenario, logs: Path
    ) -> None:
        self.category, self.manifest = category, manifest
        self.images, self.scenario, self.logs = images, scenario, logs
        self.run = f"fb-{secrets.token_hex(3)}"
        clients = [name for name, tool in category.tools.items() if tool.place == "client"]
        self.outside = [*category.roles, *clients]  # tout ce qui parle au service
        self.networks = [f"{self.run}-back", *(f"{self.run}-{name}" for name in self.outside)]
        self.files = f"{self.run}-files"  # volume rempli par les outils « setup »
        self.cpus: tuple[str, str] | None = None  # processeurs du service, puis du reste
        self.programs: dict[str, list[Program]] = {}
        self.proxy: Program | None = None
        self.disk: Disk | None = None
        self.proxy_replies: asyncio.Queue[str] = asyncio.Queue()
        self.workload: Workload = category.workload(scenario, self)

    async def __aenter__(self) -> Rig:
        shutil.rmtree(self.logs, ignore_errors=True)  # sinon les essais se mélangeraient
        self.logs.mkdir(parents=True)
        try:
            await self._start()
        except BenchError as error:
            state = await self._service_state()
            await self.close()
            raise SetupError(f"{error}{state}") from None
        except BaseException:
            await self.close()
            raise
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def _start(self) -> None:
        for network in self.networks:
            await docker("network", "create", "--internal", network)
        if self.category.split_cpus:
            await self._split_cpus()
        tools = self.category.tools.items()
        for name, tool in tools:
            if tool.place == "setup":
                await self._set_up(name, tool)
        for name, tool in tools:
            if tool.place == "backend":
                await self._start_crew(name, [self._tool(name, tool)])
        if self.manifest.service:
            await self._start_service()
        for role in self.category.roles:
            crew = [self._program(role, index) for index in range(self.scenario.crew.get(role, 1))]
            await self._start_crew(role, crew)
        for name, tool in tools:
            if tool.place == "client":
                await self._start_crew(name, [self._tool(name, tool)])
        if self.disk:
            await self.disk.settle()

    async def _start_crew(self, name: str, crew: list[Program]) -> None:
        self.programs[name] = crew
        for program in crew:
            program.start()
        for program in crew:
            await program.wait_ready()

    async def _split_cpus(self) -> None:
        """Sinon, un service rapide volerait du temps au client qui le mesure, et inversement."""
        total = int(await docker("info", "--format", "{{.NCPU}}"))
        if total > 1:
            half = total // 2
            self.cpus = (f"0-{half - 1}", f"{half}-{total - 1}")

    async def _set_up(self, name: str, tool: Tool) -> None:
        """Laisse un outil remplir /data. Ses lignes vont à la charge, comme celles d'un programme."""
        await docker("volume", "create", self.files)
        env = [part for k, v in self.workload.tool_env(name).items() for part in ("-e", f"{k}={v}")]
        with (self.logs / f"{name}.log").open("ab") as errors:
            process = await asyncio.create_subprocess_exec(
                "docker", "run", "--rm", "--name", f"{self.run}-{name}", "--network", "none",
                "-v", f"{self.files}:/data", *env, self.images.tools[name], *tool.command,
                stdout=asyncio.subprocess.PIPE, stderr=errors, limit=1 << 24,
            )  # fmt: skip
            async for raw in process.stdout:
                self.workload.on_line(name, raw.decode().strip(), time.perf_counter())
            if await process.wait():
                raise BenchError(f"the tool {name} failed (see {self.logs / f'{name}.log'})")

    async def _create_service(self) -> None:
        service = self.manifest.service
        count = int(self.cpus[0].split("-")[1]) + 1 if self.cpus else 0
        variables = service.env | self.workload.service_env() | ({"FB_CPUS": str(count)} if count else {})
        env = [part for k, v in variables.items() for part in ("-e", f"{k}={v}")]
        pinned = ["--cpuset-cpus", self.cpus[0]] if self.cpus else []
        data = ["-v", f"{self.disk.volume}:{service.data}"] if self.disk else []
        await docker(
            "create", "--name", self.service_name, "--hostname", "service",
            "--network", f"{self.run}-back", "--network-alias", "backend",
            "--ulimit", self.images.files, *_memory(self.scenario.memory or SERVICE_MEMORY),
            *pinned, *data, *env,
            self.images.service, *service.command,
        )  # fmt: skip

    async def _start_service(self) -> None:
        service, name = self.manifest.service, self.service_name
        if self.scenario.fault == "power_cut" and service.data:
            self.disk = Disk(self.run)
            await self.disk.create()
        await self._create_service()
        if self.scenario.kind != "fault":
            await self._expose(name)
            await docker("start", name)
            return

        # Pour une panne, le service est caché derrière un proxy que le banc contrôle.
        await docker("start", name)
        source = Path(__file__).with_name("proxy.py")
        self.proxy = Program(
            f"{self.run}-proxy",
            ["--network", f"{self.run}-back", *SANDBOX, *_memory(PROGRAM_MEMORY),
             "--ulimit", self.images.files, "-v", f"{source}:/proxy.py:ro", PROXY_IMAGE,
             "python", "-u", "/proxy.py", str(service.port), "backend", str(service.port)],
            self.logs / "proxy.log",
            lambda line, _: self.proxy_replies.put_nowait(line),
        )  # fmt: skip
        self.proxy.start()
        await self.proxy.wait_ready()
        await self._expose(self.proxy.container)

    async def _expose(self, container: str) -> None:
        for name in self.outside:
            await docker("network", "connect", "--alias", "service", f"{self.run}-{name}", container)

    def _program(self, role: str, index: int) -> Program:
        # Sans service, c'est le programme lui-même qu'on teste : la limite du scénario est pour lui.
        memory = PROGRAM_MEMORY if self.manifest.service else self.scenario.memory or PROGRAM_MEMORY
        env = self.workload.env() | {"FB_MEMORY_MB": str(int(_megabytes(memory)))} | self._address()
        folders = ["-v", f"{self.files}:/data:ro"] if self._has_files else []
        folders += ["-v", "/scratch"] if self.category.scratch else []
        return self._container(
            role, index, [*_memory(memory), *folders], env, self.images.adapter, self.manifest.programs[role]
        )

    def _tool(self, name: str, tool: Tool) -> Program:
        """Un outil n'est pas l'auteur, mais il vit dans le même genre de conteneur."""
        flags = [*_memory(PROGRAM_MEMORY)]
        flags += ["--cpuset-cpus", self.cpus[1]] if self.cpus else []
        network = f"{self.run}-{name}" if tool.place == "client" else f"{self.run}-back"
        flags += CLIENT_PORTS if tool.place == "client" else []
        flags += ["--network-alias", name]
        env = self.workload.tool_env(name) | self._address()
        return self._container(name, 0, flags, env, self.images.tools[name], tool.command, network)

    def _container(self, role, index, flags, env, image, argv, network: str = "") -> Program:
        variables = [part for k, v in env.items() for part in ("-e", f"{k}={v}")]
        network = network or f"{self.run}-{role}"
        return Program(
            f"{self.run}-{role}{index + 1}",
            ["--network", network, *SANDBOX, "--ulimit", self.images.files, *flags, *variables, image, *argv],
            self.logs / f"{role}{index + 1}.log",
            lambda line, now: self.workload.on_line(role, line, now),
            lambda: self.workload.on_restart(role, index),
        )

    def _address(self) -> dict[str, str]:
        if not self.manifest.service:
            return {}
        return {"FB_HOST": "service", "FB_PORT": str(self.manifest.service.port)}

    @property
    def _has_files(self) -> bool:
        return any(tool.place == "setup" for tool in self.category.tools.values())

    @property
    def service_name(self) -> str:
        return f"{self.run}-service"

    @property
    def restarts(self) -> int:
        """Plantages des programmes de l'auteur. Un outil du banc qui plante arrête tout."""
        for name in self.category.tools:
            if any(program.restarts for program in self.programs.get(name, [])):
                raise BenchError(f"the bench's own tool {name} crashed (see {self.logs})")
        return sum(p.restarts for role in self.category.roles for p in self.programs[role])

    async def stop_service(self) -> None:
        await docker("stop", "--time", "30", self.service_name)

    async def service_memory(self) -> float:
        usage = await docker("stats", "--no-stream", "--format", "{{.MemUsage}}", self.service_name)
        return _megabytes(usage.split("/")[0])

    async def service_cpu(self, seconds: float) -> float:
        return await cpu_used(self.service_name, seconds)

    def write(self, role: str, lines: list[str], index: int = 0) -> None:
        self.programs[role][index].write(lines)

    async def drain(self) -> None:
        for crew in self.programs.values():
            for program in crew:
                await program.drain()

    async def tell_proxy(self, command: str) -> None:
        self.proxy.process.stdin.write(f"{command}\n".encode())
        reply = await asyncio.wait_for(self.proxy_replies.get(), 10)
        if reply != f"ok {command}":
            raise BenchError(f"the proxy answered {reply!r}")

    async def inject(self) -> Fault:
        """Applique la panne du scénario et renvoie la fenêtre exacte où elle a duré."""
        scenario = self.scenario
        paused = [p.container for p in self.programs[scenario.pause]] if scenario.pause else []
        if paused:
            await docker("pause", *paused)
            await asyncio.sleep(scenario.pause_s)

        begin, finish = self._levers()
        await begin()
        start = time.perf_counter()
        if paused:
            await docker("unpause", *paused)
        if finish is None:
            return Fault(scenario.fault, start, start)
        await asyncio.sleep(max(0.0, start + scenario.duration - time.perf_counter()))
        end = time.perf_counter()
        await finish()
        return Fault(scenario.fault, start, end)

    def _levers(self) -> tuple[Callable[[], Awaitable], Callable[[], Awaitable] | None]:
        """Comment commencer la panne, et comment y mettre fin (None : elle est définitive)."""
        match self.scenario.fault:
            case "network_stall":
                return lambda: self.tell_proxy("stall"), lambda: self.tell_proxy("resume")
            case "network_reset":
                return lambda: self.tell_proxy("reset"), lambda: self.tell_proxy("accept")
            case "service_kill":
                name = self.service_name
                return lambda: docker("kill", "-s", "KILL", name), lambda: docker("start", name)
            case "power_cut":
                return self._cut_power, self._restore_power
            case "program_kill":
                return self.programs[self.scenario.target][0].kill, None
        raise BenchError(f"unknown fault: {self.scenario.fault}")

    async def _service_state(self) -> str:
        """Un programme qui n'arrive pas à se connecter n'est souvent pas le vrai coupable."""
        if not self.manifest.service:
            return ""
        await self._save_log()
        status = await docker(
            "inspect", "--format", "{{.State.Status}} (exit code {{.State.ExitCode}})",
            self.service_name, check=False,
        )  # fmt: skip
        tail = (self.logs / "service.log").read_text(errors="replace")[-1200:].strip()
        return f"\nService: {status or 'missing'}. Last lines:\n{tail or '(nothing)'}"

    async def _save_log(self) -> None:
        """Garde le journal du service : sans lui, un échec serait incompréhensible."""
        with (self.logs / "service.log").open("ab") as log:
            process = await asyncio.create_subprocess_exec(
                "docker", "logs", "--tail", "50000", self.service_name, stdout=log, stderr=log
            )
            await process.wait()

    async def _cut_power(self) -> None:
        await self._save_log()
        await docker("pause", self.service_name)
        # Docker dégèle un conteneur pour le supprimer. Pendant cet instant, le service pourrait
        # confirmer du travail absent de la copie : on ferme donc le réseau avant.
        await self.tell_proxy("reset")
        if self.disk:
            await self.disk.copy()
        await docker("rm", "-f", "-v", self.service_name)
        if self.disk:  # sinon aucun dossier de données n'est déclaré, et rien ne survit
            await self.disk.swap()

    async def _restore_power(self) -> None:
        # Un conteneur neuf : seul le dossier de données déclaré a une chance d'être conservé.
        await self._create_service()
        await docker("start", self.service_name)
        await self.tell_proxy("accept")

    async def close(self) -> None:
        programs = [p for crew in self.programs.values() for p in crew]
        programs += [self.proxy] if self.proxy else []
        for program in programs:
            program.stopping = True
        if self.manifest.service:
            await self._save_log()
        await self._remove_containers()
        await asyncio.gather(*(p.task for p in programs if p.task), return_exceptions=True)
        await self._remove_containers()  # un programme relancé au mauvais moment a pu y échapper
        if self.disk:
            await self.disk.close()
        if self._has_files:
            await docker("volume", "rm", "-f", self.files, check=False)
        for network in self.networks:
            await docker("network", "rm", network, check=False)

    async def _remove_containers(self) -> None:
        listing = await docker(
            "ps", "-a", "--format", "{{.Names}}", "--filter", f"name=^{self.run}-", check=False
        )
        # L'assistant du disque part en dernier : il doit encore débrancher les images.
        names = [name for name in listing.split() if not self.disk or name != self.disk.helper]
        if names:
            await docker("rm", "-f", "-v", *names, check=False)
