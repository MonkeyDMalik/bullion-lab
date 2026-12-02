"""Offline CLI with explicit provenance and non-overwriting output folders."""
import argparse
import csv
import hashlib
import json
import platform
from importlib.resources import files
from pathlib import Path

import numpy as np
import pandas as pd

from . import __version__
from .config import default_contract
from .data import load_minutes
from .execution import simulate
from .strategy import example_orders


def summarize(result, initial_equity):
    equities = [initial_equity] + [point["equity"] for point in result["equity"]]
    peak = initial_equity
    max_drawdown = 0.0
    for value in equities:
        peak = max(peak, value)
        max_drawdown = max(max_drawdown, (peak - value) / peak)
    trades = result["trades"]
    return {
        "trade_count": len(trades),
        "initial_equity_usd": initial_equity,
        "final_equity_usd": equities[-1],
        "net_pnl_usd": equities[-1] - initial_equity,
        "return_pct": (equities[-1] / initial_equity - 1) * 100,
        "max_drawdown_pct": max_drawdown * 100,
        "win_rate_pct": 100 * sum(t["net_pnl"] > 0 for t in trades) / len(trades) if trades else None,
        "ambiguous_stop_target_count": result["ambiguous_stop_target_count"],
    }


def write_csv(path, rows, fallback_columns):
    columns = list(dict.fromkeys(key for row in rows for key in row)) or fallback_columns
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def parser():
    p = argparse.ArgumentParser(description="Offline gold/silver research backtests; demo prices are synthetic.")
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="Run bundled synthetic gold and silver examples")
    source.add_argument("--csv", type=Path, help="Your timezone-aware bid OHLCV minute CSV")
    p.add_argument("--market", choices=["XAUUSD", "XAGUSD"], help="Required with --csv")
    p.add_argument("--scenario", choices=["baseline", "stressed", "severe"], default="baseline")
    p.add_argument("--window", choices=["berlin_08_18", "all_available"], default="berlin_08_18")
    p.add_argument("--output", type=Path, required=True, help="New output directory (existing paths are refused)")
    p.add_argument("--version", action="version", version=__version__)
    return p


def main(argv=None):
    p = parser()
    args = p.parse_args(argv)
    if args.csv and not args.market:
        p.error("--market is required with --csv")
    if args.demo and args.market:
        p.error("--demo runs both markets; omit --market")
    if args.output.exists():
        p.error("output directory already exists; choose a new path")
    contract = default_contract()
    sources = [(args.market, args.csv)] if args.csv else [
        (market, Path(str(files(__package__).joinpath(f"demo_data/{market}.csv"))))
        for market in ("XAUUSD", "XAGUSD")
    ]
    completed = []
    try:
        for market, path in sources:
            before_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            minutes = load_minutes(path)
            if hashlib.sha256(path.read_bytes()).hexdigest() != before_hash:
                raise ValueError("Input changed while reading; retry with an immutable CSV")
            if minutes.empty or not minutes.is_tradable.any():
                raise ValueError("CSV contains no eligible minute bars")
            result = simulate(minutes, example_orders(minutes), market, args.window, args.scenario, contract)
            summary = summarize(result, contract["initial_equity_usd"])
            manifest = {
                "package_version": __version__,
                "python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__,
                "market": market, "scenario": args.scenario, "window": args.window,
                "data_kind": "synthetic_demo" if args.demo else "user_supplied_unverified",
                "input_filename": path.name, "input_sha256": before_hash,
                "rows": len(minutes), "eligible_rows": int(minutes.is_tradable.sum()),
                "first_minute": minutes.index[0].isoformat(), "last_minute": minutes.index[-1].isoformat(),
                "strategy": "example_five_minute_breakout", "contract": contract,
                "warning": "Technical research example only; no evidence of profitability or executable broker fills.",
            }
            # Reject non-finite numbers before creating any output.
            json.dumps({"summary": summary, "manifest": manifest, "result": result}, allow_nan=False)
            completed.append((market, summary, manifest, result))
        args.output.mkdir(parents=True, exist_ok=False)
        for market, summary, manifest, result in completed:
            destination = args.output / market
            destination.mkdir()
            for name, payload in [("summary", summary), ("manifest", manifest), ("result", result)]:
                with (destination / f"{name}.json").open("x", encoding="utf-8") as stream:
                    json.dump(payload, stream, indent=2, allow_nan=False)
                    stream.write("\n")
            write_csv(destination / "trades.csv", result["trades"], ["setup_id", "entry_at", "exit_at", "net_pnl"])
            write_csv(destination / "equity.csv", result["equity"], ["at", "equity", "cash", "daily_gate"])
            write_csv(destination / "orders.csv", result["order_log"], ["setup_id", "at", "status"])
            print(f"{market}: {summary['trade_count']} trades; net PnL ${summary['net_pnl_usd']:.2f}; drawdown {summary['max_drawdown_pct']:.2f}%")
    except (OSError, ValueError, KeyError, pd.errors.ParserError) as error:
        p.error(str(error))
    print("SYNTHETIC DEMO — not historical performance." if args.demo else "User-supplied data — execution assumptions are illustrative.")
    print(f"Reports: {args.output}")
    return 0
