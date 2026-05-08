from datetime import date
import numpy as np
from server.services.pricing import (
    compute_net_premium, black_scholes_d1_d2, prob_itm,
    CONTRACT_MULTIPLIER, intrinsic_payoff, bs_call, bs_put,
    year_fraction
)
from scipy.stats import norm
import logging

logger = logging.getLogger(__name__)


"""
Sequential Overlay Model — Model A (Disjoint Tranches)

This module implements a disjoint-tranche model for sequential collar and
covered-call overlays.  Each expiration date defines one independent "layer"
(tranche) that covers a fixed number of shares.  The layers do NOT interact:
payoff at any terminal price is the sum of per-layer intrinsic payoffs plus
the net premium collected across all layers.

Key design decisions
--------------------
* Exact legs are the source of truth.  The weighted-average strike / IV / premium
  values stored in each layer dict are convenience summaries used for PDF
  reporting and probability estimation only.
* When call and put contract counts differ at the same expiration, the layer
  uses min(call_contracts, put_contracts) as the matched collar size and
  surfaces a warning — it does NOT silently discard the mismatch.
* Total shares covered across all layers must not exceed total position shares.
  Over-allocation is caught early with a ``ValueError``.
"""


def _fmt_strike(v):
    if float(v) == int(v):
        return f"${int(v):,}"
    return f"${v:,.2f}"


def detect_sequential_collar(legs):
    short_calls = [l for l in legs if l["option_type"] == "call" and l["side"] == "short"]
    long_puts = [l for l in legs if l["option_type"] == "put" and l["side"] == "long"]
    long_calls = [l for l in legs if l["option_type"] == "call" and l["side"] == "long"]
    short_puts = [l for l in legs if l["option_type"] == "put" and l["side"] == "short"]

    if long_calls or short_puts:
        return False

    if len(short_calls) < 2 or len(long_puts) < 2:
        return False

    call_expiries = set(l["expiration"] for l in short_calls)
    put_expiries = set(l["expiration"] for l in long_puts)

    paired_expiries = call_expiries & put_expiries
    if len(paired_expiries) < 2:
        return False

    return True


def parse_layers(legs, shares_total):
    warnings = []
    short_calls = [l for l in legs if l["option_type"] == "call" and l["side"] == "short"]
    long_puts = [l for l in legs if l["option_type"] == "put" and l["side"] == "long"]

    expiries = sorted(set(l["expiration"] for l in short_calls) & set(l["expiration"] for l in long_puts))

    layers = []
    for i, exp in enumerate(expiries):
        calls_at_exp = [l for l in short_calls if l["expiration"] == exp]
        puts_at_exp = [l for l in long_puts if l["expiration"] == exp]

        total_call_contracts = sum(c["contracts"] for c in calls_at_exp)
        total_put_contracts = sum(p["contracts"] for p in puts_at_exp)

        if total_call_contracts != total_put_contracts:
            raise ValueError(
                f"Collar layers require equal call and put contracts at each expiration. "
                f"Layer {i+1} (exp {exp}): {total_call_contracts} call contract(s) vs "
                f"{total_put_contracts} put contract(s). Please adjust so they match."
            )

        layer_contracts = total_call_contracts
        shares_covered = layer_contracts * CONTRACT_MULTIPLIER

        call_prem_weighted = sum(c["premium"] * c["contracts"] for c in calls_at_exp) / total_call_contracts if total_call_contracts else 0
        put_prem_weighted = sum(p["premium"] * p["contracts"] for p in puts_at_exp) / total_put_contracts if total_put_contracts else 0

        call_strike_weighted = sum(c["strike"] * c["contracts"] for c in calls_at_exp) / total_call_contracts if total_call_contracts else 0
        put_strike_weighted = sum(p["strike"] * p["contracts"] for p in puts_at_exp) / total_put_contracts if total_put_contracts else 0

        call_iv_weighted = sum(c.get("iv", 0.30) * c["contracts"] for c in calls_at_exp) / total_call_contracts if total_call_contracts else 0.30
        put_iv_weighted = sum(p.get("iv", 0.30) * p["contracts"] for p in puts_at_exp) / total_put_contracts if total_put_contracts else 0.30

        net_prem_per_share = call_prem_weighted - put_prem_weighted

        assert shares_covered > 0, f"Layer {i+1}: shares_covered must be positive, got {shares_covered}"

        layers.append({
            "layer_num": i + 1,
            "tranche_num": i + 1,
            "expiration": exp,
            "shares_covered": shares_covered,
            "put_strike": round(put_strike_weighted, 2),
            "call_strike": round(call_strike_weighted, 2),
            "put_premium_per_share": put_prem_weighted,
            "call_premium_per_share": call_prem_weighted,
            "net_premium_per_share": net_prem_per_share,
            "net_premium": net_prem_per_share * shares_covered,
            "put_iv": put_iv_weighted,
            "call_iv": call_iv_weighted,
            "put_contracts": total_put_contracts,
            "call_contracts": total_call_contracts,
            "call_legs": calls_at_exp,
            "put_legs": puts_at_exp,
        })

    total_covered = sum(l["shares_covered"] for l in layers)
    if total_covered > shares_total:
        raise ValueError(
            f"Over-allocated: total covered shares ({int(total_covered):,}) "
            f"exceeds total position shares ({int(shares_total):,})"
        )

    return layers, warnings


