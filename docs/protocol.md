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

| State     | When                  | How the state was known                                        |
| --------- | --------------------- | -------------------------------------------------------------- |
| `standby` | 2026-12-23, 17:49 UTC | Screen off (seen at 17:18 UTC); `powerControl` read `powerOff` |
| `home`    | 2026-12-24, 00:59 UTC | Samsung Smart Hub on screen, over HDMI2 (seen)                 |
| `app`     | 2026-12-24, 01:01 UTC | A Crunchyroll episode playing (seen)                           |
| `hdmi`    | 2026-12-24, 01:03 UTC | PlayStation 5 on HDMI1 (seen); **HDR not confirmed**           |

Two more files hold the supervised session of 2026-12-24 as it was logged:
`session-power-transitions.json` (each network power command, with REST
`PowerState` and IP Control `powerControl` polled every 0.5 s, only changes
listed) and `session-writes.json` (every volume, mute, input, key and speaker
call, with its answer and time). They were written from the probe logs, which
never hold the token or an address.

## Ports

Checked 2026-12-23 at 17:18 UTC, from the server described above, **with the TV
in standby** (screen off, seen; `powerControl` read `powerOff`). Only the ports
the VPN's policy lets through were tried.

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
- `device.wifiMac` holds a MAC address although the TV is wired (V15).
- `device.firmwareVersion` is `Unknown`.
- `device.developerMode` is `1` and `device.developerIP` names a machine on the
  home network. Diagnostics must redact `developerIP` as well as `ip`.
- **`device.PowerState` has three values**: `on`; `standby` for at least the
  first 10 minutes after a power-off; and `""`, an empty string, after a long
  standby (read from 17:18 to 23:19 UTC on 2026-12-23 with the screen off,
  seen). When it turns from `standby` to `""` is not known. See V2.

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

**Fingerprint stability (V21).** Read every hour from 17:25 on 2026-12-23 to
00:25 on 2026-12-24 (read): the same fingerprint on each port all along, through
six hours of standby and a power-on with the remote. After a TV restart, a full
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
- An error comes back as a JSON-RPC `error` object with a string `data`, for
  example `{"code": -32002, "message": "Server error", "data": "Failed"}`.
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
session ran on 2026-12-24 from 00:46 to 01:26 UTC, with Rodrigo in front of the
TV, and stopped at his request before steps 9 and 10.

| #   | Status   | Answer in short                                                                                                                                                 |
| --- | -------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| V1  | partial  | 1516 answers through standby while polled; `powerOn` after 1 min works; after 1.5 and 10 min it does not answer and the TV leaves the network for over a minute |
| V2  | answered | `on`, `standby` (first 10 min at least), `""` (long standby); transitions timed below                                                                           |
| V4  | answered | Standby, Smart Hub, app and HDMI recorded; HDR not confirmed                                                                                                    |
| V5  | partial  | `soundModeControl` works while on; the other four settings were not tried (no written method names)                                                             |
| V6  | partial  | `powerOff` to standby 2 to 15 s; `powerOn` to "on" 2 s after 1 min of standby; first good `getTVStates` not timed                                               |
| V7  | answered | Optical output: absolute volume and mute refused (-32002); TV speakers: both work                                                                               |
| V8  | answered | `HDMI1` to `HDMI3` and `TV` accepted; `HDMI4`, with nothing connected, refused (-32002)                                                                         |
| V9  | answered | Nine keys accepted and seen; 0.6 to 0.8 s per key over the VPN                                                                                                  |
| V10 | answered | Yes                                                                                                                                                             |
| V11 | answered | Handshake works with all of Home Assistant's cipher settings, verification off                                                                                  |
| V15 | pending  | Rodrigo's reading of the About screen (step 10)                                                                                                                 |
| V17 | partial  | The fork's token works from a second client on the same host; another MAC not tested                                                                            |
| V18 | partial  | After 1 min: `{"power": "powerOn"}`; after 1.5 and 10 min: no answer within 20 s, then connections refused                                                      |
| V19 | partial  | After a network `powerOn`: Smart Hub with Samsung TV Plus, then TV Plus full screen; the remote's comparison pending                                            |
| V20 | answered | TV speakers: sound mode read and write work, volume works; optical: TV reports volume 0, -32002 on absolute volume                                              |
| V21 | partial  | Unchanged over seven hours; restart, night and firmware update pending                                                                                          |
| V22 | partial  | No false "on" from 17:25 to 23:19 UTC on 2026-12-23; the night of V1 pending                                                                                    |

