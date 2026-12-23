"""Le disque ne garde que ce qui l'a vraiment atteint : sinon « courant coupé » ne prouverait rien."""

import asyncio
import secrets
import shutil

import pytest

from faultboard.disk import TOOLS_IMAGE, Disk
from faultboard.docker import docker

WRITE = """
echo ancien > /data/installation; touch /data/pret; sleep 1
while [ ! -e /data/charge ]; do sleep 0.1; done
echo ok > /data/confirme && sync /data/confirme
echo non > /data/en-memoire
echo ECRIT; sleep 60
"""


async def _scenario() -> tuple[str, str]:
    run = f"fb-test{secrets.token_hex(3)}"
    disk, writer = Disk(run), f"{run}-writer"
    try:
        await disk.create()
        await docker(
            "run", "-d", "--name", writer, "-v", f"{disk.volume}:/data", TOOLS_IMAGE, "sh", "-c", WRITE
        )
        while "pret" not in await docker("exec", writer, "ls", "/data"):
            await asyncio.sleep(0.1)
        await disk.settle()
        await docker("exec", writer, "touch", "/data/charge")
        while "ECRIT" not in await docker("logs", writer):
            await asyncio.sleep(0.1)
        before = await docker("exec", writer, "ls", "/data")

        await docker("pause", writer)
        await disk.copy()
        await docker("rm", "-f", writer)
        await disk.swap()
        after = await docker("run", "--rm", "-v", f"{disk.volume}:/data", TOOLS_IMAGE, "ls", "/data")
        return before, after
    finally:
        await docker("rm", "-f", writer, check=False)
        await disk.close()


@pytest.mark.docker
def test_seul_ce_qui_a_atteint_le_disque_survit_a_la_coupure():
    if not shutil.which("docker"):
        pytest.skip("Docker est nécessaire")
    before, after = asyncio.run(_scenario())
    assert {"installation", "confirme", "en-memoire"} <= set(before.split())
    assert {"installation", "confirme"} <= set(after.split())
    assert "en-memoire" not in after
