"""Generate deterministic fictional minute prices. No market data is downloaded."""
import csv
from datetime import datetime, timedelta, timezone
from math import sin
from pathlib import Path


def generate(destination):
    destination.mkdir(parents=True, exist_ok=True)
    start = datetime(2024, 1, 8, 8, tzinfo=timezone.utc)
    for market, base, amplitude in [("XAUUSD", 2000.0, 8.0), ("XAGUSD", 25.0, 0.18)]:
        path = destination / f"{market}.csv"
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["Date", "Open", "High", "Low", "Close", "Volume"])
            for day in range(3):
                previous = base
                for minute in range(480):
                    close = base + amplitude * sin(minute / 25 + day) + amplitude * 0.15 * sin(minute / 4)
                    margin = amplitude * 0.025
                    writer.writerow([
                        (start + timedelta(days=day, minutes=minute)).isoformat(),
                        f"{previous:.6f}", f"{max(previous, close) + margin:.6f}",
                        f"{min(previous, close) - margin:.6f}", f"{close:.6f}", 1,
                    ])
                    previous = close


if __name__ == "__main__":
    generate(Path(__file__).resolve().parents[1] / "src/gold_silver_backtester/demo_data")
