"""One exception type per way a conversation with the TV can fail.

No message here ever carries text that came from the TV, or a token: they end up
in logs and in front of the user.
"""


class SmartTvError(Exception):
    """Anything that went wrong while talking to the TV."""


class TvConnectionError(SmartTvError):
    """The conversation broke off, or never started.

    `sent` says whether the request may have reached the TV: false only when the
    connection was never made.
    """

    def __init__(self, message: str, *, sent: bool) -> None:
        """Remember whether the request may have reached the TV."""
        super().__init__(message)
        self.sent = sent


class TvRefusedError(TvConnectionError):
    """The TV is on the network and nothing listens on that port."""

    def __init__(self) -> None:
        """A refused connection carries no request."""
        super().__init__("The TV refused the connection", sent=False)


class TvTimeoutError(TvConnectionError):
    """The TV did not answer in time."""

    def __init__(self, *, sent: bool) -> None:
        """Say which half of the conversation ran out of time."""
        message = "The TV did not answer in time" if sent else "The connection to the TV timed out"
        super().__init__(message, sent=sent)


class TvResponseError(SmartTvError):
    """The TV answered, and the answer makes no sense."""


class TvCertificateError(SmartTvError):
    """Another certificate than the one we know answered, so nothing was sent.

    `fingerprint` is the SHA-256 of the certificate that did answer.
    """

    def __init__(self, fingerprint: bytes) -> None:
        """Keep the new fingerprint, for whoever asks the user about it."""
        super().__init__("The TV presented a certificate that is not the known one")
        self.fingerprint = fingerprint


class TvPausedError(TvConnectionError):
    """A background read was not sent, because the TV went silent a moment ago."""

    def __init__(self) -> None:
        """Nothing was sent."""
        super().__init__("The TV stopped answering a moment ago", sent=False)


class CommandError(SmartTvError):
    """The TV answered a command with an error code."""

    def __init__(self, method: str, code: int) -> None:
        """Name the method and the code, and nothing the TV wrote."""
        super().__init__(f"The TV answered {method} with error {code}")
        self.method = method
        self.code = code


class TokenRejectedError(CommandError):
    """The TV does not know our token, or no longer does."""


class NoFreeTokenError(CommandError):
    """The TV has no room for another paired device."""


class NotSupportedError(CommandError):
    """This model does not have what was asked for, now or later."""


class CommandRefusedError(CommandError):
    """The TV will not do that in its current state; it may do it later."""


class MethodNotAvailableError(CommandError):
    """The TV does not know the method: on this model, or only right now."""


class InvalidParamsError(CommandError):
    """The TV does not accept that value."""
