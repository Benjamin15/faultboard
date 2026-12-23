"""Lecture et validation de `faultboard.toml`, le seul fichier que le banc exige d'un auteur."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .text import Text, is_text

_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")
# Une référence qui commence par un tiret deviendrait une option de `docker create`.
_IMAGE = re.compile(r"^[a-z0-9][a-zA-Z0-9._/:@-]{0,250}$")
_FOLDER = re.compile(r"^(/[a-zA-Z0-9._-]+)+$")


class ManifestError(ValueError):
    """Le manifeste est absent, incomplet ou incohérent."""


@dataclass(frozen=True)
class Image:
    """Une image Docker : soit déjà publiée, soit à construire depuis un dossier."""

    ref: str | None = None
    build: Path | None = None
    dockerfile: str = "Dockerfile"


@dataclass(frozen=True)
class Service:
    """La techno testée, quand elle tourne comme un serveur."""

    image: Image
    port: int
    data: str = ""  # dossier où elle garde ses données, seul à survivre à une coupure de courant
    command: tuple[str, ...] = ()
    env: dict[str, str] = field(default_factory=dict, hash=False)


@dataclass(frozen=True)
class Manifest:
    path: Path
    category: str
    id: str
    name: str
    version: str
    url: str
    guarantee: str
    profile: Text
    notes: Text
    service: Service | None
    adapter: Image | None  # absent quand la catégorie fournit elle-même les programmes
    programs: dict[str, tuple[str, ...]] = field(hash=False)


def load(path: str | Path) -> Manifest:
    """Lit un manifeste. Ce qui dépend de la catégorie est contrôlé par la catégorie."""
    path = Path(path)
    if path.is_dir():
        path = path / "faultboard.toml"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ManifestError(f"{path} not found") from None
    except tomllib.TOMLDecodeError as error:
        raise ManifestError(f"{path} is not valid TOML: {error}") from None

    tech, adapter = _table(data, "tech"), _table(data, "adapter", required=False)
    category = _text(data, "category")
    tech_id = _text(tech, "tech.id")
    for name, value in (("category", category), ("tech.id", tech_id)):
        if not _ID.match(value):
            raise ManifestError(f"{name}: lowercase letters, digits and dashes only (2 to 49 characters)")
    url = _text(tech, "tech.url")
    if not url.startswith("https://"):
        raise ManifestError("tech.url must start with https://")

    programs = _table(adapter, "programs", "adapter.programs") if adapter else {}
    return Manifest(
        path=path.resolve(),
        category=category,
        id=tech_id,
        name=_text(tech, "tech.name"),
        version=_text(tech, "tech.version"),
        url=url,
        guarantee=_text(tech, "tech.guarantee"),
        profile=_words(tech, "tech.profile"),
        notes=_words(tech, "tech.notes"),
        service=_service(data["service"], path.parent) if "service" in data else None,
        adapter=_image(adapter, "adapter", path.parent) if adapter else None,
        programs={role: _argv(programs, f"adapter.programs.{role}") for role in programs},
    )


def is_manifest(path: Path) -> bool:
    """Un dossier peut contenir d'autres fichiers TOML, comme le Cargo.toml de Rust."""
    return "category" in tomllib.loads(path.read_text(encoding="utf-8"))


def _service(table: object, base: Path) -> Service:
    if not isinstance(table, dict):
        raise ManifestError("[service] must be a section")
    port = table.get("port")
    if not isinstance(port, int) or isinstance(port, bool) or not 0 < port < 65536:
        raise ManifestError("service.port is required (for example 6379)")
    data = _text(table, "service.data", "")
    if data and not _FOLDER.match(data):
        raise ManifestError("service.data must be an absolute path, for example /var/lib/my-tech")
    return Service(
        image=_image(table, "service", base),
        port=port,
        data=data,
        command=_argv(table, "service.command", required=False),
        env={str(k): str(v) for k, v in _table(table, "env", required=False).items()},
    )


def _table(data: dict, key: str, dotted: str = "", required: bool = True) -> dict:
    value = data.get(key, None if required else {})
    if not isinstance(value, dict) or (required and not value):
        raise ManifestError(f"missing section [{dotted or key}]")
    return value


def _text(table: dict, dotted: str, default: str | None = None) -> str:
    value = table.get(dotted.split(".")[-1], default)
    if not isinstance(value, str) or (default is None and not value.strip()):
        raise ManifestError(f"{dotted} is required and must be text")
    if len(value) > 300:
        raise ManifestError(f"{dotted} is longer than 300 characters")
    return value.strip()


def _words(table: dict, dotted: str) -> Text:
    """Un texte facultatif, éventuellement donné en anglais et en français."""
    value = table.get(dotted.split(".")[-1], "")
    if not is_text(value):
        raise ManifestError(f"{dotted} must be text, or a table with en and fr")
    if any(len(text) > 300 for text in ([value] if isinstance(value, str) else value.values())):
        raise ManifestError(f"{dotted} is longer than 300 characters")
    return value


def _argv(table: dict, dotted: str, required: bool = True) -> tuple[str, ...]:
    value = table.get(dotted.split(".")[-1], [])
    if not isinstance(value, list) or not all(isinstance(part, str) for part in value):
        raise ManifestError(f'{dotted} must be a list, for example ["python", "main.py"]')
    if required and not value:
        raise ManifestError(f"{dotted} is required")
    return tuple(value)


def _image(table: dict, section: str, base: Path) -> Image:
    ref, build = table.get("image"), table.get("build")
    if bool(ref) == bool(build):
        raise ManifestError(f"[{section}]: give either `image` or `build`, not both")
    if ref:
        if not _IMAGE.match(str(ref)):
            raise ManifestError(f"{section}.image is not a valid image reference")
        return Image(ref=str(ref))
    folder = (base / str(build)).resolve()
    dockerfile = str(table.get("dockerfile", "Dockerfile"))
    if not (folder / dockerfile).is_file():
        raise ManifestError(f"[{section}]: no {dockerfile} in {folder}")
    return Image(build=folder, dockerfile=dockerfile)
