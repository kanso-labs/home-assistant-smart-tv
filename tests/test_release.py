"""What release-please writes stays in step.

It keeps the version in a file of its own and copies it into the integration's
manifest. An edit by hand of either one shows here, before a release does it.
"""

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parent.parent


def read(path: str) -> Any:
    """A JSON file of the repository."""
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_versions_agree() -> None:
    """The manifest that release-please writes is ours, and has the version that it last released."""
    [written] = read("release-please-config.json")["packages"]["."]["extra-files"]
    assert written["path"] == "custom_components/smart_tv/manifest.json"
    assert read(written["path"])["version"] == read(".release-please-manifest.json")["."]
