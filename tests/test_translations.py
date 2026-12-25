"""The English and the Portuguese say the same things."""

import json
import re
from pathlib import Path

import pytest

TRANSLATIONS = Path(__file__).parent.parent / "custom_components" / "smart_tv" / "translations"


def flatten(value: object, path: str = "") -> dict[str, str]:
    """Every string in a translation file, by its path."""
    if isinstance(value, dict):
        return {key: text for name, child in value.items() for key, text in flatten(child, f"{path}.{name}").items()}
    assert isinstance(value, str)
    return {path.removeprefix("."): value}


def load(language: str) -> dict[str, str]:
    """A translation file, flat."""
    return flatten(json.loads((TRANSLATIONS / f"{language}.json").read_text(encoding="utf-8")))


@pytest.fixture(name="english")
def english_fixture() -> dict[str, str]:
    """The English strings."""
    return load("en")


@pytest.fixture(name="portuguese")
def portuguese_fixture() -> dict[str, str]:
    """The Portuguese strings."""
    return load("pt-BR")


def test_languages() -> None:
    """Both languages are there, and no unfinished third."""
    assert sorted(path.name for path in TRANSLATIONS.iterdir()) == ["en.json", "pt-BR.json"]


def test_same_strings(english: dict[str, str], portuguese: dict[str, str]) -> None:
    """Neither language lacks a string, or has an empty one."""
    assert english.keys() == portuguese.keys()
    assert all(text.strip() for text in [*english.values(), *portuguese.values()])


def test_same_placeholders(english: dict[str, str], portuguese: dict[str, str]) -> None:
    """A string takes the same values in both languages."""
    names = re.compile(r"\{(\w+)\}")
    for key, text in english.items():
        assert sorted(names.findall(text)) == sorted(names.findall(portuguese[key])), key
