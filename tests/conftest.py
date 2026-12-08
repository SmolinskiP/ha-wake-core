"""Pytest configuration.

The engine modules are pure Python. The package __init__ imports Home
Assistant, so the package is registered here without executing it.
"""

from __future__ import annotations

import sys
from pathlib import Path
import types

ROOT = Path(__file__).resolve().parent.parent
PACKAGE_DIR = ROOT / "custom_components" / "wake_core"

for name, path in (
    ("custom_components", PACKAGE_DIR.parent),
    ("custom_components.wake_core", PACKAGE_DIR),
):
    if name not in sys.modules:
        module = types.ModuleType(name)
        module.__path__ = [str(path)]
        sys.modules[name] = module
