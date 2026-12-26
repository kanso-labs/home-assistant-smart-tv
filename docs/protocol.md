# Protocol notes: Samsung Q70C

These are facts about one TV, measured by this project on that TV. They are the
only source the integration's code is written from, together with the official
Home Assistant documentation (see the clean-room rule in `AGENTS.md`). Anything
not measured here is marked as a **hypothesis**, with where it comes from.

## The TV and how it was measured

| What             | Value                                                           |
| ---------------- | --------------------------------------------------------------- |
| Model            | `QN65Q70CAGXZD` (REST `modelName`), `23_PTML_QTV_T09` (`model`) |
| Year, OS         | 2023, Tizen                                                     |
| Network          | wired                                                           |
| Firmware         | `T-PTMLCUABC-0090-2220.4` (`getDeviceInformation`, 2026-12-23)  |
| REST API version | `2.0.25`                                                        |
| Language         | `pt_BR`, country `BR`                                           |

Unless an entry says otherwise, a probe ran from a server outside the house,
reaching the home network over a VPN that lets it reach only the TV and Home
Assistant. The VPN's exit into the home network is the Home Assistant host,
which translates the source address: **the TV sees every probe as coming from
the Home Assistant host**, with its address and MAC address, exactly like the
integration in use. Latencies measured that way include the VPN's round trip,
about a quarter of a second; they are upper bounds, not what Home Assistant on
the same network sees.

The integration in use today (the fork, TheFab21/ha-samsungtv-smart) stayed
enabled during every probe below, with its own polling. Every IP Control probe
used the IP Control token that the fork holds (decision Q17, option A), read
from a file outside the repository.

**Kinds of evidence**, written after each answer:

- **read**: the TV answered a request that changes nothing, and the answer is
  recorded (usually as a fixture).
- **accepted**: the TV answered a request that changes something without an
  error.
- **read back**: a change was accepted, and a later read showed it applied.
- **seen**: a person in front of the TV saw the result on the screen.
- **hypothesis**: not measured on this TV; the source is named.

## Fixtures

The captures behind these notes are in `tests/fixtures/q70c/`, written by
`scripts/capture.py` and sanitized by it: UUIDs, MAC addresses, addresses,
serial numbers and tokens are replaced by documentation values
(`uuid:00000000-0000-4000-8000-000000000001`, `00:00:5E:00:53:01`, `tv.example`
or `192.0.2.1`, `SERIAL0001`, `REDACTED-TOKEN`), and keys are sorted. Each file
is named `<state>-<method>.json` and records the request's parameters, the
answer's `result` and `error`, the firmware and the time. `<state>-rest.json` is
`GET /api/v2/` on port 8001, and `<state>-certificates.json` says only whether
each certificate changed since the previous run; the fingerprints stay outside
the repository.

| State     | When       | How the state was known                                     |
| --------- | ---------- | ----------------------------------------------------------- |
| `standby` | 2026-12-23 | Screen off (seen); `powerControl` read `powerOff`           |
| `home`    | 2026-12-24 | Samsung Smart Hub on screen, over HDMI2 (seen)              |
| `app`     | 2026-12-24 | A streaming app playing (seen)                              |
| `hdmi`    | 2026-12-24 | A game console on HDMI1 (seen); **HDR not confirmed**       |
| `hdr`     | 2026-12-25 | The game console on HDMI1 with HDR content on screen (seen) |

The supervised sessions are in files named by date, written from the probe logs,
which never hold the token or an address:

- `session-2026-12-24-power-transitions.json`: each network power command, with
  REST `PowerState` and IP Control `powerControl` polled every 0.5 s (only
  changes listed), and the reads between the runs.
- `session-2026-12-24-writes.json`: every other IP Control call of that session
  (reads, volume, mute, inputs, keys, the speaker probe), with its answer and
  the time it took, and the state samples taken during steps 6 and 7.
- `session-2026-12-25-power-transitions.json`: the three power rounds of
  2026-12-25, in the same form.

A reading with no fixture says so where it is used, with its source.

