"""IP Control: JSON-RPC 2.0 over HTTPS on port 1516, with an access token.

The TV is reported to handle one connection at a time and to reset overlapping
ones (a hypothesis: see V10 in docs/protocol.md), so everything goes through one
queue. That queue is also what lets a command overtake the reads of the poll.
"""

import asyncio
import json
import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import Any

import aiohttp
from yarl import URL

from .errors import (
    CommandError,
    CommandRefusedError,
    InvalidParamsError,
    MethodNotAvailableError,
    NoFreeTokenError,
    NotSupportedError,
    TokenRejectedError,
    TvCertificateError,
    TvConnectionError,
    TvPausedError,
    TvRefusedError,
    TvResponseError,
)
from .models import DeviceInformation, PowerState, TvStates, power_from_result
from .traffic import MethodRecord, Traffic, now
from .transport import Answer, exchange

_LOGGER = logging.getLogger(__name__)

IP_CONTROL_PORT = 1516

COMMAND_TIMEOUT = 5.0
# The prompt stays on the screen for about 30 seconds.
PAIRING_TIMEOUT = 30.0
# For asking a TV that is believed to be off whether it is.
PROBE_TIMEOUT = 2.0

# A failure that took this long means a TV that went silent, and background reads
# then pause this long, so that they do not pile up behind one another. Not while
# the TV is starting.
SILENCE = 1.0
PAUSE = 10.0

# After a `powerOn` the Q70C can leave the network for 72 s (measured) while its
# screen is already on. Silence means nothing until this has passed.
POWER_ON_WINDOW = 90.0

PAIRING_METHOD = "createAccessToken"

# Both are needed: without them some models answer HTTP 400.
HEADERS = {"Accept": "application/json", "Content-Type": "application/json"}

PARSE_ERROR = -32700
FAILED = -32002

_ERRORS: dict[int, type[CommandError]] = {
    -32000: CommandRefusedError,
    -32001: NotSupportedError,
    FAILED: CommandRefusedError,
    -32003: CommandRefusedError,
    -32010: TokenRejectedError,
    -32011: NoFreeTokenError,
    -32601: MethodNotAvailableError,
    -32602: InvalidParamsError,
}


class Priority(IntEnum):
    """Who is waiting: a person or an automation, or only the poll."""

    USER = 0
    BACKGROUND = 1


class PowerOnAnswer(Enum):
    """What became of a `powerOn`. None of the three is a failure."""

    # The TV said yes.
    ACCEPTED = "accepted"
    # The TV answered "Failed", which some sets do in standby while they turn on.
    REFUSED = "refused"
    # The connection broke off, or no answer came. The TV is probably turning on:
    # the Q70C does this, and then leaves the network for about a minute.
    UNANSWERED = "unanswered"


@dataclass(eq=False, slots=True)
class _Job:
    """A request in the queue. Its parameters never hold the token."""

    method: str
    params: Mapping[str, Any]
    priority: Priority
    timeout: float
    result: asyncio.Future[Any] = field(default_factory=lambda: asyncio.get_running_loop().create_future())
    waiting: int = 0


async def read_fingerprint(session: aiohttp.ClientSession, host: str, port: int = IP_CONTROL_PORT) -> bytes:
    """Read the SHA-256 of the TV's certificate, without sending a request.

    It asks for a certificate that cannot exist, so aiohttp stops after the TLS
    handshake and says which one it met.
    """
    try:
        await exchange(session, "GET", _root(host, port), timeout=COMMAND_TIMEOUT, fingerprint=bytes(32))
    except TvCertificateError as err:
        return err.fingerprint
    raise TvResponseError("The TV presented no certificate")


