"""
Calling an EXTERNAL HTTP API asynchronously with httpx.

Rules for every outgoing call in production:
  1. Use ONE shared AsyncClient (connection pooling) - created in lifespan.
  2. ALWAYS set a timeout. A slow partner API must not hang your API.
  3. Turn network errors into YOUR domain errors (the route maps them to 502/504).
  4. Independent calls -> run them CONCURRENTLY with asyncio.gather.
"""
import asyncio

import httpx

from app.core.errors import UpstreamError, UpstreamTimeoutError


class ExchangeRateError(UpstreamError):
    """The rate service failed or returned bad data -> 502 Bad Gateway."""
    code = "exchange_rate_unavailable"
    message = "Exchange rate service unavailable"


class ExchangeRateTimeoutError(UpstreamTimeoutError, ExchangeRateError):
    """The rate service was too slow -> 504 Gateway Timeout."""
    code = "exchange_rate_timeout"
    message = "Exchange rate service timed out"


class ExchangeRateService:
    def __init__(self, client: httpx.AsyncClient, base_url: str) -> None:
        self.client = client
        self.base_url = base_url.rstrip("/")

    async def get_rate(self, base: str, target: str) -> float:
        if base == target:
            return 1.0
        try:
            # `await` = while waiting for the network, the event loop serves
            # OTHER requests. This is the whole point of async.
            r = await self.client.get(f"{self.base_url}/latest", params={"from": base, "to": target})
            r.raise_for_status()
            return float(r.json()["rates"][target])
        except httpx.TimeoutException as e:
            raise ExchangeRateTimeoutError(f"Timeout getting {base}->{target}") from e
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as e:
            raise ExchangeRateError(f"Could not get rate {base}->{target}") from e

    async def convert(self, amount: float, base: str, targets: list[str]) -> dict[str, float]:
        # One request per currency, all started AT THE SAME TIME.
        # 3 currencies x 300 ms each: sequential = ~900 ms, gather = ~300 ms.
        rates = await asyncio.gather(*(self.get_rate(base, t) for t in targets))
        return {t: round(amount * rate, 2) for t, rate in zip(targets, rates)}