**Correction.** Until 2026-12-25 the sanitizer took `device.TokenAuthSupport` in
the REST answer for a token, because of its name, and wrote `REDACTED-TOKEN`. It
now keeps a key ending in `support` or `supported` whose value is only `"true"`
or `"false"`. The `<state>-rest.json` fixtures were corrected by hand to
`"true"`, the value `TokenAuthSupport` has in `isSupport` in the same file (and
in the unsanitized standby capture of 2026-12-23), without contacting the TV
again.

`tests/test_fixtures.py` checks that each fixture parses, is named by the scheme
above, and holds only the fake UUID, serial number, token and addresses.

## Ports

Checked 2026-12-23, from the server described above, **with the TV in standby**
(screen off, seen; `powerControl` read `powerOff`). Only the ports the VPN's
policy lets through were tried.

| Port | Answers | What it is                                                                         |
| ---- | ------- | ---------------------------------------------------------------------------------- |
| 8001 | yes     | HTTP REST `/api/v2/`                                                               |
| 8002 | yes     | HTTPS REST and WebSocket, TLS. **Open in standby**, unlike the brief of 2026-12-22 |
| 1516 | yes     | IP Control, JSON-RPC 2.0 over HTTPS                                                |
| 8080 | yes     | DIAL (not probed further)                                                          |
| 1515 | no      | Connection refused or filtered                                                     |
| 9197 | no      | Connection refused or filtered (UPnP)                                              |

## REST on port 8001

`GET /api/v2/` answers `200` with JSON of 1,326 bytes, in 0.26 to 0.27 s over
the VPN (2026-12-23, read; fixture `standby-rest.json`).

- Top-level keys: `device`, `id`, `isSupport`, `name`, `remote`, `type`, `uri`,
  `version`. `isSupport` is a JSON document inside a string, ending in a
  newline.
- Every value in `device` is a string, booleans included (`"true"`, `"false"`)
  and numbers (`"-1"`, `"0"`, `"1"`).
- `device.id`, `device.duid`, `device.udn` and the top-level `id` are the same
  value, a UUID prefixed with `uuid:`.
- `device.wifiMac` holds a MAC address although the TV is wired. **It is the
  wired interface's** (V15): it matches the wired MAC address on the TV's About
  screen, and the Wi-Fi MAC address shown there is a different one (seen and
  photographed, 2026-12-25). The name is misleading.
- `device.firmwareVersion` is `Unknown`.
- `device.developerMode` is `1` and `device.developerIP` names a machine on the
  home network. Private in the answers are `developerIP` and `ip`, and also
  `name`, `wifiMac`, `id`, `duid`, `udn` and `uri`, and `getDeviceInformation`'s
  `serialNumber`. Diagnostics show only the fields that are known to be
  harmless, and none of these is.
- **`device.PowerState` has three values**: `on`; `standby` for at least the
  first 12 minutes after a power-off; and `""`, an empty string, after a long
  standby (read for six hours on 2026-12-23 with the screen off, seen). When it
  turns from `standby` to `""` is not known. See V2.

## TLS on ports 1516 and 8002 (V11, V21)

Measured 2026-12-23 (read). The certificates and fingerprints were read with
`openssl s_client`; the fingerprints themselves are kept outside the repository
and only compared.

|                | 1516                                                                                                                                 | 8002                                                                                        |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------- |
| Protocols      | TLS 1.2 only; TLS 1.3 is refused with a `protocol_version` alert                                                                     | TLS 1.3 and TLS 1.2                                                                         |
| Cipher chosen  | `ECDHE-RSA-AES256-GCM-SHA384` (OpenSSL default list)                                                                                 | `TLS_AES_256_GCM_SHA384`                                                                    |
| Subject        | `C=KR, O=Samsung Electronics, OU=Visual Display Business, CN=Samsung IP Control G2`                                                  | `C=KR, O=Samsung Electronics, OU=Visual Display Business, CN=Samsung SmartViewSDK Cert. G2` |
| Issuer         | `C=KR, ST=Gyeonggi-do, L=Suwon, O=Samsung Electronics, OU=Visual Display Business, CN=Samsung IP Control G2`, not sent by the server | `CN=SmartViewSDK Root CA G2` (same O and OU), sent in the chain, self-signed                |
| Validity       | 2019-09-30 to 2069-09-17                                                                                                             | 2022-04-07 to 2072-03-25                                                                    |
| Key, signature | RSA 2048, `sha384WithRSAEncryption`                                                                                                  | RSA 2048, `sha512WithRSAEncryption`                                                         |
| Verifiable     | no: the issuer is missing (`unable to verify the first certificate`)                                                                 | no: the root is self-signed                                                                 |

