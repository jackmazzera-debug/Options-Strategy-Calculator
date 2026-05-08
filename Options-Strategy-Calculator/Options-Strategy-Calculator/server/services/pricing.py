import numpy as np
from scipy.stats import norm
from datetime import date, datetime
from typing import Optional
import logging

logger = logging.getLogger(__name__)

CONTRACT_MULTIPLIER = 100


def year_fraction(d1: date, d2: date) -> float:
    delta = (d2 - d1).days
    if delta <= 0:
        return 0.0
    return delta / 365.0


def black_scholes_d1_d2(S: float, K: float, r: float, q: float, sigma: float,
                        T: float):
    if T <= 0 or sigma <= 0:
        return None, None
    d1 = (np.log(S / K) + (r - q + 0.5 * sigma**2) * T) / (sigma * np.sqrt(T))
    d2 = d1 - sigma * np.sqrt(T)
    return float(d1), float(d2)


def _call_intrinsic(S, K):
    return max(S - K, 0.0)


def _put_intrinsic(S, K):
    return max(K - S, 0.0)


def bs_call(S, K, r, q, sigma, T):
    if T <= 0:
        return _call_intrinsic(S, K)
    if sigma <= 0:
        fwd = S * np.exp((r - q) * T)
        return max(fwd - K, 0.0) * np.exp(-r * T)
    d1, d2 = black_scholes_d1_d2(S, K, r, q, sigma, T)
    return float(S * np.exp(-q * T) * norm.cdf(d1) -
                 K * np.exp(-r * T) * norm.cdf(d2))


def bs_put(S, K, r, q, sigma, T):
    if T <= 0:
        return _put_intrinsic(S, K)
    if sigma <= 0:
        fwd = S * np.exp((r - q) * T)
        return max(K - fwd, 0.0) * np.exp(-r * T)
    d1, d2 = black_scholes_d1_d2(S, K, r, q, sigma, T)
    return float(K * np.exp(-r * T) * norm.cdf(-d2) -
                 S * np.exp(-q * T) * norm.cdf(-d1))


def greeks(S, K, r, q, sigma, T, option_type):
    if T <= 0 or sigma <= 0:
        if option_type == "call":
            delta = 1.0 if S > K else (0.5 if S == K else 0.0)
        else:
            delta = -1.0 if S < K else (-0.5 if S == K else 0.0)
        return {
            "delta": delta,
            "gamma": 0.0,
            "vega": 0.0,
            "theta_annual": 0.0,
            "theta_daily": 0.0,
        }

    d1, d2 = black_scholes_d1_d2(S, K, r, q, sigma, T)
    sqrt_T = np.sqrt(T)
    eq = np.exp(-q * T)
    er = np.exp(-r * T)
    phi_d1 = norm.pdf(d1)

    if option_type == "call":
        delta = eq * norm.cdf(d1)
        theta = (-(S * eq * phi_d1 * sigma) / (2 * sqrt_T) -
                 r * K * er * norm.cdf(d2) + q * S * eq * norm.cdf(d1))
    else:
        delta = eq * (norm.cdf(d1) - 1)
        theta = (-(S * eq * phi_d1 * sigma) / (2 * sqrt_T) +
                 r * K * er * norm.cdf(-d2) - q * S * eq * norm.cdf(-d1))

    gamma = eq * phi_d1 / (S * sigma * sqrt_T)
    vega = S * eq * phi_d1 * sqrt_T / 100.0

    return {
        "delta": float(delta),
        "gamma": float(gamma),
        "vega": float(vega),
        "theta_annual": float(theta),
        "theta_daily": float(theta / 365.0),
    }


