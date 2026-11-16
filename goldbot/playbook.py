"""Archive-inspired, non-gating playbook evidence for Kimi's live chart decision.

These checklists adapt a small, gold-relevant subset of the Hermes playbook to
this bot's closed 15-minute OHLC scalp feed. They are evidence summaries only:
they never choose or veto the final signal.
"""
from __future__ import annotations

import math


def _side(direction: int) -> str:
    return "BUY" if direction > 0 else "SELL" if direction < 0 else "none"


def _number(value, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if math.isfinite(result) else default


def _shape(bar) -> dict:
    span = max(bar.h - bar.l, 0.0)
    body = abs(bar.c - bar.o)
    upper = max(0.0, bar.h - max(bar.o, bar.c))
    lower = max(0.0, min(bar.o, bar.c) - bar.l)
    return {
        "span": span,
        "body": body,
        "upper_wick": upper / span if span else 0.0,
        "lower_wick": lower / span if span else 0.0,
        "close_position": (bar.c - bar.l) / span if span else 0.5,
        "direction": 1 if bar.c > bar.o else -1 if bar.c < bar.o else 0,
    }


def _confirmed_pivots(bars, left: int = 2, right: int = 2, lookback: int = 80) -> list[dict]:
    """Return confirmed, closed-bar swing points; no future bars are used."""
    start = max(left, len(bars) - lookback)
    points = []
    for i in range(start, len(bars) - right):
        window = bars[i - left:i + right + 1]
        if bars[i].h == max(b.h for b in window):
            points.append({"index": i, "kind": "high", "price": bars[i].h})
        if bars[i].l == min(b.l for b in window):
            points.append({"index": i, "kind": "low", "price": bars[i].l})
    return sorted(points, key=lambda p: (p["index"], p["kind"]))


def _divergence(bars, rsi_series) -> dict:
    """Basic confirmed-pivot RSI divergence with the relevant price level."""
    result = {"direction": 0, "price": None, "kind": None}
    if len(bars) < 12 or len(rsi_series) != len(bars):
        return result
    pivots = _confirmed_pivots(bars)
    for kind, direction in (("high", -1), ("low", 1)):
        same = [p for p in pivots if p["kind"] == kind]
        if len(same) < 2:
            continue
        a, b = same[-2:]
        ra, rb = rsi_series[a["index"]], rsi_series[b["index"]]
        if not (math.isfinite(ra) and math.isfinite(rb)):
            continue
        price_moved = b["price"] > a["price"] if kind == "high" else b["price"] < a["price"]
        rsi_reversed = rb < ra - 1.0 if kind == "high" else rb > ra + 1.0
        if price_moved and rsi_reversed:
            result = {"direction": direction, "price": b["price"], "kind": kind}
    return result


def _level_near(price: float, bars, levels, atr_value: float, tolerance: float = 0.5) -> bool:
    if atr_value <= 0:
        return False
    last = bars[-1]
    pad = tolerance * atr_value
    for level in levels or []:
        value = level.get("price")
        if isinstance(value, (int, float)) and last.l - pad <= value <= last.h + pad:
            return True
    return False


def _skill(skill_id: str, name: str, direction: int, checks: dict,
           trigger_checks: list[str], limitations: list[str] | None = None) -> dict:
    """Build an explicitly non-probabilistic skill evidence record."""
    side = _side(direction)
    active_checks = [key for key in trigger_checks if checks.get(key) is not None]
    # Unknown external confirmations do not block a chart-trigger label, but
    # keep checklist_complete false so neither Kimi nor a reader assumes they passed.
    triggered = bool(side != "none" and active_checks and
                     all(checks.get(key) is True for key in active_checks))
    complete = bool(side != "none" and checks and all(value is True for value in checks.values()))
    score = sum(value is True for value in checks.values()) if side != "none" else 0
    if side == "none":
        status = "no directional setup"
    elif complete:
        status = "all observable checks pass"
    elif triggered:
        status = "chart trigger present; confirmation incomplete"
    elif score:
        status = "partial candidate"
    else:
        status = "watch"
    return {
        "id": skill_id,
        "name": name,
        "direction": side,
        "score": score,
        "score_out_of": len(checks),
        "triggered": triggered,
        "checklist_complete": complete,
        "status": status,
        "checks": checks,
        "limitations": limitations or [],
    }


def score_playbook_skills(bars, ind: dict, patterns: list[dict] | None = None,
                          higher_tf: dict | None = None) -> list[dict]:
    """Evaluate supported archive-inspired setups without making a signal.

    Skill scores count observable checklist items, not independent evidence or
    probabilities. Missing volume/news data is represented as unknown.
    """
    if not bars or not ind:
        return []
    last = bars[-1]
    atr_value = float(ind.get("atr") or 0.0)
    if not math.isfinite(atr_value) or atr_value <= 0:
        return []

    price = _number(ind.get("price"), last.c)
    ema9, ema20, ema50 = (_number(ind.get(k)) for k in ("ema9", "ema20", "ema50"))
    rsi7, rsi14 = (_number(ind.get(k), 50.0) for k in ("rsi7", "rsi14"))
    adx_value = _number(ind.get("adx"))
    adx_prev = ind.get("adx_prev")
    hist = _number(ind.get("macd_hist"))
    hist_prev = _number(ind.get("macd_hist_1_ago"))
    plus_di = _number(ind.get("plus_di"))
    minus_di = _number(ind.get("minus_di"))
    patterns = patterns or []
    pattern_directions = {p.get("direction") for p in patterns}
    levels = ind.get("levels") or []
    shape = _shape(last)
    span = shape["span"]
    close_pos = shape["close_position"]
    body = shape["body"]
    bullish_rejection = (shape["direction"] > 0 and shape["lower_wick"] >= 0.30 and close_pos >= 0.60)
    bearish_rejection = (shape["direction"] < 0 and shape["upper_wick"] >= 0.30 and close_pos <= 0.40)
    if "BUY" in pattern_directions:
        bullish_rejection = True
    if "SELL" in pattern_directions:
        bearish_rejection = True

    local_trend = 1 if ema20 > ema50 else -1 if ema20 < ema50 else 0
    ribbon_trend = 1 if ema9 > ema20 > ema50 else -1 if ema9 < ema20 < ema50 else 0
    htf_available = bool(higher_tf and higher_tf.get("available"))
    htf_trend = (higher_tf or {}).get("trend") if htf_available else None

    def htf_agrees(direction: int):
        if not htf_available or htf_trend not in ("up", "down"):
            return None
        return htf_trend == ("up" if direction > 0 else "down")

    def htf_not_opposed(direction: int):
        if not htf_available or htf_trend not in ("up", "down"):
            return None
        return htf_agrees(direction)

    near_level = _level_near(price, bars, levels, atr_value)
    near_ema = min(abs(price - ema20), abs(price - ema50)) <= 0.75 * atr_value
    near_zone = near_ema or near_level
    prior_rsi = ind.get("rsi14_series") or []
    divergence = _divergence(bars, prior_rsi)
    divergence_direction = divergence["direction"]
    hi20, lo20 = float(ind.get("hi20", last.h)), float(ind.get("lo20", last.l))
    range_span = max(hi20 - lo20, 1e-12)
    range_pos = (price - lo20) / range_span
    atr_percentile = float(ind.get("atr_percentile") or 0.0)
    expanding = (atr_percentile >= 55.0) or (span >= 1.2 * atr_value)
    h1_limits = [] if htf_available else ["H1 alignment unavailable; this skill is scored on M15 only"]
    no_volume = ["tick-volume confirmation unavailable in the validated OHLC feed"]
    out = []

    # S1 — trend pullback / EMA retest. H1, if available, is supporting context.
    direction = local_trend
    timing = (45 <= rsi14 <= 60) if direction > 0 else (40 <= rsi14 <= 55) if direction < 0 else False
    rejection = bullish_rejection if direction > 0 else bearish_rejection if direction < 0 else False
    checks = {
        "m15_trend_aligned": direction != 0,
        "ema_or_structure_pullback_zone": near_zone,
        "rsi_timing_window": timing,
        "closed_rejection_candle": rejection,
        "aggregated_h1_alignment": htf_agrees(direction) if direction else None,
    }
    triggers = ["m15_trend_aligned", "ema_or_structure_pullback_zone", "rsi_timing_window", "closed_rejection_candle"]
    if htf_available and htf_trend in ("up", "down"):
        triggers.append("aggregated_h1_alignment")
    out.append(_skill("S1", "trend_pullback", direction, checks, triggers, h1_limits))

    # S2 — close-confirmed range break/continuation. Volume is deliberately unknown.
    breakout_dir = 1 if last.c > hi20 else -1 if last.c < lo20 else 0
    close_quality = close_pos >= 0.65 if breakout_dir > 0 else close_pos <= 0.35 if breakout_dir < 0 else False
    trend_support = (local_trend == breakout_dir or
                     (plus_di > minus_di if breakout_dir > 0 else minus_di > plus_di if breakout_dir < 0 else False))
    checks = {
        "closed_beyond_20_bar_extreme": breakout_dir != 0,
        "close_near_candle_extreme": close_quality,
        "volatility_expanding": expanding,
        "trend_or_directional_momentum_support": trend_support,
        "tick_volume_confirmation": None,
    }
    out.append(_skill("S2", "breakout_continuation", breakout_dir, checks,
                      ["closed_beyond_20_bar_extreme", "close_near_candle_extreme",
                       "volatility_expanding", "trend_or_directional_momentum_support"], no_volume))

    # S3 — momentum impulse/continuation, adapted to the available M15 ribbon.
    direction = local_trend
    macd_resumption = ((hist >= 0 and hist > hist_prev) if direction > 0 else
                       (hist <= 0 and hist < hist_prev) if direction < 0 else False)
    checks = {
        "ema_trend_stack": ribbon_trend == direction and direction != 0,
        "impulse_body_at_least_0_45_atr": body >= 0.45 * atr_value,
        "close_in_trend_direction": shape["direction"] == direction and direction != 0,
        "macd_histogram_resuming": macd_resumption,
        "aggregated_h1_alignment": htf_agrees(direction) if direction else None,
    }
    triggers = ["ema_trend_stack", "impulse_body_at_least_0_45_atr",
                "close_in_trend_direction", "macd_histogram_resuming"]
    if htf_available and htf_trend in ("up", "down"):
        triggers.append("aggregated_h1_alignment")
    out.append(_skill("S3", "momentum_continuation", direction, checks, triggers, h1_limits))

    # S4 — range-only fade at an outer range edge; band-walking is a skip.
    fade_dir = 1 if range_pos <= 0.15 else -1 if range_pos >= 0.85 else 0
    oscillator_extreme = ((rsi14 <= 35 or _number(ind.get("stoch_k"), 50.0) <= 25)
                          if fade_dir > 0 else
                          (rsi14 >= 65 or _number(ind.get("stoch_k"), 50.0) >= 75)
                          if fade_dir < 0 else False)
    bb_up, bb_lo = ind.get("bb_up"), ind.get("bb_lo")
    recent = bars[-3:]
    band_walk = bool(bb_up is not None and bb_lo is not None and len(recent) == 3 and
                     (all(b.c > bb_up for b in recent) or all(b.c < bb_lo for b in recent)))
    fade_rejection = bullish_rejection if fade_dir > 0 else bearish_rejection if fade_dir < 0 else False
    checks = {
        "range_regime_adx_below_20": adx_value < 20,
        "price_at_outer_20_bar_range_edge": fade_dir != 0,
        "oscillator_extreme": oscillator_extreme,
        "closed_rejection_candle": fade_rejection,
        "not_band_walking": not band_walk,
    }
    out.append(_skill("S4", "range_fade", fade_dir, checks,
                      ["range_regime_adx_below_20", "price_at_outer_20_bar_range_edge",
                       "oscillator_extreme", "closed_rejection_candle", "not_band_walking"]))

    # S5 — strict exhaustion reversal: extension, level, extreme RSI, divergence, rejection.
    exhaustion_dir = divergence_direction or (-local_trend if local_trend else 0)
    extreme_rsi = (rsi7 <= 22 if exhaustion_dir > 0 else
                   rsi7 >= 78 if exhaustion_dir < 0 else False)
    checks = {
        "extended_at_least_1_5_atr_from_ema20": abs(price - ema20) >= 1.5 * atr_value,
        "at_recent_structure_level": near_level,
        "rsi_extreme": extreme_rsi,
        "rsi_divergence_at_confirmed_swings": divergence_direction == exhaustion_dir and exhaustion_dir != 0,
        "closed_rejection_candle": (bullish_rejection if exhaustion_dir > 0 else
                                     bearish_rejection if exhaustion_dir < 0 else False),
    }
    out.append(_skill("S5", "exhaustion_reversal", exhaustion_dir, checks,
                      list(checks.keys()), h1_limits))

    # S6 — strong-trend EMA ribbon continuation with momentum resumption.
    direction = ribbon_trend
    adx_rising = (isinstance(adx_prev, (int, float)) and math.isfinite(adx_prev) and
                  adx_value > 28 and adx_value > adx_prev)
    rsi_confirms = (rsi14 > 55 if direction > 0 else rsi14 < 45 if direction < 0 else False)
    not_extended = abs(price - ema20) <= 1.5 * atr_value
    checks = {
        "ema9_20_50_ribbon_aligned": direction != 0,
        "adx_above_28_and_rising": adx_rising,
        "macd_histogram_resuming": macd_resumption if direction else False,
        "rsi_confirms_trend": rsi_confirms,
        "not_over_1_5_atr_from_ema20": not_extended,
    }
    out.append(_skill("S6", "ema_ribbon_momentum", direction, checks,
                      list(checks.keys()), h1_limits))

    # S9 — RSI divergence must be at a recent structure point and show a close trigger.
    direction = divergence_direction
    div_price = divergence.get("price")
    at_divergence_level = bool(direction and isinstance(div_price, (int, float)) and
                               min(abs(last.l - div_price), abs(last.h - div_price),
                                   abs(price - div_price)) <= 0.75 * atr_value)
    micro_break = (last.c < bars[-2].l or shape["direction"] < 0) if direction < 0 and len(bars) >= 2 else (
        last.c > bars[-2].h or shape["direction"] > 0) if direction > 0 and len(bars) >= 2 else False
    checks = {
        "confirmed_price_rsi_divergence": direction != 0,
        "at_divergent_swing_structure": at_divergence_level,
        "micro_structure_or_reversal_close": micro_break,
        "directional_candle_pattern": ("BUY" if direction > 0 else "SELL") in pattern_directions if direction else False,
        "aggregated_h1_not_opposed": htf_not_opposed(direction) if direction else None,
    }
    triggers = ["confirmed_price_rsi_divergence", "at_divergent_swing_structure",
                "micro_structure_or_reversal_close"]
    if htf_available and htf_trend in ("up", "down"):
        triggers.append("aggregated_h1_not_opposed")
    out.append(_skill("S9", "divergence_at_structure", direction, checks, triggers, h1_limits))

    # S20/S23 — false break/liquidity sweep: wick through an extreme, then close back inside.
    bull_sweep = last.l < lo20 and last.c > lo20
    bear_sweep = last.h > hi20 and last.c < hi20
    sweep_dir = 1 if bull_sweep and not bear_sweep else -1 if bear_sweep and not bull_sweep else 0
    dominant_wick = (shape["lower_wick"] >= 0.50 if sweep_dir > 0 else
                     shape["upper_wick"] >= 0.50 if sweep_dir < 0 else False)
    sweep_close = shape["direction"] == sweep_dir and sweep_dir != 0
    checks = {
        "wick_swept_prior_20_bar_extreme": bull_sweep or bear_sweep,
        "closed_back_inside_prior_range": bull_sweep or bear_sweep,
        "sweep_wick_at_least_half_of_range": dominant_wick,
        "close_reversed_from_sweep": sweep_close,
        "aggregated_h1_not_opposed": htf_not_opposed(sweep_dir) if sweep_dir else None,
    }
    triggers = ["wick_swept_prior_20_bar_extreme", "closed_back_inside_prior_range",
                "sweep_wick_at_least_half_of_range", "close_reversed_from_sweep"]
    if htf_available and htf_trend in ("up", "down"):
        triggers.append("aggregated_h1_not_opposed")
    out.append(_skill("S20/S23", "false_break_liquidity_sweep", sweep_dir, checks,
                      triggers, h1_limits + no_volume))

    # S24 — fib pullback of the latest confirmed M15 swing leg.
    pivots = _confirmed_pivots(bars)
    leg = None
    if len(pivots) >= 2:
        end = pivots[-1]
        start = next((p for p in reversed(pivots[:-1]) if p["kind"] != end["kind"]), None)
        if start:
            if start["kind"] == "low" and end["kind"] == "high" and end["price"] > start["price"]:
                leg = {"direction": 1, "low": start["price"], "high": end["price"]}
            elif start["kind"] == "high" and end["kind"] == "low" and start["price"] > end["price"]:
                leg = {"direction": -1, "low": end["price"], "high": start["price"]}
    fib_dir = leg["direction"] if leg else 0
    fib_zone = False
    leg_intact = False
    if leg and fib_dir > 0:
        move = leg["high"] - leg["low"]
        fib_zone = leg["high"] - 0.618 * move <= price <= leg["high"] - 0.5 * move
        leg_intact = last.l > leg["low"]
    elif leg and fib_dir < 0:
        move = leg["high"] - leg["low"]
        fib_zone = leg["low"] + 0.5 * move <= price <= leg["low"] + 0.618 * move
        leg_intact = last.h < leg["high"]
    fib_confirm = (shape["direction"] == fib_dir and close_pos >= 0.60 if fib_dir > 0 else
                   shape["direction"] == fib_dir and close_pos <= 0.40 if fib_dir < 0 else False)
    checks = {
        "m15_trend_agrees_with_swing_leg": bool(fib_dir and local_trend == fib_dir),
        "price_in_50_to_61_8_percent_retracement": fib_zone,
        "closed_candle_confirms_continuation": fib_confirm,
        "aggregated_h1_alignment": htf_agrees(fib_dir) if fib_dir else None,
        "swing_origin_not_invalidated": leg_intact,
    }
    triggers = ["m15_trend_agrees_with_swing_leg", "price_in_50_to_61_8_percent_retracement",
                "closed_candle_confirms_continuation", "swing_origin_not_invalidated"]
    if htf_available and htf_trend in ("up", "down"):
        triggers.append("aggregated_h1_alignment")
    out.append(_skill("S24", "fib_pullback", fib_dir, checks, triggers, h1_limits))

    return out


def candlestick_quality_context(bars, patterns: list[dict], levels: list[dict],
                                higher_tf: dict | None, plans: dict | None,
                                atr_value: float) -> dict:
    """Context for the archive's candle-strength checklist; unknown stays unknown."""
    if not bars:
        return {"available": False}
    last = bars[-1]
    current = _shape(last)
    before = bars[-6:-1]
    if len(before) >= 2:
        delta = before[-1].c - before[0].c
        prior_trend = "up" if delta > 0 else "down" if delta < 0 else "flat"
    else:
        prior_trend = "unavailable"
    prior_bodies = [abs(b.c - b.o) for b in bars[-21:-1]]
    average_body = sum(prior_bodies) / len(prior_bodies) if prior_bodies else None
    body_multiple = current["body"] / average_body if average_body and average_body > 0 else None
    # Near-level is evaluated against the complete signal-candle range, not only its close.
    atr_value = _number(atr_value)
    near_level = False
    if levels and atr_value > 0:
        pad = 0.5 * atr_value
        near_level = any(last.l - pad <= float(x.get("price")) <= last.h + pad
                         for x in levels if isinstance(x.get("price"), (int, float)))
    return {
        "latest_bar_is_closed": True,
        "patterns": patterns or [],
        "prior_five_bar_direction": prior_trend,
        "signal_body_vs_prior_20_bar_average": round(body_multiple, 2) if body_multiple is not None else None,
        "close_position_in_range": round(current["close_position"], 3),
        "at_recent_structure_level": near_level if atr_value > 0 else None,
        "higher_timeframe_context": (higher_tf or {}).get("trend", "unavailable"),
        "rising_tick_volume": "unavailable: volume is not retained in the validated OHLC stream",
        "news_window": "unavailable: no economic calendar is connected",
        "current_scalp_plan_net_rr": {
            side: plan.get("net_rr") for side, plan in (plans or {}).items() if isinstance(plan, dict)
        },
        "archive_candle_rule_note": (
            "Use candle patterns only at structure with close confirmation; reversal patterns need a prior trend. "
            "Volume and news checks are unavailable. The archive's 1:2 swing-trade rule is not silently substituted "
            "for this bot's separately configured scalp plan and cost gate."
        ),
    }