The certificate on 1516 is not the one on 8002. Both were issued years before
this TV was made, so they are very likely shared by many sets rather than
per-device (hypothesis: one TV seen).

**Home Assistant's ciphers (V11).** With certificate verification off, the
handshake succeeds on both ports with each of the client cipher settings of Home
Assistant 2026.12.3's `homeassistant.util.ssl` (`python_default`,
`intermediate`, `modern`), on Python 3.14.11 with OpenSSL 3.5.10. Port 1516
negotiated TLS 1.2 every time (`ECDHE-RSA-AES256-GCM-SHA384`, or
`ECDHE-RSA-CHACHA20-POLY1305` with `intermediate`); port 8002 negotiated TLS 1.3
with `TLS_AES_256_GCM_SHA384`. Neither certificate verifies, so the integration
connects with verification off (Home Assistant's no-verify client context).

**Fingerprint stability (V21).** Read every hour for seven hours, 2026-12-23 to
2026-12-24 (read): the same fingerprint on each port all along, through six
hours of standby and a power-on with the remote. After a TV restart, a full
night in standby and a firmware update: _pending_.

## IP Control on port 1516

`POST /` over HTTPS with `Content-Type: application/json` and
`Accept: application/json`, a JSON-RPC 2.0 body, and the token in
`params.AccessToken`. Measured 2026-12-23 in standby (read).

- The server names itself `Samsung IP Control Server/1.0` in the `Server`
  header, answers HTTP/1.1 with
  `Content-Type: application/json; charset="utf-8"` and a `Content-length`, and
  sends no `Connection` header.
- **The answer's `id` is a string** (`"1"`) when the request's `id` is the
  number `1`. Ids must be compared as text.
- A call on a new connection takes 0.6 to 0.8 s over the VPN, TLS handshake
  included; `getTVStates` took 1.06 s.
- **Reads answer in standby**: `powerControl` (`{"power": "powerOff"}`),
  `getDeviceInformation`, `getTVStates` and `getVideoStates`.
- In standby, `getTVStates` reports `speakerSelect: "optical"`, `volume: 0`,
  `mute: "muteOff"`, `pictureSize: "16:9"`, `pictureMode: "Gen_327705"`,
  `soundMode: "ExternalStandard"`, `inputSource: "TV"`. `pictureMode` is an
  internal name, not one of the documented mode names. Which of these values
  hold while the TV is on is V4.
- `getVideoStates` answers `contrast`, `sharpness`, `brightness`, `color`,
  `tint`, as numbers.
- `getDeviceInformation` answers `modelID` (the REST `model` value),
  `serialNumber` and `FWVersion`.
- An error comes back as a JSON-RPC `error` object. Its `data` is a string
  (`"Failed"`) for -32002, as in
  `{"code": -32002, "message": "Server error", "data": "Failed"}`, and `null`
  for -32601.
- **Most setting reads are refused in standby with -32601 "Method not found"**:
  `pictureModeControl`, `contrastControl`, `brightnessControl`,
  `sharpnessControl`, `colorControl`, `tintControl`, `soundModeControl` and
  `speakerSelectControl` (2026-12-23, read). `backlightControl` (`34`) and
  `colorToneControl` (`Warm2`) answer. So -32601 means "not now" as well as "no
  such method", and must never be remembered as permanent. The same reads with
  the TV on are V4 and V5.

## Verification list

Status of each item of the live verification list for M0 step 0.5. V3, V12 to
V14, V16 and the second half of V17 are not part of this step. The supervised
session of 2026-12-24 lasted 40 minutes, with Rodrigo in front of the TV, and
stopped at his request before steps 9 and 10. A second supervised session, on
2026-12-25, lasted 30 minutes and ran three power rounds, steps 9 and 10, and an
HDR read.

| #   | Status   | Answer in short                                                                                                                                                                                                                                                       |
| --- | -------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| V1  | partial  | 1516 answers through standby while polled. `powerOn` answered after 1 min (once) and after 12 min (once, after a remote power-off); unanswered after 1.5 min (once, stayed dark) and after about 10 min (twice: one came on, one not observed). A whole night pending |
| V2  | answered | `on`, `standby` (first 12 min at least), `""` (long standby); transitions timed below                                                                                                                                                                                 |
| V4  | answered | Standby, Smart Hub, app, HDMI and HDR recorded; no read names HDR                                                                                                                                                                                                     |
| V5  | partial  | `soundModeControl` works while on; the other four settings were not tried (no written method names)                                                                                                                                                                   |
| V6  | partial  | `powerOff` to standby 3 to 15 s; `powerOn` to "on" 1 to 3 s when answered, 61 to 75 s when not; first good `getTVStates` 1 s or 66 s                                                                                                                                  |
| V7  | answered | Optical output: absolute volume and mute refused (-32002); TV speakers: both work                                                                                                                                                                                     |
| V8  | answered | `HDMI1` to `HDMI3` and `TV` accepted; `HDMI4`, with nothing connected, refused (-32002)                                                                                                                                                                               |
| V9  | answered | Nine keys accepted and seen; 0.62 to 0.76 s per key over the VPN                                                                                                                                                                                                      |
| V10 | answered | Yes                                                                                                                                                                                                                                                                   |
| V11 | answered | Handshake works with all of Home Assistant's cipher settings, verification off                                                                                                                                                                                        |
| V15 | answered | Yes: REST `wifiMac` matches the wired MAC address on the About screen; the Wi-Fi MAC is another                                                                                                                                                                       |
| V17 | partial  | The fork's token works from a second client on the same host; another MAC not tested                                                                                                                                                                                  |
| V18 | partial  | Answered at once: `{"power": "powerOn"}`, 0.6 s; otherwise no answer within 20 s and connections refused for about a minute; the screen came on in round C (seen) and stayed dark at 01:24:43 (reported)                                                              |
| V19 | answered | Network `powerOn` and the remote's power button alike: Smart Hub with Samsung TV Plus, then TV Plus full screen 5 to 10 s later                                                                                                                                       |
| V20 | answered | TV speakers: sound mode read and write work, volume works; optical: TV reports volume 0, -32002 on absolute volume                                                                                                                                                    |
| V21 | partial  | Unchanged over seven hours; restart, night and firmware update pending                                                                                                                                                                                                |
| V22 | partial  | No false "on" through six hours of standby on 2026-12-23; the night of V1 pending                                                                                                                                                                                     |

### V1, V6 and V18: power

All power commands below went over the network with `powerControl`, unless a row
says the remote. REST and IP Control were polled every 0.5 s around each one
(fixtures `session-2026-12-24-power-transitions.json` and
`session-2026-12-25-power-transitions.json`). The fork kept polling throughout,
so this is the "polled" half of V1; the half with nothing polling waits for the
night with the fork disabled.

**Port 1516 in standby.** It answered every read through six hours of standby on
2026-12-23 (one read a minute by our monitor, on top of the fork's polling), and
through every standby of both sessions. Port 8002 stayed open in standby too.

#### First session, 2026-12-24

| Time (UTC) | Command    | In standby before | Answer                         | IP Control reads the new state  | REST reads the new state   | Seen                                                     |
| ---------- | ---------- | ----------------- | ------------------------------ | ------------------------------- | -------------------------- | -------------------------------------------------------- |
| 01:08:44   | `powerOff` | -                 | `{"power": "powerOff"}`, 0.6 s | 2 s                             | `standby` after 5 s        |                                                          |
| 01:09:44   | `powerOn`  | 60 s              | `{"power": "powerOn"}`, 0.6 s  | 1 s                             | `on` after 2 s             | Smart Hub with Samsung TV Plus, then TV Plus full screen |
| 01:11:31   | `powerOff` | -                 | `{"power": "powerOff"}`, 0.7 s | 2 s                             | `standby` after 5 s        |                                                          |
| 01:21:14   | `powerOn`  | 9 min 43 s        | none: timed out after 20 s     | `powerOn` after 62 s (see note) | `on` after 75 s (see note) | not observed                                             |
| 01:23:06   | `powerOff` | -                 | `{"power": "powerOff"}`, 1.2 s | 4 s                             | `standby` after 15 s       |                                                          |
| 01:24:43   | `powerOn`  | 1 min 37 s        | none: timed out after 20 s     | no answer for 107 s (see note)  | no answer (see note)       | **the TV did not come on** some time later (reported)    |

- After a `powerOn` that worked at once (60 s of standby), both protocols
  dropped one or two reads in the next 25 s, then settled.
- After the unanswered `powerOn` of 01:21:14 the poller stopped at 44 s, with
  connections refused. The later readings are in `reads_between_runs` of the
  same fixture: IP Control read `powerOn` at 01:22:16 to 01:22:17 (62 s; read,
  probe log), and REST answered `on` at 01:22:29 (75 s; read, from a terminal
  loop whose output survives only in the session transcript). The same loop
  shows port 1516 accepting connections from 01:22:16 and ports 8001 and 8002
  from 01:22:29.
- After the unanswered `powerOn` of 01:24:43, REST failed from 4 s and the
  poller logged no REST reading after that; IP Control failed every read until
  polling stopped at 01:26:30 (107 s). The coordinator's own REST read at
  01:25:47 to 01:25:51 got no answer (reported; no fixture). Some time later
  Rodrigo reported that the screen had stayed dark.

#### Second session, 2026-12-25

Times are from the probe logs, in UTC, except three cells of round A: how it was
turned off, how long it had been on before and how long it stayed in standby
come from the fork's entity history in Home Assistant (read only), which lags
the TV by 3 to 4 s.

| Round | Turned off          | On before the power-off | Standby     | Turned on                     | Answer                        | IP Control reads `powerOn` | First good `getTVStates`  | REST reads `on` | Seen                                                         |
| ----- | ------------------- | ----------------------- | ----------- | ----------------------------- | ----------------------------- | -------------------------- | ------------------------- | --------------- | ------------------------------------------------------------ |
| A     | remote (history)    | about 7 h (history)     | 12 min 20 s | network `powerOn`, 20:39:30.0 | `{"power": "powerOn"}`, 0.6 s | 1.3 s                      | 1.0 s (see below)         | 2.7 s           | On in a few seconds; Smart Hub, then TV Plus full screen     |
| B     | remote, 20:42:29    | 3 min                   | 80 s        | remote, 20:43:49              | -                             | at once                    | -                         | at once         | Same as A                                                    |
| C     | network, 20:44:30.4 | 41 s                    | 10 min 30 s | network `powerOn`, 20:55:00.4 | none: timed out after 20.4 s  | 60.8 s                     | 66.4 s (-32002 at 62.7 s) | 72.2 s          | **On in a few seconds**; Smart Hub, then TV Plus full screen |

- In round B, IP Control read `powerOff` at 20:42:29.2 and REST `standby` at
  20:42:29.9. After the remote's power-on both read `on` in the same poll.
- In round C, the `powerOff` was answered in 0.6 s, and IP Control read
  `powerOff` 2.2 s and REST `standby` 3.0 s later. After the `powerOn`, IP
  Control reads timed out from 3.4 s and were refused from 8.6 s, until IP
  Control came back at 60.8 s; REST failed from 3.5 s (a timeout, then no
  connection) until 72.2 s. **Yet the screen came on within a few seconds**
  (seen). The command took effect. That the TV's network services restart while
  the TV itself is already on is an inference from this round, not something
  measured.
- **`getTVStates` also answers in standby**, so its first good answer marks
  readiness only after an outage: in round A it answered 1.0 s after the
  `powerOn`, with the standby values (picture mode `Gen_327705`). After the
  outage of round C it was refused once with -32002, then answered at 66.4 s.

#### Why one `powerOn` is answered and another is not

Five network `powerOn` commands were sent after a power-off: 01:09:44, 01:21:14
and 01:24:43 on 2026-12-24, and rounds A and C. Two of them were answered
(01:09:44 and A), three were not. Two causes are open:

1. **How long the TV had been on before the power-off.** It fits all five on its
   own: before the three unanswered ones the TV had been on for under two
   minutes (about 1 min 45 s; about 1 min 50 s from the command, or 50 s from
   the services' return; and 41 s), and before the two answered ones for at
   least 22 minutes (01:09:44) and about seven hours (A).
2. **How the TV was turned off.** All three unanswered ones followed a network
   `powerOff`, and round A followed a power-off with the remote. But 01:09:44
   was answered after a network `powerOff` too, so this cause fits only with an
   exception for a short standby (60 s there).

Standby length alone is ruled out: 60 s was answered, 1 min 37 s was not, and 12
min 20 s was. Round B, turned on with the remote, says nothing about either
cause. Both stay open until a test separates them.

The unanswered `powerOn` of 01:24:43 was reported as leaving the screen dark.
That stays as observed and unexplained: in round C the screen came on although
nothing answered.

#### What it means for R1, and the rules for M1

The fear that port 1516 closes in standby did not come true while the TV was
polled: it answered for six hours. The risk is the power-on instead: a network
`powerOn` can go unanswered while the TV does come on, and its network services
then stay away for about a minute. Until the overnight test says more, M1 must
follow these rules:

- **On or off is decided from `powerControl` or REST `PowerState`, never from
  `getTVStates`**, which answers in standby too. Once the TV reads on, wait for
  a good `getTVStates` before reading the rest.
- **The power-on window** starts when `powerOn` is sent and lasts 90 s: the
  longest outage measured is 72 s (REST in round C), plus a margin. It closes
  early once `powerControl` or REST reads on and a `getTVStates` is good.
- **Inside the window:**
  - a timed-out or dropped `powerOn` means "probably on", not a failure;
  - -32002 on a read means "retry";
  - the circuit breaker does not open, and the entity stays available. Home
    Assistant's media player has no turning-on state, so it keeps showing off
    until the TV reads on;
  - a write (volume, mute, input) is refused at once with "The TV is still
    starting"; nothing is queued;
  - a second turn-on is dropped, not queued: what a second `powerOn` does to a
    TV whose services are restarting is untested;
  - the IP Control sensor may go off, since the port does refuse connections.
- **At the end of the window:**
  - if the TV reads off, report that the power-on failed;
  - if it is still unreachable, report that too, and show the TV as off. The
    entity stays available, because Home Assistant skips an action on an
    unavailable entity (`helpers/service.py`, 2026.12.3), and then nothing could
    turn the TV on. The IP Control sensor is what shows that it is unreachable;
  - in both cases a new turn-on is allowed.
- **After an input change,** a read that gets -32002 is retried for up to 5 s,
  then treated as a refusal (one refused read was seen a few seconds after a
  switch).
- **Outside the window and those 5 s,** -32002 is a refusal: report it to the
  user, and never remember it (the same code answers a transient read during an
  input switch and a lasting refusal of absolute volume on optical). -32601 is
  not remembered either (see IP Control).

**Hypothesis:** `powerOn` is harmless on a TV that is on. Section 10.6 of the
plan (issue #29) calls it idempotent, and no capture here has it sent to a TV
that was already on. The integration asks the TV first, and sends `powerOn` to
one that may be on only when neither interface answers. To check in the first
supervised run.

Whether power-on works after a whole night in standby, with and without the fork
polling, stays open: Rodrigo will run it another day (V1's other half). Whether
the standby probe must become a deliberate keep-alive depends on that night.

### V2: REST `PowerState`

- In standby, right after a power-off: `standby`, from 3 to 15 s after the
  command (four runs). It stayed `standby` through the 10 min 30 s of round C
  (polled every 0.5 s) and was still `standby` about 12 minutes after round A's
  power-off with the remote.
- After a long standby: `""` (2026-12-23, six hours). When it changes from
  `standby` to `""` is not known.
- While on: `on`. During a power-on it turns `on` within 2 s of a power-on that
  is answered at once; after an unanswered one, REST does not answer at all for
  72 to 75 s.
- REST answers in about 0.27 s over the VPN, in standby as when on.

### V4: the state reads in each situation

From the fixtures of each state (read):

| Field                       | Standby               | Smart Hub over HDMI2 | Streaming app playing | Game console on HDMI1 |
| --------------------------- | --------------------- | -------------------- | --------------------- | --------------------- |
| `inputSource`               | `TV`                  | `HDMI2`              | `HDMI2`               | `HDMI1`               |
| `pictureMode`               | `Gen_327705`          | `Gen_327705`         | `FilmmakerMode`       | `Game`                |
| `soundMode`                 | `ExternalStandard`    | `ExternalStandard`   | `ExternalStandard`    | `ExternalGame`        |
| `speakerSelect`             | `optical`             | `optical`            | `optical`             | `optical`             |
| `volume`, `mute`            | `0`, `muteOff`        | `0`, `muteOff`       | `0`, `muteOff`        | `0`, `muteOff`        |
| Setting reads (contrast...) | most refused (-32601) | answer               | answer                | answer                |

- **`inputSource` is the last selected source, not what is on screen.** With an
  app or Smart Hub on screen it keeps the HDMI input underneath (`HDMI2` with
  the streaming app playing); before any HDMI was chosen it read `TV` with the
  app on screen (first `getTVStates` of the session, in
  `session-2026-12-24-writes.json`).
- **`pictureMode` reads `Gen_327705` while Smart Hub is drawn** (and in
  standby), and the real mode otherwise: it turned from `Gen_327705` to
  `FilmmakerMode` when Smart Hub left the screen (samples in
  `session-2026-12-24-writes.json`). That `Gen_` names mean Smart Hub is a
  hypothesis from these two cases.
- With the game console, the TV moved by itself to the `Game` picture mode and
  the `ExternalGame` sound mode, with backlight 50, contrast 50, sharpness 10,
  colour 30 and colour tone `Standard` (against 34, 45, 0, 25 and `Warm2` in
  `FilmmakerMode`): picture values are per mode. HDR on screen was not confirmed
  for that capture.
- **HDR (2026-12-25, `hdr` fixtures).** With HDR content from the game console
  on screen (seen by Rodrigo), three full reads 15 s apart were identical to
  each other and to the 2026-12-24 `hdmi` capture, field by field. Since that
  capture was never confirmed as SDR, their being identical proves nothing by
  itself. What stands is that **no read has an HDR field**: `getVideoStates`
  holds only brightness, colour, contrast, sharpness and tint, and neither REST
  nor any IP Control read names HDR, the dynamic range or the signal. The
  integration cannot report HDR from these reads.
- One `getTVStates` read during an input switch was refused with -32002 (the
  samples in `session-2026-12-24-writes.json`).
- `speakerSelectControl` and `getTVStates` name the same output differently:
  `AudioOut/Optical` and `optical`, `Internal` and `internal`.

### V5: unavailable settings

`soundModeControl` answers while the TV is on (`ExternalStandard`,
`ExternalGame`, and `Game` with the TV speakers) and is refused with -32601 in
standby. Its write was accepted with the TV speakers (V20). Game mode, peak
brightness, auto HDR remastering and HDR tone mapping were **not tried**: no
source this project may use gives their method names.

### V7 and V20: volume, mute and the sound output

The TV sends its sound to a receiver over optical (`AudioOut/Optical`).

- **On optical**, `directVolumeControl` (0 to 1) and `muteControl` (on and off)
  were refused with -32002 `Failed`. `volumeUpDnControl` (`volumeUp`,
  `volumeDn`) was accepted and echoed, but `volume` stayed `0`; the TV showed
  only its "Receptor (Óptica)" banner (seen). So on optical the TV reports
  volume 0 and does not control it.
- **On the TV speakers** (`speakerSelectControl` set to `Internal`, accepted and
  read back), the volume read `0`; `directVolumeControl` to 1 and back to 0 was
  accepted and read back, `muteControl` on and off accepted and echoed, and
  `soundModeControl` read `Game` and accepted a write of the same value. The
  original output was written back and read back as `AudioOut/Optical` (seen:
  the sound returned to the receiver).
- Writing the current output again (`AudioOut/Optical` over itself) is accepted,
  so the read value is a valid write value.
- The volume range beyond 0 to 1 was not tried.

### V8: inputs

`inputSourceControl` accepted `HDMI1`, `HDMI2` and `HDMI3`, each read back by
`getTVStates` and seen (two game consoles and a streaming device). `HDMI4`, with
nothing connected, was refused with -32002 `Failed`, the input stayed `HDMI3`,
and the TV showed "Não encontrado" (seen). `TV` was accepted and opened Samsung
TV Plus, which is set as the TV's default channel (seen).

### V9: remote keys

`firstScreen`, `cursorRight`, `cursorLeft`, `cursorDn`, `cursorUp`, `return`,
`menu`, `exit`, `exit` were each accepted, echoing `{"remoteKey": "<name>"}`, in
0.62 to 0.76 s per call over the VPN, 5 s apart, on 2026-12-24 (fixture
`session-2026-12-24-writes.json`, `took`). Seen: Smart Hub opened, the focus
moved, the screen went back, the settings menu opened and everything closed. No
power, channel, enter or OK key was sent.

**Hypothesis: the other 27 names.** Nobody has pressed them on the Q70C. They
come from issue #28, which has them from the fork's reference, and stay a
hypothesis until each has been pressed and seen: `power`, `enter`, `play`,
`pause`, `stop`, `fastforward`, `rewind`, `number0` to `number9`, `dash`,
`caption`, `red`, `green`, `yellow`, `blue`, `channelUp`, `channelDn`,
`volumeUp` and `volumeDn`.

### V19: what is on screen after a power-on

After the network `powerOn` of 01:09:44: Smart Hub, with Samsung TV Plus playing
in it, then Samsung TV Plus full screen (seen; how long Smart Hub stayed was not
timed). On 2026-12-25 it was the same each time, seen by Rodrigo: after the
network `powerOn` of round A, after the remote's power button in round B, and
after the unanswered network `powerOn` of round C. TV Plus went full screen 5 to
10 s after Smart Hub appeared. So a power-on opens the same screen however it is
sent.

### V22: "on" while the screen is off

Through six hours of standby on 2026-12-23, read every minute, REST read `""`
and IP Control `powerOff` every time, with the screen off: no false "on". Both
turned `on` at the next poll when Rodrigo turned the TV on with the remote
(seen). The monitor's log is kept outside the repository; there is no fixture.
The night of V1 is still to come.

### V10: a second request on a kept-alive connection

**Yes** (2026-12-23, standby, read). Two `powerControl` reads on one HTTPS
connection both answered; then, on another connection, the server answered again
after idle gaps of 1, 5, 15, 30 and 60 s, on the same socket each time. A call
on a reused connection takes about 0.2 s over the VPN, against 0.6 to 0.8 s on a
new one. Meanwhile the fork kept its own polling, and Home Assistant's log shows
no error from it at the default log level; so holding one connection open did
not visibly block another client. That the server handles one connection at a
time and resets overlapping ones (the fork's notes) is therefore **not
confirmed**; overlapping requests were not provoked on purpose.

### V17: does the fork's token work from another controller? (read-only half)

**The token works from a second client** (2026-12-23, read): one `powerControl`
read with the fork's token, from the server described above, answered
`{"power": "powerOff"}` with no error and nothing on screen, while the fork kept
working with the same token.

**What it does not show**: because the VPN's exit is the Home Assistant host and
translates the source address, the TV saw this request coming from the same
address and MAC address as the fork. So this does not tell whether a token is
tied to the controller's MAC address. One `powerControl` read from another
machine on the home network would settle that. It stays open until then.

**What it implies for R2.** Our integration, running on the same Home Assistant
host, can use the fork's token without a prompt and without signing the fork
out: a second program on the same host is accepted. The decision stays as
planned: nothing pairs, our test entry takes the fork's token, and a pairing of
our own (V3, the second half of V17) waits. Whether a token survives a move of
Home Assistant to other hardware remains unknown, as does exclusivity on a new
pairing.

### A rejected token, and a changed certificate

**Hypothesis**: neither has been seen on the Q70C. That a TV answers a token it
does not know with -32010 `Unauthorized`, or with -32700 on some sets, comes
from issue #28. That an update of the software or a factory reset may change the
certificate is a guess (V21). The integration asks the user in both cases, and
sends nothing more until then.
