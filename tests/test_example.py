import json
from importlib.resources import files
from pathlib import Path

import pandas as pd
import pytest

from gold_silver_backtester.cli import main, summarize
from gold_silver_backtester.data import load_minutes
from gold_silver_backtester.strategy import example_orders


def sample(market="XAUUSD"):
    return Path(str(files("gold_silver_backtester").joinpath(f"demo_data/{market}.csv")))


def test_signals_are_causal():
    minutes = load_minutes(sample())
    full = example_orders(minutes)
    assert full
    # Future changes must not alter any order already released.
    for length in [12, 30, 70, 200]:
        known_at = minutes.index[length - 1] + pd.Timedelta(minutes=1)
        expected = [o for o in full if pd.Timestamp(o["release_at"]) <= known_at]
        assert example_orders(minutes.iloc[:length]) == expected
        changed = minutes.copy()
        changed.loc[changed.index >= known_at, ["open", "high", "low", "close"]] *= 2
        assert [o for o in example_orders(changed) if pd.Timestamp(o["release_at"]) <= known_at] == expected


def test_missing_bar_does_not_join_across_gap():
    minutes = load_minutes(sample()).iloc[:20]
    minutes = minutes.drop(minutes.index[5:10])
    assert all(pd.Timestamp(o["release_at"]) != minutes.index[0] + pd.Timedelta(minutes=15) for o in example_orders(minutes))


def test_demo_is_reproducible_and_accounting_reconciles(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    assert main(["--demo", "--output", str(a)]) == 0
    assert main(["--demo", "--output", str(b)]) == 0
    for market in ["XAUUSD", "XAGUSD"]:
        for path in sorted((a / market).iterdir()):
            assert path.read_bytes() == (b / market / path.name).read_bytes()
        result = json.loads((a / market / "result.json").read_text())
        summary = json.loads((a / market / "summary.json").read_text())
        assert summary["trade_count"] > 0
        assert sum(t["net_pnl"] for t in result["trades"]) == pytest.approx(summary["net_pnl_usd"])
        for trade in result["trades"]:
            assert pd.Timestamp(trade["entry_at"]) >= pd.Timestamp(trade["release_at"])
            assert pd.Timestamp(trade["entry_at"]) < pd.Timestamp(trade["expires_at"])
            assert trade["exit_commission"] >= 0


def test_refuses_to_overwrite_and_requires_market(tmp_path):
    marker = tmp_path / "keep.txt"
    marker.write_text("keep")
    with pytest.raises(SystemExit) as error:
        main(["--demo", "--output", str(tmp_path)])
    assert error.value.code == 2
    assert marker.read_text() == "keep"
    with pytest.raises(SystemExit):
        main(["--csv", str(sample()), "--output", str(tmp_path / "missing")])
    assert not (tmp_path / "missing").exists()


def test_custom_csv_and_no_trade_outputs(tmp_path):
    csv_path = tmp_path / "flat.csv"
    pd.DataFrame({"Date": pd.date_range("2024-01-01T10:00Z", periods=15, freq="min"),
                  "Open": 100, "High": 100, "Low": 100, "Close": 100, "Volume": 1}).to_csv(csv_path, index=False)
    out = tmp_path / "reports"
    assert main(["--csv", str(csv_path), "--market", "XAUUSD", "--output", str(out)]) == 0
    summary = json.loads((out / "XAUUSD/summary.json").read_text())
    assert summary["trade_count"] == 0
    assert summary["win_rate_pct"] is None
    assert summary["net_pnl_usd"] == 0
    assert (out / "XAUUSD/trades.csv").read_text().startswith("setup_id,")


def test_drawdown_includes_starting_equity():
    result = {"trades": [], "equity": [{"equity": 90}, {"equity": 110}, {"equity": 88}], "ambiguous_stop_target_count": 0}
    assert summarize(result, 100)["max_drawdown_pct"] == pytest.approx(20)


def test_invalid_input_creates_no_output(tmp_path):
    csv_path = tmp_path / "bad.csv"
    csv_path.write_text("Date,Open,High,Low,Close,Volume\n2024-01-01,1,1,1,1,1\n")
    out = tmp_path / "reports"
    with pytest.raises(SystemExit):
        main(["--csv", str(csv_path), "--market", "XAUUSD", "--output", str(out)])
    assert not out.exists()
