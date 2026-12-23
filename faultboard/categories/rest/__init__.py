"""API REST : la même petite API, écrite avec des technos différentes.

L'auteur fournit seulement son service. La catégorie fournit le client qui l'interroge et le
service dont il dépend, parce qu'un client différent par techno fausserait la comparaison.
"""

from __future__ import annotations

import asyncio
import json
import secrets
import time
from pathlib import Path

from ...category import Category, Count, Headline, Metric, Outcome, Tool, Unit, Workload, speed_metrics
from ...scenario import Scenario
from ...text import both

HERE = Path(__file__).resolve().parent
PATIENCE = 90.0  # aucun ordre donné au client ne dure aussi longtemps
# Peu de clients pendant la chauffe : sous forte charge, Java et .NET n'ont plus assez de processeur
# pour compiler leur code, et restent lents bien plus longtemps. Les appels, eux, passent leur temps
# à attendre l'autre service, donc il en faut davantage.
HEATERS = {"orders": 4, "products": 64}


class RestWorkload(Workload):
    """Donne des ordres au client, un par ligne, et additionne ce qu'il rapporte."""

    paced = False

    def __init__(self, scenario, stage) -> None:
        super().__init__(scenario, stage)
        self.secret = secrets.token_hex(16)  # partagé par le client et la dépendance, pas par le service
        self.replies: asyncio.Queue[dict] = asyncio.Queue()
        self.counts = dict.fromkeys(("lost", "wrong", "late", "accepted"), 0)
        self.metrics: dict[str, float] = {}
        self.completions: list[float] = []

    def service_env(self) -> dict[str, str]:
        return {"FB_UPSTREAM": "http://upstream:9000"}

    def tool_env(self, name: str) -> dict[str, str]:
        return {"FB_SECRET": self.secret}

    def on_line(self, role: str, line: str, now: float) -> None:
        self.replies.put_nowait(json.loads(line))

    async def play(self) -> None:
        for steps in self.scenario.options.get("steps", [self.scenario.options]):
            await self._step(steps)

    async def _step(self, steps: dict) -> None:
        if heat := steps.get("heat"):
            # En production, un service tourne depuis longtemps. Sans ça, on jugerait surtout le
            # démarrage des technos qui compilent leur code en cours de route, comme Java.
            what = steps.get("what", "orders")
            await self._ask("load", what=what, connections=HEATERS[what], seconds=heat)
        if held := steps.get("block"):
            await self._ask("block", what=held, connections=steps["held"])
        if steps["do"] == "redeploy":
            await self._redeploy(steps["connections"])
            return
        keys = ("what", "connections", "rate", "seconds", "warmup", "within")
        order = self._ask(steps["do"], **{key: steps[key] for key in keys if key in steps})
        if "per_core" in self.scenario.metrics:
            reply, cores = await asyncio.gather(order, self._cores(steps))
            self.metrics["per_core"] = reply["ok"] / reply["seconds"] / cores
        else:
            reply = await order
        self._add(reply)
        if reply["seconds"]:
            self.metrics["throughput"] = reply["ok"] / reply["seconds"]
        self.metrics |= {"p50": reply["p50_ms"], "p99": reply["p99_ms"]}
        if self.scenario.kind == "measure":
            self.metrics["memory"] = await self.stage.service_memory()

    async def _cores(self, steps: dict) -> float:
        """Les processeurs que le service occupe une fois chaud, sans déborder sur la fin."""
        await asyncio.sleep(steps["warmup"] + 0.5)
        return await self.stage.service_cpu(steps["seconds"] - 1)

    async def _redeploy(self, connections: int) -> None:
        """Arrête le service pendant qu'il répond. Ce qu'il a déjà reçu doit aboutir.

        Aucune requête ne part ensuite, comme derrière un répartiteur de charge qui a retiré
        l'instance : on ne juge que ce que le service avait déjà entre les mains.
        """
        await self._ask("inflight", until="sent", connections=connections)
        await self.stage.stop_service()
        self._add(await self._reply("inflight"))

    async def _ask(self, do: str, until: str = "", **details) -> dict:
        self.stage.write("client", [json.dumps({"do": do} | details)])
        return await self._reply(until or do)

    async def _reply(self, done: str) -> dict:
        reply = await asyncio.wait_for(self.replies.get(), PATIENCE)
        if reply["done"] != done:
            raise RuntimeError(f"the client answered {reply} instead of {done}")
        return reply

    def _add(self, reply: dict) -> None:
        for key in self.counts:
            self.counts[key] += reply[key]
        if reply["ok"]:
            self.completions.append(time.perf_counter())

    def outcome(self, origin, fault) -> Outcome:
        return Outcome(self.counts, self.metrics, self.completions)


