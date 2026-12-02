# Execution model

All configuration defaults are in `src/gold_silver_backtester/risk_contract.json`.
They are illustrative technical assumptions. Quantities are fractional troy
ounces; there is no claim of matching a particular broker contract.

## Time and causality

Input timestamps are UTC-converted minute starts. High, low and close become
known at the end of that minute. Aggregated bars expose their closing
`available_at` timestamp. The sample strategy releases after that timestamp,
and the simulator can fill only at an eligible open at/after release and
strictly before expiry. Intrabar exits are reported at the minute end because
their exact time is unknown. At a shared timestamp, the previous minute's
close event is processed before the next minute's open.

Only complete, eligible aggregated intervals produce signals. Missing and
ineligible rows cannot create synthetic fills. A time/session exit waits for
the next eligible open and records a delay. Final open positions are closed
at the last eligible close and labeled `end_of_data`.

## Prices and costs

Let `s` be fixed spread and `a` be adverse slippage per side:

| Event | Modeled fill |
| --- | --- |
| Long entry | bid open + s + a |
| Short entry | bid open - a |
| Long exit | bid reference - a |
| Short exit | bid reference + s + a |

Both long and short stops/targets trigger on **bid-reference levels**; a short
stop here is not a broker's ask-trigger stop. If the bar touches both stop
and target, stop wins and the trade is marked ambiguous. Gap stops execute
from the adverse open, not the old stop. Targets do not receive favorable
gap improvement. Commissions apply to absolute executed notional per side.

Funding is a debit for both directions at 22:00 UTC, based on entry notional:
annual rate / 365, with three units Wednesday and one on other days. This is
a simplified scenario, not actual metal swap pricing. It accrues across quote
gaps. Entry at rollover is excluded; exit at rollover is included.

## Position size and gates

Initial account: USD 100,000. Risk budget: 0.25% of current cash per entry.
Quantity is the smaller of risk budget divided by all-in modeled stop loss
per ounce, and a 1x notional/equity cap. Modeled stop loss includes fees;
the overnight window also reserves three funding units. Gaps can exceed this
planned loss; realized losses are never clipped to the budget.

One position per simulation; at most three entries and two losing closes
per local day. A 0.5% decline from start-of-day liquidation equity latches a
gate that prevents further entries until the next day. It does not guarantee
a maximum daily loss or force immediate liquidation. Daily resets use
Europe/Berlin, including daylight saving.

`berlin_08_18` permits entries from 08:00 inclusive to 18:00 exclusive local
time and closes at the first available open at/after 18:00. `all_available`
allows all eligible bars and overnight holding. The example strategy itself
has a 30-minute maximum holding time.

## Interpreting outputs

Net PnL includes entry/exit commissions and funding. Equity marks an open
position at a hypothetical adverse liquidation fill with exit fees. Drawdown
is computed on the recorded minute-end curve including initial equity.
No price path between observed events, liquidity guarantee, signal alpha,
statistical confidence or real-world profitability can be inferred.
