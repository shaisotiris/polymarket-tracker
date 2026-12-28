"""Polymarket data access: market metadata from the Gamma API, live prices from the CLOB API.

Polymarket runs on Polygon. Each market has YES/NO outcome tokens priced between 0 and 1,
which read as the market's implied probability.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"


@dataclass
class Market:
    id: str
    question: str
    slug: str
    yes_token: str
    no_token: str
    volume_24h: float = 0.0
    liquidity: float = 0.0


@dataclass
class Quote:
    market_id: str
    ts: datetime
    bid: float
    ask: float

    @property
    def mid(self) -> float:
        return round((self.bid + self.ask) / 2, 4)

    @property
    def spread(self) -> float:
        return round(self.ask - self.bid, 4)

    def to_doc(self) -> dict[str, Any]:
        return {"market_id": self.market_id, "ts": self.ts, "bid": self.bid, "ask": self.ask,
                "mid": self.mid, "spread": self.spread}


def parse_market(raw: dict[str, Any]) -> Market | None:
    tokens = raw.get("clobTokenIds")
    if isinstance(tokens, str):
        tokens = json.loads(tokens)
    if not tokens or len(tokens) < 2:
        return None
    return Market(
        id=str(raw["id"]),
        question=raw.get("question", ""),
        slug=raw.get("slug", ""),
        yes_token=tokens[0],
        no_token=tokens[1],
        volume_24h=float(raw.get("volume24hr") or 0),
        liquidity=float(raw.get("liquidityNum") or raw.get("liquidity") or 0),
    )


class PolymarketClient:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self.http = client or httpx.Client(timeout=15)

    def top_markets(self, limit: int = 20) -> list[Market]:
        """Active markets ordered by 24h volume."""
        r = self.http.get(f"{GAMMA}/markets", params={
            "active": "true", "closed": "false", "order": "volume24hr", "ascending": "false", "limit": limit,
        })
        r.raise_for_status()
        return [m for m in (parse_market(x) for x in r.json()) if m]

    def quote(self, market: Market) -> Quote:
        """Best bid and ask for the YES token."""
        r = self.http.get(f"{CLOB}/book", params={"token_id": market.yes_token})
        r.raise_for_status()
        book = r.json()
        bids = [float(b["price"]) for b in book.get("bids", [])]
        asks = [float(a["price"]) for a in book.get("asks", [])]
        return Quote(market.id, datetime.now(timezone.utc), max(bids, default=0.0), min(asks, default=1.0))