def implied_vol(S,
                K,
                r,
                q,
                T,
                market_price,
                option_type,
                tol=1e-6,
                max_iter=100):
    if market_price <= 0 or T <= 0 or S <= 0 or K <= 0:
        return None
    intrinsic = max(S * np.exp(-q * T) -
                    K * np.exp(-r * T), 0) if option_type == "call" else max(
                        K * np.exp(-r * T) - S * np.exp(-q * T), 0)
    if market_price < intrinsic - 0.01:
        return None
    lo, hi = 0.001, 5.0
    price_fn = bs_call if option_type == "call" else bs_put
    for _ in range(max_iter):
        mid = (lo + hi) / 2.0
        p = price_fn(S, K, r, q, mid, T)
        if abs(p - market_price) < tol:
            return float(mid)
        if p > market_price:
            hi = mid
        else:
            lo = mid
        if hi - lo < tol:
            break
    result = (lo + hi) / 2.0
    if result <= 0.002 or result >= 4.99:
        return None
    return float(result)


def prob_itm(S, K, r, q, sigma, T, option_type):
    if T <= 0:
        if option_type == "call":
            return 1.0 if S > K else 0.0
        else:
            return 1.0 if S < K else 0.0
    if sigma <= 0:
        fwd = S * np.exp((r - q) * T)
        if option_type == "call":
            return 1.0 if fwd > K else 0.0
        else:
            return 1.0 if fwd < K else 0.0
    d1, d2 = black_scholes_d1_d2(S, K, r, q, sigma, T)
    if option_type == "call":
        return float(norm.cdf(d2))
    else:
        return float(norm.cdf(-d2))


def intrinsic_payoff(ST, K, option_type, side, shares_covered):
    if option_type == "call":
        raw = max(ST - K, 0)
    else:
        raw = max(K - ST, 0)
    sign = 1 if side == "long" else -1
    return sign * raw * shares_covered


def leg_intrinsic_payoff(ST, leg):
    shares_covered = leg["contracts"] * CONTRACT_MULTIPLIER
    return intrinsic_payoff(ST, leg["strike"], leg["option_type"], leg["side"],
                            shares_covered)


def compute_options_payoff(ST, legs):
    total = 0.0
    for leg in legs:
        total += leg_intrinsic_payoff(ST, leg)
    return total


def compute_net_premium(legs):
    total = 0.0
    for leg in legs:
        sign = 1 if leg["side"] == "long" else -1
        shares_covered = leg["contracts"] * CONTRACT_MULTIPLIER
        total += (-sign) * shares_covered * leg["premium"]
    return total


def compute_terminal_pnl(ST, S, shares, cost_basis, legs):
    basis = cost_basis if cost_basis is not None else S
    net_premium = compute_net_premium(legs)
    options_payoff = compute_options_payoff(ST, legs)
    strategy_pnl = net_premium + options_payoff
    stock_pnl = (ST - basis) * shares
    return stock_pnl + strategy_pnl


def compute_terminal_value(ST, shares, legs, net_premium):
    options_payoff = compute_options_payoff(ST, legs)
    return ST * shares + net_premium + options_payoff


def get_relevant_price_points(S, legs):
    strikes = sorted(set(l["strike"] for l in legs))
    max_strike = max(strikes) if strikes else S
    epsilon = S * 0.001

    points = {0.01, max(0.01, 0.25 * S), S}
    points.add(max(2 * S, max_strike * 1.5) if strikes else 2 * S)

    for k in strikes:
        points.add(k)
        points.add(max(0.01, k - epsilon))
        points.add(k + epsilon)

    return sorted(points)


def compute_payoff_grid(S,
                        legs,
                        shares,
                        grid_range_pct=0.30,
                        grid_step_pct=0.01,
                        cost_basis=None):
    basis = cost_basis if cost_basis is not None else S
    step = S * grid_step_pct
    net_premium = compute_net_premium(legs)
    basis_value = basis * shares if shares > 0 else 1.0

    strike_prices = [l["strike"] for l in legs if l.get("strike", 0) > 0]

    low = max(S * (1 - grid_range_pct), 0.01)
    high = S * (1 + grid_range_pct)
    if strike_prices:
        low = min(low, min(strike_prices) * 0.90)
        high = max(high, max(strike_prices) * 1.10)
    low = max(low, 0.01)

    def _eval(st):
        options_payoff = compute_options_payoff(st, legs)
        strategy_pnl = net_premium + options_payoff
        stock_pnl = (st - basis) * shares
        total_pnl = stock_pnl + strategy_pnl
        pct_return = total_pnl / basis_value if basis_value > 0 else 0.0
        return {
            "price": round(st, 4),
            "strategy_pnl": strategy_pnl,
            "underlying_pnl": stock_pnl,
            "combined_pnl": total_pnl,
            "pct_return": round(pct_return, 6),
        }

    prices = set()
    st = low
    while st <= high + 0.001:
        prices.add(round(st, 4))
        st += step
    for k in strike_prices:
        prices.add(round(k, 4))

    return [_eval(p) for p in sorted(prices)]


