"""Make the root AI package importable when root pytest.ini points at backend/.

This conftest is loaded only for app/tests, so it does not change the backend
test import path or the documented Phase 2 test command.
"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_BACKEND = (_ROOT / "backend").resolve()

# pytest.ini adds backend/ to sys.path for Phase 2. Drop it for AI tests only.
sys.path[:] = [p for p in sys.path if p and Path(p).resolve() != _BACKEND]
for _name in [n for n in sys.modules if n == "app" or n.startswith("app.")]:
    del sys.modules[_name]
sys.path.insert(0, str(_ROOT))
