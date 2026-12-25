"""Checks on the captures of a live TV in tests/fixtures/q70c.

The publication test catches private addresses, MAC addresses and token-shaped
strings, but it cannot tell a real UUID or serial number from a made-up one.
These checks hold every fixture to the fake values the capture script writes.
"""

from __future__ import annotations

import ipaddress
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "q70c"
FILES = sorted(FIXTURES.glob("*"))
NAME = re.compile(
    r"^(standby|home|app|hdmi|hdr)-[A-Za-z]+\.json$"
    r"|^session-\d{4}-\d{2}-\d{2}-[a-z]+(-[a-z]+)*\.json$"
)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
FAKE_UUID = re.compile(r"^00000000-0000-4000-8000-\d{12}$")
DOTTED_QUAD = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])")
DOCUMENTATION = ipaddress.ip_network("192.0.2.0/24")
VERSION_KEY = re.compile(r"version", re.IGNORECASE)


def pairs(value: Any, key: str = "") -> Iterator[tuple[str, Any]]:
    """Every key and leaf value in a JSON document, at any depth."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from pairs(v, k)
    elif isinstance(value, list):
        for item in value:
            yield from pairs(item, key)
    else:
        yield key, value


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def test_there_are_fixtures() -> None:
    """The directory is where the tests expect it."""
    assert FILES


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_fixture_parses(path: Path) -> None:
    """Each file is JSON."""
    load(path)


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_fixture_name(path: Path) -> None:
    """Each file is named `<state>-<method>.json` or `session-<date>-<what>.json`."""
    assert NAME.match(path.name)


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_every_uuid_is_fake(path: Path) -> None:
    """No real UUID survives."""
    for found in UUID.findall(path.read_text(encoding="utf-8")):
        assert FAKE_UUID.match(found), f"{path.name}: a UUID that is not the fake one"


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_every_serial_and_token_is_fake(path: Path) -> None:
    """Serial numbers and access tokens hold the fake values."""
    for key, value in pairs(load(path)):
        if key == "serialNumber":
            assert value == "SERIAL0001", path.name
        if key == "AccessToken":
            assert value == "REDACTED-TOKEN", path.name


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_every_address_is_a_documentation_address(path: Path) -> None:
    """Any dotted quad outside a version field is in 192.0.2.0/24."""
    for key, value in pairs(load(path)):
        if not isinstance(value, str) or VERSION_KEY.search(key):
            continue
        for quad in DOTTED_QUAD.findall(value):
            assert ipaddress.ip_address(quad) in DOCUMENTATION, f"{path.name}: {key}"