class Rest(Category):
    id = "rest"
    name = both("REST APIs", "API REST")
    tagline = both(
        "The same small API written with each technology. We count the requests it drops, "
        "answers wrongly or leaves waiting.",
        "La même petite API écrite avec chaque techno. On compte les requêtes perdues, mal traitées "
        "ou laissées en attente.",
    )
    unit = Unit(both("request", "requête"), both("requests", "requêtes"))
    guarantees = {
        "reliable": both(
            "every request gets a correct answer in time",
            "chaque requête reçoit une bonne réponse à temps",
        )
    }
    metrics = (
        # Notre client sature avant les services les plus rapides : le débit brut mesurerait le client.
        # Rapporté au processeur que le service a consommé, il ne dépend plus que du service.
        Metric("per_core", both("Throughput per core", "Débit par cœur"), both("requests/s", "requêtes/s")),
        # Ici le test a un plafond, qui ne dépend pas de la machine : rien à corriger par un ratio.
        Metric(
            "throughput", both("Throughput", "Débit"), both("requests/s", "requêtes/s"), ranked_by="value"
        ),
        *(metric for metric in speed_metrics(unit) if metric.id != "throughput"),
        Metric("memory", both("Memory used", "Mémoire occupée"), both("MB", "Mo"), better="lower"),
    )
    counts = (
        Count(
            "lost",
            both("dropped request", "requête perdue"),
            both("dropped requests", "requêtes perdues"),
            bad=True,
        ),
        Count(
            "wrong",
            both("wrong answer", "mauvaise réponse"),
            both("wrong answers", "mauvaises réponses"),
            bad=True,
        ),
        Count(
            "late",
            both("answer too late", "réponse trop tardive"),
            both("answers too late", "réponses trop tardives"),
            bad=True,
        ),
        Count(
            "accepted",
            both("invalid request accepted", "requête invalide acceptée"),
            both("invalid requests accepted", "requêtes invalides acceptées"),
            bad=True,
        ),
    )
    headlines = (
        Headline(both("Throughput per core", "Débit par cœur"), "commandes", "per_core"),
        Headline(both("Calls to a service", "Appels à un service"), "appels", "throughput"),
        Headline(both("Latency", "Latence"), "latence", "p99"),
        Headline(both("Memory", "Mémoire"), "commandes", "memory"),
    )
    tools = {
        "upstream": Tool("backend", HERE / "tool", ("/rest", "upstream")),
        "client": Tool("client", HERE / "tool", ("/rest", "client")),
    }
    split_cpus = True
    folder = HERE
    reference = HERE.parents[2] / "adapters" / "rest" / "flask"

    def workload(self, scenario, stage) -> RestWorkload:
        return RestWorkload(scenario, stage)

    def kept(self, guarantee: str, counts: dict[str, int]) -> bool:
        return not any(counts.values())

    def contract(self) -> Scenario:
        products = {"do": "pace", "what": "products", "rate": 20, "seconds": 2}
        return Scenario("contract", "Contract", "", "trial", options={"steps": [{"do": "invalid"}, products]})


CATEGORY = Rest()
