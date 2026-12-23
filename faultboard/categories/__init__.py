"""Les catégories disponibles. Chaque sous-dossier qui expose `CATEGORY` en est une."""

from __future__ import annotations

import importlib
import pkgutil

from ..category import Category
from ..manifest import ManifestError

_registry: dict[str, Category] = {}


def register(category: Category) -> Category:
    _registry[category.id] = category
    return category


def every() -> list[Category]:
    return [_registry[key] for key in sorted(_registry)]


def get(category_id: str) -> Category:
    try:
        return _registry[category_id]
    except KeyError:
        known = ", ".join(sorted(_registry))
        raise ManifestError(f"category « {category_id} » inconnue. Disponibles : {known}") from None


for _module in pkgutil.iter_modules(__path__):
    register(importlib.import_module(f"{__name__}.{_module.name}").CATEGORY)
