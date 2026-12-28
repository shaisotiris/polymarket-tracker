# Polymarket Tracker

A monitoring and paper-trading bot for [Polymarket](https://polymarket.com), the prediction market on Polygon. It polls live order books for the highest-volume markets, stores snapshots in MongoDB, scores Twitter sentiment for each market, raises price-swing alerts, and makes automated buy/sell decisions when price momentum and sentiment agree. A Java job crunches the stored snapshots, and a React dashboard shows prices, sparklines, and alerts.

```
Polymarket Gamma + CLOB APIs ─▶ monitor (Python) ─▶ MongoDB ─▶ API (FastAPI) ─▶ web (React)
            Twitter / X API ─▶   sentiment,          │
                                 alerts, paper trades └─▶ CSV export ─▶ processor (Java)
```

**Paper trading only.** Decisions are simulated against the quoted bid and ask. Placing real orders on Polymarket's CLOB needs a funded Polygon wallet and signed orders, which this project leaves out on purpose.

## Components

| Folder | Language | What it does |
| --- | --- | --- |
| `monitor/` | Python | Polls markets (`tracker/polymarket.py`), detects swings and makes decisions (`tracker/signals.py`), simulates fills (`tracker/broker.py`), stores snapshots and serves them (`tracker/storage.py`, `tracker/api.py`). Entry point: `tracker/bot.py`. |
| `processor/` | Java 17 | Reads exported snapshots and ranks markets by volatility, with price change, largest single-tick swing, and average spread. |
| `web/` | React + Vite | Dashboard: market list with YES price, spread, 6-hour sparkline, and a live alert feed. Refreshes every 15 seconds. |

## How decisions are made

Each poll, for every tracked market:

1. Fetch the YES token's best bid and ask from the CLOB order book and store a snapshot.
2. **Swing alert** when the mid price moves 5 points or more (configurable) across the rolling window, or when the spread widens past 8 points.
3. **Sentiment**: recent tweets matching the market's keywords, scored with TextBlob polarity (-1 to 1). Refreshed every 10 polls to stay inside API limits.
4. **Decision**:
   - **Buy** YES at the ask when momentum is at least +3 points and sentiment at least +0.2.
   - **Sell** a held position at the bid when both turn negative past the same thresholds.
   - **Hold** otherwise, and always when the spread is over 5 points (fills would eat the edge).

## Run it

```bash
docker compose up --build          # MongoDB, the bot, and the API on :8000
cd web && npm install && npm run dev   # dashboard on :5173
```

Without Docker:

```bash
cd monitor
pip install -r requirements.txt
python -m tracker.bot --markets 15 --interval 30 --threshold 0.05
uvicorn tracker.api:app --port 8000
```

Set `TWITTER_BEARER_TOKEN` (X API v2 with recent search) to turn on sentiment. Without it, sentiment is neutral and the bot only alerts, since the buy rule needs both signals.

Batch analytics:

```bash
python -c "from tracker.storage import Store, connect; Store(connect()).export_csv('snapshots.csv')"
cd ../processor && mvn package && java -jar target/snapshot-processor-0.2.0.jar ../monitor/snapshots.csv
```

```
market_id,ticks,first,last,change,volatility,max_swing,avg_spread
wild,3,0.3000,0.3500,0.0500,0.1061,0.1000,0.0200
calm,3,0.5000,0.5100,0.0100,0.0071,0.0100,0.0200
```

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `MONGO_URI` | `mongodb://localhost:27017` | MongoDB connection |
| `TWITTER_BEARER_TOKEN` | unset | Enables sentiment |
| `CORS_ORIGINS` | `http://localhost:5173` | Dashboard origin for the API |
| `VITE_API_URL` | `http://localhost:8000` | API URL the dashboard calls |

## Tests

```bash
cd monitor && pip install -r requirements.txt -r requirements-dev.txt && pytest   # uses mongomock, no database needed
cd processor && mvn test
```

CI runs all three components on every push.

## License

MIT