class IpControlClient:
    """One conversation at a time with one TV.

    The token goes only to the certificate with the given fingerprint. Once the TV
    rejects the token, or presents another certificate, nothing more is sent: a new
    client, with what the user confirmed, takes this one's place.
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        *,
        fingerprint: bytes,
        token: str | None = None,
        port: int = IP_CONTROL_PORT,
        line: asyncio.Lock | None = None,
    ) -> None:
        """Talk to one TV, through a session that somebody else owns.

        It has to come from `create_session`: any other keeps connections open, and
        the queue only holds back requests.
        """
        self._session = session
        self._url = _root(host, port)
        self._fingerprint = fingerprint
        self._token = token
        self._next_id = 1
        self._queue: list[_Job] = []
        # Reads still in the queue that another caller may share, by method.
        self._shared: dict[str, _Job] = {}
        self._worker: asyncio.Task[None] | None = None
        # Held during each request. Whoever else talks to the same TV holds it too, and
        # everything in the queue waits.
        self._line = line or asyncio.Lock()
        self._closed = False
        self._paused_until = 0.0
        # Until then, a TV that does not answer is only starting. It counts from the
        # moment that `powerOn` is sent.
        self._starting_until = 0.0
        self._stopped_by: TokenRejectedError | TvCertificateError | None = None
        self._logged_params: set[str] = set()
        # Whether our token gets answers; None until that is known. One lost request does
        # not change it: `missed` counts them, and two in a row do.
        self.answers: bool | None = None
        self.missed = 0
        # When the last request was sent.
        self.asked_at = -math.inf
        # For the diagnostics: the reads that another one answered, how often the
        # background reads were paused, and what each method last said.
        self.traffic = Traffic(port)
        self.merged_reads = 0
        self.pauses = 0
        self.methods: dict[str, MethodRecord] = {}
        self.last_answers: dict[str, Mapping[str, Any]] = {}

    @property
    def fault(self) -> TokenRejectedError | TvCertificateError | None:
        """Why nothing is sent any more, if that is so."""
        return self._stopped_by

    @property
    def is_starting(self) -> bool:
        """Whether a `powerOn` was sent that the TV may still be busy with."""
        return asyncio.get_running_loop().time() < self._starting_until

    @property
    def is_paused(self) -> bool:
        """Whether background reads wait, because the TV went silent."""
        return asyncio.get_running_loop().time() < self._paused_until

    def end_starting(self) -> None:
        """Say that the TV is ready, or did not turn on: its silence counts again."""
        self._starting_until = 0.0

    def renew(self, host: str, token: str, fingerprint: bytes) -> None:
        """Go on with the token that the TV has just handed out, which ends the old one.

        The fingerprint is that of the certificate that it came from, which the user
        has confirmed if it is another one. A client for another address than the one
        that it came from does not get it: somebody else may be there.
        """
        if self._url != self._url.with_host(host):
            return
        self._token = token
        self._fingerprint = fingerprint
        self._stopped_by = None

    # What the TV can be asked.

    async def pair(self) -> str:
        """Put the pairing prompt on the screen, and wait for the token.

        Only ever called because a person asked for it: every call shows a new
        prompt, and may sign another controller out.
        """
        result = await self._submit(PAIRING_METHOD, {}, Priority.USER, PAIRING_TIMEOUT)
        token = result.get("AccessToken") if isinstance(result, dict) else None
        if not isinstance(token, str) or not token:
            raise TvResponseError("The TV handed out no token")
        return token

    async def read_power(
        self,
        priority: Priority = Priority.USER,
        timeout: float = COMMAND_TIMEOUT,  # noqa: ASYNC109 (one request's own limit)
    ) -> PowerState:
        """Read whether the TV is on. It answers in standby too."""
        return power_from_result(await self._read("powerControl", priority, timeout))

    async def read_states(self, priority: Priority = Priority.USER) -> TvStates:
        """Read the volume, the input and the modes. Only means something while on."""
        return TvStates.from_result(await self._read("getTVStates", priority))

    async def read_device_information(self, priority: Priority = Priority.USER) -> DeviceInformation:
        """Read the model, the firmware and the serial number."""
        return DeviceInformation.from_result(await self._read("getDeviceInformation", priority))

    async def power_on(self) -> PowerOnAnswer:
        """Send `powerOn`, once. Raises only if it did not reach the TV, or was not allowed."""
        try:
            await self._write("powerControl", power="powerOn")
        except CommandError as err:
            if err.code == FAILED:
                return PowerOnAnswer.REFUSED
            raise
        except TvResponseError:
            # It reached the TV, whatever this answer means.
            return PowerOnAnswer.UNANSWERED
        except TvConnectionError as err:
            if not err.sent:
                raise
            return PowerOnAnswer.UNANSWERED
        return PowerOnAnswer.ACCEPTED

    async def power_off(self) -> None:
        """Send `powerOff`."""
        await self._write("powerControl", power="powerOff")

    async def set_volume(self, level: int) -> None:
        """Set the volume, from 0 to 100."""
        await self._write("directVolumeControl", volume=level)

    async def step_volume(self, *, up: bool) -> None:
        """Turn the volume one step up or down."""
        await self._write("volumeUpDnControl", control="volumeUp" if up else "volumeDn")

    async def set_mute(self, *, muted: bool) -> None:
        """Mute, or unmute."""
        await self._write("muteControl", mute="muteOn" if muted else "muteOff")

    async def select_input(self, source: str) -> None:
        """Change to an input, by the TV's name for it, such as `HDMI1`."""
        await self._write("inputSourceControl", inputSource=source)

    async def send_key(self, key: str) -> None:
        """Press one key of the remote, by the TV's name for it."""
        await self._write("remoteKeyControl", remoteKey=key)

    async def close(self) -> None:
        """Stop for good. Whoever is still waiting gets an error."""
        self._closed = True
        # Before the wait below, which may itself be cancelled.
        for job in self._queue:
            _fail(job, _closed())
        self._queue.clear()
        self._shared.clear()
        if self._worker is not None:
            self._worker.cancel()
            await asyncio.wait([self._worker])

    # The queue.

    async def _read(self, method: str, priority: Priority, limit: float = COMMAND_TIMEOUT) -> dict[str, Any]:
        result = await self._submit(method, {}, priority, limit)
        if not isinstance(result, dict):
            raise TvResponseError("The TV's answer holds no values")
        self.last_answers[method] = result
        return result

    async def _write(self, method: str, **params: Any) -> None:
        await self._submit(method, params, Priority.USER, COMMAND_TIMEOUT)

    async def _submit(self, method: str, params: Mapping[str, Any], priority: Priority, limit: float) -> Any:
        """Queue a request, or join a read that is already queued, and wait for it."""
        if self._closed:
            raise _closed()
        job = self._share(method, params, priority, limit)
        if job is None:
            job = _Job(method, params, priority, limit)
            self._queue.append(job)
            if not params and method != PAIRING_METHOD:
                self._shared[method] = job
            if self._worker is None:
                self._worker = asyncio.create_task(self._work(), name="smart_tv IP Control queue")
        job.waiting += 1
        try:
            return await asyncio.shield(job.result)
        finally:
            job.waiting -= 1
            if not job.waiting and job in self._queue:
                # Everybody who wanted it was cancelled before it was sent.
                self._forget(job)

    def _share(self, method: str, params: Mapping[str, Any], priority: Priority, limit: float) -> _Job | None:
        """The queued read that also answers this one, if there is one."""
        if params or method == PAIRING_METHOD:
            # A read from before a write must not answer one from after it.
            self._shared.clear()
            return None
        if (job := self._shared.get(method)) is not None:
            self.merged_reads += 1
            job.priority = min(job.priority, priority)
            job.timeout = max(job.timeout, limit)
        return job

    def _forget(self, job: _Job) -> None:
        """Take a job out of the queue."""
        self._queue.remove(job)
        if self._shared.get(job.method) is job:
            del self._shared[job.method]

    async def _work(self) -> None:
        """Send what is queued, one at a time, until nothing is left."""
        try:
            while self._queue:
                async with self._line:
                    # Whoever asked may have given up meanwhile.
                    if self._queue:
                        await self._send_first()
        finally:
            self._worker = None

    async def _send_first(self) -> None:
        """Send the first of the most urgent: min keeps the order they came in."""
        job = min(self._queue, key=lambda queued: queued.priority)
        self._forget(job)
        try:
            result = await self._send(job)
        except asyncio.CancelledError:
            # The TV may have it already.
            _fail(job, _closed(sent=True))
            raise
        except Exception as err:
            # Ours or a bug, it belongs to whoever is waiting.
            _fail(job, err)
        else:
            job.result.set_result(result)

    # The wire.

    async def _send(self, job: _Job) -> Any:
        """Send one request, unless something says that it should not be sent."""
        if isinstance(self._stopped_by, TvCertificateError):
            raise TvCertificateError(self._stopped_by.fingerprint)
        if self._stopped_by is not None:
            raise TokenRejectedError(job.method, self._stopped_by.code)
        if job.priority is Priority.BACKGROUND and self.is_paused:
            raise TvPausedError
        record = self.methods.setdefault(job.method, MethodRecord())
        with self.traffic.request():
            try:
                result = await self._exchange(job)
            except CommandError as err:
                record.last_error = err.code
                record.last_error_at = now()
                if isinstance(err, NotSupportedError):
                    record.supported = False
                raise
        record.supported = True
        return result

    async def _exchange(self, job: _Job) -> Any:
        """Send one request, and learn from what becomes of it."""
        clock = asyncio.get_running_loop().time
        request_id = self._next_id
        self._next_id += 1
        started = self.asked_at = clock()
        # A `powerOn` that starts nothing takes back the window it opened, and leaves
        # alone the one that an earlier `powerOn` did.
        opens = job.params.get("power") == "powerOn" and not self.is_starting
        if opens:
            self._starting_until = started + POWER_ON_WINDOW
        try:
            answer = await exchange(
                self._session,
                "POST",
                self._url,
                timeout=job.timeout,
                headers=HEADERS,
                body=self._body(request_id, job),
                fingerprint=self._fingerprint,
            )
        except TvConnectionError as err:
            self.missed += 1
            if self.missed > 1 or isinstance(err, TvRefusedError):
                self.answers = False
            if opens and not err.sent:
                self.end_starting()
            if clock() - started >= SILENCE and clock() >= self._starting_until:
                self._paused_until = clock() + PAUSE
                self.pauses += 1
            _LOGGER.debug("%s failed: %s", job.method, err)
            raise
        except TvResponseError:
            # No use to us, but the TV is not silent.
            self.missed = 0
            self._paused_until = 0.0
            raise
        except TvCertificateError as err:
            self.answers = False
            if opens:
                self.end_starting()
            self._stopped_by = err
            raise
        self._paused_until = 0.0
        self.missed = 0
        self.answers = True
        try:
            return self._result(answer, request_id, job.method)
        except CommandError as err:
            if opens and err.code != FAILED:
                self.end_starting()
            if isinstance(err, TokenRejectedError):
                self.answers = False
                self._stopped_by = err
            raise

    def _body(self, request_id: int, job: _Job) -> bytes:
        """Write the request. Pairing alone goes without the token, and without parameters."""
        request: dict[str, Any] = {"id": request_id, "jsonrpc": "2.0", "method": job.method}
        if job.method != PAIRING_METHOD:
            request["params"] = {**job.params, "AccessToken": self._token}
        return json.dumps(request).encode()

    def _result(self, answer: Answer, request_id: int, method: str) -> Any:
        """Check an answer, and take the result out of it."""
        try:
            data = answer.json_object()
        except TvResponseError:
            answer.check_status()
            raise
        error = _error_in(data)
        # An error may come without an id, when the TV did not get as far as reading it.
        if str(data.get("id")) != str(request_id) and (error is None or data.get("id") is not None):
            raise TvResponseError("The TV answered another request")
        if error is not None:
            raise self._error(method, error)
        answer.check_status()
        if "result" not in data:
            raise TvResponseError("The TV's answer holds no result")
        return data["result"]

    def _error(self, method: str, error: Mapping[str, Any]) -> CommandError:
        """Turn an error answer into the exception for its code."""
        try:
            code = int(error["code"])
        except KeyError, OverflowError, TypeError, ValueError:
            raise TvResponseError("The TV answered with an error that has no code") from None
        _LOGGER.debug("%s answered error %s: %s", method, code, self._redact(error.get("data") or error.get("message")))
        if code == PARSE_ERROR and method != PAIRING_METHOD:
            # What some sets say to a token they no longer know. Our JSON is fine.
            return TokenRejectedError(method, code)
        if code == -32602 and method not in self._logged_params:
            self._logged_params.add(method)
            _LOGGER.warning("The TV does not accept the value sent with %s", method)
        return _ERRORS.get(code, CommandError)(method, code)

    def _redact(self, text: object) -> str:
        """Text from the TV, fit for the debug log."""
        return repr(text).replace(self._token, "**REDACTED**") if self._token else repr(text)


def _root(host: str, port: int) -> URL:
    return URL.build(scheme="https", host=host, port=port, path="/")


def _error_in(data: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """The error in an answer: a JSON-RPC `error`, or the flat form some sets use."""
    if (error := data.get("error")) is not None:
        return error if isinstance(error, dict) else {}
    return data if "code" in data and "result" not in data else None


def _closed(*, sent: bool = False) -> TvConnectionError:
    return TvConnectionError("The conversation with the TV was closed", sent=sent)


def _fail(job: _Job, error: BaseException) -> None:
    """Give a job's error to whoever waits for it, if anybody still does."""
    job.result.set_exception(error)
    # Marks it as seen, so that asyncio does not log it when nobody waits.
    job.result.exception()
