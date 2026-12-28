"""Read-only API the React dashboard calls."""

from __future__ import annotations

import os
from datetime import timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .storage import Store, connect

app = FastAPI(title="Polymarket Tracker API")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
                   allow_methods=["GET"], allow_headers=["*"])
store: Store | None = None


def get_store() -> Store:
    global store
    if store is None:
        store = Store(connect())
    return store


@app.get("/markets")
def markets() -> list[dict]:
    return sorted(get_store().latest(), key=lambda r: r.get("question", ""))


@app.get("/markets/{market_id}/history")
def history(market_id: str, hours: int = 24) -> list[dict]:
    return get_store().history(market_id, timedelta(hours=hours))


@app.get("/alerts")
def alerts(limit: int = 50) -> list[dict]:
    return get_store().recent_alerts(limit)
