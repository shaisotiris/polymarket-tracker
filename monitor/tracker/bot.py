"""Main loop: poll prices, store snapshots, raise swing alerts, and paper-trade on momentum + sentiment."""

from __future__ import annotations

import argparse
import logging
import os
import re
import time

from .broker import PaperBroker
from .polymarket import Market, PolymarketClient
from .signals import SwingDetector, decide, fetch_tweets, sentiment
from .storage import Store, connect

log = logging.getLogger("tracker")
_STOP = {"will", "the", "a", "an", "in", "on", "by", "of", "to", "be", "before", "after", "end", "2026", "2027"}


def keywords(question: str, n: int = 4) -> str:
    """A short search query from a market question, e.g. 'Will the Fed cut rates in March?' -> 'fed cut rates march'."""
    words = [w for w in re.findall(r"[A-Za-z]+", question.lower()) if w not in _STOP and len(w) > 2]
    return " ".join(words[:n])


class Bot:
    def __init__(self, client: PolymarketClient, store: Store, broker: PaperBroker,
                 detector: SwingDetector | None = None, bearer_token: str | None = None,
                 sentiment_every: int = 10) -> None:
        self.client, self.store, self.broker = client, store, broker
        self.detector = detector or SwingDetector()
        self.bearer_token = bearer_token
        self.sentiment_every = sentiment_every
        self.sentiment_cache: dict[str, float] = {}
        self.ticks = 0

    def market_sentiment(self, m: Market) -> float:
        if not self.bearer_token:
            return 0.0
        if m.id not in self.sentiment_cache or self.ticks % self.sentiment_every == 0:
            try:
                self.sentiment_cache[m.id] = sentiment(fetch_tweets(keywords(m.question), self.bearer_token))
            except Exception as e:  # rate limits shouldn't stop price monitoring
                log.warning("sentiment failed for %s: %s", m.id, e)
        return self.sentiment_cache.get(m.id, 0.0)

    def tick(self, markets: list[Market]) -> None:
        self.ticks += 1
        for m in markets:
            q = self.client.quote(m)
            self.store.save_snapshot(q, m.question)
            hist = self.detector.history.get(m.id)
            momentum = q.mid - hist[0] if hist else 0.0
            for a in self.detector.update(q):
                log.info("ALERT %s: %s", m.question[:60], a.message)
                self.store.save_alert(a)
            d = decide(q, momentum, self.market_sentiment(m), self.broker.positions.get(m.id, 0))
            if d.action != "hold":
                self.store.save_decision(d)
                if fill := self.broker.execute(d):
                    log.info("PAPER %s %.2f shares of %s at %.3f", fill.side.upper(), fill.size, m.id, fill.price)


def main() -> None:
    p = argparse.ArgumentParser(description="Polymarket tracker (paper trading).")
    p.add_argument("--markets", type=int, default=15, help="Top N markets by 24h volume")
    p.add_argument("--interval", type=float, default=30, help="Seconds between polls")
    p.add_argument("--threshold", type=float, default=0.05, help="Swing alert threshold (0.05 = 5 points)")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    client = PolymarketClient()
    bot = Bot(client, Store(connect()), PaperBroker(), SwingDetector(threshold=args.threshold),
              bearer_token=os.getenv("TWITTER_BEARER_TOKEN"))
    markets = client.top_markets(args.markets)
    log.info("Tracking %d markets", len(markets))
    while True:
        try:
            bot.tick(markets)
        except Exception as e:
            log.error("tick failed: %s", e)
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
