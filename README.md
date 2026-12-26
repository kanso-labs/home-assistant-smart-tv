# Smart TV

<!-- ha-marketplace:exclude-start -->

[![Lint][lint-shield]][lint-workflow] [![Test][test-shield]][test-workflow]
[![Release][release-shield]][release] [![License][license-shield]](./LICENSE.md)

<!-- ha-marketplace:exclude-end -->

A Home Assistant integration that controls a
[Samsung Smart TV](https://www.samsung.com/tvs/) over the local network, with no
cloud and no Samsung account. It turns the TV on and off, sets the volume,
mutes, changes the input and presses the keys of the remote. It also follows
what somebody does with the TV's own remote.

It uses **IP Control**, an interface that Samsung makes for control systems and
that some of its TVs with Tizen have. The TV answers there in standby too, which
is how it can be turned on without Wake-on-LAN.

Apps, picture and sound settings, and the keys that IP Control does not have are
planned, on the
[project's board](https://github.com/orgs/kanso-labs/projects/12).

## Supported TVs

| TV                                   | State                                                      |
| ------------------------------------ | ---------------------------------------------------------- |
| Q70C, 2023 (`QN65Q70CAGXZD`)         | Measured by this project; the integration is written on it |
| Other Samsung TVs with **IP Remote** | Should work, and nobody has told us yet                    |
| Samsung TVs without Tizen            | Not supported                                              |

If the TV's menu has no **IP Remote** (step 1 below), the model may not have IP
Control, and this integration cannot control it. If you try another model,
[tell us](https://github.com/kanso-labs/home-assistant-smart-tv/issues) how it
went, with the diagnostics file.

## Installation

It needs Home Assistant 2026.12 or later.

### Prepare the TV

1. On the TV, open **Settings > All Settings > Connection > Network > Expert
   Settings**. Turn on **Power On with Mobile**, and then **IP Remote**.
2. Connect the TV to the same network as Home Assistant. An address that does
   not change is best; most routers can reserve one.
3. Is another system controlling this TV, such as another integration? Some TVs
   keep only one permission for IP Control, and giving it to Home Assistant
   signs the other system out. If you want both, find the other system's access
   token: the setup can use it instead of asking for a new one. Have only one of
   them running at a time, because they can disturb each other's connections.

### Install the integration

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=kanso-labs&repository=home-assistant-smart-tv&category=integration)

Or add it by hand: under **Settings > Marketplace**, select **Add from link**
and enter `kanso-labs/home-assistant-smart-tv`. Then install **Smart TV**. Home
Assistant asks you to connect a GitHub account the first time that you add a
repository from a link.

### Add the TV

[![Open your Home Assistant instance and start setting up Smart TV.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=smart_tv)

1. Turn the TV on, and leave it on an input or a channel, not on its home
   screen.
2. Under **Settings > Devices & services**, select **Add integration** and
   choose **Smart TV**. Enter the TV's address.
3. Continue, and look at the TV: it asks for permission to connect. Choose
   **Allow** with its remote within about 30 seconds. Do not choose Deny: after
   two times, the TV may stop asking.

What the setup asks for:

| Field            | What it is                                                                                                                                                                           |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Address**      | The TV's IP address or host name. The IP address is in the TV's network settings.                                                                                                    |
| **Name**         | What to call the TV in Home Assistant. Optional: without it, the name that the TV gives itself is used.                                                                              |
| **Access token** | Under **Use an existing access token**. An IP Control token that the TV already gave to another system. Optional: with it, the TV asks nothing; without it, the TV is asked for one. |

There are no options to set afterwards.

### Change the address, or connect again

On the integration's page, open the entry's menu and select **Reconfigure**. It
takes a new address, or connects to the TV again.

When the TV no longer accepts Home Assistant, the integration says so by itself,
under **Settings > Devices & services**. It also asks you before it sends
anything to a TV whose certificate has changed.

## Entities

| Entity                     | What it does                                                                               |
| -------------------------- | ------------------------------------------------------------------------------------------ |
| Media player               | Power, volume, mute and input                                                              |
| Remote                     | Power, and the keys of the remote                                                          |
| IP Control (binary sensor) | Whether the TV's IP Control answers to Home Assistant. For finding out why something fails |

The media player and the remote have the name of the TV. The TV is asked every
10 seconds, so a change made with its own remote takes about that long to show.
A TV that is unplugged is shown as off.

## Actions

The integration adds no actions of its own. Home Assistant's actions work like
this:

| Action                                     | Notes                                                                                                                                                                                |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `media_player.turn_on`, `remote.turn_on`   | Ends when the TV can take commands: after a few seconds, or up to 90 when the TV restarts its network. Until then, any other action fails with "The TV is still starting".           |
| `media_player.turn_off`, `remote.turn_off` | Ends when the TV is off.                                                                                                                                                             |
| `media_player.volume_set`, `volume_mute`   | Not available while the sound goes to a receiver on the optical output, because the TV does not control its volume.                                                                  |
| `media_player.volume_up`, `volume_down`    |                                                                                                                                                                                      |
| `media_player.select_source`               | `TV` and `HDMI 1` to `HDMI 4`. It turns the TV on first if it is off. The TV refuses an input with nothing connected.                                                                |
| `remote.send_command`                      | Presses keys, one after another. `num_repeats` goes up to 255 and `delay_secs` up to 60. `hold_secs` is refused, because IP Control can only press. It ends if the TV is turned off. |

An action that fails says why. While the TV is off, the volume, mute and the
keys fail, and nothing is sent to it.

This turns the TV on, shows HDMI 1 and lowers the volume:

```yaml
actions:
  - action: media_player.select_source
    target:
      entity_id: media_player.living_room_tv
    data:
      source: HDMI 1
  - action: media_player.volume_set
    target:
      entity_id: media_player.living_room_tv
    data:
      volume_level: 0.15
```

### Keys

`remote.send_command` knows these keys, and the names that the TV itself uses
for them, such as `cursorUp`:

- **Moving**: `KEY_UP`, `KEY_DOWN`, `KEY_LEFT`, `KEY_RIGHT`, `KEY_ENTER`,
  `KEY_RETURN`, `KEY_EXIT`, `KEY_HOME`, `KEY_MENU`
- **Playing**: `KEY_PLAY`, `KEY_PAUSE`, `KEY_STOP`, `KEY_REWIND`, `KEY_FF`,
  `KEY_CAPTION`
- **Channels and volume**: `KEY_CHUP`, `KEY_CHDOWN`, `KEY_VOLUP`, `KEY_VOLDOWN`
- **Numbers**: `KEY_0`, `KEY_1`, `KEY_2`, `KEY_3`, `KEY_4`, `KEY_5`, `KEY_6`,
  `KEY_7`, `KEY_8`, `KEY_9`, `KEY_MINUS`
- **Colours**: `KEY_RED`, `KEY_GREEN`, `KEY_YELLOW`, `KEY_CYAN` (the blue one)
- **Power**: `KEY_POWER`, which is only sent to a TV that is on. To turn the TV
  on, use `remote.turn_on`.

```yaml
action: remote.send_command
target:
  entity_id: remote.living_room_tv
data:
  command:
    - KEY_HOME
    - KEY_RIGHT
    - KEY_ENTER
```

## Known limitations

- **A TV can sleep too deeply to be turned on.** The Q70C answers for hours in
  standby, but some models are said to leave the network about a minute after
  they are turned off. Those cannot be turned on over the network.
- **One controller at a time.** Two systems that use IP Control on one TV can
  disturb each other, and on some TVs only the last one that was given
  permission stays connected.
- **A TV that turns on opens its own screen.** The Q70C opens Samsung TV Plus 5
  to 10 seconds after it comes on, and that may take the place of an input
  selected just before.
- **With a receiver on the optical output**, the TV reports no volume and
  refuses to set one or to mute.
- **A TV turned on with its own remote is shown as off** while REST, one of its
  two interfaces, does not answer, until it is turned on from Home Assistant
  too. While IP Control does not answer, it stays off.
  ([#118](https://github.com/kanso-labs/home-assistant-smart-tv/issues/118)).
- **When another TV has answered at the address of yours**, the entry stays
  unavailable until your TV says its ID again on REST. If REST stays silent
  after that, reload the integration.
- **Keys cannot be held down**, and most of them have not been tried on a real
  TV yet.

[docs/limitations.md](docs/limitations.md) has what each of these rests on.

## Troubleshooting

- **The TV asks nothing.** Close its home screen and try again. If it has
  stopped asking, look for Home Assistant in the TV's list of devices and remove
  it.
- **"IP Control" is off.** Look at the TV's **IP Remote** setting, and see that
  the TV is plugged in and connected.
- **Anything else**: open an
  [issue](https://github.com/kanso-labs/home-assistant-smart-tv/issues) with the
  diagnostics file, from the menu of the integration's entry, and with what the
  log says after this in `configuration.yaml`:

  ```yaml
  logger:
    logs:
      custom_components.smart_tv: debug
  ```

### What the diagnostics file shows

It says what the TV answered last, but it shows a value only where the field is
known to be harmless, such as the model, the firmware, the power state and the
volume. Of every other field it has the name and the type, for example
`"serialNumber": "**REDACTED** (text)"`.

So a field that only your model has shows no value. If it looks as if it matters
to your issue, add its value by hand, after checking that it says nothing
private.

## Removal

1. Under **Settings > Devices & services**, open **Smart TV**, and select
   **Delete** in the menu of the entry.
2. To uninstall it too, open **Smart TV** in the Marketplace, uninstall it, and
   restart Home Assistant when it asks.
3. On the TV, remove Home Assistant from the list of devices, if it is there,
   and turn off **IP Remote** if nothing else uses it.

<!-- ha-marketplace:exclude-start -->

## Development

`mise install` puts the Python and uv that [`.tool-versions`](.tool-versions)
pins on the path. Then:

```shell
uv sync                       # the dependencies
uv run pre-commit install     # the Git hooks, once per clone
uv run pytest                 # the tests, against a fake TV
uv run pre-commit run --all-files
```

[AGENTS.md](./AGENTS.md) is the working reference, for people and coding agents
alike. Read its clean-room rule before writing any code.
[docs/protocol.md](docs/protocol.md) holds what was measured on a real TV, and
[docs/manual-test-checklist.md](docs/manual-test-checklist.md) what to check on
one before a release.

Issues and pull requests are welcome. The organization's
[contributing guide](https://github.com/kanso-labs/.github/blob/main/CONTRIBUTING.md)
covers how to report, propose and submit, and participation is governed by its
[code of conduct](https://github.com/kanso-labs/.github/blob/main/CODE_OF_CONDUCT.md).

## License

[MIT](./LICENSE.md). This project is not affiliated with Samsung or with Home
Assistant.

[license-shield]: https://img.shields.io/badge/license-MIT-blue.svg
[lint-shield]:
  https://github.com/kanso-labs/home-assistant-smart-tv/actions/workflows/lint.yaml/badge.svg?branch=main
[lint-workflow]:
  https://github.com/kanso-labs/home-assistant-smart-tv/actions/workflows/lint.yaml
[release]: https://github.com/kanso-labs/home-assistant-smart-tv/releases/latest
[release-shield]:
  https://img.shields.io/github/v/release/kanso-labs/home-assistant-smart-tv
[test-shield]:
  https://github.com/kanso-labs/home-assistant-smart-tv/actions/workflows/test.yaml/badge.svg?branch=main
[test-workflow]:
  https://github.com/kanso-labs/home-assistant-smart-tv/actions/workflows/test.yaml

<!-- ha-marketplace:exclude-end -->
