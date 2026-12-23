#!/usr/bin/env python3
"""Capture what a Samsung TV answers, sanitized, as test fixtures.

Our own tool, written from the protocol facts in the project's issues. It uses
only Python's standard library, so the one file can be copied to the machine
Home Assistant runs on and run there, should the TV accept a token only from
the machine that paired.

Commands:

- ``read`` stores the REST answer of port 8001 and every IP Control read.
- ``power`` is the guided power capture: once a second, without sending a
  command, it records the REST power state, which ports answer and, with a
  token, the IP Control power read, while somebody switches the TV off and on.
- ``certs`` records the certificate fingerprint of each TLS port in a state
  file outside the repository, and writes into the capture only whether it
  changed since the last run.
- ``probe`` runs one supervised write probe: read and record the original
  value, make the change, read it back, restore the original, read again, each
  write confirmed at the keyboard.
- ``pair`` asks the TV for a new access token. It runs only when started with
  ``--allow-pairing``: it puts a prompt on the screen and may sign another
  controller out.

The token comes from a file outside the repository (``--token-file`` or
``SMART_TV_TOKEN_FILE``) or from ``SMART_TV_TOKEN``, and is never printed.
Everything is sanitized before it is written: UUIDs, MAC addresses, serial
numbers, tokens, addresses and the TV's own name are replaced by fixed fake
values, and a file that would still hold one is not written at all.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import re
import socket
import ssl
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPOSITORY = Path(__file__).resolve().parent.parent
DEFAULT_OUT = REPOSITORY / "tests" / "fixtures" / "q70c"
DEFAULT_STATE = Path.home() / ".local" / "state" / "smart-tv-capture" / "state.json"

REST_PORT = 8001
IP_CONTROL_PORT = 1516
TLS_PORTS = (IP_CONTROL_PORT, 8002)
PROBED_PORTS = (REST_PORT, 8002, IP_CONTROL_PORT, 9197, 8080)
TIMEOUT = 5.0
MAX_ANSWER = 1 << 20

# The reads of IP Control: each method called with only the token. Methods the
# protocol notes describe as settable read the current value this way too.
READS = (
    "powerControl",
    "getTVStates",
    "getDeviceInformation",
    "getVideoStates",
    "pictureModeControl",
    "backlightControl",
    "contrastControl",
    "brightnessControl",
    "sharpnessControl",
    "colorControl",
    "tintControl",
    "colorToneControl",
    "soundModeControl",
    "speakerSelectControl",
)
PAIRING_METHOD = "createAccessToken"

JsonValue = Any
Post = Callable[[bytes], bytes]
GetJson = Callable[[str], JsonValue]


class CaptureError(Exception):
    """A refusal or failure the script reports and stops on."""


# --------------------------------------------------------------------------
# The sanitizer


UUID = re.compile(r"\b[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}\b")
MAC = re.compile(r"(?<![0-9A-Fa-f:-])[0-9A-Fa-f]{2}([:-])(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:-])")
IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
# Either all eight groups, or compressed with `::`, so that a time such as
# 12:00:00 or a MAC address is not taken for one.
IPV6 = re.compile(
    r"(?<![0-9A-Fa-f:])(?:(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}"
    r"|(?:[0-9A-Fa-f]{1,4}:)+:(?:[0-9A-Fa-f]{1,4}:)*[0-9A-Fa-f]{1,4})(?![0-9A-Fa-f:])"
)

# Keys whose whole value identifies the TV, its owner or a credential, compared
# without case. Their values are replaced whatever they look like.
SECRET_KEYS = {"accesstoken", "token", "auth", "authorization"}
SERIAL_KEYS = {"serialnumber", "serial", "sn"}
NAME_KEYS = {"name", "devicename", "friendlyname", "ssid"}
# Keys under which `name` is a fact about software, not the owner's label.
NAME_KEPT_UNDER = {"application", "applications", "app", "apps"}

FAKE_TOKEN = "REDACTED-TOKEN"
FAKE_NAME = "Smart TV"
FAKE_HOST = "tv.example"


@dataclass
class Sanitizer:
    """Replaces every identifier with a fixed fake one, the same each time.

    The same real value always gets the same fake one, so that two fields that
    held the same MAC address still match after sanitizing, and two different
    ones still differ.
    """

    secrets: list[str] = field(default_factory=list)
    hosts: list[str] = field(default_factory=list)
    _seen: dict[str, dict[str, str]] = field(default_factory=dict)

    def _fake(self, kind: str, real: str, make: Callable[[int], str]) -> str:
        table = self._seen.setdefault(kind, {})
        key = real.lower()
        if key not in table:
            table[key] = make(len(table) + 1)
        return table[key]

    def text(self, value: str, key: str = "") -> str:
        """A string with every identifier inside it replaced.

        A version such as 1.2.3.4 looks like an address, so under a key that
        names a version the address rule is not applied.
        """
        for secret in self.secrets:
            if secret:
                value = value.replace(secret, FAKE_TOKEN)
        for host in self.hosts:
            if host:
                value = value.replace(host, FAKE_HOST)
        value = UUID.sub(lambda m: self._fake("uuid", m.group(), lambda n: f"00000000-0000-4000-8000-{n:012d}"), value)
        value = MAC.sub(lambda m: self._fake("mac", m.group(), lambda n: f"00:00:5E:00:53:{n:02X}"), value)
        value = IPV6.sub(lambda m: self._fake("ipv6", m.group(), lambda n: f"2001:db8::{n:x}"), value)
        if "version" in key.lower():
            return value
        return IPV4.sub(lambda m: self._fake("ipv4", m.group(), lambda n: f"192.0.2.{n}"), value)

    def value(self, value: JsonValue, key: str = "", parent: str = "") -> JsonValue:
        """A JSON value with every identifier replaced, at any depth."""
        lowered = key.lower()
        if isinstance(value, dict):
            return {k: self.value(v, k, lowered) for k, v in value.items()}
        if isinstance(value, list):
            return [self.value(item, key, parent) for item in value]
        if value is None or isinstance(value, bool):
            return value
        if lowered in SECRET_KEYS:
            return FAKE_TOKEN
        if lowered in SERIAL_KEYS:
            return self._fake("serial", str(value), lambda n: f"SERIAL{n:04d}")
        if lowered in NAME_KEYS and parent not in NAME_KEPT_UNDER:
            return FAKE_NAME
        if isinstance(value, str):
            return self.text(value, key)
        return value

    def leftovers(self, text: str) -> list[str]:
        """What in a sanitized text still looks like an identifier."""
        found = [s for s in self.secrets + self.hosts if s and s in text]
        found += [m.group() for m in UUID.finditer(text) if not m.group().startswith("00000000-0000-4000-8000-")]
        found += [m.group() for m in MAC.finditer(text) if not m.group().upper().startswith("00:00:5E:00:53:")]
        found += [
            m.group() for m in IPV4.finditer(text) if not m.group().startswith("192.0.2.") and is_address(m.group())
        ]
        return found


def is_address(text: str) -> bool:
    """Whether a dotted quad is a plausible IPv4 address: every part 0 to 255."""
    return all(int(part) <= 255 for part in text.split("."))


def write_json(path: Path, record: JsonValue, sanitizer: Sanitizer) -> Path:
    """Sanitize a record and write it, or write nothing if anything survived."""
    text = json.dumps(sanitizer.value(record), indent=2, sort_keys=True) + "\n"
    if leftovers := sanitizer.leftovers(text):
        raise CaptureError(f"not written, {len(leftovers)} identifier(s) survived sanitizing: {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# --------------------------------------------------------------------------
# Talking to the TV


def fingerprint(der: bytes) -> str:
    """The SHA-256 fingerprint of a certificate, as hex."""
    return hashlib.sha256(der).hexdigest()


def https_post(host: str, port: int, expected: str | None) -> Post:
    """A POST to `/` over TLS that refuses a certificate other than `expected`.

    The TV's certificate is self-signed, so it cannot be verified against an
    authority. It is compared with the fingerprint recorded on an earlier run
    instead, before the request, and with it the token, is sent.
    """
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE

    def post(body: bytes) -> bytes:
        connection = http.client.HTTPSConnection(host, port, timeout=TIMEOUT, context=context)
        try:
            connection.connect()
            if not isinstance(connection.sock, ssl.SSLSocket):
                raise CaptureError(f"port {port} did not set up TLS; nothing was sent")
            der = connection.sock.getpeercert(binary_form=True)
            if expected is not None and (der is None or fingerprint(der) != expected):
                raise CaptureError(f"port {port} presented a different certificate; nothing was sent")
            headers = {"Accept": "application/json", "Content-Type": "application/json"}
            connection.request("POST", "/", body=body, headers=headers)
            return connection.getresponse().read(MAX_ANSWER)
        finally:
            connection.close()

    return post


def http_get_json(host: str, port: int = REST_PORT) -> GetJson:
    """A GET on the plain REST port, returning the decoded JSON."""

    def get(path: str) -> JsonValue:
        connection = http.client.HTTPConnection(host, port, timeout=TIMEOUT)
        try:
            connection.request("GET", path, headers={"Accept": "application/json"})
            response = connection.getresponse()
            body = response.read(MAX_ANSWER)
        finally:
            connection.close()
        if response.status != 200:
            raise CaptureError(f"GET {path} answered HTTP {response.status}")
        return json.loads(body)

    return get


def port_answers(host: str, port: int, timeout: float = 1.0) -> bool:
    """Whether a TCP connection to the port is accepted."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def server_fingerprint(host: str, port: int) -> str:
    """The fingerprint of the certificate a TLS port presents."""
    pem = ssl.get_server_certificate((host, port), timeout=TIMEOUT)
    return fingerprint(ssl.PEM_cert_to_DER_cert(pem))


