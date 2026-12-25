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
