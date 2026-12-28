package tracker;

import java.io.IOException;
import java.io.PrintStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Batch analytics over price snapshots exported from MongoDB by the Python monitor.
 *
 * Input CSV columns: market_id, ts, bid, ask, mid (sorted by market, then time).
 * For each market it computes price change, volatility of tick-to-tick returns,
 * the largest single-tick swing, and the average spread, then ranks markets by volatility.
 */
public final class SnapshotProcessor {

    public record Snapshot(String marketId, String ts, double bid, double ask, double mid) {
        double spread() { return ask - bid; }
    }

    public record MarketStats(String marketId, int ticks, double first, double last, double change,
                              double volatility, double maxSwing, double avgSpread) {
        String toCsv() {
            return String.format("%s,%d,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f",
                    marketId, ticks, first, last, change, volatility, maxSwing, avgSpread);
        }
    }

    private SnapshotProcessor() {}

    public static List<Snapshot> parse(List<String> lines) {
        List<Snapshot> out = new ArrayList<>();
        for (String line : lines) {
            if (line.isBlank() || line.startsWith("market_id")) continue;
            String[] f = line.split(",");
            if (f.length < 5) continue;
            out.add(new Snapshot(f[0], f[1], Double.parseDouble(f[2]), Double.parseDouble(f[3]),
                    Double.parseDouble(f[4])));
        }
        return out;
    }

    public static MarketStats stats(String marketId, List<Snapshot> rows) {
        double first = rows.get(0).mid();
        double last = rows.get(rows.size() - 1).mid();
        double spreadSum = 0, maxSwing = 0;
        List<Double> returns = new ArrayList<>();
        for (int i = 0; i < rows.size(); i++) {
            spreadSum += rows.get(i).spread();
            if (i > 0) {
                double move = rows.get(i).mid() - rows.get(i - 1).mid();
                returns.add(move);
                maxSwing = Math.max(maxSwing, Math.abs(move));
            }
        }
        return new MarketStats(marketId, rows.size(), first, last, last - first,
                stdev(returns), maxSwing, spreadSum / rows.size());
    }

    static double stdev(List<Double> xs) {
        if (xs.size() < 2) return 0;
        double mean = xs.stream().mapToDouble(Double::doubleValue).average().orElse(0);
        double ss = xs.stream().mapToDouble(x -> (x - mean) * (x - mean)).sum();
        return Math.sqrt(ss / (xs.size() - 1));
    }

    public static List<MarketStats> process(List<Snapshot> snaps) {
        Map<String, List<Snapshot>> byMarket = new LinkedHashMap<>();
        for (Snapshot s : snaps) byMarket.computeIfAbsent(s.marketId(), k -> new ArrayList<>()).add(s);
        List<MarketStats> out = new ArrayList<>();
        byMarket.forEach((id, rows) -> out.add(stats(id, rows)));
        out.sort(Comparator.comparingDouble(MarketStats::volatility).reversed());
        return out;
    }

    public static void write(List<MarketStats> stats, PrintStream out) {
        out.println("market_id,ticks,first,last,change,volatility,max_swing,avg_spread");
        stats.forEach(s -> out.println(s.toCsv()));
    }

    public static void main(String[] args) throws IOException {
        if (args.length < 1) {
            System.err.println("usage: java -jar snapshot-processor.jar snapshots.csv [report.csv]");
            System.exit(2);
        }
        List<MarketStats> stats = process(parse(Files.readAllLines(Path.of(args[0]))));
        if (args.length > 1) {
            try (PrintStream ps = new PrintStream(Files.newOutputStream(Path.of(args[1])))) {
                write(stats, ps);
            }
        } else {
            write(stats, System.out);
        }
    }
}
