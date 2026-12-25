"""The wire-level package stands on its own."""

import subprocess
import sys
from pathlib import Path

INTEGRATION = Path(__file__).parents[2] / "custom_components" / "smart_tv"

# Imports every module of the package as a package of its own, in a Python where
# importing Home Assistant fails.
SCRIPT = """
import importlib, pkgutil, sys
sys.modules["homeassistant"] = None
sys.path.insert(0, sys.argv[1])
import samsung
for module in pkgutil.walk_packages(samsung.__path__, "samsung."):
    importlib.import_module(module.name)
    print(module.name)
"""


def test_nothing_imports_home_assistant() -> None:
    """Every module loads where Home Assistant cannot be imported."""
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT, str(INTEGRATION)], capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr
    assert "samsung.rest" in result.stdout.split()
