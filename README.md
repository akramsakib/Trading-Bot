# Gold 15-minute AI signal monitor

An experimental GitHub Actions bot for **XAU/USD**. On each scheduled run it
fetches live market candles from Twelve Data, computes indicators and
playbook-specific setup scores, sends the closed-candle context to Kimi, and
posts Kimi's BUY, SELL, or STAND ASIDE verdict to Telegram.

**It is an alert-only tool:** it does not place orders or connect to a broker.
The strategy has not been validated as profitable. Paper-test it and verify
signals independently; never treat the AI's explanation as proof of an edge.

## Redesigned decision flow

1. **Live feed, closed bars only.** The bot requests UTC 15-minute candles
   (and optionally 5-minute timing data) from Twelve Data. A candle is used only
   after its close plus a two-minute finalization buffer. The feed is live
   provider data, but candles are not a live bid/ask quote and can be revised.
2. **Local chart analysis.** It calculates EMA, RSI, ATR, MACD, Bollinger bands,
   Stochastic, ADX/DI, CCI, Williams %R, swing/range levels, and named closed-bar
   candle observations including engulfing, hammer/takuri, shooting star,
   dragonfly/gravestone doji, piercing/dark-cloud, tweezer, harami, stars,
   soldiers/crows, rejection, inside/outside bars, doji, and strong closes.
3. **Two evidence layers.** The original families—`trend_pullback`, `breakout`,
   `mean_reversion`, `momentum_macd`, and `range_fade`—retain their 0–5 heuristic
   scores. The archive-inspired skill checks add S1/S2/S3/S4/S5/S6/S9/S20/S23/S24
   evidence: trend pullback, close-confirmed breakout, momentum continuation,
   range fade, exhaustion, EMA ribbon, divergence at structure, false break / sweep,
   and Fibonacci pullback. Scores and `triggered` flags are evidence, not
   probabilities or trade approvals. Complete H1 context is aggregated from the
   same live closed M15 candles; no extra provider request is made.
4. **Kimi selects the signal and skill.** Kimi receives both evidence layers,
   recent closed OHLC, named candle patterns, candle-quality context, H1 context
   when enough complete bars exist, session, and local cost plans. It must verify
   the setup from the chart and choose BUY, SELL, or STAND ASIDE plus the leading
   skill. Local rules do not make the final decision, and Kimi need not require
   unrelated strategies to agree. The legacy `MIN_CONF` result is not passed as
   a veto or decision gate.
5. **Local risk veto.** For BUY/SELL, the code calculates ATR-based reference
   stop/target levels and spread-adjusted reward:risk. If the cost gate fails,
   Telegram labels it `NO TRADE (COST FILTER)` and shows Kimi's original
   direction separately. These levels are estimates from the last candle close,
   not executable prices or fills.
6. **Clear message provenance.** `STAND ASIDE` with a Kimi reason is Kimi's
   chart verdict. `NO SIGNAL (STALE DATA)` means Kimi was not called or its
   verdict was discarded because the candle was too old. `NO SIGNAL (KIMI
   UNAVAILABLE)` is an API/response failure, not a chart verdict. `ANALYSIS
   ERROR` and `RISK PLAN ERROR` identify local validation failures.

The redesigned prompt is intended to avoid rejecting a valid single-playbook
setup solely because unrelated indicators disagree. It **does not force trades**:
Kimi can still stand aside when the setup is weak, conflicted, or uneconomic.
There is no backtest of Kimi's decisions and no claim that the redesigned
scoring is profitable.

## Setup

1. Create a Twelve Data API key, a Moonshot/Kimi Global API key, and a Telegram
   bot. The bot needs permission to send messages to your chat.
2. Add these repository secrets in **Settings → Secrets and variables → Actions
   → New repository secret**:

   | Secret | Purpose |
   |---|---|
   | `TWELVE_DATA_API_KEY` | Live candle feed |
   | `MOONSHOT_API_KEY` | Kimi API access |
   | `TELEGRAM_BOT_TOKEN` | Telegram delivery |
   | `TELEGRAM_CHAT_ID` | Recipient chat |

   Never put credentials in source, commits, logs, or chat.