def find_breakevens(grid, field="combined_pnl"):
    breakevens = []
    for i in range(1, len(grid)):
        prev = grid[i - 1][field]
        curr = grid[i][field]
        if prev * curr < 0:
            p1 = grid[i - 1]["price"]
            p2 = grid[i]["price"]
            be = p1 + (0 - prev) * (p2 - p1) / (curr - prev)
            breakevens.append(round(be, 2))
    return breakevens


def _compute_dense_breakevens(S, legs, shares, cost_basis, net_premium):
    basis = cost_basis if cost_basis is not None else S
    price_points = get_relevant_price_points(S, legs)
    lo = max(0.01, min(price_points[0], S * 0.50))
    hi = max(price_points[-1], S * 1.50)
    step = (hi - lo) / 500.0
    eval_prices = sorted(set(
        [lo + i * step for i in range(501)] + list(price_points)
    ))

    breakevens = []
    prev_pnl = None
    prev_price = None
    for st in eval_prices:
        pnl = compute_terminal_pnl(st, S, shares, cost_basis, legs)
        if prev_pnl is not None and prev_pnl * pnl < 0:
            be = prev_price + (0 - prev_pnl) * (st - prev_price) / (pnl - prev_pnl)
            breakevens.append(round(be, 2))
        prev_pnl = pnl
        prev_price = st
    return sorted(set(breakevens))


def compute_coverage_metrics(legs, shares):
    total_short_call_shares = sum(
        l["contracts"] * CONTRACT_MULTIPLIER for l in legs
        if l["option_type"] == "call" and l["side"] == "short"
    )
    total_long_put_shares = sum(
        l["contracts"] * CONTRACT_MULTIPLIER for l in legs
        if l["option_type"] == "put" and l["side"] == "long"
    )

    call_covered_shares = min(total_short_call_shares, shares) if shares > 0 else total_short_call_shares
    put_protected_shares = min(total_long_put_shares, shares) if shares > 0 else total_long_put_shares
    call_coverage_ratio = total_short_call_shares / shares if shares > 0 else 0.0
    put_coverage_ratio = total_long_put_shares / shares if shares > 0 else 0.0

    upside_open_shares = max(0, shares - call_covered_shares)
    downside_unprotected_shares = max(0, shares - put_protected_shares)

    return {
        "call_covered_shares": call_covered_shares,
        "put_protected_shares": put_protected_shares,
        "call_coverage_ratio": min(call_coverage_ratio, 1.0),
        "put_coverage_ratio": min(put_coverage_ratio, 1.0),
        "upside_open_shares": upside_open_shares,
        "downside_unprotected_shares": downside_unprotected_shares,
    }


