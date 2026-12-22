import hashlib
import json
import sys
import time
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "api"))

from _submission import ISSUER, Rejected, parse, verify  # noqa: E402

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
BODY = b'{"schema": 1}'


def token(body: bytes = BODY, key=KEY, **changes) -> str:
    claims = {
        "iss": ISSUER,
        "aud": f"faultboard:{hashlib.sha256(body).hexdigest()}",
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,
        "job_workflow_ref": "Benjamin15/faultboard/.github/workflows/queue.yml@refs/tags/v1",
        "runner_environment": "github-hosted",
        "repository": "moi/ma-queue",
        "repository_id": "42",
        "repository_visibility": "public",
        "sha": "abc",
        "run_id": "7",
    } | changes
    return jwt.encode(claims, key, algorithm="RS256")


def check(value: str, body: bytes = BODY) -> dict:
    return verify(value, body, key_for=lambda _: KEY.public_key())


def test_un_resultat_authentique_est_accepte():
    source = check(token())
    assert source["repository_id"] == 42
    assert source["run_url"] == "https://github.com/moi/ma-queue/actions/runs/7"


def test_un_resultat_modifie_apres_coup_est_refuse():
    with pytest.raises(Rejected, match="jeton"):
        check(token(), body=b'{"schema": 1, "kept": 5}')


def test_un_jeton_signe_par_un_autre_est_refuse():
    with pytest.raises(Rejected, match="jeton"):
        check(token(key=rsa.generate_private_key(public_exponent=65537, key_size=2048)))


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"job_workflow_ref": "moi/ma-queue/.github/workflows/queue.yml@refs/tags/v1"}, "workflow officiel"),
        (
            {"job_workflow_ref": "Benjamin15/faultboard/.github/workflows/queue.yml@refs/heads/test"},
            "workflow officiel",
        ),
        ({"runner_environment": "self-hosted"}, "machine de GitHub"),
        ({"repository_visibility": "private"}, "public"),
        ({"exp": 1}, "jeton"),
        ({"iss": "https://exemple.com"}, "jeton"),
    ],
)
def test_une_provenance_douteuse_est_refusee(changes, message):
    with pytest.raises(Rejected, match=message):
        check(token(**changes))


def result(**queue) -> dict:
    texts = {"name": "x", "version": "1", "profile": "", "notes": "", "guarantee": "at-least-once"}
    return {
        "schema": 1,
        "queue": {"id": "ma-queue", "url": "https://exemple.com"} | texts | queue,
        "faults": 5,
        "suspect": False,
        "scenarios": dict.fromkeys("abcdefg", {}),
    }


def test_un_resultat_complet_passe():
    assert parse(json.dumps(result()).encode())["queue"]["id"] == "ma-queue"


@pytest.mark.parametrize(
    "body",
    [
        b"pas du json",
        b"[]",
        b"{}",
        json.dumps(result(url="javascript:alert(1)")).encode(),
        json.dumps(result(id="../x")).encode(),
        json.dumps(result(notes="x" * 301)).encode(),
        json.dumps(result() | {"suspect": True}).encode(),
        json.dumps(result() | {"faults": 1}).encode(),
    ],
)
def test_un_resultat_mal_forme_ou_suspect_est_refuse(body):
    with pytest.raises(Rejected):
        parse(body)
