"""Educational five-minute breakout. Not a validated trading strategy."""
import pandas as pd

from .data import resample_closed


def example_orders(minutes):
    """Signal only at a complete five-minute bar's closing timestamp.

    A close above the preceding high releases a long, below the preceding low
    a short. Require consecutive complete bars. Stop is the two-bar low/high;
    target is 2x entry-to-stop distance; entry expires after one minute;
    maximum holding time is 30 minutes. Orders fill no earlier than release.
    """
    bars = resample_closed(minutes, 5)
    orders = []
    previous = None
    for current in bars.itertuples():
        if previous is not None and current.Index - previous.Index == pd.Timedelta(minutes=5):
            direction = 1 if current.close > previous.high else -1 if current.close < previous.low else 0
            if direction:
                release = current.available_at
                orders.append({
                    "setup_id": f"example-{release.isoformat()}",
                    "strategy_id": "example_five_minute_breakout",
                    "direction": direction,
                    "release_at": release.isoformat(),
                    "expires_at": (release + pd.Timedelta(minutes=1)).isoformat(),
                    "stop": min(current.low, previous.low) if direction == 1 else max(current.high, previous.high),
                    "target_r": 2.0,
                    "max_hold_minutes": 30,
                })
        previous = current
    return orders
