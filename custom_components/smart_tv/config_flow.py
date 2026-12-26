"""The config flow for Smart TV: find the TV by its address, then pair with it.

The same steps serve an entry that exists: when the TV no longer takes our token or
presents another certificate, and when the user changes the address or pairs again.
"""

import asyncio
import logging
from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager, suppress
from typing import Any

import probatio
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_HOST, CONF_MAC, CONF_MODEL, CONF_MODEL_ID, CONF_NAME
from homeassistant.data_entry_flow import section
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from yarl import URL

from .const import CONF_FINGERPRINT, CONF_FIRMWARE, CONF_PRESENTED, DOMAIN
from .line import async_line
from .neighbors import async_integration_names, async_other_entries
from .runtime import SmartTvRuntime
from .samsung.errors import (
    CommandError,
    NoFreeTokenError,
    SmartTvError,
    TokenRejectedError,
    TvConnectionError,
    TvRefusedError,
    TvResponseError,
    TvTimeoutError,
)
from .samsung.ip_control import IpControlClient, read_fingerprint
from .samsung.models import DeviceInfo, PowerState
from .samsung.rest import RestClient
from .session import create_ip_control_session

_LOGGER = logging.getLogger(__name__)

SECTION_TOKEN = "existing_token"

# The TV can miss a read, above all right after a prompt was answered.
ATTEMPTS = 3
ATTEMPT_DELAY = 2.0

USER_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_HOST): TextSelector(),
        probatio.Optional(CONF_NAME): TextSelector(),
    }
)

ADDRESS_SCHEMA = probatio.Schema({probatio.Required(CONF_HOST): TextSelector()})


def _ip_control_schema(*, collapsed: bool) -> probatio.Schema:
    """One optional field, out of the way unless it is what went wrong."""
    password = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
    return probatio.Schema(
        {
            probatio.Required(SECTION_TOKEN): section(
                probatio.Schema({probatio.Optional(CONF_ACCESS_TOKEN): password}), {"collapsed": collapsed}
            )
        }
    )


class SmartTvConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a Smart TV."""

    VERSION = 1

    def __init__(self) -> None:
        """Start with nothing known."""
        self._host = ""
        self._name: str | None = None
        # The entry that exists already, if this is about one.
        self._entry: ConfigEntry | None = None
        self._device: DeviceInfo | None = None
        self._device_id: str | None = None
        self._mac: str | None = None
        # The certificate that the token is sent to, and the one that the TV presented
        # instead, which only the user can make the first.
        self._fingerprint = b""
        self._presented = b""
        # The token to try, or to store; None if the TV has to be asked for one.
        self._token: str | None = None
        self._pairing: asyncio.Task[str] | None = None
        # What went wrong with the last attempt, for the form to say.
        self._error: str | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the TV's address, and look who is there."""
        if user_input is None:
            return self.async_show_form(step_id="user", data_schema=USER_SCHEMA)

        self._host = _host_in(user_input[CONF_HOST])
        self._name = user_input.get(CONF_NAME, "").strip() or None
        try:
            self._device = await self._async_read_device()
        except TvResponseError:
            return self.async_abort(reason="not_supported")
        except SmartTvError, ValueError:
            return self.async_abort(reason="cannot_connect")
        if not self._device.is_tizen:
            return self.async_abort(reason="not_supported")

        self._device_id, self._mac = self._device.device_id, self._device.mac
        await self.async_set_unique_id(self._device_id)
        self._abort_if_unique_id_configured(updates={CONF_HOST: self._host})
        if self._device.power is PowerState.STANDBY:
            self._error = "tv_is_off"
        return await self.async_step_ip_control()

    async def async_step_ip_control(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Explain what pairing needs and costs, then pair, or take a token that exists."""
        typed = ""
        if user_input is not None:
            typed = user_input[SECTION_TOKEN].get(CONF_ACCESS_TOKEN, "").strip()
            self._error = await (self._async_check_token(typed) if typed else self._async_prepare_pairing())
            if self._entry_is_gone():
                return self.async_abort(reason="entry_removed")
            if self._error == "another_tv":
                return self._abort_for_another_tv()
            if self._error == "certificate_changed":
                return await self._async_show_certificate()
            if self._error is None:
                return await (self.async_step_finish() if typed else self.async_step_pairing())

        assert self._device_id is not None
        others = async_other_entries(self.hass, host=self._host, mac=self._mac, device_id=self._device_id)
        return self.async_show_form(
            step_id="ip_control",
            data_schema=_ip_control_schema(collapsed=not typed),
            errors={"base": self._error} if self._error else None,
            description_placeholders={"others": ", ".join(await async_integration_names(self.hass, others)) or "–"},
        )

    async def async_step_pairing(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Wait while the prompt is on the TV's screen."""
        if self._pairing is None:
            self._pairing = self.hass.async_create_task(self._async_pair(), "smart_tv pairing")
        if not self._pairing.done():
            return self.async_show_progress(step_id="pairing", progress_action="pairing", progress_task=self._pairing)
        pairing, self._pairing = self._pairing, None
        try:
            self._token = pairing.result()
        except NoFreeTokenError:
            self._error = "no_free_token"
        except TvRefusedError:
            self._error = "ip_remote_disabled"
        except CommandError:
            # Somebody said no.
            self._error = "prompt_not_accepted"
        except TvTimeoutError as err:
            # Nobody answered the prompt, unless there was none.
            self._error = "prompt_not_accepted" if err.sent else "connection_lost"
        except SmartTvError:
            self._error = "connection_lost"
        except Exception:
            # It has to end here: the interface would call this step again, and put
            # a second prompt on the screen.
            _LOGGER.exception("Unexpected error while pairing")
            self._error = "unknown"
        else:
            return self.async_show_progress_done(next_step_id="finish")
        return self.async_show_progress_done(next_step_id="ip_control")

    async def async_step_finish(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Create the entry, with what the TV says about itself, or update the one there is."""
        assert self._token is not None
        if self._entry_is_gone():
            return self.async_abort(reason="entry_removed")
        if self._entry is not None:
            return self.async_update_reload_and_abort(self._entry, data_updates=self._renewed(self._token))
        assert self._device is not None
        firmware = None
        async with self._client(self._token) as client:
            for attempt in range(ATTEMPTS):
                if attempt:
                    await asyncio.sleep(ATTEMPT_DELAY)
                try:
                    firmware = (await client.read_device_information()).firmware
                except SmartTvError:
                    # Not worth another prompt: the firmware can be read later.
                    continue
                break
        return self.async_create_entry(
            title=self._name or self._device.name or "Smart TV",
            data={
                CONF_ACCESS_TOKEN: self._token,
                CONF_FINGERPRINT: self._fingerprint.hex(),
                CONF_FIRMWARE: firmware,
                CONF_HOST: self._host,
                CONF_MAC: self._device.mac,
                CONF_MODEL: self._device.model_name,
                CONF_MODEL_ID: self._device.model,
            },
        )

    # For an entry that exists.

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start here when the TV rejected the token, or presented another certificate."""
        self._load(self._get_reauth_entry())
        if (presented := entry_data.get(CONF_PRESENTED)) is not None:
            self._presented = bytes.fromhex(presented)
            return await self._async_show_certificate()
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Say that the TV rejected the token, before pairing again."""
        self._token = None
        if user_input is not None:
            return await self.async_step_ip_control()
        return self.async_show_form(
            step_id="reauth_confirm", description_placeholders={"name": self._existing_entry.title}
        )

    async def async_step_certificate_changed(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show both certificates, and go on with the new one if the user says so."""
        if user_input is not None:
            shown = self._presented
            self._error = await self._async_look_again() or await self._async_read_certificate()
            if self._error == "another_tv":
                return self._abort_for_another_tv()
            if self._error == "certificate_changed" and self._presented == shown:
                self._fingerprint = shown
                self._error = None
            if self._error is None and self._token is None:
                return await self.async_step_ip_control()
            if self._error is None:
                self._error = await self._async_try_token(self._token)
            if self._error is None:
                return await self.async_step_finish()
            if self._error == "token_rejected":
                self._error = None
                return await self.async_step_reauth_confirm()
        return self.async_show_form(
            step_id="certificate_changed",
            errors={"base": self._error} if self._error else None,
            description_placeholders={
                "name": self._existing_entry.title,
                "new": _ends(self._presented),
                "old": _ends(bytes.fromhex(self._existing_entry.data[CONF_FINGERPRINT])),
            },
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask what to change."""
        self._load(self._get_reconfigure_entry())
        return self.async_show_menu(step_id="reconfigure", menu_options=["address", "pair_again"])

    async def async_step_address(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Take a new address, if the same TV answers there."""
        error = None
        if user_input is not None:
            host = _host_in(user_input[CONF_HOST])
            try:
                device = await self._async_read_device(host)
            except TvResponseError:
                error = "not_supported"
            except SmartTvError, ValueError:
                error = "cannot_connect"
            else:
                if device.device_id != self._device_id:
                    return self._abort_for_another_tv()
                self._host = host
                return await self._async_finish_address()
        return self.async_show_form(
            step_id="address",
            data_schema=self.add_suggested_values_to_schema(ADDRESS_SCHEMA, user_input or {CONF_HOST: self._host}),
            errors={"base": error} if error else None,
        )

    async def _async_finish_address(self) -> ConfigFlowResult:
        """Store the new address, unless the certificate or the token needs the user.

        Whatever else IP Control says does not matter: the TV is ours.
        """
        error = await self._async_read_certificate()
        if error == "certificate_changed":
            return await self._async_show_certificate()
        if error is None and await self._async_try_token(self._token) == "token_rejected":
            return await self.async_step_reauth_confirm()
        return await self.async_step_finish()

    async def async_step_pair_again(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Replace the token, whether the TV still takes it or not."""
        self._token = None
        return await self.async_step_ip_control()

    def _load(self, entry: ConfigEntry) -> None:
        """Start from what an entry holds."""
        self._entry = entry
        self._device_id = entry.unique_id
        self._fingerprint = bytes.fromhex(entry.data[CONF_FINGERPRINT])
        self._host = entry.data[CONF_HOST]
        self._mac = entry.data.get(CONF_MAC)
        self._token = entry.data[CONF_ACCESS_TOKEN]

    @property
    def _existing_entry(self) -> ConfigEntry:
        assert self._entry is not None
        return self._entry

    def _entry_is_gone(self) -> bool:
        """Whether the entry was removed meanwhile: only a reauthentication ends with it."""
        return self._entry is not None and self.hass.config_entries.async_get_entry(self._entry.entry_id) is None

    async def _async_show_certificate(self) -> ConfigFlowResult:
        """Ask about the certificate that the TV has just presented."""
        self._error = None
        return await self.async_step_certificate_changed()

    def _abort_for_another_tv(self) -> ConfigFlowResult:
        return self.async_abort(reason="another_tv" if self._entry is None else "unique_id_mismatch")

    # What the steps have in common.

    async def _async_read_device(self, host: str | None = None) -> DeviceInfo:
        """Read who is at the address, more than once if need be."""
        client = RestClient(async_get_clientsession(self.hass), host or self._host)
        for _ in range(ATTEMPTS - 1):
            try:
                return await client.read_device()
            except TvConnectionError:
                await asyncio.sleep(ATTEMPT_DELAY)
        return await client.read_device()

    async def _async_prepare_pairing(self) -> str | None:
        """See that the TV is on and that IP Control answers; otherwise, what is wrong."""
        if (error := await self._async_look_again()) is not None:
            return error
        assert self._device is not None
        if self._device.power is PowerState.STANDBY:
            return "tv_is_off"
        return await self._async_read_certificate()

    async def _async_look_again(self) -> str | None:
        """See that the TV of the first step, or of the entry, is still the one at the address.

        The form may have been open for long. Another TV would show the prompt, or
        be sent the token, since its certificate is only learned after this.
        """
        try:
            device = await self._async_read_device()
        except SmartTvError:
            return "connection_lost"
        if device.device_id != self._device_id:
            return "another_tv"
        self._device = device
        return None

    async def _async_read_certificate(self) -> str | None:
        """Learn the certificate that the token will be bound to; otherwise, what is wrong.

        An entry has one already, and another takes its place only after the user has
        seen it: the token may be on its way to somebody else.
        """
        try:
            async with self._line(), create_ip_control_session(self.hass) as session:
                self._presented = await read_fingerprint(session, self._host)
        except TvRefusedError:
            return "ip_remote_disabled"
        except SmartTvError:
            return "connection_lost"
        if self._entry is None:
            self._fingerprint = self._presented
        return None if self._presented == self._fingerprint else "certificate_changed"

    async def _async_check_token(self, token: str) -> str | None:
        """Try a token that was typed in; otherwise, what is wrong."""
        if (error := await self._async_look_again() or await self._async_read_certificate()) is not None:
            return error
        if (error := await self._async_try_token(token)) is None:
            self._token = token
        return error

    async def _async_try_token(self, token: str | None) -> str | None:
        """Try a token with one read, which shows no prompt; otherwise, what is wrong."""
        try:
            async with self._client(token) as client:
                await client.read_power()
        except TokenRejectedError:
            return "token_rejected"
        except CommandError:
            return "tv_refused"
        except SmartTvError:
            return "connection_lost"
        return None

    async def _async_pair(self) -> str:
        """Put the prompt on the screen, once, and wait for the answer."""
        async with self._client(None) as client:
            token = await client.pair()
            self._hand_on(token)
        return token

    def _hand_on(self, token: str) -> None:
        """Store the entry's new token at once, and give it to the client that is running.

        The TV no longer knows the old one. The flow may be left before its last step, and
        what waited behind the question is sent before that step reloads the entry. A
        reload from here would end the flow.
        """
        if self._entry is None or self._entry_is_gone():
            return
        before = self._entry.data
        self.hass.config_entries.async_update_entry(self._entry, data={**before, **self._renewed(token)})
        runtime: SmartTvRuntime | None = getattr(self._entry, "runtime_data", None)
        if runtime is not None and before[CONF_HOST] == self._host:
            runtime.ip_control.renew(token, self._fingerprint)

    def _renewed(self, token: str) -> dict[str, Any]:
        """What changes in an entry: the token, and whom it is for."""
        return {
            CONF_ACCESS_TOKEN: token,
            CONF_FINGERPRINT: self._fingerprint.hex(),
            CONF_HOST: self._host,
        }

    @asynccontextmanager
    async def _client(self, token: str | None) -> AsyncGenerator[IpControlClient]:
        """Talk to the TV for as long as the block lasts."""
        async with self._line(), create_ip_control_session(self.hass) as session:
            client = IpControlClient(session, self._host, fingerprint=self._fingerprint, token=token)
            try:
                yield client
            finally:
                await client.close()

    def _line(self) -> asyncio.Lock:
        """Keep the requests of the TV's entry waiting, and those of any other flow."""
        assert self._device_id is not None
        return async_line(self.hass, self._device_id)


def _ends(fingerprint: bytes) -> str:
    """The start and the end of a fingerprint, which is enough to compare two."""
    return f"{fingerprint[:4].hex(':')} … {fingerprint[-4:].hex(':')}".upper()


def _host_in(text: str) -> str:
    """The host in what was typed, which may be a whole URL, or have a port."""
    text = text.strip()
    with suppress(ValueError):
        return URL(text if "://" in text else f"http://{text}").host or text
    # A bare IPv6 address, for one, is no URL. Capitals make no difference in any.
    return text.lower()