def compute_payoff_profile_metrics(S, shares, cost_basis, legs):
    basis = cost_basis if cost_basis is not None else S
    net_premium = compute_net_premium(legs)

    eval_prices = get_relevant_price_points(S, legs)

    pnl_values = []
    value_values = []
    for st in eval_prices:
        pnl = compute_terminal_pnl(st, S, shares, cost_basis, legs)
        val = compute_terminal_value(st, shares, legs, net_premium)
        pnl_values.append(pnl)
        value_values.append(val)

    max_gain_from_basis = max(pnl_values)
    max_loss_from_basis = min(pnl_values)
    min_ending_value = min(value_values)
    max_ending_value = max(value_values)

    breakevens = _compute_dense_breakevens(S, legs, shares, cost_basis, net_premium)

    hi_price = max(eval_prices)
    hi_pnl = compute_terminal_pnl(hi_price, S, shares, cost_basis, legs)
    hi_pnl_minus = compute_terminal_pnl(hi_price * 0.99, S, shares, cost_basis, legs)
    upside_slope = (hi_pnl - hi_pnl_minus) / (hi_price * 0.01) if hi_price > 0 else 0
    upside_unlimited = upside_slope > 1e-6

    lo_price = max(eval_prices[0], 0.01)
    lo_pnl = compute_terminal_pnl(lo_price, S, shares, cost_basis, legs)
    lo_pnl_plus = compute_terminal_pnl(lo_price * 1.5, S, shares, cost_basis, legs)
    downside_slope = (lo_pnl_plus - lo_pnl) / (lo_price * 0.5) if lo_price > 0 else 0
    downside_unlimited = downside_slope > 1e-6

    coverage = compute_coverage_metrics(legs, shares)

    call_strikes = [l["strike"] for l in legs if l["option_type"] == "call" and l["side"] == "short"]
    put_strikes = [l["strike"] for l in legs if l["option_type"] == "put" and l["side"] == "long"]
    floor_price = min(put_strikes) if put_strikes else None
    cap_price = max(call_strikes) if call_strikes else None

    return {
        "max_gain_from_basis": max_gain_from_basis,
        "max_loss_from_basis": max_loss_from_basis,
        "min_ending_value": min_ending_value,
        "max_ending_value": max_ending_value,
        "breakevens": breakevens,
        "upside_unlimited": upside_unlimited,
        "downside_unlimited": downside_unlimited,
        "floor_price": floor_price,
        "cap_price": cap_price,
        **coverage,
    }


def compute_key_metrics(S,
                        legs,
                        shares,
                        grid,
                        net_premium,
                        cost_basis=None,
                        strategy_type=None):
    profile = compute_payoff_profile_metrics(S, shares, cost_basis, legs)

    best_label = "Max Total P&L (From Cost Basis)"
    worst_label = "Min Total P&L (From Cost Basis)"

    breakeven_note = None
    if profile["breakevens"] and len(profile["breakevens"]) > 1:
        breakeven_note = "Multiple breakeven points exist for this strategy."

    return {
        "net_premium": net_premium,
        "max_gain_from_basis": profile["max_gain_from_basis"],
        "max_loss_from_basis": profile["max_loss_from_basis"],
        "best_label": best_label,
        "worst_label": worst_label,
        "upside_unlimited": profile["upside_unlimited"],
        "downside_unlimited": profile["downside_unlimited"],
        "floor_price": profile["floor_price"],
        "cap_price": profile["cap_price"],
        "min_ending_value": profile["min_ending_value"],
        "max_ending_value": profile["max_ending_value"],
        "breakeven_note": breakeven_note,
        "breakevens": profile["breakevens"],
        "call_covered_shares": profile["call_covered_shares"],
        "put_protected_shares": profile["put_protected_shares"],
        "call_coverage_ratio": profile["call_coverage_ratio"],
        "put_coverage_ratio": profile["put_coverage_ratio"],
        "upside_open_shares": profile["upside_open_shares"],
        "downside_unprotected_shares": profile["downside_unprotected_shares"],
    }