### V1, V6 and V18: power

All power commands below went over the network with `powerControl`; REST and IP
Control were polled every 0.5 s around each one (fixture
`session-power-transitions.json`). The fork kept polling throughout, so this is
the "polled" half of V1; the half with nothing polling waits for the night with
the fork disabled.

**Port 1516 in standby.** It answered every read from 17:25 to 23:19 UTC on
2026-12-23 (one read a minute by our monitor, on top of the fork's polling), and
through every standby of the session. Port 8002 stayed open in standby too.

| Time (UTC) | Command    | In standby before | Answer                         | IP Control reads the new state             | REST reads the new state          | Seen                                                     |
| ---------- | ---------- | ----------------- | ------------------------------ | ------------------------------------------ | --------------------------------- | -------------------------------------------------------- |
| 01:08:44   | `powerOff` | -                 | `{"power": "powerOff"}`, 0.6 s | 2 s                                        | `standby` after 5 s               |                                                          |
| 01:09:44   | `powerOn`  | 60 s              | `{"power": "powerOn"}`, 0.6 s  | 1 s                                        | `on` after 2 s                    | Smart Hub with Samsung TV Plus, then TV Plus full screen |
| 01:11:31   | `powerOff` | -                 | `{"power": "powerOff"}`, 0.7 s | 2 s                                        | `standby` after 5 s               |                                                          |
| 01:21:14   | `powerOn`  | 9 min 43 s        | none: timed out after 20 s     | `powerOn` after 62 s                       | `on` after 75 s                   | not observed                                             |
| 01:23:06   | `powerOff` | -                 | `{"power": "powerOff"}`, 1.2 s | 4 s                                        | `standby` after 15 s              |                                                          |
| 01:24:43   | `powerOn`  | 1 min 37 s        | none: timed out after 20 s     | no answer when polling stopped at 01:26:30 | no answer at 01:25:47 to 01:25:51 | **the TV did not come on** some time later (Rodrigo)     |

- After a `powerOn` that worked at once (60 s of standby), both protocols
  dropped one or two reads in the next 25 s, then settled.
- **After 1.5 and 10 minutes of standby, `powerOn` was not answered.** Within 4
  s every port stopped answering; then the TV refused connections on every port
  (it was reachable, its services were not). After 10 minutes, IP Control came
  back reading `powerOn` 62 s later and REST reading `on` 75 s later. After 1.5
  minutes, nothing answered for at least 107 s, when the session was stopped,
  and the screen stayed dark.
- Not measured: the time to the first good `getTVStates` after a power-on, and
  whether the slow power-on repeats (the repeat of the 10-minute round was cut
  short).

**What it means for R1.** The fear that port 1516 closes in standby did not come
true while the TV was polled: it answered for six hours. But a new risk showed
up: after more than about a minute in standby, `powerOn` over the network was
not answered, the TV left the network for over a minute, and once it did not
come on at all. Until the overnight test and a repeat of the 10-minute round say
more, M1 must:

- treat a `powerOn` that times out or drops the connection as "maybe on", not as
  a failure;
- not mark the TV unavailable while its ports refuse connections for up to about
  90 s after a `powerOn`;
- read the state again after that, and only then report whether the TV came on.

Whether the standby probe must become a deliberate keep-alive, and whether
power-on after a long standby works at all, stay open: they need the night with
the fork disabled (V1's other half).

### V2: REST `PowerState`

- In standby, right after a power-off: `standby`, from 2 to 15 s after the
  command (three runs), and still `standby` 9 minutes later (read every 15 s).
- After a long standby: `""` (2026-12-23, from 17:18 to 23:19 UTC). When it
  changes from `standby` to `""` is not known.
- While on: `on`. During a power-on it turns `on` within 2 s of a power-on that
  is answered at once; after an unanswered one, REST does not answer at all for
  over a minute.
- REST answers in about 0.27 s over the VPN, in standby as when on.

### V4: the state reads in each situation

From the fixtures of each state (read):

| Field                       | Standby               | Smart Hub over HDMI2 | Crunchyroll playing | PS5 on HDMI1   |
| --------------------------- | --------------------- | -------------------- | ------------------- | -------------- |
| `inputSource`               | `TV`                  | `HDMI2`              | `HDMI2`             | `HDMI1`        |
| `pictureMode`               | `Gen_327705`          | `Gen_327705`         | `FilmmakerMode`     | `Game`         |
| `soundMode`                 | `ExternalStandard`    | `ExternalStandard`   | `ExternalStandard`  | `ExternalGame` |
| `speakerSelect`             | `optical`             | `optical`            | `optical`           | `optical`      |
| `volume`, `mute`            | `0`, `muteOff`        | `0`, `muteOff`       | `0`, `muteOff`      | `0`, `muteOff` |
| Setting reads (contrast...) | most refused (-32601) | answer               | answer              | answer         |

- **`inputSource` is the last selected source, not what is on screen.** With an
  app or Smart Hub on screen it keeps the HDMI input underneath (`HDMI2` with
  Crunchyroll playing); before any HDMI was chosen it read `TV` with Crunchyroll
  on screen (00:46 UTC).
- **`pictureMode` reads `Gen_327705` while Smart Hub is drawn** (and in
  standby), and the real mode otherwise: it turned from `Gen_327705` to
  `FilmmakerMode` at 01:00:09 when Smart Hub left the screen. That `Gen_` names
  mean Smart Hub is a hypothesis from these two cases.
- With the PS5, the TV moved by itself to the `Game` picture mode and the
  `ExternalGame` sound mode, with backlight 50, contrast 50, sharpness 10,
  colour 30 and colour tone `Standard` (against 34, 45, 0, 25 and `Warm2` in
  `FilmmakerMode`): picture values are per mode. No read showed anything
  HDR-specific (no `HDR` suffix), and HDR on screen was not confirmed.
- One `getTVStates` read during an input switch was refused with -32002
  (01:02:51).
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
`getTVStates` and seen (a PlayStation, a Nintendo Switch, a Chromecast).
`HDMI4`, with nothing connected, was refused with -32002 `Failed`, the input
stayed `HDMI3`, and the TV showed "Não encontrado" (seen). `TV` was accepted and
opened Samsung TV Plus, which is set as the TV's default channel (seen).

### V9: remote keys

`firstScreen`, `cursorRight`, `cursorLeft`, `cursorDn`, `cursorUp`, `return`,
`menu`, `exit`, `exit` were each accepted, echoing `{"remoteKey": "<name>"}`, in
0.62 to 0.76 s per call over the VPN, from 00:58:14 to 00:58:54 UTC on
2026-12-24 (fixture `session-writes.json`). Seen: Smart Hub opened, the focus
moved, the screen went back, the settings menu opened and everything closed. No
power, channel, enter or OK key was sent.

### V19: what is on screen after a power-on

After the network `powerOn` of 01:09:44: Smart Hub, with Samsung TV Plus playing
in it, then Samsung TV Plus full screen (seen; how long Smart Hub stayed was not
timed). The same after the Samsung remote's power button: _pending_ (step 9).

### V22: "on" while the screen is off

From 17:25 to 23:19 UTC on 2026-12-23, read every minute, REST read `""` and IP
Control `powerOff` every time, with the screen off: no false "on". At 23:20 both
turned `on` when Rodrigo turned the TV on with the remote (seen). The night of
V1 is still to come.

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
