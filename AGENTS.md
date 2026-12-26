# AGENTS.md

Guidance for coding agents working in this repository.

## What this is

A Home Assistant custom integration, installed through HACS, that controls a
Samsung Smart TV over the local network, with no cloud. Its domain is `smart_tv`
and its name "Smart TV". It is written from scratch: see the clean-room rule
below before writing any code.

The work is tracked as issues on the organization's
[Kanso Labs project](https://github.com/orgs/kanso-labs/projects/12): one issue,
one pull request. Nothing in this repository holds the roadmap; read the issue
you are working on.

| Path                            | What it is                                                                                       |
| ------------------------------- | ------------------------------------------------------------------------------------------------ |
| `custom_components/smart_tv`    | The integration                                                                                  |
| `tests/`                        | pytest, through Home Assistant's own `pytest-homeassistant`                                      |
| `.github/workflows`             | `Lint` and `Test`, each ending in a job of that name for the ruleset to require, and the release |
| `scripts/capture.py`            | The capture script for a live TV: standard library only, sanitizes at the source                 |
| `docs/protocol.md`              | Protocol facts from our own captures of a live TV                                                |
| `docs/manual-test-checklist.md` | What to check on a real TV before a release                                                      |
| `docs/limitations.md`           | What each known limitation in the README rests on                                                |

## Commands

Everything runs from the repository root, after `mise install` has put the
Python and uv that `.tool-versions` pins on the path.

| Task                           | Command                             | Notes                                                                                       |
| ------------------------------ | ----------------------------------- | ------------------------------------------------------------------------------------------- |
| Install the tools              | `mise install`                      |                                                                                             |
| Install the dependencies       | `uv sync`                           | Every group: `dev`, `lint`, `test` and `typing`                                             |
| Install the Git hooks          | `uv run pre-commit install`         | Once per clone                                                                              |
| Run the tests                  | `uv run pytest`                     | Against the Home Assistant release `pyproject.toml` pins                                    |
| Lint Python                    | `uv run ruff check`                 |                                                                                             |
| Format Python                  | `uv run ruff format`                | CI's Lint workflow runs `ruff format --check`                                               |
| Check types                    | `uv run mypy`                       | Strict, over the directories in `[tool.mypy] files`                                         |
| Format YAML, JSON and Markdown | `npx prettier --write .`            | pre-commit runs the version `.pre-commit-config.yaml` pins, and CI the one `lint.yaml` pins |
| Run every hook on every file   | `uv run pre-commit run --all-files` | The checks CI runs, apart from pytest, hassfest, HACS and actionlint                        |

There is no root `package.json`, so there is no `format` script. Prettier runs
through `npx`, as in `home-assistant-robot-vacuum-map`, so it needs Node.js with
`npx` on the path. Like the precedent, this repository does not pin Node.

pre-commit runs the same tools as CI, at the same versions, through `uv run` and
`npx`; its hooks are all local, so there is no second set of versions to keep
current. CI does not run pre-commit: it runs the tools directly, and it is the
gate.

## Conventions

### Shared with the other `kanso-labs` repositories

The canonical text is
[`CONVENTIONS.md`](https://github.com/kanso-labs/.github/blob/main/CONVENTIONS.md)
in `kanso-labs/.github`; this is a copy, kept in step by hand. Change that file
first, then every copy.

- **Keys in JSON and YAML are ordered by name.** Files whose order carries
  meaning are exempt: workflows, where step order is execution order;
  changelogs, which are chronological; and `package.json`, where the npm
  ecosystem expects `name` and `version` first.
- **A workflow's filename is the kebab-case of its `name:` field.** Reusable
  workflows, meaning those triggered only by `workflow_call`, take a leading
  underscore.
- **Job names and step names are imperative verb phrases.** Job ids, step ids,
  and matrix keys are exempt.
- **Actions are pinned to exact release tags**, `actions/checkout@v7.0.1`, never
  `@main` and never a tag the publisher moves — `@v7` and `@v7.0` both move.
  Renovate opens the bump pull requests, and it has nothing to open when the pin
  never changes: `frenck/action-app-linter@v2.21` sat still through a repository
  rename and a release that fixed something a consumer was working around,
  because the tag it named was moved onto both.
- **Dependency versions are pinned exactly.** Every `dependencies`,
  `devDependencies`, and `optionalDependencies` entry is a bare version,
  `1.2.3`, never `^1.2.3`, `~1.2.3`, `>=1.2.3`, `*`, `1.x`, or an `||` union.
  Renovate opens those bumps too. `peerDependencies` are the deliberate
  exception: they state what the consumer's own installed copy must satisfy, so
  ranges are correct there and stay.
- **`.tool-versions` pins a fully-specified version on every line**,
  `nodejs <major>.<minor>.<patch>`, never `nodejs 24` or `nodejs lts`.

### Where this repository departs from them

- **`manifest.json` keeps `domain` and `name` first**, because hassfest requires
  it, as `package.json` keeps `name` and `version` first. The other keys are
  ordered by name.
- **`deps` commits release nothing here.** The organization's pull request
  template says "`fix:` / `deps:` a patch release". Here, as in
  `home-assistant-robot-vacuum-map`, every commit belongs to the one root
  package, so a visible `deps` would turn each bump of ruff or of an action into
  a release that HACS offers as an update changing nothing. See Releases.

### Python

ruff lints and formats the Python: line length 120, Home Assistant Core's
correctness, async, logging and security rules, and import sorting, with no
waivers. mypy checks it in strict mode, which is the Platinum rule
`strict-typing`. Prettier formats the YAML, JSON and Markdown. `pyproject.toml`
pins every development dependency exactly, and its `version` of `0.0.0` is only
there because uv needs one: the integration's version is `manifest.json`'s.

A directory joins `[tool.mypy] files` in the pull request that creates it. mypy
fails on a path that does not exist, so the list grows with the tree.

## Working rules

### The clean-room rule

This integration is written from scratch. Copyright protects expression (source
code, prose, translation files, images), not facts or ideas. How a TV answers on
a port, which JSON-RPC method names it accepts, which error code means what, how
long it takes to reach standby: these are facts about a device, and we may learn
them from anyone's documentation and captures. We may not copy code, and the
integration in use today,
[TheFab21/ha-samsungtv-smart](https://github.com/TheFab21/ha-samsungtv-smart)
("the fork" below), mixes Apache-2.0 and LGPL files with contradictory
statements about which applies, so "small quotes are fine" is not a position we
defend. So:

1. **No code is copied or translated line by line** from the fork, from ollo69's
   repository, from `samsungtvws`, or from Home Assistant core. That includes
   tests, test fixtures, `services.yaml`, `strings.json` and every translation
   file.
2. **Written-down facts are the only bridge.** Code is written from the protocol
   facts recorded in this project's issues, from `docs/protocol.md` (our own
   captures) and from the official Home Assistant documentation, each in its own
   words. Whoever implements, a person or an agent, does **not** open the fork's
   source while writing code here.
3. **Every fact that matters is verified again on our TV.** The first target is
   a Samsung Q70C (2023, Tizen); fixtures are our own captures from it,
   sanitized.
4. **For models we do not own,** a fixture is a small hand-written file that
   encodes a documented fact, with its source and date in a comment beside the
   test. It is never a copy of a capture file.
5. **Translations are written fresh.** The Portuguese terms come from the TV's
   own menus, not from another integration's `pt-BR.json`.
6. **No Samsung or Home Assistant trademarks as our brand image.**

### Measure before fixing a contract

A behaviour of the TV is written into code only after it has been captured on a
live TV. What the fork, another project, Samsung's documents or another model
say is a hypothesis until then, and code written from a hypothesis says so in a
comment and in `docs/protocol.md`.

### Probe a setting safely

Record the original value, make the smallest reversible change, read it back,
restore the original, read again. `scripts/capture.py probe` does exactly this:
it asks at the keyboard before the change, and restores the original without
asking, whatever stops the probe after the change.

### No pairing without a person

No script, test or agent calls `createAccessToken` unless the TV's owner asked
for it in that session: it puts a prompt on the screen and may sign another
controller out. `scripts/capture.py` pairs only through its `pair` command, and
only when started with `--allow-pairing`; a test holds it to that.

### No identifier of a real TV in the repository

No UUID, MAC address, serial number, token or address of a real TV appears in
any tracked file, a diff or a pull request. Captures are sanitized before they
are committed, and a token is read from a file outside the repository, never
printed. Secret scanning with push protection is on, and
`tests/test_publication.py` scans every tracked file for the rest: private
addresses, MAC addresses, e-mail addresses, home directories and token-shaped
strings. It cannot tell a real UUID or serial number from a made-up one, so
those rest on the sanitizer in `scripts/capture.py`, which replaces them by
fixed fake values and refuses to write a file in which one survives, and on
review.

### The development machine

It runs under WSL2, whose network may not pass limited broadcasts, so a
Wake-on-LAN or SSDP test from it proves nothing until the same test has been run
from the Home Assistant host.

## Releases

HACS installs an integration from its GitHub releases, so nothing reaches an
installed instance until a release is cut. release-please cuts them, through the
shared workflow in
[`kanso-labs/actions`](https://github.com/kanso-labs/actions). Every push to
`main` keeps one release pull request current. The first one, v0.1.0, is merged
by hand: `auto-merge` is `false` in the workflow until then. After that, the
daily run merges it. That run is scheduled for 12:15 UTC and often starts hours
later. So whatever is on `main` by then ships, with nobody asked: a change that
a real TV has to confirm is checked on one before it is merged. The workflow can
be started by hand to propose again, not to release.

- **`feat` and `fix` release.** Below 1.0.0, `feat` takes a minor and `fix` a
  patch. Two rare types, `perf` and `revert`, are in the changelog too, and
  release a patch. Every other type, `deps` included, is hidden from it.
- **`manifest.json`'s `version` is written by release-please**, with
  `.release-please-manifest.json`. Never edit either by hand;
  `tests/test_release.py` holds them together.
- **Only the organization's application can create a `v*` tag**, so a release
  cannot be tagged by hand.
- **1.0.0 is chosen, not reached**: `release-as` in
  `release-please-config.json`, set in one pull request and removed in the next.
  A `Release-As:` footer would be lost in the squash.
- **A breaking change carries its migration note in the pull request body**, in
  a `BEGIN_COMMIT_OVERRIDE` block, because the squash keeps only the title.

### Renovate

The organization's runner in
[`kanso-labs/renovate`](https://github.com/kanso-labs/renovate) manages this
repository, and `.github/renovate.json` shapes what it opens:

- **The hassfest image, `homeassistant` and `pytest-homeassistant`** move
  together, in one "Home Assistant" pull request.
- **`.tool-versions`** is read by Renovate's `asdf` manager. Its `mise` manager
  reads only `mise.toml` files.
- **Python takes patches but never a new minor.** Home Assistant runs the
  integration on its own Python, so the tests stay on its line. The next minor
  moves by hand, with `requires-python`, mypy's `python_version` and ruff's
  `target-version`.
- **Prettier is pinned twice**, in the pre-commit hook and in `lint.yaml`'s
  `PRETTIER_VERSION`. Each pin carries a `# renovate:` comment that a custom
  manager reads, with the same `depName`, so both move in one pull request. No
  version is written in prose anywhere else, since Renovate would not move it.

### Dependabot

Dependabot opens security fixes only, with `open-pull-requests-limit: 0` on each
entry of `.github/dependabot.yaml`. Both entries are typed `deps`, since nothing
they cover ships: the manifest has no requirements. If it ever gains one, its
fixes have to be typed `fix` so they release.

## Commits and pull requests

Pull requests are squash-merged, with the pull request title as the commit
subject and an empty body. That title becomes the only commit on `main` and the
only thing release-please reads, so it is a Conventional Commit:

| Type of the pull request title | Effect               |
| ------------------------------ | -------------------- |
| `feat`                         | releases, minor bump |
| `fix`, `perf`, `revert`        | releases, patch bump |
| anything else                  | no release           |

A `!` marks a breaking change, which also takes a minor below 1.0.0.

One issue, one pull request. Pull requests are stacked only where one needs the
one below it. Write branch commits conventionally anyway: they are what a
reviewer reads while the pull request is open.