@dataclass
class Answer:
    """One JSON-RPC exchange: what was asked and what came back."""

    method: str
    params: dict[str, JsonValue]
    result: JsonValue = None
    error: dict[str, JsonValue] | None = None

    def record(self) -> dict[str, JsonValue]:
        return {"error": self.error, "method": self.method, "params": self.params, "result": self.result}


def parse_error(answer: dict[str, JsonValue]) -> dict[str, JsonValue] | None:
    """The error of an answer in either shape the TV uses, or None.

    It is either the JSON-RPC `error` object or a flat top-level `code` and
    `message`.
    """
    error = answer.get("error")
    if isinstance(error, dict):
        return {"code": error.get("code"), "data": error.get("data"), "message": error.get("message")}
    if "code" in answer and "result" not in answer:
        return {"code": answer.get("code"), "data": answer.get("data"), "message": answer.get("message")}
    return None


@dataclass
class IpControl:
    """IP Control's JSON-RPC 2.0, one request per connection."""

    post: Post
    token: str | None
    allow_pairing: bool = False
    _next_id: int = 1

    def call(self, method: str, **params: JsonValue) -> Answer:
        """Call a method with the token and any further parameters."""
        if method == PAIRING_METHOD:
            raise CaptureError("pairing goes through pair(), never call()")
        if self.token is None:
            raise CaptureError(f"{method} needs a token: give --token-file or SMART_TV_TOKEN")
        return self._send(method, {"AccessToken": self.token, **params})

    def pair(self) -> str:
        """Ask the TV for a new token. This puts a prompt on its screen."""
        if not self.allow_pairing:
            raise CaptureError(
                "pairing needs --allow-pairing: it prompts on the TV and may sign another controller out"
            )
        answer = self._send(PAIRING_METHOD, None)
        token = answer.result.get("AccessToken") if isinstance(answer.result, dict) else None
        if answer.error is not None or not isinstance(token, str) or not token:
            raise CaptureError(f"the TV did not hand out a token (error {answer.error and answer.error.get('code')})")
        return token

    def _send(self, method: str, params: dict[str, JsonValue] | None) -> Answer:
        request_id = self._next_id
        self._next_id += 1
        request: dict[str, JsonValue] = {"id": request_id, "jsonrpc": "2.0", "method": method}
        if params is not None:
            request["params"] = params
        raw = self.post(json.dumps(request).encode())
        try:
            decoded = json.loads(raw)
        except ValueError as exception:
            raise CaptureError(f"{method} answered something that is not JSON") from exception
        if not isinstance(decoded, dict):
            raise CaptureError(f"{method} answered JSON that is not an object")
        # The id can come back as a string, so it is compared as text.
        if "id" in decoded and str(decoded["id"]) != str(request_id):
            raise CaptureError(f"{method} answered another request's id")
        return Answer(method, params or {}, decoded.get("result"), parse_error(decoded))