def enrich_collar_layers_prob(layers, S, r, q):
    from datetime import date as _date
    for layer in layers:
        exp_date = _date.fromisoformat(layer["expiration"]) if isinstance(layer["expiration"], str) else layer["expiration"]
        T_layer = max((exp_date - _date.today()).days / 365.0, 0.0)
        layer["put_prob_itm"] = prob_itm(S, layer["put_strike"], r, q, layer["put_iv"], T_layer, "put")
        layer["call_prob_itm"] = prob_itm(S, layer["call_strike"], r, q, layer["call_iv"], T_layer, "call")


def validate_sequential(layers, total_shares, total_net_premium):
    errors = []

    if not layers:
        errors.append("No layers parsed from legs")
        return errors

    for layer in layers:
        lbl = layer.get('tranche_num', layer.get('layer_num'))
        if layer["put_strike"] <= 0 or layer["call_strike"] <= 0:
            errors.append(f"Layer {lbl}: invalid strikes")
        if layer["shares_covered"] <= 0:
            errors.append(f"Layer {lbl}: no shares covered")

    total_covered = sum(l["shares_covered"] for l in layers)
    if total_covered > total_shares:
        errors.append(f"Total covered shares ({total_covered:,}) exceeds total shares ({total_shares:,})")

    sum_layer_prem = sum(l["net_premium"] for l in layers)
    if abs(sum_layer_prem - total_net_premium) > 1.0:
        errors.append(f"Net premium mismatch: layer sum {sum_layer_prem:.2f} vs computed {total_net_premium:.2f}")

    return errors


def compute_program_metrics(layers, total_shares, S):
    total_net_premium = sum(l["net_premium"] for l in layers)
    total_covered = sum(l["shares_covered"] for l in layers)
    coverage_ratio = total_covered / total_shares if total_shares > 0 else 0

    expirations = sorted(l["expiration"] for l in layers)
    put_strikes = [l["put_strike"] for l in layers]
    call_strikes = [l["call_strike"] for l in layers]

    return {
        "total_net_premium": total_net_premium,
        "num_layers": len(layers),
        "num_tranches": len(layers),
        "coverage_ratio": coverage_ratio,
        "earliest_expiration": expirations[0],
        "latest_expiration": expirations[-1],
        "lowest_floor": min(put_strikes),
        "highest_floor": max(put_strikes),
        "lowest_cap": min(call_strikes),
        "highest_cap": max(call_strikes),
    }


def compute_coverage_rolloff(layers, total_shares):
    expirations = sorted(set(l["expiration"] for l in layers))
    rows = []
    cumulative_premium = 0.0

    for exp in expirations:
        shares_expiring = sum(l["shares_covered"] for l in layers if l["expiration"] == exp)
        layer_premium = sum(l["net_premium"] for l in layers if l["expiration"] == exp)
        cumulative_premium += layer_premium
        remaining_layers = [l for l in layers if l["expiration"] > exp]
        shares_hedged_after = sum(l["shares_covered"] for l in remaining_layers)
        shares_unhedged_after = total_shares - shares_hedged_after
        pct_protected_after = shares_hedged_after / total_shares if total_shares > 0 else 0

        if remaining_layers:
            active_floor_min = min(l["put_strike"] for l in remaining_layers)
            active_floor_max = max(l["put_strike"] for l in remaining_layers)
            active_cap_min = min(l["call_strike"] for l in remaining_layers)
            active_cap_max = max(l["call_strike"] for l in remaining_layers)
            floor_range = f"{_fmt_strike(active_floor_min)} – {_fmt_strike(active_floor_max)}" if active_floor_min != active_floor_max else _fmt_strike(active_floor_min)
            cap_range = f"{_fmt_strike(active_cap_min)} – {_fmt_strike(active_cap_max)}" if active_cap_min != active_cap_max else _fmt_strike(active_cap_min)
        else:
            floor_range = "None"
            cap_range = "None"

        rows.append({
            "expiration": exp,
            "shares_expiring": shares_expiring,
            "layer_premium": layer_premium,
            "cumulative_premium": cumulative_premium,
            "shares_hedged_after": shares_hedged_after,
            "shares_unhedged_after": shares_unhedged_after,
            "pct_protected_after": pct_protected_after,
            "active_floor_range": floor_range,
            "active_cap_range": cap_range,
        })

    return rows


