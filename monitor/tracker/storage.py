"""MongoDB storage for price snapshots, alerts, and trades."""

from __future__ import annotations

import csv
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database

from .polymarket import Quote
from .signals import Alert, Decision


def connect(uri: str | None = None, db: str = "polymarket_tracker") -> Database:
    client = MongoClient(uri or os.getenv("MONGO_URI", "mongodb://localhost:27017"))
    database = client[db]
    database.snapshots.create_index([("market_id", ASCENDING), ("ts", DESCENDING)])
    database.alerts.create_index([("ts", DESCENDING)])
    return database


class Store:
    def __init__(self, db: Database) -> None:
        self.db = db

    def save_snapshot(self, q: Quote, question: str = "") -> None:
        self.db.snapshots.insert_one({**q.to_doc(), "question": question})

    def save_alert(self, a: Alert) -> None:
        self.db.alerts.insert_one({**a.__dict__, "ts": datetime.now(timezone.utc)})

    def save_decision(self, d: Decision) -> None:
        self.db.decisions.insert_one({**d.__dict__, "ts": datetime.now(timezone.utc)})

    def history(self, market_id: str, since: timedelta = timedelta(hours=24)) -> list[dict[str, Any]]:
        """Snapshots for one market, oldest first."""
        cutoff = datetime.now(timezone.utc) - since
        cur = self.db.snapshots.find({"market_id": market_id, "ts": {"$gte": cutoff}}, {"_id": 0}).sort("ts", 1)
        return list(cur)

    def latest(self) -> list[dict[str, Any]]:
        """Most recent snapshot per market."""
        pipeline = [
            {"$sort": {"ts": -1, "_id": -1}},
            {"$group": {"_id": "$market_id", "doc": {"$first": "$$ROOT"}}},
            {"$replaceRoot": {"newRoot": "$doc"}},
            {"$project": {"_id": 0}},
        ]
        return list(self.db.snapshots.aggregate(pipeline))

    def recent_alerts(self, limit: int = 50) -> list[dict[str, Any]]:
        return list(self.db.alerts.find({}, {"_id": 0}).sort("ts", -1).limit(limit))

    def export_csv(self, path: str | Path, since: timedelta = timedelta(hours=24)) -> int:
        """Writes snapshots as CSV for the Java processor. Returns the row count."""
        cutoff = datetime.now(timezone.utc) - since
        rows = self.db.snapshots.find({"ts": {"$gte": cutoff}}, {"_id": 0}).sort([("market_id", 1), ("ts", 1)])
        n = 0
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["market_id", "ts", "bid", "ask", "mid"])
            for r in rows:
                ts = r["ts"].isoformat() if isinstance(r["ts"], datetime) else r["ts"]
                w.writerow([r["market_id"], ts, r["bid"], r["ask"], r["mid"]])
                n += 1
        return n
