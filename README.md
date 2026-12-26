# Smart TV

A Home Assistant integration that controls a Samsung Smart TV over the local
network, with no cloud: power, state, volume and inputs first, then the full
remote, apps, and picture and sound settings. It is written from scratch, with
the domain `smart_tv`.

This is a work in progress. A TV can be added and paired with, and is a media
player and a remote: power, volume, mute, inputs and keys. When the TV no longer
accepts Home Assistant, the integration asks to connect again, and Reconfigure
changes the address of the TV. The work is tracked on the
[Kanso Labs project](https://github.com/orgs/kanso-labs/projects/12).

## Diagnostics

The menu of the integration's entry offers a diagnostics file to attach to an
[issue](https://github.com/kanso-labs/home-assistant-smart-tv/issues). It says
what the TV answered last, but it shows a value only where the field is known to
be harmless, such as the model, the firmware, the power state and the volume. Of
every other field it has the name and the type, for example
`"serialNumber": "**REDACTED** (text)"`.

So a field that only your model has shows no value. If it looks as if it matters
to your issue, add its value by hand, after checking that it says nothing
private.

## Known limitations

- When another TV has answered at the address of yours, the entry stays
  unavailable until your TV says its ID again on REST. If REST stays silent
  after that, reload the integration.
- A TV turned on with its own remote is shown as off while one of its two
  interfaces, REST or IP Control, does not answer, for example with IP Remote
  turned off in the TV's menu
  ([#118](https://github.com/kanso-labs/home-assistant-smart-tv/issues/118)).