def _layer_intrinsic_payoff(ST, layer):
    call_legs = layer.get("call_legs")
    put_legs = layer.get("put_legs")
    if call_legs and put_legs:
        total = 0.0
        for leg in call_legs:
            total += intrinsic_payoff(ST, leg["strike"], "call", "short", leg["contracts"] * CONTRACT_MULTIPLIER)
        for leg in put_legs:
            total += intrinsic_payoff(ST, leg["strike"], "put", "long", leg["contracts"] * CONTRACT_MULTIPLIER)
        return total
    call_payoff = intrinsic_payoff(ST, layer["call_strike"], "call", "short", layer["shares_covered"])
    put_payoff = intrinsic_payoff(ST, layer["put_strike"], "put", "long", layer["shares_covered"])
    return call_payoff + put_payoff


def _layer_bs_mtm(ST, layer, r, q, T_remaining):
    call_legs = layer.get("call_legs")
    put_legs = layer.get("put_legs")
    if call_legs and put_legs:
        total = 0.0
        for leg in call_legs:
            shares = leg["contracts"] * CONTRACT_MULTIPLIER
            cv = bs_call(ST, leg["strike"], r, q, leg.get("iv", 0.30), T_remaining)
            total += -cv * shares
        for leg in put_legs:
            shares = leg["contracts"] * CONTRACT_MULTIPLIER
            pv = bs_put(ST, leg["strike"], r, q, leg.get("iv", 0.30), T_remaining)
            total += pv * shares
        return total
    shares = layer["shares_covered"]
    call_val = bs_call(ST, layer["call_strike"], r, q, layer["call_iv"], T_remaining)
    put_val = bs_put(ST, layer["put_strike"], r, q, layer["put_iv"], T_remaining)
    return (-call_val + put_val) * shares


def _call_layer_bs_mtm(ST, layer, r, q, T_remaining):
    call_legs = layer.get("call_legs")
    if call_legs:
        total = 0.0
        for leg in call_legs:
            shares = leg["contracts"] * CONTRACT_MULTIPLIER
            cv = bs_call(ST, leg["strike"], r, q, leg.get("iv", 0.30), T_remaining)
            total += -cv * shares
        return total
    shares = layer["shares_covered"]
    call_val = bs_call(ST, layer["call_strike"], r, q, layer["call_iv"], T_remaining)
    return -call_val * shares


def _clean_price(v):
    r = round(v, 2)
    if r == int(r):
        return float(int(r))
    return r


def _compute_horizon_options_value(st, layers, horizon_exp, r, q):
    today = date.today()
    horizon_date = date.fromisoformat(horizon_exp) if isinstance(horizon_exp, str) else horizon_exp

    expired_payoff = 0.0
    live_mtm = 0.0
    for l in layers:
        l_exp = date.fromisoformat(l["expiration"]) if isinstance(l["expiration"], str) else l["expiration"]
        if l_exp <= horizon_date:
            expired_payoff += _layer_intrinsic_payoff(st, l)
        else:
            T_remaining = max((l_exp - horizon_date).days / 365.0, 0.0)
            live_mtm += _layer_bs_mtm(st, l, r, q, T_remaining)

    return expired_payoff, live_mtm


def _compute_call_horizon_options_value(st, layers, horizon_exp, r, q):
    today = date.today()
    horizon_date = date.fromisoformat(horizon_exp) if isinstance(horizon_exp, str) else horizon_exp

    expired_payoff = 0.0
    live_mtm = 0.0
    for l in layers:
        l_exp = date.fromisoformat(l["expiration"]) if isinstance(l["expiration"], str) else l["expiration"]
        if l_exp <= horizon_date:
            expired_payoff += _call_layer_intrinsic_payoff(st, l)
        else:
            T_remaining = max((l_exp - horizon_date).days / 365.0, 0.0)
            live_mtm += _call_layer_bs_mtm(st, l, r, q, T_remaining)

    return expired_payoff, live_mtm


