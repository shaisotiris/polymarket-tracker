import { useEffect, useState } from "react";

const API = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const REFRESH_MS = 15000;

function Sparkline({ points }) {
  if (points.length < 2) return <span className="muted">-</span>;
  const w = 120, h = 32;
  const min = Math.min(...points), max = Math.max(...points);
  const range = max - min || 1;
  const d = points
    .map((p, i) => `${(i / (points.length - 1)) * w},${h - ((p - min) / range) * h}`)
    .join(" ");
  const up = points[points.length - 1] >= points[0];
  return (
    <svg width={w} height={h} className="spark">
      <polyline points={d} fill="none" stroke={up ? "#3fb950" : "#f85149"} strokeWidth="2" />
    </svg>
  );
}

export default function App() {
  const [markets, setMarkets] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [history, setHistory] = useState({});
  const [error, setError] = useState(null);
  const [updated, setUpdated] = useState(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [m, a] = await Promise.all([
          fetch(`${API}/markets`).then((r) => r.json()),
          fetch(`${API}/alerts?limit=20`).then((r) => r.json()),
        ]);
        const hist = {};
        await Promise.all(
          m.map(async (row) => {
            const h = await fetch(`${API}/markets/${row.market_id}/history?hours=6`).then((r) => r.json());
            hist[row.market_id] = h.map((s) => s.mid);
          })
        );
        if (cancelled) return;
        setMarkets(m);
        setAlerts(a);
        setHistory(hist);
        setError(null);
        setUpdated(new Date());
      } catch {
        if (!cancelled) setError(`Can't reach the API at ${API}`);
      }
    }
    load();
    const id = setInterval(load, REFRESH_MS);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, []);

  return (
    <main>
      <header>
        <h1>Polymarket Tracker</h1>
        <span className="muted">{updated ? `Updated ${updated.toLocaleTimeString()}` : "Loading..."}</span>
      </header>
      {error && <p className="error">{error}</p>}

      <div className="grid">
        <section>
          <h2>Markets</h2>
          <table>
            <thead>
              <tr>
                <th>Market</th>
                <th>YES</th>
                <th>Spread</th>
                <th>Last 6h</th>
              </tr>
            </thead>
            <tbody>
              {markets.map((m) => (
                <tr key={m.market_id}>
                  <td>{m.question}</td>
                  <td className="num">{(m.mid * 100).toFixed(1)}%</td>
                  <td className="num">{m.spread.toFixed(3)}</td>
                  <td>
                    <Sparkline points={history[m.market_id] ?? []} />
                  </td>
                </tr>
              ))}
              {markets.length === 0 && !error && (
                <tr>
                  <td colSpan={4} className="muted">No snapshots yet. Start the bot.</td>
                </tr>
              )}
            </tbody>
          </table>
        </section>

        <section>
          <h2>Price-swing alerts</h2>
          <ul className="alerts">
            {alerts.map((a, i) => (
              <li key={i} className={a.kind}>
                <b>{a.kind.replace("_", " ")}</b> {a.message}
                <div className="muted">{new Date(a.ts).toLocaleString()}</div>
              </li>
            ))}
            {alerts.length === 0 && <li className="muted">No alerts.</li>}
          </ul>
        </section>
      </div>
    </main>
  );
}
