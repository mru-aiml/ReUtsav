"""Load the existing root AI package under a non-colliding module name.

The backend and the AI prototype both use the top-level name ``app``. Registering
the root prototype as ``reutsav_ai`` lets the Phase 3 endpoint reuse the existing
Strands modules without shadowing the Phase 2 backend package.
"""
from __future__ import annotations

import importlib
import importlib.machinery
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

_PACKAGE = "reutsav_ai"
_ROOT_AI = Path(__file__).resolve().parents[3] / "app"


def load_ai_package() -> ModuleType:
    existing = sys.modules.get(_PACKAGE)
    if existing is not None:
        return existing

    if not (_ROOT_AI / "agents" / "__init__.py").is_file():
        raise RuntimeError("The ReUtsav AI module is not available")

    spec = importlib.machinery.ModuleSpec(_PACKAGE, loader=None, is_package=True)
    spec.submodule_search_locations.append(str(_ROOT_AI))
    module = importlib.util.module_from_spec(spec)
    sys.modules[_PACKAGE] = module
    return module


def ai_import(module: str):
    """Import a root AI submodule, e.g. ai_import('agents.schemas')."""
    load_ai_package()
    return importlib.import_module(f"{_PACKAGE}.{module}")
