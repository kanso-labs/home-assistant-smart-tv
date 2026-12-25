"""The wire-level package stands on its own."""

import ast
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


def imported(module: Path) -> set[str]:
    """What a module imports, at its top or inside a function; `..` for what lies outside."""
    names = set()
    for node in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name.partition(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add(".." if node.level > 1 else "." if node.level else str(node.module).partition(".")[0])
    return names


def test_nothing_mentions_home_assistant() -> None:
    """No import anywhere names Home Assistant, or the integration around the package."""
    modules = list((INTEGRATION / "samsung").rglob("*.py"))
    assert modules
    for module in modules:
        assert not imported(module) & {"homeassistant", "custom_components", ".."}, module.name


def test_package_loads_without_home_assistant() -> None:
    """Every module loads where Home Assistant cannot be imported."""
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT, str(INTEGRATION)], capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr
    assert "samsung.rest" in result.stdout.split()