def early_exercise_risk(S, K, premium, q, T, r, sigma, option_type, dte_days):
    if option_type != "call":
        return {"flag": False, "risk": "N/A", "prob_proxy": 0, "detail": {}}

    intrinsic = _call_intrinsic(S, K)
    market_extrinsic = max(premium - intrinsic, 0.0)

    theoretical_value = bs_call(S, K, r, q, sigma, T) if T > 0 and sigma > 0 else intrinsic
    bs_extrinsic = max(theoretical_value - intrinsic, 0.0)

    n_divs = 4
    div_per_share = (q * S) / n_divs if n_divs > 0 else 0

    flag = div_per_share > market_extrinsic and S > K and q > 0
    prob_itm_val = prob_itm(S, K, r, q, sigma, T, "call")
    proximity = max(0, min(1, (30 - dte_days) / 30.0))

    if flag and market_extrinsic > 0:
        severity = min(div_per_share / market_extrinsic, 5.0) / 5.0
    elif flag:
        severity = 1.0
    else:
        severity = 0.0
    prob_proxy = prob_itm_val * proximity * (0.5 + 0.5 * severity) if flag else 0

    if prob_proxy < 0.10:
        risk = "Low"
    elif prob_proxy < 0.30:
        risk = "Medium"
    else:
        risk = "High"

    itm_pct = ((S - K) / K * 100) if K > 0 else 0

    heuristic_label = "Heuristic Estimate"
    heuristic_note = (
        f" ({heuristic_label}: uses quarterly dividend approximation from "
        f"continuous yield {q*100:.2f}%; actual exercise decisions depend on "
        f"discrete ex-dividend dates and amounts.)"
    )
    if flag:
        rationale = (
            f"The estimated quarterly dividend (${div_per_share:,.2f}/share) exceeds the market "
            f"extrinsic value (${market_extrinsic:,.2f}), making early exercise economically "
            f"rational for the option holder. The call is {itm_pct:,.1f}% in-the-money with "
            f"{dte_days} days to expiration."
            + heuristic_note
        )
    elif S > K and market_extrinsic > 0:
        rationale = (
            f"Although the call is {itm_pct:,.1f}% in-the-money, the market extrinsic value "
            f"(${market_extrinsic:,.2f}) exceeds the estimated quarterly dividend "
            f"(${div_per_share:,.2f}/share), so early exercise is unlikely at this time."
            + heuristic_note
        )
    elif S <= K:
        rationale = "The call is out-of-the-money, so early exercise risk is not applicable."
    else:
        rationale = "Insufficient data to assess early exercise risk."

    detail = {
        "spot": S,
        "strike": K,
        "intrinsic": intrinsic,
        "extrinsic": market_extrinsic,
        "bs_extrinsic": bs_extrinsic,
        "theoretical_value": theoretical_value,
        "div_yield": q,
        "div_per_share_quarterly": div_per_share,
        "premium": premium,
        "prob_itm": prob_itm_val,
        "dte": dte_days,
        "itm_pct": itm_pct,
        "rationale": rationale,
    }

    return {
        "flag": flag,
        "risk": risk,
        "prob_proxy": prob_proxy,
        "is_heuristic": True,
        "detail": detail
    }


def check_constructive_sale(protection_pct, threshold=0.075):
    return abs(protection_pct) <= abs(threshold)


def check_qcc(S, K, itm_threshold, dte_days, dte_threshold):
    itm_pct = max(0, (S - K) / S) if S > 0 else 0
    return itm_pct > itm_threshold and dte_days < dte_threshold


def interpolate_rate(maturities, rates, target_T):
    if not maturities or not rates:
        return 0.04
    if target_T <= maturities[0]:
        return rates[0]
    if target_T >= maturities[-1]:
        return rates[-1]
    for i in range(len(maturities) - 1):
        if maturities[i] <= target_T <= maturities[i + 1]:
            w = (target_T - maturities[i]) / (maturities[i + 1] -
                                              maturities[i])
            return rates[i] + w * (rates[i + 1] - rates[i])
    return rates[-1]


