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

## Known limitations

- A TV turned on with its own remote is shown as off while one of its two
  interfaces, REST or IP Control, does not answer, for example with IP Remote
  turned off in the TV's menu
  ([#118](https://github.com/kanso-labs/home-assistant-smart-tv/issues/118)).