# --------------------------------------------------------------------------
# The state file, outside the repository


def load_state(path: Path) -> dict[str, JsonValue]:
    """The state recorded by earlier runs, or an empty one."""
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    return state if isinstance(state, dict) else {}


def save_state(path: Path, state: dict[str, JsonValue]) -> None:
    """Write the state, readable by its owner only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o600)


def known_fingerprint(state: dict[str, JsonValue], host: str, port: int) -> str | None:
    """The fingerprint recorded for a host and port, if any."""
    value = state.get("fingerprints", {}).get(f"{host}:{port}")
    return value if isinstance(value, str) else None


# --------------------------------------------------------------------------
# Commands


def utc_now() -> datetime:
    """The current time, in UTC."""
    return datetime.now(UTC)


def print_line(line: str) -> None:
    """Write one line to standard output."""
    sys.stdout.write(line + "\n")


@dataclass
class Context:
    """What every command needs: the TV, the paths and the I/O to use."""

    host: str
    token: str | None
    out: Path
    state_path: Path
    allow_pairing: bool
    token_file: Path | None
    get_json: GetJson
    ip_control: IpControl
    sanitizer: Sanitizer
    # Functions given through default_factory, so that each is a plain value of
    # the instance and never read as a method of the class.
    fingerprint_of: Callable[[str, int], str] = field(default_factory=lambda: server_fingerprint)
    port_answers: Callable[[str, int], bool] = field(default_factory=lambda: port_answers)
    ask: Callable[[str], str] = field(default_factory=lambda: input)
    say: Callable[[str], None] = field(default_factory=lambda: print_line)
    now: Callable[[], datetime] = field(default_factory=lambda: utc_now)
    clock: Callable[[], float] = field(default_factory=lambda: time.monotonic)
    sleep: Callable[[float], None] = field(default_factory=lambda: time.sleep)

    def stamp(self) -> str:
        return self.now().isoformat(timespec="seconds")


def firmware(context: Context) -> str | None:
    """The firmware version, read from the TV, if it answers."""
    answer = context.ip_control.call("getDeviceInformation")
    result = answer.result if isinstance(answer.result, dict) else {}
    value = result.get("FWVersion")
    return value if isinstance(value, str) else None


def command_read(context: Context, state: str) -> list[Path]:
    """Store the REST answer and every IP Control read."""
    written = []
    meta: dict[str, JsonValue] = {"captured": context.stamp(), "state": state}
    try:
        rest: JsonValue = context.get_json("/api/v2/")
    except (OSError, CaptureError, ValueError) as exception:
        rest = {"unreachable": type(exception).__name__}
    written.append(write_json(context.out / f"{state}-rest.json", {**meta, "answer": rest}, context.sanitizer))
    if context.token is None:
        context.say("No token given: only the REST answer was captured.")
        return written
    meta["firmware"] = firmware(context)
    for method in READS:
        record = {**meta, **context.ip_control.call(method).record()}
        written.append(write_json(context.out / f"{state}-{method}.json", record, context.sanitizer))
    return written


def power_sample(context: Context, start: float) -> dict[str, JsonValue]:
    """One second of the guided power capture. It sends no command."""
    sample: dict[str, JsonValue] = {"t": round(context.clock() - start, 1)}
    try:
        device = context.get_json("/api/v2/").get("device", {})
        sample["rest_power"] = device.get("PowerState")
    except (OSError, CaptureError, ValueError, AttributeError) as exception:
        sample["rest_power"] = None
        sample["rest_error"] = type(exception).__name__
    sample["ports"] = {str(port): context.port_answers(context.host, port) for port in PROBED_PORTS}
    if context.token is not None:
        try:
            answer = context.ip_control.call("powerControl")
            sample["ip_power"] = answer.result.get("power") if isinstance(answer.result, dict) else answer.result
            sample["ip_error"] = answer.error and answer.error.get("code")
        except (OSError, CaptureError) as exception:
            sample["ip_power"] = None
            sample["ip_error"] = type(exception).__name__
    return sample


def samples(context: Context, duration: float | None) -> Iterator[dict[str, JsonValue]]:
    """Samples once a second, for `duration` seconds or until interrupted."""
    start = context.clock()
    while duration is None or context.clock() - start < duration:
        tick = context.clock()
        yield power_sample(context, start)
        context.sleep(max(0.0, 1.0 - (context.clock() - tick)))


def command_power(context: Context, duration: float | None, label: str) -> Path:
    """The guided power capture, written every minute and at the end."""
    context.say("Recording once a second. Switch the TV off with its own remote now, and on again when asked.")
    context.say("Nothing is sent to the TV but reads. Stop with Ctrl-C.")
    record: dict[str, JsonValue] = {"captured": context.stamp(), "label": label, "samples": []}
    path = context.out / f"power-{label}.json"
    try:
        for sample in samples(context, duration):
            record["samples"].append(sample)
            if len(record["samples"]) % 60 == 0:
                write_json(path, record, context.sanitizer)
    except KeyboardInterrupt:
        context.say("Stopped.")
    return write_json(path, record, context.sanitizer)


def command_certs(context: Context) -> Path:
    """Record each TLS port's fingerprint; the capture says only if it changed."""
    state = load_state(context.state_path)
    fingerprints = state.setdefault("fingerprints", {})
    ports: dict[str, JsonValue] = {}
    for port in TLS_PORTS:
        key = f"{context.host}:{port}"
        try:
            current = context.fingerprint_of(context.host, port)
        except OSError as exception:
            ports[str(port)] = {"unreachable": type(exception).__name__}
            continue
        previous = fingerprints.get(key)
        ports[str(port)] = {"changed": previous is not None and previous != current, "first_seen": previous is None}
        fingerprints[key] = current
    save_state(context.state_path, state)
    return write_json(
        context.out / "certificates.json", {"captured": context.stamp(), "ports": ports}, context.sanitizer
    )


