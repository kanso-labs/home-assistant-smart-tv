# Plan: a local Samsung Smart TV integration for Home Assistant, written from scratch

- **Status:** approved by Rodrigo on 2026-12-22, with every recommendation as
  written ([section 20](#20-open-questions-for-rodrigo)). Planning only: no
  integration code exists yet.
- **Date:** 2026-12-22.
- **Repository:**
  [`kanso-labs/home-assistant-smart-tv`](https://github.com/kanso-labs/home-assistant-smart-tv)
  (public, empty, branch `main`; transferred into the `kanso-labs` organization
  on 2026-12-22).
- **First target:** Samsung QN65Q70CAGXZD (2023 QLED Q70C, Tizen), wired.
- **Reference integration read for this plan:**
  [TheFab21/ha-samsungtv-smart at tag 9.19.0](https://github.com/TheFab21/ha-samsungtv-smart/tree/9.19.0),
  the version installed in Rodrigo's Home Assistant.
- **Also surveyed:** the other Samsung TV integrations and libraries found on
  GitHub, in the Marketplace catalog and on the community forum
  ([section 6](#6-other-integrations-what-to-take-from-each)).

## Contents

1. [Summary](#1-summary)
2. [What was read, and how sources are cited](#2-what-was-read-and-how-sources-are-cited)
3. [Goals and non-goals](#3-goals-and-non-goals)
4. [Licensing and clean-room rules](#4-licensing-and-clean-room-rules)
5. [What is upstream and what is the fork's own work](#5-what-is-upstream-and-what-is-the-forks-own-work)
6. [Other integrations: what to take from each](#6-other-integrations-what-to-take-from-each)
7. [Feature inventory of the fork: keep, later, drop](#7-feature-inventory-of-the-fork-keep-later-drop)
8. [The first target TV](#8-the-first-target-tv)
9. [Protocol facts the implementation is written from](#9-protocol-facts-the-implementation-is-written-from)
10. [Architecture](#10-architecture)
11. [Config flow, options, reconfigure, reauthentication, discovery](#11-config-flow-options-reconfigure-reauthentication-discovery)
12. [Entities and naming](#12-entities-and-naming)
13. [Actions (services)](#13-actions-services)
14. [Diagnostics and repairs](#14-diagnostics-and-repairs)
15. [Testing strategy](#15-testing-strategy)
16. [Repository layout, tooling, CI and releases](#16-repository-layout-tooling-ci-and-releases)
17. [Quality scale target per milestone](#17-quality-scale-target-per-milestone)
18. [Milestones and pull requests](#18-milestones-and-pull-requests)
19. [Risks](#19-risks)
20. [Open questions for Rodrigo](#20-open-questions-for-rodrigo)
21. [References](#21-references)

## 1. Summary

We write a small, local-only Home Assistant integration for Samsung Tizen TVs,
from an empty repository, without copying anything from the integration in use
today. The integration in use is a fast-moving fork (475 releases in about nine
months, roughly 38,500 lines of Python) whose value for Rodrigo's TV comes down
to one thing Home Assistant's own `samsungtv` integration cannot do: **turn the
TV on**, through Samsung's _IP Control_ JSON-RPC service on port 1516. Core has
no native power-on (it relies on Wake-on-LAN or a user automation, see
[the integration's documentation](https://www.home-assistant.io/integrations/samsungtv/)
and [core issue 166226](https://github.com/home-assistant/core/issues/166226)),
and Wake-on-LAN does not wake this TV.

The plan in one paragraph: one config entry per TV; our own asyncio protocol
clients (REST on 8001, IP Control on 1516, later the remote WebSocket on 8002
and the "quick settings" WebSocket channel) with **no third-party
requirements**; one `DataUpdateCoordinator` that owns the TV's state; thin
entities; pairing tokens in the config entry; learned capabilities in a `Store`;
English and Brazilian Portuguese translations; tests that run against a scripted
fake TV built from our own captures; the Kanso Labs tooling and release flow
already used in
[kanso-labs/home-assistant-robot-vacuum-map](https://github.com/kanso-labs/home-assistant-robot-vacuum-map).

Six milestones, each a set of small pull requests:

| Milestone | Release | What Rodrigo gets                                                                         |
| --------- | ------- | ----------------------------------------------------------------------------------------- |
| M0        | none    | Repository tooling, CI, and a capture script run against the real TV                      |
| M1        | v0.1.0  | Power on and off, power state, volume, mute, HDMI inputs, basic remote keys, diagnostics  |
| M2        | 0.x     | Full remote (all keys, hold, text), app list, app launch, running app                     |
| M3        | 0.x     | Picture mode, backlight and other picture controls, sound output, restart button          |
| M4        | 0.x     | Quick settings channel: the TV's own input names, app icons, sound mode, game mode        |
| M5        | v1.0.0  | Discovery, repairs, complete documentation, quality-scale Gold and Platinum self-assessed |

Two version numbers are chosen, v0.1.0 and v1.0.0. Between them the
organization's release flow cuts a release on every day with a merged `feat` or
`fix`, so M2 to M4 arrive as a series of 0.x releases
([section 16.5](#165-releases-and-versions)).

**What the survey of other integrations added**
([section 6](#6-other-integrations-what-to-take-from-each)). IP Control is no
longer the fork's alone: during 2026 at least five other projects wrote a client
for it, and a pull request adds one to the library that core uses, with the
stated aim of bringing it into core's `samsungtv` ([risk R15](#19-risks)). Each
project gave something, listed in [section 7.9](#79-what-the-survey-adds), and
two findings changed the design:

- **Pairing is treated as exclusive.** Four projects report TVs that keep a
  single IP Control token, so that a new pairing signs the previous controller
  out. If the Q70C is one of them, pairing anything new would take the TV away
  from the fork, the only thing that turns it on today. Until that has been
  measured (item V17), nothing pairs: the capture script and our test entry
  start with the token the fork already holds, which makes the tests and the
  cut-over reversible ([Q17](#20-open-questions-for-rodrigo)).
- **The TV's certificate is pinned** when the entry is set up, and the token is
  sent to no other certificate ([section 10.3](#103-protocol-clients)).

The decisions that need Rodrigo are in
[section 20](#20-open-questions-for-rodrigo). Three block the first pull
request: the integration **domain and name** (recommended: `smart_tv` and "Smart
TV", after the repository name); the **onboarding of this repository in the
organization** (it arrived in `kanso-labs` on 2026-12-22 with GitHub's default
settings: no branch ruleset, no project, not in Renovate's list; the steps are
in [section 16.7](#167-organization-defaults-and-onboarding)); and **permission
for supervised tests on the real TV**, including one overnight standby test that
decides whether power-on is reliable at all (see [risk R1](#19-risks)). A fourth
blocks the first step that talks to the TV: **whether to reuse the fork's token
or to pair anew** ([Q17](#20-open-questions-for-rodrigo); recommended: reuse
it). The **licence** is the organization's MIT text, to confirm.

## 2. What was read, and how sources are cited

### 2.1 The integration in use (fork, tag 9.19.0, commit `3f5c388`, 2026-12-20)

Cloned with `gh repo clone` into a scratch folder outside this repository and
read from disk. Nothing from it was copied here.

- **Read completely:** every Python module of
  `custom_components/samsungtv_smart/` (28,396 lines) and `api/` (10,097 lines);
  `manifest.json`, `hacs.json`, `services.yaml`, `strings.json`,
  `translations/pt-BR.json` and a key-by-key comparison of all 36 translation
  files; `README.md`, `LICENSE`, `CLAUDE.md`, `info.md`, `SECURITY.md`, the
  requirements files, everything under `.github/`;
  [`IP_Control_Protocol_Reference.md`](https://github.com/TheFab21/ha-samsungtv-smart/blob/9.19.0/IP_Control_Protocol_Reference.md);
  all of `notes/` (live captures for five models);
  `Savant_MU6070_IP_Profile_Catalogue.md`; every in-repository release note and
  the GitHub release notes of all 84 releases in the 9.x line; `docs/`,
  `tools/`, `scripts/`; the lint and development configuration; `Frame_Art.md`;
  both test `conftest.py` files.
- **Tests:** the docstring and test names of all 184 test modules were extracted
  and read; the 77 modules that are not about Frame art or SmartThings were read
  with their full docstrings, because those docstrings hold dated live
  observations per TV model. Test bodies were not read line by line.
- **Skimmed, not read line by line** (all of it maps to "drop" below):
  `Frame_Art_Automations.md`, `Frame_Art_Gallery.md`, `examples/frame_art/`, the
  two Lovelace cards under `www/`, `logo_paths.json`, the JavaScript tests, the
  bodies of the Frame art and SmartThings tests, and the brand SVGs.

### 2.2 Upstreams, skimmed

- [ollo69/ha-samsungtv-smart](https://github.com/ollo69/ha-samsungtv-smart) (the
  fork's origin; head of 2026-05-26, version 0.14.5).
- Home Assistant core's
  [`samsungtv` integration](https://github.com/home-assistant/core/tree/2026.12.3/homeassistant/components/samsungtv)
  at 2026.12.3 and on `dev`.
- [xchwarze/samsung-tv-ws-api](https://github.com/xchwarze/samsung-tv-ws-api)
  (PyPI `samsungtvws` 3.0.7) and its open
  [pull request 236](https://github.com/xchwarze/samsung-tv-ws-api/pull/236),
  which adds an asynchronous IP Control client.

### 2.3 Other integrations and libraries, surveyed

Added on 2026-12-22 at the owner's request. Fourteen more projects were cloned
into the scratch folder and read through their READMEs, documentation,
manifests, tooling and the heads of their main modules; about a dozen others
were looked at through their repository data and READMEs only. They were found
with fourteen GitHub searches, the Marketplace catalog and web and forum
searches. The list, what each one does and what we take from it are in
[section 6](#6-other-integrations-what-to-take-from-each). Nothing from them was
copied here either.

### 2.4 Home Assistant documentation

Home Assistant's developer documentation moved in 2026: the repository behind
`developers.home-assistant.io` was archived on 2026-10-16 and the documentation
now lives at <https://contributors.home-assistant.io>. Every Home Assistant
developer citation below points there. Where a fact matters and the
documentation is recent, it was also checked against the core source at tag
2026.12.3 (the current stable release, 2026-12-19).

### 2.5 The TV

One unauthenticated `GET http://<tv>:8001/api/v2/` on 2026-12-22 with the TV on.
No command was sent and nothing was paired. The identifiers in the answer
(device UUID, MAC address) are deliberately left out of this file.

### 2.6 The Kanso Labs organization

Read on 2026-12-22, after the repository was transferred into the organization:

- [`kanso-labs/.github`](https://github.com/kanso-labs/.github#readme): its
  README, `CONVENTIONS.md`, `PROJECTS.md`, `labels.yaml`, the shared Renovate
  preset, the community health files, and the issue and pull request templates.
- [`kanso-labs/actions`](https://github.com/kanso-labs/actions#readme) at
  v4.9.1: the README sections of every reusable workflow this repository will
  call.
- `config.js` of `kanso-labs/renovate`, and the engineering pages on
  [docs.kansolabs.org](https://docs.kansolabs.org/engineering/commits-and-releases).
- [`kanso-labs/home-assistant-robot-vacuum-map`](https://github.com/kanso-labs/home-assistant-robot-vacuum-map)
  at v0.14.1: every workflow and configuration file, and its `AGENTS.md`.
- Through the GitHub API, read-only: the settings, rulesets, labels and the
  names of the visible secrets of this repository and of that one, and the
  organization's projects and issue types.

Nothing was changed in the organization.

### 2.7 Citation conventions

- A link is given where a claim first appears.
- A project named in [section 6](#6-other-integrations-what-to-take-from-each)
  is cited there with a link; later sections name the project only.
- "Fork" always means TheFab21/ha-samsungtv-smart at tag 9.19.0. Facts taken
  from it are protocol facts and observed TV behaviour, with the TV model named
  where the fork names it.
- **"To verify (Vn)"** marks something not yet observed on the Q70C. The list is
  in [section 15.5](#155-live-verification-list-for-the-q70c).

## 3. Goals and non-goals

### 3.1 Goals

1. **Local control only.** No cloud account, no SmartThings, no external web
   service at run time.
2. **Power that works on the Q70C:** on, off and a truthful power state, with no
   Wake-on-LAN.
3. **Small and tested.** Every behaviour is covered by a test that runs against
   a fake TV; the real TV is needed only for the manual checklist.
4. **Home Assistant's current conventions, not last year's:** config flow,
   `entry.runtime_data`, `DataUpdateCoordinator`, `has_entity_name` with
   translation keys, reauthentication, reconfigure, diagnostics, repairs,
   translated exceptions, strict typing, the
   [Integration Quality Scale](https://contributors.home-assistant.io/core/quality-scale/)
   rules as the checklist.
5. **Rodrigo's naming convention:** entity names relative to the device; the two
   main entities stay `media_player.tv` and `remote.tv`, so the "Luzes da TV"
   automations keep working.
6. **English and Brazilian Portuguese**, both complete, in every release.
7. **Installable from the Home Assistant Marketplace** as a custom repository.
8. **The Kanso Labs house rules:** conventional commits, squash merges,
   release-please, exact version pins, alphabetical keys, Prettier, ruff.
9. **Zero requirements.** The integration uses only what Home Assistant already
   ships (`aiohttp`); see [section 10.3](#103-protocol-clients).

### 3.2 Non-goals

- A fork or a port. No code, translation, capture file, logo or test is taken
  from the fork or from its upstreams.
- SmartThings in any form. Its API needs a paid plan (plans from 2026-11-04,
  keys without one deactivated on 2026-12-15, according to the fork's release
  notes and a
  [community thread](https://community.home-assistant.io/t/smartthings-charging-for-api-access-as-of-december-15th-2026/1032782)),
  and Rodrigo does not have one.
- The Frame's Art Mode: artwork upload, mattes, slideshows, galleries,
  thumbnails, artwork identification with language models, Lovelace cards.
- Channel and app logos from the internet, bundled third-party logos.
- TVs older than 2016 (Tizen with the WebSocket API) and the 2014/2015 H and J
  series with the encrypted PIN protocol; core's `samsungtv` covers those.
- Feature parity with the fork. Parity with what Rodrigo uses is the bar.
- An agent or app installed on the TV, Developer Mode, or a Samsung account.
  Several other integrations go that way
  ([section 6.5](#65-what-we-deliberately-leave-out)).
- Inclusion in Home Assistant core. Core has accepted no new integrations since
  2026-12-01
  ([blog post](https://contributors.home-assistant.io/blog/2026/12/01/new-integrations-go-to-the-marketplace/)).

## 4. Licensing and clean-room rules

### 4.1 What the licences are

| Project                       | Stated licence                                                                                                                                                     | Notes                                                                                                                                                                                                                                                                                                   |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| TheFab21/ha-samsungtv-smart   | `LICENSE` is Apache-2.0 (the template, with no copyright holder filled in); the README badge and footer say "LGPL v2.1"                                            | `api/samsungws.py` and `api/shortcuts.py` carry LGPL headers (Xchwarze 2019, Ollo69 2020); `api/art.py` carries `SPDX-License-Identifier: LGPL-3.0`. The repository is therefore a mix of Apache-2.0 and LGPL files, with contradictory statements about which applies. It is not a GitHub fork object. |
| ollo69/ha-samsungtv-smart     | Apache-2.0                                                                                                                                                         | Same LGPL-headed WebSocket module.                                                                                                                                                                                                                                                                      |
| xchwarze/samsung-tv-ws-api    | LGPL-3.0                                                                                                                                                           | The library core's integration depends on.                                                                                                                                                                                                                                                              |
| home-assistant/core           | Apache-2.0                                                                                                                                                         |                                                                                                                                                                                                                                                                                                         |
| The fork's protocol knowledge | Partly from live captures; partly, by its own account, from decompiled Samsung firmware and a decompiled SmartThings app; translations generated from Samsung DLLs | The facts are usable. The derived artefacts (translation files, decompilation excerpts) are not ours to copy.                                                                                                                                                                                           |

### 4.2 What "from scratch" means here

Copyright protects expression (source code, prose, translation files, images),
not facts or ideas. How a TV answers on a port, which JSON-RPC method names it
accepts, which error code means what, how long it takes to reach standby: these
are facts about a device, and we may learn them from anyone's documentation and
captures. We may not copy code, and with a repository whose licence statements
contradict each other, "small quotes are fine" is not a position we want to
defend. So:

1. **No code is copied or translated line by line** from the fork, from ollo69's
   repository, from `samsungtvws`, or from Home Assistant core. This includes
   tests, test fixtures, `services.yaml`, `strings.json` and every translation
   file.
2. **This plan and a protocol document are the only bridge.** The planning pass
   read the fork and wrote down behaviour and protocol facts in its own words.
   Implementation is written from
   [section 9](#9-protocol-facts-the-implementation-is-written-from), from
   `docs/protocol.md` (to be written in M0 from our own captures), and from the
   official Home Assistant documentation. Whoever implements, a person or an
   agent, does **not** open the fork's source while writing our code. The
   repository's `AGENTS.md` states this rule.
3. **Every fact that matters is verified again on our TV.** The fork's
   observations come from other models, mostly Frames. Our fixtures are our own
   captures from the Q70C, sanitized.
4. **For models we do not own,** a fixture is a small hand-written file that
   encodes a documented fact (a field name, a value, an error code), with the
   source and date in a comment beside the test. It is never a copy of a capture
   file.
5. **Translations are written fresh.** The Portuguese terms are taken from the
   TV's own menus as Rodrigo sees them, not from the fork's `pt-BR.json`.
6. **No Samsung or Home Assistant trademarks as our brand image.** The
   Marketplace forbids Home Assistant branded images
   ([Marketplace integration guide](https://contributors.home-assistant.io/marketplace/guides/integrations/));
   we draw a neutral TV icon.
7. **Our licence:** MIT, in `LICENSE.md`. Every `kanso-labs` repository carries
   the same MIT text, "Copyright (c) 2026 Kanso Labs", byte for byte
   ([organization README](https://github.com/kanso-labs/.github#what-this-is)).
   The precedent adds its upstream authors' copyright lines above that one; a
   from-scratch work has none to add, which is one more reason the clean-room
   rules above matter (to confirm; see
   [question Q3](#20-open-questions-for-rodrigo)).

### 4.3 Depending on `samsungtvws` would be legal, and we still do not

Using an LGPL library as an installed dependency does not affect our licence;
core does exactly that. The reason to write our own clients is technical, and it
is given in [section 10.3](#103-protocol-clients).

## 5. What is upstream and what is the fork's own work

| Area                                                    | ollo69 (upstream of the fork)                              | TheFab21 fork 9.19.0                                                                                           | Home Assistant core `samsungtv` 2026.12                                                                                  |
| ------------------------------------------------------- | ---------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| Size                                                    | about 6,300 lines; platforms `media_player`, `remote`      | about 38,500 lines; eight platforms; 475 releases since 2026-03-30                                             | about 2,800 lines; `media_player`, `remote`; quality scale platinum                                                      |
| Remote WebSocket (keys, apps)                           | yes, threads with `websocket-client` (LGPL-derived module) | same module, extended                                                                                          | yes, through `samsungtvws[async,encrypted]==3.0.7`                                                                       |
| REST device info and app status                         | yes                                                        | yes                                                                                                            | yes; power state from REST `PowerState` when the TV reports it                                                           |
| Power on                                                | Wake-on-LAN, SmartThings                                   | adds IP Control `powerOn`                                                                                      | no native power-on; `samsungtv.turn_on` trigger for a user automation, implicit Wake-on-LAN deprecated                   |
| Power off                                               | `KEY_POWER`                                                | IP Control `powerOff` with confirmation, then fallbacks                                                        | `KEY_POWER`                                                                                                              |
| **IP Control (JSON-RPC, 1516/1515)**                    | no                                                         | **fork's own:** client, pairing, power, state polling, picture and sound settings, queue and circuit breaker   | no; none proposed to core yet, but one is being prepared ([section 6.2](#62-the-ideas-and-where-they-land-in-this-plan)) |
| **Quick settings channel (`com.samsung.tv.mobilebff`)** | no                                                         | **fork's own:** inputs with the TV's names, home-screen apps and icons, sound mode, ten quick settings, pushes | no                                                                                                                       |
| Volume                                                  | UPnP                                                       | IP Control first, UPnP fallback                                                                                | UPnP through `async-upnp-client`                                                                                         |
| SmartThings                                             | personal access token                                      | OAuth2, link to core's `smartthings` entry                                                                     | separate core integration                                                                                                |
| Frame Art Mode                                          | no                                                         | **fork's own**, very large (art API, camera, 27 services, upload, cards)                                       | no                                                                                                                       |
| Discovery                                               | no                                                         | no                                                                                                             | SSDP, DHCP, zeroconf                                                                                                     |
| Reauthentication                                        | no                                                         | SmartThings only                                                                                               | yes                                                                                                                      |
| Diagnostics                                             | basic                                                      | extended                                                                                                       | yes                                                                                                                      |
| Tests                                                   | few                                                        | about 750, most of them inspect source text instead of running the integration                                 | full, with Home Assistant fixtures                                                                                       |
| Translations                                            | several                                                    | 36 files, 5 complete; `pt-BR` has 324 of 504 keys and 60 of those are still English                            | all, through Lokalise                                                                                                    |

IP Control is not the fork's alone. A small library spoke it in 2025
(`pysamsungtv`), during 2026 at least five other projects wrote a client for it,
and a pull request that adds one to the library core depends on has been open
since 2026-11-19. They are compared in
[section 6](#6-other-integrations-what-to-take-from-each), which is also where
the facts they report independently of the fork are collected.

**Consequence for us.** What Rodrigo needs and core lacks is IP Control, and
later the quick settings channel. Both are small protocols, and both are now
described by several independent sources. Everything large in the fork
(SmartThings, Frame art, logos, cards) is outside our scope.

## 6. Other integrations: what to take from each

Added on 2026-12-22 at the owner's request: besides the integration in use, look
at every other Samsung TV integration and library we can find, and take the best
idea from each.

**How they were found.** Fourteen GitHub repository searches (146 distinct
repositories), the Marketplace catalog (6,688 integration repositories on
2026-12-22, ten of them for Samsung TVs), and web and community forum searches
for local control without SmartThings, IP Control on port 1516, the WebSocket
and REST interfaces on 8001 and 8002, DIAL, UPnP and Art Mode.

**How they were read.** The projects in the table were cloned into a scratch
folder outside this repository. For each one: the README, the documentation
folder, the manifest and the tooling files, the size of the code and of the
tests, and the docstrings and comments at the head of the main modules. They
were not read line by line. Stars, dates and licences come from the GitHub API
on 2026-12-22.

**The clean-room rule of [section 4](#4-licensing-and-clean-room-rules) applies
unchanged.** We take ideas, and facts about how TVs behave. No code, test,
fixture, translation or documentation text is copied from any of these projects,
whatever its licence. Three of them have no licence file at all, which means all
rights are reserved.

### 6.1 Comparison

| Project                                                                                                                     | What it does                                                                                                                              | Protocols                                                                                                                                                                                                              | State on 2026-12-22                                                                                                                                                                                                                                                                                                                           | Licence                                          | Code quality                                                                                                                                                                                                                            | Take                                                                                                                                                                                                                       | Avoid                                                                                                                                                                    |
| --------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| [Home Assistant core `samsungtv`](https://github.com/home-assistant/core/tree/2026.12.3/homeassistant/components/samsungtv) | The built-in integration: media player and remote for Tizen TVs, with discovery, reauthentication and diagnostics                         | REST 8001; remote WebSocket 8001 and 8002, and the encrypted protocol of 2014 and 2015 sets, through `samsungtvws`; UPnP for volume                                                                                    | Maintained in core; about 2,800 lines; quality scale platinum                                                                                                                                                                                                                                                                                 | Apache-2.0                                       | The reference for Home Assistant conventions; complete tests on Home Assistant's fixtures                                                                                                                                               | Discovery matchers; power state from REST without opening a WebSocket to a sleeping TV; entities stay available while a turn-on path exists; `quality_scale.yaml`                                                          | No power-on of its own, power off by a toggle key, no IP Control yet                                                                                                     |
| [xchwarze/samsung-tv-ws-api](https://github.com/xchwarze/samsung-tv-ws-api) (`samsungtvws` 3.0.7)                           | The Python library behind core's integration: keys, apps, REST, Frame art, encrypted pairing                                              | The same as core; IP Control only in the open [pull request 236](https://github.com/xchwarze/samsung-tv-ws-api/pull/236)                                                                                               | 470 stars; last push 2026-12-01; the pull request has been open since 2026-11-19                                                                                                                                                                                                                                                              | LGPL-3.0                                         | Mature; synchronous and asynchronous clients side by side; brings `websocket-client` and `requests`                                                                                                                                     | The observations in the pull request's discussion (see 6.3)                                                                                                                                                                | The dependency ([section 10.3](#103-protocol-clients))                                                                                                                   |
| [ollo69/ha-samsungtv-smart](https://github.com/ollo69/ha-samsungtv-smart)                                                   | The origin of the integration in use: media player and remote with apps as sources, key chains, logos, optional SmartThings               | Remote WebSocket in threads, REST, UPnP, Wake-on-LAN, SmartThings cloud                                                                                                                                                | 691 stars; last push 2026-05-26 (0.14.5); in the catalog                                                                                                                                                                                                                                                                                      | Apache-2.0, with an LGPL-headed WebSocket module | About 6,300 lines, threads, almost no tests, options typed as dictionaries                                                                                                                                                              | What users expect from the product: apps in the source list, `play_media` for apps, key sending                                                                                                                            | Threads, free-form options, SmartThings, logos from the internet                                                                                                         |
| [TheFab21/ha-samsungtv-smart](https://github.com/TheFab21/ha-samsungtv-smart) (in use)                                      | See [section 5](#5-what-is-upstream-and-what-is-the-forks-own-work) and [section 7](#7-feature-inventory-of-the-fork-keep-later-drop)     | Adds IP Control and the quick settings channel                                                                                                                                                                         | 182 stars; 475 releases in nine months; not in the catalog                                                                                                                                                                                                                                                                                    | Apache-2.0 and LGPL, contradictory               | About 38,500 lines; tests mostly over source text                                                                                                                                                                                       | Its protocol reference and per-model notes, as facts; request priority; the circuit breaker; the three-way power-off                                                                                                       | Size, one client per entity, SmartThings, Frame art                                                                                                                      |
| [mbillow/localthings](https://github.com/mbillow/localthings)                                                               | Local control of about twenty kinds of Samsung appliance, TVs among them, over the protocol SmartThings uses on the LAN                   | OCF (CoAP over DTLS) with a credential from an existing SmartThings pairing; SSDP; Wake-on-LAN                                                                                                                         | 1,992 stars; created 2026-06-30; 0.42.0 on 2026-12-17; pushed daily; in the catalog                                                                                                                                                                                                                                                           | MIT                                              | The largest and best tested: 46,000 lines, 81,000 lines of tests, 345 fixtures from real devices, `pytest-homeassistant`; but a 5,500-line coordinator                                                                                  | SSDP "alive" as the event "the TV came on"; a fast retry window after a wake; read power first; hold background reads back while keys are being sent; what counts as a refusal                                             | OCF for TVs: its own documentation says "Most owners cannot acquire" the credential yet ([TV page](https://github.com/mbillow/localthings/blob/main/docs/samsung-tv.md)) |
| [Mrslimon/samstream](https://github.com/Mrslimon/samstream)                                                                 | Puts cameras, messages and notifications on the screen through its own Tizen app, installed from Home Assistant; ordinary control besides | REST 8001, remote WebSocket 8002, the quick settings channel (read only), IP Control 1516 and 1515 (optional), UPnP 9197, Wake-on-LAN, `sdb`; optionally Home Assistant takes the SmartThings cloud's place for the TV | 69 stars; created 2026-11-04; 0.5.1b16, a pre-release, on 2026-12-21; in the catalog; announced on the [community forum](https://community.home-assistant.io/t/i-made-a-samsung-tv-integration-that-knock-off-smartthing-and-control-it-fully-local-puts-your-cameras-and-alerts-on-the-screen-with-reverse-engineered-local-control/1036593) | Apache-2.0                                       | Good structure: its own asynchronous library in a uv workspace, every ruff rule, mypy, 12,000 lines of tests; a long beta series                                                                                                        | Detecting other config entries for the same TV; a guided, read-only power capture for bug reports; how it parses quick settings; its documentation layout                                                                  | Developer Mode, an app on the TV, a Samsung account; taking the TV away from the SmartThings app                                                                         |
| [anjulahettige/home-assistant-samsung-tv-ip-control](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control) | IP Control only: media player and remote; also a card, text input and a Harmony bridge                                                    | IP Control 1516; REST 8001 for app status; remote WebSocket 8002 for text; Wake-on-LAN as a fallback                                                                                                                   | 7 stars; created 2026-08-16; 1.3.1 on 2026-12-13; not in the catalog; tested on one 2025 TV and one reported 2024 TV                                                                                                                                                                                                                          | MIT                                              | The most careful small code base found: no requirements, 3,300 lines of tests for 2,900 of code, CodeQL, documents that separate "the API accepted it" from "seen on the TV"; but a synchronous client in an executor, and English only | **Pinning the TV's certificate**; publishing a command's result without restarting the poll timer; what `powerOn` really does; the running app without a second pairing; a test that scans the repository for private data | The synchronous client, a fixed app list, the card, the bridge, an HTTP endpoint                                                                                         |
| [molhamalnasr/samsung-tizen-local](https://github.com/molhamalnasr/samsung-tizen-local)                                     | IP Control, remote, quick settings, art, casting, an agent installed on the TV, soundbar control, a card                                  | IP Control 1515 and 1516, remote WebSocket 8002, quick settings, UPnP 9197, Wake-on-LAN, its own agent on the TV                                                                                                       | 6 stars; created 2026-12-07; 0.6.1; in the catalog; tested on 2019, 2022 and 2026 sets                                                                                                                                                                                                                                                        | MIT                                              | One adapter per protocol and good protocol and limitation documents; a 2,600-line coordinator; two weeks old                                                                                                                            | A [limitations document](https://github.com/molhamalnasr/samsung-tizen-local/blob/main/docs/LIMITATIONS.md) of measured firmware limits; probe a channel once and create no entities when it is absent                     | The agent on the TV and Developer Mode, the soundbar scope, the card                                                                                                     |
| [ZainAjam/SamsungSmartTVLocal](https://github.com/ZainAjam/SamsungSmartTVLocal)                                             | A small integration that chooses IP Remote or WebSocket with UPnP at setup                                                                | IP Control 1516 and 1515; remote WebSocket 8002; UPnP 9197                                                                                                                                                             | No stars; created 2026-12-16; tested on a 2024 QN90D and a 2018 NU7100                                                                                                                                                                                                                                                                        | None                                             | Small; its README says exactly which controls were checked on the screen                                                                                                                                                                | In standby only the power state is read; entities appear once the TV has reported the value                                                                                                                                | An `event` entity that repeats state changes; a fixed app list                                                                                                           |
| [iloveicedgreentea/py-samsungtv](https://github.com/iloveicedgreentea/py-samsungtv) (`pysamsungtv`)                         | An asynchronous IP Control library                                                                                                        | IP Control 1516 and 1515                                                                                                                                                                                               | 2 stars; last push 2025-11-21                                                                                                                                                                                                                                                                                                                 | None                                             | Typed, small                                                                                                                                                                                                                            | Live tests switched on by environment variables, with a token kept outside the repository                                                                                                                                  | Its claim that 2024 and later models closed ports 8001 and 8002: other projects use both on 2024 and 2025 sets, so it depends on the model                               |
| [NickWaterton/samsung-tv-ws-api](https://github.com/NickWaterton/samsung-tv-ws-api) (`samsungframetv`)                      | A fork of `samsungtvws` for Frame art, with an IP Control client and a power-state derivation of its own                                  | The same as `samsungtvws`, plus IP Control                                                                                                                                                                             | 206 stars; last push 2026-12-10                                                                                                                                                                                                                                                                                                               | LGPL-3.0                                         | Thorough documents: a support matrix, a [power state page](https://github.com/NickWaterton/samsung-tv-ws-api/blob/master/docs/power-state.md), the art error codes                                                                      | Combine the power signals and say which answer is only a guess; confirm an unprompted change with a second read; a slow answer is no information, not "off"                                                                | Art; the dependency                                                                                                                                                      |
| [andrewgbooth/ha-samsung-frame](https://github.com/andrewgbooth/ha-samsung-frame)                                           | One media player for The Frame, with IP Control as its first path                                                                         | IP Control, remote WebSocket, Wake-on-LAN                                                                                                                                                                              | 2 stars; 0.4.1; last push 2026-12-20                                                                                                                                                                                                                                                                                                          | MIT                                              | About 2,100 lines; the controller is a plain state machine tested against a fake TV                                                                                                                                                     | A choice shown at once, marked unconfirmed, then confirmed or corrected; a new command cancels an unfinished one; `unknown` after a restart until the TV has been read                                                     | Frame scope; the `samsungtvws` dependency                                                                                                                                |
| [bonzanni/ha-samsung-tv-frame](https://github.com/bonzanni/ha-samsung-tv-frame)                                             | The Frame's three states: off, watching, Art Mode                                                                                         | REST, remote and art WebSockets, UPnP, Wake-on-LAN                                                                                                                                                                     | 4 stars; 0.11.1; last push 2026-11-05                                                                                                                                                                                                                                                                                                         | MIT                                              | 5,600 lines with 15,000 lines of tests; declares `quality_scale: silver`                                                                                                                                                                | Its [contributor rules](https://github.com/bonzanni/ha-samsung-tv-frame/blob/main/AGENTS.md): measure on a live TV before fixing a contract, and how to probe a setting safely                                             | Frame scope; the dependency                                                                                                                                              |
| [danalec/ha-samsungtv](https://github.com/danalec/ha-samsungtv)                                                             | A copy of core's integration with key chains, direct inputs and Wake-on-LAN added                                                         | The same as core                                                                                                                                                                                                       | 3 stars; last push 2026-12-03                                                                                                                                                                                                                                                                                                                 | Apache-2.0                                       | Core's code plus additions, kept in step with a script                                                                                                                                                                                  | Two lessons for the remote channel in M2 (see 6.2)                                                                                                                                                                         | Copying core                                                                                                                                                             |

Smaller, dormant or out of scope:

- [jaruba/ha-samsungtv-tizen](https://github.com/jaruba/ha-samsungtv-tizen) (326
  stars, last push 2022, still in the catalog) and
  `roberodin/ha-samsungtv-custom` are the ancestors of ollo69's integration.
  [sermayoral/ha-samsungtv-encrypted](https://github.com/sermayoral/ha-samsungtv-encrypted)
  covers the 2014 and 2015 sets. `Ape/samsungctl` (archived) spoke the pre-2016
  protocol. Nothing to take: superseded, or older than our scope.
- [kjanko/samsung-homeassistant-soundbar](https://github.com/kjanko/samsung-homeassistant-soundbar)
  (MIT): Samsung soundbars answer the same JSON-RPC on port 1516. One idea: a
  sound mode the device refuses is removed from the list.
- [magnetgrouplabs/QuietThings](https://github.com/magnetgrouplabs/QuietThings)
  (MIT, in the catalog) is for TVs running a replacement launcher, and
  `LarsNorgaard/samsung-tv-notify` (no licence) needs its own app on the TV.
  Both are outside our scope.
- [JackJPowell/uc-intg-samsungtv](https://github.com/JackJPowell/uc-intg-samsungtv)
  (MPL-2.0) is a driver for the Unfolded Circle remote on top of `samsungtvws`.
  Its README confirms that SmartThings now needs a paid plan.
- **UPnP/DMR and DIAL on their own.** The searches found no Samsung project
  built on these alone. Home Assistant core's generic
  [`dlna_dmr`](https://www.home-assistant.io/integrations/dlna_dmr/) integration
  sets up any DLNA renderer as a media player, with state pushed by UPnP events;
  its page warns that "some devices, such as Samsung TVs, are rather picky about
  the source used to play from". Core's `samsungtv` uses the same renderer
  service for volume. Neither can turn a TV on, and the fork's notes for one
  model have port 9197 closed in standby. DIAL launches only the apps that
  register with it; the fork uses it for YouTube casting. Both stay where the
  inventory puts them (rows C18 and C19).
- Other ecosystems speak the same 8001 and 8002 protocols and add nothing new:
  the [openHAB binding](https://www.openhab.org/addons/bindings/samsungtv), a
  Hubitat driver, `mmende/homebridge-samsungtv-control2`.
- Home Assistant core has two more Samsung integrations that use hardware
  instead of the network:
  [`samsung_exlink`](https://www.home-assistant.io/integrations/samsung_exlink/)
  (the RS-232 "ExLink" port; its page says a 3.5 mm ExLink jack is "found on
  higher-end sets (Q70 and above)", and that a TV in standby "only accepts the
  power-on command") and
  [`samsung_infrared`](https://www.home-assistant.io/integrations/samsung_infrared/).
  They are the fallback if the network can never wake a TV
  ([risk R1](#19-risks)).

### 6.2 The ideas, and where they land in this plan

**LocalThings**
([TV page](https://github.com/mbillow/localthings/blob/main/docs/samsung-tv.md)).
Its transport is not usable for Rodrigo's TV, but its TV page is the best
description found of how a Samsung TV behaves around standby.

- The TV's own SSDP "alive" announcement is used as the event "it came on": it
  triggers an immediate read instead of waiting for the next poll. We adopt it
  with discovery in M5 ([section 11.5](#115-discovery-m5)).
- After a wake it retries with a short timeout every 2 seconds for 30 seconds,
  instead of one long timeout. Our power-on sequence polls every second for the
  same reason ([section 10.6](#106-power-on-and-power-off)).
- A poll that finds the TV back reads the power state first and shows "on" at
  once; the full read follows. Ours does the same.
- For 6 seconds after a key press its background reads hold off, so a burst of
  keys does not wait behind reads. We adopt a hold-off, bounded so that the poll
  can never be postponed for ever
  ([section 10.4](#104-runtime-data-and-coordinators)).
- A success answer that carries `result: false` is a refusal. A refusal is
  accepted as "nothing to do" only after a fresh read shows the value is already
  set.
- The sound output is a read-only sensor where the TV acknowledges a write and
  does not switch. Labels and identifiers come from the TV, not from a model
  list. A value the TV reports and never advertises is remembered and offered.
- When it finds a capability it cannot map, it raises a repair issue that asks
  for a diagnostics download. We adopt that in M5
  ([section 14.2](#142-repairs-m5)).

**SamStream**
([setup](https://github.com/Mrslimon/samstream/blob/main/docs/setup.md),
[reference](https://github.com/Mrslimon/samstream/blob/main/docs/reference.md),
[troubleshooting](https://github.com/Mrslimon/samstream/blob/main/docs/troubleshooting.md)).

- It looks for other config entries that point at the same TV (by address, MAC
  or device identifier, in the domains of the integrations it knows), lists them
  in its diagnostics, and raises a repair only where they really fight. Its
  README calls the built-in integration "the usual cause of repeated 'Allow?'
  popups". We adopt the list in diagnostics from M1 and the repair in M5.
- A guided capture for power bug reports: the user switches the TV off and on
  when asked, and the tool records, once a second and read-only, the REST page,
  which ports answer and the ARP table. Our capture script gets the same mode in
  M0; it is how item V1 is run.
- From the quick settings channel it takes values from the untranslated parts of
  an item (the identifier, the icon name) and never from the label; tiles with
  private content (the Wi-Fi name, paired Bluetooth devices) are never passed
  on. It is the second independent description of that channel, and it reads it
  only on demand, never by polling.
- `createAccessToken` shows a prompt on every call, so it is called only when
  the user asked to pair.
- The volume slider is hidden while sound goes out over optical or ARC, because
  the TV then reports volume 0.
- Each integration shows its own name in the TV's prompt. Our README says which
  name ours shows, so that a prompt with another name can be traced to another
  integration.

**Samsung TV IP Control, by anjulahettige**
([architecture](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control/blob/main/docs/ARCHITECTURE.md),
[troubleshooting](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control/blob/main/docs/TROUBLESHOOTING.md),
[compatibility](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control/blob/main/docs/COMPATIBILITY.md)).
The closest project to our M1, and the source of the two findings that change
this plan most.

- **Certificate pinning, trust on first use.** It connects without a token,
  records the SHA-256 of the TV's certificate, and only then pairs. Every later
  request checks the certificate before the token is sent; a different
  certificate stops the request. We adopt it from M1
  ([section 10.3](#103-protocol-clients)).
- **Publishing a command's result.** The expected result of a command is shown
  at once, without an extra request. No refresh is forced after a command,
  because every request to the TV is serialized and the next key press would
  wait behind the poll. And the result is not published through
  `async_set_updated_data`, because that restarts the poll timer: with repeated
  presses the reconciling poll never ran. Our coordinator follows all three
  ([section 10.4](#104-runtime-data-and-coordinators)).
- **What `powerOn` really does.** A set in standby often answers `powerOn` with
  -32002, or drops the connection, and turns on anyway. After `powerOn` the TV
  can report standby for a few more seconds. On some sets `powerOn` opens
  Samsung Home while the power key resumes the last input or app.
  ([section 10.6](#106-power-on-and-power-off), items V18 and V19).
- **The running app without the second pairing.** REST on port 8001 answers the
  status of an application with a `visible` flag and needs no pairing. A TV that
  has the client set to "Deny", or sits on another VLAN, answers 401.
- **Response hardening.** The JSON-RPC `id` of the answer must match the request
  (its TV returns ids as strings); the body is limited to 64 KiB; text that came
  from the device is never copied into an exception.
- **A publication test.** One test scans the whole repository for private
  addresses, MAC addresses, e-mail addresses, home paths and secret patterns. We
  adopt it in M0 ([section 15.4](#154-what-is-tested)).
- **Kinds of evidence.** Its compatibility table separates "the API accepted the
  command" from "the state read back changed" and from "seen on the screen". Our
  protocol notes and manual checklist use the same three words.
- Reconfigure pairs again by itself when the token is rejected, because Home
  Assistant does not start a reauthentication while a reconfigure flow is open.

**samsung-tizen-local**
([limitations](https://github.com/molhamalnasr/samsung-tizen-local/blob/main/docs/LIMITATIONS.md),
[protocol](https://github.com/molhamalnasr/samsung-tizen-local/blob/main/docs/PROTOCOL.md)).

- A limitations document: one dated line per limit measured on a firmware. We
  keep the same record in `docs/limitations.md` from M1.
- Ports 1515 and 1516 want both `Accept: application/json` and
  `Content-Type: application/json`; without them the TV answers HTTP 400.
- `soundModeControl` "only adjusts internal TV speakers" and "is disabled on
  `AudioOut/Optical`" (2019 Q70R). With external audio the TV reports the output
  as "External", pins the volume at 0 and refuses absolute volume. This may be
  why sound mode is unavailable on the Q70C today (item V20).
- The quick settings channel is hosted by 2022 to 2026 firmware and not by 2019
  sets. It probes once and creates no entities where the channel is absent,
  which is our capability rule too ([section 10.8](#108-capabilities)).
- A TV setting to name in our README: the device connection manager's "Access
  Notification" set to "First Time Only".

**`samsungtvws` and its pull request 236.** The author says the core code owner
agreed to bring IP Control into core's `samsungtv`, and keeps a Home Assistant
branch for it; no pull request has reached core yet (checked on 2026-12-22). See
[risk R15](#19-risks). The discussion also holds the clearest statement of why
Wake-on-LAN fails on Rodrigo's TV: "When activating 'IP Remote on the TV', the
network adapter of the TV does not go to sleep anymore and port 1516 is always
reachable. It does mean that the Wake On LAN packets don't turn on the TV
anymore".

**NickWaterton's fork**
([power state page](https://github.com/NickWaterton/samsung-tv-ws-api/blob/master/docs/power-state.md)).
No single signal is right on every model, so it combines IP Control, REST and
the art channel, and returns with each answer whether it was measured or
guessed. It reports a new state only after two reads in a row agree, unless the
state matches an event that caused the check, and it skips a check that took
longer than 10 seconds instead of reading it as "off". We adopt the second read
for changes we did not cause ([section 10.5](#105-power-state)).

**The two Frame integrations.** From andrewgbooth's: after a restart the state
is `unknown` until the TV has been read, never a guessed "off"; a new command
cancels the confirmation of an unfinished one. From bonzanni's
[contributor rules](https://github.com/bonzanni/ha-samsung-tv-frame/blob/main/AGENTS.md):
measure the exact behaviour on a live TV before fixing a contract in code; treat
documentation, other projects and other models as hypotheses; to probe a
setting, record the original value, make the smallest reversible change, read it
back, restore it and verify. Those rules go into our `AGENTS.md`
([section 16.1](#161-layout)). One of its dated experiment records also found
that WSL2's network does not pass limited broadcasts: a Wake-on-LAN test from a
WSL2 development machine proves nothing.

**danalec's copy of core.** Two lessons for M2. A TV that rejects the remote
token answers a command with an unauthorized message and keeps the socket open,
so the rejection has to be noticed during normal operation, not only at connect
time. And an exception inside the receive loop must not kill the connection
while the rest of the integration still believes it is alive.

### 6.3 Facts that more than one project reports

These are the observations that carry weight because independent projects, on
different TVs, report the same thing. "Brief" is what was measured on Rodrigo's
TV on 2026-12-22.

| Fact                                                                                              | Reported by                                                                                                                                                                                                                                                                                                                                             | Where it goes                                                                                                                          |
| ------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| **A new pairing invalidates the previous IP Control token**                                       | Pull request 236 (2023 S95C): "The TV keeps a single access token; pairing again invalidates the previous one"; anjulahettige (a reported 2024 QN85D); samsung-tizen-local (2019 Q70R); SamsungSmartTVLocal (2024 QN90D). Against it: the fork's notes list an error -32011, "All AccessToken occupied", which suggests several places on some firmware | Item V17; [section 10.7](#107-pairing-and-tokens); [section 18.7](#187-migration-from-the-fork); [Q17](#20-open-questions-for-rodrigo) |
| Port 1516 stays open in standby and `powerOn` wakes the TV                                        | Brief (2023 Q70C); pull request 236 (2023 S95C); anjulahettige (a 2025 set, in about half a second); the fork's notes (2026 Frame: 1516, 8001 and 8002 open in every state); NickWaterton (2022 Frame)                                                                                                                                                  | The basis of M1                                                                                                                        |
| But not on every model                                                                            | NickWaterton (the 2021 Frame refuses IP Control in standby, and for up to a minute after waking); Samsung's worksheet ("After approximately 1 minute the TV will go offline")                                                                                                                                                                           | [Risk R1](#19-risks), item V1                                                                                                          |
| With IP Remote enabled, Wake-on-LAN no longer turns the TV on                                     | Pull request 236; anjulahettige (never saw it wake the tested set); brief                                                                                                                                                                                                                                                                               | Explains [section 8.1](#81-facts-from-the-brief-proven-on-2026-12-22); Wake-on-LAN stays "later"                                       |
| A stale token is answered with a bare -32700 "Parse error", outside the JSON-RPC envelope         | Pull request 236; the fork; samsung-tizen-local                                                                                                                                                                                                                                                                                                         | [Section 9.3](#93-ip-control-port-1516)                                                                                                |
| 2019 and older sets: port 1515, and TLS with a Diffie-Hellman key current OpenSSL refuses         | Samsung's worksheet (the port); the pull request's review; samsung-tizen-local                                                                                                                                                                                                                                                                          | Row A13, later                                                                                                                         |
| In standby only the power state can be trusted                                                    | The pull request's review (mute and speaker read differently in standby); SamsungSmartTVLocal; anjulahettige (a volume set in standby is answered "ok" and not applied)                                                                                                                                                                                 | [Section 10.4](#104-runtime-data-and-coordinators); [section 13.2](#132-errors)                                                        |
| `getTVStates` keeps reporting the HDMI input underneath while Samsung Home or an app is on screen | anjulahettige; SamStream sees the mirror image over REST ("Live TV and HDMI look like the last app")                                                                                                                                                                                                                                                    | [Section 12.4](#124-the-media-player)                                                                                                  |
| The quick settings channel exists and needs no pairing                                            | The fork (several models); SamStream (2023 QN800C); samsung-tizen-local (2022 to 2026 firmware only)                                                                                                                                                                                                                                                    | M4 now rests on three descriptions                                                                                                     |
| REST application status, UPnP and the remote channel refuse clients from another subnet           | Core's documentation; SamStream; anjulahettige; samsung-tizen-local                                                                                                                                                                                                                                                                                     | A README prerequisite                                                                                                                  |

### 6.4 What the survey changed in this plan

1. **Pairing is treated as exclusive until proven otherwise.** The plan no
   longer assumes that a second controller can pair beside the integration in
   use. The capture script and our integration can reuse an existing token,
   every new pairing is supervised, and the migration says what happens to the
   integration in use ([section 10.7](#107-pairing-and-tokens),
   [section 18.7](#187-migration-from-the-fork), item V17,
   [Q17](#20-open-questions-for-rodrigo)).
2. **The TV's certificate is pinned from M1** instead of being accepted unseen,
   with a flow for a certificate that changed
   ([section 10.3](#103-protocol-clients),
   [section 11.4](#114-reauthentication-m1), item V21).
3. **The coordinator publishes command results and pushes without restarting its
   poll timer,** forces no full refresh after a command, and holds background
   reads back during a burst of keys
   ([section 10.4](#104-runtime-data-and-coordinators)).
4. **Power:** a change we did not cause is confirmed by a second read; `powerOn`
   answered -32002 or cut off is not a failure; the confirmation of a power-on
   is the IP Control read, because REST can take more than 15 seconds to answer
   again after a wake; a source chosen during power-on is sent until the TV
   reports it ([section 10.5](#105-power-state),
   [section 10.6](#106-power-on-and-power-off)).
5. **In standby only power is read, and commands that need the TV on are refused
   with "the TV is off"** instead of being sent and reported as done
   ([section 13.2](#132-errors)).
6. **New rows in the inventory** for what other projects have and the fork does
   not ([section 7.9](#79-what-the-survey-adds)).
7. **Diagnostics list other integrations set up for the same TV,** and a repair
   issue explains a fight over the pairing
   ([section 14](#14-diagnostics-and-repairs)).
8. **Tests and process:** a publication test, three kinds of evidence, a rule to
   measure before fixing a contract, the safe way to probe a setting, and live
   tests that are off unless asked for ([section 15](#15-testing-strategy),
   [section 16.1](#161-layout)).
9. **Six new items for the Q70C** (V17 to V22) and three changed ones (V1, V3
   and V12) ([section 15.5](#155-live-verification-list-for-the-q70c)).
10. **Two new risks and two new questions:** core may gain IP Control (R15,
    Q18), and a false "on" during standby would fire automations (R16); reusing
    the existing token is Q17 ([section 19](#19-risks),
    [section 20](#20-open-questions-for-rodrigo)).

### 6.5 What we deliberately leave out

- **Anything installed on the TV, Developer Mode, a Samsung account.** Several
  projects go that way to draw on the screen. It is a different product, with a
  larger attack surface, and it is already a non-goal
  ([section 3.2](#32-non-goals)).
- **Becoming the TV's SmartThings endpoint, or speaking OCF.** It gives pushed
  state, and it takes the TV away from the SmartThings app or needs a credential
  most owners cannot get.
- **`samsungtvws` as a dependency**, for the reasons in
  [section 10.3](#103-protocol-clients). Six of the surveyed projects depend on
  it; every project that speaks IP Control wrote that client itself, because the
  library does not have one yet.
- **A coordinator that does everything.** Two projects have one of 2,600 and of
  5,500 lines. Ours stays small because the wire lives in `samsung/` and the
  power logic in `power.py`.
- **Lists baked into the code**: app allowlists, model tables, key allowlists.
  What a TV has is what it answered.
- **Front-end cards, bridges to other remotes, HTTP endpoints.**

## 7. Feature inventory of the fork: keep, later, drop

The rule behind every row: local-only control first, Rodrigo's Q70C first, and
no feature without a test.

- **Keep** means it is in milestones M1 to M5, usually redesigned. The milestone
  is named.
- **Later** means it is a reasonable feature that nothing needs yet. It is not
  scheduled.
- **Drop** means we do not plan to build it.

Sections 7.1 to 7.8 go through the fork. Section 7.9 adds what the survey of
other integrations brought
([section 6](#6-other-integrations-what-to-take-from-each)).

### 7.1 Setup and connection

| #   | Fork feature                                                                                      | Decision      | Why, and what we do instead                                                                                                                                 |
| --- | ------------------------------------------------------------------------------------------------- | ------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A1  | Setup by typing the TV's address and a name                                                       | Keep (M1)     | The one mandatory path.                                                                                                                                     |
| A2  | First step chooses "Local only", SmartThings OAuth2 or a link to core's SmartThings entry         | Drop          | Local only is the product; there is nothing to choose.                                                                                                      |
| A3  | Remote WebSocket pairing at setup (on-screen prompt, token, 8002 preferred, 8001 fallback)        | Keep (M2)     | Becomes an optional second pairing. M1 does not need it.                                                                                                    |
| A4  | IP Control pairing, hidden under Reconfigure (ports 1516 then 1515, 30 s prompt)                  | Keep (M1)     | Promoted to the main setup step: it is the layer that powers the TV on. The step can also take an existing token ([section 10.7](#107-pairing-and-tokens)). |
| A5  | Unique ID from the REST device ID, falling back to MAC, then to the host                          | Keep (M1)     | The device UUID only. A host-based identity is never stored; if the UUID cannot be read, setup fails and is retried.                                        |
| A6  | Reconfigure menu: connection, authentication, SmartThings device, IP Control                      | Keep (M1, M2) | Reduced to: change the address, pair again.                                                                                                                 |
| A7  | Reauthentication, for SmartThings OAuth only                                                      | Keep (M1)     | Same mechanism, for the local tokens: a rejected IP Control or remote token opens a reauthentication flow.                                                  |
| A8  | No discovery at all                                                                               | Keep (M5)     | New for us: SSDP, zeroconf and DHCP discovery, and address updates from discovery.                                                                          |
| A9  | YAML import of legacy source, app and channel lists                                               | Drop          | No YAML.                                                                                                                                                    |
| A10 | One entry per TV, several TVs                                                                     | Keep (M1)     | `integration_type: device`.                                                                                                                                 |
| A11 | Option for the name the TV shows for Home Assistant in its device list                            | Drop          | A fixed client name. The remote token is tied to it, so it must never change by accident.                                                                   |
| A12 | A proven port per channel (REST on 8001 while the token WebSocket is on 8002; automatic fallback) | Keep (M2)     | Remote channel: 8002, then 8001, remembered. REST stays on 8001 until a model needs otherwise.                                                              |
| A13 | Legacy TLS for pre-2020 sets (port 1515, weak Diffie-Hellman)                                     | Later         | Not needed for 2020+ models. Home Assistant already has a cipher list for this (`SSLCipherList.INSECURE`).                                                  |
| A14 | Minimum Home Assistant version check with a notification                                          | Drop          | `hacs.json` carries the minimum version.                                                                                                                    |
| A15 | A "reload fingerprint" and a generation nonce to avoid reload loops when learned facts are saved  | Drop          | No update listener at all. Learned facts go to a `Store`; options use `OptionsFlowWithReload`. See [section 10.9](#109-where-each-kind-of-data-lives).      |

### 7.2 Power

| #   | Fork feature                                                                                     | Decision  | Why, and what we do instead                                                                                                                                                                                                                                                                                                                              |
| --- | ------------------------------------------------------------------------------------------------ | --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1  | Power state from REST `PowerState`                                                               | Keep (M1) | Primary signal on the Q70C: no pairing, no side effect, answers in standby.                                                                                                                                                                                                                                                                              |
| B2  | Power state from IP Control `powerControl` read                                                  | Keep (M1) | Cross-check after a power command, and the fallback when REST has no `PowerState`.                                                                                                                                                                                                                                                                       |
| B3  | Power state from the WebSocket staying connected, plus an ICMP or TCP ping thread every second   | Drop      | Opening a WebSocket can wake some TVs (core's own comment), and a ping proves nothing about the panel.                                                                                                                                                                                                                                                   |
| B4  | Option: an external binary sensor decides the power state                                        | Drop      | A template entity can do this outside the integration.                                                                                                                                                                                                                                                                                                   |
| B5  | Option: UPnP mute read to detect a "fake on"                                                     | Drop      | A workaround for old sets without `PowerState`.                                                                                                                                                                                                                                                                                                          |
| B6  | Power on through IP Control `powerOn`                                                            | Keep (M1) | The reason this integration exists.                                                                                                                                                                                                                                                                                                                      |
| B7  | Power on through Wake-on-LAN (default), with repeat count and broadcast options                  | Later     | Does not work on the Q70C, and the survey says why: with IP Remote enabled the TV's network adapter stays awake, so a magic packet has nothing to wake. Worth having for models without IP Control; Samsung itself recommends sending both ([worksheet](https://image-us.samsung.com/SamsungUS/samsungbusiness/tv-ci-resources/Samsung-IP-Control.pdf)). |
| B8  | Power on through SmartThings                                                                     | Drop      | Cloud.                                                                                                                                                                                                                                                                                                                                                   |
| B9  | `KEY_POWER` over the WebSocket before the configured wake method                                 | Drop      | `KEY_POWER` is a toggle. It is never sent to turn a TV on.                                                                                                                                                                                                                                                                                               |
| B10 | "Wake nudge": repeat an idempotent wake at +3 s and +10 s while the TV answers but reads standby | Keep (M1) | Part of the power-on sequence.                                                                                                                                                                                                                                                                                                                           |
| B11 | Power-on repeat guard: no second power command while a power-on is under way                     | Keep (M1) | Same.                                                                                                                                                                                                                                                                                                                                                    |
| B12 | A source selected during power-on is applied once the TV is up                                   | Keep (M1) | Same.                                                                                                                                                                                                                                                                                                                                                    |
| B13 | Power off through IP Control with a three-way result (off, still on, unknown)                    | Keep (M1) | "Unknown" counts as off. No toggle key is ever sent in doubt.                                                                                                                                                                                                                                                                                            |
| B14 | Power off through `KEY_POWER` (3 s hold on Frames)                                               | Later     | Only for TVs without IP Control.                                                                                                                                                                                                                                                                                                                         |
| B15 | State forced to off for 20 s after power off; optimistic holds                                   | Keep (M1) | As a bounded transitional state inside the coordinator.                                                                                                                                                                                                                                                                                                  |
| B16 | A separate power `switch` entity                                                                 | Drop      | The media player is the power control.                                                                                                                                                                                                                                                                                                                   |
| B17 | "Sync turn on/off": switch other entities with the TV                                            | Drop      | That is what automations are for.                                                                                                                                                                                                                                                                                                                        |
| B18 | Restart button (IP Control `reboot`)                                                             | Keep (M3) | `button` with the `restart` device class.                                                                                                                                                                                                                                                                                                                |
| B19 | Frame options: toggle Art Mode on power, report off in Art Mode, source after leaving Art Mode   | Drop      | Frame only.                                                                                                                                                                                                                                                                                                                                              |

### 7.3 Media player

| #   | Fork feature                                                                                                   | Decision          | Why, and what we do instead                                                                                                                                             |
| --- | -------------------------------------------------------------------------------------------------------------- | ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| C1  | Volume and mute read through IP Control, UPnP fallback                                                         | Keep (M1)         | IP Control only. UPnP fallback is "later", for TVs without IP Control.                                                                                                  |
| C2  | Volume set, step and mute, aware of the sound output (the TV refuses absolute volume on some external outputs) | Keep (M1)         | A refusal is remembered per output; `VOLUME_SET` is hidden while the current output refuses it, or while the TV reports an external output with the volume pinned at 0. |
| C3  | Option: mirror volume from another media player (a receiver) while sound is external                           | Later             | Only if Rodrigo's setup needs it.                                                                                                                                       |
| C4  | Source list as a free-form JSON dictionary with `KEY_`, `ST_` and `IP_` prefixes                               | Drop              | Sources come from the TV. No dictionaries typed by hand.                                                                                                                |
| C5  | Inputs read from the TV with the TV's own names, only connected ones (quick settings channel)                  | Keep (M4)         | M1 starts with the fixed IP Control names (TV, HDMI 1 to 4).                                                                                                            |
| C6  | Current source: running app, else IP Control input, else quick settings input                                  | Keep (M1, M2, M4) | One resolution rule in the coordinator.                                                                                                                                 |
| C7  | Input switching: quick settings first, then IP Control, then `KEY_HDMIn`                                       | Keep (M1, M4)     | IP Control in M1; quick settings preferred from M4. No numbered HDMI keys (some models ignore them).                                                                    |
| C8  | App list from the remote channel, from home-screen tiles, or a manual dictionary; "app load method" option     | Keep (M2, M4)     | Discovered apps, cached in a `Store`; the option is a typed multi-select of which apps to show. No manual dictionary.                                                   |
| C9  | Running app detection by scanning every app over the WebSocket, or REST status per app                         | Keep (M2)         | REST status, only for the apps the user selected, rate-limited. The status read needs no pairing (to verify, V12), so it does not depend on the remote channel.         |
| C10 | Three app launch methods as a user option, per app suffixes (`@run_app_rest`)                                  | Keep (M2)         | One automatic strategy: launch, verify with REST status, remember which method works on this TV. No option.                                                             |
| C11 | Deep links (`extra.launch_data`)                                                                               | Later             |                                                                                                                                                                         |
| C12 | App icon as the media image, read from the TV                                                                  | Keep (M4)         | Served through Home Assistant's media image proxy; nothing written to `www`.                                                                                            |
| C13 | Online logo lookup, bundled app logos, custom logo folder, logo style option                                   | Drop              | External host, fuzzy matching, third-party artwork.                                                                                                                     |
| C14 | Channel list, channel name map, tuner channel read, "show channel number"                                      | Later             | Depends on whether Rodrigo uses the tuner ([Q10](#20-open-questions-for-rodrigo)).                                                                                      |
| C15 | `play_media` with `send_key` and key chains (`KEY_A+1500+KEY_B`)                                               | Drop              | Keys belong to `remote.send_command`, which has `delay_secs`, `hold_secs` and `num_repeats`.                                                                            |
| C16 | `play_media` for apps                                                                                          | Keep (M2)         | `media_content_type: app`.                                                                                                                                              |
| C17 | `play_media` for channels                                                                                      | Later             | With C14.                                                                                                                                                               |
| C18 | `play_media` for URLs: DLNA playback, browser, HLS                                                             | Later             | Browser URL through IP Control `directAccessControl` is the first candidate.                                                                                            |
| C19 | YouTube casting through `casttube` (DIAL)                                                                      | Drop              | Extra dependency for one app.                                                                                                                                           |
| C20 | Media browser and media source support                                                                         | Later             | Apps as a browse tree is a natural M4 follow-up.                                                                                                                        |
| C21 | Play, pause, stop, next, previous as remote keys, with an invented "playing" state                             | Keep (M2)         | The keys, without the invented state: the TV does not report playback.                                                                                                  |
| C22 | Sound mode on the media player                                                                                 | Keep (M3, M4)     | IP Control where the TV supports it; quick settings otherwise (the Q70C case).                                                                                          |
| C23 | Picture mode as a media player attribute and a `select_picture_mode` service                                   | Drop              | A `select` entity (E1).                                                                                                                                                 |
| C24 | Extra state attributes (address, entry ID, resolution, picture mode list, art status)                          | Drop              | Diagnostics, not attributes.                                                                                                                                            |
| C25 | `send_text` (types into a native Tizen text field)                                                             | Later             | A small action once the remote channel exists.                                                                                                                          |
| C26 | Hue Sync start and stop                                                                                        | Drop              | SmartThings only.                                                                                                                                                       |

### 7.4 Remote entity

| #   | Fork feature                                                                        | Decision      | Why, and what we do instead                                                                                             |
| --- | ----------------------------------------------------------------------------------- | ------------- | ----------------------------------------------------------------------------------------------------------------------- |
| D1  | A `remote` entity that mirrors the media player and calls its services              | Keep (M1)     | Same entity, but it talks to the protocol clients directly. No entity calls another entity.                             |
| D2  | `send_command` with a key list and `num_repeats`                                    | Keep (M1, M2) | Plus `delay_secs` and `hold_secs`. M1 sends the IP Control key set; M2 adds every `KEY_*` code over the remote channel. |
| D3  | A string mini-language for delays and holds (`KEY_HOME+1500+KEY_RIGHT`, `KEY,3000`) | Drop          | Standard `remote` arguments instead.                                                                                    |
| D4  | Prefixed keys (`ST_...`, `IP_...`)                                                  | Drop          | The transport is an implementation detail.                                                                              |
| D5  | Mouse, touch and gamepad messages                                                   | Drop          |                                                                                                                         |

### 7.5 IP Control entities

| #   | Fork feature                                                                                                        | Decision  | Why, and what we do instead                                                                                                                                           |
| --- | ------------------------------------------------------------------------------------------------------------------- | --------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| E1  | Picture mode select (HDR variants, AI modes)                                                                        | Keep (M3) | Options are stable keys translated by Home Assistant; the list per input comes from quick settings in M4.                                                             |
| E2  | Backlight number (0 to 50)                                                                                          | Keep (M3) | Enabled by default.                                                                                                                                                   |
| E3  | Contrast, brightness, sharpness, colour, tint numbers                                                               | Keep (M3) | Disabled by default.                                                                                                                                                  |
| E4  | Colour tone select                                                                                                  | Keep (M3) | Disabled by default.                                                                                                                                                  |
| E5  | Speaker select, with the list of external devices by name                                                           | Keep (M3) | TV speaker or external first; named devices later.                                                                                                                    |
| E6  | Expert selects: Auto Motion Plus, apply picture settings, peak brightness, contrast enhancer, HDR tone mapping      | Keep (M3) | Disabled by default, and created only when this TV has answered the read at least once. Peak brightness and HDR tone mapping are expected to stay absent on the Q70C. |
| E7  | Expert switches: auto HDR remastering, brightness optimisation, motion lighting, auto power saving, energy saving   | Keep (M3) | Same rule. Auto HDR remastering is expected to stay absent on the Q70C.                                                                                               |
| E8  | Gamma BT.1886 number, white balance                                                                                 | Drop      | Calibration tools, not automation.                                                                                                                                    |
| E9  | Sound mode select over IP Control                                                                                   | Keep (M3) | On the media player (`select_sound_mode`), not a separate entity.                                                                                                     |
| E10 | Six diagnostic sensors repeating the IP Control state (input, picture mode, sound mode, picture size, mute, volume) | Drop      | The media player and the selects already show them.                                                                                                                   |
| E11 | Art Mode and Ambient Mode over IP Control                                                                           | Drop      | Frame.                                                                                                                                                                |
| E12 | Open a URL in the TV browser (`directAccessControl`)                                                                | Later     | See C18.                                                                                                                                                              |
| E13 | Remote keys over IP Control (`remoteKeyControl`)                                                                    | Keep (M1) | The remote entity's first transport.                                                                                                                                  |
| E14 | Model and firmware read (`getDeviceInformation`), refreshed daily                                                   | Keep (M1) | Feeds the device registry and resets learned capabilities when the firmware changes.                                                                                  |
| E15 | User option for the poll interval (5 to 600 s)                                                                      | Drop      | Fixed interval. The quality scale asks integrations not to make polling configurable; `homeassistant.update_entity` exists for special cases.                         |
| E16 | Request queue with user priority, merging of identical reads, circuit breaker                                       | Keep (M1) | One client per config entry instead of one per entity plus a global gate.                                                                                             |

### 7.6 Quick settings channel

| #   | Fork feature                                                                                                                                 | Decision  | Why, and what we do instead                                                  |
| --- | -------------------------------------------------------------------------------------------------------------------------------------------- | --------- | ---------------------------------------------------------------------------- |
| F1  | Inputs with the TV's names, switched by source ID                                                                                            | Keep (M4) |                                                                              |
| F2  | Home-screen apps and their icons                                                                                                             | Keep (M4) |                                                                              |
| F3  | Picture mode list for the current input                                                                                                      | Keep (M4) | Feeds E1.                                                                    |
| F4  | Sound mode                                                                                                                                   | Keep (M4) | Probably the only local route to "Modo de som" on the Q70C. To verify (V13). |
| F5  | Game mode select                                                                                                                             | Keep (M4) | Probably the only local route to "Modo Jogo" on the Q70C. To verify (V13).   |
| F6  | Eight more selects: AI mode, sleep timer, energy saving, picture clarity, contrast enhancer, colour tone, colour space, digital audio format | Later     | Cheap once F4 and F5 exist; added on demand, disabled by default.            |
| F7  | Push updates within a second of a change made with the remote                                                                                | Keep (M4) | Pushed into the coordinator.                                                 |
| F8  | A write counts only once the TV reports the new value; "waiting for OK on screen" is reported                                                | Keep (M4) | As a translated error.                                                       |
| F9  | Ambient light level sensor                                                                                                                   | Drop      | Frame.                                                                       |
| F10 | A `select` that mirrors the media player's source list                                                                                       | Drop      | Duplicate.                                                                   |

### 7.7 SmartThings, Frame art, front-end extras

| #   | Fork feature                                                                                                                                                                                              | Decision | Why                                                                                |
| --- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- | ---------------------------------------------------------------------------------- |
| G1  | SmartThings: OAuth2 and application credentials, link to core's entry, device picker, status polling, channel info, picture and sound mode, power on, energy and power sensors, illuminance, media output | Drop     | Cloud, paid. The local sources replace everything except channel names and energy. |
| H1  | Frame art: Art Mode switch, current-artwork camera, 27 `art_*` services, upload with image normalisation, batch upload, folder sync, thumbnails, mattes, filters, slideshow, brightness, motion settings  | Drop     | Frame only; about half of the fork's code and most of its support load.            |
| H2  | Artwork identification with Google Cloud Vision and language-model APIs                                                                                                                                   | Drop     | Cloud APIs with user keys stored in the config entry.                              |
| H3  | Two bundled Lovelace cards, three HTTP views, static logo serving                                                                                                                                         | Drop     | No front-end code and no HTTP endpoints in this integration.                       |
| H4  | Art Mode on non-Frame TVs                                                                                                                                                                                 | Drop     |                                                                                    |

### 7.8 Diagnostics, issues, translations, tooling

| #   | Fork feature                                                                   | Decision      | Why, and what we do instead                                                                                           |
| --- | ------------------------------------------------------------------------------ | ------------- | --------------------------------------------------------------------------------------------------------------------- |
| I1  | Diagnostics download                                                           | Keep (M1)     | Redesigned: protocol snapshot and capability map, redaction tested with a snapshot. The fork once leaked tokens here. |
| I2  | Repairs issues (OAuth failed, legacy art paths, retired tokens)                | Keep (M5)     | The mechanism, with our own issues ([section 14.2](#142-repairs-m5)).                                                 |
| I3  | Persistent notifications for rejected tokens, hard-coded in English and French | Drop          | Reauthentication flow and repairs, translated.                                                                        |
| I4  | 36 translation files, 5 complete                                               | Keep (M1)     | Two files, `en.json` and `pt-BR.json`, complete in every release, checked by a test.                                  |
| I5  | Command-line tools for IP Control and a quick settings probe                   | Keep (M0, M4) | Our own capture script, written from the protocol document, with a guided power capture and token reuse.              |
| I6  | About 750 tests, mostly over source text                                       | Drop          | Tests that run the integration against a fake TV ([section 15](#15-testing-strategy)).                                |
| I7  | Documentation of key codes, key chaining and app IDs                           | Keep (M2)     | A README section written by us.                                                                                       |
| I8  | Example automations and blueprints                                             | Later         | With the "examples" documentation rule in M5.                                                                         |

### 7.9 What the survey adds

Features and behaviours that the fork does not have and other projects do
([section 6](#6-other-integrations-what-to-take-from-each)). The same three
decisions apply.

| #   | Feature                                                                                                 | Seen in                                           | Decision      | Why, and what we do                                                                                                                                                 |
| --- | ------------------------------------------------------------------------------------------------------- | ------------------------------------------------- | ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| S1  | The TV's certificate pinned at pairing; requests refuse a different certificate                         | anjulahettige                                     | Keep (M1)     | The token is the key to the TV's power; it should not go to whoever answers at that address. A changed certificate opens a confirmation flow, not a silent failure. |
| S2  | Setup with an access token that already exists                                                          | none                                              | Keep (M1)     | Our own answer to single-token TVs: testing and migrating without taking the pairing away from the integration in use ([Q17](#20-open-questions-for-rodrigo)).      |
| S3  | Other config entries for the same TV are detected and listed                                            | SamStream                                         | Keep (M1, M5) | In diagnostics from M1; a repair issue in M5 when the pairing is being fought over.                                                                                 |
| S4  | A guided, read-only capture of a power-off and power-on                                                 | SamStream                                         | Keep (M0)     | A mode of the capture script, not part of the integration. It is how item V1 is run, and what we ask for in a bug report.                                           |
| S5  | Command results published at once, with no forced refresh and no restart of the poll timer              | anjulahettige, LocalThings                        | Keep (M1)     | [Section 10.4](#104-runtime-data-and-coordinators).                                                                                                                 |
| S6  | Background reads held back during a burst of remote keys                                                | LocalThings                                       | Keep (M1)     | Bounded: the poll is never postponed by more than one interval.                                                                                                     |
| S7  | A power change we did not cause is confirmed by a second read                                           | NickWaterton, anjulahettige                       | Keep (M1)     | A false "on" would fire automations ([risk R16](#19-risks)).                                                                                                        |
| S8  | Commands that need the TV on are refused while it is off, except during a power-on, which they wait for | LocalThings, anjulahettige                        | Keep (M1)     | The TV answers "ok" to a volume set in standby and does not apply it; reporting success would be wrong.                                                             |
| S9  | The TV's SSDP "alive" announcement as the event "it came on"                                            | LocalThings                                       | Keep (M5)     | Comes with discovery. Until then the poll finds a TV switched on by its own remote within 10 seconds.                                                               |
| S10 | The running app from REST alone, before any remote pairing                                              | anjulahettige                                     | Keep (M2)     | Already the plan's method (C9). The survey adds that the status read needs no second pairing; whether that holds on the Q70C is part of item V12.                   |
| S11 | A value the TV refuses is removed from the offered list                                                 | kjanko's soundbar integration, LocalThings        | Keep (M3)     | Only on "not supported" answers, and cleared with the capability map on a firmware change ([section 10.8](#108-capabilities)).                                      |
| S12 | A record of measured firmware limits, one dated line each                                               | samsung-tizen-local                               | Keep (M1)     | `docs/limitations.md`; also what the quality scale's `docs-known-limitations` rule asks for.                                                                        |
| S13 | A test that scans the repository for private data                                                       | anjulahettige                                     | Keep (M0)     | Addresses, MAC addresses, e-mail addresses, home paths, tokens, in every tracked file.                                                                              |
| S14 | Turn on with the power key instead of `powerOn`, because `powerOn` opens Samsung Home on some sets      | anjulahettige                                     | Later         | Depends on what the Q70C shows after `powerOn` (V19). A toggle key is against principle 6, so it would need the same double check they use.                         |
| S15 | An action that returns the raw answer of a read-only method                                             | anjulahettige                                     | Later         | The diagnostics download covers it.                                                                                                                                 |
| S16 | An `event` entity that repeats every state change                                                       | SamsungSmartTVLocal                               | Drop          | State changes of the entities already trigger automations.                                                                                                          |
| S17 | An app installed on the TV: cameras, messages, notifications on screen                                  | SamStream, samsung-tizen-local, samsung-tv-notify | Drop          | A non-goal ([section 3.2](#32-non-goals)).                                                                                                                          |
| S18 | Home Assistant as the TV's SmartThings endpoint; OCF                                                    | SamStream, LocalThings                            | Drop          | Pushed state at the cost of the SmartThings app, or a credential most owners cannot get.                                                                            |
| S19 | Soundbar control over the same protocol                                                                 | samsung-tizen-local, kjanko                       | Drop          | Not a TV. A separate integration if ever wanted.                                                                                                                    |
| S20 | Wake-on-LAN to every MAC the TV reports, on every broadcast address                                     | LocalThings                                       | Later         | With B7.                                                                                                                                                            |

## 8. The first target TV

**Samsung QN65Q70CAGXZD**, a 2023 QLED (Q70C) on Tizen, connected by cable.

### 8.1 Facts from the brief (proven on 2026-12-22)

- Wake-on-LAN, DIAL and HDMI-CEC do not wake it. For Wake-on-LAN the survey
  offers the reason: with IP Remote enabled the network adapter never sleeps, so
  there is nothing for a magic packet to wake
  ([section 6.3](#63-facts-that-more-than-one-project-reports)). One caveat,
  also from the survey: the brief does not say from which machine the magic
  packet was sent, and one project found that WSL2's network does not pass
  limited broadcasts. If the test was sent from the WSL2 development machine, it
  should be repeated from the Home Assistant host before Wake-on-LAN is written
  off for good. Nothing in this plan depends on the answer.
- IP Control on port 1516 stays open in standby and powers the TV on in about 6
  seconds.
- Over IP Control some settings are unavailable on this model: sound mode ("Modo
  de som"), game mode ("Modo Jogo"), peak brightness ("Brilho de pico"), auto
  HDR remastering ("Remasterização HDR automática"). HDR tone mapping
  ("Mapeamento de tons HDR") reads as unknown.
- In standby the TV answers on 8001 and 1516, and not on 8002.
- Today's entities are `media_player.tv` and `remote.tv`.

### 8.2 Facts from the REST read (2026-12-22, TV on)

`GET http://<tv>:8001/api/v2/` answered in 3 ms with 1,328 bytes.

| Field                                    | Value             | What it means for the design                                                                                                                                                                                              |
| ---------------------------------------- | ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `device.modelName`                       | `QN65Q70CAGXZD`   | Device registry `model`.                                                                                                                                                                                                  |
| `device.model`                           | `23_PTML_QTV_T09` | Device registry `model_id`; the year prefix `23` is a usable hint, never a gate.                                                                                                                                          |
| `device.PowerState`                      | `on`              | The field exists, so power state can be read without pairing and without a WebSocket. Value in standby to verify (V2).                                                                                                    |
| `device.id`, `device.duid`, `device.udn` | one UUID          | The config entry's unique ID.                                                                                                                                                                                             |
| `device.name`                            | `TV`              | Default device name offered at setup.                                                                                                                                                                                     |
| `device.networkType`                     | `wired`           |                                                                                                                                                                                                                           |
| `device.wifiMac`                         | a MAC address     | It is identical to the MAC address the TV uses on the wired network today (compared with the ARP table). On this model the field is therefore usable as the device's network MAC. To confirm against the TV's menu (V15). |
| `device.firmwareVersion`                 | `Unknown`         | Firmware must come from IP Control `getDeviceInformation`.                                                                                                                                                                |
| `device.TokenAuthSupport`                | `true`            | The remote channel needs the token flow (M2).                                                                                                                                                                             |
| `device.FrameTVSupport`                  | `false`           | No Art Mode.                                                                                                                                                                                                              |
| `device.OS`                              | `Tizen`           | A string here. The fork saw a list on other models; we never pass it to the device registry.                                                                                                                              |
| `device.Language`, `device.countryCode`  | `pt_BR`, `BR`     | Quick settings labels will arrive in Portuguese (M4).                                                                                                                                                                     |
| `device.resolution`                      | `3840x2160`       | Diagnostics only.                                                                                                                                                                                                         |
| `version`                                | `2.0.25`          | REST API version.                                                                                                                                                                                                         |

### 8.3 What this means

- Core's integration cannot turn this TV on. Ours can, as long as port 1516
  answers in standby.
- **The one open risk on power-on.** Samsung's own
  [Consumer IP Control Worksheet](https://image-us.samsung.com/SamsungUS/samsungbusiness/tv-ci-resources/Samsung-IP-Control.pdf)
  ("as of 2023") says: "After approximately 1 minute the TV will go offline and
  will no longer accept IP commands. During this state a WoL command must be
  sent to turn the TV On", and suggests sending both the IP power-on and
  Wake-on-LAN. That contradicts what was seen today on the Q70C, where
  Wake-on-LAN does nothing and 1516 answered in standby. Two things could
  explain it: this model keeps its network awake, or the integration installed
  today keeps it awake by polling port 1516 every 10 seconds. The survey makes
  the first explanation the likely one: two other projects report that a 2023
  and a 2025 set keep port 1516 open in standby, and that 2022 and later Frames
  do while the 2021 Frame does not
  ([section 6.3](#63-facts-that-more-than-one-project-reports)). An overnight
  standby test, with and without polling, still settles it (V1). Everything else
  in this plan is routine; this is the test to run first.
- Sound mode and game mode are unreachable over IP Control on this model. The
  quick settings channel (M4) is the candidate route. One cheaper thing to try
  first: another project found that sound mode over IP Control works only while
  the TV's own speakers are selected (V20).
- The TV's pairing may be exclusive. Four projects report TVs that keep one IP
  Control token, so that a new pairing signs the previous controller out. On
  this TV the previous controller is the integration in use today. Until item
  V17 says otherwise, nothing pairs with this TV without Rodrigo knowing what it
  costs ([section 10.7](#107-pairing-and-tokens)).

## 9. Protocol facts the implementation is written from

This section is the specification for whoever writes the code. It lists facts
only. Before M1 code is merged, the same facts are captured on the Q70C and
written to `docs/protocol.md` with the captures as fixtures.

Samsung publishes no wire-level documentation of any of these protocols for
consumer TVs. What exists officially is the
[Consumer IP Control Worksheet](https://image-us.samsung.com/SamsungUS/samsungbusiness/tv-ci-resources/Samsung-IP-Control.pdf)
(TV settings, pairing prompt, power-on guidance, nine "Control Partners") and an
[IP command list for 2023](https://image-us.samsung.com/SamsungUS/samsungbusiness/resources/pdfs/ip-command-list/IP-Command-List_2023.pdf)
(the commands and value ranges, without the wire format). The wire format is
known from community work: the fork's
[protocol reference](https://github.com/TheFab21/ha-samsungtv-smart/blob/9.19.0/IP_Control_Protocol_Reference.md)
and capture notes, the
[samsungtvws library](https://github.com/xchwarze/samsung-tv-ws-api) and its
[pull request 236](https://github.com/xchwarze/samsung-tv-ws-api/pull/236),
core's integration, and the documents of the projects in
[section 6](#6-other-integrations-what-to-take-from-each). Where a fact below
comes from one of those projects, it is named.

### 9.1 Ports

| Port | Protocol                                                 | Pairing                        | Open in standby on the Q70C | Used from |
| ---- | -------------------------------------------------------- | ------------------------------ | --------------------------- | --------- |
| 8001 | HTTP REST `/api/v2/`, WebSocket (plain)                  | none for REST                  | yes                         | M1        |
| 8002 | HTTPS REST, WebSocket (TLS, self-signed), the token flow | on-screen prompt, token        | no                          | M2        |
| 1516 | IP Control: JSON-RPC 2.0 over HTTPS (self-signed)        | on-screen prompt, access token | yes (today; see V1)         | M1        |
| 1515 | The same service on 2019 and older models                | same                           | not applicable              | later     |
| 9197 | UPnP / DLNA (RenderingControl, AVTransport)              | none                           | not checked                 | later     |
| 8080 | DIAL                                                     | none                           | does not wake the TV        | no        |
| 9    | Wake-on-LAN magic packet (UDP broadcast)                 | none                           | does not wake the TV        | later     |

The split between 2019-and-older and 2020-and-newer ports is Samsung's own
statement: "In 2020 there was a one time 'port address' change. Thus, there are
two basic compatible groups (2019 and previous, and 2020 forward)" (worksheet).

### 9.2 REST (port 8001)

- `GET /api/v2/` returns JSON with a `device` object (fields in
  [section 8.2](#82-facts-from-the-rest-read-2026-12-22-tv-on)) and top-level
  `id`, `name`, `version`, `type`, `uri`, `isSupport` (a JSON document inside a
  string).
- `device.PowerState` is `on` or `standby` on models that report it. Core relies
  on it for the same reason we do: "On some TVs, opening a websocket turns on
  the TV"
  ([core source](https://github.com/home-assistant/core/blob/2026.12.3/homeassistant/components/samsungtv/bridge.py)).
- Applications: `GET /api/v2/applications/<id>` returns
  `{id, name, running, visible, version}` or 404 for an unknown ID; `POST`
  launches, `DELETE` closes. On many 2022+ sets the launch is accepted and does
  nothing; on some it is the only method that works (fork, issue references in
  its release notes). We therefore verify every launch by reading the status.
- A read right after a pairing prompt was accepted can time out once (fork, 2023
  S90C). Setup retries three times, two seconds apart.

### 9.3 IP Control (port 1516)

**Enabling it on the TV** (worksheet): Settings > All Settings > Connection >
Network > Expert Settings > **IP Remote** > Enable, and **Power On with
Mobile** > On. On the Q70C the IP Remote option appears only once Power On with
Mobile is on. Samsung also recommends a fixed address.

**Transport.** HTTPS `POST /` with both `Content-Type: application/json` and
`Accept: application/json`; without them some sets answer HTTP 400
(samsung-tizen-local). The certificate is self-signed, with the common name
"Samsung IP Control" on one set (the review of pull request 236); whether it is
the same on every TV and whether it survives a restart is to verify (V21). The
body is a [JSON-RPC 2.0](https://www.jsonrpc.org/specification) request:
`{"jsonrpc": "2.0", "id": 1, "method": "<name>", "params": {"AccessToken": "<token>", ...}}`.
The answer's `id` can come back as a string (anjulahettige, a 2025 set), so ids
are compared as text. The server handles **one connection at a time** and resets
overlapping ones (fork, measured on several models). Normal calls answer in 0.1
to 0.3 s, `getTVStates` in about 0.5 s (fork, 2026 Frame).

**Pairing.** `createAccessToken` is sent without `params`. The TV shows "IP
Remote: Your permission is required to connect your device to this TV" with
Allow, Deny, Close (worksheet), and answers `{"result": {"AccessToken": "..."}}`
once Allow is chosen. Facts that shape the flow:

- The TV must be on and showing normal content (worksheet: "Make sure the TV is
  On!"). Two projects add: close Samsung Home and show an HDMI picture or a
  channel first.
- The prompt stays for about 30 seconds. Every call shows a new prompt, so the
  method is called only when the user asked to pair (SamStream).
- The token survives TV restarts and works against a TV in standby.
- **The token may be the only one.** Four projects report that a new pairing
  invalidates the previous token: a 2019 Q70R, a 2023 S95C, a 2024 QN85D and a
  2024 QN90D ([section 6.3](#63-facts-that-more-than-one-project-reports)). The
  fork's notes point the other way for some firmware: an error -32011, "All
  AccessToken occupied", implies several places. Which one the Q70C does is item
  V17. Until then we assume one.
- According to integrator driver notes quoted by the fork, two Deny answers
  block the controller and the token is tied to the controller's MAC address. We
  treat both as true until tested (V3, V17): never retry pairing automatically,
  and warn in the flow.

**Get and set.** A method called with only the token reads; with one more member
it writes. Most write answers echo the applied value.

| Method                                                                                    | Parameter and values                                                              | Notes                                                                                                                                                                                                                                                                                            |
| ----------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `powerControl`                                                                            | `power`: `powerOn`, `powerOff`, `reboot`                                          | The read answers `powerOn` or `powerOff`, also in standby. `powerOn` is idempotent. In standby a set can answer `powerOn` with -32002, or drop the connection, and still turn on (anjulahettige).                                                                                                |
| `getTVStates`                                                                             | read only                                                                         | `volume`, `mute`, `inputSource`, `pictureMode`, `soundMode`, `speakerSelect`, `pictureSize`. Values are not reliable in standby: read power first, and nothing else while it is off. `inputSource` stays on the HDMI input underneath while Samsung Home or an app is on screen (anjulahettige). |
| `getDeviceInformation`                                                                    | read only                                                                         | `modelID`, `FWVersion`, `serialNumber`.                                                                                                                                                                                                                                                          |
| `getVideoStates`                                                                          | read only                                                                         | Contrast, brightness, sharpness, colour, tint in one answer.                                                                                                                                                                                                                                     |
| `directVolumeControl`                                                                     | `volume`: 0 to 100                                                                | Refused while sound goes to some external outputs, where the TV also reports volume 0. In standby it is answered "ok" and not applied (anjulahettige).                                                                                                                                           |
| `volumeUpDnControl`                                                                       | `control`: `volumeUp`, `volumeDn`                                                 |                                                                                                                                                                                                                                                                                                  |
| `muteControl`                                                                             | `mute`: `muteOn`, `muteOff`                                                       |                                                                                                                                                                                                                                                                                                  |
| `inputSourceControl`                                                                      | `inputSource`: `TV`, `HDMI1` to `HDMI4`                                           | Not implemented on some Frames; works on a 2023 S90C (fork).                                                                                                                                                                                                                                     |
| `remoteKeyControl`                                                                        | `remoteKey`: see below                                                            | One key per request.                                                                                                                                                                                                                                                                             |
| `pictureModeControl`                                                                      | `pictureMode`: `Dynamic`, `Standard`, `Natural`, `Movie`, `FilmmakerMode`, `Eco`… | The read adds a suffix while HDR or PC content plays (`StandardHDR`), and then only the suffixed name is accepted. No method lists the modes a TV offers.                                                                                                                                        |
| `backlightControl`                                                                        | `backlight`: 0 to 50                                                              | Stored per picture mode, and separately for SDR and HDR. A read within about 5 s of a mode change can return the other variant's value (fork, 2023 S90C).                                                                                                                                        |
| `contrastControl`, `brightnessControl`, `sharpnessControl`, `colorControl`, `tintControl` | 0 to 50, -5 to 5, 0 to 20, 0 to 50, -15 to 15                                     | Refused in some picture modes.                                                                                                                                                                                                                                                                   |
| `colorToneControl`                                                                        | `Cool`, `Standard`, `Warm1`, `Warm2`                                              |                                                                                                                                                                                                                                                                                                  |
| `soundModeControl`                                                                        | `soundMode`: `Standard`, `Amplify`, others the TV reports                         | Unavailable on the Q70C (brief). On a 2019 set it works only with the TV's own speakers (samsung-tizen-local); to try on the Q70C (V20).                                                                                                                                                         |
| `speakerSelectControl`, `externalSpeakerControl`                                          | `Internal`, `External`, device list                                               |                                                                                                                                                                                                                                                                                                  |
| Expert settings                                                                           | one `<name>Control` method each                                                   | Auto Motion Plus, apply picture settings, peak brightness, contrast enhancer, HDR tone mapping, auto HDR remastering, brightness optimisation, motion lighting, auto power saving, energy saving solution, game mode.                                                                            |
| `directAccessControl`                                                                     | `applicationName`, `url`                                                          | Opens the browser at a URL on 2023 to 2025 sets.                                                                                                                                                                                                                                                 |
| `directChannelControl`, `channelUpDnControl`                                              | tuner                                                                             | Later.                                                                                                                                                                                                                                                                                           |

Remote key names for `remoteKeyControl` (fork's reference): `power`, `cursorUp`,
`cursorDn`, `cursorLeft`, `cursorRight`, `enter`, `return`, `exit`, `menu`,
`firstScreen` (Home), `play`, `pause`, `stop`, `fastforward`, `rewind`,
`number0` to `number9`, `dash`, `caption`, `red`, `green`, `yellow`, `blue`,
`channelUp`, `channelDn`, `volumeUp`, `volumeDn`. The set on the Q70C is to
verify (V9).

**Errors.** Two shapes exist and both must be parsed: the JSON-RPC `error`
object, and a flat top-level `{"code": ..., "message": ...}`. Codes -32700 to
-32600 are the standard JSON-RPC ones; -32000 to -32099 are the range the
specification reserves for implementation-defined server errors, and Samsung
puts the real reason in `error.data`.

| Code                   | Meaning                                  | What we do                                                                                                                                                                                      |
| ---------------------- | ---------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| -32010                 | Unauthorized                             | Token rejected: stop using it, start reauthentication.                                                                                                                                          |
| -32700 with a token    | "Parse error" (in practice: stale token) | Same as -32010.                                                                                                                                                                                 |
| -32011                 | All access tokens occupied               | Pairing error with instructions to remove a device on the TV. Not seen on single-token sets.                                                                                                    |
| -32001                 | Not supported model                      | The only code that marks a capability as permanently unsupported.                                                                                                                               |
| -32000, -32002, -32003 | Unknown, Failed, Invalid operation       | Refused in the current state (picture mode, input, external audio, an input with nothing connected). Entity unavailable or error; ask again later. On `powerOn` alone, -32002 is not a failure. |
| -32601                 | Method not found                         | Unsupported, **or** not available right now (standby, ambient). Never remembered as permanent.                                                                                                  |
| -32602                 | Invalid params                           | Our bug or an unknown value: raise, log once.                                                                                                                                                   |

### 9.4 Remote WebSocket (port 8002, M2)

- `wss://<tv>:8002/api/v2/channels/samsung.remote.control?name=<base64 name>&token=<token>`.
  The token flow exists only on the TLS port. Port 8001 can complete the
  handshake, even hand out a token, and then refuse it at run time (fork).
- First message is the event `ms.channel.connect`, with the token in
  `data.token` on a fresh pairing. `ms.channel.unauthorized`,
  `ms.channel.timeOut` and `ms.error` are refusals. Reconnecting in a loop after
  a refusal makes the TV show its prompt again and again, so a refusal pauses
  the channel.
- Keys: method `ms.remote.control` with `Cmd` (`Click`, `Press`, `Release`),
  `DataOfCmd` (a `KEY_*` code), `Option: "false"`,
  `TypeOfRemote: "SendRemoteKey"`. Text: `SendInputString` with base64 text,
  then `SendInputEnd`; it reaches native Tizen text fields only.
- A held key is Press, wait, Release on the **same** connection. If the
  connection closed during the hold, the Release is never sent on a new one: on
  a TV entering standby that wakes it again (fork).
- Apps: `ed.installedApp.get` lists installed apps (some models never answer);
  `ms.application.get`, `ms.application.start`, `ms.application.stop` on the
  control channel; `ed.apps.launch` on the remote channel.
- The TV sends WebSocket pings and expects pongs; it does not answer ours.
- Samsung TVs refuse this WebSocket from another subnet or VLAN
  ([core documentation](https://www.home-assistant.io/integrations/samsungtv/)).
- `KEY_POWER` is a toggle; on 2016+ sets `KEY_POWEROFF` is `KEY_POWER` (core
  documentation).

### 9.5 Quick settings channel (ports 8002 and 8001, M4)

The local channel Samsung's own mobile app uses, described in the fork's release
notes as needing "no pairing and no cloud account".

- `wss://<tv>:8002/api/v2/channels/com.samsung.tv.mobilebff?name=<base64 name>`,
  then plain `ws` on 8001. No token, no prompt (fork, 2024 Frame). It exists
  only while the TV shows normal content.
- Requests are wrapped twice: `ms.channel.emit` with event
  `/sec/tv/appdata/mobilebff`, and inside a JSON string
  `{"version": "0.2", "id": "<request>", "seqId": "<n>", "params": {...}}`.
- Reads: `get.settings.data` (about twenty "layers" such as
  `s/setting.layer.soundmode`, each with elements, labels in the TV's menu
  language and the current index), `get.extsources` (connected inputs with the
  TV's titles and a `sourceId` such as `...@HDMI3`), `get.apptiles` (home-screen
  apps), `get.icon` (a 152x152 PNG).
- Writes: `set.settings.data`, `launch.extsource`, `launch.app`.
- Pushes: `event.setting.update` within about a second of a change;
  `notify.update` every few seconds, which is noise.
- A write answered "ok" is not applied until the TV reports the new value. The
  TV also answers "ok" when it is waiting for an OK on screen, or when the
  option is no longer offered.
- Inputs are matched by `sourceId`, never by title: the TV renames inputs when a
  device powers on, and an input can share its title with an app ("Apple TV").

### 9.6 UPnP, DIAL, Wake-on-LAN

- **UPnP**
  ([device architecture and service specifications](https://openconnectivity.org/developer/specifications/upnp-resources/upnp/)):
  the TV is a DLNA renderer on port 9197; `RenderingControl` gives volume and
  mute. Core uses it for volume. We need it only for TVs without IP Control
  (later).
- **DIAL**
  ([specification](http://www.dial-multiscreen.org/dial-protocol-specification)):
  app launch over HTTP on port 8080. It does not wake the Q70C. Not used.
- **Wake-on-LAN** ([overview](https://en.wikipedia.org/wiki/Wake-on-LAN)): a UDP
  broadcast of 6 bytes `FF` and 16 repetitions of the MAC address. Home
  Assistant has a
  [`wake_on_lan` integration](https://www.home-assistant.io/integrations/wake_on_lan/)
  with a `send_magic_packet` action. It does not wake the Q70C. Later, for other
  models; the packet must target the MAC of the interface in use (worksheet: the
  wired MAC when wired).

## 10. Architecture

### 10.1 Principles

1. **One owner of the truth.** One runtime object per config entry holds the
   clients and the coordinator. Entities read the coordinator and call the
   runtime; no entity reads another entity's state, looks itself up in the
   registry, or builds its own client. (In the fork every select, number and
   switch builds its own IP Control client and polls on its own; a global gate
   was added afterwards to stop them colliding.)
2. **asyncio only.** No threads, no blocking sockets, no `requests`, no
   `websocket-client`.
3. **Off is a state, not a failure.** A TV in standby produces data ("off"), not
   `UpdateFailed`.
4. **Never guess from the model or the year.** A capability is what this TV
   answered. Unknown is not "no".
5. **A write is done when the TV says so.** The expected value is shown at once
   and marked as pending; one read of that value confirms or corrects it; a
   pending value expires.
6. **No toggle is ever sent in doubt.** `KEY_POWER` is not a way to turn a TV
   on, and not a fallback when a power-off cannot be confirmed.
7. **What the TV teaches us at run time does not reload the entry.**
8. **A TV that is off is told one thing: turn on.** Commands that need the TV on
   are refused with a clear error instead of being sent, because in standby the
   TV answers "ok" to some of them and does nothing.
9. **The token goes to one certificate, and pairing is started by a person.**
   The certificate seen at pairing is the only one the token is ever sent to,
   and nothing pairs with the TV on its own.

### 10.2 Modules

Following the
[integration file structure](https://contributors.home-assistant.io/core/integrations/file-structure/).
The domain is written as `smart_tv` here, pending
[Q1](#20-open-questions-for-rodrigo).

```text
custom_components/smart_tv/
├── __init__.py            async_setup (actions), setup / unload / remove of an entry
├── manifest.json
├── const.py               domain, timings, defaults
├── config_flow.py         user, pairing, reauth, reconfigure; discovery (M5); options (M2)
├── runtime.py             SmartTvRuntime: clients, coordinators, capabilities, store
├── coordinator.py         TvStateCoordinator (M1), TvSettingsCoordinator (M3)
├── power.py               power state machine, power-on and power-off sequences
├── capabilities.py        three-state capability map and its rules
├── store.py               versioned Store: capabilities, app and input caches
├── entity.py              base entity: device info, availability, command helper
├── media_player.py        M1
├── remote.py              M1
├── binary_sensor.py       M1 (diagnostic)
├── select.py              M3, M4
├── number.py              M3
├── switch.py              M3
├── button.py              M3
├── services.py            integration actions (from M2), registered in async_setup
├── services.yaml
├── diagnostics.py         M1
├── repairs.py             M5
├── icons.json
├── quality_scale.yaml     our self-assessment (section 17)
├── brand/                 icon.png, icon@2x.png, dark_icon.png, dark_icon@2x.png
├── translations/          en.json, pt-BR.json
└── samsung/               wire-level package; imports nothing from homeassistant
    ├── errors.py          one exception type per failure class
    ├── models.py          typed, validated views of the TV's answers
    ├── rest.py            RestClient (M1)
    ├── ip_control.py      IpControlClient (M1)
    ├── remote_channel.py  RemoteChannel (M2)
    └── quick_settings.py  QuickSettingsChannel (M4)
```

The `samsung/` package is the only place that knows the wire. It takes an
`aiohttp.ClientSession` and a host, returns typed models, raises typed errors,
and can be tested without Home Assistant. Should the integration ever grow a
second brand, or should we want the clients on PyPI (the quality scale's
`dependency-transparency` rule prefers a published library), this boundary is
already there.

### 10.3 Protocol clients

**Our own, with no requirements** (`"requirements": []`). Reasons:

- IP Control and the quick settings channel are not in `samsungtvws` 3.0.7; the
  IP Control client is an open pull request there. The part we would reuse (a
  WebSocket connect and a few JSON messages) is small.
- `samsungtvws` installs `websocket-client` and `requests`, which we would never
  use, and core pins it at an exact version for its own integration; a different
  pin from us would change the library under core's `samsungtv`.
- The quality scale's Platinum rules ask for an asynchronous dependency, for
  Home Assistant's web session to be injected, and for strict typing. Our
  clients satisfy all three by construction.
- Tests need to script the TV at the transport boundary. That is simple when we
  own the client.

The cost is that Samsung's quirks are ours to handle. They are listed in
[section 9](#9-protocol-facts-the-implementation-is-written-from), and each gets
a test.

**TLS: the certificate is pinned.** The TV's certificate is self-signed, so it
cannot be verified against an authority, and almost every controller for these
TVs accepts whatever certificate answers. We pin it instead, on first use, as
anjulahettige's integration does:

- During setup the flow opens one connection without a token, reads the
  certificate and stores its SHA-256 fingerprint with the entry.
- From then on every request to port 1516 is made with
  `ssl=aiohttp.Fingerprint(<digest>)`, the 32 bytes of the SHA-256. aiohttp
  checks the fingerprint right after the TLS handshake, while the connection is
  being made, so before the request and its token are written
  ([aiohttp documentation](https://docs.aiohttp.org/en/stable/client_advanced.html);
  the order was checked in the source of aiohttp 3.14.5, the version Home
  Assistant 2026.12.3 pins). The WebSocket on port 8002 gets the same treatment
  in M2, with its own fingerprint; `ws_connect` takes the same argument.
- A different certificate raises `aiohttp.ServerFingerprintMismatch`. (The
  example in aiohttp's documentation calls it `FingerprintMismatch`; the package
  has no such name.) The client stops sending, and the user is asked to confirm
  the new certificate ([section 11.4](#114-reauthentication-m1)). Nothing is
  accepted silently. One trap: this exception is a subclass of aiohttp's
  connection errors, so the client catches it before the handler that turns a
  failed connection into "the TV is unreachable". A test covers that order.
- The session is still Home Assistant's shared one
  (`async_get_clientsession(hass, verify_ssl=False)`); the fingerprint is passed
  with each request.

Pinning only works if the TV keeps its certificate across restarts. That is item
V21, and the capture script records the fingerprint on every run from M0 on. If
the Q70C turns out to make a new certificate at every start, we do not pin, and
the README says so. For pre-2020 sets with weak Diffie-Hellman (later), Home
Assistant already offers
`async_create_clientsession(..., ssl_cipher=SSLCipherList.INSECURE)`.

**`IpControlClient`.**

- One request in flight at a time, each on its own connection
  (`Connection: close`) until keep-alive is proven safe on the Q70C (V10).
- Two priority classes: commands from a user or an automation overtake queued
  background reads. (In the fork a first-in-first-out lock once put a user's
  power command behind 14 to 36 seconds of queued polls.)
- Identical parameter-less reads that are queued at the same moment share one
  request. A write is never shared, and a read queued before a write is never
  answered from after it.
- Circuit breaker: a transport failure that took a second or more makes queued
  background reads fail at once for 10 seconds. Commands, pairing and anything
  user-initiated still go to the wire. A refused connection costs nothing and
  opens nothing; any answer, even an error, closes the breaker.
- Timeouts: 5 s per command, 30 s for pairing, 2 s for the power probe while the
  TV is believed off.
- Errors map to exception types exactly as in the table of
  [section 9.3](#93-ip-control-port-1516).
- Answers are checked before they are believed: the `id` must be the request's,
  compared as text; a body larger than 64 KiB is refused; text that came from
  the TV goes to the debug log only and is never copied into an exception
  message.
- A `powerOn` that is answered -32002, or whose connection drops, is returned as
  "sent, not confirmed" and not raised: the power sequence decides
  ([section 10.6](#106-power-on-and-power-off)).
- The token never appears in a log line, an exception message, or a cache key.

**`RestClient`.** `GET /api/v2/` and the application endpoints, with short
timeouts and a parsed `DeviceInfo` model.

**`RemoteChannel` (M2).** One WebSocket, opened on demand and kept while the TV
is on, never opened towards a TV in standby. Replies to the TV's pings. A
refusal (`ms.channel.unauthorized`, `ms.channel.timeOut`) pauses the channel and
asks for reauthentication; it does not reconnect in a loop.

**`QuickSettingsChannel` (M4).** One WebSocket, only while the TV is on and
showing normal content. Requests are matched to answers by `seqId`. Pushes are
forwarded to the coordinator. After three refusals it stays closed until the
entry is reloaded.

### 10.4 Runtime data and coordinators

- `entry.runtime_data` holds one `SmartTvRuntime`
  (`type SmartTvConfigEntry = ConfigEntry[SmartTvRuntime]`), as the
  [config entries documentation](https://contributors.home-assistant.io/core/integrations/config-entries/)
  asks ("Do not use hass.data").
- **`TvStateCoordinator`** (`DataUpdateCoordinator[TvState]`, every 10 s, the
  interval core uses too). `TvState` is a frozen dataclass: power, volume, mute,
  input, running app, picture mode, sound mode, sound output, and for each group
  the time it was read. `always_update=False`, so entities are written only when
  something changed
  ([fetching data](https://contributors.home-assistant.io/core/integrations/fetching-data/)).
- **`TvSettingsCoordinator`** (M3, every 30 s): the picture numbers and expert
  settings. A coordinator polls only while it has listeners, so with those
  entities disabled (the default for most of them) it costs nothing.
- One poll cycle of the state coordinator:
  1. Power probe ([section 10.5](#105-power-state)).
  2. If on: one `getTVStates`. From M2, the running app (REST status of the
     selected apps, rate-limited).
  3. If not on: nothing else. No WebSocket is opened, no settings are read.
- **After a command.** The expected value is put into `TvState` at once, marked
  pending, and the listeners are told. One read then confirms it: a
  `getTVStates` one second after the last command of a burst (a volume slider
  being dragged causes one read, not twenty), and one more at +3 s if the first
  did not match. A pending value that is not confirmed within 5 s is replaced by
  what the TV reports. A new command for the same value cancels the confirmation
  of the one before it. Remote keys change nothing we track and cause no read.
- **No forced refresh, and neither a command nor a push restarts the poll
  timer.** Merged state is published by setting the coordinator's data and
  calling `async_update_listeners()`. `async_set_updated_data` is not used for
  it: it cancels the scheduled refresh and starts the interval again
  ([core source](https://github.com/home-assistant/core/blob/2026.12.3/homeassistant/helpers/update_coordinator.py)),
  so a steady stream of key presses, or of pushes from the TV, would postpone
  the reconciling poll for ever. anjulahettige's integration met that bug.
- **Keys go first.** While remote keys are being sent, background reads wait
  until 2 s after the last key, and never longer than one poll interval in all.
  With the client's two priorities this keeps a run of arrow keys from queueing
  behind `getTVStates`.
- A push from the quick settings channel (M4) updates the same `TvState` in the
  same way. Each group keeps its timestamp, so a poll answer that is older than
  a push does not overwrite it.
- A single -32002 on `getTVStates` keeps the previous values; only a run of five
  becomes a failure (the fork counted six isolated ones in 68 hours on one TV).
- `PARALLEL_UPDATES` is set in every platform: `0` for platforms that only read
  the coordinator, `1` for platforms that send commands
  ([rule `parallel-updates`](https://contributors.home-assistant.io/core/quality-scale/rules/)).

### 10.5 Power state

Signals, in order of trust for a non-Frame TV:

| Signal                           | Needs   | Cost               | Says                                                     |
| -------------------------------- | ------- | ------------------ | -------------------------------------------------------- |
| REST `device.PowerState`         | nothing | about 3 ms when on | `on` or `standby`, when the model reports the field      |
| IP Control `powerControl` read   | token   | 0.1 to 0.3 s       | `powerOn` or `powerOff`, also in standby                 |
| Nothing answers on 8001 and 1516 | nothing | a short timeout    | unreachable: deep standby, unplugged, or network trouble |

How they are combined:

- **A change we did not cause is confirmed.** When a poll finds the TV on after
  standby, or in standby after on, and no command of ours explains it, a second
  probe runs one second later and asks both REST and IP Control. "On" is
  published only if both say on; "off" only if neither says on. A change we
  commanded needs no second probe. This costs one second when someone uses the
  TV's own remote, and it keeps a TV that wakes for a moment in standby from
  firing automations ([risk R16](#19-risks)).
- **During a power-on the IP Control read decides.** REST can take more than 15
  seconds to answer again after a wake (the review of pull request 236).
- **A probe that times out is no information.** It never turns "on" into "off"
  by itself; two in a row lead to UNREACHABLE.
- **After a restart of Home Assistant** the state is unknown until the first
  probe has answered. It is never assumed to be off.

The coordinator turns these into one of five internal states:

```text
            powerOn sent                    confirmed on
  STANDBY ───────────────► TURNING_ON ───────────────────► ON
     ▲  ▲                      │ 60 s without "on"          │
     │  └──────────────────────┘                            │ powerOff sent
     │                                                      ▼
     │        confirmed standby, or silence           TURNING_OFF
     └──────────────────────────────────────────────────────┘
                                             (20 s without "standby" and still "on" ──► ON)

  UNREACHABLE: nothing answers. Entered from any state after two failed probes.
```

What the user sees:

- Media player and remote: `on` for ON and TURNING_ON once the TV reports on;
  `off` for STANDBY, TURNING_OFF and UNREACHABLE. A TV that is off may simply
  not answer, so "unreachable" cannot be told from "off" by the integration, and
  showing `off` keeps `turn_on` available. Core's integration takes the same
  view: its entities stay available while there is a way to turn the TV on.
- All control entities (selects, numbers, switches) are `unavailable` unless the
  TV is ON.
- A diagnostic binary sensor, "IP Control", shows whether port 1516 answers with
  our token. In standby it is checked once a minute. This is the entity that
  tells Rodrigo, in the history graph, whether the TV drops off the network
  overnight (risk R1), and whether a `turn_on` can work right now.
- Everything becomes `unavailable` while the IP Control token is rejected and a
  reauthentication is pending.

Logging follows the quality scale: one `info` line when the TV stops answering
and one when it is back; a TV in standby is logged at `debug` only. The
coordinator raises `UpdateFailed` only for a genuine fault (five refusals in a
row, a malformed answer), never for standby. `UpdateFailedUnreachable`
([new in 2026.12](https://contributors.home-assistant.io/blog/2026/11/13/update-failed-unreachable/))
is not used for the same reason: it would make the media player unavailable
every night.

### 10.6 Power on and power off

**Power on** (`media_player.turn_on`, `remote.turn_on`):

1. If a power-on is already under way (TURNING_ON, started less than 30 s ago),
   do nothing.
2. Send IP Control `powerControl` with `powerOn`, at user priority. An answer of
   -32002, or a connection that drops during this one request, is not an error:
   a set in standby often answers that way and turns on anyway. Any other error
   ends the sequence.
3. Poll the power probe every second. On the Q70C the TV reports on after about
   6 seconds.
4. If the TV answers but still reads standby, repeat the same `powerOn` at +3 s
   and +10 s. It is idempotent, so repeating is safe.
5. When the TV reports on, apply a source that was selected in the meantime:
   send it, read the input back, and send it again while the TV reports another
   one, at most three times in ten seconds. While it starts, the TV opens
   Samsung Home and can drop the first request.
6. If 60 s pass, raise a translated error ("The TV did not turn on") and return
   to the state the probe reports. If port 1516 does not answer at all, the
   error says so and names the TV settings to check.

What the screen shows after `powerOn` is the TV's choice: Samsung Home on some
sets, the last input or app on others (item V19). We send no keys to change it.

A command that arrives while a power-on is under way waits for it, for up to 30
s. A command for a TV that is off, with no power-on under way, fails at once
([section 13.2](#132-errors)).

**Power off** (`turn_off`):

1. Send `powerControl` with `powerOff`. A refusal raises at once.
2. Read the power state for up to 5 s (the fork measured about 2.3 s on a 2023
   set). Three outcomes: confirmed off; clearly still on, which raises an error;
   no answer or an unclear answer, which counts as **off**.
3. Nothing else is sent. In particular no `KEY_POWER`: the fork found that a
   toggle key sent to a TV that was on its way to standby switched it back on in
   three of four attempts.

**Restart** (M3): `powerControl` with `reboot`; the entry keeps polling and
recovers by itself.

### 10.7 Pairing and tokens

| Credential                                | Obtained                                                                               | Stored       | Lost when                                                                                                                                                          |
| ----------------------------------------- | -------------------------------------------------------------------------------------- | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| IP Control token                          | `createAccessToken` and "Allow" on the TV, or an existing token typed in at setup (M1) | `entry.data` | The TV forgets it; the user removes the device on the TV; **another controller pairs** (on TVs that keep one token, V17); Home Assistant's MAC changes (to verify) |
| Certificate fingerprint, one per TLS port | read on the first connection of setup, before any token is sent                        | `entry.data` | The TV presents another certificate: a firmware update or a factory reset, perhaps (V21)                                                                           |
| Remote token                              | first connect on 8002, "Allow" on the TV (M2)                                          | `entry.data` | Same, or the client name changes                                                                                                                                   |
| Quick settings                            | none                                                                                   | nothing      | not applicable                                                                                                                                                     |

- Tokens live in the config entry, as in every Home Assistant integration; the
  file is `.storage/core.config_entries` on the user's disk. They are redacted
  in diagnostics and never logged.
- Some firmware hands back a new remote token on a connect. The entry is updated
  in place. There is no update listener, so this does not reload anything.
- The remote channel's client name is a constant. The TV ties the token to it.
- Pairing is only ever started by the user, in a flow. The integration never
  re-pairs on its own: two "Deny" answers may block the controller, and every
  call puts a prompt on the screen.
- **Pairing is treated as exclusive.** Until item V17 shows that the Q70C keeps
  several tokens, a new pairing is assumed to sign out whatever controlled the
  TV before: the integration in use today, a second Home Assistant, a control
  system, our own capture script. The pairing step says so before it asks the
  TV.
- **An existing token can be used instead.** The pairing step has an optional
  field for a token another controller already holds. It is checked with one
  read (`powerControl`, which shows no prompt) and stored like a new one. Two
  controllers then share one token and neither signs the other out; only one of
  them should be enabled at a time, because the TV takes one connection at a
  time. This is what makes testing and migration reversible
  ([section 18.7](#187-migration-from-the-fork),
  [Q17](#20-open-questions-for-rodrigo)).

### 10.8 Capabilities

What a TV supports is learned, per TV, per method, as one of three values:
unknown, supported, unsupported.

- "Supported" is recorded when the TV answers a read successfully.
- "Unsupported" is recorded only on -32001 ("Not supported model").
- -32601, -32000, -32002 and -32003 leave the value unknown: they depend on the
  TV's state. (The fork once switched absolute volume off for six hours because
  of a single -32601 during Ambient mode.)
- The map is stored together with the firmware version it was learned on, and
  cleared when `getDeviceInformation` reports a different firmware or when the
  TV is paired again.
- Optional entities (the expert settings) are created the first time their
  method is recorded as supported, and they then stay in the entity registry. No
  entity is created for something this TV never answered: the Q70C will not get
  a "peak brightness" entity that is unavailable forever.

### 10.9 Where each kind of data lives

| Data                                                                        | Where                        | Changed by                                                     | Reloads the entry      |
| --------------------------------------------------------------------------- | ---------------------------- | -------------------------------------------------------------- | ---------------------- |
| Host, device UUID (unique ID), MAC, tokens, certificate fingerprints, ports | `entry.data`                 | config, reauth and reconfigure flows; a refreshed remote token | only through the flows |
| User choices (which apps and inputs to show)                                | `entry.options`              | options flow (`OptionsFlowWithReload`)                         | yes                    |
| Capability map, app list, input list, app icons                             | `Store` (`smart_tv.<entry>`) | the runtime                                                    | no                     |
| Live state                                                                  | coordinator data             | polls and pushes                                               | no                     |

There is no update listener. Home Assistant made the combination of an update
listener with reloads from a flow an error in 2026.12
([blog post](https://contributors.home-assistant.io/blog/2026/05/07/config-entry-listener-together-with-reloading-methods/)),
and the fork's history shows why it is fragile: saving a learned port or token
used to reload its entry, which reopened the remote connection, which made some
TVs show the pairing prompt again. The `Store` is removed in
`async_remove_entry`.

### 10.10 Following the 2026 platform changes

The first version is written against Home Assistant 2026.12 and uses the current
forms from the start:

- `DeviceInfo` is built in one constructor call; it became a dataclass and
  setting keys afterwards is deprecated
  ([blog post](https://contributors.home-assistant.io/blog/2026/10/13/device-info-class/)).
- Every flow result passes `step_id`
  ([blog post](https://contributors.home-assistant.io/blog/2026/10/23/flow-results-require-step-id/)).
- `reauth_successful` and `reconfigure_successful` are central strings; we do
  not redefine them
  ([blog post](https://contributors.home-assistant.io/blog/2026/09/28/central-config-flow-abort-reasons/)).
- Schemas are written with Probatio, which replaced voluptuous in 2026.9
  ([blog post](https://contributors.home-assistant.io/blog/2026/09/30/probatio-validation-engine/)).
- Repair issues are linked to their config entry
  ([blog post](https://contributors.home-assistant.io/blog/2026/10/28/issue-registry-refresh/)).
- Platform constants are taken from the new enums
  ([blog post](https://contributors.home-assistant.io/blog/2026/12/18/platform-constants/)).
- Entities implement `async_entity_id_changed` where they subscribe to anything,
  to take part in in-place entity ID changes
  ([blog post](https://contributors.home-assistant.io/blog/2026/10/12/new-entity-lifecycle-hooks/)).

Custom-facing deprecations run for twelve months and are announced on that blog;
Renovate's monthly Home Assistant bump plus a nightly CI run is how we notice
them.

## 11. Config flow, options, reconfigure, reauthentication, discovery

Written to the
[config flow](https://contributors.home-assistant.io/core/integrations/config-flow/),
[reauthentication and reconfigure](https://contributors.home-assistant.io/core/integrations/reauth-reconfigure/)
and
[options flow](https://contributors.home-assistant.io/core/integrations/options-flow/)
documentation.

### 11.1 Setup (M1)

```text
user ──► (REST probe) ──► ip_control ──► (certificate read; pairing, up to 30 s, or token check) ──► entry created
              │                │
              │                └─ errors: tv_is_off, prompt_not_accepted, ip_remote_disabled, no_free_token, token_rejected
              └─ aborts: cannot_connect, not_supported, already_configured (address updated)
```

1. **`user`**: one field, the TV's address (IP or host name), and an optional
   name. Default name: what the TV calls itself (`device.name`, "TV" for
   Rodrigo's).
2. **REST probe** (no step of its own): read `/api/v2/` up to three times.
   Checks: it is a Samsung Tizen TV; the unique ID is set from the device UUID
   and `_abort_if_unique_id_configured(updates={host})` runs, so adding a TV
   that is already set up only refreshes its address. If the TV reports standby,
   the next step says "turn the TV on first".
3. **`ip_control`**: explains, in the user's language, the two TV settings (IP
   Remote, Power On with Mobile) with the menu path, that the TV must be on and
   showing an input or a channel (not Samsung Home), and that the answer on the
   TV must be "Allow". It also says what pairing may cost: on some TVs it signs
   out any other controller that was paired before. If another integration is
   set up for the same TV, the step names it. A collapsed section offers the
   alternative, a field for an existing access token. On submit the flow first
   reads and stores the certificate's fingerprint. With a token typed in, it
   checks the token with one read and shows no prompt on the TV; a rejected
   token is the error `token_rejected`. Otherwise it sends `createAccessToken`
   and shows a progress step while it waits. Outcomes:
   - Token received: read `getDeviceInformation` (model, firmware, serial),
     create the entry.
   - The port refuses the connection: error `ip_remote_disabled`, with the menu
     path again and the note that some models have no IP Control.
   - 30 s without an answer: error `prompt_not_accepted`; the user may try
     again. The step text warns that denying twice can block Home Assistant on
     the TV.
   - -32011: error `no_free_token`, with instructions to remove an old device in
     the TV's device list.
4. The Bronze rule `test-before-configure` is met by the probe and the pairing:
   an entry is only created for a TV that answered both.

From M2 the flow gains a second, optional pairing step for the remote channel,
and setup without IP Control becomes possible for TVs that lack it (remote and
state only, no power-on until Wake-on-LAN exists).

### 11.2 Options (M2)

M1 has no options, so it has no options flow. From M2:

- **Apps shown as sources**: a multi-select filled from the discovered app list.
- **Inputs shown as sources** (M4): a multi-select of the TV's inputs.

Both are typed selectors. There are no free-form dictionaries, no poll interval
and no transport choices. The flow is an `OptionsFlowWithReload`.

### 11.3 Reconfigure (M1, extended in M2)

`async_step_reconfigure` offers a menu:

- **Change the address.** Probes the new address, aborts with
  `unique_id_mismatch` if it is a different TV, then
  `async_update_reload_and_abort`.
- **Pair IP Control again** and, from M2, **pair the remote again**: the same
  pairing steps as setup, including the certificate read and the field for an
  existing token.

Home Assistant does not start a reauthentication while a reconfigure flow is
open (anjulahettige's integration documents this), so a token that turns out to
be rejected during a reconfigure is handled inside that flow, by going to the
pairing step.

### 11.4 Reauthentication (M1)

A rejected token (-32010, or -32700 with a token; from M2
`ms.channel.unauthorized`) does not take the whole entry down. The affected
client stops sending, the runtime calls `entry.async_start_reauth`, and the
`reauth_confirm` step names the credential that was rejected and runs the
matching pairing step. The state that can still be read (REST power state) keeps
updating. On success the entry is reloaded with the new token.

A certificate that no longer matches the stored fingerprint is handled the same
way, with a step of its own. `certificate_changed` shows the start and the end
of the old and the new fingerprint, says what usually causes a change (a
firmware update, a factory reset, or another device at this address) and asks
the user to confirm. After that the stored token is tried; if the TV rejects it,
the pairing step follows.

### 11.5 Discovery (M5)

- Manifest matchers as in core's integration: SSDP
  (`urn:samsung.com:device:RemoteControlReceiver:1`, `MainTVAgent2`), zeroconf
  (`_airplay._tcp.local.` with a Samsung manufacturer property), DHCP with
  `registered_devices` so that a changed address updates the entry
  ([network discovery](https://contributors.home-assistant.io/core/integrations/network-discovery/)).
- Every discovery step reads `/api/v2/`, sets the unique ID, updates the address
  of an existing entry, and otherwise asks for confirmation before going to the
  pairing step.
- The same SSDP listener tells the runtime when the TV announces itself
  ("alive"). The coordinator then probes at once instead of waiting for the next
  poll, as LocalThings does. The announcement is a hint and never a state: the
  probe decides.
- Two things to check when we get there (V14): whether the TV also advertises an
  SSDP device for its IP Control server, which would tell the flow that IP
  Remote is enabled; and how discovery behaves for an integration installed from
  the Marketplace, given that the announcement of the Marketplace says discovery
  is one of the things core integrations still get. The user will in any case
  also see core's "Samsung Smart TV" discovery for the same TV, which can be
  ignored.

### 11.6 Setup failures

`async_setup_entry` raises `ConfigEntryNotReady` when the TV's identity cannot
be confirmed, with a translated message
([setup failures](https://contributors.home-assistant.io/core/integrations/setup-failures/)).
A TV in standby is not a failure: REST answers in standby on the Q70C, and for a
TV that answers nothing the entry still loads from the stored identity and shows
`off`. Otherwise a restart of Home Assistant at night would leave the TV without
a `turn_on`.

## 12. Entities and naming

### 12.1 Rules

From the
[entity naming documentation](https://contributors.home-assistant.io/core/entities/naming/):

- `has_entity_name = True` on every entity.
- The main feature of the device has no name of its own (`name = None`) and
  takes the device's name. That is the media player and the remote.
- Every other entity is named through a `translation_key`, or left to its device
  class where the class name is the right name (the restart button).
- Names are in sentence case: "Picture mode", not "Picture Mode".
- The transport never appears in a name. There is one "Picture mode", not a
  "Picture mode (IP Control)".
- Unique IDs are `<device UUID>_<key>` and never change once released.
- Entity categories: `config` for settings, `diagnostic` for the connectivity
  sensor. Less common entities are disabled by default.

### 12.2 Rodrigo's convention and how Home Assistant 2026.12 builds entity IDs

The convention: entity names relative to the device, and the entity ID is the
slug of `<device> <entity>`.

Home Assistant builds the entity ID once, when the entity is first registered,
from name parts. Checked in the 2026.12.3 source
(`homeassistant/helpers/entity_registry.py`) and stated in the naming
documentation:

- The default parts are the area, the parent device, the device and the entity
  name. Which parts are used is a per-installation setting (`entity_id_parts` in
  the entity registry settings), not something an integration controls.
- The names come from the English translations, unless the server's language is
  one of those that get entity IDs in their own language. `pt-BR` is one of
  them, so on Rodrigo's server the IDs come from the Portuguese names.
- "Never rely on a specific entity ID in your integration" (naming
  documentation). We do not.

What this gives on Rodrigo's server, for a device named "TV" with no area at the
moment the entities are first created:

| Entity                    | Entity ID                      |
| ------------------------- | ------------------------------ |
| Media player              | `media_player.tv`              |
| Remote                    | `remote.tv`                    |
| Picture mode              | `select.tv_modo_de_imagem`     |
| Backlight                 | `number.tv_luz_de_fundo`       |
| Restart                   | `button.tv_reiniciar`          |
| IP Control (connectivity) | `binary_sensor.tv_controle_ip` |

Two cautions, both in the manual checklist:

- If the device already has an area when an entity is first created, and the
  installation still uses the default parts, the ID gets the area in front
  (`media_player.sala_tv`). Entities added by a later release (M3 selects, for
  instance) are created after the device has an area. Rodrigo's installation
  either already has `entity_id_parts` set to device and entity, or the IDs need
  a look after each upgrade that adds entities
  ([Q9](#20-open-questions-for-rodrigo)).
- While the fork is still installed it owns `media_player.tv` and `remote.tv`,
  and ours would be created as `media_player.tv_2`. The migration order is in
  [section 18.7](#187-migration-from-the-fork).

### 12.3 Entity list

Names in both languages. The Portuguese follows the TV's own menus.

| Key                       | Platform        | English name            | Portuguese (pt-BR) name         | Default  | Category   | From | Notes                                                             |
| ------------------------- | --------------- | ----------------------- | ------------------------------- | -------- | ---------- | ---- | ----------------------------------------------------------------- |
| (main)                    | `media_player`  | (device name)           | (device name)                   | enabled  |            | M1   | Device class `tv`.                                                |
| (main)                    | `remote`        | (device name)           | (device name)                   | enabled  |            | M1   |                                                                   |
| `ip_control`              | `binary_sensor` | IP Control              | Controle IP                     | enabled  | diagnostic | M1   | Device class `connectivity`.                                      |
| `picture_mode`            | `select`        | Picture mode            | Modo de imagem                  | enabled  | config     | M3   | Options translated: Dynamic / Dinâmico, Movie / Filme, and so on. |
| `backlight`               | `number`        | Backlight               | Luz de fundo                    | enabled  | config     | M3   | 0 to 50.                                                          |
| `contrast`                | `number`        | Contrast                | Contraste                       | disabled | config     | M3   |                                                                   |
| `brightness`              | `number`        | Brightness              | Brilho                          | disabled | config     | M3   |                                                                   |
| `sharpness`               | `number`        | Sharpness               | Nitidez                         | disabled | config     | M3   |                                                                   |
| `color`                   | `number`        | Color                   | Cor                             | disabled | config     | M3   |                                                                   |
| `tint`                    | `number`        | Tint                    | Matiz                           | disabled | config     | M3   |                                                                   |
| `color_tone`              | `select`        | Color tone              | Tom de cor                      | disabled | config     | M3   |                                                                   |
| `sound_output`            | `select`        | Sound output            | Saída de som                    | enabled  | config     | M3   | TV speaker or external.                                           |
| `picture_clarity`         | `select`        | Picture clarity         | Clareza de imagem               | disabled | config     | M3   | Samsung's menu name for Auto Motion Plus. Only if the TV answers. |
| `contrast_enhancer`       | `select`        | Contrast enhancer       | Otimizador de contraste         | disabled | config     | M3   | Only if the TV answers.                                           |
| `apply_picture_settings`  | `select`        | Apply picture settings  | Aplicar configurações de imagem | disabled | config     | M3   | Only if the TV answers.                                           |
| `peak_brightness`         | `select`        | Peak brightness         | Brilho de pico                  | disabled | config     | M3   | Not expected on the Q70C.                                         |
| `hdr_tone_mapping`        | `select`        | HDR tone mapping        | Mapeamento de tons HDR          | disabled | config     | M3   | Not expected on the Q70C.                                         |
| `auto_hdr_remastering`    | `switch`        | Auto HDR remastering    | Remasterização HDR automática   | disabled | config     | M3   | Not expected on the Q70C.                                         |
| `brightness_optimization` | `switch`        | Brightness optimization | Otimização de brilho            | disabled | config     | M3   | Only if the TV answers.                                           |
| `motion_lighting`         | `switch`        | Motion lighting         | Iluminação por movimento        | disabled | config     | M3   | Only if the TV answers.                                           |
| `auto_power_saving`       | `switch`        | Auto power saving       | Economia de energia automática  | disabled | config     | M3   | Only if the TV answers.                                           |
| `energy_saving`           | `switch`        | Energy saving solution  | Solução de economia de energia  | disabled | config     | M3   | Only if the TV answers.                                           |
| (device class)            | `button`        | Restart                 | Reiniciar                       | enabled  | config     | M3   | Device class `restart`; the name comes from the class.            |
| `game_mode`               | `select`        | Game mode               | Modo Jogo                       | enabled  | config     | M4   | Quick settings.                                                   |

Deliberately **not** entities: sound mode (it is the media player's
`sound_mode`), source (the media player's `source`), a power switch, sensors
that repeat the media player's volume, mute, input or picture mode.

### 12.4 The media player

| Feature                                                 | From   | How                                                                                                                                                                                                                                    |
| ------------------------------------------------------- | ------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `TURN_ON`, `TURN_OFF`                                   | M1     | [Section 10.6](#106-power-on-and-power-off).                                                                                                                                                                                           |
| `VOLUME_SET`, `VOLUME_STEP`, `VOLUME_MUTE`              | M1     | IP Control. `VOLUME_SET` is removed while the current sound output refuses absolute volume, or reports the volume pinned at 0.                                                                                                         |
| `SELECT_SOURCE`                                         | M1     | Inputs in M1 (TV, HDMI 1 to 4), apps from M2, the TV's own input names from M4. In M1 the source is the input the TV reports, which stays on the HDMI input underneath while an app is on screen; the running app replaces it from M2. |
| `PLAY`, `PAUSE`, `STOP`, `NEXT_TRACK`, `PREVIOUS_TRACK` | M2     | Remote keys. The state stays `on`: the TV reports no playback state.                                                                                                                                                                   |
| `PLAY_MEDIA`                                            | M2     | `media_content_type: app`.                                                                                                                                                                                                             |
| `SELECT_SOUND_MODE`                                     | M3, M4 | IP Control where supported, quick settings otherwise.                                                                                                                                                                                  |
| App name and icon                                       | M2, M4 | `app_name` from M2; the icon through the media image proxy from M4.                                                                                                                                                                    |

State: `on` or `off`. `MediaPlayerState.STANDBY` is deprecated
([media player entity](https://contributors.home-assistant.io/core/entities/media-player/)),
and we invent no `playing`.

### 12.5 The remote

- `turn_on` and `turn_off`: the same sequences as the media player.
- `send_command`: a list of commands with `num_repeats`, `delay_secs` and
  `hold_secs`
  ([remote entity](https://contributors.home-assistant.io/core/entities/remote/)).
- Command names: the `KEY_*` codes users know from core's documentation. In M1
  the keys that IP Control can send are accepted under both names (`KEY_ENTER`
  and `enter`); an unknown or unsupported key raises a translated
  `ServiceValidationError` that lists what is supported. From M2 every `KEY_*`
  code goes over the remote channel, and `hold_secs` works.

### 12.6 Translations

- Custom integrations ship finished files in `translations/`; there is no
  `strings.json` and no Lokalise, and `[%key:...%]` references do not work, so
  every string is written out
  ([Marketplace integration guide](https://contributors.home-assistant.io/marketplace/guides/integrations/)).
- `en.json` and `pt-BR.json` are both complete in every pull request that adds a
  string. A test compares their key sets and placeholders, and checks that every
  `translation_key` an entity uses has a name.
- Sections used: `config`, `options`, `entity`, `exceptions`, `issues`,
  `services`, `selector`.
- Portuguese wording is reviewed by Rodrigo against the TV's menus on the first
  pull request that adds each term.

## 13. Actions (services)

### 13.1 Standard actions only, through M5

The fork registers 31 actions of its own (4 general, 27 for Frame art). We
register **none** in M1 to M5. Everything Rodrigo's TV needs is a standard
entity action, which is also what voice assistants, dashboards and blueprints
already understand:

| Action                                                                                                                  | Entity       | From   |
| ----------------------------------------------------------------------------------------------------------------------- | ------------ | ------ |
| `media_player.turn_on`, `turn_off`, `toggle`                                                                            | media player | M1     |
| `media_player.volume_set`, `volume_up`, `volume_down`, `volume_mute`                                                    | media player | M1     |
| `media_player.select_source`                                                                                            | media player | M1     |
| `remote.turn_on`, `turn_off`, `send_command`                                                                            | remote       | M1     |
| `media_player.play_media` (apps), `media_play`, `media_pause`, `media_stop`, `media_next_track`, `media_previous_track` | media player | M2     |
| `media_player.select_sound_mode`                                                                                        | media player | M3, M4 |
| `select.select_option`, `number.set_value`, `switch.turn_on`, `switch.turn_off`, `button.press`                         | settings     | M3, M4 |

### 13.2 Errors

From the
[actions documentation](https://contributors.home-assistant.io/core/integrations/actions/):
"Errors are always exceptions, never error codes in the response."

- `ServiceValidationError` for what the caller got wrong: an unknown key, a
  source that does not exist, a value outside the range.
- `HomeAssistantError` for what the TV refused or did not do: the TV is off, the
  TV refused the setting in its current picture mode, the TV did not turn on,
  the TV is waiting for OK on its screen.
- Every message has a `translation_key` in the `exceptions` section, in both
  languages, with placeholders for the names involved. No message is built in
  Python.
- A command to a TV that is off fails immediately with "The TV is off", except
  `turn_on`, and `select_source`, which turns the TV on first. Nothing is sent
  to the TV in that case: in standby it answers "ok" to an absolute volume and
  does not apply it, and reporting success would be wrong. While a power-on is
  under way the command waits for it instead, for up to 30 s.

### 13.3 Custom actions, later

Candidates, each only when someone needs it:

- `smart_tv.send_text`: type text into a focused Tizen text field.
- `smart_tv.open_url`: open the TV's browser at a URL (IP Control).

Rules for when they come: registered in `async_setup` from `services.py` (Bronze
rule `action-setup`); targeted at the entity, through
`service.async_register_platform_entity_service`, never an `entity_id` data
field; names and descriptions only in the translation files; described in the
README.

## 14. Diagnostics and repairs

### 14.1 Diagnostics (M1)

`async_get_config_entry_diagnostics`
([diagnostics documentation](https://contributors.home-assistant.io/core/integrations/diagnostics/))
returns:

- The config entry (data and options) and the integration version.
- The last REST `/api/v2/` answer.
- The last `getDeviceInformation`, `getTVStates` and, when read,
  `getVideoStates` answers.
- The capability map: per IP Control method, the recorded value, the last error
  code and when it was seen.
- Per channel (REST, IP Control, later remote and quick settings): port, state,
  when it last answered, the last error by type name, counters for requests,
  merged reads, timeouts and circuit-breaker openings.
- The power state machine's current state and its last ten transitions with
  times, each marked as commanded, confirmed by a second probe, or timed out.
- Other integrations set up for the same TV: for each config entry of another
  domain that points at the same address, MAC or device identifier, the domain
  and whether it is enabled. Nothing else about them. (SamStream's idea; it
  turns "who else is talking to this TV?" from a guess into a line in the file.)
- Whether the certificate matches the stored fingerprint. The fingerprint itself
  is redacted.

Redaction is by `async_redact_data` with one list that covers the tokens, the
certificate fingerprints, the device UUID in all three spellings (`id`, `duid`,
`udn`), MAC addresses, the serial number, the host address, and the developer
address the REST answer contains. A snapshot test renders the diagnostics for a
fake TV, and a second test asserts that none of the fake TV's secret values
appears anywhere in the output. That second test exists because the fork shipped
a version whose diagnostics contained the IP Control token in clear text. Home
Assistant 2027.1 adds `ISSUE_KEYS_TO_REDACT` for pre-filled issue reports
([blog post](https://contributors.home-assistant.io/blog/2026/12/04/diagnostics-issues-to-redact/));
we adopt it when our minimum version reaches it.

### 14.2 Repairs (M5)

Issues are created with the config entry's ID, so they disappear with the entry,
and they are removed as soon as the condition clears
([repairs documentation](https://contributors.home-assistant.io/core/integrations/repairs/)).

| Issue                | Raised when                                                                                                                | Fixable | Text tells the user                                                                                                      |
| -------------------- | -------------------------------------------------------------------------------------------------------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------ |
| `ip_remote_disabled` | The TV is on (REST says so) and port 1516 has refused connections for ten minutes                                          | no      | Where to enable IP Remote and Power On with Mobile.                                                                      |
| `sleeps_too_deep`    | Three times in a row, the TV stopped answering on 1516 within an hour of entering standby (only if risk R1 turns out real) | no      | That Home Assistant cannot turn this TV on from deep standby, and what was tried.                                        |
| `pairing_contested`  | The token was rejected again within a day of a successful pairing, and another integration is set up for the same TV       | no      | Which integration it is, that this TV keeps one pairing, and the two ways out: disable one, or give both the same token. |
| `unknown_capability` | The TV reported a value or a setting the integration has no name for                                                       | no      | That nothing is broken, and how to send the diagnostics file so the value can be added.                                  |

A rejected token is not a repair issue; it is a reauthentication, and so is a
changed certificate. A persistent notification is never used.

## 15. Testing strategy

### 15.1 Tools

- **`pytest-homeassistant`**, the official test package, at the same version as
  Home Assistant (2026.12.3). The brief names
  `pytest-homeassistant-custom-component`; the
  [Marketplace testing guide](https://contributors.home-assistant.io/marketplace/guides/testing/)
  now documents the official package, says not to install both, and the Kanso
  Labs precedent already uses it. The community package's last release is
  0.13.375 from 2026-10-25 and pins Home Assistant 2026.10
  ([Q6](#20-open-questions-for-rodrigo)).
- It brings `pytest`, `pytest-asyncio`, `syrupy` snapshots, `freezegun` and the
  `hass` fixtures. We add `pytest-cov`.

### 15.2 The fake TV

One scripted model of a TV, `tests/fakes/fake_tv.py`, used by every test:

- State: power (on, standby, unreachable), volume, mute, input, picture mode,
  sound output, installed apps, the set of supported IP Control methods, tokens
  it accepts.
- Behaviour switches for the quirks in section 9: answer -32002 once; go silent
  for N seconds; reach standby 2.3 s after `powerOff`; report standby for 6 s
  after `powerOn`; reject the token with -32010 or with a flat "Parse error";
  refuse absolute volume while the output is external; **fail the test if two IP
  Control requests overlap**, which is how the client's one-at-a-time rule is
  enforced.
- Switches for what the survey of other integrations reported
  ([section 6.3](#63-facts-that-more-than-one-project-reports)): keep a single
  token, so that a second `createAccessToken` invalidates the first; answer
  `powerOn` with -32002, or drop that connection, and turn on anyway; return the
  `id` as a string; answer HTTP 400 when a JSON header is missing; report
  changed volume, mute and speaker in standby, and answer "ok" to a volume set
  there without applying it; read "on" over REST for a few seconds in standby
  while IP Control reads off; keep reporting the HDMI input while an app is on
  screen.
- Adapters connect it to the transport boundary without real sockets: HTTP and
  HTTPS requests through the package's `aioclient_mock`, WebSockets through a
  scripted fake connection injected into the client. Tests therefore run with
  networking disabled, as Home Assistant's test plugin requires.
- Time is driven with the `freezer` fixture and `async_fire_time_changed`. No
  test sleeps.
- Certificate pinning cannot be tested through a mocked session, because the
  check happens inside aiohttp's connector. One module of the `samsung/` tests
  therefore runs the client against a TLS server on the loopback address, with a
  certificate made at test time, and asserts that a wrong certificate stops the
  request before the token is written. Every other test asserts only that the
  stored fingerprint is passed with each request.

### 15.3 Fixtures from captures

- `scripts/capture.py` is our own tool, written from the protocol document. In
  read-only mode it stores the REST answer and every IP Control read; in
  supervised mode it also runs the write probes of the verification list, one at
  a time, each confirmed at the keyboard.
- It pairs only when started with an explicit option. Otherwise it takes a token
  from a file outside the repository or from an environment variable, so that it
  can use the token the integration in use already holds (item V17).
- It has a guided power capture, after SamStream's: it asks for the TV to be
  switched off and on and records, once a second and without sending a command,
  the REST answer, which ports answer and, with a token, the IP Control power
  read. Left running overnight it is the measurement for items V1 and V22.
- It records the certificate fingerprint of each TLS port in a local state file
  and writes into the capture only whether it changed since the last run (item
  V21).
- It sanitizes at the source: UUID, MAC, serial number, token and addresses are
  replaced by fixed fake values before anything is written to disk.
- Output goes to `tests/fixtures/q70c/` as JSON, one file per answer, with the
  capture date, the TV's state (home screen, HDMI, app, HDR, standby) and the
  firmware version in the file.
- The fake TV is loaded from those files, so the tests run against what the real
  TV said.
- For models we do not own: small hand-written fixtures for single documented
  facts, with the source cited in the test. Never the fork's files.

### 15.4 What is tested

| Layer                    | Tests                                                                                                                                                                                                                                                                                                                                                                      |
| ------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `samsung/` clients       | Request shapes and headers; every error code and both error shapes; the `id` check and the size limit; the queue (priority, no overlap, merged reads, no merged writes); circuit breaker timings; timeouts; the fingerprint on every request, and no token written to a wrong certificate; token never in logs or errors.                                                  |
| Power                    | Every transition of the state machine; power-on with late standby answers and repeats, and with -32002 or a dropped connection as the answer; the repeat guard; a source chosen during power-on; the second probe for a change we did not cause, including a false "on" in standby; power-off with each of the three outcomes; no command ever sent in the "unknown" case. |
| Coordinator              | Pending values confirmed, corrected and expired; one confirming read for a burst of commands; a test that sends keys for longer than a poll interval and asserts that the poll still ran; the same with pushes; reads held back during keys, and never for longer than one interval.                                                                                       |
| Config flow              | Every step, error and abort, to 100% (Bronze rule `config-flow-test-coverage`): already configured with a new address, TV off, prompt not accepted, port refused, no free token, an existing token accepted and rejected, another integration named, reauth, a changed certificate, reconfigure.                                                                           |
| Setup and unload         | Entry loads with the TV on, in standby and unreachable; unload closes every connection and task; removal deletes the `Store`.                                                                                                                                                                                                                                              |
| Entities                 | Snapshot of states and registry entries per platform (`snapshot_platform`); each action against the fake TV, including the refusals; availability rules; commands refused while the TV is off, with nothing sent; commands that wait for a power-on.                                                                                                                       |
| Diagnostics              | Snapshot, and the no-secret assertion.                                                                                                                                                                                                                                                                                                                                     |
| Translations             | `en.json` and `pt-BR.json` have the same keys and placeholders; every `translation_key` used in code exists; every exception key exists.                                                                                                                                                                                                                                   |
| Capabilities and storage | The three-state rules; reset on firmware change; `Store` migrations.                                                                                                                                                                                                                                                                                                       |
| The repository           | A publication test, after anjulahettige's: no private address, MAC address, e-mail address, home path or token-shaped string in any tracked file; fixtures hold only the sanitizer's fake values; workflow actions are pinned.                                                                                                                                             |
| A real TV, on request    | A few read-only tests that run only when an address and a token file are given in the environment (after `pysamsungtv`). Never in CI, never a write. They let a contributor with another model check the client in a minute.                                                                                                                                               |

Rules: tests go through Home Assistant's public interfaces (set up the entry,
call the action, read the state), one test module per integration module
([testing documentation](https://contributors.home-assistant.io/core/development/tests/));
no test reads source text; coverage is measured with branches and CI fails below
95% (Silver rule `test-coverage`).

**Three kinds of evidence, named the same way everywhere** (fixtures,
`docs/protocol.md`, the manual checklist), after anjulahettige's compatibility
table: **accepted** means the TV answered "ok"; **read back** means a later read
showed the new state; **seen** means somebody saw it on the screen. A command
that was only accepted is not known to work.

### 15.5 Live verification list for the Q70C

To be run once, supervised, with Rodrigo's permission
([Q4](#20-open-questions-for-rodrigo)), with `scripts/capture.py`. The results
go into `docs/protocol.md` and the fixtures.

**The order matters.** The read-only half of V17 comes first: it decides how
every later item can talk to the TV without signing out the integration in use.
V1 comes next: it decides whether the main promise holds. Nothing pairs with the
TV before both are done and Rodrigo has answered
[Q17](#20-open-questions-for-rodrigo).

**Items that change a setting follow one procedure,** taken from bonzanni's
contributor rules: read and record the original value, make the smallest
reversible change, read it back, restore the original, read again.

| #   | Question                                                                                                                                                                                                                                                                                                                  | Needed for |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------- |
| V1  | Does port 1516 still answer, and does `powerOn` still work, after 1 minute, 10 minutes, 1 hour and a night in standby? Tested twice: with nothing polling the TV (the current integration disabled), and with a poll every minute. Measured with the capture script's guided power capture.                               | M1         |
| V2  | What does REST `PowerState` read in standby and during the two transitions, and how fast does REST answer in standby?                                                                                                                                                                                                     | M1         |
| V3  | Pairing, done once, after V17: the prompt and the name it shows, how long it stays, whether the token survives a TV restart and a Home Assistant restart, and what the TV's "Access Notification" setting changes. Not tested on purpose: Deny, and filling the token list.                                               | M1         |
| V4  | The exact fields and values of `getTVStates`, `getVideoStates` and `getDeviceInformation` on the home screen, on HDMI, in an app, with HDR content, and in standby.                                                                                                                                                       | M1         |
| V5  | Which error code each unavailable setting returns (sound mode, game mode, peak brightness, auto HDR remastering), and the raw value HDR tone mapping reads.                                                                                                                                                               | M3         |
| V6  | Timings: `powerOff` to standby; `powerOn` to `PowerState: on`; `powerOn` to the first good `getTVStates`.                                                                                                                                                                                                                 | M1         |
| V7  | Volume and mute: range, echo of the applied value, behaviour with an external sound output if one exists.                                                                                                                                                                                                                 | M1         |
| V8  | `inputSourceControl`: accepted names, and what happens for an input with nothing connected.                                                                                                                                                                                                                               | M1         |
| V9  | `remoteKeyControl`: which key names work, and how long one key takes.                                                                                                                                                                                                                                                     | M1         |
| V10 | Whether the server accepts a second request on a kept-alive connection. Overlapping connections are not provoked on purpose.                                                                                                                                                                                              | M1         |
| V11 | TLS on 1516 and 8002 with Home Assistant's default ciphers.                                                                                                                                                                                                                                                               | M1, M2     |
| V12 | Before any second pairing: does REST answer an application's status, and does `visible` follow a launch? What input does `getTVStates` report while an app or Samsung Home is on screen? Then the remote channel: the prompt for a new client name, the token, the TV's pings, `ed.installedApp.get`, each launch method. | M2         |
| V13 | Quick settings channel: does it connect without a token; which layers exist (sound mode, game mode); do writes for those two apply; do pushes arrive.                                                                                                                                                                     | M4         |
| V14 | What the TV advertises over SSDP and zeroconf, and its DHCP host name.                                                                                                                                                                                                                                                    | M5         |
| V15 | That the MAC address in the REST answer is the one under Settings > Support > About this TV for the wired interface.                                                                                                                                                                                                      | M1         |
| V16 | Optional: standby power draw with and without the one-minute poll, if a metering plug is at hand.                                                                                                                                                                                                                         | M1         |
| V17 | Is the pairing exclusive? First, read-only: does the token that the integration in use holds work from the capture machine (one `powerControl` read)? That also tells whether a token is tied to the controller's MAC address. Then, once and supervised: after a new pairing, does the old token still work?             | M0, M1     |
| V18 | What does the TV answer to `powerOn` in standby (ok, -32002, a dropped connection), and how long do REST and IP Control each take to read "on" afterwards?                                                                                                                                                                | M1         |
| V19 | What is on screen after `powerOn`: Samsung Home, or the last input or app? The same after the power button of Samsung's remote, for comparison.                                                                                                                                                                           | M1         |
| V20 | With the TV's own speakers selected, do the sound mode read and write work? With the external output, what volume does the TV report, and which code refuses an absolute volume?                                                                                                                                          | M1, M3     |
| V21 | The certificate on ports 1516 and 8002: its subject and validity, and whether the fingerprint is the same after a TV restart, after a night in standby and, when one arrives, after a firmware update.                                                                                                                    | M1         |
| V22 | During the night of V1: does REST or IP Control ever read "on" while the screen is off, and for how long?                                                                                                                                                                                                                 | M1         |

### 15.6 Manual test checklist on the real TV

Run before each release that changes the layer concerned. It lives in
`docs/manual-test-checklist.md` from M1 and each item names its expected result.

**Before starting**

- [ ] IP Remote enabled and Power On with Mobile on, in the TV's expert network
      settings.
- [ ] The other integration's entry for this TV is disabled (two controllers
      polling port 1516 reset each other's connections).
- [ ] It is known whether this TV keeps one token (item V17), and therefore
      whether pairing here signs the other integration out.

Each item is ticked with the kind of evidence it rests on: read back, or seen on
the screen ([section 15.4](#154-what-is-tested)).

**Setup (M1)**

- [ ] Adding the TV with a wrong address aborts with "cannot connect".
- [ ] Adding the TV while it is in standby asks to turn it on first.
- [ ] The prompt appears on the TV; "Allow" creates the entry; the device shows
      model, model ID, firmware and MAC.
- [ ] Setup with an existing token: no prompt appears, and the entry is created.
- [ ] Setup with a wrong token shows "token rejected" and no prompt.
- [ ] Letting the prompt time out shows the error and allows a retry.
- [ ] Adding the same TV again aborts with "already configured".
- [ ] The entity IDs are `media_player.tv` and `remote.tv`.

**Power (M1)**

- [ ] `turn_off`: the state is `off` within 5 s and stays off.
- [ ] `turn_on` after 30 s, 10 minutes, 1 hour, overnight: the state is `on`
      within 15 s each time.
- [ ] `turn_on` twice in a row: the TV stays on.
- [ ] `turn_on` followed at once by `select_source` HDMI 2: the TV comes up on
      HDMI 2.
- [ ] Turned off and on with Samsung's remote: Home Assistant follows within 12
      s each way.
- [ ] A night in standby: the history of the media player shows no "on".
- [ ] `volume_set` while the TV is turning on: it is applied once the TV is up.
- [ ] Unplugged for five minutes: state `off`, "IP Control" sensor off, one log
      line; plugged in again: recovers without a reload.
- [ ] Home Assistant restarted with the TV in standby: entities come back as
      `off`, `turn_on` works.
- [ ] The "Luzes da TV" automations fire on both transitions.

**Volume and inputs (M1)**

- [ ] Volume set to 10 and to 25: the TV shows the same number.
- [ ] Volume changed with Samsung's remote appears within 10 s.
- [ ] Mute on and off.
- [ ] Each connected input can be selected; `source` follows a change made with
      Samsung's remote.
- [ ] Any command while the TV is off fails with "The TV is off" in Portuguese.

**Remote (M1, then M2)**

- [ ] `remote.send_command` with Home, arrows, Enter, Return.
- [ ] `num_repeats` 3 with `delay_secs` 0.5.
- [ ] An unknown key gives a readable error that lists the supported keys.
- [ ] M2: a `KEY_*` code outside the IP Control set; `hold_secs` 2 on an arrow.

**Reauthentication and reconfigure (M1)**

- [ ] Home Assistant removed from the TV's device list: a reauthentication
      appears within a minute, the media player is unavailable, pairing again
      restores everything without touching the entity IDs.
- [ ] Reconfigure with the same address succeeds; with another device's address
      it aborts.
- [ ] With a wrong fingerprint put into the entry by hand on a test instance:
      nothing is sent to the TV, and the flow asks to confirm the certificate.

**Diagnostics (M1)**

- [ ] The downloaded file contains no token, UUID, MAC, serial number,
      fingerprint or address.
- [ ] With the other integration's entry present, the file names its domain.

**Apps (M2)**

- [ ] The app list matches the TV; the selected apps appear as sources.
- [ ] Launching Netflix and YouTube works; `app_name` follows; leaving the app
      with Samsung's remote clears it.

**Picture and sound (M3)**

- [ ] Each picture mode can be selected; a mode changed with Samsung's remote
      appears within 10 s; the same during HDR playback.
- [ ] Backlight to 10 and to 40; after a picture mode change the number shows
      that mode's own value within 10 s.
- [ ] No entity exists for peak brightness, auto HDR remastering or HDR tone
      mapping if the TV never answered them.
- [ ] Restart: the TV restarts and every entity recovers.

**Quick settings (M4)**

- [ ] Inputs carry the TV's own names; an unplugged input disappears.
- [ ] Sound mode and game mode change on the TV; a change with Samsung's remote
      appears within 2 s.
- [ ] App icons show in the media player card.

**Translations (every release)**

- [ ] With the profile in Portuguese, no English text appears in the flow, the
      entities, the errors or the repairs; with the profile in English, no
      Portuguese.

## 16. Repository layout, tooling, CI and releases

The repository is
[`kanso-labs/home-assistant-smart-tv`](https://github.com/kanso-labs/home-assistant-smart-tv),
a public repository of the `kanso-labs` organization. Everything here follows
three things the organization already has, unless a difference is stated:

- its
  [conventions](https://github.com/kanso-labs/.github/blob/main/CONVENTIONS.md)
  and its engineering pages on
  [commits and releases](https://docs.kansolabs.org/engineering/commits-and-releases),
  [Renovate](https://docs.kansolabs.org/engineering/renovate) and
  [project tracking](https://docs.kansolabs.org/engineering/project-tracking);
- its shared workflows and actions in
  [kanso-labs/actions](https://github.com/kanso-labs/actions#readme), at v4.9.1;
- its one existing Home Assistant integration,
  [kanso-labs/home-assistant-robot-vacuum-map](https://github.com/kanso-labs/home-assistant-robot-vacuum-map)
  at v0.14.1, called "the precedent" below, whose
  [`AGENTS.md`](https://github.com/kanso-labs/home-assistant-robot-vacuum-map/blob/main/AGENTS.md)
  records why each of its choices was made.

The differences from the precedent are three, all additions: mypy and pre-commit
(the brief asks for both; the precedent has neither), and `ruff format` (the
precedent only lints its Python, because it tracks an upstream's formatting; we
have no upstream).

### 16.1 Layout

```text
.
├── .github/
│   ├── dependabot.yaml            security updates only
│   ├── renovate.json              extends the organization's preset
│   └── workflows/
│       ├── add-to-project.yaml
│       ├── dependabot-auto-merge.yaml
│       ├── lint.yaml
│       ├── release-please.yaml
│       ├── renovate-command.yaml
│       └── test.yaml
├── .gitattributes                 * text=auto eol=lf
├── .gitignore
├── .pre-commit-config.yaml
├── .prettierignore                CHANGELOG.md, LICENSE.md, snapshots, fixtures
├── .prettierrc
├── .release-please-manifest.json
├── .tool-versions                 python, uv (mise)
├── AGENTS.md                      commands, conventions, the clean-room rule, the working rules
├── CLAUDE.md                      pointer to AGENTS.md
├── CHANGELOG.md                   written by release-please
├── LICENSE.md                     the organization's MIT text
├── README.md
├── custom_components/smart_tv/    section 10.2
├── docs/
│   ├── plan.md                    this file
│   ├── plan.pt-BR.md              this plan in Portuguese, kept in sync
│   ├── protocol.md                protocol facts from our own captures (M0)
│   ├── limitations.md             measured limits of TVs and firmware, dated (M1)
│   └── manual-test-checklist.md   section 15.6 (M1)
├── hacs.json
├── pyproject.toml
├── release-please-config.json
├── scripts/capture.py
├── tests/
│   ├── conftest.py
│   ├── fakes/
│   ├── fixtures/q70c/
│   ├── samsung/                   client tests, no Home Assistant
│   ├── snapshots/
│   ├── test_publication.py        no private data in any tracked file (M0)
│   └── test_*.py                  one per integration module
└── uv.lock
```

Deliberately absent: a contributing guide, a security policy, a support page, a
code of conduct, issue templates and a pull request template. GitHub serves the
organization's copies from
[`kanso-labs/.github`](https://github.com/kanso-labs/.github#readme) to every
repository that carries none, and a local copy replaces the organization's file
whole, with no merging
([GitHub documentation](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file)).
There is no `CODEOWNERS` file either: the precedent has none and the
organization has no teams.

`AGENTS.md` restates the organization's shared conventions under the heading
"Shared with the other kanso-labs repositories", as every repository does, and
lists where this one departs from them: `manifest.json` keeps `domain` and
`name` first because hassfest requires it, and `deps` commits release nothing
here ([16.5](#165-releases-and-versions)).

It also carries the working rules of this repository. The first is the
clean-room rule of [section 4](#4-licensing-and-clean-room-rules). The other
three come from the survey, mostly from bonzanni's contributor rules
([section 6.2](#62-the-ideas-and-where-they-land-in-this-plan)):

1. **Measure before fixing a contract.** A behaviour of the TV is written into
   code only after it has been captured on a live TV. What the fork, another
   project, Samsung's documents or another model say is a hypothesis until then,
   and code written from a hypothesis says so in a comment and in
   `docs/protocol.md`.
2. **Probe a setting safely.** Record the original value, make the smallest
   reversible change, read it back, restore the original, read again.
3. **No pairing without a person.** No script, test or agent calls
   `createAccessToken` unless the TV's owner asked for it in that session: it
   puts a prompt on the screen and may sign another controller out.

And one note about the development machine: it runs under WSL2, whose network
may not pass limited broadcasts, so a Wake-on-LAN or SSDP test from it proves
nothing until the same test has been run from the Home Assistant host.

### 16.2 Tools and pinned versions

Versions looked up on 2026-12-22. All are pinned exactly and kept current by
Renovate.

| Tool                             | Version                                           | Use                                                                                                                 |
| -------------------------------- | ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| Python                           | 3.14 (latest patch; 3.14.11 today)                | Home Assistant 2026.12 requires 3.14.2 or newer. Minor and major updates disabled in Renovate, as in the precedent. |
| mise                             | `.tool-versions`                                  | Installs Python and uv locally and in CI (`jdx/mise-action@v5.6.2`).                                                |
| [uv](https://docs.astral.sh/uv/) | 0.14.0                                            | Dependency groups, lock file. `package = false`: the repository is not a Python package.                            |
| Home Assistant                   | 2026.12.3                                         | In the `test` and `typing` groups.                                                                                  |
| pytest-homeassistant             | 2026.12.3                                         | Same number as Home Assistant, by design.                                                                           |
| pytest-cov                       | 7.1.0                                             | Coverage, with branches.                                                                                            |
| ruff                             | 0.17.8                                            | Lint and format, `target-version = "py314"`, line length 120 as in the precedent.                                   |
| mypy                             | 2.5.0                                             | `strict = true` for `custom_components/`; the Platinum rule `strict-typing`.                                        |
| pre-commit                       | 4.7.0                                             | Local hooks only ([16.3](#163-pre-commit)).                                                                         |
| Prettier                         | 3.10.3                                            | YAML, JSON and Markdown, with the precedent's `.prettierrc`.                                                        |
| hassfest                         | image `ghcr.io/home-assistant/hassfest:2026.12.3` | Manifest, translations and services validation.                                                                     |
| HACS validation                  | image `ghcr.io/hacs/action:2.0.5`                 | Repository validation for the Marketplace.                                                                          |

`pyproject.toml` holds tooling only, with `version = "0.0.0"` because uv needs
one: dependency groups `lint` (ruff), `typing` (mypy, Home Assistant) and `test`
(Home Assistant, pytest-homeassistant, pytest-cov); the pytest options from the
Marketplace testing guide (`asyncio_mode = "auto"`,
`asyncio_default_fixture_loop_scope = "function"`, `addopts = "-p no:respx"`,
`pythonpath = ["."]`, `testpaths = ["tests"]`); coverage with `branch = true`
and the integration as source.

`.github/renovate.json` extends `config:recommended` and then
`local>kanso-labs/.github:renovate-config`, in that order, and adds what the
precedent's has: one "Home Assistant" group for the hassfest image,
`homeassistant` and `pytest-homeassistant`; no new Python minor; and the custom
manager that reads tool versions pinned in a workflow's `env`. With the
organization's preset, minor and patch updates merge themselves once `Lint` and
`Test` pass, so a monthly Home Assistant release that breaks nothing lands
without anyone's time, and one that breaks something stops as a red pull
request.

### 16.3 pre-commit

`.pre-commit-config.yaml` runs, on changed files, the same commands CI runs:
`ruff check --fix`, `ruff format`, `mypy`, Prettier, plus the basic hygiene
hooks (end of file, trailing whitespace, merge conflict markers, large files).
The hooks are local and call the pinned tools through `uv run` and `npx`, so
there is one set of versions, not two. CI does not run pre-commit; it runs the
tools directly, as in the precedent, and remains the gate.

### 16.4 CI on GitHub-hosted runners

Every job runs on `ubuntu-latest`. The repository is public, so GitHub-hosted
runners cost nothing and do not draw on the organization's included minutes
([GitHub documentation](https://docs.github.com/en/billing/concepts/product-billing/github-actions)).
The organization's self-hosted runner and its `CI_RUNNER` variable exist for its
private repositories; that variable is not visible to a public repository, so
the callers below do not pass `runs-on` to the shared workflows, which then stay
on `ubuntu-latest`
([shared actions README](https://github.com/kanso-labs/actions#readme)).

Actions are pinned to exact release tags (`actions/checkout@v7.0.1`,
`jdx/mise-action@v5.6.2`, `actions/upload-code-coverage@v1.4.4`,
`kanso-labs/actions@v4.9.1`).

| File                         | `name:`               | Runs on                                               | What it is                                                                                        |
| ---------------------------- | --------------------- | ----------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| `lint.yaml`                  | Lint                  | every pull request, pushes to `main`, nightly, manual | This repository's own jobs, below.                                                                |
| `test.yaml`                  | Test                  | every pull request, pushes to `main`                  | This repository's own jobs, below.                                                                |
| `release-please.yaml`        | Release Please        | pushes to `main`, daily at 12:15 UTC, manual          | Calls the shared `_release-please.yaml` ([16.5](#165-releases-and-versions)).                     |
| `add-to-project.yaml`        | Add to project        | an issue opened or reopened                           | Calls the shared `_add-to-project.yaml` with the product's project URL.                           |
| `dependabot-auto-merge.yaml` | Dependabot auto-merge | pull requests opened by Dependabot                    | Calls the shared `_dependabot-auto-merge.yaml`: security fixes merge themselves when checks pass. |
| `renovate-command.yaml`      | Renovate command      | a comment on a pull request                           | Calls the shared `_renovate-command.yaml`, so `@renovate rebase` works.                           |

`Lint` and `Test` run on every pull request, not only on those into `main`,
because work lands as stacked pull requests. `Lint` also runs nightly because
HACS's checks change under a repository that does not.

**`lint.yaml`** has `permissions: contents: read` and these jobs:

| Job                    | What it runs                                                                                                                                              |
| ---------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Validate with HACS     | The HACS image, category `integration`. `brands` is ignored as in the precedent, until HACS releases the check that reads the integration's own `brand/`. |
| Validate with hassfest | The hassfest image at the Home Assistant version in use.                                                                                                  |
| Check the brand icon   | `brand/icon.png` exists.                                                                                                                                  |
| Lint Python            | `uv run --locked --only-group lint ruff check` and `ruff format --check`.                                                                                 |
| Check types            | `uv run --locked --no-default-groups --group typing mypy`.                                                                                                |
| Check formatting       | `npx --yes prettier@<pinned> --check .`.                                                                                                                  |
| Lint workflows         | `kanso-labs/actions/lint-workflows` (actionlint).                                                                                                         |
| Lint                   | Fails unless every job above succeeded. This is the check the ruleset requires.                                                                           |

**`test.yaml`** runs
`uv run --locked --no-default-groups --group test pytest --cov=custom_components/smart_tv --cov-report=xml:coverage/cobertura-coverage.xml --cov-fail-under=95`,
uploads the report with `actions/upload-code-coverage` (which needs the
`code-quality: write` permission, and has `fail-on-error: false` so an outage
there cannot hold a merge behind green tests), and ends in a job named `Test`
for the ruleset.

Two more checks appear on a pull request without a workflow in this repository,
as on the precedent: CodeQL's default setup and Copilot's code review. Both are
repository settings; see [16.7](#167-organization-defaults-and-onboarding). One
thing to expect from CodeQL: the TV's port 1516 serves a self-signed
certificate, so our client does not verify it against an authority; it pins the
certificate's fingerprint instead ([10.3](#103-protocol-clients)). A scanner may
still report the connection. The answer is a dismissal with that reason written
down, as the precedent does for the cipher its vendor imposes, and it is
recorded in `AGENTS.md`.

Pull requests are squash-merged with the pull request title as the only commit
on `main`. Nothing checks that title here, as in the precedent, so a wrong type
is silent: the title is part of every pull request's acceptance criteria in
[section 18](#18-milestones-and-pull-requests).

The three callers that react to issues, comments and Dependabot only ever run
from the default branch's copy, so each is merged first and proven afterwards
([shared actions README](https://github.com/kanso-labs/actions#readme)).

### 16.5 Releases and versions

The Marketplace installs an integration from its GitHub releases, so nothing
reaches an installed instance until a release is cut.

- **release-please cuts them**, through the shared workflow
  [`_release-please.yaml`](https://github.com/kanso-labs/actions/blob/v4.9.1/.github/workflows/_release-please.yaml)
  at a pinned tag, exactly as the precedent calls it: a push to `main` keeps the
  release pull request current; the daily run at 12:15 UTC (09:15 in São Paulo)
  is the only one that merges it, so a day of merges ships as one release; a
  manual run re-proposes a stuck one. The caller owns the `concurrency` group
  `release-please` with `cancel-in-progress: false`, and grants `contents: read`
  only, because the application's token does the writing.
- **Nothing has to be created for it.** The secrets the caller passes,
  `RELEASE_PLEASE_CLIENT_ID` and `RELEASE_PLEASE_PRIVATE_KEY`, are organization
  secrets and are already visible to this repository (names checked on
  2026-12-22), and the Kanso Labs GitHub App is installed on every repository of
  the organization.
- **Only that application can tag.** The organization's tag ruleset
  `kanso-labs-release-tags` is already active here: creating, moving or deleting
  a `v*` tag is refused for everyone else. A release cannot be tagged by hand,
  and the shared workflow's `GITHUB_TOKEN` fallback cannot release in this
  organization.
- **`release-please-config.json`**, as the precedent's: one package at the root,
  `release-type: simple`, `bump-minor-pre-major: true`,
  `initial-version: 0.1.0`, `include-component-in-tag: false`, tags
  `v<version>`, and `extra-files` pointing at `$.version` in `manifest.json`.
  The manifest version is never edited by hand. No `bootstrap-sha`: the history
  starts with our own first commit.
- **`feat` and `fix` release, and nothing else does.** Below 1.0.0, `feat` takes
  a minor and `fix` a patch, and so does a breaking change marked `!`.
  `changelog-sections` shows Features, Bug Fixes, Performance Improvements and
  Reverts, and hides every other type.
- **`deps` is hidden, unlike the organization's default.** The shared Renovate
  preset types its updates `deps`, and most repositories release a patch for
  them. Here, as in the precedent, every commit belongs to the one root package,
  so a visible `deps` would turn each bump of ruff or of an action into a
  release the Marketplace offers as an update that changes nothing. The usual
  exception, a runtime requirement typed `fix`, does not arise: the manifest has
  no requirements. The organization's pull request template says "`fix:` /
  `deps:` a patch release"; `AGENTS.md` records that `deps` releases nothing
  here.
- **A breaking change carries its migration note in the pull request body**, in
  a `BEGIN_COMMIT_OVERRIDE` block, because the squash keeps only the title
  ([commits and releases](https://docs.kansolabs.org/engineering/commits-and-releases)).
  **What counts as breaking:** a changed unique ID, a removed or renamed entity
  key, a changed option or config entry layout that cannot be migrated, a
  removed action.
- **Two version numbers are chosen; the rest follow the merges.** The release
  workflow is added as the **last** pull request of M1, so the first release is
  a usable v0.1.0 and not a skeleton. From then on every day with a merged
  `feat` or `fix` produces a release, and each `feat` takes the next minor, so
  M2 to M4 do not map to one version each (the precedent went from v0.1.0 to
  v0.14.1 in eleven weeks). **1.0.0** is released when M5's acceptance criteria
  pass, by setting `release-as` to `1.0.0` in `release-please-config.json` in
  M5's last pull request and removing it in the next one. A `Release-As:` commit
  footer would not work: the squash merge keeps the title and drops the body.
- **Formatting of the manifest.** release-please rewrites `manifest.json` with
  `JSON.stringify`, which puts every array item on its own line. `.prettierrc`
  therefore parses that one file with `json-stringify`, as the precedent's does;
  without it every release pull request fails `Check formatting`.
- **Two traps the precedent recorded.** Once a release exists, HACS validates
  the latest release as well as the pushed ref, and a release pull request
  merged seconds before its tag is readable fails that check once; re-run it
  before looking for a real problem. And GitHub starts a scheduled run hours
  after its cron (a median of five hours, measured by the organization), and
  disables a schedule after 60 days without repository activity.
- Config entries carry `VERSION` and `MINOR_VERSION`; any change to stored data
  comes with `async_migrate_entry` and a test.

### 16.6 `manifest.json`, `hacs.json` and installing from the Marketplace

Planned manifest. `domain` and `name` come first because hassfest requires it;
the other keys are in alphabetical order; arrays are written the way
release-please will rewrite them.

<!-- prettier-ignore -->
```json
{
  "domain": "smart_tv",
  "name": "Smart TV",
  "categories": [
    "media_entertainment.tv_streaming"
  ],
  "codeowners": [
    "@rodrigoscna"
  ],
  "config_flow": true,
  "connectivity": [
    "network"
  ],
  "documentation": "https://github.com/kanso-labs/home-assistant-smart-tv",
  "integration_type": "device",
  "iot_class": "local_polling",
  "issue_tracker": "https://github.com/kanso-labs/home-assistant-smart-tv/issues",
  "requirements": [],
  "version": "0.0.0"
}
```

- `categories` and `connectivity` are optional for a custom integration and feed
  the Marketplace's filters. The values are the ones core's `samsungtv` uses;
  hassfest warns about a value it does not know and the HACS check fails on one
  ([categories](https://contributors.home-assistant.io/core/integrations/categories/),
  [connectivity](https://contributors.home-assistant.io/core/integrations/connectivity/),
  [blog post](https://contributors.home-assistant.io/blog/2026/12/03/marketplace-connectivity/)).
- `codeowners` names a person, as the precedent's manifest does. The
  organization has no teams to name instead; to confirm
  ([Q13](#20-open-questions-for-rodrigo)).
- `documentation` is the repository, whose README is the documentation, as in
  the precedent.
- Discovery keys (`ssdp`, `zeroconf`, `dhcp`) are added in M5.

Planned `hacs.json`
([reference](https://contributors.home-assistant.io/marketplace/reference/hacs-json/)):

```json
{
  "homeassistant": "2026.12.0",
  "name": "Smart TV"
}
```

What the Marketplace needs from the repository
([how it works](https://contributors.home-assistant.io/marketplace/how-it-works/),
[repository structure](https://contributors.home-assistant.io/marketplace/reference/repository-structure/),
[validation](https://contributors.home-assistant.io/marketplace/reference/validation/)):
a public GitHub repository with one integration under `custom_components/`,
`hacs.json` in the root, a description, topics, issues enabled, the manifest
keys above, brand images in the integration's `brand/` folder (read from there
since Home Assistant 2026.3), and at least one published release, whose tag is
the version users see and whose body is the update's release notes. The
repository is public and has issues enabled; its description and topics are
still empty ([16.7](#167-organization-defaults-and-onboarding)).

How a user installs it
([user documentation](https://www.home-assistant.io/integrations/marketplace/)):

1. Settings > Marketplace > Add from link, and enter
   `kanso-labs/home-assistant-smart-tv`; or use the README's button, which links
   to
   `https://my.home-assistant.io/redirect/marketplace_repository/?owner=kanso-labs&repository=home-assistant-smart-tv&category=integration`.
   Adding a repository from a link needs Home Assistant's GitHub connection (a
   one-time device sign-in that asks for no access to private repositories).
2. Install. A config-flow integration loads without a restart on first install.
3. Add the integration: Settings > Devices & services > Add integration, or
   `https://my.home-assistant.io/redirect/config_flow_start/?domain=smart_tv`.
4. Updates: for a repository added from a link, the Marketplace checks GitHub
   every 48 hours; after an update Home Assistant asks for a restart.

The README opens with the precedent's row of badges, pointed at this repository:

| Badge       | Image                                                                                                     | Links to                                                                            |
| ----------- | --------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| Lint        | `https://github.com/kanso-labs/home-assistant-smart-tv/actions/workflows/lint.yaml/badge.svg?branch=main` | `https://github.com/kanso-labs/home-assistant-smart-tv/actions/workflows/lint.yaml` |
| Test        | `https://github.com/kanso-labs/home-assistant-smart-tv/actions/workflows/test.yaml/badge.svg?branch=main` | `https://github.com/kanso-labs/home-assistant-smart-tv/actions/workflows/test.yaml` |
| Release     | `https://img.shields.io/github/v/release/kanso-labs/home-assistant-smart-tv`                              | `https://github.com/kanso-labs/home-assistant-smart-tv/releases/latest`             |
| Marketplace | `https://my.home-assistant.io/badges/marketplace_repository.svg`                                          | the Marketplace link of step 1                                                      |
| License     | `https://img.shields.io/badge/license-MIT-blue.svg`                                                       | `./LICENSE.md`                                                                      |

The README's setup section states the prerequisites that the survey showed users
trip over in other integrations: Home Assistant and the TV on the same subnet;
IP Remote and Power On with Mobile enabled; the TV's "Access Notification" set
to "First Time Only"; the name our prompt shows on the TV, so that a prompt with
another name can be traced to another integration; and that the TV may keep one
pairing, with what to do when another integration is set up for the same TV.

Badges and development notes sit between `<!-- ha-marketplace:exclude-start -->`
and its end marker, so they stay out of the Marketplace page
([blog post](https://contributors.home-assistant.io/blog/2026/11/25/leave-readme-sections-out-of-the-marketplace/)).

Listing in the Marketplace **catalog** is a separate, later step
([Q13](#20-open-questions-for-rodrigo)): a pull request to `hacs/default` from a
personal account, reviewed over months
([catalog guide](https://contributors.home-assistant.io/marketplace/guides/catalog/)).

### 16.7 Organization defaults and onboarding

The repository was transferred into `kanso-labs` on 2026-12-22. Everything below
was read that day through the GitHub API; nothing was changed, apart from this
checkout's `origin`, which now points at the new location.

**What already applies, with nothing to do:**

| What                                                                                                                                | Where it comes from                                                                                                          | Effect here                                                                                                          |
| ----------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| Contributing guide, security policy, support page, code of conduct, accessibility statement, bug report form, pull request template | `kanso-labs/.github`, served by GitHub                                                                                       | This repository adds none of them. An override would be declared in `AGENTS.md`.                                     |
| Tag ruleset `kanso-labs-release-tags`                                                                                               | Organization ruleset, active on this repository                                                                              | Only the Kanso Labs GitHub App creates, moves or deletes `v*` tags.                                                  |
| The Kanso Labs GitHub App                                                                                                           | Installed on all repositories of the organization                                                                            | Release pull requests, project automation, the Renovate command.                                                     |
| Secrets `RELEASE_PLEASE_CLIENT_ID`, `RELEASE_PLEASE_PRIVATE_KEY`, `RENOVATE_CLIENT_ID`, `RENOVATE_PRIVATE_KEY`                      | Organization Actions secrets, visible to this repository                                                                     | The callers pass them. `CODECOV_TOKEN` is visible too and is not used: coverage goes to GitHub, as in the precedent. |
| Issue types Epic, Feature, Bug, Task, Decision, Spike; issue fields Priority and Effort                                             | Organization settings                                                                                                        | Used as the [project standard](https://github.com/kanso-labs/.github/blob/main/PROJECTS.md) says.                    |
| Secret scanning with push protection                                                                                                | Already on for this repository                                                                                               | A token pasted into a fixture is refused at push.                                                                    |
| The shared Renovate preset                                                                                                          | [`renovate-config.json`](https://github.com/kanso-labs/.github/blob/main/renovate-config.json), read from `main` on each run | Updates typed `deps`, actions typed `ci`, minors and patches merge themselves.                                       |

**What this repository still needs.** These are settings, not files. They need
an organization owner or the repository's admin role, so they are a go-ahead
from Rodrigo and not a pull request ([Q2](#20-open-questions-for-rodrigo)). The
target column is what the precedent has today.

| Setting                                             | Now                      | Target                                                                                                                                                                                                                             | When                                                                                                    |
| --------------------------------------------------- | ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| Description and topics                              | empty                    | One line of description; topics `hacs`, `hacs-integration`, `home-assistant`, `ip-control`, `samsung`, `samsung-tv`, `smart-tv`, `tizen`                                                                                           | Before `lint.yaml` lands: HACS validation fails without both.                                           |
| Merge methods                                       | merge, squash and rebase | Squash only, with the pull request title as the commit title and an empty body                                                                                                                                                     | Before the first pull request.                                                                          |
| Auto-merge, delete head branches, the update button | off                      | on                                                                                                                                                                                                                                 | Before the first pull request. Renovate and Dependabot merge through auto-merge.                        |
| Wiki                                                | on                       | off                                                                                                                                                                                                                                | Any time.                                                                                               |
| Dependabot alerts and security updates              | off                      | on                                                                                                                                                                                                                                 | With the first `uv.lock`.                                                                               |
| Private vulnerability reporting                     | off                      | on; the organization's security policy says it is on in every repository                                                                                                                                                           | Any time.                                                                                               |
| CodeQL default setup                                | not configured           | Languages `actions` and `python`, default queries                                                                                                                                                                                  | When the first Python is on `main`.                                                                     |
| Branch ruleset `Default` on `main`                  | missing                  | No deletion, no force push; required checks `Lint` and `Test`; CodeQL results (errors, and security alerts high or above); code quality (errors); Copilot code review on every push, drafts included; bypass for owners and admins | Right after `lint.yaml` and `test.yaml` are on `main`: a required check nothing reports blocks merging. |
| Labels                                              | GitHub's defaults        | The organization's [`labels.yaml`](https://github.com/kanso-labs/.github/blob/main/labels.yaml): the retired defaults deleted, `good first issue` and `help wanted` kept; the bots create theirs                                   | Once, by hand or with one run of the shared `_sync-labels.yaml`.                                        |
| Default workflow token                              | read                     | The precedent has write. Leave at read: every caller declares what it needs                                                                                                                                                        | Revisit only if the first Dependabot merge fails on permissions.                                        |

**What changes outside this repository:**

1. **Renovate's list.** One line in
   [`config.js` of kanso-labs/renovate](https://github.com/kanso-labs/renovate/blob/main/config.js):
   `'kanso-labs/home-assistant-smart-tv'` in `repositories`. That is the whole
   opt-in, and a repository that calls the shared actions has to be listed,
   because Renovate is the only thing that bumps those pinned tags
   ([Renovate page](https://docs.kansolabs.org/engineering/renovate)). The
   `@renovate` command also refuses a repository that is not listed.
2. **A project for the product.** The standard is one project per product, and
   each Home Assistant product has its own
   ([Robot Vacuum Map](https://github.com/orgs/kanso-labs/projects/7) is one). A
   "Smart TV" project is copied from the Default Project Template and linked to
   this repository; its URL goes into `add-to-project.yaml`, which cannot be
   written before the project exists.
3. **Later, optional:** pages for the product on
   [docs.kansolabs.org](https://docs.kansolabs.org/home-assistant/robot-vacuum-map/introduction),
   as the robot vacuum map has ([Q15](#20-open-questions-for-rodrigo)).

**How the work is tracked**, following the project standard:

- One Epic per milestone of [section 18](#18-milestones-and-pull-requests), with
  one sub-issue per pull request. An issue's title is the pull request's
  Conventional Commit title; its type is Feature or Task; order comes from
  blocked-by links.
- The open questions of [section 20](#20-open-questions-for-rodrigo) become
  Decision issues, each with its recommendation. The live verification items of
  [section 15.5](#155-live-verification-list-for-the-q70c) become Spike issues,
  V1 first.
- GitHub milestones are named after the release they hold, so there are two:
  `v0.1.0` for M1 and `v1.0.0` for M5. The precedent has one, `v0.1.0`.
- A pull request closes its issue with `Closes #N`. The precedent records that
  the link did not always register there, so the issue is checked after each
  merge.

**The first commit.** The repository has no commits, so there is no branch to
open the first pull request against. M0 therefore starts with one direct push to
`main` of the smallest possible content, `README.md` and `LICENSE.md`, made
before the ruleset exists. Everything after it is a pull request.

## 17. Quality scale target per milestone

The Integration Quality Scale has 54 rules in four tiers: Bronze 20, Silver 10,
Gold 21, Platinum 3
([rules](https://contributors.home-assistant.io/core/quality-scale/rules/)). A
custom integration gets no tier from the Home Assistant project: "the rules of
the scale are still a good guide"
([tiers](https://contributors.home-assistant.io/core/quality-scale/tiers/)). So
every level below is a **self-assessment**, and we make it checkable:

- `custom_components/smart_tv/quality_scale.yaml` lists all 54 rules as `done`,
  `todo` or `exempt` with a comment, in the
  [documented format](https://contributors.home-assistant.io/core/quality-scale/quality-scale-file/).
  hassfest validates that file only for integrations in core (checked in the
  2026.12.3 source), so nothing enforces ours but review.
- A rule's status changes in the same pull request that makes it true.
- The README states the self-assessed level and links to the file. The manifest
  carries no `quality_scale` key.

### 17.1 Target per milestone

| Milestone   | Self-assessed level                                              | What is added                                                                                                                                                                                                                           |
| ----------- | ---------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| M0          | none                                                             | The file exists, every rule `todo`. `brands` done.                                                                                                                                                                                      |
| M1 (v0.1.0) | **Bronze and Silver complete**; Platinum's three rules also hold | All 20 Bronze and all 10 Silver rules, plus eight Gold rules that are cheaper to do first than to retrofit: devices, diagnostics, known limitations, entity and exception translations, device class, entity category, reconfiguration. |
| M2          | Bronze and Silver kept                                           | `docs-configuration-parameters` becomes real with the first options.                                                                                                                                                                    |
| M3          | Bronze and Silver kept                                           | `entity-disabled-by-default` and `icon-translations` with the settings entities.                                                                                                                                                        |
| M4          | Bronze and Silver kept                                           | Nothing new; the documentation rules are kept current.                                                                                                                                                                                  |
| M5 (v1.0.0) | **Gold and Platinum complete**                                   | Discovery, discovery address updates, repair issues, the six remaining documentation rules; two exemptions.                                                                                                                             |

### 17.2 Every rule

Bronze:

| Rule                             | How we meet it                                                                                                                        | When |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- | ---- |
| `action-setup`                   | Exempt while the integration registers no actions of its own ([13.1](#131-standard-actions-only-through-m5)); done if one is added.   | M1   |
| `appropriate-polling`            | 10 s for state, 30 s for settings while on, 60 s for the standby probe. The TV changes under a physical remote, so polling cannot go. | M1   |
| `brands`                         | Our own icon and logo in `brand/`, light and dark.                                                                                    | M0   |
| `common-modules`                 | `coordinator.py`, `entity.py`.                                                                                                        | M1   |
| `config-flow`                    | Set up from the interface only; every field has a description.                                                                        | M1   |
| `config-flow-test-coverage`      | 100% of the flow, and every error path ends in a created entry.                                                                       | M1   |
| `dependency-transparency`        | No requirements at all.                                                                                                               | M1   |
| `docs-actions`                   | The README lists the standard actions that work and their limits.                                                                     | M1   |
| `docs-conditions`                | Exempt: the integration provides no conditions.                                                                                       | M1   |
| `docs-high-level-description`    | README introduction.                                                                                                                  | M1   |
| `docs-installation-instructions` | README: Marketplace link, the TV's IP Remote setting, the prompt.                                                                     | M1   |
| `docs-removal-instructions`      | README: remove the entry, then remove Home Assistant from the TV's device list.                                                       | M1   |
| `docs-triggers`                  | Exempt: the integration provides no triggers.                                                                                         | M1   |
| `entity-event-setup`             | Listeners are attached in `async_added_to_hass` and removed with the entity.                                                          | M1   |
| `entity-unique-id`               | The TV's device ID plus the entity key.                                                                                               | M1   |
| `has-entity-name`                | Every entity; the two main ones have no name of their own.                                                                            | M1   |
| `runtime-data`                   | A typed `entry.runtime_data`.                                                                                                         | M1   |
| `test-before-configure`          | The flow reads the TV and pairs before it creates the entry.                                                                          | M1   |
| `test-before-setup`              | Setup checks the TV and raises the right exception; a TV in standby is a normal state, not a failure.                                 | M1   |
| `unique-config-entry`            | The unique ID is the TV's device ID; a second attempt aborts and updates the address.                                                 | M1   |

Silver:

| Rule                            | How we meet it                                                                                                                                   | When |
| ------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ | ---- |
| `action-exceptions`             | `ServiceValidationError` and `HomeAssistantError`, translated ([13.2](#132-errors)).                                                             | M1   |
| `config-entry-unloading`        | Unload closes every connection and task; tested.                                                                                                 | M1   |
| `docs-configuration-parameters` | Exempt in M1 (no options); done with the first options.                                                                                          | M2   |
| `docs-installation-parameters`  | README describes the address field and what the TV asks.                                                                                         | M1   |
| `entity-unavailable`            | Unavailable when Home Assistant cannot act (token rejected, setting unreadable). A TV in standby is `off`, by design ([10.5](#105-power-state)). | M1   |
| `integration-owner`             | `codeowners` in the manifest.                                                                                                                    | M1   |
| `log-when-unavailable`          | One line when the TV stops answering, one when it returns.                                                                                       | M1   |
| `parallel-updates`              | Set in every platform.                                                                                                                           | M1   |
| `reauthentication-flow`         | A rejected token starts reauthentication, which pairs again.                                                                                     | M1   |
| `test-coverage`                 | At least 95% of every module, with branches, enforced in CI.                                                                                     | M1   |

Gold:

| Rule                         | How we meet it                                                                                                                                                                               | When |
| ---------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- |
| `devices`                    | One device per entry, with model, model ID, firmware and MAC.                                                                                                                                | M1   |
| `diagnostics`                | Redacted, with a test that no secret appears ([14.1](#141-diagnostics-m1)).                                                                                                                  | M1   |
| `discovery`                  | SSDP, zeroconf and DHCP.                                                                                                                                                                     | M5   |
| `discovery-update-info`      | A discovered address updates the entry of a known TV.                                                                                                                                        | M5   |
| `docs-data-update`           | README: what is polled, how often, what arrives by push.                                                                                                                                     | M5   |
| `docs-examples`              | README: automations for power, inputs and picture mode.                                                                                                                                      | M5   |
| `docs-known-limitations`     | README, from the first release: deep standby, the settings this model does not answer, one controller at a time, one pairing at a time; `docs/limitations.md` is the dated record behind it. | M1   |
| `docs-supported-devices`     | README: models tested by us, models reported by users, what is not supported.                                                                                                                | M5   |
| `docs-supported-functions`   | README: every entity and what it does; kept current from M1.                                                                                                                                 | M5   |
| `docs-troubleshooting`       | README: the prompt does not appear, the TV does not turn on, a setting is missing.                                                                                                           | M5   |
| `docs-use-cases`             | README.                                                                                                                                                                                      | M5   |
| `dynamic-devices`            | Exempt: one entry is one TV; no device appears later.                                                                                                                                        | M5   |
| `entity-category`            | Diagnostic for the IP Control sensor, config for the settings.                                                                                                                               | M1   |
| `entity-device-class`        | `tv` for the media player, `connectivity` for the sensor, `restart` for the button.                                                                                                          | M1   |
| `entity-disabled-by-default` | The less common picture numbers and the expert settings.                                                                                                                                     | M3   |
| `entity-translations`        | Every name from `translation_key`, in English and Portuguese.                                                                                                                                | M1   |
| `exception-translations`     | Every error message.                                                                                                                                                                         | M1   |
| `icon-translations`          | `icons.json`.                                                                                                                                                                                | M3   |
| `reconfiguration-flow`       | Change the address, pair again.                                                                                                                                                              | M1   |
| `repair-issues`              | The issues of [14.2](#142-repairs-m5).                                                                                                                                                       | M5   |
| `stale-devices`              | Exempt: the one device goes with its entry.                                                                                                                                                  | M5   |

Platinum:

| Rule                | How we meet it                                                                | When |
| ------------------- | ----------------------------------------------------------------------------- | ---- |
| `async-dependency`  | There is no dependency; our clients are asyncio from the first line.          | M1   |
| `inject-websession` | The clients receive Home Assistant's `aiohttp` session; none creates its own. | M1   |
| `strict-typing`     | mypy in strict mode over the whole integration, in CI from M0.                | M1   |

## 18. Milestones and pull requests

Rules for every pull request:

- **One issue, one pull request, one step.** Each row below becomes an issue
  whose title is the row's title. Pull requests are stacked only where one needs
  the one below it; inside a milestone the rows are in dependency order.
- **The title is a Conventional Commit** and decides the release: `feat`
  releases a minor, `fix` a patch, everything else nothing
  ([16.5](#165-releases-and-versions)).
- **Acceptance criteria common to all**, not repeated in the tables:
  1. `Lint` and `Test` are green, and coverage of every module stays at 95% or
     more.
  2. Every user-visible string is in `en.json` and in `pt-BR.json`.
  3. `quality_scale.yaml`, the README and `docs/manual-test-checklist.md` change
     in the same pull request as the behaviour they describe.
  4. No identifier of a real TV (UUID, MAC, serial number, token, address)
     appears anywhere in the diff. The publication test enforces this from step
     0.2 on.
  5. Nothing is copied from the fork or its upstreams
     ([section 4](#4-licensing-and-clean-room-rules)).
  6. The integration loads and every existing entity still works: a release can
     follow any merge within a day.
  7. Every behaviour of the TV that the step relies on is in `docs/protocol.md`
     with its kind of evidence (accepted, read back, seen); what has not been
     measured on the Q70C is marked as a hypothesis.
- **[TV]** marks a step that touches the real TV. It needs Rodrigo's go-ahead
  and somebody in front of the screen ([Q4](#20-open-questions-for-rodrigo)).

### 18.1 M0: foundations (no release)

Before the first pull request: the settings of
[section 16.7](#167-organization-defaults-and-onboarding) that are marked
"before the first pull request", and the first commit.

| #   | Title                                                 | What it contains                                                                                                                                                                                                                                                                                                     | Accepted when                                                                                                                                                                                                                                                                                                            |
| --- | ----------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 0.1 | `chore: add tooling and conventions`                  | `.tool-versions`, `pyproject.toml`, `uv.lock`, the ruff and mypy settings, `.pre-commit-config.yaml`, `.prettierrc`, `.prettierignore`, `.gitattributes`, `.gitignore`, `AGENTS.md`, `CLAUDE.md`, `.github/renovate.json`, `.github/dependabot.yaml`.                                                                | On a clean clone, `mise install` and `uv sync` succeed and `ruff check`, `ruff format --check`, `mypy` and `prettier --check` pass. `AGENTS.md` holds the commands, the organization's shared conventions, this repository's departures, the clean-room rule and the three working rules of [section 16.1](#161-layout). |
| 0.2 | `ci: add lint and test workflows`                     | `lint.yaml`, `test.yaml`, and the smallest integration that both validators accept: manifest, an empty setup, `brand/` images, `hacs.json`, `quality_scale.yaml`, one smoke test, and the publication test.                                                                                                          | Both workflows are green on the pull request. After the merge: the `Default` ruleset and CodeQL are turned on, and a pull request with a failing test cannot be merged.                                                                                                                                                  |
| 0.3 | `ci: add project, dependabot and renovate workflows`  | `add-to-project.yaml`, `dependabot-auto-merge.yaml`, `renovate-command.yaml`. In `kanso-labs/renovate`, the one-line pull request that lists this repository.                                                                                                                                                        | A new issue appears on the Smart TV project. Renovate's next run covers the repository, and its first minor or patch pull request merges itself once the checks pass.                                                                                                                                                    |
| 0.4 | `test: add the capture script`                        | `scripts/capture.py` with its own small standard-library client, written from [section 9](#9-protocol-facts-the-implementation-is-written-from): reads, the guided power capture, the certificate record, the supervised write probes; the sanitizer and its tests.                                                  | The sanitizer's tests prove that no UUID, MAC, serial number, token or address survives. The script takes its token from a file outside the repository and cannot pair unless started with an explicit option; a test asserts that.                                                                                      |
| 0.5 | `docs: add protocol notes and fixtures from the Q70C` | **[TV]** The read-only half of V17 is run first, then V1, V2, V4 to V11, V15 and V18 to V22. V3 and the second half of V17 wait for [Q17](#20-open-questions-for-rodrigo). `docs/protocol.md` records each answer with its date, firmware and kind of evidence. The sanitized captures go to `tests/fixtures/q70c/`. | Every item needed for M1 has an answer. **V1 and V17 have results, and the decisions they imply are written down** ([risks R1 and R2](#19-risks)). Rodrigo has read `docs/protocol.md`.                                                                                                                                  |

The capture script does not pair by default. It first uses the token the
integration in use already holds, which Rodrigo copies from Home Assistant's
storage into a file outside the repository
([section 18.7](#187-migration-from-the-fork) says where it is). If that token
works from the development machine, M0 needs no prompt on the TV. If the TV
rejects it there, which would mean a token is tied to the machine that paired,
the reads have to come from the machine Home Assistant runs on. The script uses
only Python's standard library for that reason; how it gets there depends on how
Rodrigo's Home Assistant is installed, which this plan does not know. A new
pairing is the last resort: once, with Rodrigo in front of the TV, and with the
integration in use paired again afterwards if the TV signed it out.

### 18.2 M1: power, state, volume, inputs (v0.1.0)

| #    | Title                                             | What it contains                                                                                                                                                                  | Accepted when                                                                                                                                                                                                                                                                                                      |
| ---- | ------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1.1  | `feat: add the REST client and the device models` | `samsung/errors.py`, `samsung/models.py`, `samsung/rest.py`.                                                                                                                      | The Q70C fixture and three hand-written ones parse. Timeouts and malformed answers become typed errors. A test proves that nothing under `samsung/` imports Home Assistant.                                                                                                                                        |
| 1.2  | `feat: add the IP Control client`                 | `samsung/ip_control.py`: one request at a time, two priorities, merged reads, the circuit breaker, pairing, every error code, the certificate fingerprint, the checks on answers. | The fake TV fails the test on any overlapping request. Every error of [section 9.3](#93-ip-control-port-1516) is mapped. Against a loopback TLS server, a wrong certificate stops the request before the token is written. The token appears in no log line and no exception text. All timings run on frozen time. |
| 1.3  | `feat: add the config flow with pairing`          | `config_flow.py`, setup and unload with `runtime_data`, the first translations. Pairing, or an existing token; the certificate is read first.                                     | The flow is covered to 100%, every error and abort of [section 11](#11-config-flow-options-reconfigure-reauthentication-discovery) included. Adding the same TV again aborts and updates its address. With a token typed in, the fake TV receives no `createAccessToken`.                                          |
| 1.4  | `feat: add the state coordinator and power state` | `coordinator.py`, `power.py`, `runtime.py`.                                                                                                                                       | Every transition of the power state machine has a test. A TV in standby does not fail setup. A false "on" during standby is not published. Commands sent for longer than a poll interval do not stop the poll. Unload leaves no task or connection. Becoming unreachable is logged once.                           |
| 1.5  | `feat: add the media player`                      | Power, volume, mute, inputs; the device entry.                                                                                                                                    | Snapshot of the entity and the device. Each action runs against the fake TV, refusals included. Turn-on is tested with late standby answers, repeats and the repeat guard. Turn-off never sends a toggle key. A volume command for a TV that is off sends nothing and raises "The TV is off".                      |
| 1.6  | `feat: add the remote and the IP Control sensor`  | `remote.py` over IP Control keys; `binary_sensor.py`.                                                                                                                             | `send_command` honours `num_repeats` and `delay_secs`. An unknown key raises a translated error that lists the supported keys. The sensor turns off when the port refuses connections.                                                                                                                             |
| 1.7  | `feat: add diagnostics`                           | `diagnostics.py`.                                                                                                                                                                 | Snapshot test, and the test that no secret of the fake TV appears in the output. Another integration's entry for the same TV is listed by domain.                                                                                                                                                                  |
| 1.8  | `feat: add reauthentication and reconfigure`      | The two flows of sections 11.3 and 11.4.                                                                                                                                          | A rejected token starts reauthentication without unloading the entry, and pairing again restores every entity with its ID. A changed certificate stops every request and asks for confirmation. Reconfigure accepts the same TV at a new address and refuses another TV.                                           |
| 1.9  | `docs: write the README`                          | Installation, TV setup and its prerequisites, configuration, entities, actions, known limitations, removal, development; `docs/manual-test-checklist.md`; `docs/limitations.md`.  | Every Bronze and Silver rule is `done` or `exempt` in `quality_scale.yaml`.                                                                                                                                                                                                                                        |
| 1.10 | `ci: add release-please`                          | `release-please.yaml`, `release-please-config.json`, `.release-please-manifest.json`, the `.prettierrc` override for the manifest.                                                | **[TV]** Before the merge, the M1 parts of the manual checklist pass on the Q70C with the integration copied into Home Assistant by hand. After it: the release pull request proposes v0.1.0, the daily run merges it, the tag exists, and the Marketplace installs it from the link.                              |

M1 is done when v0.1.0 is installed on Rodrigo's Home Assistant from the
Marketplace and has turned the TV on after a night in standby.

### 18.3 M2: the full remote and apps

Starts with the spike V12 **[TV]**.

| #   | Title                                       | What it contains                                                                                                 | Accepted when                                                                                                                                                              |
| --- | ------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2.1 | `feat: add the remote channel client`       | `samsung/remote_channel.py`: connect, token, pings, reconnect with back-off.                                     | Tested against a scripted WebSocket. **No connection is ever attempted while the TV is in standby** (a test asserts it): on some TVs opening this channel turns the TV on. |
| 2.2 | `feat: pair the remote channel`             | An optional second step in the config flow, and "pair the remote channel" in reconfigure for entries that exist. | Flow coverage stays at 100%. Declining leaves a working entry with the M1 remote.                                                                                          |
| 2.3 | `feat: send every remote key`               | Any `KEY_*` code, `hold_secs`, `delay_secs`; falls back to the IP Control keys when the channel is not paired.   | **[TV]** The M2 remote items of the checklist.                                                                                                                             |
| 2.4 | `feat: list and launch apps`                | Installed apps, launch, the running app (`app_id`, `app_name`), `play_media` for an app.                         | The running-app check stays inside a fixed budget of requests per cycle, asserted by a test.                                                                               |
| 2.5 | `feat: choose which apps appear as sources` | The options flow, with reload on change.                                                                         | Options are tested and described in the README; `docs-configuration-parameters` is `done`.                                                                                 |
| 2.6 | `feat: add playback keys`                   | Play, pause, stop, next, previous, offered only while an app is running.                                         | Supported features change with the state in the snapshot.                                                                                                                  |

### 18.4 M3: picture and sound settings

Builds on the result of V5, which runs in M0 with V4 to V11 (step
[0.5](#181-m0-foundations-no-release)). V5 is not run again here.

| #   | Title                                         | What it contains                                                                                               | Accepted when                                                                                                                                          |
| --- | --------------------------------------------- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 3.1 | `feat: learn which settings the TV supports`  | `capabilities.py`, `store.py`.                                                                                 | The three states and their only transitions are tested. A firmware change resets what was learned. The stored file has a version and a migration test. |
| 3.2 | `feat: add the picture mode select`           | The settings coordinator (30 s, only while the TV is on); the entity is created the first time the TV answers. | A mode changed on the TV shows within one cycle. A TV that never answers gets no entity.                                                               |
| 3.3 | `feat: add backlight and the picture numbers` | Backlight, contrast, brightness, sharpness, colour, tint.                                                      | After a picture mode change the numbers are read again once the TV has settled. A refused write raises a translated error and the old value is shown.  |
| 3.4 | `feat: add the expert picture settings`       | The switches and selects of [section 12.3](#123-entity-list), disabled by default.                             | Each appears only if the TV answered it. On the Q70C fixture, the settings this model does not answer are absent.                                      |
| 3.5 | `feat: add sound output and sound mode`       | The sound output select; `select_sound_mode` where the TV supports it.                                         | Absolute volume is not offered while the output is external, if V7 shows the TV refuses it.                                                            |
| 3.6 | `feat: add the restart button`                | `button.py`.                                                                                                   | The power state machine follows a restart without reporting the TV as unreachable.                                                                     |

### 18.5 M4: the quick settings channel

Starts with the spike V13 **[TV]**, which decides whether this milestone happens
on this TV at all: if the channel does not offer sound mode and game mode on the
Q70C, M4 shrinks to input names and app icons.

| #   | Title                                 | What it contains                                                 | Accepted when                                                                                         |
| --- | ------------------------------------- | ---------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| 4.1 | `feat: add the quick settings client` | `samsung/quick_settings.py`.                                     | Tested against a scripted WebSocket; never connected in standby.                                      |
| 4.2 | `feat: name inputs as the TV does`    | The TV's own input names; an option to hide inputs.              | An input renamed on the TV shows the new name; unique IDs and the selected source survive the rename. |
| 4.3 | `feat: show app tiles and icons`      | The home screen's apps with their icons.                         | The media player shows the running app's icon; nothing is downloaded from the internet.               |
| 4.4 | `feat: add sound mode and game mode`  | From the quick settings layers.                                  | **[TV]** The M4 items of the checklist.                                                               |
| 4.5 | `feat: follow changes the TV pushes`  | Pushed changes update the state at once; polling stays as a net. | A pushed change reaches the entity without waiting for a poll, on frozen time.                        |

### 18.6 M5: discovery, repairs, documentation, v1.0.0

Starts with the spike V14 **[TV]**.

| #   | Title                                        | What it contains                                                                                                                        | Accepted when                                                                                                                                                                  |
| --- | -------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 5.1 | `feat: discover TVs on the network`          | SSDP, zeroconf and DHCP matchers; a confirm step; address updates for known TVs; the TV's SSDP announcement as a hint to probe at once. | A discovered TV that is already set up only updates its address. A TV that is not a Tizen model with IP Control is not offered. An announcement alone never changes the state. |
| 5.2 | `feat: raise repair issues`                  | The issues of [section 14.2](#142-repairs-m5).                                                                                          | Each issue appears under its condition and disappears when it clears, on frozen time; each is linked to its entry.                                                             |
| 5.3 | `feat: add icons and review entity defaults` | `icons.json`; a pass over categories, device classes and what is enabled by default.                                                    | Snapshot of every entity's registry entry.                                                                                                                                     |
| 5.4 | `docs: complete the documentation`           | Use cases, examples, supported devices, supported functions, how data is updated, troubleshooting.                                      | Every rule of the scale is `done` or `exempt`.                                                                                                                                 |
| 5.5 | `chore: release 1.0.0`                       | `release-as` in the release-please configuration.                                                                                       | **[TV]** The whole manual checklist passes. v1.0.0 is tagged. The next pull request removes `release-as`.                                                                      |

After v1.0.0: the catalog listing ([Q13](#20-open-questions-for-rodrigo)) and
the pages on the organization's documentation site
([Q15](#20-open-questions-for-rodrigo)).

### 18.7 Migration from the fork

The fork is what turns the TV on today, so it stays in place until ours has
proven the same thing.

**While M1 is being built:**

1. Our integration is tested on the real TV with **the fork's entry disabled for
   the length of the test**. The TV accepts one IP Control conversation at a
   time, and two controllers polling it reset each other's connections
   ([risk R4](#19-risks)).
2. Our device carries a temporary name, such as "TV teste", so that its entities
   do not collide with the fork's: `media_player.tv_teste`.
3. **Our entry is set up with the fork's own token**, typed into the pairing
   step. No prompt appears and the fork is not signed out: when its entry is
   enabled again after the test, it works as before. The token is in Home
   Assistant's `.storage/core.config_entries`, in the data of the entry whose
   domain is `samsungtv_smart`, under `ip_control_token`. It is typed into the
   flow and never written into this repository, an issue or a chat.
4. If Rodrigo prefers a pairing of our own
   ([Q17](#20-open-questions-for-rodrigo)), or if item V17 shows that this TV
   keeps several tokens, we pair normally instead. On a TV that keeps one token,
   that signs the fork out, and the fork then needs its own pairing step run
   again (one prompt) before it can turn the TV on.

**The cut-over, once v0.1.0 has passed the checklist:**

1. List what uses the fork today: search automations, scripts and dashboards for
   `media_player.tv`, `remote.tv` and for the fork's own actions
   (`samsungtv_smart.`). The "Luzes da TV" automations are the known ones.
2. Remove the fork's config entry. Disabling is not enough: its entities keep
   their IDs while the entry exists.
3. Rename our device to "TV" and use the device page's option to recreate the
   entity IDs. The two main entities become `media_player.tv` and `remote.tv`.
   Removing our entry and adding the TV again under the name "TV" gives the same
   result, at the cost of one more prompt on the TV.
4. Check the IDs against the table in
   [section 12.2](#122-rodrigos-convention-and-how-home-assistant-202612-builds-entity-ids),
   in particular that no area name was put in front.
5. Run the automations once each way.
6. History continues: the recorder keys it by entity ID.

**Going back** is the reverse: disable our entry and add the fork again. With a
shared token the fork works at once. With a pairing of our own on a TV that
keeps one token, the fork's IP Control has to be paired again, with the TV on
and somebody in front of it; until that is done, nothing can turn the TV on from
Home Assistant, so going back is not something to do at night. The fork's
download is removed from the Marketplace only after a week without problems.

**What is different on the day of the cut-over.** v0.1.0 has no app list, no
picture or sound settings, and a remote limited to the keys IP Control knows;
those arrive with M2 and M3. Whether to cut over at v0.1.0 or to wait is
[Q9](#20-open-questions-for-rodrigo).

### 18.8 After v1.0.0

Not planned in detail; each needs someone to ask for it:

- Wake-on-LAN as a second way to turn on, for TVs it does wake.
- A hook that runs a user's own action to turn the TV on, for TVs that sleep too
  deep.
- Volume over UPnP for TVs without IP Control.
- Port 1515 and the weaker TLS of models up to 2019.
- Tuner channels ([Q10](#20-open-questions-for-rodrigo)).
- Opening a URL in the TV's browser; deep links into apps; typing text.
- A media browser for apps and inputs.
- More quick settings.

## 19. Risks

**R1 is the one that can change the plan**, so it comes with its own paragraph;
the others are in the table.

**R1. The TV may stop listening on port 1516 after a while in standby.**
Samsung's own
[IP Control worksheet](https://image-us.samsung.com/SamsungUS/samsungbusiness/tv-ci-resources/Samsung-IP-Control.pdf)
says that about a minute after power-off the TV "will go offline and will no
longer accept IP commands", and that Wake-on-LAN must then be used. Today's
observation on the Q70C is the opposite: port 1516 answers in standby and
`powerOn` works. But today the fork polls that port every ten seconds, and that
polling may be what keeps the port open. If the port does close, this TV has no
way back over the network: Wake-on-LAN, DIAL and HDMI-CEC do not wake it.

The survey of other integrations lowers this risk without removing it
([section 6.3](#63-facts-that-more-than-one-project-reports)). The author of the
pull request for core's library reports that enabling IP Remote keeps the
network adapter of a 2023 set awake for good, which is also why Wake-on-LAN
stops working; another project sees port 1516 open in standby on a 2025 set; and
among Frames the 2022 model answers in standby while the 2021 model does not.
The Q70C is a 2023 model with IP Remote enabled. So:

- **V1 runs first**, before any integration code: standby for a minute, ten
  minutes, an hour and a night, once with nothing polling the TV and once with a
  poll every minute.
- If the port stays open by itself: nothing changes.
- If it stays open only while polled: the standby probe of
  [section 10.5](#105-power-state) becomes a deliberate keep-alive, its interval
  is set from V1's result, and the README says so. V16 measures what that costs
  in standby power.
- If it closes regardless: M1 still delivers state, volume and inputs, the
  repair issue `sleeps_too_deep` explains the limit, and the hook for an
  external turn-on action moves from "after v1.0.0" into M1. The hardware ways
  to turn a TV on are then core's own: `samsung_exlink` over the TV's serial
  port, which its documentation says the Q70 series and above have and which
  accepts a power-on in standby, or `samsung_infrared`
  ([section 6.1](#61-comparison)).

| #   | Risk                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Likelihood                    | Effect if it happens                                                                                                                                                                                                                                                     | What we do                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| --- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R2  | **Pairing is fragile, and may be exclusive.** Four projects report TVs that keep one IP Control token, so that each new pairing signs the previous controller out. The fork's notes add that a token is tied to the controller's MAC address and that two denials can block a controller.                                                                                                                                                                         | High until V17 is run         | Pairing our integration or the capture script signs the fork out, and then nothing can turn the TV on from Home Assistant until the fork is paired again. A new network card or a moved Home Assistant needs a new pairing; in the worst case a prompt that never comes. | V17 measures it first, read-only. Until it is known, nothing pairs: the capture script and our test entry use the fork's token ([18.7](#187-migration-from-the-fork)). A pairing is always started by a person in front of the TV, and never before a night away. Reauthentication is in M1; the flow names the other integration and says what pairing costs. V3 covers the rest without provoking the blocking cases.                                                                                 |
| R3  | **The protocol is undocumented and Samsung owns it.** IP Control is published for control-system partners; the two WebSocket channels are not published at all.                                                                                                                                                                                                                                                                                                   | Medium                        | A firmware update removes or changes a method.                                                                                                                                                                                                                           | Capabilities are learned per TV and reset on a firmware change. Unknown answers degrade one entity, not the entry. Diagnostics carry the raw answers. Fixtures are dated and carry the firmware version.                                                                                                                                                                                                                                                                                                |
| R4  | **One conversation at a time on port 1516**, and two integrations talking to one TV.                                                                                                                                                                                                                                                                                                                                                                              | High while both are installed | Connection resets, false "off" states, failed commands.                                                                                                                                                                                                                  | Our client sends one request at a time, which the fake TV enforces. The fork's entry is disabled during our tests and removed at cut-over ([18.7](#187-migration-from-the-fork)). A shared token does not change this: it lets either one work, not both at once. Diagnostics name the other integration.                                                                                                                                                                                               |
| R5  | **The remote channel asks again.** M2 needs a second pairing, on port 8002, with its own prompt.                                                                                                                                                                                                                                                                                                                                                                  | Certain                       | One more prompt for Rodrigo; a denied prompt may need clearing on the TV.                                                                                                                                                                                                | The step is optional and explained. Without it the M1 remote keeps working.                                                                                                                                                                                                                                                                                                                                                                                                                             |
| R6  | **Home Assistant changes fast.** 2026 alone replaced the validation library, the device info type and several flow APIs ([section 10.10](#1010-following-the-2026-platform-changes)).                                                                                                                                                                                                                                                                             | High                          | A monthly release breaks the integration.                                                                                                                                                                                                                                | Exact pins, moved by Renovate in one "Home Assistant" pull request that merges only when the tests pass. Tests go through public interfaces. `hacs.json` states the minimum version.                                                                                                                                                                                                                                                                                                                    |
| R7  | **Discovery may collide with core's `samsungtv`**, which discovers the same TVs, and discovery for custom integrations is less travelled.                                                                                                                                                                                                                                                                                                                         | Medium                        | Two discovery cards for one TV, or none for ours.                                                                                                                                                                                                                        | Discovery is last (M5) and starts with the spike V14. Setup by address always works.                                                                                                                                                                                                                                                                                                                                                                                                                    |
| R8  | **Entity IDs are built by Home Assistant**, from parts the installation chooses, in the server's language.                                                                                                                                                                                                                                                                                                                                                        | Medium                        | An ID with an area in front, or a `_2`, breaks an automation.                                                                                                                                                                                                            | The migration order of [18.7](#187-migration-from-the-fork), the checklist, and [Q9](#20-open-questions-for-rodrigo). The integration never relies on an entity ID.                                                                                                                                                                                                                                                                                                                                     |
| R9  | **The quick settings channel was worked out by others from observation**, and some of its labels are in the TV's language.                                                                                                                                                                                                                                                                                                                                        | Medium                        | M4 gives less than hoped on this TV.                                                                                                                                                                                                                                     | M4 starts with V13 and is sized by its result. Options are matched by the TV's stable keys where they exist, never by a translated label.                                                                                                                                                                                                                                                                                                                                                               |
| R10 | **Licence contamination.** The fork mixes Apache-2.0 and LGPL files, and whoever implements has it one click away.                                                                                                                                                                                                                                                                                                                                                | Low                           | Our MIT licence would not hold for copied code.                                                                                                                                                                                                                          | The rules of [section 4](#4-licensing-and-clean-room-rules), stated in `AGENTS.md`: write from this plan and `docs/protocol.md`, do not open the fork while writing. Fixtures are our own captures.                                                                                                                                                                                                                                                                                                     |
| R11 | **Security.** The TV's certificate is self-signed, so no authority vouches for it; tokens sit in Home Assistant's storage in clear text, as every integration's do; diagnostics are shared in public issues.                                                                                                                                                                                                                                                      | Low                           | A device on the LAN could impersonate the TV and collect the token, which turns the TV on and off; a token could leak in a bug report.                                                                                                                                   | The certificate is pinned at pairing and the token is sent to no other ([10.3](#103-protocol-clients)); a changed certificate asks for confirmation. If V21 shows that the TV changes its certificate by itself, pinning is dropped, the README says so, and a CodeQL report about certificate verification is dismissed with that reason. LAN only, never a cloud. Redaction with a test that fails on any secret. The publication test and secret scanning with push protection guard the repository. |
| R12 | **The onboarding in the organization is left half done.**                                                                                                                                                                                                                                                                                                                                                                                                         | Low                           | Merges without required checks; pins that never move; issues on no board.                                                                                                                                                                                                | The list of [16.7](#167-organization-defaults-and-onboarding) is part of M0's acceptance criteria.                                                                                                                                                                                                                                                                                                                                                                                                      |
| R13 | **Scope creep.** The fork has 38,500 lines because it said yes to everything.                                                                                                                                                                                                                                                                                                                                                                                     | Medium                        | The integration stops being small enough to keep correct.                                                                                                                                                                                                                | The inventory of [section 7](#7-feature-inventory-of-the-fork-keep-later-drop) is the scope. A "later" item moves in only with a user who needs it and a TV to test it on.                                                                                                                                                                                                                                                                                                                              |
| R14 | **Every merged `feat` is released within a day**, and the Marketplace then offers it to the installed instance.                                                                                                                                                                                                                                                                                                                                                   | Certain                       | A half-finished step would reach Rodrigo's Home Assistant.                                                                                                                                                                                                               | Common criterion 6: every pull request leaves a working integration. TV-facing steps pass their checklist items before they merge.                                                                                                                                                                                                                                                                                                                                                                      |
| R15 | **Core's own integration gains IP Control.** A pull request that adds an IP Control client to the library core uses has been open since 2026-11-19; its author says the code owner of core's `samsungtv` agreed to bring it in, and keeps a Home Assistant branch for it ([section 6.2](#62-the-ideas-and-where-they-land-in-this-plan)).                                                                                                                         | Medium, within a year         | Core could then turn this TV on and select its inputs, which is the reason this integration starts. Picture and sound settings, quick settings and the single-client design would still be ours alone.                                                                   | Nothing changes for M0 and M1: Rodrigo needs power today, no pull request has reached core, and the captures and protocol notes of M0 are useful either way. We look again before M3 starts ([Q18](#20-open-questions-for-rodrigo)). Moving to core later would be an ordinary cut-over, like the one from the fork.                                                                                                                                                                                    |
| R16 | **A false "on" in standby.** TVs do things by themselves in standby, and their signals disagree around a wake: LocalThings measured a QE85QN95A that answers the network for 15 to 18 seconds every five minutes in standby, and NickWaterton's notes describe one Frame whose art channel keeps saying "on" in standby and another that refuses IP Control for up to a minute after waking. Whether the Q70C ever reports "on" with its screen off is not known. | Unknown                       | The media player would read `on` in the middle of the night, and the "Luzes da TV" automations would switch the lights on.                                                                                                                                               | V22 measures it during the night of V1. A change we did not cause is published only after a second probe in which REST and IP Control both say on ([10.5](#105-power-state)). The checklist has a night in standby with no "on" in the history. If both signals can be wrong together, the confirmation window is lengthened from the measurement.                                                                                                                                                      |

## 20. Open questions for Rodrigo

Each has a recommendation. Q1, Q2 and Q4 block the first pull request. Q17
blocks the first step that talks to the TV. Q17 and Q18 were added by the survey
of other integrations.

**Decided on 2026-12-22.** Rodrigo approved this plan on 2026-12-22 with every
recommendation as written. The answers are recorded here; the questions below
are kept as they were asked.

- **Q1:** the domain `smart_tv`, with the name "Smart TV".
- **Q2:** the repository is onboarded in the organization with the settings of
  `home-assistant-robot-vacuum-map`. The agent prepares the list and the pull
  request to `kanso-labs/renovate`; Rodrigo applies whatever needs an owner.
- **Q3:** MIT.
- **Q4:** supervised tests on the real TV as in
  [section 15.5](#155-live-verification-list-for-the-q70c), including one night
  with the fork's entry disabled.
- **Q5:** our own protocol clients.
- **Q6:** `pytest-homeassistant`.
- **Q7:** mypy in strict mode, pre-commit and `ruff format`.
- **Q8:** the minimum Home Assistant version is 2026.12.0.
- **Q9:** cut over at v0.1.0.
- **Q10:** no tuner channels.
- **Q11:** the M1 remote is enough.
- **Q12:** the defaults as recommended.
- **Q13:** the code owner as in `home-assistant-robot-vacuum-map`
  (`@rodrigoscna`); the Marketplace catalog one month after v1.0.0.
- **Q14:** no other TVs.
- **Q15:** the README alone until v1.0.0.
- **Q16:** keep the order, with the spike V13 during M2.
- **Q17:** reuse the fork's IP Control token (option A), copied over SSH from
  Home Assistant's storage without printing it.
- **Q18:** continue through M1 even if core gains IP Control, then look again
  before M3.

**Q1. The integration's domain and name.** The domain is in every entity's
unique ID, in the folder name and in the Marketplace link; it cannot change
after the first release.

- Options: `smart_tv` with the name "Smart TV"; `samsung_smart_tv` with "Samsung
  Smart TV"; something else.
- `smart_tv` follows the organization's pattern
  (`home-assistant-robot-vacuum-map` is `robot_vacuum_map`, "Robot Vacuum Map").
  It is free in core, whose Samsung domains are `samsung`, `samsung_exlink`,
  `samsung_infrared` and `samsungtv`, and free among the 6,688 integrations of
  the Marketplace catalog on 2026-12-22. It also leaves the door open to other
  brands and keeps a trademark out of our name.
- **Recommendation: `smart_tv` and "Smart TV".**

**Q2. Onboarding the repository in the organization.** The repository arrived
with GitHub's defaults ([16.7](#167-organization-defaults-and-onboarding)).

- Who applies the settings, the `Default` ruleset and CodeQL: Rodrigo, or the
  agent account if it has the admin role?
- Is a "Smart TV" project wanted, as each other product has, and is it public
  like theirs?
- **Recommendation:** yes to both, with the precedent's settings copied one for
  one; the agent prepares the exact list and the one-line pull request to
  `kanso-labs/renovate`, and Rodrigo applies what needs an owner.

**Q3. The licence.** **Recommendation: MIT**, the organization's `LICENSE.md`
byte for byte. It is what every `kanso-labs` repository carries, and a
from-scratch work has no other copyright holder to name. This is a confirmation
more than a question.

**Q4. Supervised tests on the real TV.** The brief allowed one read of the REST
information and nothing else. The plan needs more, each time with somebody in
front of the TV:

- reading the TV with the token the fork already holds, and, only if
  [Q17](#20-open-questions-for-rodrigo) says so, pairing a new controller with a
  prompt to accept. On a TV that keeps one token, that pairing signs the fork
  out until the fork is paired again;
- turning the TV off and on a number of times;
- **one night with the fork's entry disabled**, for V1, during which the "Luzes
  da TV" automations do not run;
- reading and, in M3, writing picture settings.
- **Recommendation:** approve the list of
  [section 15.5](#155-live-verification-list-for-the-q70c) as written: the
  read-only half of V17 first, then V1 on the first convenient night, both
  before any integration code is written.

**Q5. Our own protocol clients, or the `samsungtvws` library?**

- The library is what core uses for the remote channel. It has no released IP
  Control client (an open pull request adds one), it is LGPL-3.0, and its
  release rhythm is not ours.
- Our own clients are a few hundred lines each, asyncio from the start, with the
  one-request-at-a-time rule and the error mapping this plan needs, and they
  leave the manifest without requirements.
- **Recommendation: our own**, as [section 10.3](#103-protocol-clients)
  describes.

**Q6. The test package.** The brief names
`pytest-homeassistant-custom-component`. Home Assistant now publishes its own
harness, `pytest-homeassistant`, versioned as the release it tests against; the
community package stopped at Home Assistant 2026.10 and the two cannot be
installed together. The precedent already uses the official one.
**Recommendation: `pytest-homeassistant`.**

**Q7. Three additions to the precedent's tooling:** mypy in strict mode,
pre-commit, and `ruff format`. The brief asks for the first two; the third is
there because, unlike the precedent, no upstream dictates our formatting.
**Recommendation: all three**, with CI calling the tools directly and pre-commit
mirroring them locally.

**Q8. The minimum Home Assistant version.** **Recommendation: 2026.12.0**, in
`hacs.json`. It is what Rodrigo runs, the plan uses APIs that arrived during
2026, and there is no installed base to keep compatible. It moves up only when a
new API is needed.

**Q9. The cut-over from the fork, and entity IDs.**

- When: at v0.1.0, which has power, state, volume, mute and inputs but no apps
  and no picture settings; or later, at the end of M2 or M3.
- Does Rodrigo's installation already set entity IDs from the device and entity
  names only, or does it use Home Assistant's default, which puts the area
  first?
- **Recommendation:** cut over at v0.1.0 if what is used every day is power,
  volume and inputs, which is what the automations need; otherwise keep the fork
  until the missing piece ships and test ours beside it under the temporary
  name. Either way follow the order of
  [section 18.7](#187-migration-from-the-fork). Tell us which features of the
  fork are in real use. With a shared token
  ([Q17](#20-open-questions-for-rodrigo)) the cut-over can be tried and undone
  without anybody touching the TV.

**Q10. The tuner.** The fork lists and switches broadcast channels. Is the TV's
own tuner used at all? **Recommendation: assume not**, and leave channels out
until someone asks.

**Q11. Is the M1 remote enough for a while?** In M1 `remote.tv` sends only the
keys IP Control knows (power, volume, navigation, home, back, input, a few
more). Every other key arrives with the second pairing in M2. **Recommendation:
yes**, ship M1 without the second pairing.

**Q12. What is on by default.**

- Picture mode and backlight enabled; the other picture numbers and all expert
  settings disabled until turned on. **Recommended.**
- The "IP Control" connectivity sensor: diagnostic, enabled, because its history
  is the evidence for R1. **Recommended.**
- Apps as entries of the source list, limited to the ones chosen in the options.
  **Recommended.**

**Q13. The code owner, and the catalog.**

- The manifest's `codeowners`: `@rodrigoscna`, as in the precedent's manifest,
  or another account.
- Listing in the Marketplace catalog needs a pull request to `hacs/default` from
  a personal account, and brings users, issues and support for TVs we do not
  own.
- **Recommendation:** `@rodrigoscna`; decide on the catalog after v1.0.0 has run
  for a month at home. Until then the integration installs from its link.

**Q14. Other TVs.** Is there another Samsung TV at home, or a Frame, that should
shape the design now? **Recommendation: assume none.** The design keeps models
apart through learned capabilities, and Art Mode stays out.

**Q15. Where the documentation lives.** The README is what the manifest links to
and what the Marketplace shows. The robot vacuum map also has pages on
docs.kansolabs.org, and the organization's bug report form is generic.

- **Recommendation:** the README alone until v1.0.0, in English, with the
  interface in English and Portuguese. At v1.0.0, add the pages on the
  documentation site, and consider a bug report form of our own that asks for
  the diagnostics file, the TV model and its firmware (an override of the
  organization's form, to be declared in `AGENTS.md`).

**Q16. The order after M1.** The plan goes remote and apps (M2), picture and
sound settings (M3), quick settings (M4). Sound mode and game mode, which IP
Control does not give on this TV, are only in M4. **Recommendation: keep the
order**, but run the spike V13 early, during M2: it costs an hour and tells
whether M4 can deliver those two at all.

**Q17. Use the token the fork already has, or pair anew?** Four other projects
report Samsung TVs that keep a single IP Control token: a new pairing signs the
previous controller out. If the Q70C is one of them, pairing our capture script
or our integration takes the TV away from the fork, which is the only thing that
turns it on today, until the fork is paired again.

- Option A: reuse the fork's token. Rodrigo copies it once from Home Assistant's
  storage into a local file (for the capture script) and types it into our setup
  (for the integration). No prompt, nothing is signed out, going back to the
  fork is immediate. The cost is that a secret is handled by hand, once.
- Option B: pair anew, supervised. One prompt each for the capture script and
  for our integration, and after each one the fork may need its own pairing step
  again.
- Either way item V17 is run first, read-only, to learn which kind of TV this
  is. If it keeps several tokens, the question disappears and we pair normally.
- **Recommendation: option A** until V17 has an answer, with the optional token
  field built into the setup step in M1
  ([section 10.7](#107-pairing-and-tokens)). It is the only way to test and to
  cut over that can be undone at any moment.

**Q18. If core's own integration learns IP Control, do we continue?** A library
pull request for it is open, and its author intends to bring it into core's
`samsungtv` ([risk R15](#19-risks)). There is no date.

- Core would then cover power and inputs for this TV. It would not cover picture
  and sound settings, the quick settings channel, the TV's own input names, or
  the naming and translations wanted here.
- **Recommendation:** continue through M1 whatever happens, because power is
  needed now and M0's measurements are needed by anyone. Look again before M3:
  if core has power and inputs by then, either stop at what core lacks, or keep
  ours for the single-client design and the settings. Not a decision for today;
  only a signal wanted, if Rodrigo would rather wait for core.

## 21. References

**The integration in use and its origins**

- [TheFab21/ha-samsungtv-smart at 9.19.0](https://github.com/TheFab21/ha-samsungtv-smart/tree/9.19.0),
  and its
  [`IP_Control_Protocol_Reference.md`](https://github.com/TheFab21/ha-samsungtv-smart/blob/9.19.0/IP_Control_Protocol_Reference.md)
- [ollo69/ha-samsungtv-smart](https://github.com/ollo69/ha-samsungtv-smart)
- [Home Assistant core, `samsungtv` at 2026.12.3](https://github.com/home-assistant/core/tree/2026.12.3/homeassistant/components/samsungtv),
  its
  [user documentation](https://www.home-assistant.io/integrations/samsungtv/),
  and [core issue 166226](https://github.com/home-assistant/core/issues/166226)
- [xchwarze/samsung-tv-ws-api](https://github.com/xchwarze/samsung-tv-ws-api)
  and its
  [pull request 236](https://github.com/xchwarze/samsung-tv-ws-api/pull/236)

**Other integrations and libraries** (section 6; read on 2026-12-22)

- With an IP Control client:
  [anjulahettige/home-assistant-samsung-tv-ip-control](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control)
  ([architecture](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control/blob/main/docs/ARCHITECTURE.md),
  [troubleshooting](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control/blob/main/docs/TROUBLESHOOTING.md),
  [compatibility](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control/blob/main/docs/COMPATIBILITY.md)),
  [molhamalnasr/samsung-tizen-local](https://github.com/molhamalnasr/samsung-tizen-local)
  ([limitations](https://github.com/molhamalnasr/samsung-tizen-local/blob/main/docs/LIMITATIONS.md),
  [protocol](https://github.com/molhamalnasr/samsung-tizen-local/blob/main/docs/PROTOCOL.md)),
  [ZainAjam/SamsungSmartTVLocal](https://github.com/ZainAjam/SamsungSmartTVLocal),
  [iloveicedgreentea/py-samsungtv](https://github.com/iloveicedgreentea/py-samsungtv),
  [NickWaterton/samsung-tv-ws-api](https://github.com/NickWaterton/samsung-tv-ws-api)
  ([power state](https://github.com/NickWaterton/samsung-tv-ws-api/blob/master/docs/power-state.md))
- Other local approaches:
  [mbillow/localthings](https://github.com/mbillow/localthings)
  ([TV page](https://github.com/mbillow/localthings/blob/main/docs/samsung-tv.md)),
  [Mrslimon/samstream](https://github.com/Mrslimon/samstream)
  ([setup](https://github.com/Mrslimon/samstream/blob/main/docs/setup.md),
  [reference](https://github.com/Mrslimon/samstream/blob/main/docs/reference.md),
  [troubleshooting](https://github.com/Mrslimon/samstream/blob/main/docs/troubleshooting.md),
  [forum announcement](https://community.home-assistant.io/t/i-made-a-samsung-tv-integration-that-knock-off-smartthing-and-control-it-fully-local-puts-your-cameras-and-alerts-on-the-screen-with-reverse-engineered-local-control/1036593))
- On the remote and art channels:
  [andrewgbooth/ha-samsung-frame](https://github.com/andrewgbooth/ha-samsung-frame),
  [bonzanni/ha-samsung-tv-frame](https://github.com/bonzanni/ha-samsung-tv-frame)
  ([`AGENTS.md`](https://github.com/bonzanni/ha-samsung-tv-frame/blob/main/AGENTS.md)),
  [danalec/ha-samsungtv](https://github.com/danalec/ha-samsungtv)
- Older, dormant or out of scope:
  [jaruba/ha-samsungtv-tizen](https://github.com/jaruba/ha-samsungtv-tizen),
  [sermayoral/ha-samsungtv-encrypted](https://github.com/sermayoral/ha-samsungtv-encrypted),
  [kjanko/samsung-homeassistant-soundbar](https://github.com/kjanko/samsung-homeassistant-soundbar),
  [magnetgrouplabs/QuietThings](https://github.com/magnetgrouplabs/QuietThings),
  [JackJPowell/uc-intg-samsungtv](https://github.com/JackJPowell/uc-intg-samsungtv),
  the [openHAB binding](https://www.openhab.org/addons/bindings/samsungtv)
- Home Assistant core's hardware integrations:
  [`samsung_exlink`](https://www.home-assistant.io/integrations/samsung_exlink/),
  [`samsung_infrared`](https://www.home-assistant.io/integrations/samsung_infrared/);
  and its generic DLNA renderer,
  [`dlna_dmr`](https://www.home-assistant.io/integrations/dlna_dmr/)
- Community forum:
  [SmartThings charging for API access](https://community.home-assistant.io/t/smartthings-charging-for-api-access-as-of-december-15th-2026/1032782)

**Samsung and protocol documents**

- [Samsung, Consumer IP Control worksheet](https://image-us.samsung.com/SamsungUS/samsungbusiness/tv-ci-resources/Samsung-IP-Control.pdf)
- [Samsung, IP Command List 2023](https://image-us.samsung.com/SamsungUS/samsungbusiness/resources/pdfs/ip-command-list/IP-Command-List_2023.pdf)
- [JSON-RPC 2.0 specification](https://www.jsonrpc.org/specification)
- [DIAL protocol specification](http://www.dial-multiscreen.org/dial-protocol-specification)
- [UPnP specifications](https://openconnectivity.org/developer/specifications/upnp-resources/upnp/)
- [Wake-on-LAN](https://en.wikipedia.org/wiki/Wake-on-LAN), and Home Assistant's
  [`wake_on_lan`](https://www.home-assistant.io/integrations/wake_on_lan/)

**Home Assistant developer documentation** (all at
<https://contributors.home-assistant.io>)

- Integrations:
  [file structure](https://contributors.home-assistant.io/core/integrations/file-structure/),
  [config entries](https://contributors.home-assistant.io/core/integrations/config-entries/),
  [config flow](https://contributors.home-assistant.io/core/integrations/config-flow/),
  [options flow](https://contributors.home-assistant.io/core/integrations/options-flow/),
  [reauthentication and reconfigure](https://contributors.home-assistant.io/core/integrations/reauth-reconfigure/),
  [setup failures](https://contributors.home-assistant.io/core/integrations/setup-failures/),
  [fetching data](https://contributors.home-assistant.io/core/integrations/fetching-data/),
  [network discovery](https://contributors.home-assistant.io/core/integrations/network-discovery/),
  [actions](https://contributors.home-assistant.io/core/integrations/actions/),
  [diagnostics](https://contributors.home-assistant.io/core/integrations/diagnostics/),
  [repairs](https://contributors.home-assistant.io/core/integrations/repairs/),
  [categories](https://contributors.home-assistant.io/core/integrations/categories/),
  [connectivity](https://contributors.home-assistant.io/core/integrations/connectivity/)
- Entities:
  [naming](https://contributors.home-assistant.io/core/entities/naming/),
  [media player](https://contributors.home-assistant.io/core/entities/media-player/),
  [remote](https://contributors.home-assistant.io/core/entities/remote/)
- Quality scale:
  [overview](https://contributors.home-assistant.io/core/quality-scale/),
  [rules](https://contributors.home-assistant.io/core/quality-scale/rules/),
  [tiers](https://contributors.home-assistant.io/core/quality-scale/tiers/),
  [the quality scale file](https://contributors.home-assistant.io/core/quality-scale/quality-scale-file/)
- [Tests](https://contributors.home-assistant.io/core/development/tests/)
- Marketplace:
  [how it works](https://contributors.home-assistant.io/marketplace/how-it-works/),
  [integration guide](https://contributors.home-assistant.io/marketplace/guides/integrations/),
  [testing guide](https://contributors.home-assistant.io/marketplace/guides/testing/),
  [catalog guide](https://contributors.home-assistant.io/marketplace/guides/catalog/),
  [repository structure](https://contributors.home-assistant.io/marketplace/reference/repository-structure/),
  [`hacs.json`](https://contributors.home-assistant.io/marketplace/reference/hacs-json/),
  [validation](https://contributors.home-assistant.io/marketplace/reference/validation/),
  and the
  [user documentation](https://www.home-assistant.io/integrations/marketplace/)
- Developer blog, 2026:
  [config entry listener and reloading](https://contributors.home-assistant.io/blog/2026/05/07/config-entry-listener-together-with-reloading-methods/),
  [central abort reasons](https://contributors.home-assistant.io/blog/2026/09/28/central-config-flow-abort-reasons/),
  [Probatio](https://contributors.home-assistant.io/blog/2026/09/30/probatio-validation-engine/),
  [entity lifecycle hooks](https://contributors.home-assistant.io/blog/2026/10/12/new-entity-lifecycle-hooks/),
  [device info class](https://contributors.home-assistant.io/blog/2026/10/13/device-info-class/),
  [flow results require a step ID](https://contributors.home-assistant.io/blog/2026/10/23/flow-results-require-step-id/),
  [issue registry](https://contributors.home-assistant.io/blog/2026/10/28/issue-registry-refresh/),
  [`UpdateFailedUnreachable`](https://contributors.home-assistant.io/blog/2026/11/13/update-failed-unreachable/),
  [README sections left out of the Marketplace](https://contributors.home-assistant.io/blog/2026/11/25/leave-readme-sections-out-of-the-marketplace/),
  [new integrations go to the Marketplace](https://contributors.home-assistant.io/blog/2026/12/01/new-integrations-go-to-the-marketplace/),
  [Marketplace connectivity](https://contributors.home-assistant.io/blog/2026/12/03/marketplace-connectivity/),
  [diagnostics keys to redact](https://contributors.home-assistant.io/blog/2026/12/04/diagnostics-issues-to-redact/),
  [platform constants](https://contributors.home-assistant.io/blog/2026/12/18/platform-constants/)

**Tooling**

- [aiohttp, advanced client usage](https://docs.aiohttp.org/en/stable/client_advanced.html)
  (certificate fingerprints)
- Home Assistant core,
  [`update_coordinator.py` at 2026.12.3](https://github.com/home-assistant/core/blob/2026.12.3/homeassistant/helpers/update_coordinator.py)
- [uv](https://docs.astral.sh/uv/)
- [`pytest-homeassistant` on PyPI](https://pypi.org/project/pytest-homeassistant/)
- [release-please, manifest configuration](https://github.com/googleapis/release-please/blob/main/docs/manifest-releaser.md)
- GitHub:
  [default community health files](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file),
  [Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)

**Kanso Labs**

- [kanso-labs/home-assistant-smart-tv](https://github.com/kanso-labs/home-assistant-smart-tv),
  this repository
- [kanso-labs/home-assistant-robot-vacuum-map](https://github.com/kanso-labs/home-assistant-robot-vacuum-map),
  the precedent, and its
  [`AGENTS.md`](https://github.com/kanso-labs/home-assistant-robot-vacuum-map/blob/main/AGENTS.md)
- [kanso-labs/.github](https://github.com/kanso-labs/.github#readme):
  [`CONVENTIONS.md`](https://github.com/kanso-labs/.github/blob/main/CONVENTIONS.md),
  [`PROJECTS.md`](https://github.com/kanso-labs/.github/blob/main/PROJECTS.md),
  [`labels.yaml`](https://github.com/kanso-labs/.github/blob/main/labels.yaml),
  [`renovate-config.json`](https://github.com/kanso-labs/.github/blob/main/renovate-config.json)
- [kanso-labs/actions](https://github.com/kanso-labs/actions#readme), and its
  [`_release-please.yaml`](https://github.com/kanso-labs/actions/blob/v4.9.1/.github/workflows/_release-please.yaml)
  at v4.9.1
- [`config.js` of kanso-labs/renovate](https://github.com/kanso-labs/renovate/blob/main/config.js)
- docs.kansolabs.org:
  [commits and releases](https://docs.kansolabs.org/engineering/commits-and-releases),
  [Renovate](https://docs.kansolabs.org/engineering/renovate),
  [project tracking](https://docs.kansolabs.org/engineering/project-tracking)
