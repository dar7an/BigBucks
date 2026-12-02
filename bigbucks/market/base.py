"""Provider-neutral market-data types and the adapter interface."""

from __future__ import annotations

import functools
import threading
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import requests

USER_AGENT = "BigBucks/3.0 (+https://github.com/dar7an/BigBucks) paper-trading"


class MarketDataError(Exception):
    """Base error. Messages are safe to show to users."""


class ProviderUnavailable(MarketDataError):
    """The provider could not be reached, timed out, or rate-limited us."""


class UnknownSymbol(MarketDataError):
    """The provider does not recognize the ticker."""


def guard_provider_response[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    """Convert malformed vendor payload shape/type errors into a safe provider failure."""

    @functools.wraps(fn)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return fn(*args, **kwargs)
        except (AttributeError, IndexError, KeyError, OverflowError, TypeError, ValueError) as exc:
            raise ProviderUnavailable("Market data provider returned an invalid response.") from exc

    return wrapped


@dataclass(frozen=True)
class ProviderQuote:
    ticker: str
    price_cents: int
    previous_close_cents: int | None
    currency: str | None
    market_state: str  # open | pre | post | closed | unknown
    as_of: datetime
    source: str
    latency: str = "unknown"  # real_time | delayed | end_of_day | synthetic | unknown
    time_basis: str = "unknown"  # provider_timestamp | session_close | synthetic | unknown
    name: str | None = None
    exchange: str | None = None
    instrument_type: str | None = None


@dataclass(frozen=True)
class ProviderBar:
    date: date
    open_cents: int | None
    high_cents: int | None
    low_cents: int | None
    close_cents: int
    adj_close_cents: int
    volume: int


@dataclass(frozen=True)
class SearchResult:
    symbol: str
    name: str | None
    exchange: str | None
    instrument_type: str | None
    currency: str | None = None
    sector: str | None = None
    industry: str | None = None

    def as_json(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "name": self.name,
            "exchange": self.exchange,
            "type": self.instrument_type,
            "currency": self.currency,
            "sector": self.sector,
            "industry": self.industry,
        }


class MarketDataProvider(ABC):
    """Adapter interface. Swap vendors by implementing these three methods."""

    name: str = "provider"
    #: Whether this adapter may be used in production (subject to the operator's plan terms).
    production_eligible: bool = False

    @abstractmethod
    def quote(self, ticker: str) -> ProviderQuote: ...

    @abstractmethod
    def daily_bars(self, ticker: str, start: date) -> list[ProviderBar]:
        """Daily bars from `start` (inclusive) to the latest available session, ascending."""

    @abstractmethod
    def search(self, query: str) -> list[SearchResult]: ...


class HttpProvider(MarketDataProvider):
    def __init__(
        self,
        timeout: float = 4.0,
        session: requests.Session | None = None,
        headers: dict[str, str] | None = None,
    ):
        self.timeout = timeout
        self._injected_session = session
        self._headers = headers or {}
        self._local = threading.local()
        if session is not None:
            session.headers.update(
                {"User-Agent": USER_AGENT, "Accept": "application/json", **self._headers}
            )

    def _session_headers(self) -> dict[str, str]:
        return {"User-Agent": USER_AGENT, "Accept": "application/json", **self._headers}

    @property
    def http(self) -> requests.Session:
        """One session per worker thread; requests.Session is not thread-safe."""
        if self._injected_session is not None:
            return self._injected_session
        session = getattr(self._local, "session", None)
        if session is None:
            session = requests.Session()
            session.headers.update(self._session_headers())
            self._local.session = session
        return session

    def get_json(self, url: str, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        try:
            response = self.http.get(url, params=params, timeout=self.timeout, **kwargs)
        except requests.RequestException as exc:
            raise ProviderUnavailable("Market data is temporarily unavailable.") from exc
        if response.status_code == 404:
            try:
                return response.json()
            except ValueError as exc:
                raise UnknownSymbol("That symbol was not found.") from exc
        if response.status_code == 429 or response.status_code >= 500:
            raise ProviderUnavailable("Market data is temporarily unavailable.")
        if response.status_code >= 400:
            raise ProviderUnavailable(f"Market data request failed ({response.status_code}).")
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderUnavailable("Market data provider returned an invalid response.") from exc
