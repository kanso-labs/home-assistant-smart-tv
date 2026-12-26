"""What goes wrong while somebody uses the TV, in words Home Assistant can translate."""

from collections.abc import Generator
from contextlib import contextmanager

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .const import DOMAIN
from .samsung.errors import (
    CommandError,
    InvalidParamsError,
    NotSupportedError,
    SmartTvError,
    TokenRejectedError,
    TvCertificateError,
    TvConnectionError,
)


def failed(key: str) -> HomeAssistantError:
    """The error for something that the TV did not do."""
    return HomeAssistantError(translation_domain=DOMAIN, translation_key=key)


def not_now(key: str) -> ServiceValidationError:
    """The error for something that makes no sense in the TV's present state."""
    return ServiceValidationError(translation_domain=DOMAIN, translation_key=key)


def key_for(error: SmartTvError) -> str:
    """The translation that says what an error means."""
    match error:
        case TokenRejectedError():
            return "token_rejected"
        case TvCertificateError():
            return "certificate_changed"
        case InvalidParamsError():
            return "value_not_accepted"
        case NotSupportedError():
            return "not_supported"
        case CommandError():
            return "refused"
        case TvConnectionError(sent=False):
            return "no_connection"
        case TvConnectionError():
            return "no_answer"
    # An answer that cannot be understood.
    return "strange_answer"


@contextmanager
def translated_errors() -> Generator[None]:
    """Turn the clients' errors into ones that a user can read."""
    try:
        yield
    except SmartTvError as err:
        raise failed(key_for(err)) from err
