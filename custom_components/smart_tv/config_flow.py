"""The config flow for Smart TV: find the TV by its address, then pair with it."""

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from typing import Any

import probatio
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_HOST, CONF_MAC, CONF_MODEL, CONF_MODEL_ID, CONF_NAME
from homeassistant.data_entry_flow import section
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from yarl import URL

from .const import CONF_FINGERPRINT, CONF_FIRMWARE, DOMAIN
from .neighbors import async_integration_names, async_other_entries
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
        self._device: DeviceInfo | None = None
        self._fingerprint = b""
        self._token: str | None = None
        self._pairing: asyncio.Task[str] | None = None
        # What went wrong with the last attempt to pair, for the form to say.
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

        await self.async_set_unique_id(self._device.device_id)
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
            if self._error == "another_tv":
                return self.async_abort(reason=self._error)
            if self._error is None:
                return await (self.async_step_finish() if typed else self.async_step_pairing())

        assert self._device is not None
        others = async_other_entries(self.hass, host=self._host, mac=self._device.mac, device_id=self._device.device_id)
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
        """Create the entry, with what the TV says about itself."""
        assert self._device is not None
        assert self._token is not None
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

    async def _async_read_device(self) -> DeviceInfo:
        """Read who is at the address, more than once if need be."""
        client = RestClient(async_get_clientsession(self.hass), self._host)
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
        """See that the TV of the first step is still the one at the address.

        The form may have been open for long. Another TV would show the prompt, or
        be sent the token, since its certificate is only learned after this.
        """
        assert self._device is not None
        try:
            device = await self._async_read_device()
        except SmartTvError:
            return "connection_lost"
        if device.device_id != self._device.device_id:
            return "another_tv"
        self._device = device
        return None

    async def _async_read_certificate(self) -> str | None:
        """Learn the certificate that the token will be bound to; otherwise, what is wrong."""
        try:
            async with create_ip_control_session(self.hass) as session:
                self._fingerprint = await read_fingerprint(session, self._host)
        except TvRefusedError:
            return "ip_remote_disabled"
        except SmartTvError:
            return "connection_lost"
        return None

    async def _async_check_token(self, token: str) -> str | None:
        """Try a token with one read, which shows no prompt; otherwise, what is wrong."""
        if (error := await self._async_look_again() or await self._async_read_certificate()) is not None:
            return error
        try:
            async with self._client(token) as client:
                await client.read_power()
        except TokenRejectedError:
            return "token_rejected"
        except CommandError:
            return "tv_refused"
        except SmartTvError:
            return "connection_lost"
        self._token = token
        return None

    async def _async_pair(self) -> str:
        """Put the prompt on the screen, once, and wait for the answer."""
        async with self._client(None) as client:
            return await client.pair()

    @asynccontextmanager
    async def _client(self, token: str | None) -> AsyncGenerator[IpControlClient]:
        """Talk to the TV for as long as the block lasts."""
        async with create_ip_control_session(self.hass) as session:
            client = IpControlClient(session, self._host, fingerprint=self._fingerprint, token=token)
            try:
                yield client
            finally:
                await client.close()


def _host_in(text: str) -> str:
    """The host in what was typed, which may be a whole URL, or have a port."""
    text = text.strip()
    with suppress(ValueError):
        return URL(text if "://" in text else f"http://{text}").host or text
    # A bare IPv6 address, for one, is no URL. Capitals make no difference in any.
    return text.lower()
