# Manual test checklist

What only a real TV can show. Run the sections of the layers that a release
changes, before that release, with somebody in front of the TV. Every item names
its expected result; tick it with the kind of evidence it rests on, as
`docs/protocol.md` defines them: read back, or seen on the screen.

## Before starting

- [ ] IP Remote and Power On with Mobile are on, in the TV's expert network
      settings.
- [ ] Any other integration's entry for this TV is disabled: two controllers may
      disturb each other's connections on port 1516.
- [ ] It is known whether this TV keeps one token, and therefore whether pairing
      signs another controller out. If that is not known, use an existing token
      and leave out the items marked **pairs**.

## Setup

- [ ] A wrong address ends the flow with "Nothing answered at this address".
- [ ] With the TV in standby, the second step says that the TV is off. Turned
      on, the same form goes on.
- [ ] The second step names every other integration set up for this TV.
- [ ] A wrong access token shows "The TV does not recognize this access token",
      and nothing appears on the TV.
- [ ] An existing access token creates the entry, and nothing appears on the TV.
- [ ] With IP Remote off, the second step says where to turn it on.
- [ ] **Pairs.** The question appears on the TV, and "Allow" creates the entry.
- [ ] **Pairs.** Left unanswered, the question goes away, the form says that the
      TV did not get an "Allow", and trying again works.
- [ ] Adding the same TV again ends with "This TV is already set up".
- [ ] After Home Assistant restarts with the TV in standby, the entry loads.

## Power

- [ ] `media_player.turn_off`: the state is `off` at once and stays off, and the
      screen goes dark.
- [ ] `media_player.turn_on` after 30 s, 10 minutes, 1 hour and a night in
      standby: the screen comes on. The state is `on` within a few seconds, or
      within 90 s when the TV leaves the network while it starts.
- [ ] While the TV is starting, `media_player.volume_set` fails at once with
      "The TV is still starting", and a second `turn_on` changes nothing.
- [ ] `media_player.select_source` with HDMI 2 while the TV is off: the TV comes
      up and is still on HDMI 2 half a minute later, after the screen that it
      opens by itself.
- [ ] The same, with HDMI 3 chosen on the TV's own remote as soon as the picture
      appears: the TV stays on HDMI 3.
- [ ] Turned off and on with the TV's own remote: Home Assistant follows within
      12 s each way.
- [ ] After a night in standby, the history of the media player shows no "on".
- [ ] Unplugged for five minutes: the state is `off`, with one line in the log.
      Plugged in again, it recovers without a reload.
- [ ] After Home Assistant restarts with the TV in standby, the state is `off`
      and `turn_on` works.

## Volume and inputs

- [ ] With the TV's own speakers, the volume set to 10 and to 25: the TV shows
      the same number.
- [ ] Volume changed with the TV's own remote appears within 10 s.
- [ ] Mute on and off.
- [ ] With a receiver on the optical output, there is no volume slider and no
      mute, and the volume buttons still work. Both are back when the sound
      output is the TV's own speakers.
- [ ] Each connected input can be selected, and `source` follows a change made
      with the TV's own remote.
- [ ] An input with nothing connected fails with "The TV refused".
- [ ] A volume command while the TV is off fails with "The TV is off".

## Remote and IP Control

- [ ] `remote.send_command` with KEY_HOME, then KEY_RIGHT three times (by
      `num_repeats`), then KEY_RETURN: seen on the screen, in that order.
- [ ] The keys that nobody has pressed on a Q70C yet, one at a time, with what
      each does: KEY_ENTER, KEY_PLAY, KEY_PAUSE, KEY_STOP, KEY_FF, KEY_REWIND,
      KEY_0 to KEY_9, KEY_MINUS, KEY_CAPTION, the four colours, KEY_CHUP,
      KEY_CHDOWN, KEY_VOLUP, KEY_VOLDOWN and, last, KEY_POWER.
- [ ] The TV turned off with its own remote in the middle of a long run of keys
      (KEY_RIGHT, `num_repeats: 60`): the action fails with "The TV is off"
      within about 5 s, and the TV stays off.
- [ ] KEY_POWER right after the TV was turned off with its own remote: "The TV
      is off", and it stays off.
- [ ] An unknown key fails with the list of the keys there are.
- [ ] "IP Control" is on. With IP Remote disabled in the TV's menu it is off
      within 20 s, or a little over a minute in standby.

## Reauthentication and reconfiguration

- [ ] **Pairs.** With the entry of Home Assistant removed from the TV's list of
      devices (note the name that it has there), the integration asks to connect
      again within a minute, the media player is unavailable and "IP Control" is
      off. Connecting again brings every entity back under its old ID.
- [ ] On a test instance, with a wrong fingerprint in the entry: the integration
      asks about the certificate, with both on the screen. Continuing brings
      everything back, and nothing appears on the TV.
- [ ] Reconfigure, change the address: the same address is accepted, and the
      address of another device is refused.
- [ ] **Pairs.** Reconfigure, connect again: the question appears on the TV, and
      "Allow" ends the flow. The TV's controls in Home Assistant work after it.
- [ ] **Pairs.** Closed the browser right after **Allow**, before the flow said
      that it was done: the TV still takes commands after a restart of Home
      Assistant.

## Device

- [ ] The device shows the model, the model ID, the firmware and the MAC address
      that the TV's own menu shows.

## Diagnostics

- [ ] The file downloaded from the entry's menu holds what the TV last answered,
      and lists by domain every other integration that is set up for this TV.
- [ ] Searched for the token, the certificate's fingerprint, the TV's address,
      MAC address, UUID, serial number and name, and the address in
      `developerIP`, it holds none of them.
- [ ] Every field that shows a value is one that anybody may read. The others
      say `**REDACTED**` and a type.

## Translations

- [ ] With the profile in Portuguese, no English text appears in the flow or the
      errors; with the profile in English, no Portuguese.
- [ ] The Portuguese names of the TV's menus and buttons are the ones the TV
      shows.

## README

- [ ] Followed from the start by somebody who has not set the integration up
      before: every menu, on the TV and in Home Assistant, is where it says.
- [ ] After **Removal**, the TV's list of devices has no entry of Home
      Assistant, under any name.
