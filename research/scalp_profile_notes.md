# Scalp sizing notes

The sizing examples below concern only the local ATR stop/target and assumed
spread. They do **not** test Kimi, the redesigned playbook scores, or the
accuracy of any signal.

## Defaults and cost arithmetic

The defaults are `ATR_SL=0.5`, `ATR_TP=0.75`, `SPREAD_USD=0.40`, and
`MIN_NET_RR=1.0`. For ATR `A` and assumed round-trip spread `S`, the local plan
uses:

- stop distance: `0.5 × A`
- target distance: `0.75 × A`
- net reward:risk: `(0.75 × A - S) / (0.5 × A + S)`

At a $0.40 assumed spread, this cost gate needs ATR of at least $3.20 to meet
1:1 net reward:risk. A larger broker cost raises that threshold; use a realistic
spread assumption rather than loosening the gate to produce more alerts.

For the historical sample referenced in `backtest_report.md`, the median
15-minute ATR was about $8.73, which gives an approximate $4.37 stop and $6.55
target before spread. Those are historical arithmetic examples only—not a
forecast, a live quote, or evidence of profitability.

## Scope and limitations

`backtest_report.md` is an older deterministic rule-reference simulation. It
predates the redesigned Kimi prompt and candle-pattern analysis, and it does
not model Kimi's verdicts. Neither report validates live Twelve Data prices,
actual broker spread, slippage, latency, execution, or profitability.

The live implementation is in `goldbot/engine.py`. It still uses the local
cost gate after Kimi's directional decision; the ATR-derived levels are
reference estimates and the bot does not place orders.
