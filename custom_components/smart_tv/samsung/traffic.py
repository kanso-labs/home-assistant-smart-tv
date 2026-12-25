"""What became of the requests to one port, for the diagnostics.

Nothing here holds what was sent or answered, only names, codes, counts and times.
"""

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

from .errors import CommandError, SmartTvError, TvConnectionError, TvResponseError, TvTimeoutError


def now() -> datetime:
    """The time, for a record that somebody will read."""
    return datetime.now(UTC)


@dataclass(slots=True)
class Traffic:
    """The requests to one port."""

    port: int
    requests: int = 0
    timeouts: int = 0
    # Whether the last request got an answer, of whatever kind.
    answers: bool | None = None
    answered_at: datetime | None = None
    last_error: str | None = None
    last_error_at: datetime | None = None

    @contextmanager
    def request(self) -> Generator[None]:
        """Count a request, and note how it ends."""
        self.requests += 1
        try:
            yield
        except SmartTvError as err:
            self.last_error = type(err).__name__
            self.last_error_at = now()
            self.timeouts += isinstance(err, TvTimeoutError)
            if isinstance(err, CommandError | TvResponseError):
                self._answered()
            elif isinstance(err, TvConnectionError):
                self.answers = False
            raise
        self._answered()

    def _answered(self) -> None:
        self.answers = True
        self.answered_at = now()


@dataclass(slots=True)
class MethodRecord:
    """What is known about one IP Control method."""

    # Only "Not supported model" says no for good; None until the TV says either.
    supported: bool | None = None
    last_error: int | None = None
    last_error_at: datetime | None = None