def current_value(answer: Answer, param: str) -> JsonValue:
    """The parameter's value in a read's answer."""
    if isinstance(answer.result, dict):
        return answer.result.get(param)
    return answer.result


def command_probe(context: Context, method: str, param: str, value: str, state: str) -> Path:
    """One supervised write probe, each write confirmed at the keyboard."""
    if method == PAIRING_METHOD:
        raise CaptureError("pairing is not a probe")
    new: JsonValue = int(value) if re.fullmatch(r"-?\d+", value) else value
    steps: list[dict[str, JsonValue]] = []
    original_read = context.ip_control.call(method)
    steps.append({"step": "read original", **original_read.record()})
    original = current_value(original_read, param)
    if original is None:
        raise CaptureError(f"{method} did not report {param}; nothing was changed")
    written: dict[str, JsonValue] = {"captured": context.stamp(), "method": method, "state": state, "steps": steps}
    path = context.out / f"{state}-probe-{method}.json"
    if context.ask(f"Set {param} from {original!r} to {new!r}? [y/N] ").strip().lower() != "y":
        steps.append({"step": "declined"})
        return write_json(path, written, context.sanitizer)
    steps.append({"step": "write", **context.ip_control.call(method, **{param: new}).record()})
    steps.append({"step": "read back", **context.ip_control.call(method).record()})
    while context.ask(f"Restore {param} to {original!r}? [y/N] ").strip().lower() != "y":
        context.say("The original has to be restored before the probe ends.")
    steps.append({"step": "restore", **context.ip_control.call(method, **{param: original}).record()})
    final = context.ip_control.call(method)
    steps.append({"step": "read again", **final.record()})
    written["restored"] = current_value(final, param) == original
    if not written["restored"]:
        context.say(f"Warning: {param} reads {current_value(final, param)!r}, not the original {original!r}.")
    return write_json(path, written, context.sanitizer)


