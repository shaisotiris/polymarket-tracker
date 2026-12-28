from datetime import datetime, timezone
from itertools import cycle

import mongomock
from fastapi.testclient import TestClient

from tracker import api
from tracker.bot import Bot, keywords
from tracker.broker import PaperBroker
from tracker.polymarket import Market, Quote, parse_market
from tracker.signals import SwingDetector, decide, sentiment
from tracker.storage import Store


def q(mid: float, spread: float = 0.02, market: str = "m1") -> Quote:
    return Quote(market, datetime.now(timezone.utc), round(mid - spread / 2, 4), round(mid + spread / 2, 4))


def test_parse_market_handles_stringified_token_ids():
    m = parse_market({"id": 7, "question": "Q?", "slug": "q", "clobTokenIds": '["yes1", "no1"]', "volume24hr": "12.5"})
    assert m.yes_token == "yes1" and m.volume_24h == 12.5
    assert parse_market({"id": 8, "clobTokenIds": "[]"}) is None


def test_sentiment_polarity():
    assert sentiment(["Great news, this is wonderful"]) > 0.3
    assert sentiment(["Terrible, awful outcome"]) < -0.3
    assert sentiment([]) == 0.0


def test_swing_detector_fires_on_threshold():
    det = SwingDetector(window=5, threshold=0.05)
    assert det.update(q(0.40)) == []
    assert det.update(q(0.42)) == []
    alerts = det.update(q(0.47))
    assert [a.kind for a in alerts] == ["swing_up"]
    assert [a.kind for a in det.update(q(0.47, spread=0.10))] == ["wide_spread"]


def test_decision_rule():
    assert decide(q(0.5), momentum=0.05, sent=0.4, position=0).action == "buy"
    assert decide(q(0.5), momentum=0.05, sent=-0.4, position=0).action == "hold"     # signals disagree
    assert decide(q(0.5, spread=0.1), momentum=0.05, sent=0.4, position=0).action == "hold"  # illiquid
    assert decide(q(0.5), momentum=-0.05, sent=-0.4, position=10).action == "sell"
    assert decide(q(0.5), momentum=-0.05, sent=-0.4, position=0).action == "hold"    # nothing to sell


def test_paper_broker_round_trip():
    b = PaperBroker(cash=100, order_size=50)
    b.execute(decide(q(0.50), 0.05, 0.4, 0))
    assert b.cash == 50 and round(b.positions["m1"], 2) == 98.04   # 50 / 0.51 ask
    b.execute(decide(q(0.60), -0.05, -0.4, b.positions["m1"]))
    assert "m1" not in b.positions and b.cash > 100                 # sold at 0.59 bid for a profit


class FakeClient:
    def __init__(self, prices):
        self.prices = cycle(prices)

    def quote(self, m: Market) -> Quote:
        return q(next(self.prices), market=m.id)


def test_bot_tick_stores_snapshots_alerts_and_exports(tmp_path):
    store = Store(mongomock.MongoClient().db)
    m = Market("m1", "Will the Fed cut rates in March?", "fed", "y", "n")
    bot = Bot(FakeClient([0.40, 0.41, 0.48]), store, PaperBroker())
    for _ in range(3):
        bot.tick([m])
    assert len(store.history("m1")) == 3
    assert store.recent_alerts()[0]["kind"] == "swing_up"
    assert store.latest()[0]["mid"] == 0.48
    assert store.export_csv(tmp_path / "s.csv") == 3
    assert keywords(m.question) == "fed cut rates march"


def test_api():
    api.store = Store(mongomock.MongoClient().db)
    api.store.save_snapshot(q(0.3), "Q?")
    c = TestClient(api.app)
    assert c.get("/markets").json()[0]["question"] == "Q?"
    assert len(c.get("/markets/m1/history").json()) == 1
    assert c.get("/alerts").json() == []
