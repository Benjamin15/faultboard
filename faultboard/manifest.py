"""Lecture et validation de `faultboard.toml`, le seul fichier que le banc exige d'un auteur."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

GUARANTEES = ("at-least-once", "at-most-once", "exactly-once")
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")
# Une référence qui commence par un tiret deviendrait une option de `docker create`.
_IMAGE = re.compile(r"^[a-z0-9][a-zA-Z0-9._/:@-]{0,250}$")


class ManifestError(ValueError):
    """Le manifeste est absent, incomplet ou incohérent."""


@dataclass(frozen=True)
class Image:
    """Une image Docker : soit déjà publiée, soit à construire depuis un dossier."""

    ref: str | None = None
    build: Path | None = None
    dockerfile: str = "Dockerfile"


@dataclass(frozen=True)
class Manifest:
    path: Path
    id: str
    name: str
    version: str
    url: str
    guarantee: str
    profile: str
    notes: str
    service: Image
    port: int
    service_command: tuple[str, ...]
    service_env: dict[str, str] = field(hash=False)
    adapter: Image
    produce: tuple[str, ...]
    consume: tuple[str, ...]


def load(path: str | Path) -> Manifest:
    path = Path(path)
    if path.is_dir():
        path = path / "faultboard.toml"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ManifestError(f"{path} est introuvable") from None
    except tomllib.TOMLDecodeError as error:
        raise ManifestError(f"{path} n'est pas un TOML valide : {error}") from None

    queue = _table(data, "queue")
    service = _table(data, "service")
    adapter = _table(data, "adapter")

    queue_id = _text(queue, "queue.id")
    if not _ID.match(queue_id):
        raise ManifestError("queue.id : minuscules, chiffres et tirets seulement (2 à 49 caractères)")
    guarantee = _text(queue, "queue.guarantee")
    if guarantee not in GUARANTEES:
        raise ManifestError(f"queue.guarantee doit valoir {', '.join(GUARANTEES)}")
    url = _text(queue, "queue.url")
    if not url.startswith("https://"):
        raise ManifestError("queue.url doit commencer par https://")

    port = service.get("port")
    if not isinstance(port, int) or isinstance(port, bool) or not 0 < port < 65536:
        raise ManifestError("service.port est obligatoire (par exemple 6379)")

    return Manifest(
        path=path.resolve(),
        id=queue_id,
        name=_text(queue, "queue.name"),
        version=_text(queue, "queue.version"),
        url=url,
        guarantee=guarantee,
        profile=_text(queue, "queue.profile", "default"),
        notes=_text(queue, "queue.notes", ""),
        service=_image(service, "service", path.parent),
        port=port,
        service_command=_argv(service, "service.command", required=False),
        service_env={str(k): str(v) for k, v in _table(service, "env", required=False).items()},
        adapter=_image(adapter, "adapter", path.parent),
        produce=_argv(adapter, "adapter.produce"),
        consume=_argv(adapter, "adapter.consume"),
    )


def _table(data: dict, key: str, required: bool = True) -> dict:
    value = data.get(key, None if required else {})
    if not isinstance(value, dict):
        raise ManifestError(f"section [{key}] manquante")
    return value


def _text(table: dict, dotted: str, default: str | None = None) -> str:
    value = table.get(dotted.split(".")[-1], default)
    if not isinstance(value, str) or (default is None and not value.strip()):
        raise ManifestError(f"{dotted} est obligatoire et doit être un texte")
    if len(value) > 300:
        raise ManifestError(f"{dotted} dépasse 300 caractères")
    return value.strip()


def _argv(table: dict, dotted: str, required: bool = True) -> tuple[str, ...]:
    value = table.get(dotted.split(".")[-1], [])
    if not isinstance(value, list) or not all(isinstance(part, str) for part in value):
        raise ManifestError(f'{dotted} doit être une liste, par exemple ["python", "produce.py"]')
    if required and not value:
        raise ManifestError(f"{dotted} est obligatoire")
    return tuple(value)


def _image(table: dict, section: str, base: Path) -> Image:
    ref, build = table.get("image"), table.get("build")
    if bool(ref) == bool(build):
        raise ManifestError(f"[{section}] : indique soit `image`, soit `build`, mais pas les deux")
    if ref:
        if not _IMAGE.match(str(ref)):
            raise ManifestError(f"{section}.image n'est pas une référence d'image valide")
        return Image(ref=str(ref))
    folder = (base / str(build)).resolve()
    dockerfile = str(table.get("dockerfile", "Dockerfile"))
    if not (folder / dockerfile).is_file():
        raise ManifestError(f"[{section}] : aucun {dockerfile} dans {folder}")
    return Image(build=folder, dockerfile=dockerfile)