def command_pair(context: Context) -> None:
    """Pair, and store the new token in the token file without printing it."""
    if context.token_file is None:
        raise CaptureError("pairing needs --token-file, where the new token is stored")
    context.say("Look at the TV: it asks to allow this device. The prompt stays about 30 seconds.")
    token = context.ip_control.pair()
    context.token_file.parent.mkdir(parents=True, exist_ok=True)
    context.token_file.write_text(token + "\n", encoding="utf-8")
    context.token_file.chmod(0o600)
    context.say(f"Token stored in {context.token_file}.")


# --------------------------------------------------------------------------
# The command line


def inside(path: Path, directory: Path) -> bool:
    """Whether a path lies inside a directory."""
    return path.resolve().is_relative_to(directory.resolve())


def read_token(token_file: Path | None, environ: dict[str, str]) -> str | None:
    """The token from its file, outside the repository, or the environment."""
    if token_file is not None:
        if inside(token_file, REPOSITORY) and (REPOSITORY / ".git").exists():
            raise CaptureError("the token file must be outside the repository")
        try:
            return token_file.read_text(encoding="utf-8").strip() or None
        except FileNotFoundError:
            return None
    return environ.get("SMART_TV_TOKEN") or None


def parser() -> argparse.ArgumentParser:
    """The command line."""
    top = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    top.add_argument("--host", default=os.environ.get("SMART_TV_HOST"), help="the TV's address (SMART_TV_HOST)")
    top.add_argument("--token-file", type=Path, default=None, help="a file outside the repository holding the token")
    top.add_argument("--out", type=Path, default=DEFAULT_OUT, help="where the sanitized files go")
    top.add_argument("--state-file", type=Path, default=DEFAULT_STATE, help="fingerprints, kept outside the repo")
    top.add_argument("--allow-pairing", action="store_true", help="let `pair` prompt on the TV")
    commands = top.add_subparsers(dest="command", required=True)
    read = commands.add_parser("read", help="store the REST answer and every IP Control read")
    read.add_argument("--state", required=True, help="what the TV shows: home, hdmi, app, hdr, standby")
    power = commands.add_parser("power", help="the guided power capture")
    power.add_argument("--duration", type=float, default=None, help="seconds; until Ctrl-C if left out")
    power.add_argument("--label", default="transitions", help="names the file: power-<label>.json")
    commands.add_parser("certs", help="record whether each TLS certificate changed")
    probe = commands.add_parser("probe", help="one supervised, reversible write")
    probe.add_argument("method")
    probe.add_argument("param")
    probe.add_argument("value")
    probe.add_argument("--state", required=True, help="what the TV shows during the probe")
    commands.add_parser("pair", help="ask the TV for a new token (needs --allow-pairing)")
    return top


