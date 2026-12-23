"""Enveloppe minimale autour de la commande `docker`."""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import shlex

from .manifest import Image


class DockerError(RuntimeError):
    pass


async def docker(*args: str, check: bool = True, quiet: bool = False) -> str:
    process = await asyncio.create_subprocess_exec(
        "docker", *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, err = await process.communicate()
    if check and process.returncode != 0:
        detail = err.decode(errors="replace").strip()[-1500:]
        raise DockerError(f"docker {' '.join(args[:3])}… failed:\n{detail}")
    return "" if quiet else out.decode(errors="replace").strip()


async def prepare(image: Image, tag: str) -> str:
    """Construit ou télécharge une image, et renvoie la référence à lancer."""
    if image.ref:
        found = await docker("image", "ls", "-q", image.ref)
        if not found:
            await docker("pull", "-q", image.ref)
        return image.ref
    # Échappatoire pour les réseaux d'entreprise (proxy, certificats) : options de `docker build`.
    extra = shlex.split(os.environ.get("FAULTBOARD_BUILD_ARGS", ""))
    await docker(
        "build", "-q", *extra, "-t", tag, "-f", str(image.build / image.dockerfile), str(image.build)
    )
    return tag


async def cpu_used(container: str, seconds: float) -> float:
    """Nombre de processeurs occupés en moyenne. `docker stats` en donne une mesure par seconde."""
    process = await asyncio.create_subprocess_exec(
        "docker", "stats", "--format", "{{.CPUPerc}}", container, stdout=asyncio.subprocess.PIPE
    )
    output = b""
    try:
        async with asyncio.timeout(seconds):
            while chunk := await process.stdout.read(4096):
                output += chunk
    except TimeoutError:
        pass
    finally:
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        await process.wait()
    samples = [float(value) for value in re.findall(rb"([0-9.]+)%", output)]
    if len(samples) < 2:
        raise DockerError(f"docker stats gave no processor usage for {container}")
    # Le premier relevé couvre un instant trop court pour vouloir dire quelque chose.
    return sum(samples[1:]) / len(samples[1:]) / 100
