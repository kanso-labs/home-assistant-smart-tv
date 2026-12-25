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

## Translations

- [ ] With the profile in Portuguese, no English text appears in the flow; with
      the profile in English, no Portuguese.
- [ ] The Portuguese names of the TV's menus and buttons are the ones the TV
      shows.