3. Optional repository **variables** (empty values use defaults):

   | Variable | Default | Meaning |
   |---|---:|---|
   | `SYMBOL` | `XAU/USD` | Twelve Data instrument |
   | `HOLD_MIN` / `HOLD_MAX` | `5` / `16` | Intended alert horizon in minutes |
   | `ATR_SL` / `ATR_TP` | `0.5` / `0.75` | Stop/target distance as a fraction of 15m ATR |
   | `SPREAD_USD` | `0.40` | Assumed **round-trip** cost per ounce; replace with your broker's estimate |
   | `MIN_NET_RR` | `1.0` | Minimum spread-adjusted reward:risk |
   | `USE_M5` | `1` | Fetch optional 5m timing context (`0` disables it) |
   | `MIN_CONF` | `4` | Legacy rule-reference threshold only; does not constrain Kimi |
   | `KIMI_MODEL` | `kimi-k2.6` | Model available to your Moonshot key |
   | `KIMI_MAX_TOKENS` | `16384` | Kimi response budget, 512–65536 |
   | `KIMI_THINKING` | on | Disable with `off` for faster, less deliberate calls |
   | `KIMI_DEBUG` | `0` | `1` logs sanitized request/response diagnostics in Actions |

   The cost gate uses
   `net_rr = (ATR_TP × ATR − spread) / (ATR_SL × ATR + spread)`.
   A wide assumed spread or low ATR can therefore veto a BUY/SELL. Set the
   spread variable to a realistic round-trip estimate; do not reduce it just to
   obtain more alerts.
4. Deploy the workflow to the repository's default branch and enable **Gold
   15m Signal** in Actions. Scheduled runs use the default branch. For a manual
   test, use **Run workflow** and select the branch with the changes.

The workflow is scheduled at :03, :18, :33, and :48 UTC. GitHub may delay or
skip runs; the bot can repeat an alert for a candle if a scheduled run is
replayed. A candle older than 30 minutes after its close is treated as stale.

## Messages and diagnostics

A Kimi STAND ASIDE message includes its concise reason, selected candle
patterns, and all five local playbook readings. Compare those with the indicator
lines to see what Kimi weighed. A cost-filter message shows the net R:R and
assumed spread. Stale-data, Kimi, analysis, and risk-plan failures have distinct
`NO SIGNAL` status labels, so they are not mistaken for Kimi's chart verdict.

Kimi API/format failures fail the Actions run so they are visible. With
`KIMI_DEBUG=1`, logs include model, thinking mode, token usage, finish reason,
and sanitized response details; credentials are not sent in the prompt or
printed in diagnostics.

## Local use and tests

```bash
python -m pip install -r requirements.txt
# Set the four API/Telegram variables securely in your shell.
python -m goldbot
python -m unittest discover -s tests -v
python -m unittest discover -s research -p 'test_*.py' -v
```

Tests mock external services; they make no API calls. Without Telegram
credentials, a message is printed and the run exits unsuccessfully rather than
claiming delivery.

## Limitations

- Twelve Data OHLC is not necessarily your broker's price. The bot has no live
  bid/ask, order book, measured spread, economic calendar, tick-volume
  confirmation, correlated-market feed, position state, or execution latency
  model. The optional H1 view is aggregated from M15; there is no direct H4/D1
  feed, and a short history may leave H1 unavailable.
- A Telegram alert is not an order. Stop/target levels are based on the last
  closed candle and can differ from an executable entry.
- Candle-pattern labels, archive-derived skill checks, and playbook scores are
  heuristics. They are not probabilities or validated edges. Kimi can misread
  the context, invent a rationale, or change its answer for the same data.
- There is no backtest of Kimi's decisions or the added archive-derived skills.
  The historic report in `research/backtest_report.md` evaluates an older
  deterministic rule set, **not Kimi or this redesigned prompt**, and is not
  evidence of live performance.

## Files

- `goldbot/engine.py`: live data validation, indicators, patterns, strategy
  scoring, M15-to-H1 aggregation, local risk plans, Telegram formatting, and orchestration.
- `goldbot/playbook.py`: archive-inspired skill checklists and candle-quality
  evidence; this module never chooses or vetoes Kimi's signal.
- `goldbot/kimi_brain.py`: Kimi prompt, request handling, snapshot, and response
  validation.
- `goldbot/__main__.py`: `python -m goldbot` entry point.
- `.github/workflows/gold-signal.yml`: schedule, secrets, and runtime variables.
- `tests/`: offline unit and mocked-pipeline tests.
- `research/`: historical experiments and their execution assumptions.
