"""Market data: provider adapters plus a caching service backed by the database."""

from __future__ import annotations

from flask import Flask, current_app

from .base import (
    MarketDataError,
    MarketDataProvider,
    ProviderUnavailable,
    SearchResult,
    UnknownSymbol,
)

__all__ = [
    "MarketDataError",
    "MarketDataProvider",
    "ProviderUnavailable",
    "SearchResult",
    "UnknownSymbol",
    "build_provider",
    "get_provider",
    "init_app",
]


def build_provider(app: Flask) -> MarketDataProvider:
    name = app.config["MARKET_DATA_PROVIDER"]
    timeout = float(app.config.get("MARKET_DATA_TIMEOUT_SECONDS") or 4)
    if name == "twelvedata":
        from .twelvedata import TwelveDataProvider

        return TwelveDataProvider(app.config["TWELVE_DATA_API_KEY"], timeout=timeout)
    if name == "alphavantage":
        from .alphavantage import AlphaVantageProvider

        return AlphaVantageProvider(app.config["ALPHA_VANTAGE_API_KEY"], timeout=timeout)
    if name == "yahoo_dev":
        from .yahoo import YahooDevProvider

        app.logger.warning(
            "Using yahoo_dev after operator acknowledgement. Yahoo prohibits automated access "
            "or collection for any purpose without express prior permission."
        )
        return YahooDevProvider(timeout=timeout)
    if name == "fixture":
        from .fixture import FixtureProvider

        return FixtureProvider()
    raise RuntimeError(f"Unknown market data provider {name!r}")


def init_app(app: Flask) -> None:
    provider = app.config.get("MARKET_DATA_PROVIDER_INSTANCE") or build_provider(app)
    if app.config["APP_ENV"] == "production" and not provider.production_eligible:
        raise RuntimeError(f"Market data provider {provider.name!r} is not allowed in production.")
    app.extensions["market_provider"] = provider


def get_provider() -> MarketDataProvider:
    return current_app.extensions["market_provider"]