def compute_horizon_scenario(S, layers, total_shares, total_net_premium, cost_basis, horizon_exp, r=0.04, q=0.0):
    basis = cost_basis if cost_basis is not None else S
    horizon_layers = [l for l in layers if l["expiration"] == horizon_exp]

    all_strikes = set()
    for l in horizon_layers:
        all_strikes.add(round(l["put_strike"], 2))
        all_strikes.add(round(l["call_strike"], 2))

    strikes = sorted(all_strikes)
    strike_set = set(strikes)

    lo = max(min(min(strikes) - S * 0.05, S * 0.95), S * 0.50) if strikes else S * 0.80
    hi = min(max(max(strikes) + S * 0.05, S * 1.05), S * 1.50) if strikes else S * 1.20
    lo = max(lo, 0.01)

    prices = set()
    prices.add(_clean_price(S))
    prices.add(_clean_price(lo))
    prices.add(_clean_price(hi))
    for k in strikes:
        prices.add(k)
        step = max((hi - lo) * 0.08, S * 0.025)
        past_below = _clean_price(k - step)
        past_above = _clean_price(k + step)
        if past_below > 0 and past_below not in strike_set:
            prices.add(past_below)
        if past_above not in strike_set:
            prices.add(past_above)

    while len(prices) < 7:
        span = hi - lo
        mid = _clean_price(lo + span * len(prices) / 10)
        prices.add(mid)

    scenario_prices = sorted(prices)

    rows = []
    for st in scenario_prices:
        pct = (st - S) / S if S > 0 else 0
        stock_pnl = (st - basis) * total_shares

        expired_payoff, live_mtm = _compute_horizon_options_value(st, layers, horizon_exp, r, q)
        options_value = expired_payoff + live_mtm
        total_pnl = stock_pnl + total_net_premium + options_value

        rows.append({
            "price": st,
            "pct_change": pct,
            "stock_pnl": stock_pnl,
            "premium_received": total_net_premium,
            "options_payoff": expired_payoff,
            "live_option_mtm": live_mtm,
            "total_pnl": total_pnl,
            "at_strike": st in strike_set,
        })

    return rows


def compute_horizon_grid(S, layers, total_shares, total_net_premium, cost_basis, horizon_exp, r=0.04, q=0.0, grid_range_pct=0.30, grid_step_pct=0.01):
    basis = cost_basis if cost_basis is not None else S

    low = max(S * (1 - grid_range_pct), 0.01)
    high = S * (1 + grid_range_pct)
    step = S * grid_step_pct
    grid = []
    st = low
    while st <= high + 0.001:
        stock_pnl = (st - basis) * total_shares

        expired_payoff, live_mtm = _compute_horizon_options_value(st, layers, horizon_exp, r, q)
        options_value = expired_payoff + live_mtm
        total_pnl = stock_pnl + total_net_premium + options_value

        grid.append({
            "price": round(st, 2),
            "underlying_pnl": stock_pnl,
            "combined_pnl": total_pnl,
        })
        st += step

    return grid