def detect_strategy_type(legs, shares=0):
    from server.services.sequential_compute import detect_sequential_collar
    if detect_sequential_collar(legs):
        return "Sequential Collar Overlay"

    has_short_call = any(l["option_type"] == "call" and l["side"] == "short"
                         for l in legs)
    has_long_call = any(l["option_type"] == "call" and l["side"] == "long"
                        for l in legs)
    has_short_put = any(l["option_type"] == "put" and l["side"] == "short"
                        for l in legs)
    has_long_put = any(l["option_type"] == "put" and l["side"] == "long"
                       for l in legs)

    total_short_call_contracts = sum(
        l["contracts"] for l in legs
        if l["option_type"] == "call" and l["side"] == "short")
    total_long_put_contracts = sum(
        l["contracts"] for l in legs
        if l["option_type"] == "put" and l["side"] == "long")
    call_shares = total_short_call_contracts * CONTRACT_MULTIPLIER
    put_shares = total_long_put_contracts * CONTRACT_MULTIPLIER

    call_coverage = call_shares / shares if shares > 0 else 1.0
    put_coverage = put_shares / shares if shares > 0 else 1.0

    def _is_full(cov):
        return abs(cov - 1.0) < 1e-9

    def _is_over(cov):
        return cov > 1.0 + 1e-9

    if has_short_call and has_long_put and not has_long_call and not has_short_put:
        if _is_over(call_coverage) or _is_over(put_coverage):
            return "Custom Strategy"
        call_expiries = set(
            l["expiration"] for l in legs
            if l["option_type"] == "call" and l["side"] == "short")
        put_expiries = set(
            l["expiration"] for l in legs
            if l["option_type"] == "put" and l["side"] == "long")
        if call_expiries != put_expiries:
            return "Custom Strategy"
        if _is_full(call_coverage) and _is_full(put_coverage):
            return "Collar"
        return "Partial Collar"

    if has_long_call and has_short_put and not has_short_call and not has_long_put:
        return "Reverse Collar"

    if has_short_call and not has_long_call and not has_long_put and not has_short_put:
        if _is_over(call_coverage):
            return "Custom Strategy"
        call_expiries = set(
            l["expiration"] for l in legs
            if l["option_type"] == "call" and l["side"] == "short")
        if len(call_expiries) >= 2:
            if _is_full(call_coverage):
                return "Sequential Covered Call"
            return "Partial Sequential Covered Call"
        if _is_full(call_coverage):
            return "Covered Call"
        return "Partial Covered Call"

    if has_long_put and not has_short_put and not has_short_call and not has_long_call:
        if _is_over(put_coverage):
            return "Custom Strategy"
        if _is_full(put_coverage):
            return "Protective Put"
        return "Partial Protective Put"

    return "Custom Strategy"


def has_downside_hedge(legs):
    return any(l["option_type"] == "put" and l["side"] == "long" for l in legs)


