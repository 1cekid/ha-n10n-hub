"""Load the pure modules without importing the package __init__ (which needs Home Assistant)."""

import sys
import types
from pathlib import Path

PKG = "custom_components.n10n_hub"
ROOT = Path(__file__).resolve().parent.parent.parent / "custom_components" / "n10n_hub"

for name, path in (("custom_components", ROOT.parent), (PKG, ROOT)):
    module = types.ModuleType(name)
    module.__path__ = [str(path)]
    sys.modules[name] = module
