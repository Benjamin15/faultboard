"""Réception d'un résultat : qui l'a produit, et est-il intact ?

On ne fait confiance à rien de ce que dit le corps de la requête. Le jeton signé par GitHub
prouve quel workflow a tourné, pour quel dépôt, et sur quelle machine. Son audience contient
l'empreinte du résultat, donc un jeton volé ne permet pas d'envoyer autre chose.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request
from collections.abc import Callable

import jwt

ISSUER = "https://token.actions.githubusercontent.com"
WORKFLOW = re.compile(r"^Benjamin15/faultboard/\.github/workflows/queue\.yml@refs/tags/v\d+(\.\d+)*$")
MAX_BYTES = 200_000
_keys = jwt.PyJWKClient(f"{ISSUER}/.well-known/jwks", cache_keys=True)


class Rejected(Exception):
    """Résultat refusé. Le message est renvoyé tel quel à l'auteur."""


def github_key(token: str) -> object:
    return _keys.get_signing_key_from_jwt(token).key


def verify(token: str, body: bytes, key_for: Callable[[str], object] = github_key) -> dict:
    """Vérifie le jeton et renvoie la provenance du résultat."""
    audience = f"faultboard:{hashlib.sha256(body).hexdigest()}"
    try:
        claims = jwt.decode(
            token,
            key_for(token),
            algorithms=["RS256"],
            issuer=ISSUER,
            audience=audience,
            options={"require": ["exp", "iat", "aud", "iss"]},
        )
    except jwt.PyJWTError as error:
        raise Rejected(f"jeton GitHub refusé : {error}") from None

    if not WORKFLOW.match(claims.get("job_workflow_ref", "")):
        raise Rejected("le résultat ne vient pas du workflow officiel de faultboard")
    if claims.get("runner_environment") != "github-hosted":
        raise Rejected("le test doit tourner sur une machine de GitHub, pas sur la tienne")
    if claims.get("repository_visibility") != "public":
        raise Rejected("le dépôt doit être public pour que chacun puisse vérifier l'adaptateur")
    return {
        "repository": claims["repository"],
        "repository_id": int(claims["repository_id"]),
        "sha": claims["sha"],
        "run_url": f"https://github.com/{claims['repository']}/actions/runs/{claims['run_id']}",
    }


def parse(body: bytes) -> dict:
    """Contrôle les champs que l'auteur peut influencer."""
    if len(body) > MAX_BYTES:
        raise Rejected("résultat trop volumineux")
    try:
        result = json.loads(body)
        queue = result["queue"]
        valid = (
            result["schema"] == 1
            and re.fullmatch(r"[a-z0-9][a-z0-9-]{1,48}", queue["id"])
            and queue["url"].startswith("https://")
            and all(
                isinstance(queue[key], str) and len(queue[key]) <= 300
                for key in ("name", "version", "url", "profile", "notes", "guarantee")
            )
            and result["faults"] == 5
            and len(result["scenarios"]) == 7
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        valid = False
    if not valid:
        raise Rejected("résultat incomplet ou mal formé")
    if result["suspect"]:
        raise Rejected("des tâches sont passées pendant que la queue était injoignable")
    return result


def save(result: dict, source: dict) -> None:
    """Une ligne par dépôt et par queue : personne ne peut écraser celle d'un autre."""
    row = {
        "repository_id": source["repository_id"],
        "queue_id": result["queue"]["id"],
        "result": result,
        "source": source,
        "submitted_at": "now()",
    }
    _supabase("POST", "results?on_conflict=repository_id,queue_id", row, "resolution=merge-duplicates")


def published() -> list[dict]:
    rows = _supabase("GET", "results?select=result,source&hidden=is.false&order=submitted_at.desc&limit=500")
    return [row["result"] | {"source": row["source"]} for row in rows]


def _supabase(method: str, path: str, payload: dict | None = None, prefer: str = "") -> list:
    key = os.environ["SUPABASE_SECRET_KEY"]
    request = urllib.request.Request(
        f"{os.environ['SUPABASE_URL']}/rest/v1/{path}",
        method=method,
        data=json.dumps(payload).encode() if payload else None,
        headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        | ({"Prefer": prefer} if prefer else {}),
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read() or b"[]")
