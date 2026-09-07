from __future__ import annotations
import asyncio
import time
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional, Dict, Any, Union
import httpx
from pydantic import ValidationError

from app.core.config import settings
from app.core.logging import logger
from app.schemas.market import MarketType, AssetClass
from app.schemas.market_data import (
    Instrument,
    CanonicalQuote,
    CanonicalBar,
    Timeframe,
    DataProvenance,
)
from app.adapters.registry import MarketAdapterRegistry
from app.engines.market_data.providers.base import BaseMarketDataProvider
from app.engines.market_data.exceptions import (
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderSymbolNotFoundError,
    ProviderNetworkError,
    ProviderResponseError,
    ProviderAuthenticationError,
)


class BinanceCryptoMarketDataProvider(BaseMarketDataProvider):
    """
    Production-grade Market Data Provider using the official Binance Public Spot API.
    Retrieves genuine 24/7 quotes, historical OHLCV klines, instrument metadata,
    and exchange status without hardcoded values.
    """

    PROVIDER_NAME = "BINANCE_PUBLIC"

    TIMEFRAME_MAP = {
        Timeframe.M1: "1m",
        Timeframe.M5: "5m",
        Timeframe.M15: "15m",
        Timeframe.H1: "1h",
        Timeframe.H4: "4h",
        Timeframe.D1: "1d",
        Timeframe.W1: "1w",
    }

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
        backoff_factor: Optional[float] = None,
        http_client: Optional[httpx.AsyncClient] = None,
    ):
        self.base_url = (base_url or settings.BINANCE_BASE_URL).rstrip("/")
        self.timeout = timeout if timeout is not None else settings.MARKET_DATA_TIMEOUT_SECONDS
        self.max_retries = max_retries if max_retries is not None else settings.MARKET_DATA_MAX_RETRIES
        self.backoff_factor = backoff_factor if backoff_factor is not None else settings.MARKET_DATA_BACKOFF_FACTOR
        self._custom_client = http_client
        self._adapter = MarketAdapterRegistry.get_adapter(MarketType.CRYPTO)

    def get_provider_name(self) -> str:
        return self.PROVIDER_NAME

    def get_supported_markets(self) -> List[MarketType]:
        return [MarketType.CRYPTO]

    def _to_binance_symbol(self, symbol: str) -> str:
        """Converts canonical symbol (e.g. BTC/USDT) to Binance exchange symbol (e.g. BTCUSDT)."""
        return symbol.strip().upper().replace("/", "").replace("-", "")

    def _to_canonical_symbol(self, binance_symbol: str) -> str:
        """Converts Binance exchange symbol back to canonical paired notation."""
        clean = binance_symbol.strip().upper()
        if clean.endswith("USDT"):
            return f"{clean[:-4]}/USDT"
        if clean.endswith("BTC"):
            return f"{clean[:-3]}/BTC"
        if clean.endswith("USD"):
            return f"{clean[:-3]}/USD"
        return clean

    async def _send_request(
        self, endpoint: str, params: Optional[Dict[str, Any]] = None
    ) -> httpx.Response:
        """
        Executes an HTTP GET request with safe exponential backoff retry for transient errors.
        Never retries 400 Bad Request, 401/403 Auth errors, or 429 Rate Limits.
        """
        url = f"{self.base_url}{endpoint}"
        last_exception: Optional[Exception] = None

        for attempt in range(self.max_retries + 1):
            client = self._custom_client or httpx.AsyncClient(timeout=self.timeout)
            try:
                resp = await client.get(url, params=params)
                used_weight = resp.headers.get("x-mbx-used-weight-1m", "unknown")

                # Handle Rate Limits (HTTP 429)
                if resp.status_code == 429:
                    retry_after = resp.headers.get("Retry-After")
                    sec = int(retry_after) if retry_after and retry_after.isdigit() else 60
                    raise ProviderRateLimitError(
                        f"Binance rate limit reached (weight={used_weight}). Retry after {sec}s.",
                        provider=self.PROVIDER_NAME,
                        retry_after=sec,
                        details={"used_weight": used_weight},
                    )

                # Handle Auth failures (HTTP 401, 403)
                if resp.status_code in (401, 403):
                    raise ProviderAuthenticationError(
                        f"Authentication failed: {resp.text}",
                        provider=self.PROVIDER_NAME,
                        details={"status_code": resp.status_code},
                    )

                # Handle 400 Bad Request (e.g. Invalid Symbol code -1121)
                if resp.status_code == 400:
                    try:
                        err_json = resp.json()
                        if err_json.get("code") == -1121:
                            target_sym = params.get("symbol", "UNKNOWN") if params else "UNKNOWN"
                            raise ProviderSymbolNotFoundError(
                                symbol=target_sym,
                                provider=self.PROVIDER_NAME,
                                details=err_json,
                            )
                    except ProviderSymbolNotFoundError:
                        raise
                    except Exception:
                        pass
                    raise ProviderResponseError(
                        f"Binance rejected request: {resp.text}",
                        provider=self.PROVIDER_NAME,
                        details={"status_code": 400, "body": resp.text},
                    )

                # Retry on 5xx Server Errors
                if resp.status_code >= 500:
                    if attempt < self.max_retries:
                        sleep_time = self.backoff_factor * (2 ** attempt)
                        logger.warning(
                            f"Binance 5xx error ({resp.status_code}). Retrying in {sleep_time:.2f}s..."
                        )
                        await asyncio.sleep(sleep_time)
                        continue
                    else:
                        raise ProviderResponseError(
                            f"Binance server error {resp.status_code} after {self.max_retries} retries.",
                            provider=self.PROVIDER_NAME,
                            details={"status_code": resp.status_code},
                        )

                resp.raise_for_status()
                return resp

            except (ProviderRateLimitError, ProviderAuthenticationError, ProviderSymbolNotFoundError, ProviderResponseError):
                raise
            except httpx.TimeoutException as exc:
                last_exception = exc
                if attempt < self.max_retries:
                    sleep_time = self.backoff_factor * (2 ** attempt)
                    await asyncio.sleep(sleep_time)
                    continue
                raise ProviderTimeoutError(
                    f"Request to {endpoint} timed out after {self.timeout}s and {self.max_retries} retries.",
                    provider=self.PROVIDER_NAME,
                ) from exc
            except httpx.NetworkError as exc:
                last_exception = exc
                if attempt < self.max_retries:
                    sleep_time = self.backoff_factor * (2 ** attempt)
                    await asyncio.sleep(sleep_time)
                    continue
                raise ProviderNetworkError(
                    f"Network transport error connecting to {url}: {exc}",
                    provider=self.PROVIDER_NAME,
                ) from exc
            finally:
                if self._custom_client is None:
                    await client.aclose()

        raise ProviderNetworkError(
            f"Failed to complete request to {url}: {last_exception}",
            provider=self.PROVIDER_NAME,
        )

    async def get_instrument_metadata(
        self, symbol: str, market_type: MarketType
    ) -> Optional[Instrument]:
        if market_type != MarketType.CRYPTO:
            return None

        clean_symbol = self._adapter.normalize_symbol(symbol)
        binance_symbol = self._to_binance_symbol(clean_symbol)

        resp = await self._send_request(
            "/api/v3/exchangeInfo", params={"symbol": binance_symbol}
        )
        try:
            data = resp.json()
            symbols = data.get("symbols", [])
            if not symbols:
                raise ProviderSymbolNotFoundError(clean_symbol, self.PROVIDER_NAME)

            s_info = symbols[0]
            base_asset = s_info.get("baseAsset", "BTC")
            quote_asset = s_info.get("quoteAsset", "USDT")
            status = s_info.get("status", "TRADING")

            # Extract tick_size and lot_size from exchange filters
            tick_size = Decimal("0.0001")
            lot_size = Decimal("0.0001")
            for f in s_info.get("filters", []):
                if f.get("filterType") == "PRICE_FILTER":
                    tick_size = Decimal(str(f.get("tickSize", "0.0001")))
                elif f.get("filterType") == "LOT_SIZE":
                    lot_size = Decimal(str(f.get("stepSize", "0.0001")))

            return Instrument(
                symbol=clean_symbol,
                market_type=MarketType.CRYPTO,
                asset_class=AssetClass.CRYPTO,
                base_currency=quote_asset,
                name=f"{base_asset}/{quote_asset} Spot Pair",
                tick_size=tick_size,
                lot_size=lot_size,
                is_tradable=(status == "TRADING"),
                extra_metadata={
                    "exchange": "BINANCE",
                    "base_asset": base_asset,
                    "quote_asset": quote_asset,
                    "binance_symbol": binance_symbol,
                    "status": status,
                },
            )
        except (ProviderSymbolNotFoundError, ProviderResponseError):
            raise
        except Exception as exc:
            raise ProviderResponseError(
                f"Failed to parse exchangeInfo response: {exc}",
                provider=self.PROVIDER_NAME,
                details={"raw": resp.text[:300]},
            ) from exc

    async def get_quote(self, instrument: Instrument) -> CanonicalQuote:
        binance_symbol = self._to_binance_symbol(instrument.symbol)

        # Retrieve best bid/ask and 24hr statistics in parallel
        book_task = self._send_request(
            "/api/v3/ticker/bookTicker", params={"symbol": binance_symbol}
        )
        t24_task = self._send_request(
            "/api/v3/ticker/24hr", params={"symbol": binance_symbol}
        )
        book_resp, t24_resp = await asyncio.gather(book_task, t24_task)

        retrieved_at = datetime.now(timezone.utc)

        try:
            book_data = book_resp.json()
            t24_data = t24_resp.json()

            bid = Decimal(str(book_data["bidPrice"]))
            ask = Decimal(str(book_data["askPrice"]))
            last_price = Decimal(str(t24_data["lastPrice"]))
            volume_24h = Decimal(str(t24_data["volume"]))
            high_24h = Decimal(str(t24_data["highPrice"]))
            low_24h = Decimal(str(t24_data["lowPrice"]))

            # Binance ticker/24hr returns closeTime (closing ms of the rolling 24hr statistics window)
            # We preserve this accurately and explicitly document that it is the 24h ticker window close time.
            close_time_ms = t24_data.get("closeTime", int(retrieved_at.timestamp() * 1000))
            source_ts = datetime.fromtimestamp(close_time_ms / 1000.0, tz=timezone.utc)

            provenance = DataProvenance(
                provider=self.PROVIDER_NAME,
                source="REST_API_TICKER",
                retrieved_at=retrieved_at,
                source_timestamp=source_ts,
                data_version="v3",
                metadata={
                    "binance_symbol": binance_symbol,
                    "used_weight": book_resp.headers.get("x-mbx-used-weight-1m"),
                    "source_timestamp_type": "24hr_ticker_window_close_time",
                    "exact_trade_timestamp_available": False,
                },
            )

            return CanonicalQuote(
                symbol=instrument.symbol,
                market_type=MarketType.CRYPTO,
                bid=bid,
                ask=ask,
                last_price=last_price,
                volume_24h=volume_24h,
                high_24h=high_24h,
                low_24h=low_24h,
                timestamp=source_ts,
                provenance=provenance,
            )
        except (ValidationError, KeyError, ValueError, TypeError) as exc:
            raise ProviderResponseError(
                f"Failed to parse quote payload from Binance: {exc}",
                provider=self.PROVIDER_NAME,
                details={"book": book_resp.text[:200], "t24": t24_resp.text[:200]},
            ) from exc
        except Exception as exc:
            raise ProviderResponseError(
                f"Unexpected error parsing quote from Binance: {exc}",
                provider=self.PROVIDER_NAME,
                details={"book": book_resp.text[:200], "t24": t24_resp.text[:200]},
            ) from exc

    async def get_historical_bars(
        self,
        instrument: Instrument,
        timeframe: Timeframe,
        start: datetime,
        end: datetime,
        limit: int = 100,
    ) -> List[CanonicalBar]:
        binance_symbol = self._to_binance_symbol(instrument.symbol)
        interval = self.TIMEFRAME_MAP.get(timeframe, "1d")

        start_ms = int(start.timestamp() * 1000)
        end_ms = int(end.timestamp() * 1000)

        params = {
            "symbol": binance_symbol,
            "interval": interval,
            "startTime": start_ms,
            "endTime": end_ms,
            "limit": min(limit, 1000),
        }

        resp = await self._send_request("/api/v3/klines", params=params)
        retrieved_at = datetime.now(timezone.utc)

        try:
            klines = resp.json()
            if not isinstance(klines, list):
                raise ProviderResponseError(
                    f"Expected list of klines, got {type(klines)}",
                    provider=self.PROVIDER_NAME,
                )

            bars: List[CanonicalBar] = []
            for k in klines:
                open_ts_ms = int(k[0])
                bar_time = datetime.fromtimestamp(open_ts_ms / 1000.0, tz=timezone.utc)

                open_px = Decimal(str(k[1]))
                high_px = Decimal(str(k[2]))
                low_px = Decimal(str(k[3]))
                close_px = Decimal(str(k[4]))
                vol = Decimal(str(k[5]))

                provenance = DataProvenance(
                    provider=self.PROVIDER_NAME,
                    source="REST_API_KLINES",
                    retrieved_at=retrieved_at,
                    source_timestamp=bar_time,
                    data_version="v3",
                    metadata={"interval": interval, "trades_count": k[8]},
                )

                bars.append(
                    CanonicalBar(
                        symbol=instrument.symbol,
                        market_type=MarketType.CRYPTO,
                        timeframe=timeframe,
                        open=open_px,
                        high=high_px,
                        low=low_px,
                        close=close_px,
                        volume=vol,
                        timestamp=bar_time,
                        provenance=provenance,
                    )
                )

            return bars
        except ProviderResponseError:
            raise
        except (ValidationError, KeyError, ValueError, TypeError, IndexError) as exc:
            raise ProviderResponseError(
                f"Failed to parse klines from Binance: {exc}",
                provider=self.PROVIDER_NAME,
                details={"raw": resp.text[:300]},
            ) from exc
        except Exception as exc:
            raise ProviderResponseError(
                f"Unexpected error parsing klines from Binance: {exc}",
                provider=self.PROVIDER_NAME,
                details={"raw": resp.text[:300]},
            ) from exc

    async def get_market_status(self, market_type: MarketType) -> Dict[str, Any]:
        t0 = time.monotonic()
        ping_task = self._send_request("/api/v3/ping")
        time_task = self._send_request("/api/v3/time")

        ping_resp, time_resp = await asyncio.gather(ping_task, time_task)
        latency_ms = round((time.monotonic() - t0) * 1000, 2)

        server_time_ms = time_resp.json().get("serverTime", 0)
        server_dt = datetime.fromtimestamp(server_time_ms / 1000.0, tz=timezone.utc)
        local_now = datetime.now(timezone.utc)
        drift_ms = round((server_dt - local_now).total_seconds() * 1000, 2)

        return {
            "market_type": MarketType.CRYPTO.value,
            "provider": self.PROVIDER_NAME,
            "is_open": True,
            "current_session": "CONTINUOUS_24_7",
            "hours_description": "24/7/365 continuous trading",
            "latency_ms": latency_ms,
            "server_clock_drift_ms": drift_ms,
            "server_time_utc": server_dt.isoformat(),
            "status": "HEALTHY",
        }

    async def check_health(self) -> Dict[str, Any]:
        """Runs connectivity probe to Binance."""
        try:
            status = await self.get_market_status(MarketType.CRYPTO)
            return {"status": "ok", "provider": self.PROVIDER_NAME, "details": status}
        except Exception as exc:
            return {"status": "error", "provider": self.PROVIDER_NAME, "error": str(exc)}