def compute_path_summary(layers, total_shares):
    expirations = sorted(set(l["expiration"] for l in layers))
    if not expirations:
        return []

    t1 = expirations[0]
    t1_layers = [l for l in layers if l["expiration"] == t1]
    remaining_layers = [l for l in layers if l["expiration"] > t1]

    layer1_shares = sum(l["shares_covered"] for l in t1_layers)
    layer2_shares = sum(l["shares_covered"] for l in remaining_layers)

    for l in t1_layers:
        expected = l.get("call_contracts", l.get("put_contracts", 0)) * CONTRACT_MULTIPLIER
        if expected > 0 and l["shares_covered"] != expected:
            lbl = l.get('tranche_num', l.get('layer_num'))
            raise ValueError(
                f"Layer {lbl}: shares_covered={l['shares_covered']} "
                f"!= contracts×100={expected}"
            )

    assert 0 <= layer1_shares <= total_shares, (
        f"layer1_shares={layer1_shares} out of range [0, {total_shares}]"
    )

    min_put = min(l["put_strike"] for l in t1_layers)
    max_call = max(l["call_strike"] for l in t1_layers)

    remaining_hedge_range = "None"
    if remaining_layers:
        fl = min(l["put_strike"] for l in remaining_layers)
        cp = max(l["call_strike"] for l in remaining_layers)
        remaining_hedge_range = f"{_fmt_strike(fl)} – {_fmt_strike(cp)}"

    shares_remaining_exercise = total_shares - layer1_shares
    hedged_exercise = min(shares_remaining_exercise, layer2_shares)
    unhedged_exercise = shares_remaining_exercise - hedged_exercise

    shares_remaining_neutral = total_shares
    hedged_neutral = layer2_shares
    unhedged_neutral = total_shares - layer2_shares

    rows = [
        {
            "zone": f"Below {_fmt_strike(min_put)}",
            "outcome": "Put exercised on covered shares",
            "shares_remaining": shares_remaining_exercise,
            "shares_hedged": hedged_exercise,
            "shares_unhedged": unhedged_exercise,
            "hedge_range": remaining_hedge_range,
        },
        {
            "zone": f"{_fmt_strike(min_put)} – {_fmt_strike(max_call)}",
            "outcome": "Options expire worthless; shares retained",
            "shares_remaining": shares_remaining_neutral,
            "shares_hedged": hedged_neutral,
            "shares_unhedged": unhedged_neutral,
            "hedge_range": remaining_hedge_range,
        },
        {
            "zone": f"Above {_fmt_strike(max_call)}",
            "outcome": "Call assigned on covered shares",
            "shares_remaining": shares_remaining_exercise,
            "shares_hedged": hedged_exercise,
            "shares_unhedged": unhedged_exercise,
            "hedge_range": remaining_hedge_range,
        },
    ]

    for row in rows:
        zone_label = row["zone"]
        if "Below" in zone_label or "Above" in zone_label:
            expected_remaining = total_shares - layer1_shares
        else:
            expected_remaining = total_shares
        if row["shares_remaining"] != expected_remaining:
            raise ValueError(
                f"Path Summary validation failed: zone '{zone_label}' "
                f"shares_remaining={row['shares_remaining']} != expected={expected_remaining}"
            )

    return rows


