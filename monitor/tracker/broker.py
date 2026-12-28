"""Order execution. Paper trading only: decisions are simulated against the quoted price.

Live trading on Polymarket's CLOB needs a funded Polygon wallet and signed orders; that is left
out on purpose so the bot can run safely without keys.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from .signals import Decision


@dataclass
class Fill:
    market_id: str
    side: str
    price: float
    size: float
    ts: datetime


@dataclass
class PaperBroker:
    cash: float = 1000.0
    order_size: float = 50.0                      # USDC per buy
    positions: dict[str, float] = field(default_factory=dict)   # market_id -> shares
    cost: dict[str, float] = field(default_factory=dict)        # market_id -> USDC spent
    fills: list[Fill] = field(default_factory=list)

    def execute(self, d: Decision) -> Fill | None:
        now = datetime.now(timezone.utc)
        if d.action == "buy" and self.cash >= self.order_size and d.price > 0:
            shares = round(self.order_size / d.price, 4)
            self.cash -= self.order_size
            self.positions[d.market_id] = self.positions.get(d.market_id, 0) + shares
            self.cost[d.market_id] = self.cost.get(d.market_id, 0) + self.order_size
            fill = Fill(d.market_id, "buy", d.price, shares, now)
        elif d.action == "sell" and self.positions.get(d.market_id, 0) > 0:
            shares = self.positions.pop(d.market_id)
            self.cost.pop(d.market_id, None)
            self.cash += round(shares * d.price, 4)
            fill = Fill(d.market_id, "sell", d.price, shares, now)
        else:
            return None
        self.fills.append(fill)
        return fill

    def equity(self, marks: dict[str, float]) -> float:
        """Cash plus positions marked at the given mid prices."""
        return round(self.cash + sum(s * marks.get(m, 0) for m, s in self.positions.items()), 2)
