package tracker;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.util.List;
import org.junit.jupiter.api.Test;

class SnapshotProcessorTest {

    private static final List<String> CSV = List.of(
            "market_id,ts,bid,ask,mid",
            "calm,2026-12-01T00:00:00Z,0.49,0.51,0.50",
            "calm,2026-12-01T00:01:00Z,0.49,0.51,0.50",
            "calm,2026-12-01T00:02:00Z,0.50,0.52,0.51",
            "wild,2026-12-01T00:00:00Z,0.29,0.31,0.30",
            "wild,2026-12-01T00:01:00Z,0.39,0.41,0.40",
            "wild,2026-12-01T00:02:00Z,0.34,0.36,0.35");

    @Test
    void ranksMarketsByVolatility() {
        List<SnapshotProcessor.MarketStats> stats = SnapshotProcessor.process(SnapshotProcessor.parse(CSV));
        assertEquals("wild", stats.get(0).marketId());
        assertEquals(3, stats.get(0).ticks());
    }

    @Test
    void computesChangeSwingAndSpread() {
        SnapshotProcessor.MarketStats wild = SnapshotProcessor.process(SnapshotProcessor.parse(CSV)).get(0);
        assertEquals(0.05, wild.change(), 1e-9);
        assertEquals(0.10, wild.maxSwing(), 1e-9);
        assertEquals(0.02, wild.avgSpread(), 1e-9);
    }
}
