"""Sentiment scoring, price-swing alerts, and the buy/sell decision rule."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from statistics import mean

from textblob import TextBlob

from .polymarket import Quote


# ------------------------------------------------------------------ sentiment


def sentiment(texts: list[str]) -> float:
    """Mean TextBlob polarity in [-1, 1]. Empty input is neutral."""
    scores = [TextBlob(t).sentiment.polarity for t in texts if t.strip()]
    return round(mean(scores), 3) if scores else 0.0


def fetch_tweets(query: str, bearer_token: str, max_results: int = 25) -> list[str]:
    """Recent tweets for a query via Tweepy (X API v2). Requires a bearer token with search access."""
    import tweepy  # optional dependency

    client = tweepy.Client(bearer_token=bearer_token)
    resp = client.search_recent_tweets(query=f"{query} -is:retweet lang:en", max_results=max_results)
    return [t.text for t in (resp.data or [])]


# --------------------------------------------------------------------- alerts


@dataclass
class Alert:
    market_id: str
    kind: str          # "swing_up" | "swing_down" | "wide_spread"
    message: str
    change: float


class SwingDetector:
    """Keeps a rolling window of mid prices per market and fires when price moves past a threshold."""

    def __init__(self, window: int = 10, threshold: float = 0.05, max_spread: float = 0.08) -> None:
        self.window, self.threshold, self.max_spread = window, threshold, max_spread
        self.history: dict[str, deque[float]] = {}

    def update(self, q: Quote) -> list[Alert]:
        hist = self.history.setdefault(q.market_id, deque(maxlen=self.window))
        alerts: list[Alert] = []
        if hist:
            change = round(q.mid - hist[0], 4)
            if abs(change) >= self.threshold:
                kind = "swing_up" if change > 0 else "swing_down"
                alerts.append(Alert(q.market_id, kind,
                                    f"YES moved {change:+.1%} to {q.mid:.2f} over {len(hist)} ticks", change))
                hist.clear()  # restart the window so one move fires one alert
        if q.spread >= self.max_spread:
            alerts.append(Alert(q.market_id, "wide_spread", f"Spread widened to {q.spread:.2f}", q.spread))
        hist.append(q.mid)
        return alerts


# ------------------------------------------------------------------- strategy


@dataclass
class Decision:
    market_id: str
    action: str        # "buy" | "sell" | "hold"
    price: float
    reason: str


def decide(q: Quote, momentum: float, sent: float, position: float,
           momentum_min: float = 0.03, sentiment_min: float = 0.2, max_spread: float = 0.05) -> Decision:
    """Buy YES when price momentum and sentiment agree upward; sell a held position when both turn down.

    Skips illiquid books (wide spreads), where fills would eat the edge.
    """
    if q.spread > max_spread:
        return Decision(q.market_id, "hold", q.mid, f"spread {q.spread:.2f} too wide")
    if momentum >= momentum_min and sent >= sentiment_min and q.ask < 0.95:
        return Decision(q.market_id, "buy", q.ask, f"momentum {momentum:+.2f}, sentiment {sent:+.2f}")
    if position > 0 and momentum <= -momentum_min and sent <= -sentiment_min:
        return Decision(q.market_id, "sell", q.bid, f"momentum {momentum:+.2f}, sentiment {sent:+.2f}")
    return Decision(q.market_id, "hold", q.mid, "no signal")