def compute_scenario_analysis(S, legs, shares, cost_basis=None, max_rows=8):
    strikes = sorted(set(l["strike"] for l in legs))
    strike_set = set(round(k, 2) for k in strikes)

    if strikes:
        lo_strike = min(strikes)
        hi_strike = max(strikes)
        range_lo = max(min(lo_strike - S * 0.05, S * 0.95), S * 0.50)
        range_hi = min(max(hi_strike + S * 0.05, S * 1.05), S * 1.50)
    else:
        range_lo = S * 0.80
        range_hi = S * 1.20
    range_lo = max(range_lo, 0.01)

    must_keep = set()
    must_keep.add(round(S, 2))
    must_keep.add(round(range_lo, 2))
    must_keep.add(round(range_hi, 2))

    for k in strikes:
        must_keep.add(round(k, 2))

    past_itm_step = max((range_hi - range_lo) * 0.08, S * 0.025)
    for leg in legs:
        k = leg["strike"]
        if leg["option_type"] == "put":
            past = round(k - past_itm_step, 2)
            if past > 0:
                must_keep.add(past)
        elif leg["option_type"] == "call":
            past = round(k + past_itm_step, 2)
            must_keep.add(past)

    scenario_prices = sorted(must_keep)

    if len(scenario_prices) < max_rows:
        fill_needed = max_rows - len(scenario_prices)
        existing = set(scenario_prices)
        span = range_hi - range_lo
        candidates = []
        for i in range(1, fill_needed * 4 + 1):
            p = round(range_lo + span * i / (fill_needed * 4 + 1), 2)
            if p not in existing and p > 0:
                candidates.append(p)
        if candidates:
            step = max(1, len(candidates) // (fill_needed + 1))
            for c in candidates[::step]:
                if len(scenario_prices) >= max_rows:
                    break
                scenario_prices.append(c)
            scenario_prices = sorted(set(scenario_prices))

    net_premium = compute_net_premium(legs)
    results = []
    basis = cost_basis if cost_basis is not None else S
    for st in scenario_prices:
        pct = (st - S) / S if S > 0 else 0
        options_payoff = compute_options_payoff(st, legs)
        strategy_pnl = net_premium + options_payoff
        stock_pnl = (st - basis) * shares
        total_pnl = stock_pnl + strategy_pnl
        results.append({
            "price": round(st, 2),
            "pct_change": pct,
            "underlying_pnl": stock_pnl,
            "strategy_pnl": strategy_pnl,
            "combined_pnl": total_pnl,
            "at_strike": round(st, 2) in strike_set,
        })
    return results


def compute_probability_zones(S, legs, r, q, sigma, T, strategy_type=None):
    strikes = sorted(set(l["strike"] for l in legs))
    if not strikes or T <= 0:
        return []

    ref_iv = sigma
    if ref_iv <= 0:
        return []

    d1d2_check = black_scholes_d1_d2(S, strikes[0], r, q, ref_iv, T)
    if d1d2_check[0] is None:
        return []

    if len(strikes) == 1:
        K = strikes[0]
        _, d2 = black_scholes_d1_d2(S, K, r, q, ref_iv, T)
        prob_below = float(norm.cdf(-d2))
        prob_above = float(norm.cdf(d2))

        zones = [
            {"zone": f"Below ${K:,.0f}", "probability": prob_below},
            {"zone": f"At or Above ${K:,.0f}", "probability": prob_above},
        ]
    else:
        _, d2_low = black_scholes_d1_d2(S, strikes[0], r, q, ref_iv, T)
        prob_below = float(norm.cdf(-d2_low))

        _, d2_high = black_scholes_d1_d2(S, strikes[-1], r, q, ref_iv, T)
        prob_above = float(norm.cdf(d2_high))

        prob_between_parts = []
        for i in range(len(strikes) - 1):
            _, d2_lo = black_scholes_d1_d2(S, strikes[i], r, q, ref_iv, T)
            _, d2_hi = black_scholes_d1_d2(S, strikes[i + 1], r, q, ref_iv, T)
            prob_between_parts.append(float(norm.cdf(d2_lo) - norm.cdf(d2_hi)))

        zones = []
        zones.append({"zone": f"Below ${strikes[0]:,.0f}", "probability": prob_below})
        for i in range(len(strikes) - 1):
            zones.append({
                "zone": f"${strikes[i]:,.0f} – ${strikes[i+1]:,.0f}",
                "probability": prob_between_parts[i],
            })
        zones.append({"zone": f"Above ${strikes[-1]:,.0f}", "probability": prob_above})

    displayed_total = sum(z["probability"] for z in zones)
    drift = abs(displayed_total - 1.0)
    if drift > 0.001:
        logger.error(f"Probability zones sum to {displayed_total:.10f} — drift {drift:.6f} exceeds structural tolerance")
    elif drift > 1e-12:
        logger.debug(f"Probability zones floating-point drift: {drift:.2e}")

    for z in zones:
        z["probability"] = round(z["probability"], 4)

    return zones


def log_report_debug(strategy_type, position, legs, metrics):
    shares = position.get("shares", 0)
    cb = position.get("cost_basis", 0)
    s0 = position.get("spot_price", 0)
    strikes = sorted(set(l["strike"] for l in legs))
    premiums = [(l["option_type"], l["side"], l["strike"], l["premium"],
                 l["contracts"]) for l in legs]

    logger.info(f"=== PDF Debug: {strategy_type} ===")
    logger.info(f"  Shares={shares:,}, CB=${cb:,.2f}, S0=${s0:,.2f}")
    logger.info(f"  Strikes={strikes}")
    for p in premiums:
        prem_total = p[3] * p[4] * CONTRACT_MULTIPLIER
        logger.info(
            f"  Leg: {p[1]} {p[0]} K=${p[2]:,.2f} prem/sh=${p[3]:.4f} contracts={p[4]} total=${prem_total:,.2f}"
        )
    logger.info(f"  Net Premium=${metrics.get('net_premium', 0):,.2f}")
    logger.info(
        f"  Max Total P&L=${metrics.get('max_gain_from_basis', 0):,.2f}")
    logger.info(
        f"  Min Total P&L=${metrics.get('max_loss_from_basis', 0):,.2f}")