def compute_horizon_probabilities(S, layers, r, q, horizon_exp):
    horizon_layers = [l for l in layers if l["expiration"] == horizon_exp]
    if not horizon_layers:
        return []

    today = date.today()
    exp_date = date.fromisoformat(horizon_exp) if isinstance(horizon_exp, str) else horizon_exp
    T_days = (exp_date - today).days
    T = max(T_days / 365.0, 0.0)

    if T <= 0:
        return []

    all_strikes = set()
    ivs_all = []
    for l in horizon_layers:
        all_strikes.add(l["put_strike"])
        all_strikes.add(l["call_strike"])
        ivs_all.append(l["put_iv"])
        ivs_all.append(l["call_iv"])

    ref_iv = sum(ivs_all) / len(ivs_all) if ivs_all else 0.30
    if ref_iv <= 0:
        ref_iv = 0.30

    strikes = sorted(all_strikes)
    if len(strikes) > 5:
        strikes = [strikes[0], strikes[len(strikes)//2], strikes[-1]]

    def _safe_d2(S_, K_, r_, q_, sigma_, T_):
        d1d2 = black_scholes_d1_d2(S_, K_, r_, q_, sigma_, T_)
        if d1d2[0] is None:
            fwd = S_ * np.exp((r_ - q_) * T_) if T_ > 0 else S_
            return 0.0 if abs(fwd - K_) < 1e-12 else (1e6 if fwd > K_ else -1e6)
        return d1d2[1]

    if len(strikes) == 1:
        K = strikes[0]
        d2 = _safe_d2(S, K, r, q, ref_iv, T)
        prob_below = float(norm.cdf(-d2))
        prob_above = float(norm.cdf(d2))

        zones = [
            {"zone": f"Below {_fmt_strike(K)}", "probability": prob_below},
            {"zone": f"At or Above {_fmt_strike(K)}", "probability": prob_above},
        ]
    else:
        d2_low = _safe_d2(S, strikes[0], r, q, ref_iv, T)
        prob_below = float(norm.cdf(-d2_low))

        d2_high = _safe_d2(S, strikes[-1], r, q, ref_iv, T)
        prob_above = float(norm.cdf(d2_high))

        between_parts = []
        for i in range(len(strikes) - 1):
            d2_lo = _safe_d2(S, strikes[i], r, q, ref_iv, T)
            d2_hi = _safe_d2(S, strikes[i+1], r, q, ref_iv, T)
            between_parts.append(float(norm.cdf(d2_lo) - norm.cdf(d2_hi)))

        zones = []
        zones.append({"zone": f"Below {_fmt_strike(strikes[0])}", "probability": prob_below})
        for i in range(len(strikes) - 1):
            zones.append({
                "zone": f"{_fmt_strike(strikes[i])} – {_fmt_strike(strikes[i+1])}",
                "probability": between_parts[i],
            })
        zones.append({"zone": f"Above {_fmt_strike(strikes[-1])}", "probability": prob_above})

    displayed_total = sum(z["probability"] for z in zones)
    drift = abs(displayed_total - 1.0)
    if drift > 0.001:
        logger.error(f"Horizon probability zones sum to {displayed_total:.10f} — drift {drift:.6f} exceeds structural tolerance")
    elif drift > 1e-12:
        logger.debug(f"Horizon probability zones floating-point drift: {drift:.2e}")

    for z in zones:
        z["probability"] = round(z["probability"], 4)

    return zones


def detect_sequential_covered_call(legs):
    short_calls = [l for l in legs if l["option_type"] == "call" and l["side"] == "short"]
    long_calls = [l for l in legs if l["option_type"] == "call" and l["side"] == "long"]
    long_puts = [l for l in legs if l["option_type"] == "put" and l["side"] == "long"]
    short_puts = [l for l in legs if l["option_type"] == "put" and l["side"] == "short"]

    if long_calls or long_puts or short_puts:
        return False
    if len(short_calls) < 2:
        return False

    call_expiries = set(l["expiration"] for l in short_calls)
    return len(call_expiries) >= 2


def parse_call_layers(legs, shares_total):
    short_calls = [l for l in legs if l["option_type"] == "call" and l["side"] == "short"]
    expiries = sorted(set(l["expiration"] for l in short_calls))

    layers = []
    for i, exp in enumerate(expiries):
        calls_at_exp = [l for l in short_calls if l["expiration"] == exp]
        total_contracts = sum(c["contracts"] for c in calls_at_exp)
        shares_covered = total_contracts * CONTRACT_MULTIPLIER

        prem_weighted = sum(c["premium"] * c["contracts"] for c in calls_at_exp) / total_contracts if total_contracts else 0
        strike_weighted = sum(c["strike"] * c["contracts"] for c in calls_at_exp) / total_contracts if total_contracts else 0
        iv_weighted = sum(c.get("iv", 0.30) * c["contracts"] for c in calls_at_exp) / total_contracts if total_contracts else 0.30

        layers.append({
            "layer_num": i + 1,
            "expiration": exp,
            "shares_covered": shares_covered,
            "call_strike": round(strike_weighted, 2),
            "call_premium_per_share": prem_weighted,
            "net_premium_per_share": prem_weighted,
            "net_premium": prem_weighted * shares_covered,
            "call_iv": iv_weighted,
            "call_contracts": total_contracts,
            "call_legs": calls_at_exp,
        })

    total_covered = sum(l["shares_covered"] for l in layers)
    if total_covered > shares_total:
        raise ValueError(
            f"Over-allocated: total covered shares ({int(total_covered):,}) "
            f"exceeds total position shares ({int(shares_total):,})"
        )

    return layers


def compute_call_program_metrics(layers, total_shares, S):
    total_net_premium = sum(l["net_premium"] for l in layers)
    total_covered = sum(l["shares_covered"] for l in layers)
    coverage_ratio = total_covered / total_shares if total_shares > 0 else 0

    expirations = sorted(l["expiration"] for l in layers)
    call_strikes = [l["call_strike"] for l in layers]

    return {
        "total_net_premium": total_net_premium,
        "num_layers": len(layers),
        "coverage_ratio": coverage_ratio,
        "earliest_expiration": expirations[0],
        "latest_expiration": expirations[-1],
        "lowest_cap": min(call_strikes),
        "highest_cap": max(call_strikes),
    }


def compute_income_rolloff(layers, total_shares):
    expirations = sorted(set(l["expiration"] for l in layers))
    rows = []
    cumulative_premium = 0.0

    for exp in expirations:
        shares_expiring = sum(l["shares_covered"] for l in layers if l["expiration"] == exp)
        premium_at_horizon = sum(l["net_premium"] for l in layers if l["expiration"] == exp)
        cumulative_premium += premium_at_horizon
        remaining_layers = [l for l in layers if l["expiration"] > exp]
        shares_covered_after = sum(l["shares_covered"] for l in remaining_layers)
        shares_uncovered_after = total_shares - shares_covered_after
        premium_remaining = sum(l["net_premium"] for l in remaining_layers)
        pct_covered_after = shares_covered_after / total_shares if total_shares > 0 else 0

        if remaining_layers:
            active_cap_min = min(l["call_strike"] for l in remaining_layers)
            active_cap_max = max(l["call_strike"] for l in remaining_layers)
            cap_range = f"{_fmt_strike(active_cap_min)} - {_fmt_strike(active_cap_max)}" if active_cap_min != active_cap_max else _fmt_strike(active_cap_min)
        else:
            cap_range = "None"

        rows.append({
            "expiration": exp,
            "shares_expiring": shares_expiring,
            "premium_at_horizon": premium_at_horizon,
            "cumulative_premium": cumulative_premium,
            "shares_covered_after": shares_covered_after,
            "shares_uncovered_after": shares_uncovered_after,
            "pct_covered_after": pct_covered_after,
            "premium_remaining": premium_remaining,
            "active_cap_range": cap_range,
        })

    return rows


def _call_layer_intrinsic_payoff(ST, layer):
    call_legs = layer.get("call_legs")
    if call_legs:
        total = 0.0
        for leg in call_legs:
            total += intrinsic_payoff(ST, leg["strike"], "call", "short", leg["contracts"] * CONTRACT_MULTIPLIER)
        return total
    return intrinsic_payoff(ST, layer["call_strike"], "call", "short", layer["shares_covered"])


def compute_call_horizon_scenario(S, layers, total_shares, total_net_premium, cost_basis, horizon_exp, r=0.04, q=0.0):
    basis = cost_basis if cost_basis is not None else S
    horizon_layers = [l for l in layers if l["expiration"] == horizon_exp]

    all_strikes = set()
    for l in horizon_layers:
        all_strikes.add(round(l["call_strike"], 2))

    strikes = sorted(all_strikes)
    strike_set = set(strikes)

    lo = max(min(min(strikes) - S * 0.05, S * 0.95), S * 0.50) if strikes else S * 0.80
    hi = min(max(max(strikes) + S * 0.05, S * 1.05), S * 1.50) if strikes else S * 1.20
    lo = max(lo, 0.01)

    prices = set()
    prices.add(_clean_price(S))
    prices.add(_clean_price(lo))
    prices.add(_clean_price(hi))
    for k in strikes:
        prices.add(k)
        step = max((hi - lo) * 0.08, S * 0.025)
        past_below = _clean_price(k - step)
        past_above = _clean_price(k + step)
        if past_below > 0 and past_below not in strike_set:
            prices.add(past_below)
        if past_above not in strike_set:
            prices.add(past_above)

    while len(prices) < 7:
        span = hi - lo
        mid = _clean_price(lo + span * len(prices) / 10)
        prices.add(mid)

    scenario_prices = sorted(prices)

    rows = []
    for st in scenario_prices:
        pct = (st - S) / S if S > 0 else 0
        stock_pnl = (st - basis) * total_shares

        expired_payoff, live_mtm = _compute_call_horizon_options_value(st, layers, horizon_exp, r, q)
        options_value = expired_payoff + live_mtm
        total_pnl = stock_pnl + total_net_premium + options_value

        rows.append({
            "price": st,
            "pct_change": pct,
            "stock_pnl": stock_pnl,
            "premium_received": total_net_premium,
            "options_payoff": expired_payoff,
            "live_option_mtm": live_mtm,
            "total_pnl": total_pnl,
            "at_strike": st in strike_set,
        })

    return rows


def compute_call_horizon_grid(S, layers, total_shares, total_net_premium, cost_basis, horizon_exp, r=0.04, q=0.0, grid_range_pct=0.30, grid_step_pct=0.01):
    basis = cost_basis if cost_basis is not None else S

    low = max(S * (1 - grid_range_pct), 0.01)
    high = S * (1 + grid_range_pct)
    step = S * grid_step_pct
    grid = []
    st = low
    while st <= high + 0.001:
        stock_pnl = (st - basis) * total_shares

        expired_payoff, live_mtm = _compute_call_horizon_options_value(st, layers, horizon_exp, r, q)
        options_value = expired_payoff + live_mtm
        total_pnl = stock_pnl + total_net_premium + options_value

        grid.append({
            "price": round(st, 2),
            "underlying_pnl": stock_pnl,
            "combined_pnl": total_pnl,
        })
        st += step

    return grid


def compute_call_path_summary(layers, total_shares):
    expirations = sorted(set(l["expiration"] for l in layers))
    if not expirations:
        return []

    t1 = expirations[0]
    t1_layers = [l for l in layers if l["expiration"] == t1]
    remaining_layers = [l for l in layers if l["expiration"] > t1]

    layer1_shares = sum(l["shares_covered"] for l in t1_layers)
    layer2_shares = sum(l["shares_covered"] for l in remaining_layers)

    max_call = max(l["call_strike"] for l in t1_layers)

    remaining_cap_range = "None"
    if remaining_layers:
        cp_min = min(l["call_strike"] for l in remaining_layers)
        cp_max = max(l["call_strike"] for l in remaining_layers)
        remaining_cap_range = f"{_fmt_strike(cp_min)} - {_fmt_strike(cp_max)}" if cp_min != cp_max else _fmt_strike(cp_min)

    shares_remaining_assigned = total_shares - layer1_shares
    covered_after_assigned = min(shares_remaining_assigned, layer2_shares)
    uncovered_after_assigned = shares_remaining_assigned - covered_after_assigned

    shares_remaining_otm = total_shares
    covered_otm = layer2_shares
    uncovered_otm = total_shares - layer2_shares

    rows = [
        {
            "zone": f"Below {_fmt_strike(max_call)}",
            "outcome": "Calls expire worthless; premium retained",
            "shares_remaining": shares_remaining_otm,
            "shares_covered": covered_otm,
            "shares_uncovered": uncovered_otm,
            "cap_range": remaining_cap_range,
        },
        {
            "zone": f"Above {_fmt_strike(max_call)}",
            "outcome": "Call assigned; shares called away",
            "shares_remaining": shares_remaining_assigned,
            "shares_covered": covered_after_assigned,
            "shares_uncovered": uncovered_after_assigned,
            "cap_range": remaining_cap_range,
        },
    ]

    return rows


def compute_call_horizon_probabilities(S, layers, r, q, horizon_exp):
    horizon_layers = [l for l in layers if l["expiration"] == horizon_exp]
    if not horizon_layers:
        return []

    today = date.today()
    exp_date = date.fromisoformat(horizon_exp) if isinstance(horizon_exp, str) else horizon_exp
    T_days = (exp_date - today).days
    T = max(T_days / 365.0, 0.0)

    if T <= 0:
        return []

    all_strikes = set()
    ivs_all = []
    for l in horizon_layers:
        all_strikes.add(l["call_strike"])
        ivs_all.append(l["call_iv"])

    ref_iv = sum(ivs_all) / len(ivs_all) if ivs_all else 0.30
    if ref_iv <= 0:
        ref_iv = 0.30

    strikes = sorted(all_strikes)

    def _safe_d2(S_, K_, r_, q_, sigma_, T_):
        d1d2 = black_scholes_d1_d2(S_, K_, r_, q_, sigma_, T_)
        if d1d2[0] is None:
            fwd = S_ * np.exp((r_ - q_) * T_) if T_ > 0 else S_
            return 0.0 if abs(fwd - K_) < 1e-12 else (1e6 if fwd > K_ else -1e6)
        return d1d2[1]

    if len(strikes) == 1:
        K = strikes[0]
        d2 = _safe_d2(S, K, r, q, ref_iv, T)
        prob_below = float(norm.cdf(-d2))
        prob_above = float(norm.cdf(d2))

        zones = [
            {"zone": f"Below {_fmt_strike(K)}", "probability": prob_below},
            {"zone": f"At or Above {_fmt_strike(K)}", "probability": prob_above},
        ]
    else:
        d2_low = _safe_d2(S, strikes[0], r, q, ref_iv, T)
        prob_below = float(norm.cdf(-d2_low))

        d2_high = _safe_d2(S, strikes[-1], r, q, ref_iv, T)
        prob_above = float(norm.cdf(d2_high))

        between_parts = []
        for i in range(len(strikes) - 1):
            d2_lo = _safe_d2(S, strikes[i], r, q, ref_iv, T)
            d2_hi = _safe_d2(S, strikes[i+1], r, q, ref_iv, T)
            between_parts.append(float(norm.cdf(d2_lo) - norm.cdf(d2_hi)))

        zones = []
        zones.append({"zone": f"Below {_fmt_strike(strikes[0])}", "probability": prob_below})
        for i in range(len(strikes) - 1):
            zones.append({
                "zone": f"{_fmt_strike(strikes[i])} - {_fmt_strike(strikes[i+1])}",
                "probability": between_parts[i],
            })
        zones.append({"zone": f"Above {_fmt_strike(strikes[-1])}", "probability": prob_above})

    displayed_total = sum(z["probability"] for z in zones)
    drift = abs(displayed_total - 1.0)
    if drift > 0.001:
        logger.error(f"Call horizon probability zones sum to {displayed_total:.10f} — drift {drift:.6f} exceeds structural tolerance")
    elif drift > 1e-12:
        logger.debug(f"Call horizon probability zones floating-point drift: {drift:.2e}")

    for z in zones:
        z["probability"] = round(z["probability"], 4)

    return zones
