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
- **`device.PowerState` read `""`, an empty string, in standby**: eight reads
  between 17:18 and 17:25 UTC on 2026-12-23 (read), with the screen off (seen).
  A read on 2026-12-22 with the TV on gave `on`. So in standby the field is
  present but empty, not `standby`. See V2.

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

**Fingerprint stability (V21).** First reading 2026-12-23. To compare after a TV
restart, after a night in standby and after a firmware update: _pending_.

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
- **Most setting reads are refused in standby with -32601 "Method not found"**:
  `pictureModeControl`, `contrastControl`, `brightnessControl`,
  `sharpnessControl`, `colorControl`, `tintControl`, `soundModeControl` and
  `speakerSelectControl` (2026-12-23, read). `backlightControl` (`34`) and
  `colorToneControl` (`Warm2`) answer. So -32601 means "not now" as well as "no
  such method", and must never be remembered as permanent. The same reads with
  the TV on are V4 and V5.

## Verification list

Status of each item of the live verification list for M0 step 0.5. V3, V12 to
V14, V16 and the second half of V17 are not part of this step.

| #   | Status   | Answer                                                                                                |
| --- | -------- | ----------------------------------------------------------------------------------------------------- |
| V1  | pending  |                                                                                                       |
| V2  | partial  | In standby `PowerState` reads `""` and REST answers in about 0.27 s over the VPN; transitions pending |
| V4  | partial  | Standby recorded (fixtures); home screen, HDMI, app and HDR pending                                   |
| V5  | pending  |                                                                                                       |
| V6  | pending  |                                                                                                       |
| V7  | pending  |                                                                                                       |
| V8  | pending  |                                                                                                       |
| V9  | pending  |                                                                                                       |
| V10 | answered | Yes: see below                                                                                        |
| V11 | answered | Handshake works with all of Home Assistant's cipher settings, verification off                        |
| V15 | pending  |                                                                                                       |
| V17 | partial  | The fork's token works from a second client; a different MAC is not yet tested: see below             |
| V18 | pending  |                                                                                                       |
| V19 | pending  |                                                                                                       |
| V20 | pending  |                                                                                                       |
| V21 | partial  | Certificates recorded; stability not yet compared                                                     |
| V22 | pending  |                                                                                                       |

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