def build_context(arguments: argparse.Namespace, environ: dict[str, str]) -> Context:
    """The real context: sockets to the TV, the console, the clock."""
    if not arguments.host:
        raise CaptureError("give the TV's address with --host or SMART_TV_HOST")
    token_file = arguments.token_file or (
        Path(environ["SMART_TV_TOKEN_FILE"]) if environ.get("SMART_TV_TOKEN_FILE") else None
    )
    token = read_token(token_file, environ)
    state = load_state(arguments.state_file)
    expected = known_fingerprint(state, arguments.host, IP_CONTROL_PORT)
    if token is not None and expected is None and arguments.command != "certs":
        raise CaptureError("run `certs` once first, so the token is only ever sent to a known certificate")
    return Context(
        host=arguments.host,
        token=token,
        out=arguments.out,
        state_path=arguments.state_file,
        allow_pairing=arguments.allow_pairing,
        token_file=token_file,
        get_json=http_get_json(arguments.host),
        ip_control=IpControl(https_post(arguments.host, IP_CONTROL_PORT, expected), token, arguments.allow_pairing),
        sanitizer=Sanitizer(secrets=[token] if token else [], hosts=[arguments.host]),
    )


def run(arguments: argparse.Namespace, context: Context) -> None:
    """Run the chosen command."""
    if arguments.command == "read":
        written = command_read(context, arguments.state)
        context.say(f"Wrote {len(written)} file(s) to {context.out}.")
    elif arguments.command == "power":
        context.say(f"Wrote {command_power(context, arguments.duration, arguments.label)}.")
    elif arguments.command == "certs":
        context.say(f"Wrote {command_certs(context)}.")
    elif arguments.command == "probe":
        path = command_probe(context, arguments.method, arguments.param, arguments.value, arguments.state)
        context.say(f"Wrote {path}.")
    elif arguments.command == "pair":
        if not context.allow_pairing:
            raise CaptureError(
                "pairing needs --allow-pairing: it prompts on the TV and may sign another controller out"
            )
        command_pair(context)


def main(
    argv: list[str] | None = None,
    environ: dict[str, str] | None = None,
    make_context: Callable[[argparse.Namespace, dict[str, str]], Context] = build_context,
) -> int:
    """Run the script; 0 on success, 2 on a refusal or failure."""
    arguments = parser().parse_args(argv)
    env = dict(os.environ) if environ is None else environ
    try:
        run(arguments, make_context(arguments, env))
    except CaptureError as exception:
        sys.stderr.write(f"capture: {exception}\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
