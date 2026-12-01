# Gold & Silver Backtester

A small, offline Python research toolkit for **XAUUSD and XAGUSD** minute bars.
It combines explicit trading costs, conservative bar execution, reproducible
reports, and an educational example strategy.

**Status: early-stage research software.** The bundled prices are fictional.
Demo results are not historical performance or evidence of a profitable strategy.
There are no broker connections, live orders, API keys, or market-data downloads.

[Deutsche Kurzanleitung](README.de.md) · [Execution assumptions](docs/EXECUTION.md)
· [Contributing](CONTRIBUTING.md)

## Quick start

Use Python 3.11 or newer. From the repository directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
gold-silver-backtester --demo --output results/demo
```

On Windows activate with `.venv\Scripts\Activate.ps1` in PowerShell.
Alternatively run `python -m gold_silver_backtester --demo --output results/demo`.
An existing output folder is deliberately refused; choose `results/demo-2` for
another run. Installation downloads Python dependencies; the demo itself is offline.

The demo runs both markets on three days of **synthetic** one-minute bars.
Each market has its own independent simulated account; results are **not** a shared portfolio.

## What it does

- Validates timezone-aware, unique, ordered minute timestamps and OHLCV data.
- Aggregates only complete eligible bars, with explicit `available_at` times.
- Demonstrates a five-minute breakout using only closed bars.
- Simulates fractional ounces with spread, adverse slippage, commissions,
  funding, risk-based position sizing and a notional cap.
- Uses stop-first handling when stop and target are both touched in one bar.
- Tracks rejected/expired orders, daily limits and delayed time/session exits.
- Exports trades, liquidation equity, order decisions and provenance.

## Use your own CSV

```bash
gold-silver-backtester --csv private_data/gold.csv --market XAUUSD \
  --scenario stressed --window berlin_08_18 --output results/my-gold-run
```

Required schema (headers are case-insensitive):

```csv
Date,Open,High,Low,Close,Volume
2024-01-08T08:00:00+00:00,2000.0,2001.0,1999.5,2000.5,10
2024-01-08T08:01:00+00:00,2000.5,2001.5,2000.0,2001.0,12
```

Prices must be **bid OHLC in USD per troy ounce**. Each timestamp marks the
minute's start and must include a timezone. `ts_start` is also accepted instead
of `Date`. Volume must be positive for eligibility; it is only a conservative
proxy, not evidence of liquidity. Tick counts may be supplied if their meaning
is documented. Zero/missing/non-finite volume and inconsistent/nonpositive
prices make the row ineligible; nonnumeric columns and invalid timestamps fail.
No forward-filling or invented quotes. Only use data you have permission to use.

## Example strategy

This is an educational example, not a private strategy or a performance claim:

1. Build complete five-minute candles aligned to UTC midnight.
2. Compare two consecutive candles after the newer candle closes.
3. Close above the preceding high: long; below the preceding low: short.
4. Stop at the lowest low/highest high of those two candles respectively.
5. Release at candle close; execute at the first eligible minute open at or
   after release. Expire after one minute (exclusive deadline).
6. Target is twice the modeled entry-to-stop distance; hold at most 30 minutes.
   Daily limits and the selected session may close/reject trades earlier.

Signals are consumed once. A signal arriving during an open position is logged
and rejected, not queued for a later entry. The demo uses one timeframe;
`resample_closed` is available for future, explicitly specified multi-timeframe research.

## Output

Under `results/demo/XAUUSD/` and `results/demo/XAGUSD/`:

| File | Contents |
| --- | --- |
| `summary.json` | Trade count, net PnL, return, drawdown, win rate |
| `trades.csv` | Entries/exits, quantities, costs, exit reasons |
| `equity.csv` | Liquidation equity, cash and daily gate status |
| `orders.csv` | Filled, expired and rejected setup decisions |
| `result.json` | Complete machine-readable simulation output |
| `manifest.json` | Input SHA-256, package/dependency versions, assumptions |

Drawdown uses starting equity and the observed end-of-minute liquidation curve;
unobserved intrabar/gap excursions cannot be measured. No annualized Sharpe or
statistical significance is inferred from the short demo. A no-trade run has
`win_rate_pct: null`, not an invented win rate.

## Test and build

```bash
python -m pip install -e '.[dev]'
python -m pytest
python -m build
```

Tests cover known numeric fills/costs, gaps, expiry, daily resets, daylight saving,
ambiguity, signal causality, input validation, CLI output and reproducibility.
GitHub Actions defines a Python 3.11/3.14 test/build/demo matrix.

## Scope and limitations

The loader and simulator were extracted from a personal gold/silver research
project. Packaging, CLI, synthetic fixtures and example strategy make this a
standalone educational release. Private strategy catalogs, historical vendor
data, research results and account state are not included.

This is a **single-market, single-position bar simulator**. It does not model
order books, partial fills, broker lot sizes, margin calls, actual swaps,
variable spreads or latency. Stops can lose more than their planned risk on gaps.
All cost scenarios are illustrative assumptions, not broker quotes. Stop/target
triggers are bid-reference levels even for shorts; see [the full model](docs/EXECUTION.md).
Callers supplying custom orders are responsible for proving their signal timing.
Do not treat a technical demo as validation for live trading.

## Roadmap

- More hand-calculated execution cases and independently reviewed input contracts.
- User-configurable, documented broker-cost profiles.
- Explicit multi-timeframe confirmation examples and walk-forward tooling.

These are planned improvements, not current features. Contributions are welcome.

## License

MIT. See [LICENSE](LICENSE).
