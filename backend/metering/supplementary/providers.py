"""Pull providers verify credentials and fetch intervals (spec §6.1).
``MeteringConfig.ready()`` imports provider modules to register them before
sources can be created. Push sources use the ingest endpoint directly.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Iterator, NamedTuple, Protocol

if TYPE_CHECKING:
    from ..live.store import LiveSample


class ProviderError(Exception):
    """A problem talking to the vendor. The message is safe to show the participant."""


class ProviderAuthError(ProviderError):
    """The vendor rejected the credential: the participant has to enter a key again."""


class ProviderRateLimited(ProviderError):
    """The vendor asked us to slow down. ``retry_after`` is its advice in seconds (0 when it gave none)."""

    def __init__(self, message: str, retry_after: int = 0):
        super().__init__(message)
        self.retry_after = retry_after


class ForecastDeferred(Exception):
    """Not an error: the call budget of a shared vendor is spent, so this refresh waits for the next tick."""


class Point(NamedTuple):
    """One interval as a provider reports it: an aware UTC interval *start* and four flows in kWh."""

    timestamp: datetime
    consumption_kwh: Decimal
    production_kwh: Decimal
    import_kwh: Decimal
    export_kwh: Decimal


class Provider(Protocol):
    def verify(self, external_id: str, credential: str) -> str:
        """Check a credential against the vendor and return the one to store.

        Vendors that rotate refresh tokens return the new token; the caller
        stores what this returns, never the value it passed in. Raises
        ``ProviderAuthError`` when the vendor rejects the key and
        ``ProviderError`` for anything else, with a participant-safe message.
        """

    def check(self, source) -> None:
        """Exchange the stored credential and read one hour, persisting a rotated token.

        Raises the same errors as ``fetch``. Used by the "test connection" action.
        """

    def verify_live(self, external_id: str, credential: str) -> str:
        """``verify`` for a source that only provides live data: one current-power reading instead of a history hour."""

    def check_live(self, source) -> None:
        """``check`` for live data: read one current-power sample with the stored credential."""

    def fetch_live(self, source) -> "LiveSample":
        """One current-power sample (``metering.live.store.LiveSample``) for a source that provides live data.

        Errors are the same as for ``fetch``.
        """

    def fetch(self, source, start: datetime, end: datetime) -> Iterator[list[Point]]:
        """Yield the points of ``[start, end)`` in chunks, oldest first.

        A caller stores each chunk before asking for the next, so an interrupted run
        resumes. Errors are the same as for ``verify``; ``ProviderRateLimited`` carries the
        vendor's ``Retry-After``.
        """


PROVIDERS: dict[str, Provider] = {}
