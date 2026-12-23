"""Nothing private is published, and every workflow action is pinned.

Every file Git tracks is read as text and searched for what would identify a
real TV, network or person: a private address, a MAC address, an e-mail
address, a home directory or a token. Binary files, the brand images, are
skipped. Each pattern is tested against a sample first, so a pattern that has
stopped matching anything fails rather than passing in silence. The samples are
assembled at run time, so this file does not trip its own search.
"""

import re
import subprocess
from functools import cache
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent

# Each kind of finding, with a sample it must catch and one it must let pass.
PATTERNS: dict[str, re.Pattern[str]] = {
    "private IPv4 address": re.compile(
        r"(?<![\d.])(?:10(?:\.\d{1,3}){3}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}"
        r"|192\.168(?:\.\d{1,3}){2}|169\.254(?:\.\d{1,3}){2})(?![\d.])"
    ),
    "MAC address": re.compile(
        r"(?<![0-9A-Fa-f:-])(?:[0-9A-Fa-f]{2}([:-]))(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:-])"
    ),
    # A domain label starts with a letter, so `action@v1.2.3` is no address.
    "e-mail address": re.compile(r"[A-Za-z0-9._%+-]+@((?:[A-Za-z][A-Za-z0-9-]*\.)+[A-Za-z]{2,})\b"),
    "home directory": re.compile(r"/home/[a-z_][\w.-]*/|/Users/[A-Za-z][\w .-]*/|[A-Za-z]:\\Users\\[A-Za-z][\w .-]*\\"),
    "token": re.compile(
        r"\bgh[oprsu]_[A-Za-z0-9]{36,}|\bgithub_pat_[A-Za-z0-9_]{22,}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
        r"|\bAKIA[0-9A-Z]{16}\b|\beyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}"
        r"|\b(?:access_)?token[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9]{8,}",
        re.IGNORECASE,
    ),
}

SAMPLES: dict[str, tuple[str, str]] = {
    "private IPv4 address": ("host " + "192.168" + ".1.20", "version 2026.12.3"),
    "MAC address": ("mac " + ":".join(["a4", "30", "b1", "0c", "11", "22"]), "time 12:30:45"),
    "e-mail address": ("mail " + "someone" + "@" + "mail.test.org", "uses: actions/checkout@v7.0.1"),
    "home directory": ("path " + "/home/" + "someone/token.txt", "path /home/assistant"),
    "token": ("token" + ": " + "12345678", "INPUT_GITHUB_TOKEN: ${{ github.token }}"),
}

# Values that are reserved for documentation, so they name nothing real.
ALLOWED_MACS = re.compile(r"^(?:00[:-]){5}00$|^00[:-]00[:-]5E[:-]00[:-]53[:-][0-9A-F]{2}$", re.IGNORECASE)
ALLOWED_EMAIL_DOMAINS = re.compile(r"^(?:example\.(?:com|net|org)|users\.noreply\.github\.com)$", re.IGNORECASE)


def allowed(kind: str, match: re.Match[str]) -> bool:
    """Whether a match is a documentation value rather than a real one."""
    if kind == "MAC address":
        return ALLOWED_MACS.match(match.group()) is not None
    if kind == "e-mail address":
        return ALLOWED_EMAIL_DOMAINS.match(match.group(1)) is not None
    return False


def findings(text: str) -> list[str]:
    """Every match in a text that is not allowed, as `kind: match`."""
    return [
        f"{kind}: {match.group()}"
        for kind, pattern in PATTERNS.items()
        for match in pattern.finditer(text)
        if not allowed(kind, match)
    ]


@cache
def tracked_text_files() -> dict[str, str]:
    """Every tracked file that decodes as UTF-8, by its path."""
    paths = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True, text=True
    ).stdout.split("\0")
    files = {}
    for path in filter(None, paths):
        try:
            files[path] = (ROOT / path).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
    return files


@pytest.mark.parametrize("kind", PATTERNS)
def test_pattern_catches_its_sample(kind: str) -> None:
    """Each pattern finds its sample, and passes over its near miss."""
    caught, passed = SAMPLES[kind]
    assert any(f.startswith(f"{kind}: ") for f in findings(caught))
    assert findings(passed) == []


@pytest.mark.parametrize(
    "value", ["00:00:00:00:00:00", "00:00:5E:00:53:0A", "someone@example.com", "1+someone@users.noreply.github.com"]
)
def test_documentation_values_are_allowed(value: str) -> None:
    """The ranges reserved for documentation are not findings."""
    assert findings(value) == []


def test_tracked_files_are_read() -> None:
    """The scan sees the repository, not an empty list."""
    files = tracked_text_files()
    assert "pyproject.toml" in files
    assert "custom_components/smart_tv/manifest.json" in files


def test_no_tracked_file_holds_anything_private() -> None:
    """No tracked file names a real address, person, home or secret."""
    problems = [f"{path}: {finding}" for path, text in tracked_text_files().items() for finding in findings(text)]
    assert problems == []


# `uses:` in a workflow: a local path, a Docker image or an action at a ref.
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*['\"]?([^\s'\"#]+)", re.MULTILINE)
PINNED = re.compile(r"^(?:\./.+|docker://[^:@\s]+:\d+\.\d+\.\d+|[\w.-]+/[\w./-]+@v?\d+\.\d+\.\d+)$")


def test_workflow_actions_are_pinned() -> None:
    """Every action and image is pinned to an exact release, never a moving tag."""
    workflows = {path: text for path, text in tracked_text_files().items() if path.startswith(".github/workflows/")}
    assert workflows
    unpinned = [
        f"{path}: {ref}" for path, text in workflows.items() for ref in USES.findall(text) if not PINNED.match(ref)
    ]
    assert unpinned == []


@pytest.mark.parametrize(
    ("ref", "pinned"),
    [
        ("actions/checkout@v7.0.1", True),
        ("kanso-labs/actions/lint-workflows@v4.9.1", True),
        ("docker://ghcr.io/hacs/action:2.0.5", True),
        ("actions/checkout@v7", False),
        ("actions/checkout@v7.0", False),
        ("actions/checkout@main", False),
        ("docker://ghcr.io/hacs/action:main", False),
        ("docker://ghcr.io/hacs/action:2.0", False),
        ("docker://ghcr.io/home-assistant/hassfest:2026.12", False),
    ],
)
def test_pin_rule(ref: str, pinned: bool) -> None:
    """Only an exact release counts as pinned."""
    assert (PINNED.match(ref) is not None) is pinned
